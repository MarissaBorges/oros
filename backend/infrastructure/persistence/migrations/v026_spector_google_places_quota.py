"""Add Google Places Zero-Cost quota, usage ledger, daily caps, and financial circuit state tables."""

from __future__ import annotations

import sqlite3

from ..database import Migration


def apply(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS google_places_quota (
            billing_account_ref TEXT NOT NULL,
            sku_id TEXT NOT NULL,
            billing_period TEXT NOT NULL,
            free_limit INTEGER,
            internal_limit INTEGER,
            reserved INTEGER NOT NULL DEFAULT 0,
            consumed INTEGER NOT NULL DEFAULT 0,
            uncertain INTEGER NOT NULL DEFAULT 0,
            external_consumed INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (billing_account_ref, sku_id, billing_period)
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS google_places_usage_ledger (
            id TEXT PRIMARY KEY,
            reservation_id TEXT UNIQUE NOT NULL,
            billing_account_ref TEXT NOT NULL,
            sku_id TEXT NOT NULL,
            billing_period TEXT NOT NULL,
            endpoint TEXT NOT NULL,
            field_mask TEXT NOT NULL DEFAULT '',
            units INTEGER NOT NULL DEFAULT 1,
            status TEXT NOT NULL,
            search_id TEXT,
            http_status INTEGER,
            estimated_cost_usd REAL NOT NULL DEFAULT 0.0,
            reason TEXT,
            created_at TEXT NOT NULL,
            finalized_at TEXT
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_gp_ledger_period ON google_places_usage_ledger(billing_account_ref, sku_id, billing_period, status)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_gp_ledger_search ON google_places_usage_ledger(search_id)"
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS google_places_daily_usage (
            billing_account_ref TEXT NOT NULL,
            sku_id TEXT NOT NULL,
            billing_day TEXT NOT NULL,
            consumed INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (billing_account_ref, sku_id, billing_day)
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS google_places_circuit_state (
            billing_account_ref TEXT PRIMARY KEY,
            blocked INTEGER NOT NULL DEFAULT 0,
            reason TEXT NOT NULL DEFAULT '',
            detected_cost_usd REAL NOT NULL DEFAULT 0.0,
            updated_at TEXT NOT NULL
        )
        """
    )


MIGRATION_V026 = Migration(version=26, name="spector_google_places_quota", apply=apply)
