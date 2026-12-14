"""Keep the LiteLLM prefix separate from each provider instance ID."""

from ..database import Migration


def apply(conn):
    columns = {row[1] for row in conn.execute("PRAGMA table_info(intelligence_providers)")}
    if "litellm_provider" not in columns:
        conn.execute("ALTER TABLE intelligence_providers ADD COLUMN litellm_provider TEXT")
    conn.execute("UPDATE intelligence_providers SET litellm_provider=provider_id WHERE litellm_provider IS NULL")


MIGRATION_V022 = Migration(22, "intelligence_provider_instances", apply)
