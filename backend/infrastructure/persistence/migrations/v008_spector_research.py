"""Durable research jobs and source-to-evidence claim provenance."""

from __future__ import annotations

import sqlite3

from ..database import Migration


def apply(conn: sqlite3.Connection) -> None:
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS spector_research_run (
      id TEXT PRIMARY KEY,
      campaign_id TEXT NOT NULL REFERENCES spector_campaign(id) ON DELETE RESTRICT,
      company_id TEXT NOT NULL REFERENCES spector_company(id) ON DELETE RESTRICT,
      status TEXT NOT NULL CHECK(status IN ('ready','running','paused','partial','completed','cancelled')),
      max_requests INTEGER NOT NULL CHECK(max_requests BETWEEN 1 AND 12),
      ttl_days INTEGER NOT NULL CHECK(ttl_days BETWEEN 1 AND 365),
      expected_fields_json TEXT NOT NULL,
      last_error TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS ix_spector_research_run_company ON spector_research_run(campaign_id,company_id,created_at);
    CREATE TABLE IF NOT EXISTS spector_research_job (
      id TEXT PRIMARY KEY,
      run_id TEXT NOT NULL REFERENCES spector_research_run(id) ON DELETE RESTRICT,
      position INTEGER NOT NULL CHECK(position >= 0),
      connector_name TEXT NOT NULL, source_url TEXT NOT NULL,
      status TEXT NOT NULL CHECK(status IN ('pending','running','completed','no_result','failed')),
      attempts INTEGER NOT NULL DEFAULT 0 CHECK(attempts BETWEEN 0 AND 2),
      error TEXT, content_sha256 TEXT, fetched_at TEXT, completed_at TEXT,
      UNIQUE(run_id,position), UNIQUE(run_id,source_url)
    );
    CREATE INDEX IF NOT EXISTS ix_spector_research_job_status ON spector_research_job(run_id,status,position);
    CREATE TABLE IF NOT EXISTS spector_research_claim (
      id TEXT PRIMARY KEY,
      run_id TEXT NOT NULL REFERENCES spector_research_run(id) ON DELETE RESTRICT,
      job_id TEXT NOT NULL REFERENCES spector_research_job(id) ON DELETE RESTRICT,
      evidence_id TEXT NOT NULL UNIQUE REFERENCES spector_evidence(id) ON DELETE RESTRICT,
      company_id TEXT NOT NULL REFERENCES spector_company(id) ON DELETE RESTRICT,
      campaign_id TEXT NOT NULL REFERENCES spector_campaign(id) ON DELETE RESTRICT,
      source_url TEXT NOT NULL, source_host TEXT NOT NULL,
      content_sha256 TEXT NOT NULL, claim_type TEXT NOT NULL, claim_value TEXT NOT NULL,
      value_key TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('fact','signal','source_observation')),
      single_valued INTEGER NOT NULL CHECK(single_valued IN (0,1)),
      UNIQUE(run_id,source_url,claim_type,value_key,content_sha256)
    );
    CREATE INDEX IF NOT EXISTS ix_spector_research_claim_compare ON spector_research_claim(campaign_id,company_id,claim_type,value_key);
    CREATE TRIGGER IF NOT EXISTS trg_spector_research_run_company BEFORE INSERT ON spector_research_run
    WHEN NOT EXISTS (SELECT 1 FROM spector_campaign_company cc
                     WHERE cc.campaign_id=NEW.campaign_id AND cc.company_id=NEW.company_id)
    BEGIN SELECT RAISE(ABORT,'research company not linked to campaign'); END;
    CREATE TRIGGER IF NOT EXISTS trg_spector_research_claim_source BEFORE INSERT ON spector_research_claim
    WHEN NOT EXISTS (
      SELECT 1 FROM spector_research_run r
      JOIN spector_research_job j ON j.run_id=r.id AND j.id=NEW.job_id
      JOIN spector_evidence e ON e.id=NEW.evidence_id AND e.company_id=r.company_id
        AND e.campaign_id=r.campaign_id AND e.source_url=j.source_url
      WHERE r.id=NEW.run_id AND NEW.company_id=r.company_id AND NEW.campaign_id=r.campaign_id
        AND NEW.source_url=j.source_url)
    BEGIN SELECT RAISE(ABORT,'research claim provenance mismatch'); END;
    CREATE TRIGGER IF NOT EXISTS trg_spector_research_claim_immutable BEFORE UPDATE ON spector_research_claim
    BEGIN SELECT RAISE(ABORT,'research claim is immutable'); END;
    CREATE TRIGGER IF NOT EXISTS trg_spector_research_claim_no_delete BEFORE DELETE ON spector_research_claim
    BEGIN SELECT RAISE(ABORT,'research claim is immutable'); END;
    CREATE TRIGGER IF NOT EXISTS trg_spector_research_evidence_provenance BEFORE UPDATE ON spector_evidence
    WHEN EXISTS (SELECT 1 FROM spector_research_claim c WHERE c.evidence_id=OLD.id)
      AND (NEW.company_id IS NOT OLD.company_id OR NEW.campaign_id IS NOT OLD.campaign_id
        OR NEW.source_url IS NOT OLD.source_url OR NEW.source_type IS NOT OLD.source_type
        OR NEW.relevant_excerpt IS NOT OLD.relevant_excerpt OR NEW.extracted_content IS NOT OLD.extracted_content
        OR NEW.observed_at IS NOT OLD.observed_at OR NEW.published_at IS NOT OLD.published_at
        OR NEW.expires_at IS NOT OLD.expires_at)
    BEGIN SELECT RAISE(ABORT,'research evidence provenance is immutable'); END;
    """)


MIGRATION_V008 = Migration(version=8, name="spector_research", apply=apply)
