"""Versioned PostgreSQL schema for the shared knowledge core (optional)."""

from __future__ import annotations

from contextlib import closing

try:
    import psycopg2
    PSYCOPG2_AVAILABLE = True
except ImportError:  # pragma: no cover - optional dependency
    psycopg2 = None
    PSYCOPG2_AVAILABLE = False


def _require_psycopg2() -> None:
    if not PSYCOPG2_AVAILABLE:
        raise RuntimeError("PostgreSQL migrations require psycopg2-binary. Install with: pip install 'oros[postgres]'")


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
    ('note', 'knowledge'), ('vault_note', 'knowledge'), ('vault_attachment', 'knowledge'),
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

SCHEMA_V3 = """
CREATE TABLE oke.notes (
    entity_id UUID PRIMARY KEY REFERENCES oke.entities(id) ON DELETE RESTRICT,
    content TEXT NOT NULL,
    content_hash CHAR(64) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE oke.note_revisions (
    entity_id UUID NOT NULL REFERENCES oke.notes(entity_id) ON DELETE RESTRICT,
    revision INTEGER NOT NULL CHECK (revision > 0),
    content TEXT NOT NULL,
    content_hash CHAR(64) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (entity_id, revision)
);
CREATE TABLE oke.note_links (
    source_entity_id UUID NOT NULL REFERENCES oke.notes(entity_id) ON DELETE RESTRICT,
    target_ref TEXT NOT NULL,
    target_entity_id UUID REFERENCES oke.notes(entity_id) ON DELETE RESTRICT,
    PRIMARY KEY (source_entity_id, target_ref)
);
CREATE INDEX note_links_target_idx ON oke.note_links (target_entity_id);
CREATE INDEX notes_content_search_idx ON oke.notes
    USING GIN (to_tsvector('simple', content));

CREATE TABLE oke.vaults (
    id UUID PRIMARY KEY,
    root_path TEXT NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_scan_at TIMESTAMPTZ
);
CREATE TABLE oke.vault_files (
    vault_id UUID NOT NULL REFERENCES oke.vaults(id) ON DELETE RESTRICT,
    relative_path TEXT NOT NULL,
    entity_id UUID NOT NULL UNIQUE REFERENCES oke.entities(id) ON DELETE RESTRICT,
    device BIGINT NOT NULL,
    inode BIGINT NOT NULL,
    content_hash CHAR(64) NOT NULL,
    size_bytes BIGINT NOT NULL,
    mtime_ns BIGINT NOT NULL,
    sync_state TEXT NOT NULL DEFAULT 'indexed'
        CHECK (sync_state IN ('indexed', 'changed', 'missing', 'conflict', 'error')),
    indexed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (vault_id, relative_path)
);
CREATE INDEX vault_files_inode_idx ON oke.vault_files (vault_id, device, inode);
"""

SCHEMA_V4 = """
CREATE TABLE oke.documents (
    entity_id UUID PRIMARY KEY REFERENCES oke.entities(id) ON DELETE RESTRICT,
    sha256 CHAR(64) NOT NULL UNIQUE,
    format TEXT NOT NULL CHECK (format IN ('pdf', 'epub', 'docx')),
    title TEXT NOT NULL,
    stored_path TEXT NOT NULL,
    size_bytes BIGINT NOT NULL CHECK (size_bytes >= 0),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    extraction_status TEXT NOT NULL DEFAULT 'pending'
        CHECK (extraction_status IN ('pending', 'ready', 'needs_ocr', 'error')),
    extraction_error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE oke.document_sections (
    id UUID PRIMARY KEY,
    document_entity_id UUID NOT NULL REFERENCES oke.documents(entity_id) ON DELETE RESTRICT,
    locator TEXT NOT NULL,
    page_number INTEGER CHECK (page_number > 0),
    text TEXT NOT NULL,
    UNIQUE (document_entity_id, locator)
);
CREATE INDEX document_sections_search_idx ON oke.document_sections
    USING GIN (to_tsvector('simple', text));
"""

SCHEMA_V5 = """
CREATE TABLE oke.vault_write_history (
    id UUID PRIMARY KEY,
    vault_id UUID NOT NULL REFERENCES oke.vaults(id) ON DELETE RESTRICT,
    relative_path TEXT NOT NULL,
    entity_id UUID NOT NULL REFERENCES oke.entities(id) ON DELETE RESTRICT,
    previous_hash CHAR(64) NOT NULL,
    new_hash CHAR(64) NOT NULL,
    backup_path TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX vault_write_history_file_idx ON oke.vault_write_history
    (vault_id, relative_path, created_at DESC);
"""

SCHEMA_V6 = """
INSERT INTO oke.entity_types (key, module) VALUES ('vault_attachment', 'knowledge')
ON CONFLICT (key) DO NOTHING;
CREATE TABLE oke.vault_attachment_refs (
    source_entity_id UUID NOT NULL REFERENCES oke.entities(id) ON DELETE RESTRICT,
    raw_ref TEXT NOT NULL,
    target_entity_id UUID REFERENCES oke.entities(id) ON DELETE RESTRICT,
    status TEXT NOT NULL CHECK (status IN ('resolved', 'missing', 'invalid', 'ambiguous')),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (source_entity_id, raw_ref)
);
CREATE INDEX vault_attachment_refs_target_idx ON oke.vault_attachment_refs (target_entity_id);
"""


def apply_migrations(dsn: str) -> list[int]:
    """Apply pending Core migrations atomically; leave other schemas untouched."""
    _require_psycopg2()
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
                for version, name, sql in (
                    (3, "knowledge_notes_and_vaults", SCHEMA_V3),
                    (4, "library_documents", SCHEMA_V4),
                    (5, "vault_write_history", SCHEMA_V5),
                    (6, "vault_attachments", SCHEMA_V6),
                ):
                    cur.execute("SELECT version FROM oke.schema_migrations WHERE version = %s", (version,))
                    if cur.fetchone() is None:
                        cur.execute(sql)
                        cur.execute(
                            "INSERT INTO oke.schema_migrations (version, name) VALUES (%s, %s)",
                            (version, name),
                        )
                        applied.append(version)
    return applied


def rollback_type_registry(dsn: str) -> bool:
    """Reverse only V2; V1 and all entity data remain intact."""
    _require_psycopg2()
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
