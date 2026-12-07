"""Spector operator access tokens and immutable LGPD data-erasure audit log."""

from __future__ import annotations

import sqlite3

from ..database import Migration


def apply(conn: sqlite3.Connection) -> None:
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS spector_operator_token (
      id TEXT PRIMARY KEY,
      label TEXT NOT NULL CHECK(length(trim(label)) > 0),
      role TEXT NOT NULL CHECK(role IN ('viewer','operator','approver','admin')),
      token_sha256 TEXT NOT NULL UNIQUE,
      status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','revoked')),
      created_by TEXT NOT NULL CHECK(length(trim(created_by)) > 0),
      created_at TEXT NOT NULL,
      expires_at TEXT,
      last_used_at TEXT,
      revoked_at TEXT,
      revoked_reason TEXT
    );
    CREATE INDEX IF NOT EXISTS ix_spector_operator_token_status ON spector_operator_token(status,role);
    CREATE TABLE IF NOT EXISTS spector_lgpd_request (
      id TEXT PRIMARY KEY,
      contact_id TEXT NOT NULL REFERENCES spector_contact(id) ON DELETE RESTRICT,
      company_id TEXT NOT NULL REFERENCES spector_company(id) ON DELETE RESTRICT,
      request_type TEXT NOT NULL DEFAULT 'erasure' CHECK(request_type IN ('erasure','rectification','access')),
      requested_by TEXT NOT NULL CHECK(length(trim(requested_by)) > 0),
      reason TEXT NOT NULL DEFAULT '',
      suppression_preserved INTEGER NOT NULL DEFAULT 1 CHECK(suppression_preserved IN (0,1)),
      anonymized_fields_json TEXT NOT NULL DEFAULT '[]',
      cancelled_outbox_count INTEGER NOT NULL DEFAULT 0 CHECK(cancelled_outbox_count >= 0),
      revoked_approval_count INTEGER NOT NULL DEFAULT 0 CHECK(revoked_approval_count >= 0),
      created_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS ix_spector_lgpd_contact ON spector_lgpd_request(contact_id,created_at);
    CREATE TRIGGER IF NOT EXISTS trg_spector_lgpd_request_immutable BEFORE UPDATE ON spector_lgpd_request
    BEGIN SELECT RAISE(ABORT,'lgpd request audit is immutable'); END;
    CREATE TRIGGER IF NOT EXISTS trg_spector_lgpd_request_no_delete BEFORE DELETE ON spector_lgpd_request
    BEGIN SELECT RAISE(ABORT,'lgpd request audit is immutable'); END;
    """)


MIGRATION_V018 = Migration(version=18, name="spector_security_privacy", apply=apply)
