"""F16 human handoff detection, formatted intervention notifications, takeover, and resolution tests."""

from datetime import timedelta
import json
import os

import django
import pytest
from django.test import Client

from backend.app.bootstrap import create_application
from backend.contracts.common import utc_now
from backend.core.event_bus import EventBus
from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.spector import views
from backend.spector.approvals import OutreachApprovalService
from backend.spector.campaigns import CampaignManager
from backend.spector.channels import OutreachDispatcher, SimulatedChannelAdapter
from backend.spector.conversations import ConversationManager
from backend.spector.handoff import HandoffService
from backend.spector.models import Company, Handoff, OutreachDraft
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
    db = SQLiteDatabase(tmp_path / "handoff.sqlite3")
    assert MigrationRunner(db, ALL_MIGRATIONS).apply_pending() == list(range(1, 19))
    repo = SpectorRepository(db)
    bus = EventBus()
    catalog = ServiceCatalog(repo)
    detector = ProblemDetectionEngine(repo)
    qualifier = QualificationEngine(repo, detector)
    strategy = SalesStrategyEngine(repo, qualifier)
    campaigns = CampaignManager(repo, events=bus)
    approvals = OutreachApprovalService(repo, campaigns=campaigns)
    adapter = SimulatedChannelAdapter("whatsapp")
    dispatcher = OutreachDispatcher(repo, approvals, campaigns=campaigns, adapters=[adapter])
    conversations = ConversationManager(repo, dispatcher, campaigns=campaigns)
    handoff = HandoffService(repo, conversations, dispatcher, campaigns=campaigns, events=bus)
    conversations.handoff_service = handoff
    return repo, bus, catalog, detector, qualifier, strategy, campaigns, approvals, adapter, dispatcher, conversations, handoff


def seed_conversation(env):
    repo, _, catalog, detector, qualifier, strategy, campaigns, approvals, _, dispatcher, _, _ = env
    svc = catalog.create(
        {
            "name": "Automação de Agenda",
            "status": "active",
            "short_description": "Agenda digital.",
            "full_description": "Fluxo de agendamento.",
            "target_market": "Clínicas",
            "problems_solved": ["Agendamentos exclusivamente por telefone"],
            "benefits": ["Menos filas"],
            "deliverables": ["Fluxo automatizado"],
        }
    )
    camp = campaigns.create_campaign({"name": "Camp Handoff", "status": "active", "service_ids": [svc.id]})
    comp = repo.save(Company(legal_name="Clínica Handoff", industry="Clínica", phone="+5541999995555"))
    repo.link_company(camp.id, comp.id)
    docs = {
        "https://a.example.org/hf": {
            "title": "A",
            "content": "Site: Agendamentos exclusivamente por telefone.",
            "claims": [{"claim_type": "process_signal", "value": "Agendamentos exclusivamente por telefone", "excerpt": "Site: Agendamentos exclusivamente por telefone.", "kind": "fact", "single_valued": True}],
        },
        "https://b.example.org/hf": {
            "title": "B",
            "content": "Guia: Agendamentos exclusivamente por telefone.",
            "claims": [{"claim_type": "process_signal", "value": "Agendamentos exclusivamente por telefone", "excerpt": "Guia: Agendamentos exclusivamente por telefone.", "kind": "fact", "single_valued": True}],
        },
    }
    res = ResearchEngine(repo, connectors=[StructuredResearchConnector("dir", lambda u, _: docs[u])])
    rid = res.start(camp.id, comp.id, sources=[ResearchSource(connector_name="dir", url=u) for u in docs], max_requests=2)
    res.execute_next(rid)
    res.execute_next(rid)
    detector.detect(camp.id, comp.id)
    qualifier.evaluate(camp.id, comp.id)
    strat = strategy.generate(camp.id, comp.id)
    draft = repo.get(OutreachDraft, strat["draft_id"])
    issued = approvals.approve_draft(
        campaign_id=camp.id,
        company_id=comp.id,
        draft_id=draft.id,
        recipient="+5541999995555",
        channel="whatsapp",
        approved_by="borges",
    )
    sent = dispatcher.send_initial_outreach(
        campaign_id=camp.id,
        company_id=comp.id,
        draft_id=draft.id,
        approval_id=issued["approval_id"],
        approval_token=issued["token"],
        recipient="+5541999995555",
        channel="whatsapp",
        idempotency_key="hf-init",
    )
    return camp.id, sent["conversation_id"]


