"""SQLite repository for persistent configuration overrides."""

from __future__ import annotations

import json
from typing import Any

from backend.contracts.common import utc_now

from ..database import SQLiteDatabase


class SQLiteConfigRepository:
    def __init__(self, db: SQLiteDatabase) -> None:
        self.db = db

    def set_override(
        self, key: str, value: Any, *, updated_by: str = "system"
    ) -> None:
        now = utc_now().isoformat()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO config_overrides (key, value_json, updated_by, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value_json = excluded.value_json,
                    updated_by = excluded.updated_by,
                    updated_at = excluded.updated_at
                """,
                (key.strip(), json.dumps(value, ensure_ascii=False), updated_by, now),
            )

    def get_override(self, key: str) -> Any | None:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT value_json FROM config_overrides WHERE key = ?",
                (key.strip(),),
            ).fetchone()
            return json.loads(row["value_json"]) if row else None

    def list_overrides(self) -> dict[str, Any]:
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT key, value_json FROM config_overrides ORDER BY key ASC"
            ).fetchall()
            return {row["key"]: json.loads(row["value_json"]) for row in rows}

    def delete_override(self, key: str) -> bool:
        with self.db.transaction() as conn:
            cur = conn.execute(
                "DELETE FROM config_overrides WHERE key = ?",
                (key.strip(),),
            )
            return cur.rowcount > 0
