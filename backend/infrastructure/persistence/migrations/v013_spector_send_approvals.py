"""Content-bound, single-use human send approvals and immutable audit trail."""

from __future__ import annotations

import sqlite3

from ..database import Migration


def apply(conn: sqlite3.Connection) -> None:
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS spector_send_approval (
      id TEXT PRIMARY KEY,
      draft_id TEXT NOT NULL REFERENCES spector_outreach_draft(id) ON DELETE RESTRICT,
      campaign_id TEXT NOT NULL REFERENCES spector_campaign(id) ON DELETE RESTRICT,
      company_id TEXT NOT NULL REFERENCES spector_company(id) ON DELETE RESTRICT,
      contact_id TEXT REFERENCES spector_contact(id) ON DELETE RESTRICT,
      recipient TEXT NOT NULL CHECK(length(trim(recipient)) > 0),
      channel TEXT NOT NULL CHECK(length(trim(channel)) > 0),
      draft_version INTEGER NOT NULL CHECK(draft_version > 0),
      content_sha256 TEXT NOT NULL,
      token_sha256 TEXT NOT NULL UNIQUE,
      gateway_approval_id TEXT,
      status TEXT NOT NULL CHECK(status IN ('approved','consumed','revoked','expired')),
      approved_by TEXT NOT NULL CHECK(length(trim(approved_by)) > 0),
      approved_at TEXT NOT NULL,
      expires_at TEXT NOT NULL,
      consumed_at TEXT,
      revoked_at TEXT,
      revocation_reason TEXT,
      idempotency_key TEXT UNIQUE
    );
    CREATE INDEX IF NOT EXISTS ix_spector_send_approval_draft ON spector_send_approval(draft_id,status);
    CREATE TABLE IF NOT EXISTS spector_send_approval_audit (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      approval_id TEXT NOT NULL REFERENCES spector_send_approval(id) ON DELETE RESTRICT,
      action TEXT NOT NULL CHECK(action IN ('approved','consumed','rejected_consume','revoked','expired')),
      actor TEXT NOT NULL,
      reason TEXT NOT NULL DEFAULT '',
      metadata_json TEXT NOT NULL DEFAULT '{}',
      created_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS ix_spector_send_approval_audit_id ON spector_send_approval_audit(approval_id,id);
    CREATE TRIGGER IF NOT EXISTS trg_spector_send_approval_links BEFORE INSERT ON spector_send_approval
    WHEN NOT EXISTS (
      SELECT 1 FROM spector_outreach_draft d
      WHERE d.id=NEW.draft_id AND d.campaign_id=NEW.campaign_id AND d.company_id=NEW.company_id
    )
    BEGIN SELECT RAISE(ABORT,'send approval relationship mismatch'); END;
    CREATE TRIGGER IF NOT EXISTS trg_spector_send_approval_no_delete BEFORE DELETE ON spector_send_approval
    BEGIN SELECT RAISE(ABORT,'send approval cannot be deleted'); END;
    CREATE TRIGGER IF NOT EXISTS trg_spector_send_approval_audit_immutable BEFORE UPDATE ON spector_send_approval_audit
    BEGIN SELECT RAISE(ABORT,'send approval audit is immutable'); END;
    CREATE TRIGGER IF NOT EXISTS trg_spector_send_approval_audit_no_delete BEFORE DELETE ON spector_send_approval_audit
    BEGIN SELECT RAISE(ABORT,'send approval audit is immutable'); END;
    """)


MIGRATION_V013 = Migration(version=13, name="spector_send_approvals", apply=apply)
