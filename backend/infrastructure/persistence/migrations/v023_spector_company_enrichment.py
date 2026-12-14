"""Add corporate enrichment fields to spector_company and geo filters to spector_discovery_run."""

from __future__ import annotations

import sqlite3

from ..database import Migration

_COMPANY_COLUMNS: tuple[tuple[str, str], ...] = (
    ("company_type", "TEXT"),
    ("legal_nature", "TEXT"),
    ("company_size", "TEXT"),
    ("tax_regime", "TEXT"),
    ("share_capital", "REAL"),
    ("revenue_info", "TEXT"),
    ("revenue_source", "TEXT"),
    ("employee_count_info", "TEXT"),
    ("employee_count_source", "TEXT"),
    ("owner_full_name", "TEXT"),
    ("partners_json", "TEXT NOT NULL DEFAULT '[]'"),
    ("cnae_main", "TEXT"),
    ("cnae_description", "TEXT"),
    ("registration_status", "TEXT"),
    ("founded_at", "TEXT"),
    ("maps_url", "TEXT"),
    ("maps_category", "TEXT"),
    ("enrichment_status", "TEXT NOT NULL DEFAULT 'pending'"),
    ("enrichment_sources_json", "TEXT NOT NULL DEFAULT '[]'"),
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
    _add_column_if_missing(
        conn, "spector_discovery_run", "filters_json", "TEXT NOT NULL DEFAULT '{}'"
    )


MIGRATION_V023 = Migration(version=23, name="spector_company_enrichment", apply=apply)
