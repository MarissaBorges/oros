"""F12 interactive 6-section opportunity dossier and human review actions."""

import json
import os

import django
import pytest
from django.test import Client

from backend.app.bootstrap import create_application
from backend.core.event_bus import EventBus
from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.spector import views
from backend.spector.campaigns import CampaignManager
from backend.spector.dossier import OpportunityDossierService
from backend.spector.models import Company, Contact, OutreachDraft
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
    db = SQLiteDatabase(tmp_path / "dossier.sqlite3")
    assert MigrationRunner(db, ALL_MIGRATIONS).apply_pending() == list(range(1, 19))
    repo = SpectorRepository(db)
    bus = EventBus()
    catalog = ServiceCatalog(repo)
    detector = ProblemDetectionEngine(repo)
    qualifier = QualificationEngine(repo, detector)
    strategy = SalesStrategyEngine(repo, qualifier)
    campaigns = CampaignManager(repo, events=bus)
    dossier = OpportunityDossierService(repo, campaigns, detector, qualifier, strategy)
    return repo, catalog, detector, qualifier, strategy, campaigns, dossier


def seed_full_opportunity(env):
    repo, catalog, detector, qualifier, strategy, campaigns, _ = env
    svc1 = catalog.create(
        {
            "name": "Automação de Agenda",
            "status": "active",
            "short_description": "Triagem e confirmação automatizada.",
            "full_description": "Fluxo de agendamento digital para clínicas.",
            "target_market": "Clínicas",
            "problems_solved": ["Agendamentos exclusivamente por telefone"],
            "benefits": ["Menos fila telefônica"],
            "deliverables": ["Fluxo automatizado"],
        }
    )
    svc2 = catalog.create(
        {
            "name": "Recepção Digital",
            "status": "active",
            "short_description": "Atendimento fora do horário.",
            "full_description": "Recepção automatizada para clínicas.",
            "target_market": "Clínicas",
            "problems_solved": ["Agendamentos exclusivamente por telefone"],
            "benefits": ["Atendimento contínuo"],
            "deliverables": ["Bot WhatsApp"],
        }
    )
    camp = campaigns.create_campaign(
        {"name": "Campanha Ficha", "status": "active", "target_market": "Clínicas", "service_ids": [svc1.id, svc2.id]}
    )
    comp = repo.save(
        Company(
            legal_name="Clínica Horizonte",
            industry="Clínica médica",
            city="Curitiba",
            state="PR",
            country="Brasil",
            phone="+55 41 99999-1111",
            website="https://horizonte.example.org",
        )
    )
    repo.link_company(camp.id, comp.id)
    repo.save(Contact(company_id=comp.id, name="Carlos Lima", role="Diretor", phone="+55 41 99999-1111"))

    docs = {
        "https://site.example.org/h": {
            "title": "Site",
            "content": "Site oficial: Agendamentos exclusivamente por telefone.",
            "claims": [{"claim_type": "process_signal", "value": "Agendamentos exclusivamente por telefone", "excerpt": "Site oficial: Agendamentos exclusivamente por telefone.", "kind": "fact", "single_valued": True}],
        },
        "https://guia.example.org/h": {
            "title": "Guia",
            "content": "Guia médico: Agendamentos exclusivamente por telefone.",
            "claims": [{"claim_type": "process_signal", "value": "Agendamentos exclusivamente por telefone", "excerpt": "Guia médico: Agendamentos exclusivamente por telefone.", "kind": "fact", "single_valued": True}],
        },
    }
    res = ResearchEngine(repo, connectors=[StructuredResearchConnector("dir", lambda u, _: docs[u])])
    rid = res.start(camp.id, comp.id, sources=[ResearchSource(connector_name="dir", url=u) for u in docs], max_requests=2)
    res.execute_next(rid)
    res.execute_next(rid)
    detector.detect(camp.id, comp.id)
    qualifier.evaluate(camp.id, comp.id)
    strategy.generate(camp.id, comp.id, service_id=svc1.id)
    return camp, comp, svc1, svc2


