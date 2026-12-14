"""Add review rating, active website verification, and website-offer qualification fields."""

from __future__ import annotations

import sqlite3

from ..database import Migration

_COMPANY_COLUMNS: tuple[tuple[str, str], ...] = (
    ("maps_rating", "REAL"),
    ("maps_reviews_count", "INTEGER"),
    ("website_status", "TEXT NOT NULL DEFAULT 'unknown'"),
    ("website_checked_at", "TEXT"),
    ("offer_eligible", "INTEGER NOT NULL DEFAULT 0"),
    ("offer_reason", "TEXT"),
)


def _add_column_if_missing(
    conn: sqlite3.Connection, table: str, column: str, definition: str
) -> None:
    existing = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
    if column not in existing:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def apply(conn: sqlite3.Connection) -> None:
    for col, definition in _COMPANY_COLUMNS:
        _add_column_if_missing(conn, "spector_company", col, definition)


MIGRATION_V024 = Migration(version=24, name="spector_website_reviews", apply=apply)
