"""Cross-module search, tags and relation navigation contracts."""

from __future__ import annotations

import os
import json
from uuid import uuid4

import pytest

from backend.knowledge_core import KnowledgeCore, LibraryService, NoteService
from backend.knowledge_core.navigation import KnowledgeNavigation
from tests.knowledge_core.test_knowledge_library import _minimal_pdf
from tests.knowledge_core.test_api import client_with_core


@pytest.fixture(scope="module")
def core():
    dsn = os.getenv("OROS_TEST_PG_DSN", "")
    if "dbname=oros_oke_f1" not in dsn:
        pytest.skip("isolated OKE PostgreSQL required")
    service = KnowledgeCore(dsn)
    service.migrate()
    return service


def test_notes_documents_tags_and_relations_share_context(core, tmp_path):
    navigation = KnowledgeNavigation(core)
    note = NoteService(core).create(f"RAG note {uuid4()}", "Knowledge retrieval for OROS")
    pdf = tmp_path / f"reference-{uuid4()}.pdf"
    _minimal_pdf(pdf, "Retrieval architecture")
    library = LibraryService(core, tmp_path / "stored")
    document = library.import_file(pdf)
    library.extract(document["entity_id"])
    navigation.add_tag(note["entity_id"], "rag")
    navigation.add_tag(document["entity_id"], "rag")
    navigation.add_relation(note["entity_id"], document["entity_id"], "references")

    note_context = navigation.context(note["entity_id"])
    document_context = navigation.context(document["entity_id"])
    assert any(item["related_id"] == document["entity_id"] and item["relation_type"] == "references"
               for item in note_context["relations"])
    assert any(item["related_id"] == note["entity_id"] and item["relation_type"] == "references"
               for item in document_context["relations"])
    assert "rag" in [tag["name"] for tag in note_context["tags"]]
    assert "rag" in [tag["name"] for tag in document_context["tags"]]
    hits = navigation.search("Retrieval")
    ids = {hit["id"] for hit in hits}
    assert note["entity_id"] in ids and document["entity_id"] in ids
    assert document["entity_id"] in {hit["id"] for hit in navigation.search("Retrieval", entity_type="document")}


def test_navigation_api_exposes_search_tags_and_relations(client_with_core):
    client, _ = client_with_core
    first = client.post("/api/knowledge/native-notes", data=json.dumps({"title": f"Context {uuid4()}"}),
                        content_type="application/json").json()["note"]
    second = client.post("/api/knowledge/native-notes", data=json.dumps({"title": f"Reference {uuid4()}"}),
                         content_type="application/json").json()["note"]
    url = f"/api/knowledge/entities/{first['entity_id']}"
    assert client.post(url, data=json.dumps({"action": "tag", "name": "shared"}),
                       content_type="application/json").status_code == 201
    assert client.post(url, data=json.dumps({"action": "relation", "target_entity_id": second["entity_id"],
                                             "relation_type": "references"}),
                       content_type="application/json").status_code == 201
    context = client.get(url).json()["context"]
    assert context["tags"][0]["name"] == "shared"
    assert context["relations"][0]["related_id"] == second["entity_id"]
    assert client.get("/api/knowledge/search?q=Context&type=note").status_code == 200
