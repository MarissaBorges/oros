"""Selective relevance-based retrieval across checkpoints, vault notes, and extra sources."""

from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Iterable

from backend.infrastructure.persistence.repositories.knowledge import SQLiteKnowledgeRepository
from backend.knowledge.vault_manager import VaultManager
from backend.vault import VaultError

_TOKEN_RE = re.compile(r"[\wÀ-ÿ]{3,}", re.UNICODE)
_STOPWORDS = frozenset(
    {
        "que",
        "para",
        "com",
        "uma",
        "dos",
        "das",
        "por",
        "como",
        "mais",
        "sobre",
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
    }
)


def tokenize(text: str) -> set[str]:
    """Extract normalized search tokens excluding common stopwords."""
    return {
        tok
        for tok in _TOKEN_RE.findall(text.casefold())
        if tok not in _STOPWORDS
    }


def extract_snippet(content: str, query_terms: set[str], max_chars: int = 600) -> str:
    """Return the most relevant bounded excerpt from ``content``."""
    stripped = content.strip()
    if not stripped or max_chars < 1:
        return ""
    blocks = [block.strip() for block in re.split(r"\n\s*\n", stripped) if block.strip()]
    if len(blocks) <= 1:
        blocks = [line.strip() for line in stripped.splitlines() if line.strip()]
    if not blocks:
        return stripped[:max_chars]

    def _block_score(block: str) -> tuple[int, int]:
        terms = tokenize(block)
        overlap = len(query_terms & terms)
        return overlap, -len(block)

    best = max(blocks, key=_block_score)
    if len(best) <= max_chars:
        return best
    lines = [line.strip() for line in best.splitlines() if line.strip()]
    if len(lines) > 1:
        best_line = max(lines, key=lambda ln: len(query_terms & tokenize(ln)))
        if len(best_line) <= max_chars:
            return best_line
    return best[:max_chars].rstrip()


@dataclass(frozen=True)
class SourceRecord:
    """Raw candidate document evaluated during selective retrieval."""

    source_ref: str
    kind: str
    title: str
    content: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class RetrievedChunk:
    """Ranked bounded excerpt selected for a query."""

    source_ref: str
    kind: str
    title: str
    snippet: str
    score: float
    metadata: dict[str, Any] = field(default_factory=dict)


