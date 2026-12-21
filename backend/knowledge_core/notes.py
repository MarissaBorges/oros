"""Native Markdown notes stored in PostgreSQL, independent of any vault."""

from __future__ import annotations

from .connection import connect

import hashlib
import re
from contextlib import closing
from typing import Any
from uuid import uuid4

from .connection import RealDictCursor

from .repository import EntityNotFound, KnowledgeCore, _entity_id, _required


_WIKILINK = re.compile(r"\[\[([^\]|#]+)(?:#[^\]]+)?(?:\|[^\]]+)?\]\]")


class NoteConflict(ValueError):
    """An expected content hash does not match the current revision."""


def _hash(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


class NoteService:
    def __init__(self, core: KnowledgeCore) -> None:
        self.core = core

    def _replace_links(self, cur, entity_id: str, content: str) -> None:
        cur.execute("DELETE FROM oke.note_links WHERE source_entity_id = %s", (entity_id,))
        for ref in dict.fromkeys(match.strip() for match in _WIKILINK.findall(content) if match.strip()):
            cur.execute("""
                SELECT e.id FROM oke.entities e JOIN oke.notes n ON n.entity_id = e.id
                WHERE e.title = %s AND e.deleted_at IS NULL LIMIT 2
            """, (ref,))
            candidates = cur.fetchall()
            target = candidates[0]["id"] if len(candidates) == 1 else None
            cur.execute("""
                INSERT INTO oke.note_links (source_entity_id, target_ref, target_entity_id)
                VALUES (%s, %s, %s)
            """, (entity_id, ref, target))

    def create(self, title: str, content: str = "", *, origin_key: str | None = None) -> dict[str, Any]:
        title = _required(title, "title")
        if not isinstance(content, str):
            raise TypeError("content must be text")
        key = origin_key or f"native_note:{uuid4()}"
        entity = self.core.register_entity(
            entity_type="note", origin_system="oros_native", origin_key=key, title=title,
        )
        digest = _hash(content)
        with closing(connect(self.core.dsn)) as conn:
            with conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute("""
                        INSERT INTO oke.notes (entity_id, content, content_hash)
                        VALUES (%s, %s, %s) ON CONFLICT (entity_id) DO NOTHING
                        RETURNING *
                    """, (entity["id"], content, digest))
                    row = cur.fetchone()
                    if row is None:
                        cur.execute("SELECT * FROM oke.notes WHERE entity_id = %s", (entity["id"],))
                        row = cur.fetchone()
                    else:
                        cur.execute("""
                            INSERT INTO oke.note_revisions (entity_id, revision, content, content_hash)
                            VALUES (%s, 1, %s, %s)
                        """, (entity["id"], content, digest))
                        self._replace_links(cur, entity["id"], content)
                        cur.execute("""
                            SELECT count(*) AS matches FROM oke.entities e JOIN oke.notes n ON n.entity_id = e.id
                            WHERE e.title = %s AND e.deleted_at IS NULL
                        """, (title,))
                        if cur.fetchone()["matches"] == 1:
                            cur.execute("""
                                UPDATE oke.note_links SET target_entity_id = %s
                                WHERE target_ref = %s AND target_entity_id IS NULL
                            """, (entity["id"], title))
                    return {**dict(row), "title": entity["title"]}

    def get(self, entity_id: str) -> dict[str, Any] | None:
        eid = _entity_id(entity_id)
        with closing(connect(self.core.dsn)) as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("""
                    SELECT n.*, e.title FROM oke.notes n JOIN oke.entities e ON e.id = n.entity_id
                    WHERE n.entity_id = %s AND e.deleted_at IS NULL
                """, (eid,))
                row = cur.fetchone()
                return dict(row) if row else None

    def update(self, entity_id: str, content: str, *, expected_hash: str) -> dict[str, Any]:
        eid = _entity_id(entity_id)
        if not isinstance(content, str):
            raise TypeError("content must be text")
        digest = _hash(content)
        with closing(connect(self.core.dsn)) as conn:
            with conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute("""
                        SELECT n.content_hash, e.deleted_at FROM oke.notes n
                        JOIN oke.entities e ON e.id = n.entity_id
                        WHERE n.entity_id = %s FOR UPDATE OF n
                    """, (eid,))
                    prior = cur.fetchone()
                    if prior is None or prior["deleted_at"] is not None:
                        raise EntityNotFound("note is not active")
                    if prior["content_hash"] != expected_hash:
                        raise NoteConflict("note changed since it was read")
                    if prior["content_hash"] != digest:
                        cur.execute("""
                            UPDATE oke.notes SET content = %s, content_hash = %s, updated_at = now()
                            WHERE entity_id = %s RETURNING *
                        """, (content, digest, eid))
                        row = cur.fetchone()
                        cur.execute("""
                            INSERT INTO oke.note_revisions (entity_id, revision, content, content_hash)
                            SELECT %s, COALESCE(MAX(revision), 0) + 1, %s, %s
                            FROM oke.note_revisions WHERE entity_id = %s
                        """, (eid, content, digest, eid))
                        self._replace_links(cur, eid, content)
                    else:
                        cur.execute("SELECT * FROM oke.notes WHERE entity_id = %s", (eid,))
                        row = cur.fetchone()
                    return dict(row)

    def links(self, entity_id: str) -> list[dict[str, Any]]:
        with closing(connect(self.core.dsn)) as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("SELECT * FROM oke.note_links WHERE source_entity_id = %s ORDER BY target_ref", (_entity_id(entity_id),))
                return [dict(row) for row in cur.fetchall()]

    def backlinks(self, entity_id: str) -> list[dict[str, Any]]:
        with closing(connect(self.core.dsn)) as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("""
                    SELECT l.source_entity_id, e.title FROM oke.note_links l
                    JOIN oke.entities e ON e.id = l.source_entity_id
                    WHERE l.target_entity_id = %s AND e.deleted_at IS NULL ORDER BY e.title
                """, (_entity_id(entity_id),))
                return [dict(row) for row in cur.fetchall()]

    def search(self, query: str, *, limit: int = 20) -> list[dict[str, Any]]:
        query = _required(query, "query")
        with closing(connect(self.core.dsn)) as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("""
                    SELECT n.entity_id, e.title, left(n.content, 400) AS excerpt, n.content_hash
                    FROM oke.notes n JOIN oke.entities e ON e.id = n.entity_id
                    WHERE e.deleted_at IS NULL AND (
                        e.title ILIKE %s OR to_tsvector('simple', n.content) @@ plainto_tsquery('simple', %s)
                    ) ORDER BY n.updated_at DESC LIMIT %s
                """, (f"%{query}%", query, max(1, min(limit, 100))))
                return [dict(row) for row in cur.fetchall()]

    def list_notes(self, *, limit: int = 50) -> list[dict[str, Any]]:
        with closing(connect(self.core.dsn)) as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("""
                    SELECT n.entity_id, e.title, left(n.content, 400) AS excerpt, n.content_hash,
                        n.updated_at FROM oke.notes n JOIN oke.entities e ON e.id = n.entity_id
                    WHERE e.deleted_at IS NULL ORDER BY n.updated_at DESC LIMIT %s
                """, (max(1, min(limit, 100)),))
                return [dict(row) for row in cur.fetchall()]

    def delete(self, entity_id: str) -> dict[str, Any]:
        eid = _entity_id(entity_id)
        if self.get(eid) is None:
            raise EntityNotFound("note not found")
        return self.core.archive_entity(eid)
