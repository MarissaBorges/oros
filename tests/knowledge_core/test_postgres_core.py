"""F1 contract tests against an explicitly isolated PostgreSQL database."""

from __future__ import annotations

import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from uuid import uuid4

import pytest
import psycopg2

from backend.knowledge_core import EntityConflict, EntityNotFound, KnowledgeCore, backfill_knowledge_identities
from backend.knowledge_core.migrations import rollback_type_registry
from backend.app.bootstrap import create_application


@pytest.fixture(scope="module")
def core() -> KnowledgeCore:
    dsn = os.getenv("OROS_TEST_PG_DSN", "")
    if not dsn and os.getenv("CI"):
        pytest.fail("OROS_TEST_PG_DSN is required in CI (AUD-07: no silent skip)")
    if not dsn:
        pytest.skip("OROS_TEST_PG_DSN is required for PostgreSQL integration tests")
    # Refuse to run this suite on an operational database.
    if "dbname=oros_oke_f1" not in dsn:
        pytest.fail("OROS_TEST_PG_DSN must target the isolated oros_oke_f1 database")
    service = KnowledgeCore(dsn)
    assert service.migrate() in ([1, 2, 3, 4, 5, 6], [2, 3, 4, 5, 6], [3, 4, 5, 6], [5, 6], [6], [])
    return service


def _entity(core: KnowledgeCore, kind: str, name: str):
    return core.register_entity(
        entity_type=kind, origin_system="oke_test", origin_key=f"{kind}:{uuid4()}", title=name,
    )


def test_migration_is_idempotent(core: KnowledgeCore):
    assert core.migrate() == []


def test_entity_type_registry(core: KnowledgeCore):
    assert core.register_entity_type("custom_note", "knowledge")["module"] == "knowledge"
    assert core.register_entity_type("custom_note", "knowledge")["key"] == "custom_note"
    with pytest.raises(EntityConflict):
        core.register_entity_type("custom_note", "study")


def test_identity_is_stable_unique_and_versioned(core: KnowledgeCore):
    key = f"course:{uuid4()}"
    first = core.register_entity(entity_type="course", origin_system="study", origin_key=key, title="RAG")
    second = core.register_entity(entity_type="course", origin_system="study", origin_key=key, title="RAG")
    changed = core.register_entity(entity_type="course", origin_system="study", origin_key=key, title="RAG avançado")
    assert first["id"] == second["id"] == changed["id"]
    versions = core.list_versions(first["id"])
    assert [(v["version"], v["operation"]) for v in versions] == [(1, "created"), (2, "updated")]
    with pytest.raises(EntityConflict):
        core.register_entity(entity_type="project", origin_system="study", origin_key=key, title="Colisão")


def test_concurrent_registration_keeps_one_identity(core: KnowledgeCore):
    key = f"note:{uuid4()}"
    def register(_):
        return core.register_entity(entity_type="note", origin_system="knowledge", origin_key=key, title="Shared")
    with ThreadPoolExecutor(max_workers=8) as pool:
        ids = [row["id"] for row in pool.map(register, range(16))]
    assert len(set(ids)) == 1
    assert len(core.list_versions(ids[0])) == 1


def test_directed_and_bidirectional_relations(core: KnowledgeCore):
    note = _entity(core, "note", "Nota")
    project = _entity(core, "project", "OROS")
    course = _entity(core, "course", "RAG")
    edge = core.link_entities(note["id"], project["id"], "supports")
    assert core.link_entities(note["id"], project["id"], "supports")["id"] == edge["id"]
    assert edge in core.list_relations(note["id"], direction="outgoing")
    assert edge in core.list_relations(project["id"], direction="incoming")
    assert edge not in core.list_relations(project["id"], direction="outgoing")
    symmetric = core.link_entities(course["id"], project["id"], "related_to", bidirectional=True)
    assert core.link_entities(project["id"], course["id"], "related_to", bidirectional=True)["id"] == symmetric["id"]
    assert symmetric in core.list_relations(course["id"], direction="incoming")
    assert symmetric in core.list_relations(project["id"], direction="outgoing")


def test_tags_archive_and_reference_integrity(core: KnowledgeCore):
    document = _entity(core, "document", "Manual")
    project = _entity(core, "project", "OROS")
    tag = core.add_tag(document["id"], "rag")
    assert core.add_tag(document["id"], "rag")["id"] == tag["id"]
    assert [t["name"] for t in core.list_tags(document["id"])] == ["rag"]
    edge = core.link_entities(document["id"], project["id"], "used_by")
    archived = core.archive_entity(document["id"])
    assert archived["deleted_at"] is not None
    assert core.get_entity(document["id"]) is None
    assert core.get_entity(document["id"], include_deleted=True)["id"] == document["id"]
    assert core.list_relations(project["id"], direction="incoming")[0]["id"] == edge["id"]
    assert core.list_versions(document["id"])[-1]["operation"] == "archived"
    with pytest.raises(EntityNotFound):
        core.link_entities(document["id"], project["id"], "another")
    with pytest.raises(EntityConflict):
        core.register_entity(entity_type="document", origin_system=document["origin_system"], origin_key=document["origin_key"], title="Manual")
    with closing(psycopg2.connect(core.dsn)) as conn:
        with pytest.raises(psycopg2.IntegrityError), conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM oke.entities WHERE id = %s", (project["id"],))


def test_legacy_identity_backfill_is_read_only_and_idempotent(core: KnowledgeCore, tmp_path):
    source = tmp_path / "legacy.sqlite3"
    with sqlite3.connect(source) as conn:
        conn.executescript("""
            CREATE TABLE knowledge_sessions (id TEXT PRIMARY KEY, topic TEXT);
            CREATE TABLE knowledge_checkpoints (id TEXT PRIMARY KEY, sequence INTEGER);
        """)
        conn.execute("INSERT INTO knowledge_sessions VALUES (?, ?)", (f"s-{uuid4()}", "private topic"))
        conn.execute("INSERT INTO knowledge_checkpoints VALUES (?, ?)", (f"c-{uuid4()}", 3))
    before = source.read_bytes()
    assert backfill_knowledge_identities(core, source) == {"research_session": 1, "research_checkpoint": 1}
    assert backfill_knowledge_identities(core, source) == {"research_session": 1, "research_checkpoint": 1}
    assert source.read_bytes() == before


def test_type_registry_can_rollback_without_losing_entities(core: KnowledgeCore):
    entity = _entity(core, "note", "Survives rollback")
    try:
        assert rollback_type_registry(core.dsn) is True
        assert core.get_entity(entity["id"]) is not None
    finally:
        assert core.migrate() == [2]


def test_bootstrap_exposes_internal_core_without_cutting_over_sqlite(core: KnowledgeCore, tmp_path):
    app = create_application(
        db_path=tmp_path / "legacy.sqlite3", legacy_json_path=None,
        log_dir=tmp_path / "logs", knowledge_core_dsn=core.dsn, auto_start=False,
    )
    assert app.knowledge_core is not None
    assert app.knowledge_core.migrate() == []
    assert app.db.db_path == tmp_path / "legacy.sqlite3"
