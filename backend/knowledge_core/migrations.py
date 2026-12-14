"""Versioned PostgreSQL schema for the shared knowledge core."""

from __future__ import annotations

from contextlib import closing

import psycopg2


SCHEMA_V1 = """
CREATE TABLE oke.entities (
    id UUID PRIMARY KEY,
    entity_type TEXT NOT NULL CHECK (length(trim(entity_type)) > 0),
    origin_system TEXT NOT NULL CHECK (length(trim(origin_system)) > 0),
    origin_key TEXT NOT NULL CHECK (length(trim(origin_key)) > 0),
    title TEXT NOT NULL CHECK (length(trim(title)) > 0),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ,
    UNIQUE (origin_system, origin_key)
);
CREATE INDEX entities_type_active_idx ON oke.entities (entity_type, updated_at DESC)
    WHERE deleted_at IS NULL;

CREATE TABLE oke.relations (
    id UUID PRIMARY KEY,
    source_entity_id UUID NOT NULL REFERENCES oke.entities(id) ON DELETE RESTRICT,
    target_entity_id UUID NOT NULL REFERENCES oke.entities(id) ON DELETE RESTRICT,
    relation_type TEXT NOT NULL CHECK (length(trim(relation_type)) > 0),
    bidirectional BOOLEAN NOT NULL DEFAULT false,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (source_entity_id <> target_entity_id),
    UNIQUE (source_entity_id, target_entity_id, relation_type, bidirectional)
);
CREATE INDEX relations_target_idx ON oke.relations (target_entity_id, relation_type);

CREATE TABLE oke.tags (
    id UUID PRIMARY KEY,
    namespace TEXT NOT NULL DEFAULT 'global',
    name TEXT NOT NULL CHECK (length(trim(name)) > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (namespace, name)
);
CREATE TABLE oke.entity_tags (
    entity_id UUID NOT NULL REFERENCES oke.entities(id) ON DELETE RESTRICT,
    tag_id UUID NOT NULL REFERENCES oke.tags(id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (entity_id, tag_id)
);
CREATE INDEX entity_tags_tag_idx ON oke.entity_tags (tag_id, entity_id);

CREATE TABLE oke.entity_versions (
    entity_id UUID NOT NULL REFERENCES oke.entities(id) ON DELETE RESTRICT,
    version INTEGER NOT NULL CHECK (version > 0),
    title TEXT NOT NULL,
    metadata JSONB NOT NULL,
    operation TEXT NOT NULL CHECK (operation IN ('created', 'updated', 'archived')),
    changed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (entity_id, version)
);
"""

SCHEMA_V2 = """
CREATE TABLE oke.entity_types (
    key TEXT PRIMARY KEY CHECK (length(trim(key)) > 0),
    module TEXT NOT NULL CHECK (length(trim(module)) > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
INSERT INTO oke.entity_types (key, module) VALUES
    ('note', 'knowledge'), ('vault_note', 'knowledge'),
    ('document', 'library'), ('course', 'study'), ('learning_path', 'study'),
    ('study_plan', 'study'), ('exercise', 'study'), ('study_session', 'study'),
    ('skill', 'study'), ('project', 'projects'), ('deliverable', 'projects'),
    ('research', 'research'), ('research_session', 'research'),
    ('research_checkpoint', 'research'), ('source', 'research'),
    ('discovery', 'research')
ON CONFLICT (key) DO NOTHING;
ALTER TABLE oke.entities ADD CONSTRAINT entities_entity_type_fk
    FOREIGN KEY (entity_type) REFERENCES oke.entity_types(key) ON DELETE RESTRICT;
"""


def apply_migrations(dsn: str) -> list[int]:
    """Apply pending Core migrations atomically; leave other schemas untouched."""
    applied: list[int] = []
    with closing(psycopg2.connect(dsn)) as conn:
        with conn:
            with conn.cursor() as cur:
                cur.execute("SELECT pg_advisory_xact_lock(74901901)")
                cur.execute("CREATE SCHEMA IF NOT EXISTS oke")
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS oke.schema_migrations (
                        version INTEGER PRIMARY KEY,
                        name TEXT NOT NULL,
                        applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
                    )
                """)
                cur.execute("SELECT version FROM oke.schema_migrations WHERE version = 1")
                if cur.fetchone() is None:
                    cur.execute(SCHEMA_V1)
                    cur.execute(
                        "INSERT INTO oke.schema_migrations (version, name) VALUES (1, %s)",
                        ("shared_knowledge_core",),
                    )
                    applied.append(1)
                cur.execute("SELECT version FROM oke.schema_migrations WHERE version = 2")
                if cur.fetchone() is None:
                    cur.execute(SCHEMA_V2)
                    cur.execute(
                        "INSERT INTO oke.schema_migrations (version, name) VALUES (2, %s)",
                        ("entity_type_registry",),
                    )
                    applied.append(2)
    return applied


def rollback_type_registry(dsn: str) -> bool:
    """Reverse only V2; V1 and all entity data remain intact."""
    with closing(psycopg2.connect(dsn)) as conn:
        with conn:
            with conn.cursor() as cur:
                cur.execute("SELECT pg_advisory_xact_lock(74901901)")
                cur.execute("SELECT to_regclass('oke.entity_types')")
                if cur.fetchone()[0] is None:
                    return False
                cur.execute("ALTER TABLE oke.entities DROP CONSTRAINT entities_entity_type_fk")
                cur.execute("DROP TABLE oke.entity_types")
                cur.execute("DELETE FROM oke.schema_migrations WHERE version = 2")
                return True
