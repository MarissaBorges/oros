"""Versioned SQLite schema for the Knowledge Core in the main OROS database."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

from .migrations import SCHEMA_V1, SCHEMA_V2, SCHEMA_V3, SCHEMA_V4, SCHEMA_V5, SCHEMA_V6


SCHEMAS = (SCHEMA_V1, SCHEMA_V2, SCHEMA_V3, SCHEMA_V4, SCHEMA_V5, SCHEMA_V6)
NAMES = (
    "shared_knowledge_core", "entity_type_registry", "knowledge_notes_and_vaults",
    "library_documents", "vault_write_history", "vault_attachments",
)


def _sqlite_schema(sql: str, version: int) -> list[str]:
    sql = re.sub(
        r"CREATE INDEX \w+ ON oke\.\w+\s+USING GIN \(to_tsvector\('simple', \w+\)\);",
        "", sql, flags=re.I,
    )
    sql = re.sub(r"ALTER TABLE oke\.entities ADD CONSTRAINT entities_entity_type_fk\s+FOREIGN KEY \(entity_type\) REFERENCES oke\.entity_types\(key\) ON DELETE RESTRICT;", "", sql)
    if version == 1:
        sql = sql.replace(
            "entity_type TEXT NOT NULL CHECK (length(trim(entity_type)) > 0)",
            "entity_type TEXT NOT NULL REFERENCES oke_entity_types(key) ON DELETE RESTRICT CHECK (length(trim(entity_type)) > 0)",
        )
    sql = sql.replace("oke.", "oke_").replace("::jsonb", "")
    for old, new in (("UUID", "TEXT"), ("JSONB", "TEXT"), ("TIMESTAMPTZ", "TEXT"), ("BOOLEAN", "INTEGER")):
        sql = re.sub(r"\b" + old + r"\b", new, sql)
    sql = sql.replace("now()", "CURRENT_TIMESTAMP")
    return [part.strip() for part in sql.split(";") if part.strip()]


def apply_sqlite_migrations(path: Path) -> list[int]:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=15)
    try:
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=15000")
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("""CREATE TABLE IF NOT EXISTS oke_schema_migrations (
            version INTEGER PRIMARY KEY, name TEXT NOT NULL,
            applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        existing = {row[0] for row in conn.execute("SELECT version FROM oke_schema_migrations")}
        applied = []
        for version, (name, schema) in enumerate(zip(NAMES, SCHEMAS), 1):
            if version in existing:
                continue
            for statement in _sqlite_schema(schema, version):
                conn.execute(statement)
            conn.execute("INSERT INTO oke_schema_migrations (version, name) VALUES (?, ?)", (version, name))
            applied.append(version)
        errors = conn.execute("PRAGMA foreign_key_check").fetchall()
        if errors:
            raise sqlite3.IntegrityError(f"Knowledge Core foreign key errors: {errors[:3]}")
        conn.commit()
        return applied
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
