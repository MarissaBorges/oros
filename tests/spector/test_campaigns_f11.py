"""F11 campaign management, opportunity filters, SSE stream, and HTTP panel tests."""

import json
import os
import sqlite3

import django
import pytest
from django.test import Client

from backend.app.bootstrap import create_application
from backend.core.event_bus import EventBus
from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.spector import views
from backend.spector.campaigns import CampaignManager, CampaignNotFound
from backend.spector.models import Company
from backend.spector.problem_detection import ProblemDetectionEngine
from backend.spector.qualification import QualificationEngine
from backend.spector.repository import SpectorRepository
from backend.spector.research import ResearchEngine, ResearchSource, StructuredResearchConnector
from backend.spector.services import ServiceCatalog
from backend.spector.strategy import SalesStrategyEngine

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")
django.setup()


@pytest.fixture
def env(tmp_path):
    db = SQLiteDatabase(tmp_path / "campaigns.sqlite3")
    assert MigrationRunner(db, ALL_MIGRATIONS).apply_pending() == list(range(1, 19))
    repo = SpectorRepository(db)
    bus = EventBus()
    catalog = ServiceCatalog(repo)
    detector = ProblemDetectionEngine(repo)
    qualifier = QualificationEngine(repo, detector)
    strategy = SalesStrategyEngine(repo, qualifier)
    campaigns = CampaignManager(repo, events=bus)
    return repo, bus, catalog, detector, qualifier, strategy, campaigns


def seed_service(catalog):
    return catalog.create(
        {
            "name": "Automação de Agenda",
            "status": "active",
            "short_description": "Agenda automatizada.",
            "full_description": "Triagem e agenda para clínicas.",
            "target_market": "Clínicas",
            "problems_solved": ["Agendamentos exclusivamente por telefone"],
            "benefits": ["Menos fila telefônica"],
            "deliverables": ["Fluxo automatizado"],
        }
    )


def test_campaign_crud_transitions_and_validation(env):
    _, bus, catalog, _, _, _, campaigns = env
    svc = seed_service(catalog)
    seen = []
    bus.subscribe("spector.*", lambda ev: seen.append(ev.event_type))

    created = campaigns.create_campaign(
        {
            "name": "Clínicas Curitiba",
            "target_market": "Clínicas",
            "target_region": "Curitiba",
            "service_ids": [svc.id],
            "configuration": {"qualification_weights": {"fit": 0.4, "need": 0.4, "timing": 0.2, "evidence": 0.0}},
        }
    )
    assert created.status == "draft"
    with pytest.raises(ValueError, match="Invalid campaign transition"):
        campaigns.pause(created.id)

    active = campaigns.activate(created.id)
    assert active.status == "active"
    paused = campaigns.pause(created.id)
    assert paused.status == "paused"
    resumed = campaigns.resume(created.id)
    assert resumed.status == "active"
    updated = campaigns.update_campaign(created.id, {"description": "Campanha regional"})
    assert updated.description == "Campanha regional"
    cancelled = campaigns.cancel(created.id)
    assert cancelled.status == "cancelled"
    with pytest.raises(ValueError, match="Cannot edit"):
        campaigns.update_campaign(created.id, {"name": "Outro nome"})

    with pytest.raises(ValueError, match="sum to 1.0"):
        campaigns.create_campaign({"name": "Inválida", "configuration": {"qualification_weights": {"fit": 1.0, "need": 0.5}}})
    assert "spector.campaign_created" in seen
    assert "spector.campaign_status_changed" in seen


def test_opportunity_listing_filters_progress_and_isolation(env):
    repo, _, catalog, detector, qualifier, strategy, campaigns = env
    svc = seed_service(catalog)
    camp = campaigns.create_campaign({"name": "Camp 1", "status": "active", "service_ids": [svc.id]})
    other = campaigns.create_campaign({"name": "Camp 2", "status": "active", "service_ids": [svc.id]})

    c1 = repo.save(Company(legal_name="Clínica Alfa", industry="Clínica médica", city="Curitiba", website="https://alfa.example.org"))
    c2 = repo.save(Company(legal_name="Oficina Beta", industry="Mecânica", city="Joinville", website="https://beta.example.org"))
    repo.link_company(camp.id, c1.id)
    repo.link_company(camp.id, c2.id)

    docs = {
        "https://a.example.org/alfa": {
            "title": "A",
            "content": "Site oficial: Agendamentos exclusivamente por telefone.",
            "claims": [{"claim_type": "process_signal", "value": "Agendamentos exclusivamente por telefone", "excerpt": "Site oficial: Agendamentos exclusivamente por telefone.", "kind": "fact", "single_valued": True}],
        },
        "https://b.example.org/alfa": {
            "title": "B",
            "content": "Diretório público: Agendamentos exclusivamente por telefone.",
            "claims": [{"claim_type": "process_signal", "value": "Agendamentos exclusivamente por telefone", "excerpt": "Diretório público: Agendamentos exclusivamente por telefone.", "kind": "fact", "single_valued": True}],
        },
    }
    res_engine = ResearchEngine(repo, connectors=[StructuredResearchConnector("dir", lambda u, _: docs[u])])
    rid = res_engine.start(camp.id, c1.id, sources=[ResearchSource(connector_name="dir", url=u) for u in docs], max_requests=2)
    res_engine.execute_next(rid)
    res_engine.execute_next(rid)
    detector.detect(camp.id, c1.id)
    qualifier.evaluate(camp.id, c1.id)
    strategy.generate(camp.id, c1.id)

    all_opps = campaigns.list_opportunities(camp.id)
    assert len(all_opps) == 2
    assert all_opps[0]["company_id"] == c1.id
    assert all_opps[0]["state"] == "awaiting_review"
    assert all_opps[0]["priority"] in {"medium", "high", "low"}
    assert all_opps[1]["company_id"] == c2.id
    assert all_opps[1]["state"] == "researching"

    assert len(campaigns.list_opportunities(camp.id, state="awaiting_review")) == 1
    assert len(campaigns.list_opportunities(camp.id, min_score=50.0)) == 1
    assert len(campaigns.list_opportunities(camp.id, query="Oficina")) == 1
    assert campaigns.list_opportunities(other.id) == []

    summary = campaigns.get_campaign(camp.id)
    assert summary["progress"]["total_companies"] == 2
    assert summary["progress"]["qualified_count"] == 1
    assert summary["progress"]["drafts_count"] == 1


