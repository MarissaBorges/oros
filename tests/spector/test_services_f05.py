"""F05 service catalog editing, recovery, search and HTTP checks."""

import json
import os
import sqlite3

import django
import pytest
from django.test import Client

from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.spector.models import Campaign, Service
from backend.spector.repository import SpectorRepository
from backend.spector.services import ServiceCatalog, ServiceConflict
from backend.spector import views

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")
django.setup()


@pytest.fixture
def catalog(tmp_path):
    db = SQLiteDatabase(tmp_path / "catalog.sqlite3")
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    return ServiceCatalog(SpectorRepository(db))


def filled_service(name="Automação", slug="automacao"):
    return {"name": name, "slug": slug, "short_description": "Menos filas", "full_description": "Automatiza atendimento.",
            "problems_solved": ["Fila de atendimento"], "benefits": ["Resposta rápida"],
            "deliverables": ["Fluxo implantado"], "requirements": ["Canal digital"],
            "limitations": ["Depende de integração"], "case_studies": ["Clínica A: 20% menos espera"],
            "sales_arguments": ["Reduz espera"], "objections": ["Custo inicial"],
            "responses_to_objections": ["Implantação em fases"], "keywords": ["clínica", "fila"], "status": "active"}


def test_create_edit_archive_preserves_immutable_versions(catalog):
    created = catalog.create(filled_service())
    changed = catalog.update(created.id, {"benefits": ["Atendimento mais ágil"]}, expected_version=1)
    assert changed.benefits == ["Atendimento mais ágil"]
    with pytest.raises(ServiceConflict):
        catalog.update(created.id, {"name": "Edição antiga"}, expected_version=1)
    archived = catalog.archive(created.id, expected_version=2)
    assert archived.status == "archived"
    assert catalog.search("Automação") == []
    assert catalog.search("Automação", include_archived=True) == [archived]
    versions = catalog.versions(created.id)
    assert [version.version for version in versions] == [3, 2, 1]
    assert versions[-1].snapshot["benefits"] == ["Resposta rápida"]
    assert versions[0].snapshot["status"] == "archived"
    assert len(catalog.repository.history(Service, created.id)) == 3
    with pytest.raises(ValueError, match="cannot be edited"):
        catalog.update(created.id, {"name": "Reativado"}, expected_version=3)
    with catalog.repository.db.transaction() as conn:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("DELETE FROM spector_service_version WHERE service_id=?", (created.id,))


def test_search_content_literal_wildcards_and_campaign_isolation(catalog):
    first = catalog.create(filled_service())
    second = catalog.create(filled_service("Análise", "analise") | {"keywords": ["financeiro 100%"], "case_studies": ["Banco B"]})
    one = catalog.repository.save(Campaign(name="Campanha 1", service_ids=[first.id]))
    two = catalog.repository.save(Campaign(name="Campanha 2", service_ids=[second.id]))
    assert catalog.search("clínica", campaign_id=one.id) == [first]
    assert catalog.search("clínica", campaign_id=two.id) == []
    assert catalog.search("100%") == [second]
    assert catalog.search("100_") == []
    assert catalog.search("", campaign_id="absent") == []


def test_required_content_unique_slug_and_restart(catalog):
    with pytest.raises(ValueError, match="Active service requires"):
        catalog.create({"name": "Incompleto", "slug": "incompleto", "status": "active"})
    with pytest.raises(ValueError, match="nonempty"):
        catalog.create({"name": "Inválido", "slug": "invalido", "requirements": [""]})
    with pytest.raises(ValueError, match="Unknown service fields"):
        catalog.create({"name": "Inválido", "slug": "invalido", "id": "injected"})
    with pytest.raises(ValueError, match="Archive an existing"):
        catalog.create({"name": "Novo", "slug": "novo", "status": "archived"})
    assert catalog.create({"name": "Consultoria técnica"}).slug == "consultoria-tecnica"
    saved = catalog.create(filled_service())
    with pytest.raises(sqlite3.IntegrityError):
        catalog.create(filled_service("Outro", "automacao"))
    restarted = ServiceCatalog(SpectorRepository(SQLiteDatabase(catalog.repository.db.db_path)))
    assert restarted.get(saved.id) == saved
    assert restarted.search("Fluxo implantado") == [saved]
    assert restarted.versions(saved.id)[0].version == 1


def test_http_editor_crud_csrf_and_errors(catalog, monkeypatch):
    from backend.spector.security import SpectorSecurityService

    sec = SpectorSecurityService(catalog.repository)
    _, op_token = sec.issue_token(label="test-admin", role="admin", created_by="pytest")
    monkeypatch.setattr(views, "_enabled", lambda: True)
    monkeypatch.setattr(views, "_catalog", lambda: catalog)
    monkeypatch.setattr(views, "_security", lambda: sec)
    client = Client(enforce_csrf_checks=True, HTTP_HOST="localhost", HTTP_AUTHORIZATION=f"Bearer {op_token}")
    page = client.get("/api/spector/catalog")
    assert page.status_code == 200 and b"Base de servi" in page.content
    assert client.post("/api/spector/services", data="{}", content_type="application/json").status_code == 403
    token = client.cookies["csrftoken"].value
    headers = {"HTTP_X_CSRFTOKEN": token}
    created = client.post("/api/spector/services", data=json.dumps(filled_service()),
                          content_type="application/json", **headers)
    assert created.status_code == 201
    service_id = created.json()["id"]
    assert client.get(f"/api/spector/services/{service_id}").status_code == 200
    assert len(client.get("/api/spector/services?q=fila").json()["services"]) == 1
    updated = client.patch(f"/api/spector/services/{service_id}", data='{"expected_version":1,"name":"Nova oferta"}',
                           content_type="application/json", **headers)
    assert updated.status_code == 200
    stale = client.patch(f"/api/spector/services/{service_id}", data='{"expected_version":1,"name":"Antiga"}',
                         content_type="application/json", **headers)
    assert stale.status_code == 409
    assert len(client.get(f"/api/spector/services/{service_id}/versions").json()["versions"]) == 2
    archive = client.post(f"/api/spector/services/{service_id}/archive", data='{"expected_version":2}',
                          content_type="application/json", **headers)
    assert archive.status_code == 200 and archive.json()["status"] == "archived"
    assert client.get("/api/spector/services").json()["services"] == []
    assert client.get("/api/spector/services?include_archived=1").json()["services"][0]["id"] == service_id
    assert client.get("/api/spector/services/missing").status_code == 404
    assert client.post("/api/spector/services", data="[]", content_type="application/json", **headers).status_code == 400


def test_disabled_catalog_does_not_initialize_application(monkeypatch):
    monkeypatch.setattr(views, "_enabled", lambda: False)
    monkeypatch.setattr(views, "_catalog", lambda: (_ for _ in ()).throw(AssertionError("initialized")))
    client = Client(HTTP_HOST="localhost")
    assert client.get("/api/spector/catalog").status_code == 404
    assert client.get("/api/spector/services").status_code == 404


def test_catalog_rejects_remote_access_even_when_enabled(catalog, monkeypatch):
    monkeypatch.setattr(views, "_enabled", lambda: True)
    monkeypatch.setattr(views, "_catalog", lambda: catalog)
    remote = Client(HTTP_HOST="localhost", REMOTE_ADDR="192.0.2.10")
    assert remote.get("/api/spector/catalog").status_code == 403
    assert remote.get("/api/spector/services").status_code == 403
    wrong_host = Client(HTTP_HOST="public.example.org", REMOTE_ADDR="127.0.0.1")
    assert wrong_host.get("/api/spector/services").status_code in (400, 403)
