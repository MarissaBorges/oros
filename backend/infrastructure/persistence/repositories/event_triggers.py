"""SQLite persistence for the EVT-01 trigger registry."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from typing import Any

from backend.contracts.events import Event
from backend.contracts.event_triggers import EventTrigger

from ..database import SQLiteDatabase


class SQLiteEventTriggerRepository:
    def __init__(self, db: SQLiteDatabase) -> None:
        self.db = db

    def list(self) -> list[EventTrigger]:
        with self.db.connect() as conn:
            rows = conn.execute("SELECT definition_json FROM event_triggers ORDER BY id").fetchall()
        return [EventTrigger.model_validate(json.loads(row[0])) for row in rows]

    def get(self, trigger_id: str) -> EventTrigger | None:
        with self.db.connect() as conn:
            row = conn.execute("SELECT definition_json FROM event_triggers WHERE id = ?", (trigger_id,)).fetchone()
        return EventTrigger.model_validate(json.loads(row[0])) if row else None

    def save(self, trigger: EventTrigger) -> EventTrigger:
        definition = trigger.model_dump(mode="json")
        with self.db.transaction() as conn:
            existing = conn.execute("SELECT definition_json FROM event_triggers WHERE id = ?", (trigger.id,)).fetchone()
            if existing:
                previous = EventTrigger.model_validate(json.loads(existing[0]))
                definition["created_at"] = previous.created_at.isoformat()
            conn.execute(
                """INSERT INTO event_triggers(id, definition_json) VALUES (?, ?)
                   ON CONFLICT(id) DO UPDATE SET definition_json = excluded.definition_json""",
                (trigger.id, json.dumps(definition, ensure_ascii=False)),
            )
        return EventTrigger.model_validate(definition)

    def delete(self, trigger_id: str) -> bool:
        with self.db.transaction() as conn:
            return conn.execute("DELETE FROM event_triggers WHERE id = ?", (trigger_id,)).rowcount > 0

    def last_activation(self, trigger_id: str) -> datetime | None:
        with self.db.connect() as conn:
            row = conn.execute("SELECT last_activated_at FROM event_triggers WHERE id = ?", (trigger_id,)).fetchone()
        return datetime.fromisoformat(row[0]) if row and row[0] else None

    def deduplicated(self, trigger_id: str, key: str, since: datetime) -> bool:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM event_triggers WHERE id = ? AND last_dedup_key = ? AND last_dedup_at >= ?",
                (trigger_id, key, since.isoformat()),
            ).fetchone()
        return row is not None

    def mark_activation(self, trigger_id: str, key: str, at: datetime) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE event_triggers SET last_activated_at = ?, last_dedup_key = ?, last_dedup_at = ? WHERE id = ?",
                (at.isoformat(), key, at.isoformat(), trigger_id),
            )

    def reserve_activation(
        self,
        trigger_id: str,
        dedup_key: str,
        at: datetime,
        *,
        cooldown_seconds: int,
        deduplication_seconds: int,
        event: Event,
    ) -> tuple[bool, str]:
        """Atomically reserve cooldown/dedup and durable publication across processes."""
        with self.db.transaction() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT last_activated_at, last_dedup_key, last_dedup_at FROM event_triggers WHERE id = ?",
                (trigger_id,),
            ).fetchone()
            if row is None:
                return False, "trigger_not_found"
            if cooldown_seconds and row["last_activated_at"]:
                last = datetime.fromisoformat(row["last_activated_at"])
                if (at - last).total_seconds() < cooldown_seconds:
                    return False, "cooldown"
            if deduplication_seconds and row["last_dedup_key"] == dedup_key and row["last_dedup_at"]:
                last_dedup = datetime.fromisoformat(row["last_dedup_at"])
                if (at - last_dedup).total_seconds() < deduplication_seconds:
                    return False, "deduplication"
            conn.execute(
                "UPDATE event_triggers SET last_activated_at = ?, last_dedup_key = ?, last_dedup_at = ? WHERE id = ?",
                (at.isoformat(), dedup_key, at.isoformat(), trigger_id),
            )
            try:
                conn.execute(
                    "INSERT INTO event_activation_outbox(activation_id, trigger_id, event_json, created_at) VALUES (?, ?, ?, ?)",
                    (event.idempotency_key, trigger_id, json.dumps(event.model_dump(mode="json"), ensure_ascii=False), at.isoformat()),
                )
            except sqlite3.IntegrityError:
                return False, "duplicate_activation"
        return True, "authorized"

    def pending_activations(self, *, limit: int = 1000) -> list[Event]:
        bounded = max(1, min(int(limit), 2000))
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT event_json FROM event_activation_outbox WHERE published_at IS NULL ORDER BY created_at LIMIT ?",
                (bounded,),
            ).fetchall()
        return [Event.model_validate(json.loads(row[0])) for row in rows]

    def mark_activation_published(self, activation_id: str, at: datetime) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE event_activation_outbox SET published_at = COALESCE(published_at, ?) WHERE activation_id = ?",
                (at.isoformat(), activation_id),
            )
