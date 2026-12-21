"""Durable activation outbox and idempotent event execution state."""

from __future__ import annotations

import sqlite3

from ..database import Migration


def apply(conn: sqlite3.Connection) -> None:
    conn.execute(
        """CREATE TABLE IF NOT EXISTS event_activation_outbox (
            activation_id TEXT PRIMARY KEY,
            trigger_id TEXT NOT NULL,
            event_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            published_at TEXT
        )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS event_definitions (
            id TEXT PRIMARY KEY,
            version INTEGER NOT NULL,
            definition_json TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS event_system_state (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS event_executions (
            execution_id TEXT PRIMARY KEY,
            activation_id TEXT NOT NULL UNIQUE,
            event_id TEXT NOT NULL,
            event_version INTEGER NOT NULL,
            event_json TEXT NOT NULL,
            trace_id TEXT NOT NULL,
            owner_pid INTEGER,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            error TEXT
        )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS event_execution_modules (
            execution_id TEXT NOT NULL,
            ordinal INTEGER NOT NULL,
            module_id TEXT NOT NULL,
            status TEXT NOT NULL,
            result_json TEXT NOT NULL DEFAULT '{}',
            started_at TEXT,
            finished_at TEXT,
            error TEXT,
            PRIMARY KEY (execution_id, ordinal),
            FOREIGN KEY (execution_id) REFERENCES event_executions(execution_id) ON DELETE CASCADE
        )"""
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_event_executions_status ON event_executions(status, updated_at)")


MIGRATION_V029 = Migration(version=29, name="event_execution_evt02", apply=apply)
