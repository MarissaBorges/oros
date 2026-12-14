"""Add per-field evidence JSON and entity resolution alias/review tables."""

from __future__ import annotations

import sqlite3

from ..database import Migration


def _add_column_if_missing(
    conn: sqlite3.Connection, table: str, column: str, definition: str
) -> None:
    existing = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
    if column not in existing:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def apply(conn: sqlite3.Connection) -> None:
    _add_column_if_missing(
        conn, "spector_company", "field_attributes_json", "TEXT NOT NULL DEFAULT '{}'"
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS spector_entity_alias (
            id TEXT PRIMARY KEY,
            company_id TEXT NOT NULL,
            source_name TEXT NOT NULL,
            source_entity_id TEXT,
            alias_name TEXT NOT NULL,
            normalized_name TEXT NOT NULL,
            match_decision TEXT NOT NULL,
            match_score REAL NOT NULL,
            signals_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_spector_entity_alias_company ON spector_entity_alias(company_id)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_spector_entity_alias_source ON spector_entity_alias(source_name, source_entity_id)"
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS spector_entity_review (
            id TEXT PRIMARY KEY,
            candidate_a_json TEXT NOT NULL,
            candidate_b_json TEXT NOT NULL,
            decision TEXT NOT NULL,
            score REAL NOT NULL,
            reasons_json TEXT NOT NULL DEFAULT '[]',
            status TEXT NOT NULL DEFAULT 'pending',
            created_at TEXT NOT NULL,
            resolved_at TEXT
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_spector_entity_review_status ON spector_entity_review(status, decision)"
    )


MIGRATION_V025 = Migration(version=25, name="spector_business_evidence", apply=apply)
