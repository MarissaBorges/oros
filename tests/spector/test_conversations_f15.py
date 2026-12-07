"""F15 grounded conversation management, attendance modes, opt-out, and takeover tests."""

from datetime import timedelta

import pytest

from backend.app.bootstrap import create_application
from backend.contracts.common import utc_now
from backend.core.event_bus import EventBus
from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.spector.approvals import OutreachApprovalService
from backend.spector.campaigns import CampaignManager
from backend.spector.channels import OutreachDispatcher, SimulatedChannelAdapter
from backend.spector.conversations import ConversationManager
from backend.spector.models import Company, Conversation, ConversationMessage, OutreachDraft
from backend.spector.problem_detection import ProblemDetectionEngine
from backend.spector.qualification import QualificationEngine
from backend.spector.repository import SpectorRepository
from backend.spector.research import ResearchEngine, ResearchSource, StructuredResearchConnector
from backend.spector.services import ServiceCatalog
from backend.spector.strategy import SalesStrategyEngine


@pytest.fixture
def env(tmp_path):
    db = SQLiteDatabase(tmp_path / "conversations.sqlite3")
    assert MigrationRunner(db, ALL_MIGRATIONS).apply_pending() == list(range(1, 16))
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
    return repo, catalog, detector, qualifier, strategy, campaigns, approvals, adapter, dispatcher, conversations


