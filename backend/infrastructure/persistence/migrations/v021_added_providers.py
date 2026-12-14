"""Track which configured providers the operator added to the active list."""

from ..database import Migration


def apply(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS intelligence_added_providers (
            provider_id TEXT PRIMARY KEY REFERENCES intelligence_providers(provider_id),
            added_at TEXT NOT NULL
        )
    """)
    # Existing credential holders and custom providers must stay visible.
    builtin = (
        "openai", "anthropic", "gemini", "groq", "openrouter", "mistral",
        "deepseek", "xai", "perplexity", "together_ai", "fireworks_ai", "cerebras",
    )
    placeholders = ",".join("?" for _ in builtin)
    conn.execute(f"""
        INSERT OR IGNORE INTO intelligence_added_providers(provider_id, added_at)
        SELECT p.provider_id, p.created_at FROM intelligence_providers p
        WHERE p.provider_id NOT IN ({placeholders})
           OR p.updated_at != p.created_at
           OR EXISTS (SELECT 1 FROM intelligence_credentials c WHERE c.provider_id=p.provider_id)
    """, builtin)


MIGRATION_V021 = Migration(21, "intelligence_added_providers", apply)