class KnowledgeRetriever:
    """Relevance-scored retriever with thread-safe TTL query caching."""

    def __init__(
        self,
        knowledge_store: SQLiteKnowledgeRepository,
        *,
        vault_manager: VaultManager | None = None,
        cache_ttl_seconds: float = 30.0,
        max_cache_entries: int = 128,
    ) -> None:
        self._store = knowledge_store
        self._vault_manager = vault_manager
        self._ttl = cache_ttl_seconds
        self._max_entries = max(1, max_cache_entries)
        self._lock = threading.Lock()
        self._cache: dict[tuple[Any, ...], tuple[float, list[RetrievedChunk]]] = {}
        self._hits = 0
        self._misses = 0

    @property
    def stats(self) -> dict[str, int]:
        with self._lock:
            return {"cache_hits": self._hits, "cache_misses": self._misses}

    def invalidate_cache(self) -> None:
        with self._lock:
            self._cache.clear()

    def _collect_sources(
        self,
        *,
        session_id: str | None = None,
        include_vault: bool = True,
        include_checkpoints: bool = True,
        extra_sources: Iterable[SourceRecord] = (),
    ) -> list[SourceRecord]:
        records: list[SourceRecord] = []
        if include_checkpoints:
            checkpoints = (
                self._store.list_checkpoints(session_id)
                if session_id is not None
                else self._store.list_all_checkpoints()
            )
            for chk in checkpoints:
                fact_lines = [
                    f"- {item.get('fact', '')} [{item.get('source_ref', '')}]"
                    for item in chk.get("key_facts", [])
                    if isinstance(item, dict) and item.get("fact")
                ]
                parts = [chk["summary"], *fact_lines]
                if chk.get("open_questions"):
                    parts.append("Questões: " + "; ".join(str(q) for q in chk["open_questions"]))
                records.append(
                    SourceRecord(
                        source_ref=f"checkpoint:{chk['session_id']}:{chk['sequence']}",
                        kind="checkpoint",
                        title=f"Checkpoint {chk['sequence']}",
                        content="\n".join(parts),
                        metadata={
                            "session_id": chk["session_id"],
                            "sequence": chk["sequence"],
                            "source_refs": chk.get("source_refs", []),
                        },
                    )
                )

        if include_vault and self._vault_manager is not None:
            try:
                notes = self._vault_manager.list_notes()
            except VaultError:
                notes = []
            for note in notes:
                try:
                    loaded = self._vault_manager.read_note(note["path"])
                except (VaultError, OSError, UnicodeDecodeError):
                    continue
                records.append(
                    SourceRecord(
                        source_ref=f"vault:{note['path']}",
                        kind="vault",
                        title=note["name"],
                        content=loaded["content"],
                        metadata={
                            "path": note["path"],
                            "sha256": loaded["sha256"],
                            "frontmatter": loaded["metadata"],
                        },
                    )
                )

        records.extend(extra_sources)
        return records

    def total_candidate_chars(
        self,
        *,
        session_id: str | None = None,
        include_vault: bool = True,
        include_checkpoints: bool = True,
        extra_sources: Iterable[SourceRecord] = (),
    ) -> int:
        """Compute total character length of all raw candidate records considered."""
        records = self._collect_sources(
            session_id=session_id,
            include_vault=include_vault,
            include_checkpoints=include_checkpoints,
            extra_sources=extra_sources,
        )
        return sum(len(record.content) for record in records)

    def search(
        self,
        query: str,
        *,
        session_id: str | None = None,
        include_vault: bool = True,
        include_checkpoints: bool = True,
        extra_sources: Iterable[SourceRecord] = (),
        limit: int = 5,
        max_snippet_chars: int = 600,
        min_score: float = 0.05,
    ) -> tuple[list[RetrievedChunk], bool]:
        """Select relevant bounded chunks for ``query``; returns ``(chunks, cache_hit)``."""
        q_terms = tokenize(query)
        if not q_terms or limit <= 0:
            return [], False

        extra = list(extra_sources)
        cache_key = (
            " ".join(sorted(q_terms)),
            session_id,
            include_vault,
            include_checkpoints,
            limit,
            max_snippet_chars,
            min_score,
        )
        now = time.monotonic()
        if not extra:
            with self._lock:
                entry = self._cache.get(cache_key)
                if entry is not None and (now - entry[0]) < self._ttl:
                    self._hits += 1
                    return list(entry[1]), True

        records = self._collect_sources(
            session_id=session_id,
            include_vault=include_vault,
            include_checkpoints=include_checkpoints,
            extra_sources=extra,
        )
        scored: list[RetrievedChunk] = []
        denom = float(len(q_terms))
        for record in records:
            doc_terms = tokenize(record.content)
            title_terms = tokenize(record.title)
            overlap = len(q_terms & (doc_terms | title_terms))
            if overlap == 0:
                continue
            score = (len(q_terms & doc_terms) / denom) + 0.25 * (
                len(q_terms & title_terms) / denom
            )
            if score < min_score:
                continue
            snippet = extract_snippet(record.content, q_terms, max_chars=max_snippet_chars)
            if not snippet:
                continue
            scored.append(
                RetrievedChunk(
                    source_ref=record.source_ref,
                    kind=record.kind,
                    title=record.title,
                    snippet=snippet,
                    score=round(score, 4),
                    metadata=dict(record.metadata),
                )
            )

        scored.sort(key=lambda item: (-item.score, item.source_ref))
        selected = scored[:limit]

        with self._lock:
            self._misses += 1
            if not extra:
                if len(self._cache) >= self._max_entries:
                    oldest_key = min(self._cache, key=lambda key: self._cache[key][0])
                    self._cache.pop(oldest_key, None)
                self._cache[cache_key] = (now, list(selected))

        return selected, False