def start_active_conversation(env):
    repo, catalog, detector, qualifier, strategy, campaigns, approvals, _, dispatcher, _ = env
    svc = catalog.create(
        {
            "name": "Automação de Agenda",
            "status": "active",
            "short_description": "Triagem e confirmação automatizada de consultas.",
            "full_description": "Fluxo completo de confirmação via WhatsApp.",
            "target_market": "Clínicas",
            "problems_solved": ["Agendamentos exclusivamente por telefone"],
            "benefits": ["Menos filas na recepção", "Confirmação automática de horários"],
            "deliverables": ["Fluxo de triagem digital"],
            "limitations": ["Não substitui sistema de prontuário"],
            "objections": ["Nossa equipe já é pequena e tem medo de sistema complexo"],
            "responses_to_objections": ["A implantação acompanha a rotina atual sem exigir equipe técnica dedicada."],
        }
    )
    camp = campaigns.create_campaign({"name": "Camp Conversa", "status": "active", "service_ids": [svc.id]})
    comp = repo.save(Company(legal_name="Clínica Conversa", industry="Clínica", phone="+5541999994444"))
    repo.link_company(camp.id, comp.id)
    docs = {
        "https://a.example.org/cv": {
            "title": "A",
            "content": "Site: Agendamentos exclusivamente por telefone.",
            "claims": [{"claim_type": "process_signal", "value": "Agendamentos exclusivamente por telefone", "excerpt": "Site: Agendamentos exclusivamente por telefone.", "kind": "fact", "single_valued": True}],
        },
        "https://b.example.org/cv": {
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
        recipient="+5541999994444",
        channel="whatsapp",
        approved_by="borges",
    )
    sent = dispatcher.send_initial_outreach(
        campaign_id=camp.id,
        company_id=comp.id,
        draft_id=draft.id,
        approval_id=issued["approval_id"],
        approval_token=issued["token"],
        recipient="+5541999994444",
        channel="whatsapp",
        idempotency_key="conv-init",
    )
    return sent["conversation_id"], svc


def test_grounded_service_question_approve_each_and_auto_authorized(env):
    repo, _, _, _, _, _, _, adapter, dispatcher, conversations = env
    conv_id, svc = start_active_conversation(env)

    # Default mode is approve_each -> holds pending_reply instead of sending automatically
    dispatcher.receive_inbound(
        "whatsapp",
        {"external_message_id": "in-q1", "sender": "+5541999994444", "content": "Como funciona a triagem e quais benefícios?"},
    )
    res1 = conversations.process_inbound(conv_id)
    assert res1["action"] == "awaiting_reply_approval"
    assert svc.benefits[0] in res1["pending_reply"]
    assert len(adapter.sent) == 1

    outbox = conversations.approve_pending_reply(conv_id, approved_by="borges", idempotency_key="pend-1")
    assert outbox["status"] == "queued"

    # Switch to auto_authorized and answer known objection from catalog
    conversations.set_attendance_mode(conv_id, "auto_authorized")
    dispatcher.receive_inbound(
        "whatsapp",
        {"external_message_id": "in-obj1", "sender": "+5541999994444", "content": "Nossa equipe é pequena e tem medo de sistema complexo"},
    )
    now = utc_now()
    res2 = conversations.process_inbound(conv_id, as_of=now)
    assert res2["action"] == "queued_auto_reply"
    assert res2["intent"] == "known_objection"
    dispatched = dispatcher.dispatch_due(as_of=now + timedelta(minutes=10))
    assert any(svc.responses_to_objections[0] in d["content"] for d in dispatched)


def test_out_of_scope_interest_opt_out_and_human_takeover(env):
    repo, _, _, _, _, _, _, adapter, dispatcher, conversations = env
    conv_id, _ = start_active_conversation(env)
    conversations.set_attendance_mode(conv_id, "auto_authorized")

    # 1. Out of scope question escalates instead of inventing
    dispatcher.receive_inbound(
        "whatsapp",
        {"external_message_id": "in-oos", "sender": "+5541999994444", "content": "Vocês fazem integração com ERP hospitalar SAP?"},
    )
    oos = conversations.process_inbound(conv_id)
    assert oos["action"] == "requires_human" and oos["intent"] == "out_of_scope_question"
    assert conversations.get_control(conv_id)["automation_paused"] == 1

    # 2. Resume requires human actor, then commercial interest pauses again
    with pytest.raises(ValueError, match="human actor"):
        conversations.resume_automation(conv_id, approved_by="model")
    conversations.resume_automation(conv_id, approved_by="borges")
    dispatcher.receive_inbound(
        "whatsapp",
        {"external_message_id": "in-int", "sender": "+5541999994444", "content": "Quero um orçamento para contratar!"},
    )
    interested = conversations.process_inbound(conv_id)
    assert interested["action"] == "requires_human" and interested["intent"] == "commercial_interest"

    # 3. Takeover blocks automated replies and allows human replies
    conversations.takeover_human(conv_id, assigned_to="borges")
    dispatcher.receive_inbound(
        "whatsapp",
        {"external_message_id": "in-hum", "sender": "+5541999994444", "content": "Como funciona?"},
    )
    blocked = conversations.process_inbound(conv_id)
    assert blocked["action"] == "blocked_human_control"
    sent_hum = conversations.send_human_message(
        conv_id, content="Olá! Aqui é o Borges, assumi seu atendimento.", sender="borges", idempotency_key="hum-1"
    )
    assert sent_hum["status"] == "sent"

    # 4. Restart recovery + explicit opt-out closes conversation
    restarted = ConversationManager(SpectorRepository(SQLiteDatabase(repo.db.db_path)), dispatcher)
    restarted.resume_automation(conv_id, approved_by="borges")
    dispatcher.receive_inbound(
        "whatsapp",
        {"external_message_id": "in-opt", "sender": "+5541999994444", "content": "Não quero receber mensagens, remova meu número."},
    )
    opted = restarted.process_inbound(conv_id)
    assert opted["action"] == "suppressed_opt_out"
    assert repo.get(Conversation, conv_id).status == "closed"
    assert len(repo.list(ConversationMessage, parent_field="conversation_id", parent_id=conv_id)) >= 4


def test_bootstrap_wires_conversations_and_respects_disabled_flag(tmp_path):
    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        auto_start=False,
    )
    app.start()
    try:
        assert app.spector_conversations.repository.db.db_path == app.db.db_path
        assert app.spector_conversations.channels is app.spector_channels
        assert app.migration_runner.applied_versions()[-1] == 15
        with pytest.raises(RuntimeError, match="disabled"):
            app.spector_conversations.get_control("spc_missing")
    finally:
        app.stop()
