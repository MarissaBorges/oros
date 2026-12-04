"""Immutable, explainable problem-detection assessments."""

from __future__ import annotations

import sqlite3

from ..database import Migration


def apply(conn: sqlite3.Connection) -> None:
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS spector_problem_assessment (
      id TEXT PRIMARY KEY,
      campaign_id TEXT NOT NULL REFERENCES spector_campaign(id) ON DELETE RESTRICT,
      company_id TEXT NOT NULL REFERENCES spector_company(id) ON DELETE RESTRICT,
      status TEXT NOT NULL CHECK(status IN ('hypotheses','insufficient_evidence','no_supported_hypothesis')),
      reason TEXT NOT NULL, ruleset_version TEXT NOT NULL, input_fingerprint TEXT NOT NULL,
      considered_evidence_json TEXT NOT NULL, missing_information_json TEXT NOT NULL,
      created_at TEXT NOT NULL,
      UNIQUE(campaign_id,company_id,input_fingerprint)
    );
    CREATE INDEX IF NOT EXISTS ix_spector_assessment_company ON spector_problem_assessment(campaign_id,company_id,created_at);
    CREATE TABLE IF NOT EXISTS spector_assessment_hypothesis (
      assessment_id TEXT NOT NULL REFERENCES spector_problem_assessment(id) ON DELETE RESTRICT,
      hypothesis_id TEXT NOT NULL UNIQUE REFERENCES spector_problem_hypothesis(id) ON DELETE RESTRICT,
      rule_key TEXT NOT NULL, confidence_basis_json TEXT NOT NULL,
      impact_evidence_json TEXT NOT NULL,
      PRIMARY KEY(assessment_id,hypothesis_id)
    );
    CREATE TRIGGER IF NOT EXISTS trg_spector_assessment_link BEFORE INSERT ON spector_assessment_hypothesis
    WHEN NOT EXISTS (
      SELECT 1 FROM spector_problem_assessment a JOIN spector_problem_hypothesis h
        ON h.campaign_id=a.campaign_id AND h.company_id=a.company_id
      WHERE a.id=NEW.assessment_id AND h.id=NEW.hypothesis_id)
    BEGIN SELECT RAISE(ABORT,'assessment hypothesis mismatch'); END;
    CREATE TRIGGER IF NOT EXISTS trg_spector_assessment_immutable BEFORE UPDATE ON spector_problem_assessment
    BEGIN SELECT RAISE(ABORT,'assessment is immutable'); END;
    CREATE TRIGGER IF NOT EXISTS trg_spector_assessment_no_delete BEFORE DELETE ON spector_problem_assessment
    BEGIN SELECT RAISE(ABORT,'assessment is immutable'); END;
    CREATE TRIGGER IF NOT EXISTS trg_spector_assessment_link_immutable BEFORE UPDATE ON spector_assessment_hypothesis
    BEGIN SELECT RAISE(ABORT,'assessment link is immutable'); END;
    CREATE TRIGGER IF NOT EXISTS trg_spector_assessment_link_no_delete BEFORE DELETE ON spector_assessment_hypothesis
    BEGIN SELECT RAISE(ABORT,'assessment link is immutable'); END;
    CREATE TRIGGER IF NOT EXISTS trg_spector_assessed_hypothesis_immutable BEFORE UPDATE ON spector_problem_hypothesis
    WHEN EXISTS (SELECT 1 FROM spector_assessment_hypothesis l WHERE l.hypothesis_id=OLD.id)
    BEGIN SELECT RAISE(ABORT,'assessed hypothesis is immutable'); END;
    """)


MIGRATION_V009 = Migration(version=9, name="spector_problem_assessment", apply=apply)
