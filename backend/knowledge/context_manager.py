"""Bounded context selection, incremental summaries, and checkpoints for Knowledge Mode."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any, Iterable, Sequence

from backend.cognition.context_engine import ContextItem
from backend.contracts.common import utc_now
from backend.contracts.models import ModelMessage
from backend.infrastructure.persistence.repositories.knowledge import SQLiteKnowledgeRepository
from backend.knowledge.retrieval.retriever import KnowledgeRetriever, RetrievedChunk, SourceRecord

_INVALID_SOURCE_CHARS = re.compile(r"[^a-z0-9_.:/-]+")


def sanitize_source_id(source_ref: str) -> str:
    """Normalize any source reference to satisfy ``input_validation.isolate_external``."""
    ascii_text = (
        unicodedata.normalize("NFKD", source_ref)
        .encode("ascii", "ignore")
        .decode("ascii")
        .lower()
    )
    cleaned = _INVALID_SOURCE_CHARS.sub("_", ascii_text).strip("_")
    if not cleaned or not cleaned[0].isalpha():
        cleaned = f"src_{cleaned}" if cleaned else "src_unknown"
    return cleaned[:96]


@dataclass(frozen=True)
class CitedFact:
    """Verified fact bound to a concrete source reference."""

    fact: str
    source_ref: str


@dataclass(frozen=True)
class ContextBundle:
    """Bounded context package separating active turns from selective history."""

    session_id: str
    query: str
    running_summary: str
    recent_turns: tuple[ModelMessage, ...]
    retrieved: tuple[RetrievedChunk, ...]
    context_items: tuple[ContextItem, ...]
    total_chars: int
    raw_candidate_chars: int
    budget_chars: int
    cache_hit: bool


class KnowledgeContextManager:
    """Manage incremental checkpoints, turn compression, and bounded context packing."""

    def __init__(
        self,
        knowledge_store: SQLiteKnowledgeRepository,
        retriever: KnowledgeRetriever,
        *,
        max_context_chars: int = 3200,
        max_recent_turns: int = 4,
        checkpoint_interval: int = 6,
    ) -> None:
        if max_context_chars < 256 or max_recent_turns < 0 or checkpoint_interval < 1:
            raise ValueError("Invalid knowledge context limits")
        self._store = knowledge_store
        self.retriever = retriever
        self.max_context_chars = max_context_chars
        self.max_recent_turns = max_recent_turns
        self.checkpoint_interval = checkpoint_interval

    def _merge_summary(self, existing: str, addition: str, *, cap: int) -> str:
        lines: list[str] = []
        seen: set[str] = set()
        for raw in [*existing.splitlines(), *addition.splitlines()]:
            clean = raw.strip()
            if clean and clean not in seen:
                seen.add(clean)
                lines.append(clean)
        merged = "\n".join(lines)
        if len(merged) <= cap:
            return merged
        while len(merged) > cap and len(lines) > 1:
            lines.pop(0)
            merged = "\n".join(lines)
        return merged[-cap:]

    def create_checkpoint(
        self,
        session_id: str,
        *,
        summary: str,
        key_facts: Iterable[CitedFact] = (),
        source_refs: Iterable[str] = (),
        open_questions: Iterable[str] = (),
        turn_count: int = 0,
    ) -> dict[str, Any]:
        session = self._store.get_session(session_id)
        if session is None:
            raise KeyError(session_id)
        clean_summary = summary.strip()
        if not clean_summary:
            raise ValueError("Checkpoint summary is required")

        facts_payload: list[dict[str, str]] = []
        collected_refs: list[str] = []
        seen_refs: set[str] = set()
        for ref in source_refs:
            clean_ref = str(ref).strip()
            if clean_ref and clean_ref not in seen_refs:
                seen_refs.add(clean_ref)
                collected_refs.append(clean_ref)

        for item in key_facts:
            fact_text = item.fact.strip()
            ref_text = item.source_ref.strip()
            if not fact_text or not ref_text:
                raise ValueError("CitedFact requires both fact and source_ref")
            facts_payload.append({"fact": fact_text, "source_ref": ref_text})
            if ref_text not in seen_refs:
                seen_refs.add(ref_text)
                collected_refs.append(ref_text)

        questions_list = list(
            dict.fromkeys(str(q).strip() for q in open_questions if str(q).strip())
        )
        existing = self._store.list_checkpoints(session_id)
        sequence = (existing[-1]["sequence"] + 1) if existing else 1
        saved = self._store.save_checkpoint(
            {
                "session_id": session_id,
                "sequence": sequence,
                "summary": clean_summary,
                "key_facts": facts_payload,
                "source_refs": collected_refs,
                "open_questions": questions_list,
                "turn_count": turn_count,
            }
        )

        summary_cap = max(400, self.max_context_chars // 3)
        merged_summary = self._merge_summary(
            session.get("running_summary", ""), clean_summary, cap=summary_cap
        )
        merged_questions = list(
            dict.fromkeys([*session.get("open_questions", []), *questions_list])
        )
        self._store.save_session(
            {
                **session,
                "running_summary": merged_summary,
                "open_questions": merged_questions,
                "updated_at": utc_now().isoformat(),
            }
        )
        self.retriever.invalidate_cache()
        return saved

    def compress_turns(
        self, turns: Sequence[ModelMessage], *, max_chars: int = 800
    ) -> str:
        """Create a compact deterministic summary from older conversation turns."""
        if not turns or max_chars < 1:
            return ""
        parts: list[str] = []
        used = 0
        for turn in turns:
            snippet = " ".join(turn.content.split())[:160]
            if not snippet:
                continue
            entry = f"{turn.role}: {snippet}"
            cost = len(entry) + (3 if parts else 0)
            if used + cost > max_chars:
                break
            parts.append(entry)
            used += cost
        return " | ".join(parts)

    def build_context(
        self,
        session_id: str,
        query: str,
        *,
        history: Sequence[ModelMessage] = (),
        include_vault: bool = True,
        extra_sources: Iterable[SourceRecord] = (),
        limit: int = 5,
    ) -> ContextBundle:
        session = self._store.get_session(session_id)
        if session is None:
            raise KeyError(session_id)
        clean_query = query.strip()
        if not clean_query:
            raise ValueError("Query is required")

        history_list = list(history)
        raw_turns = (
            [m.model_copy(deep=True) for m in history_list[-self.max_recent_turns :]]
            if self.max_recent_turns
            else []
        )
        recent_turns_list: list[ModelMessage] = []
        recent_chars = 0
        for turn in reversed(raw_turns):
            turn_len = len(turn.content)
            if recent_chars + turn_len <= self.max_context_chars:
                recent_turns_list.append(turn)
                recent_chars += turn_len
        recent_turns_list.reverse()
        recent_turns = tuple(recent_turns_list)

        extra = list(extra_sources)
        retrieved_list, cache_hit = self.retriever.search(
            clean_query,
            include_vault=include_vault,
            extra_sources=extra,
            limit=limit,
        )
        raw_candidate_chars = sum(len(m.content) for m in history_list) + (
            self.retriever.total_candidate_chars(
                include_vault=include_vault,
                extra_sources=extra,
            )
        )

        remaining = max(0, self.max_context_chars - recent_chars)
        items: list[ContextItem] = []
        selected_chunks: list[RetrievedChunk] = []

        running_summary = str(session.get("running_summary") or "").strip()
        if running_summary and remaining >= 64:
            cap = min(remaining, max(400, self.max_context_chars // 3))
            bounded_summary = running_summary[:cap].rstrip()
            items.append(
                ContextItem(
                    kind="checkpoint_summary",
                    source=sanitize_source_id(f"session:{session_id}:summary"),
                    content=bounded_summary,
                    priority=1.5,
                )
            )
            remaining -= len(bounded_summary)

        for chunk in retrieved_list:
            if remaining < 48:
                break
            prefix = f"[{chunk.source_ref}] "
            if len(prefix) >= remaining:
                continue
            body = chunk.snippet[: remaining - len(prefix)].rstrip()
            if not body:
                continue
            item_text = prefix + body
            items.append(
                ContextItem(
                    kind=chunk.kind,
                    source=sanitize_source_id(chunk.source_ref),
                    content=item_text,
                    priority=chunk.score,
                )
            )
            selected_chunks.append(chunk)
            remaining -= len(item_text)

        total_chars = recent_chars + sum(len(item.content) for item in items)
        return ContextBundle(
            session_id=session_id,
            query=clean_query,
            running_summary=running_summary,
            recent_turns=recent_turns,
            retrieved=tuple(selected_chunks),
            context_items=tuple(items),
            total_chars=total_chars,
            raw_candidate_chars=raw_candidate_chars,
            budget_chars=self.max_context_chars,
            cache_hit=cache_hit,
        )
