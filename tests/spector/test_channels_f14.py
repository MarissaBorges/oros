"""F14 channel adapter, WhatsApp Web bot HTTP client, outbox, and webhook ingestion tests."""

from datetime import timedelta
import hashlib
import hmac
import json
import os

import django
import httpx
import pytest
from django.test import Client

from backend.app.bootstrap import create_application
from backend.contracts.common import utc_now
from backend.core.event_bus import EventBus
from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.spector import views
from backend.spector.approvals import ApprovalError, OutreachApprovalService
from backend.spector.campaigns import CampaignManager
from backend.spector.channels import (
    ChannelDeliveryError,
    OutreachDispatcher,
    SimulatedChannelAdapter,
    WhatsAppWebBotAdapter,
)
from backend.spector.conversations import ConversationManager
from backend.spector.models import Company, ConversationMessage, OutreachDraft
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
    db = SQLiteDatabase(tmp_path / "channels.sqlite3")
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
    return repo, catalog, detector, qualifier, strategy, campaigns, approvals, adapter, dispatcher


def seed_approved_draft(env):
    repo, catalog, detector, qualifier, strategy, campaigns, approvals, _, _ = env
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
    camp = campaigns.create_campaign({"name": "Campanha Canal", "status": "active", "service_ids": [svc.id]})
    comp = repo.save(Company(legal_name="Clínica Canal", industry="Clínica", phone="+5541999993333"))
    repo.link_company(camp.id, comp.id)
    docs = {
        "https://a.example.org/c": {
            "title": "A",
            "content": "Site: Agendamentos exclusivamente por telefone.",
            "claims": [{"claim_type": "process_signal", "value": "Agendamentos exclusivamente por telefone", "excerpt": "Site: Agendamentos exclusivamente por telefone.", "kind": "fact", "single_valued": True}],
        },
        "https://b.example.org/c": {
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
        recipient="+5541999993333",
        channel="whatsapp",
        approved_by="borges",
    )
    return camp, comp, draft, issued


def test_authorized_send_idempotency_and_delivery_status(env):
    repo, _, _, _, _, _, _, adapter, dispatcher = env
    camp, comp, draft, issued = seed_approved_draft(env)

    first = dispatcher.send_initial_outreach(
        campaign_id=camp.id,
        company_id=comp.id,
        draft_id=draft.id,
        approval_id=issued["approval_id"],
        approval_token=issued["token"],
        recipient="+5541999993333",
        channel="whatsapp",
        idempotency_key="out-1",
    )
    second = dispatcher.send_initial_outreach(
        campaign_id=camp.id,
        company_id=comp.id,
        draft_id=draft.id,
        approval_id=issued["approval_id"],
        approval_token=issued["token"],
        recipient="+5541999993333",
        channel="whatsapp",
        idempotency_key="out-1",
    )
    assert first["id"] == second["id"]
    assert first["status"] == "sent"
    assert len(adapter.sent) == 1
    assert repo.get(OutreachDraft, draft.id).sent_at is not None
    assert len(repo.list(ConversationMessage)) == 1

    adapter.statuses[first["external_message_id"]] = "delivered"
    synced = dispatcher.sync_delivery_status(first["id"])
    assert synced["status"] == "delivered"


def test_send_without_approval_and_delivery_failure(env):
    repo, _, _, _, _, _, _, adapter, dispatcher = env
    camp, comp, draft, issued = seed_approved_draft(env)

    with pytest.raises(ApprovalError):
        dispatcher.send_initial_outreach(
            campaign_id=camp.id,
            company_id=comp.id,
            draft_id=draft.id,
            approval_id=issued["approval_id"],
            approval_token="wrong-token",
            recipient="+5541999993333",
            channel="whatsapp",
            idempotency_key="out-bad",
        )
    assert adapter.sent == []

    adapter.fail_next_send = "bot disconnected"
    with pytest.raises(ChannelDeliveryError, match="bot disconnected"):
        dispatcher.send_initial_outreach(
            campaign_id=camp.id,
            company_id=comp.id,
            draft_id=draft.id,
            approval_id=issued["approval_id"],
            approval_token=issued["token"],
            recipient="+5541999993333",
            channel="whatsapp",
            idempotency_key="out-fail",
        )
    assert repo.get(OutreachDraft, draft.id).sent_at is None


def test_queue_reply_dispatch_due_cancel_and_inbound_dedup(env):
    repo, _, _, _, _, _, _, adapter, dispatcher = env
    camp, comp, draft, issued = seed_approved_draft(env)
    sent = dispatcher.send_initial_outreach(
        campaign_id=camp.id,
        company_id=comp.id,
        draft_id=draft.id,
        approval_id=issued["approval_id"],
        approval_token=issued["token"],
        recipient="+5541999993333",
        channel="whatsapp",
        idempotency_key="out-q",
    )
    conv_id = sent["conversation_id"]
    now = utc_now()
    dispatcher.queue_reply(
        conversation_id=conv_id,
        recipient="+5541999993333",
        channel="whatsapp",
        content="Seguimos à disposição.",
        idempotency_key="rep-1",
        scheduled_for=now + timedelta(minutes=10),
    )
    assert dispatcher.dispatch_due(as_of=now + timedelta(minutes=2)) == []
    dispatched = dispatcher.dispatch_due(as_of=now + timedelta(minutes=15))
    assert len(dispatched) == 1 and dispatched[0]["status"] == "sent"

    # Queued item can be cancelled cleanly
    dispatcher.queue_reply(
        conversation_id=conv_id,
        recipient="+5541999993333",
        channel="whatsapp",
        content="Cancelável",
        idempotency_key="rep-2",
        scheduled_for=now + timedelta(minutes=30),
    )
    assert dispatcher.cancel_queued(conversation_id=conv_id, reason="opt_out") == 1

    # Inbound webhook deduplication
    first_in = dispatcher.receive_inbound(
        "whatsapp",
        {"external_message_id": "in-100", "sender": "+5541999993333", "content": "Como funciona?"},
    )
    dup_in = dispatcher.receive_inbound(
        "whatsapp",
        {"external_message_id": "in-100", "sender": "+5541999993333", "content": "Como funciona?"},
    )
    assert first_in["duplicate"] is False
    assert dup_in["duplicate"] is True
    assert dup_in["message_id"] == first_in["message_id"]


def test_whatsapp_web_bot_http_adapter_and_signed_webhook(env, monkeypatch):
    _, _, _, _, _, campaigns, approvals, _, _ = env
    camp, comp, draft, issued = seed_approved_draft(env)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path == "/messages":
            assert request.headers.get("Authorization") == "Bearer secret-bot-tok"
            return httpx.Response(200, json={"message_id": "wa_ext_99", "status": "sent"})
        if request.method == "GET" and request.url.path == "/messages/wa_ext_99":
            return httpx.Response(200, json={"status": "read"})
        return httpx.Response(404)

    monkeypatch.setenv("SPECTOR_WHATSAPP_BOT_TOKEN", "secret-bot-tok")
    monkeypatch.setenv("SPECTOR_WHATSAPP_WEBHOOK_SECRET", "wh-sec")
    client_http = httpx.Client(transport=httpx.MockTransport(handler))
    bot = WhatsAppWebBotAdapter("http://127.0.0.1:3999", client=client_http)
    dispatcher = OutreachDispatcher(
        approvals.repository, approvals, campaigns=campaigns, adapters=[bot]
    )
    sent = dispatcher.send_initial_outreach(
        campaign_id=camp.id,
        company_id=comp.id,
        draft_id=draft.id,
        approval_id=issued["approval_id"],
        approval_token=issued["token"],
        recipient="+5541999993333",
        channel="whatsapp",
        idempotency_key="wa-1",
    )
    assert sent["external_message_id"] == "wa_ext_99"
    assert bot.get_delivery_status("wa_ext_99").status == "read"

    monkeypatch.setattr(views, "_enabled", lambda: True)
    monkeypatch.setattr(views, "_channels", lambda: dispatcher)
    django_client = Client(HTTP_HOST="localhost")
    body = json.dumps({"message_id": "wa_in_1", "from": "+5541999993333", "body": "Oi, tenho interesse"}).encode()
    sig = "sha256=" + hmac.new(b"wh-sec", body, hashlib.sha256).hexdigest()

    bad = django_client.post("/api/spector/channels/whatsapp/webhook", data=body, content_type="application/json", HTTP_X_SPECTOR_SIGNATURE="bad")
    assert bad.status_code == 403
    ok = django_client.post("/api/spector/channels/whatsapp/webhook", data=body, content_type="application/json", HTTP_X_SPECTOR_SIGNATURE=sig)
    assert ok.status_code == 200 and ok.json()["duplicate"] is False


def test_bootstrap_wires_channels_and_respects_disabled_flag(tmp_path):
    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        auto_start=False,
    )
    app.start()
    try:
        assert app.spector_channels.repository.db.db_path == app.db.db_path
        assert app.spector_channels.adapter_for("whatsapp").channel_name == "whatsapp"
        assert app.migration_runner.applied_versions()[-1] == 18
        with pytest.raises(RuntimeError, match="disabled"):
            app.spector_channels.dispatch_due()
    finally:
        app.stop()


