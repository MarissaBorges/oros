"""SQLite persistence for event definitions and idempotent executions."""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime
from typing import Any

from backend.contracts.common import make_id, utc_now
from backend.contracts.event_execution import EventDefinition, ModuleResult

from ..database import SQLiteDatabase


class SQLiteEventExecutionRepository:
    def __init__(self, db: SQLiteDatabase) -> None:
        self.db = db

    def list_definitions(self) -> list[EventDefinition]:
        with self.db.connect() as conn:
            rows = conn.execute("SELECT definition_json FROM event_definitions ORDER BY id").fetchall()
        return [EventDefinition.model_validate(json.loads(row[0])) for row in rows]

    def get_definition(self, event_id: str) -> EventDefinition | None:
        with self.db.connect() as conn:
            row = conn.execute("SELECT definition_json FROM event_definitions WHERE id = ?", (event_id,)).fetchone()
        return EventDefinition.model_validate(json.loads(row[0])) if row else None

    def save_definition(self, event: EventDefinition) -> EventDefinition:
        with self.db.transaction() as conn:
            previous = conn.execute("SELECT definition_json FROM event_definitions WHERE id = ?", (event.id,)).fetchone()
            if previous:
                old = EventDefinition.model_validate(json.loads(previous[0]))
                event = event.model_copy(update={"version": old.version + 1, "created_at": old.created_at, "updated_at": utc_now()})
            payload = event.model_dump(mode="json")
            conn.execute(
                "INSERT INTO event_definitions(id, version, definition_json, updated_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET version=excluded.version, definition_json=excluded.definition_json, updated_at=excluded.updated_at",
                (event.id, event.version, json.dumps(payload, ensure_ascii=False), event.updated_at.isoformat()),
            )
        return event

    def create_definition(self, event: EventDefinition) -> EventDefinition:
        payload = event.model_dump(mode="json")
        with self.db.transaction() as conn:
            conn.execute(
                "INSERT INTO event_definitions(id, version, definition_json, updated_at) VALUES (?, ?, ?, ?)",
                (event.id, event.version, json.dumps(payload, ensure_ascii=False), event.updated_at.isoformat()),
            )
        return event

    def delete_definition(self, event_id: str) -> bool:
        with self.db.transaction() as conn:
            return conn.execute("DELETE FROM event_definitions WHERE id = ?", (event_id,)).rowcount > 0

    def seed_defaults(self, definitions: list[EventDefinition]) -> None:
        with self.db.transaction() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if conn.execute("SELECT 1 FROM event_system_state WHERE key='defaults_seeded'").fetchone():
                return
            for event in definitions:
                payload = event.model_dump(mode="json")
                conn.execute(
                    "INSERT OR IGNORE INTO event_definitions(id, version, definition_json, updated_at) VALUES (?, ?, ?, ?)",
                    (event.id, event.version, json.dumps(payload, ensure_ascii=False), event.updated_at.isoformat()),
                )
            conn.execute("INSERT INTO event_system_state(key, value) VALUES ('defaults_seeded', '1')")

    def claim_execution(self, activation_id: str, event: EventDefinition, trace_id: str) -> tuple[str, bool]:
        now = utc_now().isoformat()
        with self.db.transaction() as conn:
            conn.execute("BEGIN IMMEDIATE")
            existing = conn.execute("SELECT execution_id FROM event_executions WHERE activation_id = ?", (activation_id,)).fetchone()
            if existing:
                return str(existing[0]), False
            execution_id = make_id("exe")
            conn.execute(
                "INSERT INTO event_executions(execution_id, activation_id, event_id, event_version, event_json, trace_id, owner_pid, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)",
                (execution_id, activation_id, event.id, event.version, json.dumps(event.model_dump(mode="json"), ensure_ascii=False), trace_id, os.getpid(), now, now),
            )
            conn.executemany(
                "INSERT INTO event_execution_modules(execution_id, ordinal, module_id, status) VALUES (?, ?, ?, ?)",
                [(execution_id, index, item.id, "pending" if item.enabled else "skipped") for index, item in enumerate(event.modules)],
            )
        return execution_id, True

    def claim_recovery(self, activation_id: str) -> tuple[str, bool] | None:
        """Resume only executions that never crossed the persisted running boundary."""
        with self.db.transaction() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT execution_id, status, owner_pid FROM event_executions WHERE activation_id = ?", (activation_id,)).fetchone()
            if row is None:
                return None
            execution_id, status = str(row[0]), str(row[1])
            if status == "pending":
                if row["owner_pid"] and _process_alive(int(row["owner_pid"])):
                    return execution_id, False
                conn.execute("UPDATE event_executions SET owner_pid=?, updated_at=? WHERE execution_id=? AND status='pending'", (os.getpid(), utc_now().isoformat(), execution_id))
                return execution_id, True
            if status == "running" and row["owner_pid"] and _process_alive(int(row["owner_pid"])):
                return execution_id, False
            if status == "running":
                conn.execute("UPDATE event_execution_modules SET status='indeterminate', error='Interrupted while module outcome was unknown', finished_at=? WHERE execution_id=? AND status='running'", (utc_now().isoformat(), execution_id))
                conn.execute("UPDATE event_executions SET status='pending', owner_pid=?, error='Interrupted execution; uncertain modules were not retried', updated_at=? WHERE execution_id=?", (os.getpid(), utc_now().isoformat(), execution_id))
                return execution_id, True
            return execution_id, False

    def begin_execution(self, execution_id: str) -> bool:
        """Acquire the execution row once; stale in-flight modules become indeterminate."""
        now = utc_now().isoformat()
        with self.db.transaction() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT status, owner_pid FROM event_executions WHERE execution_id=?", (execution_id,)).fetchone()
            if row is None:
                return False
            status, owner_pid = str(row["status"]), row["owner_pid"]
            if status == "running":
                if owner_pid and int(owner_pid) != os.getpid() and _process_alive(int(owner_pid)):
                    return False
                if owner_pid and int(owner_pid) == os.getpid():
                    return False
                conn.execute("UPDATE event_execution_modules SET status='indeterminate', error='Interrupted while module outcome was unknown', finished_at=? WHERE execution_id=? AND status='running'", (now, execution_id))
            elif status != "pending":
                return False
            conn.execute("UPDATE event_executions SET status='running', owner_pid=?, updated_at=? WHERE execution_id=?", (os.getpid(), now, execution_id))
            return True

    def update_execution(self, execution_id: str, *, status: str, error: str | None = None) -> None:
        with self.db.transaction() as conn:
            conn.execute("UPDATE event_executions SET status=?, error=?, updated_at=? WHERE execution_id=?", (status, error, utc_now().isoformat(), execution_id))

    def update_module(self, execution_id: str, ordinal: int, result: ModuleResult) -> None:
        payload = result.model_dump(mode="json")
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE event_execution_modules SET status=?, result_json=?, started_at=?, finished_at=?, error=? WHERE execution_id=? AND ordinal=?",
                (result.status, json.dumps(payload, ensure_ascii=False), result.started_at.isoformat(), result.finished_at.isoformat(), "; ".join(result.errors) or None, execution_id, ordinal),
            )
            conn.execute("UPDATE event_executions SET updated_at=? WHERE execution_id=?", (utc_now().isoformat(), execution_id))

    def module_state(self, execution_id: str, ordinal: int, status: str, *, error: str | None = None) -> None:
        now = utc_now().isoformat()
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE event_execution_modules SET status=?, started_at=COALESCE(started_at, ?), error=? WHERE execution_id=? AND ordinal=?",
                (status, now, error, execution_id, ordinal),
            )
            if status in {"completed", "unavailable", "failed", "cancelled", "skipped", "indeterminate"}:
                conn.execute("UPDATE event_execution_modules SET finished_at=? WHERE execution_id=? AND ordinal=?", (now, execution_id, ordinal))
            conn.execute("UPDATE event_executions SET updated_at=? WHERE execution_id=?", (now, execution_id))

    def get_execution(self, execution_id: str) -> dict[str, Any] | None:
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM event_executions WHERE execution_id=?", (execution_id,)).fetchone()
            if row is None:
                return None
            modules = conn.execute("SELECT * FROM event_execution_modules WHERE execution_id=? ORDER BY ordinal", (execution_id,)).fetchall()
        return {
            "execution_id": row["execution_id"], "activation_id": row["activation_id"], "event_id": row["event_id"],
            "event_version": row["event_version"], "trace_id": row["trace_id"], "status": row["status"],
            "event": json.loads(row["event_json"]),
            "created_at": row["created_at"], "updated_at": row["updated_at"], "error": row["error"],
            "modules": [{"ordinal": item["ordinal"], "module_id": item["module_id"], "status": item["status"],
                         "result": json.loads(item["result_json"]), "error": item["error"]} for item in modules],
        }

    def get_by_activation(self, activation_id: str) -> dict[str, Any] | None:
        with self.db.connect() as conn:
            row = conn.execute("SELECT execution_id FROM event_executions WHERE activation_id=?", (activation_id,)).fetchone()
        return self.get_execution(str(row[0])) if row else None

    def list_pending_activations(self) -> list[str]:
        with self.db.connect() as conn:
            rows = conn.execute("SELECT activation_id FROM event_executions WHERE status='pending' ORDER BY created_at").fetchall()
        return [str(row[0]) for row in rows]

    def list_active_executions(self, *, owner_pid: int) -> list[str]:
        with self.db.connect() as conn:
            rows = conn.execute("SELECT execution_id FROM event_executions WHERE status IN ('pending', 'running') AND owner_pid=? ORDER BY created_at", (owner_pid,)).fetchall()
        return [str(row[0]) for row in rows]


def _process_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True
