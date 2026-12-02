"""SQLite repository for persistent execution audit logs."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from backend.contracts.common import make_id, utc_now

from ..database import SQLiteDatabase


def _row_to_log(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "task_id": row["task_id"],
        "correlation_id": row["correlation_id"],
        "component": row["component"],
        "action": row["action"],
        "status": row["status"],
        "details": json.loads(row["details_json"]),
        "created_at": row["created_at"],
    }


class SQLiteExecutionLogRepository:
    def __init__(self, db: SQLiteDatabase) -> None:
        self.db = db

    def record(
        self,
        *,
        component: str,
        action: str,
        status: str,
        task_id: str | None = None,
        correlation_id: str | None = None,
        details: dict[str, Any] | None = None,
        log_id: str | None = None,
    ) -> dict[str, Any]:
        lid = log_id or make_id("xlog")
        now = utc_now().isoformat()
        payload = dict(details or {})
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO execution_logs (
                    id, task_id, correlation_id, component, action, status, details_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    lid,
                    task_id,
                    correlation_id,
                    component,
                    action,
                    status,
                    json.dumps(payload, ensure_ascii=False),
                    now,
                ),
            )
        return {
            "id": lid,
            "task_id": task_id,
            "correlation_id": correlation_id,
            "component": component,
            "action": action,
            "status": status,
            "details": payload,
            "created_at": now,
        }

    def list_by_task(self, task_id: str) -> list[dict[str, Any]]:
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM execution_logs WHERE task_id = ? ORDER BY created_at ASC, rowid ASC",
                (task_id,),
            ).fetchall()
            return [_row_to_log(row) for row in rows]

    def list_by_correlation(self, correlation_id: str) -> list[dict[str, Any]]:
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM execution_logs WHERE correlation_id = ? ORDER BY created_at ASC, rowid ASC",
                (correlation_id,),
            ).fetchall()
            return [_row_to_log(row) for row in rows]

    def list_recent(self, *, limit: int = 100) -> list[dict[str, Any]]:
        bounded = max(1, min(int(limit), 1000))
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM execution_logs ORDER BY created_at DESC, rowid DESC LIMIT ?",
                (bounded,),
            ).fetchall()
            return [_row_to_log(row) for row in rows]
