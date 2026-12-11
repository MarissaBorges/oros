"""Persistent research documents and retrieval for OROS conversations."""

from __future__ import annotations

import json
import re
import sqlite3
import time

from backend.research_runtime.hybrid_retriever import HybridRetriever
from backend.research_runtime.runtime import ResearchSession


def ensure_tables(db: sqlite3.Connection) -> None:
    db.execute("""CREATE TABLE IF NOT EXISTS research_sessions (
        id TEXT PRIMARY KEY, query TEXT NOT NULL, semantics TEXT NOT NULL,
        sources TEXT NOT NULL, created_at REAL NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS conversation_research (
        conversation_id INTEGER NOT NULL, session_id TEXT NOT NULL,
        created_at REAL NOT NULL, PRIMARY KEY (conversation_id, session_id))""")


def save_session(db: sqlite3.Connection, session: ResearchSession) -> None:
    ensure_tables(db)
    sources = [
        {"title": s.title, "url": s.url, "source": s.source,
         "text": s.text or s.snippet, "snippet": s.snippet}
        for s in session.sources
    ]
    db.execute(
        "INSERT OR REPLACE INTO research_sessions VALUES (?,?,?,?,?)",
        (session.id, session.query, session.semantics,
         json.dumps(sources, ensure_ascii=False), time.time()),
    )
    db.commit()


def attach_session(db: sqlite3.Connection, conversation_id: int, session_id: str) -> bool:
    ensure_tables(db)
    if not db.execute("SELECT 1 FROM research_sessions WHERE id=?", (session_id,)).fetchone():
        return False
    db.execute(
        "INSERT OR IGNORE INTO conversation_research VALUES (?,?,?)",
        (conversation_id, session_id, time.time()),
    )
    db.commit()
    return True


def session_ids(db: sqlite3.Connection, conversation_id: int) -> list[str]:
    ensure_tables(db)
    return [row[0] for row in db.execute(
        "SELECT session_id FROM conversation_research WHERE conversation_id=? ORDER BY created_at DESC",
        (conversation_id,),
    )]


def wants_screen_news(question: str) -> bool:
    """Requests to put news/articles on screen are answered deterministically from real research."""
    q = question.strip()
    topic = re.search(r"\b(?:not[ií]cias?|manchetes?|artigos?|novidades)\b", q, re.I)
    show = re.search(r"\b(?:mostr\w*|exib\w*|apresent\w*|traga|trazer|na\s+tela)\b", q, re.I)
    return bool(topic and show)


def wants_new_research(question: str) -> bool:
    """Only explicit search requests start external research; follow-ups use RAG."""
    return bool(re.search(
        r"\b(?:pesquise|pesquisar|faça\s+uma\s+pesquisa|faz\s+uma\s+pesquisa|"
        r"busque|buscar|procure|procurar|encontre|investigue|"
        r"consulte\s+(?:a\s+)?(?:web|internet|fontes|artigos))\b",
        question.strip(), re.I,
    ))


class _NeutralRanker:
    def rank(self, query, passages):
        return [0.0] * len(passages)


def retrieve(db: sqlite3.Connection, conversation_id: int, query: str, limit: int = 5) -> list[dict]:
    """Rank bounded passages from all sessions attached to this conversation."""
    ensure_tables(db)
    rows = db.execute("""SELECT s.query, s.sources FROM research_sessions s
        JOIN conversation_research c ON c.session_id=s.id
        WHERE c.conversation_id=? ORDER BY c.created_at DESC""", (conversation_id,)).fetchall()
    topic_query = rows[0][0] if rows else ""
    focused_query = f"{topic_query} {query}".strip()
    passages: list[dict] = []
    for _, encoded in rows:
        for source in json.loads(encoded):
            content = source.get("text") or source.get("snippet") or ""
            if not content.strip():
                continue
            # Persist whole documents; pass only small, overlapping chunks to the model.
            for start in range(0, len(content), 1050):
                chunk = content[start:start + 1200]
                if chunk.strip():
                    passages.append({**source, "text": f"{source.get('title', '')} {chunk}"})
    if not passages:
        return []
    ranked = HybridRetriever(semantic_ranker=_NeutralRanker(), lexical_weight=1.0, semantic_weight=0.0).retrieve(
        focused_query, passages, top_k=min(limit * 4, len(passages)))
    by_url: set[str] = set()
    by_title: set[str] = set()
    selected: list[dict] = []
    for item in ranked:
        key = item.url or item.title
        title_key = re.sub(r"[^\w]+", "", item.title.casefold())
        if key in by_url or (title_key and title_key in by_title):
            continue
        by_url.add(key)
        by_title.add(title_key)
        selected.append({"title": item.title, "url": item.url, "path": item.url,
                         "source": item.source, "excerpt": item.text[:1200], "score": item.score})
        if len(selected) >= limit:
            break
    return selected
