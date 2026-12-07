"""Immutable, explainable service matching and lead qualification assessments."""

from __future__ import annotations

import sqlite3

from ..database import Migration


def apply(conn: sqlite3.Connection) -> None:
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS spector_qualification_assessment (
      id TEXT PRIMARY KEY,
      campaign_id TEXT NOT NULL REFERENCES spector_campaign(id) ON DELETE RESTRICT,
      company_id TEXT NOT NULL REFERENCES spector_company(id) ON DELETE RESTRICT,
      qualification_id TEXT NOT NULL UNIQUE REFERENCES spector_lead_qualification(id) ON DELETE RESTRICT,
      problem_assessment_id TEXT REFERENCES spector_problem_assessment(id) ON DELETE RESTRICT,
      matching_status TEXT NOT NULL CHECK(matching_status IN ('matched','no_suitable_service','insufficient_evidence')),
      priority TEXT NOT NULL CHECK(priority IN ('high','medium','low','unqualified','needs_more_research')),
      ruleset_version TEXT NOT NULL,
      input_fingerprint TEXT NOT NULL,
      weights_json TEXT NOT NULL,
      score_breakdown_json TEXT NOT NULL,
      considered_services_json TEXT NOT NULL,
      considered_hypotheses_json TEXT NOT NULL,
      missing_information_json TEXT NOT NULL,
      explanation_json TEXT NOT NULL,
      created_at TEXT NOT NULL,
      UNIQUE(campaign_id,company_id,input_fingerprint)
    );
    CREATE INDEX IF NOT EXISTS ix_spector_qual_assessment_company ON spector_qualification_assessment(campaign_id,company_id,created_at);
    CREATE TABLE IF NOT EXISTS spector_service_match (
      id TEXT PRIMARY KEY,
      assessment_id TEXT NOT NULL REFERENCES spector_qualification_assessment(id) ON DELETE RESTRICT,
      service_id TEXT NOT NULL REFERENCES spector_service(id) ON DELETE RESTRICT,
      service_version INTEGER NOT NULL CHECK(service_version > 0),
      compatibility_status TEXT NOT NULL CHECK(compatibility_status IN ('compatible','incompatible','insufficient_information','no_problem_match')),
      commercial_fit_score REAL NOT NULL CHECK(commercial_fit_score BETWEEN 0 AND 100),
      matched_hypothesis_ids_json TEXT NOT NULL,
      matched_problems_json TEXT NOT NULL,
      benefits_json TEXT NOT NULL,
      limitations_json TEXT NOT NULL,
      unconfirmed_requirements_json TEXT NOT NULL,
      missing_information_json TEXT NOT NULL,
      rationale TEXT NOT NULL,
      created_at TEXT NOT NULL,
      UNIQUE(assessment_id,service_id)
    );
    CREATE INDEX IF NOT EXISTS ix_spector_service_match_assessment ON spector_service_match(assessment_id,compatibility_status);
    CREATE TRIGGER IF NOT EXISTS trg_spector_qual_assessment_links BEFORE INSERT ON spector_qualification_assessment
    WHEN NOT EXISTS (
      SELECT 1 FROM spector_lead_qualification q
      WHERE q.id=NEW.qualification_id AND q.campaign_id=NEW.campaign_id AND q.company_id=NEW.company_id
    ) OR (
      NEW.problem_assessment_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM spector_problem_assessment p
        WHERE p.id=NEW.problem_assessment_id AND p.campaign_id=NEW.campaign_id AND p.company_id=NEW.company_id
      )
    )
    BEGIN SELECT RAISE(ABORT,'qualification assessment relationship mismatch'); END;
    CREATE TRIGGER IF NOT EXISTS trg_spector_qual_assessment_immutable BEFORE UPDATE ON spector_qualification_assessment
    BEGIN SELECT RAISE(ABORT,'qualification assessment is immutable'); END;
    CREATE TRIGGER IF NOT EXISTS trg_spector_qual_assessment_no_delete BEFORE DELETE ON spector_qualification_assessment
    BEGIN SELECT RAISE(ABORT,'qualification assessment is immutable'); END;
    CREATE TRIGGER IF NOT EXISTS trg_spector_service_match_immutable BEFORE UPDATE ON spector_service_match
    BEGIN SELECT RAISE(ABORT,'service match is immutable'); END;
    CREATE TRIGGER IF NOT EXISTS trg_spector_service_match_no_delete BEFORE DELETE ON spector_service_match
    BEGIN SELECT RAISE(ABORT,'service match is immutable'); END;
    CREATE TRIGGER IF NOT EXISTS trg_spector_assessed_qualification_immutable BEFORE UPDATE ON spector_lead_qualification
    WHEN EXISTS (SELECT 1 FROM spector_qualification_assessment a WHERE a.qualification_id=OLD.id)
    BEGIN SELECT RAISE(ABORT,'assessed qualification is immutable'); END;
    """)


MIGRATION_V010 = Migration(version=10, name="spector_matching_qualification", apply=apply)
