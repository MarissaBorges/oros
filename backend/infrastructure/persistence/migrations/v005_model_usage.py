"""Shared inference spending ledger."""

from ..database import Migration


def apply(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS model_usage (
            request_id TEXT PRIMARY KEY, period TEXT NOT NULL, provider TEXT NOT NULL,
            model TEXT NOT NULL, module TEXT, campaign_id TEXT, task_id TEXT, agent_id TEXT,
            input_tokens INTEGER NOT NULL DEFAULT 0,
            output_tokens INTEGER NOT NULL DEFAULT 0,
            cached_input_tokens INTEGER NOT NULL DEFAULT 0,
            reserved_usd REAL NOT NULL, calculated_usd REAL,
            status TEXT NOT NULL, created_at TEXT NOT NULL
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_model_usage_period ON model_usage(period, provider)")


MIGRATION_V005 = Migration(5, "model_usage", apply)
