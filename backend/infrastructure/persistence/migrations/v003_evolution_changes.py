"""Durable staged candidates for supervised evolution and rollback."""

from __future__ import annotations

import sqlite3

from ..database import Migration


def apply(conn: sqlite3.Connection) -> None:
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS evolution_change_sets (
            proposal_id TEXT PRIMARY KEY REFERENCES evolution_proposals(id),
            target_path TEXT NOT NULL,
            kind TEXT NOT NULL CHECK(kind IN ('prompt','config','file')),
            baseline_text TEXT NOT NULL,
            candidate_text TEXT NOT NULL,
            baseline_hash TEXT NOT NULL,
            candidate_hash TEXT NOT NULL,
            version_from TEXT,
            version_to TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
    """)


MIGRATION_V003 = Migration(version=3, name="evolution_change_sets", apply=apply)
