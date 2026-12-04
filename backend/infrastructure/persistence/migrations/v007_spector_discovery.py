"""Persist bounded discovery runs, source queries and traceable candidate hits."""

from __future__ import annotations

import sqlite3

from ..database import Migration


def apply(conn: sqlite3.Connection) -> None:
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS spector_discovery_run (
      id TEXT PRIMARY KEY,
      campaign_id TEXT NOT NULL REFERENCES spector_campaign(id) ON DELETE RESTRICT,
      status TEXT NOT NULL CHECK(status IN ('ready','running','paused','completed','partial','cancelled')),
      max_queries INTEGER NOT NULL CHECK(max_queries BETWEEN 1 AND 20),
      max_candidates INTEGER NOT NULL CHECK(max_candidates BETWEEN 1 AND 100),
      candidate_count INTEGER NOT NULL DEFAULT 0 CHECK(candidate_count BETWEEN 0 AND 100),
      skipped_count INTEGER NOT NULL DEFAULT 0 CHECK(skipped_count >= 0),
      excluded_domains_json TEXT NOT NULL DEFAULT '[]',
      last_error TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS ix_spector_discovery_run_campaign ON spector_discovery_run(campaign_id,created_at);
    CREATE TABLE IF NOT EXISTS spector_discovery_query (
      id TEXT PRIMARY KEY,
      run_id TEXT NOT NULL REFERENCES spector_discovery_run(id) ON DELETE RESTRICT,
      position INTEGER NOT NULL CHECK(position >= 0),
      source_name TEXT NOT NULL, query_text TEXT NOT NULL,
      status TEXT NOT NULL CHECK(status IN ('pending','running','completed','failed')),
      attempts INTEGER NOT NULL DEFAULT 0 CHECK(attempts BETWEEN 0 AND 2),
      error TEXT, started_at TEXT, completed_at TEXT,
      UNIQUE(run_id,position)
    );
    CREATE INDEX IF NOT EXISTS ix_spector_discovery_query_status ON spector_discovery_query(run_id,status,position);
    CREATE TABLE IF NOT EXISTS spector_discovery_hit (
      id TEXT PRIMARY KEY,
      run_id TEXT NOT NULL REFERENCES spector_discovery_run(id) ON DELETE RESTRICT,
      query_id TEXT NOT NULL REFERENCES spector_discovery_query(id) ON DELETE RESTRICT,
      source_name TEXT NOT NULL, source_url TEXT NOT NULL,
      company_id TEXT REFERENCES spector_company(id) ON DELETE RESTRICT,
      company_name TEXT NOT NULL, website TEXT, city TEXT, state TEXT, country TEXT,
      public_contact_name TEXT,
      quality REAL NOT NULL CHECK(quality BETWEEN 0 AND 1),
      fingerprint TEXT NOT NULL, decision TEXT NOT NULL CHECK(decision IN ('created','linked','candidate','conflict')),
      discovered_at TEXT NOT NULL,
      UNIQUE(run_id,fingerprint)
    );
    CREATE INDEX IF NOT EXISTS ix_spector_discovery_hit_campaign ON spector_discovery_hit(run_id,discovered_at);
    CREATE INDEX IF NOT EXISTS ix_spector_discovery_hit_company ON spector_discovery_hit(company_id);
    """)


MIGRATION_V007 = Migration(version=7, name="spector_discovery", apply=apply)
