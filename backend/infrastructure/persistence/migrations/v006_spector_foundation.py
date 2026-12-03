"""Structured commercial records for Spector, isolated from Core operational evidence."""

from __future__ import annotations

import sqlite3

from ..database import Migration


def apply(conn: sqlite3.Connection) -> None:
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS spector_campaign (
      id TEXT PRIMARY KEY, name TEXT NOT NULL CHECK(length(trim(name)) > 0),
      description TEXT NOT NULL DEFAULT '', objective TEXT NOT NULL DEFAULT '',
      target_market TEXT NOT NULL DEFAULT '', target_region TEXT NOT NULL DEFAULT '',
      target_business_types_json TEXT NOT NULL DEFAULT '[]', target_profile_json TEXT NOT NULL DEFAULT '{}',
      status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','active','paused','completed','cancelled')),
      configuration_json TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL,
      updated_at TEXT NOT NULL, completed_at TEXT
    );
    CREATE TABLE IF NOT EXISTS spector_company (
      id TEXT PRIMARY KEY, legal_name TEXT NOT NULL CHECK(length(trim(legal_name)) > 0),
      trade_name TEXT, document_number TEXT, document_key TEXT,
      website TEXT, website_domain TEXT, industry TEXT, description TEXT,
      address TEXT, city TEXT, state TEXT, country TEXT, phone TEXT, email TEXT,
      social_profiles_json TEXT NOT NULL DEFAULT '{}',
      source_status TEXT NOT NULL DEFAULT 'unknown' CHECK(source_status IN ('unknown','observed','verified')),
      created_at TEXT NOT NULL, updated_at TEXT NOT NULL
    );
    CREATE UNIQUE INDEX IF NOT EXISTS ux_spector_company_document ON spector_company(document_key) WHERE document_key IS NOT NULL;
    CREATE UNIQUE INDEX IF NOT EXISTS ux_spector_company_domain ON spector_company(website_domain) WHERE website_domain IS NOT NULL;
    CREATE INDEX IF NOT EXISTS ix_spector_company_location ON spector_company(country,state,city);
    CREATE INDEX IF NOT EXISTS ix_spector_company_name_location ON spector_company(lower(legal_name),lower(city),lower(state),lower(country));
    CREATE TABLE IF NOT EXISTS spector_service (
      id TEXT PRIMARY KEY, name TEXT NOT NULL CHECK(length(trim(name)) > 0),
      slug TEXT NOT NULL UNIQUE, short_description TEXT NOT NULL DEFAULT '',
      full_description TEXT NOT NULL DEFAULT '', category TEXT,
      target_market TEXT, ideal_customer_profile TEXT,
      problems_solved_json TEXT NOT NULL DEFAULT '[]', benefits_json TEXT NOT NULL DEFAULT '[]',
      deliverables_json TEXT NOT NULL DEFAULT '[]', requirements_json TEXT NOT NULL DEFAULT '[]',
      limitations_json TEXT NOT NULL DEFAULT '[]', pricing_model TEXT, pricing_information TEXT,
      case_studies_json TEXT NOT NULL DEFAULT '[]', sales_arguments_json TEXT NOT NULL DEFAULT '[]',
      objections_json TEXT NOT NULL DEFAULT '[]', responses_to_objections_json TEXT NOT NULL DEFAULT '[]',
      keywords_json TEXT NOT NULL DEFAULT '[]',
      status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','active','archived')),
      created_at TEXT NOT NULL, updated_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS spector_service_version (
      id TEXT PRIMARY KEY, service_id TEXT NOT NULL REFERENCES spector_service(id) ON DELETE RESTRICT,
      version INTEGER NOT NULL CHECK(version > 0), snapshot_json TEXT NOT NULL,
      change_description TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL,
      UNIQUE(service_id,version)
    );
    CREATE TABLE IF NOT EXISTS spector_campaign_service (
      campaign_id TEXT NOT NULL REFERENCES spector_campaign(id) ON DELETE CASCADE,
      service_id TEXT NOT NULL REFERENCES spector_service(id) ON DELETE RESTRICT,
      PRIMARY KEY(campaign_id,service_id)
    );
    CREATE TABLE IF NOT EXISTS spector_campaign_company (
      campaign_id TEXT NOT NULL REFERENCES spector_campaign(id) ON DELETE CASCADE,
      company_id TEXT NOT NULL REFERENCES spector_company(id) ON DELETE RESTRICT,
      discovered_at TEXT NOT NULL,
      status TEXT NOT NULL DEFAULT 'discovered' CHECK(status IN ('discovered','researching','qualified','discarded')),
      PRIMARY KEY(campaign_id,company_id)
    );
    CREATE INDEX IF NOT EXISTS ix_spector_campaign_company_status ON spector_campaign_company(campaign_id,status);
    CREATE TABLE IF NOT EXISTS spector_evidence (
      id TEXT PRIMARY KEY, company_id TEXT NOT NULL REFERENCES spector_company(id) ON DELETE RESTRICT,
      campaign_id TEXT REFERENCES spector_campaign(id) ON DELETE RESTRICT,
      source_url TEXT, source_type TEXT NOT NULL, title TEXT NOT NULL DEFAULT '',
      extracted_content TEXT NOT NULL DEFAULT '', relevant_excerpt TEXT NOT NULL DEFAULT '',
      evidence_type TEXT NOT NULL, confidence REAL NOT NULL CHECK(confidence BETWEEN 0 AND 1),
      observed_at TEXT NOT NULL, published_at TEXT, expires_at TEXT,
      verification_status TEXT NOT NULL CHECK(verification_status IN ('verified','observed','not_found','unknown','conflicting','outdated')),
      created_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS ix_spector_evidence_company_campaign ON spector_evidence(company_id,campaign_id);
    CREATE TABLE IF NOT EXISTS spector_contact (
      id TEXT PRIMARY KEY, company_id TEXT NOT NULL REFERENCES spector_company(id) ON DELETE RESTRICT,
      name TEXT NOT NULL CHECK(length(trim(name)) > 0), role TEXT, email TEXT, phone TEXT,
      channel TEXT, profile_url TEXT, source_id TEXT REFERENCES spector_evidence(id) ON DELETE RESTRICT,
      verification_status TEXT NOT NULL DEFAULT 'unknown' CHECK(verification_status IN ('unknown','observed','verified')),
      consent_status TEXT NOT NULL DEFAULT 'unknown' CHECK(consent_status IN ('unknown','granted','denied','withdrawn')),
      created_at TEXT NOT NULL, updated_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS ix_spector_contact_company ON spector_contact(company_id);
    CREATE TABLE IF NOT EXISTS spector_problem_hypothesis (
      id TEXT PRIMARY KEY, company_id TEXT NOT NULL REFERENCES spector_company(id) ON DELETE RESTRICT,
      campaign_id TEXT NOT NULL REFERENCES spector_campaign(id) ON DELETE RESTRICT,
      title TEXT NOT NULL, description TEXT NOT NULL DEFAULT '', problem_category TEXT,
      impact_hypothesis TEXT, confidence REAL NOT NULL CHECK(confidence BETWEEN 0 AND 1),
      verification_status TEXT NOT NULL CHECK(verification_status IN ('hypothesis','observed','verified','rejected')),
      suggested_solution TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS ix_spector_hypothesis_company_campaign ON spector_problem_hypothesis(company_id,campaign_id);
    CREATE TABLE IF NOT EXISTS spector_hypothesis_evidence (
      hypothesis_id TEXT NOT NULL REFERENCES spector_problem_hypothesis(id) ON DELETE CASCADE,
      evidence_id TEXT NOT NULL REFERENCES spector_evidence(id) ON DELETE RESTRICT,
      PRIMARY KEY(hypothesis_id,evidence_id)
    );
    CREATE TABLE IF NOT EXISTS spector_lead_qualification (
      id TEXT PRIMARY KEY, company_id TEXT NOT NULL REFERENCES spector_company(id) ON DELETE RESTRICT,
      campaign_id TEXT NOT NULL REFERENCES spector_campaign(id) ON DELETE RESTRICT,
      fit_score REAL NOT NULL CHECK(fit_score BETWEEN 0 AND 100),
      need_score REAL NOT NULL CHECK(need_score BETWEEN 0 AND 100),
      timing_score REAL NOT NULL CHECK(timing_score BETWEEN 0 AND 100),
      evidence_score REAL NOT NULL CHECK(evidence_score BETWEEN 0 AND 100),
      overall_score REAL NOT NULL CHECK(overall_score BETWEEN 0 AND 100),
      qualification_status TEXT NOT NULL CHECK(qualification_status IN ('unqualified','review','qualified','discarded')),
      rationale TEXT NOT NULL DEFAULT '', missing_information_json TEXT NOT NULL DEFAULT '[]',
      created_at TEXT NOT NULL, updated_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS ix_spector_qualification_company_campaign ON spector_lead_qualification(company_id,campaign_id,created_at);
    CREATE TABLE IF NOT EXISTS spector_outreach_draft (
      id TEXT PRIMARY KEY, company_id TEXT NOT NULL REFERENCES spector_company(id) ON DELETE RESTRICT,
      contact_id TEXT REFERENCES spector_contact(id) ON DELETE RESTRICT,
      campaign_id TEXT NOT NULL REFERENCES spector_campaign(id) ON DELETE RESTRICT,
      service_id TEXT REFERENCES spector_service(id) ON DELETE RESTRICT,
      problem_hypothesis_id TEXT REFERENCES spector_problem_hypothesis(id) ON DELETE RESTRICT,
      message TEXT NOT NULL, channel TEXT NOT NULL, personalization_context_json TEXT NOT NULL DEFAULT '{}',
      approval_status TEXT NOT NULL DEFAULT 'draft' CHECK(approval_status IN ('draft','pending','approved','rejected','revoked')),
      approved_by TEXT, approved_at TEXT, sent_at TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS ix_spector_draft_campaign_status ON spector_outreach_draft(campaign_id,approval_status);
    CREATE TABLE IF NOT EXISTS spector_conversation (
      id TEXT PRIMARY KEY, company_id TEXT NOT NULL REFERENCES spector_company(id) ON DELETE RESTRICT,
      contact_id TEXT REFERENCES spector_contact(id) ON DELETE RESTRICT,
      campaign_id TEXT NOT NULL REFERENCES spector_campaign(id) ON DELETE RESTRICT,
      channel TEXT NOT NULL, external_conversation_id TEXT,
      status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','paused','human','closed')),
      assigned_to TEXT, current_agent_state_json TEXT NOT NULL DEFAULT '{}',
      last_interaction_at TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
    );
    CREATE UNIQUE INDEX IF NOT EXISTS ux_spector_conversation_external ON spector_conversation(channel,external_conversation_id) WHERE external_conversation_id IS NOT NULL;
    CREATE TABLE IF NOT EXISTS spector_conversation_message (
      id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL REFERENCES spector_conversation(id) ON DELETE RESTRICT,
      direction TEXT NOT NULL CHECK(direction IN ('inbound','outbound')),
      content TEXT NOT NULL, external_message_id TEXT,
      delivery_status TEXT NOT NULL DEFAULT 'unknown' CHECK(delivery_status IN ('unknown','queued','sent','delivered','read','failed')),
      sender_type TEXT NOT NULL CHECK(sender_type IN ('human','agent','contact')),
      sent_at TEXT, received_at TEXT, metadata_json TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL
    );
    CREATE UNIQUE INDEX IF NOT EXISTS ux_spector_message_external ON spector_conversation_message(conversation_id,external_message_id) WHERE external_message_id IS NOT NULL;
    CREATE INDEX IF NOT EXISTS ix_spector_message_conversation ON spector_conversation_message(conversation_id,created_at);
    CREATE TABLE IF NOT EXISTS spector_handoff (
      id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL REFERENCES spector_conversation(id) ON DELETE RESTRICT,
      reason TEXT NOT NULL, priority TEXT NOT NULL DEFAULT 'normal' CHECK(priority IN ('low','normal','high','urgent')),
      summary TEXT NOT NULL DEFAULT '', suggested_response TEXT,
      status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','accepted','resolved','cancelled')),
      created_at TEXT NOT NULL, resolved_at TEXT
    );
    CREATE INDEX IF NOT EXISTS ix_spector_handoff_status ON spector_handoff(status,created_at);
    CREATE TABLE IF NOT EXISTS spector_record_history (
      id INTEGER PRIMARY KEY AUTOINCREMENT, entity_type TEXT NOT NULL, entity_id TEXT NOT NULL,
      action TEXT NOT NULL CHECK(action IN ('created','updated')),
      snapshot_json TEXT NOT NULL, changed_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS ix_spector_history_entity ON spector_record_history(entity_type,entity_id,id);
    CREATE TRIGGER IF NOT EXISTS trg_spector_contact_source_insert BEFORE INSERT ON spector_contact
    WHEN NEW.source_id IS NOT NULL AND NOT EXISTS (
      SELECT 1 FROM spector_evidence e WHERE e.id=NEW.source_id AND e.company_id=NEW.company_id)
    BEGIN SELECT RAISE(ABORT,'contact source company mismatch'); END;
    CREATE TRIGGER IF NOT EXISTS trg_spector_contact_source_update BEFORE UPDATE ON spector_contact
    WHEN NEW.source_id IS NOT NULL AND NOT EXISTS (
      SELECT 1 FROM spector_evidence e WHERE e.id=NEW.source_id AND e.company_id=NEW.company_id)
    BEGIN SELECT RAISE(ABORT,'contact source company mismatch'); END;
    CREATE TRIGGER IF NOT EXISTS trg_spector_hypothesis_evidence BEFORE INSERT ON spector_hypothesis_evidence
    WHEN NOT EXISTS (
      SELECT 1 FROM spector_problem_hypothesis h JOIN spector_evidence e
        ON e.id=NEW.evidence_id AND e.company_id=h.company_id AND e.campaign_id=h.campaign_id
      WHERE h.id=NEW.hypothesis_id)
    BEGIN SELECT RAISE(ABORT,'hypothesis evidence mismatch'); END;
    CREATE TRIGGER IF NOT EXISTS trg_spector_draft_insert BEFORE INSERT ON spector_outreach_draft
    WHEN (NEW.contact_id IS NOT NULL AND NOT EXISTS (
      SELECT 1 FROM spector_contact c WHERE c.id=NEW.contact_id AND c.company_id=NEW.company_id))
      OR (NEW.problem_hypothesis_id IS NOT NULL AND NOT EXISTS (
      SELECT 1 FROM spector_problem_hypothesis h WHERE h.id=NEW.problem_hypothesis_id
        AND h.company_id=NEW.company_id AND h.campaign_id=NEW.campaign_id))
    BEGIN SELECT RAISE(ABORT,'draft relationship mismatch'); END;
    CREATE TRIGGER IF NOT EXISTS trg_spector_draft_update BEFORE UPDATE ON spector_outreach_draft
    WHEN (NEW.contact_id IS NOT NULL AND NOT EXISTS (
      SELECT 1 FROM spector_contact c WHERE c.id=NEW.contact_id AND c.company_id=NEW.company_id))
      OR (NEW.problem_hypothesis_id IS NOT NULL AND NOT EXISTS (
      SELECT 1 FROM spector_problem_hypothesis h WHERE h.id=NEW.problem_hypothesis_id
        AND h.company_id=NEW.company_id AND h.campaign_id=NEW.campaign_id))
    BEGIN SELECT RAISE(ABORT,'draft relationship mismatch'); END;
    CREATE TRIGGER IF NOT EXISTS trg_spector_conversation_insert BEFORE INSERT ON spector_conversation
    WHEN NEW.contact_id IS NOT NULL AND NOT EXISTS (
      SELECT 1 FROM spector_contact c WHERE c.id=NEW.contact_id AND c.company_id=NEW.company_id)
    BEGIN SELECT RAISE(ABORT,'conversation contact mismatch'); END;
    CREATE TRIGGER IF NOT EXISTS trg_spector_conversation_update BEFORE UPDATE ON spector_conversation
    WHEN NEW.contact_id IS NOT NULL AND NOT EXISTS (
      SELECT 1 FROM spector_contact c WHERE c.id=NEW.contact_id AND c.company_id=NEW.company_id)
    BEGIN SELECT RAISE(ABORT,'conversation contact mismatch'); END;
    CREATE TRIGGER IF NOT EXISTS trg_spector_service_version_immutable BEFORE UPDATE ON spector_service_version
    BEGIN SELECT RAISE(ABORT,'service version is immutable'); END;
    CREATE TRIGGER IF NOT EXISTS trg_spector_service_version_no_delete BEFORE DELETE ON spector_service_version
    BEGIN SELECT RAISE(ABORT,'service version is immutable'); END;
    CREATE TRIGGER IF NOT EXISTS trg_spector_message_immutable BEFORE UPDATE ON spector_conversation_message
    BEGIN SELECT RAISE(ABORT,'conversation message is immutable'); END;
    CREATE TRIGGER IF NOT EXISTS trg_spector_message_no_delete BEFORE DELETE ON spector_conversation_message
    BEGIN SELECT RAISE(ABORT,'conversation message is immutable'); END;
    CREATE TRIGGER IF NOT EXISTS trg_spector_history_immutable BEFORE UPDATE ON spector_record_history
    BEGIN SELECT RAISE(ABORT,'history is immutable'); END;
    CREATE TRIGGER IF NOT EXISTS trg_spector_history_no_delete BEFORE DELETE ON spector_record_history
    BEGIN SELECT RAISE(ABORT,'history is immutable'); END;
    """)


MIGRATION_V006 = Migration(version=6, name="spector_foundation", apply=apply)