def test_complete_6_section_dossier_is_read_only_and_never_sends(env):
    repo, _, _, _, _, _, dossier = env
    camp, comp, svc1, _ = seed_full_opportunity(env)

    first = dossier.get_dossier(camp.id, comp.id)
    second = dossier.get_dossier(camp.id, comp.id)
    assert first["identification"]["company"]["id"] == comp.id
    assert len(first["identification"]["contacts"]) == 1
    assert len(first["research"]["evidence"]) == 2
    assert all(ev["trust"] == "untrusted" for ev in first["research"]["evidence"])
    assert first["diagnosis"]["status"] == "hypotheses"
    assert first["diagnosis"]["hypotheses"][0]["hypothesis"]["verification_status"] == "hypothesis"
    assert len(first["solutions"]["compatible_services"]) == 2
    assert first["qualification"]["scores"]["overall_score"] > 0
    assert first["approach"]["service_id"] == svc1.id
    assert first["approach"]["draft"]["sent_at"] is None
    assert first["approach"]["draft"]["approval_status"] == "draft"
    assert first["workflow"]["state"] == "awaiting_review"
    # Read-only GET must not create events or mutate drafts
    assert len(first["workflow"]["recent_events"]) == len(second["workflow"]["recent_events"])
    assert repo.list(OutreachDraft)[0].sent_at is None


def test_partial_dossier_before_research_and_qualification(env):
    repo, _, _, _, _, campaigns, dossier = env
    camp = campaigns.create_campaign({"name": "Parcial", "status": "active"})
    comp = repo.save(Company(legal_name="Empresa Nova"))
    repo.link_company(camp.id, comp.id)

    data = dossier.get_dossier(camp.id, comp.id)
    assert data["identification"]["company"]["legal_name"] == "Empresa Nova"
    assert data["research"]["evidence"] == []
    assert data["diagnosis"]["status"] == "pending"
    assert data["solutions"]["compatible_services"] == []
    assert data["qualification"]["scores"] is None
    assert data["approach"]["draft"] is None
    assert data["workflow"]["state"] == "researching"


def test_interactive_actions_edit_regenerate_company_fix_and_workflow(env):
    repo, catalog, _, _, _, _, dossier = env
    camp, comp, svc1, svc2 = seed_full_opportunity(env)
    incompatible = catalog.create(
        {
            "name": "Estoque Industrial",
            "status": "active",
            "short_description": "Para indústrias.",
            "full_description": "Para indústrias.",
            "target_market": "Indústrias",
            "problems_solved": ["Controle manual de estoque"],
            "benefits": ["Menos perdas"],
            "deliverables": ["Painel"],
        }
    )

    initial = dossier.get_dossier(camp.id, comp.id)
    draft_id = initial["approach"]["draft"]["id"]

    # Anti-promise check preserved during inline edit
    with pytest.raises(ValueError, match="Unregistered"):
        dossier.edit_draft_message(camp.id, comp.id, draft_id=draft_id, message="Garantimos 50% de desconto!")

    edited = dossier.edit_draft_message(
        camp.id,
        comp.id,
        draft_id=draft_id,
        message="Olá Carlos! Confirmamos se faz sentido conversarmos sobre agendamentos?",
        channel="email",
    )
    assert edited["approach"]["draft"]["channel"] == "email"
    assert "Olá Carlos!" in edited["approach"]["draft"]["message"]

    # Incompatible service rejected on regenerate; compatible service accepted
    with pytest.raises(ValueError, match="not compatible"):
        dossier.regenerate_approach(camp.id, comp.id, service_id=incompatible.id)
    regen = dossier.regenerate_approach(camp.id, comp.id, service_id=svc2.id)
    assert regen["approach"]["service_id"] == svc2.id
    assert regen["approach"]["service_id"] != svc1.id

    # Company correction preserves history
    corrected = dossier.update_company_info(camp.id, comp.id, {"trade_name": "Horizonte Saúde"})
    assert corrected["identification"]["company"]["trade_name"] == "Horizonte Saúde"
    assert len(repo.history(Company, comp.id)) == 2

    # Workflow transitions
    paused = dossier.pause_opportunity(camp.id, comp.id, reason="Aguardando contato")
    assert paused["workflow"]["paused"] is True
    resumed = dossier.resume_opportunity(camp.id, comp.id)
    assert resumed["workflow"]["paused"] is False
    more_res = dossier.request_more_research(camp.id, comp.id, notes="Verificar horários")
    assert more_res["workflow"]["state"] == "researching"
    approved_rev = dossier.approve_opportunity(camp.id, comp.id)
    assert approved_rev["workflow"]["state"] == "awaiting_approval"
    assert repo.get(OutreachDraft, regen["approach"]["draft"]["id"]).sent_at is None
    discarded = dossier.discard_opportunity(camp.id, comp.id, reason="Fora de escopo")
    assert discarded["workflow"]["state"] == "discarded"