def test_spontaneous_inbound_welcome_and_handoff_to_operator(tmp_path, monkeypatch):
    db = SQLiteDatabase(tmp_path / "spontaneous.sqlite3")
    assert MigrationRunner(db, ALL_MIGRATIONS).apply_pending() == list(range(1, 19))
    repo = SpectorRepository(db)
    bus = EventBus()
    campaigns = CampaignManager(repo, events=bus)
    approvals = OutreachApprovalService(repo, campaigns=campaigns)
    adapter = SimulatedChannelAdapter("whatsapp")
    dispatcher = OutreachDispatcher(repo, approvals, campaigns=campaigns, adapters=[adapter])
    conversations = ConversationManager(repo, dispatcher, campaigns=campaigns)
    dispatcher.conversation_manager = conversations

    monkeypatch.setenv("SPECTOR_OPERATOR_PHONE", "64981102339")

    # 1ª mensagem espontânea: deve enviar boas-vindas.
    r1 = dispatcher.receive_inbound(
        "whatsapp",
        {"external_message_id": "sp-1", "sender": "+5564999991111", "content": "Oi"},
    )
    assert r1["action"] == "welcome_sent"
    assert len(adapter.sent) == 1
    assert "Synnet" in adapter.sent[0]["content"]

    # 2ª mensagem: cliente fornece nome, empresa e necessidade.
    r2 = dispatcher.receive_inbound(
        "whatsapp",
        {
            "external_message_id": "sp-2",
            "sender": "+5564999991111",
            "content": "Meu nome é João Silva, empresa Acme Ltda, preciso de automação de faturamento.",
        },
    )
    assert r2["action"] == "handoff_to_operator"
    assert r2["cliente_nome"] == "João Silva"
    assert r2["operator_phone"] == "64981102339"

    # O resumo deve ter sido enviado para o operador.
    assert len(adapter.sent) == 2
    operator_msg = adapter.sent[1]
    assert operator_msg["recipient"] == "64981102339"
    lines = operator_msg["content"].splitlines()
    assert lines[0] == "João Silva"
    assert "Acme Ltda" in operator_msg["content"]
    assert "automação de faturamento" in operator_msg["content"]

    # Conversa pausada para atendimento humano.
    with repo.db.connect() as conn:
        conv_rows = conn.execute(
            "SELECT status, assigned_to FROM spector_conversation WHERE external_conversation_id = ?",
            ("+5564999991111",),
        ).fetchall()
    assert conv_rows[0]["status"] == "human"
    assert conv_rows[0]["assigned_to"] == "operador"
