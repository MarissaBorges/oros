"""Persistent trigger registry and last-activation state for EVT-01."""

from __future__ import annotations

import sqlite3

from ..database import Migration


def apply(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS event_triggers (
            id TEXT PRIMARY KEY,
            definition_json TEXT NOT NULL,
            last_activated_at TEXT,
            last_dedup_key TEXT,
            last_dedup_at TEXT
        )
        """
    )


MIGRATION_V028 = Migration(version=28, name="event_triggers_evt01", apply=apply)