def test_http_panel_campaigns_sse_csrf_and_loopback(env, monkeypatch):
    from backend.spector.security import SpectorSecurityService

    repo, _, catalog, _, _, _, campaigns = env
    seed_service(catalog)
    sec = SpectorSecurityService(repo)
    _, op_token = sec.issue_token(label="test-admin", role="admin", created_by="pytest")
    monkeypatch.setattr(views, "_enabled", lambda: True)
    monkeypatch.setattr(views, "_campaigns", lambda: campaigns)
    monkeypatch.setattr(views, "_security", lambda: sec)

    remote_client = Client(HTTP_HOST="localhost", REMOTE_ADDR="192.168.1.50")
    assert remote_client.get("/api/spector/panel").status_code == 403

    client = Client(enforce_csrf_checks=True, HTTP_HOST="localhost", HTTP_AUTHORIZATION=f"Bearer {op_token}")
    panel = client.get("/api/spector/panel")
    assert panel.status_code == 200
    assert b"Campanhas e Oportunidades" in panel.content

    assert client.post("/api/spector/campaigns", data="{}", content_type="application/json").status_code == 403
    headers = {"HTTP_X_CSRFTOKEN": client.cookies["csrftoken"].value}
    created = client.post(
        "/api/spector/campaigns",
        data=json.dumps({"name": "Painel Teste", "target_market": "Clínicas"}),
        content_type="application/json",
        **headers,
    )
    assert created.status_code == 201
    camp_id = created.json()["id"]

    assert client.get("/api/spector/campaigns?q=Painel").json()["campaigns"][0]["id"] == camp_id
    act = client.post(f"/api/spector/campaigns/{camp_id}/activate", data="{}", content_type="application/json", **headers)
    assert act.status_code == 200 and act.json()["status"] == "active"
    pau = client.post(f"/api/spector/campaigns/{camp_id}/pause", data="{}", content_type="application/json", **headers)
    assert pau.status_code == 200 and pau.json()["status"] == "paused"
    res = client.post(f"/api/spector/campaigns/{camp_id}/resume", data="{}", content_type="application/json", **headers)
    assert res.status_code == 200 and res.json()["status"] == "active"

    stream_res = client.get(f"/api/spector/campaigns/{camp_id}/events")
    assert stream_res.status_code == 200
    assert stream_res["Content-Type"].startswith("text/event-stream")
    body = b"".join(stream_res.streaming_content).decode("utf-8")
    assert "event: spector" in body
    assert "campaign_status_changed" in body
    assert client.get("/api/spector/campaigns/missing").status_code == 404


def test_event_immutability_and_bootstrap_disabled(env, tmp_path):
    repo, _, _, _, _, _, campaigns = env
    camp = campaigns.create_campaign({"name": "Imutável"})
    with repo.db.transaction() as conn:
        with pytest.raises(sqlite3.IntegrityError, match="opportunity event is immutable"):
            conn.execute("UPDATE spector_opportunity_event SET event_type='x' WHERE campaign_id=?", (camp.id,))
        with pytest.raises(sqlite3.IntegrityError, match="opportunity event is immutable"):
            conn.execute("DELETE FROM spector_opportunity_event WHERE campaign_id=?", (camp.id,))

    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        auto_start=False,
    )
    app.start()
    try:
        assert app.spector_campaigns.repository.db.db_path == app.db.db_path
        assert app.migration_runner.applied_versions()[-1] == 18
        with pytest.raises(RuntimeError, match="disabled"):
            app.spector_campaigns.list_campaigns()
    finally:
        app.stop()
