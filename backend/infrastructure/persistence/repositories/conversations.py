"""SQLite repository for persistent conversation sessions and messages."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from backend.contracts.common import make_id, utc_now

from ..database import SQLiteDatabase


class SQLiteConversationRepository:
    def __init__(self, db: SQLiteDatabase) -> None:
        self.db = db

    def create_session(
        self,
        title: str,
        *,
        session_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        sid = session_id or make_id("ses")
        now = utc_now().isoformat()
        meta = dict(metadata or {})
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO sessions (id, title, metadata_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (sid, title.strip() or "Sessão O.R.O.S.", json.dumps(meta, ensure_ascii=False), now, now),
            )
        return {
            "id": sid,
            "title": title.strip() or "Sessão O.R.O.S.",
            "metadata": meta,
            "created_at": now,
            "updated_at": now,
        }

    def get_session(self, session_id: str) -> dict[str, Any] | None:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT id, title, metadata_json, created_at, updated_at FROM sessions WHERE id = ?",
                (session_id,),
            ).fetchone()
            if row is None:
                return None
            return {
                "id": row["id"],
                "title": row["title"],
                "metadata": json.loads(row["metadata_json"]),
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            }

    def list_sessions(self, *, limit: int = 50) -> list[dict[str, Any]]:
        bounded = max(1, min(int(limit), 500))
        with self.db.connect() as conn:
            rows = conn.execute(
                """
                SELECT id, title, metadata_json, created_at, updated_at
                FROM sessions
                ORDER BY updated_at DESC, rowid DESC
                LIMIT ?
                """,
                (bounded,),
            ).fetchall()
            return [
                {
                    "id": row["id"],
                    "title": row["title"],
                    "metadata": json.loads(row["metadata_json"]),
                    "created_at": row["created_at"],
                    "updated_at": row["updated_at"],
                }
                for row in rows
            ]

    def add_message(
        self,
        session_id: str,
        role: str,
        content: str,
        *,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        msg_id = make_id("msg")
        now = utc_now().isoformat()
        meta = dict(metadata or {})
        try:
            with self.db.transaction() as conn:
                conn.execute(
                    """
                    INSERT INTO conversation_messages (id, session_id, role, content, metadata_json, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (msg_id, session_id, role, content, json.dumps(meta, ensure_ascii=False), now),
                )
                conn.execute(
                    "UPDATE sessions SET updated_at = ? WHERE id = ?",
                    (now, session_id),
                )
        except sqlite3.IntegrityError as exc:
            raise KeyError(f"Session '{session_id}' not found") from exc
        return {
            "id": msg_id,
            "session_id": session_id,
            "role": role,
            "content": content,
            "metadata": meta,
            "created_at": now,
        }

    def get_messages(self, session_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
        bounded = max(1, min(int(limit), 1000))
        with self.db.connect() as conn:
            rows = conn.execute(
                """
                SELECT id, session_id, role, content, metadata_json, created_at
                FROM conversation_messages
                WHERE session_id = ?
                ORDER BY created_at ASC, rowid ASC
                LIMIT ?
                """,
                (session_id, bounded),
            ).fetchall()
            return [
                {
                    "id": row["id"],
                    "session_id": row["session_id"],
                    "role": row["role"],
                    "content": row["content"],
                    "metadata": json.loads(row["metadata_json"]),
                    "created_at": row["created_at"],
                }
                for row in rows
            ]
