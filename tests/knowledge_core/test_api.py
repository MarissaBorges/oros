from __future__ import annotations

import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
import django
from django.test import Client

from backend.knowledge_core import KnowledgeCore
from backend.knowledge_core import api

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")
django.setup()


@pytest.fixture
def client_with_core(monkeypatch, tmp_path):
    dsn = os.getenv("OROS_TEST_PG_DSN", "")
    if "dbname=oros_oke_f1" not in dsn and os.getenv("CI"):
        pytest.fail("OROS_TEST_PG_DSN must target isolated PostgreSQL in CI (AUD-07)")
    if "dbname=oros_oke_f1" not in dsn:
        pytest.skip("F2 API tests require isolated PostgreSQL")
    core = KnowledgeCore(dsn)
    core.migrate()
    monkeypatch.setattr(api, "get_application", lambda: SimpleNamespace(knowledge_core=core))
    monkeypatch.setattr(api, "ROOT", tmp_path)
    vault = tmp_path / "vault"
    vault.mkdir()
    monkeypatch.setattr(api, "_resolve_vault_root", lambda: vault)
    return Client(), vault


def test_native_note_api_reports_conflict_and_backlinks(client_with_core):
    client, _ = client_with_core
    from uuid import uuid4
    target_title = f"Target API {uuid4()}"
    first = client.post("/api/knowledge/native-notes", data=json.dumps({"title": target_title}), content_type="application/json")
    assert first.status_code == 201
    target = first.json()["note"]
    second = client.post("/api/knowledge/native-notes", data=json.dumps({"title": f"Source API {uuid4()}", "content": f"[[{target_title}]]"}), content_type="application/json")
    assert second.status_code == 201
    source = second.json()["note"]
    detail = client.get(f"/api/knowledge/native-notes/{target['entity_id']}")
    assert detail.status_code == 200
    assert detail.json()["backlinks"][0]["source_entity_id"] == source["entity_id"]
    assert any(item["entity_id"] == source["entity_id"] for item in client.get("/api/knowledge/native-notes?q=Source").json()["notes"])
    conflict = client.put(f"/api/knowledge/native-notes/{source['entity_id']}", data=json.dumps({"content": "new", "expected_hash": "bad"}), content_type="application/json")
    assert conflict.status_code == 409


def test_vault_inventory_api_indexes_without_modifying_file(client_with_core):
    client, vault = client_with_core
    path = vault / "external.md"
    path.write_text("# external", encoding="utf-8")
    before = path.read_bytes()
    scan = client.post("/api/knowledge/vault-inventory")
    assert scan.status_code == 200
    assert scan.json()["scan"]["created"] == 1
    assert client.get("/api/knowledge/vault-inventory").json()["files"][0]["relative_path"] == "external.md"
    assert path.read_bytes() == before
    item = client.get("/api/knowledge/vault-inventory").json()["files"][0]
    conflict = client.put("/api/knowledge/vault-inventory", data=json.dumps({
        "path": "external.md", "content": "# ours", "expected_hash": "stale",
    }), content_type="application/json")
    assert conflict.status_code == 409
    assert path.read_bytes() == before
    # Reindexing detects and clears a resolved conflict before an explicit write.
    assert client.post("/api/knowledge/vault-inventory").status_code == 200
    saved = client.put("/api/knowledge/vault-inventory", data=json.dumps({
        "path": "external.md", "content": "# ours", "expected_hash": item["content_hash"],
    }), content_type="application/json")
    assert saved.status_code == 200
    assert path.read_text() == "# ours"
    assert Path(saved.json()["backup_path"]).read_bytes() == before


def test_library_upload_and_pdf_view(client_with_core, tmp_path):
    client, _ = client_with_core
    from tests.knowledge_core.test_knowledge_library import _minimal_pdf
    source = tmp_path / "paper.pdf"
    _minimal_pdf(source, "Library API test")
    with source.open("rb") as handle:
        upload = client.post("/api/library/documents", {"file": handle})
    assert upload.status_code == 201
    document = upload.json()["document"]
    assert document["extraction_status"] == "ready"
    assert client.get("/api/library/documents?q=Library").json()["documents"][0]["page_number"] == 1
    view = client.get(f"/api/library/documents/{document['entity_id']}?raw=1")
    assert view.status_code == 200
    assert view["Content-Type"] == "application/pdf"
    assert b"%PDF" in b"".join(view.streaming_content)


def test_core_unavailable_is_explicit(monkeypatch):
    monkeypatch.setattr(api, "get_application", lambda: SimpleNamespace(knowledge_core=None))
    response = Client().get("/api/knowledge/native-notes")
    assert response.status_code == 503
