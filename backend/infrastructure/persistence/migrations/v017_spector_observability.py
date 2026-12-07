"""Immutable Spector trace spans correlating campaigns, tasks, agents, models, tools and sources."""

from __future__ import annotations

import sqlite3

from ..database import Migration


def apply(conn: sqlite3.Connection) -> None:
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS spector_trace_span (
      id TEXT PRIMARY KEY,
      trace_id TEXT NOT NULL,
      campaign_id TEXT REFERENCES spector_campaign(id) ON DELETE RESTRICT,
      task_id TEXT,
      company_id TEXT REFERENCES spector_company(id) ON DELETE RESTRICT,
      stage TEXT NOT NULL CHECK(stage IN (
        'discovery','research','diagnosis','qualification','strategy',
        'approval','outreach','conversation','handoff'
      )),
      agent_role TEXT,
      provider TEXT,
      model_name TEXT,
      tool_name TEXT,
      source_ref TEXT,
      status TEXT NOT NULL,
      duration_ms REAL NOT NULL DEFAULT 0 CHECK(duration_ms >= 0),
      metadata_json TEXT NOT NULL DEFAULT '{}',
      created_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS ix_spector_trace_id ON spector_trace_span(trace_id,created_at);
    CREATE INDEX IF NOT EXISTS ix_spector_trace_campaign ON spector_trace_span(campaign_id,created_at);
    CREATE TRIGGER IF NOT EXISTS trg_spector_trace_span_immutable BEFORE UPDATE ON spector_trace_span
    BEGIN SELECT RAISE(ABORT,'trace span is immutable'); END;
    CREATE TRIGGER IF NOT EXISTS trg_spector_trace_span_no_delete BEFORE DELETE ON spector_trace_span
    BEGIN SELECT RAISE(ABORT,'trace span is immutable'); END;
    """)


MIGRATION_V017 = Migration(version=17, name="spector_observability", apply=apply)
