"""Additive SQLite tables and service pricing columns for SPECTOR Opportunity Intelligence."""

from __future__ import annotations

import sqlite3

from ..database import Migration


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    existing = {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in existing:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def apply(conn: sqlite3.Connection) -> None:
    # Purely additive migration: preserves all existing WhatsApp/campaign/legacy tables & triggers.
    conn.execute(
        """CREATE TABLE IF NOT EXISTS spector_investigation_session (
            session_id TEXT PRIMARY KEY,
            query TEXT NOT NULL,
            city TEXT NOT NULL DEFAULT '',
            state TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL,
            provider_status_json TEXT NOT NULL DEFAULT '{}',
            metrics_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS spector_pain_report (
            id TEXT PRIMARY KEY,
            company_id TEXT NOT NULL,
            session_id TEXT,
            source TEXT NOT NULL,
            source_url TEXT,
            author_hash TEXT,
            rating REAL,
            published_at TEXT,
            raw_text_excerpt TEXT NOT NULL,
            content_hash TEXT NOT NULL,
            is_negative INTEGER NOT NULL DEFAULT 0,
            dedup_group_id TEXT,
            platform_bias_weight REAL NOT NULL DEFAULT 1.0,
            created_at TEXT NOT NULL
        )"""
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_spector_pain_report_company_session "
        "ON spector_pain_report(company_id, session_id)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_spector_pain_report_company_hash "
        "ON spector_pain_report(company_id, content_hash)"
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS spector_pain_cluster (
            id TEXT PRIMARY KEY,
            company_id TEXT NOT NULL,
            session_id TEXT,
            pain_key TEXT NOT NULL,
            title TEXT NOT NULL,
            category TEXT NOT NULL,
            report_count INTEGER NOT NULL DEFAULT 0,
            negative_count INTEGER NOT NULL DEFAULT 0,
            frequency_score REAL NOT NULL DEFAULT 0.0,
            recency_score REAL NOT NULL DEFAULT 0.0,
            severity_score REAL NOT NULL DEFAULT 0.0,
            temporal_recurrence_score REAL NOT NULL DEFAULT 0.0,
            corroboration_score REAL NOT NULL DEFAULT 0.0,
            resolution_status TEXT NOT NULL DEFAULT 'unknown',
            tech_feasibility_score REAL NOT NULL DEFAULT 0.0,
            confidence_score REAL NOT NULL DEFAULT 0.0,
            solvable_by_portfolio INTEGER NOT NULL DEFAULT 1,
            sources_json TEXT NOT NULL DEFAULT '{}',
            evidence_ids_json TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL
        )"""
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_spector_pain_cluster_company_session "
        "ON spector_pain_cluster(company_id, session_id)"
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS spector_competitor_benchmark (
            id TEXT PRIMARY KEY,
            company_id TEXT NOT NULL,
            session_id TEXT,
            competitor_name TEXT NOT NULL,
            competitor_url TEXT,
            is_target INTEGER NOT NULL DEFAULT 0,
            features_json TEXT NOT NULL DEFAULT '{}',
            collected_at TEXT NOT NULL
        )"""
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_spector_competitor_benchmark_company_session "
        "ON spector_competitor_benchmark(company_id, session_id)"
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS spector_opportunity_dossier (
            id TEXT PRIMARY KEY,
            company_id TEXT NOT NULL,
            session_id TEXT,
            priority TEXT NOT NULL,
            opportunity_score REAL NOT NULL DEFAULT 0.0,
            digital_maturity_score REAL NOT NULL DEFAULT 0.0,
            evidence_count INTEGER NOT NULL DEFAULT 0,
            score_breakdown_json TEXT NOT NULL DEFAULT '[]',
            economic_profile_json TEXT NOT NULL DEFAULT '{}',
            pain_summary_json TEXT NOT NULL DEFAULT '{}',
            diagnosis_text TEXT NOT NULL DEFAULT '',
            diagnosis_caveat TEXT NOT NULL DEFAULT '',
            recommended_service_id TEXT,
            recommended_solution_title TEXT NOT NULL DEFAULT '',
            setup_estimate_brl REAL,
            monthly_estimate_brl REAL,
            first_year_potential_brl REAL,
            commercial_strategy_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )"""
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_spector_opportunity_dossier_company_session "
        "ON spector_opportunity_dossier(company_id, session_id)"
    )

    _ensure_column(conn, "spector_service", "setup_price_min_brl", "REAL")
    _ensure_column(conn, "spector_service", "setup_price_max_brl", "REAL")
    _ensure_column(conn, "spector_service", "monthly_price_min_brl", "REAL")
    _ensure_column(conn, "spector_service", "monthly_price_max_brl", "REAL")
    _ensure_column(conn, "spector_service", "target_pain_keys_json", "TEXT NOT NULL DEFAULT '[]'")


MIGRATION_V030 = Migration(version=30, name="spector_opportunity_intelligence", apply=apply)
