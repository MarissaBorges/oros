"""Conversation attendance mode controls and automation pause tracking."""

from __future__ import annotations

import sqlite3

from ..database import Migration


def apply(conn: sqlite3.Connection) -> None:
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS spector_conversation_control (
      conversation_id TEXT PRIMARY KEY REFERENCES spector_conversation(id) ON DELETE RESTRICT,
      attendance_mode TEXT NOT NULL DEFAULT 'approve_each' CHECK(attendance_mode IN ('auto_authorized','approve_each','human_only')),
      automation_paused INTEGER NOT NULL DEFAULT 0 CHECK(automation_paused IN (0,1)),
      pause_reason TEXT NOT NULL DEFAULT '',
      auto_replies_sent INTEGER NOT NULL DEFAULT 0 CHECK(auto_replies_sent >= 0),
      last_intent TEXT,
      updated_at TEXT NOT NULL
    );
    """)


MIGRATION_V015 = Migration(version=15, name="spector_conversations", apply=apply)
