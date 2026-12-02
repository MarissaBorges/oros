"""SQLite append-only repository for typed Events with idempotency deduplication."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any

from backend.contracts.events import Event

from ..database import SQLiteDatabase


def _row_to_event(row: sqlite3.Row) -> Event:
    return Event.model_validate(
        {
            "id": row["id"],
            "event_type": row["event_type"],
            "source": row["source"],
            "payload": json.loads(row["payload_json"]),
            "task_id": row["task_id"],
            "session_id": row["session_id"],
            "correlation_id": row["correlation_id"],
            "idempotency_key": row["idempotency_key"],
            "persistent": bool(row["persistent"]),
            "timestamp": row["timestamp"],
        }
    )


class SQLiteEventRepository:
    def __init__(self, db: SQLiteDatabase) -> None:
        self.db = db

    def append(self, event: Event) -> tuple[Event, bool]:
        validated = Event.model_validate(event)
        with self.db.transaction() as conn:
            if validated.idempotency_key:
                existing = conn.execute(
                    "SELECT * FROM events WHERE idempotency_key = ?",
                    (validated.idempotency_key,),
                ).fetchone()
                if existing is not None:
                    return _row_to_event(existing), False
            try:
                conn.execute(
                    """
                    INSERT INTO events (
                        id, event_type, source, payload_json, task_id, session_id,
                        correlation_id, idempotency_key, persistent, timestamp
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        validated.id,
                        validated.event_type,
                        validated.source,
                        json.dumps(validated.payload, ensure_ascii=False),
                        validated.task_id,
                        validated.session_id,
                        validated.correlation_id,
                        validated.idempotency_key,
                        int(validated.persistent),
                        validated.timestamp.astimezone(timezone.utc).isoformat(),
                    ),
                )
            except sqlite3.IntegrityError:
                if validated.idempotency_key:
                    existing = conn.execute(
                        "SELECT * FROM events WHERE idempotency_key = ?",
                        (validated.idempotency_key,),
                    ).fetchone()
                    if existing is not None:
                        return _row_to_event(existing), False
                raise
        return validated, True

    def exists_idempotency_key(self, idempotency_key: str) -> bool:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM events WHERE idempotency_key = ?",
                (idempotency_key,),
            ).fetchone()
            return row is not None

    def get(self, event_id: str) -> Event | None:
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
            return _row_to_event(row) if row else None

    def list_events(
        self,
        *,
        event_type: str | None = None,
        task_id: str | None = None,
        correlation_id: str | None = None,
        since: datetime | None = None,
        limit: int = 200,
    ) -> list[Event]:
        clauses: list[str] = []
        params: list[Any] = []
        if event_type:
            clauses.append("event_type = ?")
            params.append(event_type)
        if task_id:
            clauses.append("task_id = ?")
            params.append(task_id)
        if correlation_id:
            clauses.append("correlation_id = ?")
            params.append(correlation_id)
        if since is not None:
            since_utc = (
                since.replace(tzinfo=timezone.utc) if since.tzinfo is None else since.astimezone(timezone.utc)
            )
            clauses.append("timestamp >= ?")
            params.append(since_utc.isoformat())

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        bounded = max(1, min(int(limit), 2000))
        params.append(bounded)

        with self.db.connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM events {where_sql} ORDER BY timestamp ASC, rowid ASC LIMIT ?",
                params,
            ).fetchall()
            return [_row_to_event(row) for row in rows]
