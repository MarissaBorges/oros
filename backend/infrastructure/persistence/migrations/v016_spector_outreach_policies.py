"""Central suppression list, protection state machine, immutable audit log, and delivery telemetry."""

from __future__ import annotations

import sqlite3

from ..database import Migration


def apply(conn: sqlite3.Connection) -> None:
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS spector_suppression_list (
      id TEXT PRIMARY KEY,
      recipient_key TEXT NOT NULL UNIQUE,
      channel TEXT,
      reason TEXT NOT NULL,
      source_conversation_id TEXT REFERENCES spector_conversation(id) ON DELETE RESTRICT,
      evidence_excerpt TEXT NOT NULL DEFAULT '',
      created_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS ix_spector_suppression_key ON spector_suppression_list(recipient_key);
    CREATE TABLE IF NOT EXISTS spector_protection_state (
      id INTEGER PRIMARY KEY CHECK(id = 1),
      state TEXT NOT NULL DEFAULT 'NORMAL' CHECK(state IN ('NORMAL','CAUTION','PAUSED','MANUAL_REVIEW','STOPPED')),
      reason TEXT NOT NULL DEFAULT '',
      paused_until TEXT,
      updated_at TEXT NOT NULL,
      updated_by TEXT NOT NULL DEFAULT 'system'
    );
    CREATE TABLE IF NOT EXISTS spector_protection_audit (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      event_type TEXT NOT NULL,
      from_state TEXT,
      to_state TEXT,
      actor TEXT NOT NULL,
      reason TEXT NOT NULL DEFAULT '',
      metadata_json TEXT NOT NULL DEFAULT '{}',
      created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS spector_delivery_telemetry (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      campaign_id TEXT REFERENCES spector_campaign(id) ON DELETE RESTRICT,
      recipient_key TEXT NOT NULL,
      channel TEXT NOT NULL,
      event_type TEXT NOT NULL CHECK(event_type IN ('sent','delivered','failed','refusal','blocked','bounce')),
      created_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS ix_spector_telemetry_time ON spector_delivery_telemetry(event_type,created_at);
    CREATE INDEX IF NOT EXISTS ix_spector_telemetry_rec ON spector_delivery_telemetry(recipient_key,created_at);
    CREATE TRIGGER IF NOT EXISTS trg_spector_protection_audit_immutable BEFORE UPDATE ON spector_protection_audit
    BEGIN SELECT RAISE(ABORT,'protection audit is immutable'); END;
    CREATE TRIGGER IF NOT EXISTS trg_spector_protection_audit_no_delete BEFORE DELETE ON spector_protection_audit
    BEGIN SELECT RAISE(ABORT,'protection audit is immutable'); END;
    """)


MIGRATION_V016 = Migration(version=16, name="spector_outreach_policies", apply=apply)
