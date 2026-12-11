"""Provedores e credenciais de inteligência (Fase 1 — Credential Manager)."""

from ..database import Migration


def apply(conn):
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS intelligence_providers (
            provider_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            type TEXT NOT NULL CHECK (type IN ('cloud', 'local')),
            endpoint TEXT,
            status TEXT NOT NULL DEFAULT 'available',
            priority INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS intelligence_credentials (
            credential_id TEXT PRIMARY KEY,
            provider_id TEXT NOT NULL REFERENCES intelligence_providers(provider_id),
            encrypted_key TEXT NOT NULL,
            masked_key TEXT NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 1,
            auth_state TEXT NOT NULL DEFAULT 'pending',
            created_at TEXT NOT NULL,
            last_validated_at TEXT
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_intelligence_credentials_provider "
        "ON intelligence_credentials(provider_id)"
    )


MIGRATION_V019 = Migration(19, "intelligence_credentials", apply)
