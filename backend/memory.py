"""Persistent autonomous learning memory (Markdown + SQLite FTS5) for OROS."""

from __future__ import annotations

import re
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
MEMORY_DIR = ROOT / "data" / "learned_memory"
MEMORY_DB = ROOT / "data" / "learned-memory.sqlite3"


def _connect(db_path: Path = MEMORY_DB) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=15)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS learnings (
            slug TEXT PRIMARY KEY,
            topic TEXT NOT NULL,
            content TEXT NOT NULL,
            tags TEXT NOT NULL DEFAULT '',
            file_path TEXT NOT NULL,
            updated_at REAL NOT NULL
        )
    """)
    conn.execute("""
        CREATE VIRTUAL TABLE IF NOT EXISTS learnings_fts
        USING fts5(
            slug UNINDEXED,
            topic,
            content,
            tags,
            tokenize='porter unicode61'
        )
    """)
    return conn


def _slugify(topic: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9À-ÿ]+", "_", (topic or "").strip().lower()).strip("_")
    return (clean or "aprendizado")[:52]


def save_learning(
    topic: str,
    content: str,
    *,
    tags: str = "",
    memory_dir: Path = MEMORY_DIR,
    db_path: Path = MEMORY_DB,
) -> dict[str, Any]:
    """Persist learned knowledge as Markdown and immediately index it in SQLite FTS5."""
    clean_topic = (topic or "").strip()
    clean_content = (content or "").strip()
    if not clean_topic or not clean_content:
        return {"ok": False, "error": "Tópico e conteúdo são obrigatórios para salvar aprendizado."}

    memory_dir.mkdir(parents=True, exist_ok=True)
    slug = _slugify(clean_topic)
    md_path = memory_dir / f"{slug}.md"
    timestamp_human = datetime.now().strftime("%Y-%m-%d %H:%M")

    md_text = (
        f"# {clean_topic}\n"
        f"*Aprendido pelo OROS em: {timestamp_human}*\n"
        + (f"*Tags: {tags.strip()}*\n" if tags.strip() else "")
        + f"\n{clean_content}\n"
    )
    md_path.write_text(md_text, encoding="utf-8")

    now = time.time()
    rel_path = str(md_path.relative_to(ROOT)) if md_path.is_relative_to(ROOT) else str(md_path)
    conn = _connect(db_path)
    try:
        conn.execute(
            """
            INSERT INTO learnings(slug, topic, content, tags, file_path, updated_at)
            VALUES(?, ?, ?, ?, ?, ?)
            ON CONFLICT(slug) DO UPDATE SET
                topic=excluded.topic,
                content=excluded.content,
                tags=excluded.tags,
                file_path=excluded.file_path,
                updated_at=excluded.updated_at
            """,
            (slug, clean_topic, clean_content, tags.strip(), rel_path, now),
        )
        conn.execute("DELETE FROM learnings_fts WHERE slug=?", (slug,))
        conn.execute(
            "INSERT INTO learnings_fts(slug, topic, content, tags) VALUES(?, ?, ?, ?)",
            (slug, clean_topic, clean_content, tags.strip()),
        )
        conn.commit()
    finally:
        conn.close()

    return {
        "ok": True,
        "slug": slug,
        "topic": clean_topic,
        "file_path": rel_path,
        "message": f"Conhecimento sobre '{clean_topic}' documentado em {rel_path} e indexado na memória local.",
    }


def search_memory(
    query: str,
    *,
    limit: int = 5,
    db_path: Path = MEMORY_DB,
) -> list[dict[str, Any]]:
    """Search learned knowledge using SQLite FTS5 BM25 ranking with safe fallback."""
    clean_query = (query or "").strip()
    if not clean_query:
        return []
    from contextlib import nullcontext
    from backend.observability.tracing import current_trace_context, get_active_tracer

    tr = get_active_tracer()
    cm = (
        tr.span("memory.search", component="memory", attributes={"query": clean_query, "limit": limit})
        if tr is not None and current_trace_context().trace_id
        else nullcontext(None)
    )
    with cm:
        return _search_memory_impl(clean_query, limit=limit, db_path=db_path)


def _search_memory_impl(
    clean_query: str,
    *,
    limit: int = 5,
    db_path: Path = MEMORY_DB,
) -> list[dict[str, Any]]:

    tokens = re.findall(r"[\wÀ-ÿ]{2,}", clean_query)
    if not tokens:
        return []

    bounded_limit = max(1, min(int(limit or 5), 15))
    conn = _connect(db_path)
    try:
        fts_query = " OR ".join(f'"{tok}"' for tok in tokens[:8])
        rows = []
        try:
            rows = conn.execute(
                """
                SELECT l.slug, l.topic, l.content, l.tags, l.file_path, l.updated_at, bm25(learnings_fts) AS rank
                FROM learnings_fts
                JOIN learnings l ON l.slug = learnings_fts.slug
                WHERE learnings_fts MATCH ?
                ORDER BY rank ASC
                LIMIT ?
                """,
                (fts_query, bounded_limit),
            ).fetchall()
        except sqlite3.Error:
            rows = []

        if not rows:
            like = f"%{tokens[0]}%"
            rows = conn.execute(
                """
                SELECT slug, topic, content, tags, file_path, updated_at, 0.0
                FROM learnings
                WHERE topic LIKE ? OR content LIKE ? OR tags LIKE ?
                ORDER BY updated_at DESC
                LIMIT ?
                """,
                (like, like, like, bounded_limit),
            ).fetchall()

        return [
            {
                "slug": row[0],
                "topic": row[1],
                "content": row[2][:1800],
                "tags": row[3],
                "file_path": row[4],
                "updated_at": row[5],
            }
            for row in rows
        ]
    finally:
        conn.close()


def list_learnings(limit: int = 30, db_path: Path = MEMORY_DB) -> list[dict[str, Any]]:
    conn = _connect(db_path)
    try:
        rows = conn.execute(
            "SELECT slug, topic, content, tags, file_path, updated_at FROM learnings ORDER BY updated_at DESC LIMIT ?",
            (max(1, min(limit, 100)),),
        ).fetchall()
        return [
            {"slug": r[0], "topic": r[1], "content": (r[2] or "")[:1800], "tags": r[3], "file_path": r[4], "updated_at": r[5]}
            for r in rows
        ]
    finally:
        conn.close()


def delete_learning(
    slug: str,
    *,
    memory_dir: Path = MEMORY_DIR,
    db_path: Path = MEMORY_DB,
) -> dict[str, Any]:
    clean_slug = _slugify(slug)
    conn = _connect(db_path)
    try:
        cur = conn.execute("DELETE FROM learnings WHERE slug = ?", (clean_slug,))
        conn.execute("DELETE FROM learnings_fts WHERE slug = ?", (clean_slug,))
        conn.commit()
        removed = cur.rowcount > 0
    finally:
        conn.close()
    md_path = memory_dir / f"{clean_slug}.md"
    if md_path.is_file():
        md_path.unlink(missing_ok=True)
    return {"ok": removed, "slug": clean_slug, "deleted": removed}
