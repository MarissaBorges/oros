"""Opportunity workflow states and append-only progress event log for campaigns and live panel."""

from __future__ import annotations

import sqlite3

from ..database import Migration


def apply(conn: sqlite3.Connection) -> None:
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS spector_opportunity_state (
      campaign_id TEXT NOT NULL REFERENCES spector_campaign(id) ON DELETE CASCADE,
      company_id TEXT NOT NULL REFERENCES spector_company(id) ON DELETE RESTRICT,
      state TEXT NOT NULL DEFAULT 'researching' CHECK(state IN (
        'researching','research_completed','awaiting_review','awaiting_approval',
        'approved','message_sent','awaiting_reply','in_conversation',
        'requires_human','human_handling','converted','discarded','closed'
      )),
      paused INTEGER NOT NULL DEFAULT 0 CHECK(paused IN (0,1)),
      notes TEXT NOT NULL DEFAULT '',
      updated_at TEXT NOT NULL,
      PRIMARY KEY(campaign_id,company_id)
    );
    CREATE INDEX IF NOT EXISTS ix_spector_opp_state_campaign ON spector_opportunity_state(campaign_id,state,paused);
    CREATE TABLE IF NOT EXISTS spector_opportunity_event (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      campaign_id TEXT NOT NULL REFERENCES spector_campaign(id) ON DELETE CASCADE,
      company_id TEXT REFERENCES spector_company(id) ON DELETE RESTRICT,
      event_type TEXT NOT NULL,
      payload_json TEXT NOT NULL DEFAULT '{}',
      created_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS ix_spector_opp_event_campaign ON spector_opportunity_event(campaign_id,id);
    CREATE TRIGGER IF NOT EXISTS trg_spector_opp_event_immutable BEFORE UPDATE ON spector_opportunity_event
    BEGIN SELECT RAISE(ABORT,'opportunity event is immutable'); END;
    CREATE TRIGGER IF NOT EXISTS trg_spector_opp_event_no_delete BEFORE DELETE ON spector_opportunity_event
    BEGIN SELECT RAISE(ABORT,'opportunity event is immutable'); END;
    """)


MIGRATION_V012 = Migration(version=12, name="spector_opportunity_workflow", apply=apply)
