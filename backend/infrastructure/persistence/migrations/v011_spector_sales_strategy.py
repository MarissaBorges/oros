"""Immutable, grounded sales strategy linked to qualification, service version, hypothesis and outreach draft."""

from __future__ import annotations

import sqlite3

from ..database import Migration


def apply(conn: sqlite3.Connection) -> None:
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS spector_sales_strategy (
      id TEXT PRIMARY KEY,
      campaign_id TEXT NOT NULL REFERENCES spector_campaign(id) ON DELETE RESTRICT,
      company_id TEXT NOT NULL REFERENCES spector_company(id) ON DELETE RESTRICT,
      qualification_assessment_id TEXT NOT NULL REFERENCES spector_qualification_assessment(id) ON DELETE RESTRICT,
      service_id TEXT NOT NULL REFERENCES spector_service(id) ON DELETE RESTRICT,
      service_version INTEGER NOT NULL CHECK(service_version > 0),
      problem_hypothesis_id TEXT NOT NULL REFERENCES spector_problem_hypothesis(id) ON DELETE RESTRICT,
      draft_id TEXT NOT NULL UNIQUE REFERENCES spector_outreach_draft(id) ON DELETE RESTRICT,
      suggested_channel TEXT NOT NULL,
      approach_objective TEXT NOT NULL,
      sales_argument TEXT NOT NULL,
      discovery_questions_json TEXT NOT NULL,
      commercial_restrictions_json TEXT NOT NULL,
      grounded_facts_json TEXT NOT NULL,
      ruleset_version TEXT NOT NULL,
      input_fingerprint TEXT NOT NULL,
      created_at TEXT NOT NULL,
      UNIQUE(campaign_id,company_id,input_fingerprint)
    );
    CREATE INDEX IF NOT EXISTS ix_spector_strategy_company ON spector_sales_strategy(campaign_id,company_id,created_at);
    CREATE TRIGGER IF NOT EXISTS trg_spector_strategy_links BEFORE INSERT ON spector_sales_strategy
    WHEN NOT EXISTS (
      SELECT 1 FROM spector_qualification_assessment q
      WHERE q.id=NEW.qualification_assessment_id AND q.campaign_id=NEW.campaign_id AND q.company_id=NEW.company_id
    ) OR NOT EXISTS (
      SELECT 1 FROM spector_problem_hypothesis h
      WHERE h.id=NEW.problem_hypothesis_id AND h.campaign_id=NEW.campaign_id AND h.company_id=NEW.company_id
    ) OR NOT EXISTS (
      SELECT 1 FROM spector_outreach_draft d
      WHERE d.id=NEW.draft_id AND d.campaign_id=NEW.campaign_id AND d.company_id=NEW.company_id
    )
    BEGIN SELECT RAISE(ABORT,'strategy relationship mismatch'); END;
    CREATE TRIGGER IF NOT EXISTS trg_spector_strategy_immutable BEFORE UPDATE ON spector_sales_strategy
    BEGIN SELECT RAISE(ABORT,'sales strategy is immutable'); END;
    CREATE TRIGGER IF NOT EXISTS trg_spector_strategy_no_delete BEFORE DELETE ON spector_sales_strategy
    BEGIN SELECT RAISE(ABORT,'sales strategy is immutable'); END;
    """)


MIGRATION_V011 = Migration(version=11, name="spector_sales_strategy", apply=apply)
