"""SQLite repository for Task contracts, evidences, and state transition history."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from backend.contracts.common import utc_now
from backend.contracts.tasks import Task, TaskState

from ..database import SQLiteDatabase
from .evidence import insert_evidence_row, row_to_evidence

_RECOVERABLE_STATES = (
    TaskState.CREATED.value,
    TaskState.QUEUED.value,
    TaskState.PLANNING.value,
    TaskState.AWAITING_APPROVAL.value,
    TaskState.RUNNING.value,
    TaskState.PAUSED.value,
    TaskState.BLOCKED.value,
)


def _row_to_task(conn: sqlite3.Connection, row: sqlite3.Row) -> Task:
    ev_rows = conn.execute(
        "SELECT * FROM evidences WHERE task_id = ? ORDER BY timestamp ASC, rowid ASC",
        (row["id"],),
    ).fetchall()
    evidences = [row_to_evidence(ev_row) for ev_row in ev_rows]
    return Task.model_validate(
        {
            "id": row["id"],
            "description": row["description"],
            "origin": row["origin"],
            "priority": row["priority"],
            "dependencies": json.loads(row["dependencies_json"]),
            "required_resources": json.loads(row["required_resources_json"]),
            "required_permissions": json.loads(row["required_permissions_json"]),
            "deadline": row["deadline"],
            "state": row["state"],
            "result": json.loads(row["result_json"]) if row["result_json"] is not None else None,
            "evidences": evidences,
            "parent_task_id": row["parent_task_id"],
            "session_id": row["session_id"],
            "correlation_id": row["correlation_id"],
            "metadata": json.loads(row["metadata_json"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
    )


class SQLiteTaskRepository:
    def __init__(self, db: SQLiteDatabase) -> None:
        self.db = db

    def save(self, task: Task) -> Task:
        validated = Task.model_validate(task)
        with self.db.transaction() as conn:
            existing = conn.execute(
                "SELECT state FROM tasks WHERE id = ?",
                (validated.id,),
            ).fetchone()
            conn.execute(
                """
                INSERT OR REPLACE INTO tasks (
                    id, description, origin, priority, dependencies_json,
                    required_resources_json, required_permissions_json, deadline,
                    state, result_json, parent_task_id, session_id, correlation_id,
                    metadata_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    validated.id,
                    validated.description,
                    validated.origin,
                    validated.priority,
                    json.dumps(validated.dependencies, ensure_ascii=False),
                    json.dumps(validated.required_resources, ensure_ascii=False),
                    json.dumps([p.value for p in validated.required_permissions], ensure_ascii=False),
                    validated.deadline.isoformat() if validated.deadline else None,
                    validated.state.value,
                    json.dumps(validated.result, ensure_ascii=False)
                    if validated.result is not None
                    else None,
                    validated.parent_task_id,
                    validated.session_id,
                    validated.correlation_id,
                    json.dumps(validated.metadata, ensure_ascii=False),
                    validated.created_at.isoformat(),
                    validated.updated_at.isoformat(),
                ),
            )
            for ev in validated.evidences:
                if ev.task_id is None:
                    ev = ev.model_copy(update={"task_id": validated.id})
                insert_evidence_row(conn, ev)
            if existing is None:
                conn.execute(
                    """
                    INSERT INTO task_state_history (task_id, from_state, to_state, reason, changed_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        validated.id,
                        None,
                        validated.state.value,
                        "task_created",
                        validated.updated_at.isoformat(),
                    ),
                )
        return validated

    def get(self, task_id: str) -> Task | None:
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            return _row_to_task(conn, row) if row else None

    def list_by_state(self, state: TaskState) -> list[Task]:
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM tasks WHERE state = ? ORDER BY priority ASC, created_at ASC",
                (state.value,),
            ).fetchall()
            return [_row_to_task(conn, row) for row in rows]

    def list_all(self, *, limit: int = 100) -> list[Task]:
        bounded = max(1, min(int(limit), 1000))
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM tasks ORDER BY created_at DESC, rowid DESC LIMIT ?",
                (bounded,),
            ).fetchall()
            return [_row_to_task(conn, row) for row in rows]

    def list_recoverable(self) -> list[Task]:
        placeholders = ",".join("?" for _ in _RECOVERABLE_STATES)
        with self.db.connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM tasks WHERE state IN ({placeholders}) ORDER BY priority ASC, created_at ASC",
                _RECOVERABLE_STATES,
            ).fetchall()
            return [_row_to_task(conn, row) for row in rows]

    def update_metadata(self, task_id: str, patch: dict[str, Any]) -> Task:
        with self.db.transaction() as conn:
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if row is None:
                raise KeyError(f"Task '{task_id}' not found")
            current = _row_to_task(conn, row)
            merged_meta = dict(current.metadata)
            merged_meta.update(patch)
            now = utc_now()
            payload = current.model_dump(mode="python")
            payload["metadata"] = merged_meta
            payload["updated_at"] = now
            updated = Task.model_validate(payload)
            conn.execute(
                "UPDATE tasks SET metadata_json = ?, updated_at = ? WHERE id = ?",
                (
                    json.dumps(updated.metadata, ensure_ascii=False),
                    updated.updated_at.isoformat(),
                    updated.id,
                ),
            )
            return updated

    def transition_state(
        self,
        task_id: str,
        new_state: TaskState,
        *,
        reason: str = "",
        result: dict[str, Any] | None = None,
        expected_from_state: TaskState | None = None,
    ) -> Task:
        with self.db.transaction() as conn:
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if row is None:
                raise KeyError(f"Task '{task_id}' not found")
            current = _row_to_task(conn, row)
            if expected_from_state is not None and current.state != expected_from_state:
                raise ValueError(
                    f"Task '{task_id}' is in state '{current.state.value}', expected '{expected_from_state.value}'"
                )
            now = utc_now()
            payload = current.model_dump(mode="python")
            payload["state"] = new_state
            payload["updated_at"] = now
            if result is not None:
                payload["result"] = result
            updated = Task.model_validate(payload)
            cursor = conn.execute(
                """
                UPDATE tasks
                SET state = ?, result_json = ?, updated_at = ?
                WHERE id = ? AND state = ?
                """,
                (
                    updated.state.value,
                    json.dumps(updated.result, ensure_ascii=False)
                    if updated.result is not None
                    else None,
                    updated.updated_at.isoformat(),
                    updated.id,
                    current.state.value,
                ),
            )
            if cursor.rowcount != 1:
                raise ValueError(f"Concurrent state transition conflict on task '{task_id}'")
            conn.execute(
                """
                INSERT INTO task_state_history (task_id, from_state, to_state, reason, changed_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    updated.id,
                    current.state.value,
                    updated.state.value,
                    reason,
                    now.isoformat(),
                ),
            )
            return updated

    def state_history(self, task_id: str) -> list[dict[str, Any]]:
        with self.db.connect() as conn:
            rows = conn.execute(
                """
                SELECT task_id, from_state, to_state, reason, changed_at
                FROM task_state_history
                WHERE task_id = ?
                ORDER BY id ASC
                """,
                (task_id,),
            ).fetchall()
            return [
                {
                    "task_id": row["task_id"],
                    "from_state": row["from_state"],
                    "to_state": row["to_state"],
                    "reason": row["reason"],
                    "changed_at": row["changed_at"],
                }
                for row in rows
            ]
