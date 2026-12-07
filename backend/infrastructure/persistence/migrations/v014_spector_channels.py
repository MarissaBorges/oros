"""Persistent outbox messages and deduplicated channel webhook events."""

from __future__ import annotations

import sqlite3

from ..database import Migration


def apply(conn: sqlite3.Connection) -> None:
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS spector_outbox_message (
      id TEXT PRIMARY KEY,
      campaign_id TEXT NOT NULL REFERENCES spector_campaign(id) ON DELETE RESTRICT,
      company_id TEXT NOT NULL REFERENCES spector_company(id) ON DELETE RESTRICT,
      conversation_id TEXT REFERENCES spector_conversation(id) ON DELETE RESTRICT,
      draft_id TEXT REFERENCES spector_outreach_draft(id) ON DELETE RESTRICT,
      approval_id TEXT REFERENCES spector_send_approval(id) ON DELETE RESTRICT,
      channel TEXT NOT NULL,
      recipient TEXT NOT NULL,
      content TEXT NOT NULL,
      message_kind TEXT NOT NULL CHECK(message_kind IN ('initial_outreach','conversation_reply','human_reply')),
      status TEXT NOT NULL CHECK(status IN ('queued','sending','sent','delivered','failed','cancelled')),
      idempotency_key TEXT NOT NULL UNIQUE,
      external_message_id TEXT,
      scheduled_for TEXT NOT NULL,
      sent_at TEXT,
      attempt_count INTEGER NOT NULL DEFAULT 0,
      last_error TEXT,
      metadata_json TEXT NOT NULL DEFAULT '{}',
      created_at TEXT NOT NULL,
      updated_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS ix_spector_outbox_due ON spector_outbox_message(status,scheduled_for);
    CREATE INDEX IF NOT EXISTS ix_spector_outbox_conv ON spector_outbox_message(conversation_id,created_at);
    CREATE TABLE IF NOT EXISTS spector_webhook_event (
      id TEXT PRIMARY KEY,
      channel TEXT NOT NULL,
      external_message_id TEXT NOT NULL,
      payload_sha256 TEXT NOT NULL,
      received_at TEXT NOT NULL,
      processed_at TEXT,
      UNIQUE(channel,external_message_id)
    );
    """)


MIGRATION_V014 = Migration(version=14, name="spector_channels", apply=apply)
