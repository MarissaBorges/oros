"""Context and lexical navigation across shared Knowledge entities."""

from __future__ import annotations

from .connection import connect

from contextlib import closing
from typing import Any

import psycopg2
from psycopg2.extras import RealDictCursor

from .repository import EntityNotFound, KnowledgeCore, _entity_id, _required


class KnowledgeNavigation:
    def __init__(self, core: KnowledgeCore) -> None:
        self.core = core

    def context(self, entity_id: str) -> dict[str, Any]:
        entity = self.core.get_entity(entity_id)
        if entity is None:
            raise EntityNotFound("entity not found")
        eid = _entity_id(entity_id)
        with closing(connect(self.core.dsn)) as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("""
                    SELECT r.id, r.relation_type, r.bidirectional,
                        r.source_entity_id, r.target_entity_id,
                        other.id AS related_id, other.title AS related_title,
                        other.entity_type AS related_type, other.origin_system AS related_origin
                    FROM oke.relations r
                    JOIN oke.entities other ON other.id = CASE
                        WHEN r.source_entity_id = %s THEN r.target_entity_id ELSE r.source_entity_id END
                    WHERE (r.source_entity_id = %s OR r.target_entity_id = %s)
                        AND other.deleted_at IS NULL
                    ORDER BY other.title, r.relation_type
                """, (eid, eid, eid))
                relations = [dict(row) for row in cur.fetchall()]
                cur.execute("""
                    SELECT v.root_path, f.relative_path, f.content_hash, f.sync_state
                    FROM oke.vault_files f JOIN oke.vaults v ON v.id = f.vault_id
                    WHERE f.entity_id = %s
                """, (eid,))
                vault_file = cur.fetchone()
                cur.execute("SELECT format, stored_path, extraction_status FROM oke.documents WHERE entity_id = %s", (eid,))
                document = cur.fetchone()
                cur.execute("""
                    SELECT l.source_entity_id, e.title FROM oke.note_links l
                    JOIN oke.entities e ON e.id = l.source_entity_id
                    WHERE l.target_entity_id = %s AND e.deleted_at IS NULL ORDER BY e.title
                """, (eid,))
                backlinks = [dict(row) for row in cur.fetchall()]
                cur.execute("""
                    SELECT r.raw_ref, r.target_entity_id, r.status,
                        target.title AS target_title, f.relative_path AS target_path
                    FROM oke.vault_attachment_refs r
                    LEFT JOIN oke.entities target ON target.id = r.target_entity_id
                    LEFT JOIN oke.vault_files f ON f.entity_id = r.target_entity_id
                    WHERE r.source_entity_id = %s ORDER BY r.raw_ref
                """, (eid,))
                attachments = [dict(row) for row in cur.fetchall()]
                cur.execute("""
                    SELECT r.source_entity_id, source.title AS source_title, r.raw_ref
                    FROM oke.vault_attachment_refs r
                    JOIN oke.entities source ON source.id = r.source_entity_id
                    WHERE r.target_entity_id = %s AND source.deleted_at IS NULL
                    ORDER BY source.title
                """, (eid,))
                attachment_backlinks = [dict(row) for row in cur.fetchall()]
        return {"entity": entity, "tags": self.core.list_tags(entity_id),
                "relations": relations, "backlinks": backlinks,
                "attachments": attachments, "attachment_backlinks": attachment_backlinks,
                "vault_file": dict(vault_file) if vault_file else None,
                "document": dict(document) if document else None}

    def search(self, query: str, *, entity_type: str | None = None,
               origin: str | None = None, limit: int = 30) -> list[dict[str, Any]]:
        query = _required(query, "query")
        with closing(connect(self.core.dsn)) as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("""
                    SELECT e.id, e.entity_type, e.title, e.origin_system,
                        d.format AS document_format, vf.relative_path AS vault_path
                    FROM oke.entities e
                    LEFT JOIN oke.notes n ON n.entity_id = e.id
                    LEFT JOIN oke.documents d ON d.entity_id = e.id
                    LEFT JOIN oke.vault_files vf ON vf.entity_id = e.id
                    WHERE e.deleted_at IS NULL
                      AND (%s IS NULL OR e.entity_type = %s)
                      AND (%s IS NULL OR e.origin_system = %s)
                      AND (e.title ILIKE %s
                        OR n.content ILIKE %s
                        OR EXISTS (SELECT 1 FROM oke.document_sections s
                            WHERE s.document_entity_id = e.id AND s.text ILIKE %s))
                    ORDER BY e.updated_at DESC, e.id LIMIT %s
                """, (entity_type, entity_type, origin, origin,
                      f"%{query}%", f"%{query}%", f"%{query}%", max(1, min(limit, 100))))
                return [dict(row) for row in cur.fetchall()]

    def add_relation(self, source_id: str, target_id: str, relation_type: str,
                     *, bidirectional: bool = False) -> dict[str, Any]:
        if not isinstance(bidirectional, bool):
            raise ValueError("bidirectional must be boolean")
        return self.core.link_entities(source_id, target_id, relation_type, bidirectional=bidirectional)

    def add_tag(self, entity_id: str, name: str) -> dict[str, Any]:
        return self.core.add_tag(entity_id, name)
