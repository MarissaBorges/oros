"""PostgreSQL service boundary for shared identities and relationships."""

from __future__ import annotations

from contextlib import closing
from typing import Any
from uuid import UUID, uuid4

import psycopg2
from psycopg2.extras import Json, RealDictCursor

from .connection import connect, is_sqlite, sqlite_path
from .migrations import apply_migrations


class EntityConflict(ValueError):
    """An origin key is already bound to a different type or tombstone."""


class EntityNotFound(LookupError):
    """An identity is absent or no longer active."""


def _required(value: str, name: str) -> str:
    clean = str(value).strip()
    if not clean:
        raise ValueError(f"{name} is required")
    return clean


def _entity_id(value: str | UUID) -> str:
    return str(value if isinstance(value, UUID) else UUID(str(value)))


class KnowledgeCore:
    """Synchronous internal API; each operation owns one database transaction."""

    def __init__(self, dsn: str) -> None:
        self.dsn = _required(dsn, "dsn")

    def migrate(self) -> list[int]:
        if is_sqlite(self.dsn):
            from .sqlite_migrations import apply_sqlite_migrations
            return apply_sqlite_migrations(sqlite_path(self.dsn))
        return apply_migrations(self.dsn)

    def register_entity_type(self, key: str, module: str) -> dict[str, Any]:
        key, module = _required(key, "key"), _required(module, "module")
        with closing(connect(self.dsn)) as conn:
            with conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute("""
                        INSERT INTO oke.entity_types (key, module) VALUES (%s, %s)
                        ON CONFLICT (key) DO NOTHING RETURNING *
                    """, (key, module))
                    row = cur.fetchone()
                    if row is None:
                        cur.execute("SELECT * FROM oke.entity_types WHERE key = %s", (key,))
                        row = cur.fetchone()
                        if row["module"] != module:
                            raise EntityConflict("entity type belongs to another module")
                    return dict(row)

    def register_entity(
        self, *, entity_type: str, origin_system: str, origin_key: str,
        title: str, metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        with closing(connect(self.dsn)) as conn:
            with conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    return self._register_entity_on(cur, entity_type=entity_type,
                                                     origin_system=origin_system,
                                                     origin_key=origin_key,
                                                     title=title, metadata=metadata)

    def _register_entity_on(
        self, cur, *, entity_type: str, origin_system: str, origin_key: str,
        title: str, metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """AUD-08: register_entity logic on a caller-owned cursor/transaction.

        Lets bulk callers (vault scan) share one connection instead of
        opening one per entity. Public register_entity delegates here.
        """
        entity_type = _required(entity_type, "entity_type")
        origin_system = _required(origin_system, "origin_system")
        origin_key = _required(origin_key, "origin_key")
        title = _required(title, "title")
        metadata = {} if metadata is None else metadata
        if not isinstance(metadata, dict):
            raise TypeError("metadata must be an object")
        # The unique constraint resolves concurrent registrations.
        cur.execute("""
            INSERT INTO oke.entities (id, entity_type, origin_system, origin_key, title, metadata)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (origin_system, origin_key) DO NOTHING
            RETURNING *
        """, (str(uuid4()), entity_type, origin_system, origin_key, title, Json(metadata)))
        row = cur.fetchone()
        operation = "created" if row is not None else None
        if row is None:
            cur.execute("""
                SELECT * FROM oke.entities WHERE origin_system = %s AND origin_key = %s FOR UPDATE
            """, (origin_system, origin_key))
            row = cur.fetchone()
            if row is None:
                raise RuntimeError("identity registration failed")
            if row["deleted_at"] is not None or row["entity_type"] != entity_type:
                raise EntityConflict("origin key is already assigned")
            if row["title"] != title or row["metadata"] != metadata:
                cur.execute("""
                    UPDATE oke.entities SET title = %s, metadata = %s, updated_at = now()
                    WHERE id = %s RETURNING *
                """, (title, Json(metadata), row["id"]))
                row = cur.fetchone()
                operation = "updated"
        if operation is not None:
            cur.execute("SELECT COALESCE(MAX(version), 0) + 1 AS next_version FROM oke.entity_versions WHERE entity_id = %s", (row["id"],))
            next_version = cur.fetchone()["next_version"]
            # A version records the identity state; no content body is copied.
            cur.execute("""
                INSERT INTO oke.entity_versions (entity_id, version, title, metadata, operation)
                VALUES (%s, %s, %s, %s, %s)
            """, (row["id"], next_version, row["title"], Json(row["metadata"]), operation))
        return dict(row)

    def get_entity(self, entity_id: str | UUID, *, include_deleted: bool = False) -> dict[str, Any] | None:
        with closing(connect(self.dsn)) as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("SELECT * FROM oke.entities WHERE id = %s", (_entity_id(entity_id),))
                row = cur.fetchone()
                return dict(row) if row and (include_deleted or row["deleted_at"] is None) else None

    def link_entities(
        self, source_id: str | UUID, target_id: str | UUID, relation_type: str,
        *, bidirectional: bool = False, metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        source, target = _entity_id(source_id), _entity_id(target_id)
        if source == target:
            raise ValueError("self relations are not allowed")
        relation_type = _required(relation_type, "relation_type")
        metadata = {} if metadata is None else metadata
        if not isinstance(metadata, dict):
            raise TypeError("metadata must be an object")
        if bidirectional and str(source) > str(target):
            source, target = target, source
        with closing(connect(self.dsn)) as conn:
            with conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute("""
                        SELECT id FROM oke.entities WHERE id IN (%s, %s) AND deleted_at IS NULL
                        ORDER BY id FOR SHARE
                    """, (source, target))
                    if len(cur.fetchall()) != 2:
                        raise EntityNotFound("both endpoints must be active")
                    cur.execute("""
                        INSERT INTO oke.relations (id, source_entity_id, target_entity_id,
                                                   relation_type, bidirectional, metadata)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        ON CONFLICT (source_entity_id, target_entity_id, relation_type, bidirectional)
                        DO UPDATE SET metadata = EXCLUDED.metadata
                        RETURNING *
                    """, (str(uuid4()), source, target, relation_type, bidirectional, Json(metadata)))
                    return dict(cur.fetchone())

    def list_relations(self, entity_id: str | UUID, *, direction: str = "both") -> list[dict[str, Any]]:
        if direction not in {"incoming", "outgoing", "both"}:
            raise ValueError("invalid direction")
        eid = _entity_id(entity_id)
        clause = {
            "incoming": "target_entity_id = %s OR (bidirectional AND source_entity_id = %s)",
            "outgoing": "source_entity_id = %s OR (bidirectional AND target_entity_id = %s)",
            "both": "source_entity_id = %s OR target_entity_id = %s",
        }[direction]
        with closing(connect(self.dsn)) as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(f"SELECT * FROM oke.relations WHERE {clause} ORDER BY created_at, id", (eid, eid))
                return [dict(row) for row in cur.fetchall()]

    def add_tag(self, entity_id: str | UUID, name: str, *, namespace: str = "global") -> dict[str, Any]:
        eid, name, namespace = _entity_id(entity_id), _required(name, "name"), _required(namespace, "namespace")
        with closing(connect(self.dsn)) as conn:
            with conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute("SELECT 1 FROM oke.entities WHERE id = %s AND deleted_at IS NULL FOR SHARE", (eid,))
                    if cur.fetchone() is None:
                        raise EntityNotFound("entity must be active")
                    cur.execute("""
                        INSERT INTO oke.tags (id, namespace, name) VALUES (%s, %s, %s)
                        ON CONFLICT (namespace, name) DO UPDATE SET name = EXCLUDED.name RETURNING *
                    """, (str(uuid4()), namespace, name))
                    tag = dict(cur.fetchone())
                    cur.execute("""
                        INSERT INTO oke.entity_tags (entity_id, tag_id) VALUES (%s, %s)
                        ON CONFLICT DO NOTHING
                    """, (eid, tag["id"]))
                    return tag

    def list_tags(self, entity_id: str | UUID) -> list[dict[str, Any]]:
        with closing(connect(self.dsn)) as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("""
                    SELECT t.* FROM oke.tags t JOIN oke.entity_tags et ON et.tag_id = t.id
                    WHERE et.entity_id = %s ORDER BY t.namespace, t.name
                """, (_entity_id(entity_id),))
                return [dict(row) for row in cur.fetchall()]

    def list_versions(self, entity_id: str | UUID) -> list[dict[str, Any]]:
        with closing(connect(self.dsn)) as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("""
                    SELECT * FROM oke.entity_versions WHERE entity_id = %s ORDER BY version
                """, (_entity_id(entity_id),))
                return [dict(row) for row in cur.fetchall()]

    def archive_entity(self, entity_id: str | UUID) -> dict[str, Any]:
        with closing(connect(self.dsn)) as conn:
            with conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute("""
                        UPDATE oke.entities SET deleted_at = COALESCE(deleted_at, now()), updated_at = now()
                        WHERE id = %s RETURNING *
                    """, (_entity_id(entity_id),))
                    row = cur.fetchone()
                    if row is None:
                        raise EntityNotFound("entity not found")
                    cur.execute("SELECT 1 FROM oke.entity_versions WHERE entity_id = %s AND operation = 'archived'", (row["id"],))
                    if cur.fetchone() is None:
                        cur.execute("SELECT COALESCE(MAX(version), 0) + 1 AS next_version FROM oke.entity_versions WHERE entity_id = %s", (row["id"],))
                        version = cur.fetchone()["next_version"]
                        cur.execute("""
                            INSERT INTO oke.entity_versions (entity_id, version, title, metadata, operation)
                            VALUES (%s, %s, %s, %s, 'archived')
                        """, (row["id"], version, row["title"], Json(row["metadata"])))
                    return dict(row)
