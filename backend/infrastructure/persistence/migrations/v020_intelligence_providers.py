"""Modelos, provedores e grupos lógicos de inteligência (Fase 2 — Provider Registry)."""

from ..database import Migration


def apply(conn):
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS intelligence_models (
            model_id TEXT PRIMARY KEY,
            provider_id TEXT NOT NULL REFERENCES intelligence_providers(provider_id),
            model_name TEXT NOT NULL,
            runtime TEXT NOT NULL,
            group_id TEXT,
            is_local INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_intelligence_models_provider "
        "ON intelligence_models(provider_id)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_intelligence_models_group "
        "ON intelligence_models(group_id)"
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS intelligence_routing_groups (
            group_id TEXT PRIMARY KEY,
            label TEXT NOT NULL,
            model_ids TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL
        )
        """
    )


MIGRATION_V020 = Migration(20, "intelligence_models_and_groups", apply)
