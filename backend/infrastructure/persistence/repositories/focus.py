"""SQLite repository for FocusObjective contracts."""

from __future__ import annotations

import json
import sqlite3

from backend.contracts.focus import FocusObjective, FocusStatus

from ..database import SQLiteDatabase


def _row_to_objective(row: sqlite3.Row) -> FocusObjective:
    return FocusObjective.model_validate(
        {
            "id": row["id"],
            "description": row["description"],
            "deadline": row["deadline"],
            "priority": row["priority"],
            "status": row["status"],
            "steps": json.loads(row["steps_json"]),
            "next_action": row["next_action"],
            "progress": row["progress"],
            "blockers": json.loads(row["blockers_json"]),
            "history": json.loads(row["history_json"]),
            "change_justifications": json.loads(row["change_justifications_json"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
    )


class SQLiteFocusObjectiveRepository:
    def __init__(self, db: SQLiteDatabase) -> None:
        self.db = db

    def save(self, objective: FocusObjective) -> FocusObjective:
        validated = FocusObjective.model_validate(objective)
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO focus_objectives (
                    id, description, deadline, priority, status, steps_json,
                    next_action, progress, blockers_json, history_json,
                    change_justifications_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    validated.id,
                    validated.description,
                    validated.deadline.isoformat() if validated.deadline else None,
                    validated.priority,
                    validated.status.value,
                    json.dumps([s.model_dump(mode="json") for s in validated.steps], ensure_ascii=False),
                    validated.next_action,
                    validated.progress,
                    json.dumps(validated.blockers, ensure_ascii=False),
                    json.dumps(validated.history, ensure_ascii=False),
                    json.dumps(validated.change_justifications, ensure_ascii=False),
                    validated.created_at.isoformat(),
                    validated.updated_at.isoformat(),
                ),
            )
        return validated

    def get(self, objective_id: str) -> FocusObjective | None:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM focus_objectives WHERE id = ?",
                (objective_id,),
            ).fetchone()
            return _row_to_objective(row) if row else None

    def list_active(self) -> list[FocusObjective]:
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM focus_objectives WHERE status = ? ORDER BY priority ASC, created_at ASC",
                (FocusStatus.ACTIVE.value,),
            ).fetchall()
            return [_row_to_objective(row) for row in rows]

    def list_all(self) -> list[FocusObjective]:
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM focus_objectives ORDER BY priority ASC, created_at ASC"
            ).fetchall()
            return [_row_to_objective(row) for row in rows]
