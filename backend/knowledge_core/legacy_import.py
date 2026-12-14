"""Read-only identity pilot for the existing SQLite Knowledge tables."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from .repository import KnowledgeCore


def backfill_knowledge_identities(core: KnowledgeCore, sqlite_path: Path) -> dict[str, int]:
    """Register legacy IDs only; never change SQLite or copy note bodies."""
    path = Path(sqlite_path).resolve(strict=True)
    result = {"research_session": 0, "research_checkpoint": 0}
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as legacy:
        tables = {
            row[0] for row in legacy.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        if "knowledge_sessions" in tables:
            for (session_id,) in legacy.execute("SELECT id FROM knowledge_sessions ORDER BY id"):
                core.register_entity(
                    entity_type="research_session", origin_system="oros_sqlite",
                    origin_key=f"knowledge_sessions:{session_id}",
                    title=f"Research session {str(session_id)[:8]}",
                )
                result["research_session"] += 1
        if "knowledge_checkpoints" in tables:
            for checkpoint_id, sequence in legacy.execute(
                "SELECT id, sequence FROM knowledge_checkpoints ORDER BY id"
            ):
                core.register_entity(
                    entity_type="research_checkpoint", origin_system="oros_sqlite",
                    origin_key=f"knowledge_checkpoints:{checkpoint_id}",
                    title=f"Research checkpoint {sequence}",
                )
                result["research_checkpoint"] += 1
    return result
