"""SQLite repository for versioned prompts (Section 3.3 & 6.5)."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from backend.contracts.common import make_id, utc_now

from ..database import SQLiteDatabase


def _row_to_prompt(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "prompt_name": row["prompt_name"],
        "version": row["version"],
        "content": row["content"],
        "origin": row["origin"],
        "justification": row["justification"],
        "tests_run": json.loads(row["tests_run_json"]),
        "evaluation_result": json.loads(row["evaluation_result_json"]),
        "active": bool(row["active"]),
        "created_at": row["created_at"],
    }


class SQLitePromptVersionRepository:
    def __init__(self, db: SQLiteDatabase) -> None:
        self.db = db

    def save_version(
        self,
        *,
        prompt_name: str,
        version: str,
        content: str,
        origin: str,
        justification: str = "",
        tests_run: list[str] | None = None,
        evaluation_result: dict[str, Any] | None = None,
        active: bool = False,
        version_id: str | None = None,
    ) -> dict[str, Any]:
        pid = version_id or make_id("prm")
        now = utc_now().isoformat()
        tests = list(tests_run or [])
        eval_res = dict(evaluation_result or {})
        with self.db.transaction() as conn:
            if active:
                conn.execute(
                    "UPDATE prompt_versions SET active = 0 WHERE prompt_name = ?",
                    (prompt_name,),
                )
            conn.execute(
                """
                INSERT OR REPLACE INTO prompt_versions (
                    id, prompt_name, version, content, origin, justification,
                    tests_run_json, evaluation_result_json, active, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pid,
                    prompt_name,
                    version,
                    content,
                    origin,
                    justification,
                    json.dumps(tests, ensure_ascii=False),
                    json.dumps(eval_res, ensure_ascii=False),
                    int(active),
                    now,
                ),
            )
            row = conn.execute(
                "SELECT * FROM prompt_versions WHERE prompt_name = ? AND version = ?",
                (prompt_name, version),
            ).fetchone()
            assert row is not None
            return _row_to_prompt(row)

    def get_active(self, prompt_name: str) -> dict[str, Any] | None:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM prompt_versions WHERE prompt_name = ? AND active = 1 LIMIT 1",
                (prompt_name,),
            ).fetchone()
            return _row_to_prompt(row) if row else None

    def list_versions(self, prompt_name: str) -> list[dict[str, Any]]:
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM prompt_versions WHERE prompt_name = ? ORDER BY created_at ASC, rowid ASC",
                (prompt_name,),
            ).fetchall()
            return [_row_to_prompt(row) for row in rows]

    def activate_version(self, prompt_name: str, version: str) -> dict[str, Any]:
        with self.db.transaction() as conn:
            target = conn.execute(
                "SELECT * FROM prompt_versions WHERE prompt_name = ? AND version = ?",
                (prompt_name, version),
            ).fetchone()
            if target is None:
                raise KeyError(f"Prompt '{prompt_name}' version '{version}' not found")
            conn.execute(
                "UPDATE prompt_versions SET active = 0 WHERE prompt_name = ?",
                (prompt_name,),
            )
            conn.execute(
                "UPDATE prompt_versions SET active = 1 WHERE prompt_name = ? AND version = ?",
                (prompt_name, version),
            )
            updated = conn.execute(
                "SELECT * FROM prompt_versions WHERE prompt_name = ? AND version = ?",
                (prompt_name, version),
            ).fetchone()
            assert updated is not None
            return _row_to_prompt(updated)

    def deactivate_all(self, prompt_name: str) -> None:
        with self.db.transaction() as conn:
            conn.execute("UPDATE prompt_versions SET active = 0 WHERE prompt_name = ?", (prompt_name,))
