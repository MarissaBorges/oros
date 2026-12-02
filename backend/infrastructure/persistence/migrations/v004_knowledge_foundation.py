"""SQLite schema for Knowledge Mode sessions, checkpoints, and verifiable vault edits."""

from __future__ import annotations

import sqlite3

from ..database import Migration


def apply(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS knowledge_sessions (
            id TEXT PRIMARY KEY,
            topic TEXT NOT NULL,
            status TEXT NOT NULL,
            running_summary TEXT NOT NULL DEFAULT '',
            open_questions_json TEXT NOT NULL DEFAULT '[]',
            metadata_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS knowledge_checkpoints (
            id TEXT PRIMARY KEY,
            session_id TEXT NOT NULL REFERENCES knowledge_sessions(id) ON DELETE CASCADE,
            sequence INTEGER NOT NULL,
            summary TEXT NOT NULL,
            key_facts_json TEXT NOT NULL DEFAULT '[]',
            source_refs_json TEXT NOT NULL DEFAULT '[]',
            open_questions_json TEXT NOT NULL DEFAULT '[]',
            turn_count INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            UNIQUE(session_id, sequence)
        );

        CREATE TABLE IF NOT EXISTS vault_edit_history (
            id TEXT PRIMARY KEY,
            vault_root TEXT NOT NULL,
            note_path TEXT NOT NULL,
            operation TEXT NOT NULL,
            previous_hash TEXT,
            new_hash TEXT NOT NULL,
            previous_content TEXT,
            backup_path TEXT,
            source_refs_json TEXT NOT NULL DEFAULT '[]',
            justification TEXT NOT NULL DEFAULT '',
            verified INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_knowledge_checkpoints_session
            ON knowledge_checkpoints(session_id, sequence);
        CREATE INDEX IF NOT EXISTS idx_vault_history_path
            ON vault_edit_history(vault_root, note_path, created_at);
        """
    )


MIGRATION_V004 = Migration(version=4, name="knowledge_foundation", apply=apply)