def test_commercial_interest_triggers_handoff_pauses_and_cancels_outbox(env):
    repo, bus, _, _, _, _, _, _, _, dispatcher, conversations, handoff = env
    camp_id, conv_id = seed_conversation(env)
    seen = []
    bus.subscribe("spector.human_handoff_required", lambda ev: seen.append(ev.payload))

    # Queue a pending agent message to ensure handoff cancels it
    dispatcher.queue_reply(
        conversation_id=conv_id,
        recipient="+5541999995555",
        channel="whatsapp",
        content="Follow-up pendente",
        idempotency_key="hf-q",
        scheduled_for=utc_now() + timedelta(minutes=20),
    )

    dispatcher.receive_inbound(
        "whatsapp",
        {"external_message_id": "in-hf1", "sender": "+5541999995555", "content": "Tenho interesse, quero orçamento e proposta."},
    )
    res = conversations.process_inbound(conv_id)
    assert res["action"] == "handoff_triggered"
    assert len(seen) == 1
    assert seen[0]["priority"] == "high"

    record = repo.get(Handoff, res["handoff_id"])
    assert "SPECTOR — INTERVENÇÃO NECESSÁRIA" in record.summary
    assert "AUTOMAÇÃO PAUSADA" in record.summary
    assert record.suggested_response is not None
    assert conversations.get_control(conv_id)["automation_paused"] == 1
    assert dispatcher.dispatch_due(as_of=utc_now() + timedelta(minutes=30)) == []
    assert len(handoff.list_handoffs(status="pending", campaign_id=camp_id)) == 1


def test_negotiation_urgent_priority_accept_resolve_and_http_routes(env, monkeypatch):
    repo, _, _, _, _, _, campaigns, _, _, dispatcher, conversations, handoff = env
    camp_id, conv_id = seed_conversation(env)

    dispatcher.receive_inbound(
        "whatsapp",
        {"external_message_id": "in-neg", "sender": "+5541999995555", "content": "Podemos negociar desconto no contrato?"},
    )
    res = conversations.process_inbound(conv_id)
    assert res["action"] == "handoff_triggered"
    created = repo.get(Handoff, res["handoff_id"])
    assert created.priority == "urgent"

    from backend.spector.security import SpectorSecurityService

    sec = SpectorSecurityService(repo)
    _, op_token = sec.issue_token(label="test-admin", role="admin", created_by="pytest")
    monkeypatch.setattr(views, "_enabled", lambda: True)
    monkeypatch.setattr(views, "_campaigns", lambda: campaigns)
    monkeypatch.setattr(views, "_handoffs", lambda: handoff)
    monkeypatch.setattr(views, "_security", lambda: sec)
    client = Client(enforce_csrf_checks=True, HTTP_HOST="localhost", HTTP_AUTHORIZATION=f"Bearer {op_token}")
    client.get("/api/spector/panel")
    headers = {"HTTP_X_CSRFTOKEN": client.cookies["csrftoken"].value}

    listed = client.get(f"/api/spector/handoffs?status=pending&campaign_id={camp_id}")
    assert listed.status_code == 200 and len(listed.json()["handoffs"]) == 1

    acc = client.post(
        f"/api/spector/handoffs/{created.id}/accept",
        data=json.dumps({"assigned_to": "borges"}),
        content_type="application/json",
        **headers,
    )
    assert acc.status_code == 200 and acc.json()["status"] == "accepted"

    # Under human takeover, inbound messages stay blocked
    dispatcher.receive_inbound(
        "whatsapp",
        {"external_message_id": "in-blk", "sender": "+5541999995555", "content": "Como funciona?"},
    )
    assert conversations.process_inbound(conv_id)["action"] == "blocked_human_control"

    res_http = client.post(
        f"/api/spector/handoffs/{created.id}/resolve",
        data=json.dumps({"resolved_by": "borges", "resume_mode": "auto_authorized"}),
        content_type="application/json",
        **headers,
    )
    assert res_http.status_code == 200 and res_http.json()["status"] == "resolved"
    assert conversations.get_control(conv_id)["automation_paused"] == 0
    assert client.get("/api/spector/handoffs?status=pending").json()["handoffs"] == []


def test_bootstrap_wires_handoff_and_respects_disabled_flag(tmp_path):
    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        auto_start=False,
    )
    app.start()
    try:
        assert app.spector_handoff.repository.db.db_path == app.db.db_path
        assert app.spector_conversations.handoff_service is app.spector_handoff
        with pytest.raises(RuntimeError, match="disabled"):
            app.spector_handoff.list_handoffs()
    finally:
        app.stop()