def test_http_dossier_endpoints_csrf_loopback_and_isolation(env, monkeypatch):
    from backend.spector.security import SpectorSecurityService

    repo, _, _, _, _, campaigns, dossier = env
    camp, comp, _, svc2 = seed_full_opportunity(env)
    other_camp = campaigns.create_campaign({"name": "Isolada", "status": "active"})

    sec = SpectorSecurityService(repo)
    _, op_token = sec.issue_token(label="test-admin", role="admin", created_by="pytest")
    monkeypatch.setattr(views, "_enabled", lambda: True)
    monkeypatch.setattr(views, "_campaigns", lambda: campaigns)
    monkeypatch.setattr(views, "_dossier", lambda: dossier)
    monkeypatch.setattr(views, "_security", lambda: sec)

    remote = Client(HTTP_HOST="localhost", REMOTE_ADDR="10.0.0.5")
    assert remote.get(f"/api/spector/campaigns/{camp.id}/opportunities/{comp.id}").status_code == 403

    client = Client(enforce_csrf_checks=True, HTTP_HOST="localhost", HTTP_AUTHORIZATION=f"Bearer {op_token}")
    panel = client.get("/api/spector/panel")
    assert panel.status_code == 200
    assert b"Abrir ficha" in panel.content
    headers = {"HTTP_X_CSRFTOKEN": client.cookies["csrftoken"].value}

    assert client.get(f"/api/spector/campaigns/{other_camp.id}/opportunities/{comp.id}").status_code == 404
    got = client.get(f"/api/spector/campaigns/{camp.id}/opportunities/{comp.id}")
    assert got.status_code == 200
    draft_id = got.json()["approach"]["draft"]["id"]

    assert (
        client.patch(
            f"/api/spector/campaigns/{camp.id}/opportunities/{comp.id}/draft",
            data=json.dumps({"draft_id": draft_id, "message": "Teste"}),
            content_type="application/json",
        ).status_code
        == 403
    )
    edited = client.patch(
        f"/api/spector/campaigns/{camp.id}/opportunities/{comp.id}/draft",
        data=json.dumps({"draft_id": draft_id, "message": "Olá! Gostaria de confirmar uma hipótese de agenda."}),
        content_type="application/json",
        **headers,
    )
    assert edited.status_code == 200

    regen = client.post(
        f"/api/spector/campaigns/{camp.id}/opportunities/{comp.id}/regenerate",
        data=json.dumps({"service_id": svc2.id}),
        content_type="application/json",
        **headers,
    )
    assert regen.status_code == 200 and regen.json()["approach"]["service_id"] == svc2.id

    comp_patch = client.patch(
        f"/api/spector/campaigns/{camp.id}/opportunities/{comp.id}/company",
        data=json.dumps({"trade_name": "Horizonte Med"}),
        content_type="application/json",
        **headers,
    )
    assert comp_patch.status_code == 200 and comp_patch.json()["identification"]["company"]["trade_name"] == "Horizonte Med"

    app_rev = client.post(
        f"/api/spector/campaigns/{camp.id}/opportunities/{comp.id}/approve-opportunity",
        data="{}",
        content_type="application/json",
        **headers,
    )
    assert app_rev.status_code == 200 and app_rev.json()["workflow"]["state"] == "awaiting_approval"


def test_bootstrap_exposes_dossier_and_respects_disabled_flag(tmp_path):
    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        auto_start=False,
    )
    app.start()
    try:
        assert app.spector_dossier.repository.db.db_path == app.db.db_path
        assert app.spector_dossier.campaigns is app.spector_campaigns
        with pytest.raises(RuntimeError, match="disabled"):
            app.spector_dossier.get_dossier("spc_x", "spc_y")
    finally:
        app.stop()
