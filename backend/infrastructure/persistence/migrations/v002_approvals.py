"""Persistent, single-use approvals for the execution gateway."""

from __future__ import annotations

import sqlite3

from ..database import Migration


def apply(conn: sqlite3.Connection) -> None:
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS action_approvals (
            id TEXT PRIMARY KEY,
            fingerprint TEXT NOT NULL,
            action_name TEXT NOT NULL,
            task_id TEXT NOT NULL,
            domain TEXT NOT NULL,
            level TEXT NOT NULL,
            arguments_json TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('pending','approved','consumed','rejected')),
            requested_at REAL NOT NULL,
            expires_at REAL NOT NULL,
            approved_by TEXT,
            resolved_at REAL
        );
        CREATE INDEX IF NOT EXISTS idx_action_approvals_status ON action_approvals(status, expires_at);
    """)


MIGRATION_V002 = Migration(version=2, name="action_approvals", apply=apply)
