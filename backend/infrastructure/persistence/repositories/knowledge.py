"""SQLite repository for Knowledge Mode sessions, checkpoints, and vault edit history."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from backend.contracts.common import make_id, utc_now

from ..database import SQLiteDatabase


def _row_to_session(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "topic": row["topic"],
        "status": row["status"],
        "running_summary": row["running_summary"],
        "open_questions": json.loads(row["open_questions_json"]),
        "metadata": json.loads(row["metadata_json"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _row_to_checkpoint(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "session_id": row["session_id"],
        "sequence": int(row["sequence"]),
        "summary": row["summary"],
        "key_facts": json.loads(row["key_facts_json"]),
        "source_refs": json.loads(row["source_refs_json"]),
        "open_questions": json.loads(row["open_questions_json"]),
        "turn_count": int(row["turn_count"]),
        "created_at": row["created_at"],
    }


def _row_to_vault_edit(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "vault_root": row["vault_root"],
        "note_path": row["note_path"],
        "operation": row["operation"],
        "previous_hash": row["previous_hash"],
        "new_hash": row["new_hash"],
        "previous_content": row["previous_content"],
        "backup_path": row["backup_path"],
        "source_refs": json.loads(row["source_refs_json"]),
        "justification": row["justification"],
        "verified": bool(row["verified"]),
        "created_at": row["created_at"],
    }


class SQLiteKnowledgeRepository:
    """Persist Knowledge sessions, checkpoints, and verifiable vault edits."""

    def __init__(self, db: SQLiteDatabase) -> None:
        self.db = db

    def save_session(self, session: dict[str, Any]) -> dict[str, Any]:
        now = utc_now().isoformat()
        payload = {
            "id": str(session.get("id") or make_id("knw")),
            "topic": str(session["topic"]).strip(),
            "status": str(session.get("status") or "active"),
            "running_summary": str(session.get("running_summary") or ""),
            "open_questions": list(session.get("open_questions") or []),
            "metadata": dict(session.get("metadata") or {}),
            "created_at": str(session.get("created_at") or now),
            "updated_at": str(session.get("updated_at") or now),
        }
        if not payload["topic"]:
            raise ValueError("Knowledge session topic is required")
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO knowledge_sessions (
                    id, topic, status, running_summary, open_questions_json,
                    metadata_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    topic = excluded.topic,
                    status = excluded.status,
                    running_summary = excluded.running_summary,
                    open_questions_json = excluded.open_questions_json,
                    metadata_json = excluded.metadata_json,
                    updated_at = excluded.updated_at
                """,
                (
                    payload["id"],
                    payload["topic"],
                    payload["status"],
                    payload["running_summary"],
                    json.dumps(payload["open_questions"], ensure_ascii=False),
                    json.dumps(payload["metadata"], ensure_ascii=False),
                    payload["created_at"],
                    payload["updated_at"],
                ),
            )
            row = conn.execute(
                "SELECT * FROM knowledge_sessions WHERE id = ?",
                (payload["id"],),
            ).fetchone()
        assert row is not None
        return _row_to_session(row)

    def get_session(self, session_id: str) -> dict[str, Any] | None:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM knowledge_sessions WHERE id = ?",
                (session_id,),
            ).fetchone()
        return _row_to_session(row) if row else None

    def list_sessions(
        self, *, status: str | None = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        with self.db.connect() as conn:
            if status is not None:
                rows = conn.execute(
                    "SELECT * FROM knowledge_sessions WHERE status = ? ORDER BY updated_at DESC LIMIT ?",
                    (status, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM knowledge_sessions ORDER BY updated_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [_row_to_session(row) for row in rows]

    def save_checkpoint(self, checkpoint: dict[str, Any]) -> dict[str, Any]:
        payload = {
            "id": str(checkpoint.get("id") or make_id("chk")),
            "session_id": str(checkpoint["session_id"]),
            "sequence": int(checkpoint["sequence"]),
            "summary": str(checkpoint["summary"]).strip(),
            "key_facts": list(checkpoint.get("key_facts") or []),
            "source_refs": list(checkpoint.get("source_refs") or []),
            "open_questions": list(checkpoint.get("open_questions") or []),
            "turn_count": int(checkpoint.get("turn_count") or 0),
            "created_at": str(checkpoint.get("created_at") or utc_now().isoformat()),
        }
        if not payload["summary"]:
            raise ValueError("Checkpoint summary is required")
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO knowledge_checkpoints (
                    id, session_id, sequence, summary, key_facts_json,
                    source_refs_json, open_questions_json, turn_count, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    summary = excluded.summary,
                    key_facts_json = excluded.key_facts_json,
                    source_refs_json = excluded.source_refs_json,
                    open_questions_json = excluded.open_questions_json,
                    turn_count = excluded.turn_count
                """,
                (
                    payload["id"],
                    payload["session_id"],
                    payload["sequence"],
                    payload["summary"],
                    json.dumps(payload["key_facts"], ensure_ascii=False),
                    json.dumps(payload["source_refs"], ensure_ascii=False),
                    json.dumps(payload["open_questions"], ensure_ascii=False),
                    payload["turn_count"],
                    payload["created_at"],
                ),
            )
            row = conn.execute(
                "SELECT * FROM knowledge_checkpoints WHERE id = ?",
                (payload["id"],),
            ).fetchone()
        assert row is not None
        return _row_to_checkpoint(row)

    def list_checkpoints(self, session_id: str) -> list[dict[str, Any]]:
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM knowledge_checkpoints WHERE session_id = ? ORDER BY sequence ASC",
                (session_id,),
            ).fetchall()
        return [_row_to_checkpoint(row) for row in rows]

    def list_all_checkpoints(self, *, limit: int = 200) -> list[dict[str, Any]]:
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM knowledge_checkpoints ORDER BY created_at DESC, sequence DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [_row_to_checkpoint(row) for row in rows]

    def record_vault_edit(self, record: dict[str, Any]) -> dict[str, Any]:
        payload = {
            "id": str(record.get("id") or make_id("ved")),
            "vault_root": str(record["vault_root"]),
            "note_path": str(record["note_path"]),
            "operation": str(record["operation"]),
            "previous_hash": record.get("previous_hash"),
            "new_hash": str(record["new_hash"]),
            "previous_content": record.get("previous_content"),
            "backup_path": record.get("backup_path"),
            "source_refs": list(record.get("source_refs") or []),
            "justification": str(record.get("justification") or ""),
            "verified": bool(record.get("verified", True)),
            "created_at": str(record.get("created_at") or utc_now().isoformat()),
        }
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO vault_edit_history (
                    id, vault_root, note_path, operation, previous_hash, new_hash,
                    previous_content, backup_path, source_refs_json, justification,
                    verified, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload["id"],
                    payload["vault_root"],
                    payload["note_path"],
                    payload["operation"],
                    payload["previous_hash"],
                    payload["new_hash"],
                    payload["previous_content"],
                    payload["backup_path"],
                    json.dumps(payload["source_refs"], ensure_ascii=False),
                    payload["justification"],
                    int(payload["verified"]),
                    payload["created_at"],
                ),
            )
            row = conn.execute(
                "SELECT * FROM vault_edit_history WHERE id = ?",
                (payload["id"],),
            ).fetchone()
        assert row is not None
        return _row_to_vault_edit(row)

    def get_vault_edit(self, edit_id: str) -> dict[str, Any] | None:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM vault_edit_history WHERE id = ?",
                (edit_id,),
            ).fetchone()
        return _row_to_vault_edit(row) if row else None

    def list_vault_edits(
        self,
        *,
        vault_root: str | None = None,
        note_path: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if vault_root is not None:
            clauses.append("vault_root = ?")
            params.append(vault_root)
        if note_path is not None:
            clauses.append("note_path = ?")
            params.append(note_path)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        with self.db.connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM vault_edit_history {where} ORDER BY created_at DESC, rowid DESC LIMIT ?",
                tuple(params),
            ).fetchall()
        return [_row_to_vault_edit(row) for row in rows]
