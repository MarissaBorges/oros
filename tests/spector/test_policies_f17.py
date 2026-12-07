"""F17 central outreach policy guard, variable delays, suppression, cadence, and auto-pause tests."""

from datetime import datetime, timedelta, timezone
import random
import sqlite3

import pytest

from backend.app.bootstrap import create_application
from backend.core.event_bus import EventBus
from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.spector.approvals import OutreachApprovalService
from backend.spector.campaigns import CampaignManager
from backend.spector.channels import ChannelDeliveryError, OutreachDispatcher, SimulatedChannelAdapter
from backend.spector.conversations import ConversationManager
from backend.spector.handoff import HandoffService
from backend.spector.models import Company, OutreachDraft
from backend.spector.policies import OutreachPolicyConfig, OutreachPolicyGuard
from backend.spector.problem_detection import ProblemDetectionEngine
from backend.spector.qualification import QualificationEngine
from backend.spector.repository import SpectorRepository
from backend.spector.research import ResearchEngine, ResearchSource, StructuredResearchConnector
from backend.spector.services import ServiceCatalog
from backend.spector.strategy import SalesStrategyEngine


@pytest.fixture
def env(tmp_path):
    db = SQLiteDatabase(tmp_path / "policies.sqlite3")
    assert MigrationRunner(db, ALL_MIGRATIONS).apply_pending() == list(range(1, 18))
    repo = SpectorRepository(db)
    bus = EventBus()
    catalog = ServiceCatalog(repo)
    detector = ProblemDetectionEngine(repo)
    qualifier = QualificationEngine(repo, detector)
    strategy = SalesStrategyEngine(repo, qualifier)
    campaigns = CampaignManager(repo, events=bus)
    approvals = OutreachApprovalService(repo, campaigns=campaigns)
    policy_cfg = OutreachPolicyConfig(
        min_inter_recipient_minutes=5,
        max_messages_per_recipient_24h=3,
        max_campaign_sends_per_day=10,
        max_refusals_count=3,
        max_refusal_rate=0.25,
        caution_refusal_rate=0.10,
        min_sends_for_rate=4,
        pause_duration_hours=24,
    )
    policies = OutreachPolicyGuard(repo, policy=policy_cfg, rng=random.Random(42))
    adapter = SimulatedChannelAdapter("whatsapp")
    dispatcher = OutreachDispatcher(
        repo, approvals, campaigns=campaigns, policy_guard=policies, adapters=[adapter]
    )
    conversations = ConversationManager(
        repo, dispatcher, campaigns=campaigns, policy_guard=policies
    )
    handoff = HandoffService(repo, conversations, dispatcher, campaigns=campaigns, events=bus)
    conversations.handoff_service = handoff
    return repo, catalog, detector, qualifier, strategy, campaigns, approvals, policies, adapter, dispatcher, conversations


def daytime() -> datetime:
    return datetime(2026, 12, 7, 14, 0, tzinfo=timezone.utc)


def seed_approved(env, name="Clínica Um", phone="+5541999996001"):
    repo, catalog, detector, qualifier, strategy, campaigns, approvals, _, _, _, _ = env
    existing = catalog.search("Agenda Protegida")
    svc = existing[0] if existing else catalog.create(
        {
            "name": "Agenda Protegida",
            "status": "active",
            "short_description": "Triagem e agenda digital.",
            "full_description": "Automação para clínicas.",
            "target_market": "Clínicas",
            "problems_solved": ["Agendamentos exclusivamente por telefone"],
            "benefits": ["Menos filas"],
            "deliverables": ["Fluxo digital"],
        }
    )
    camp = campaigns.create_campaign({"name": f"Camp {name}", "status": "active", "service_ids": [svc.id]})
    comp = repo.save(Company(legal_name=name, industry="Clínica", phone=phone))
    repo.link_company(camp.id, comp.id)
    docs = {
        f"https://a.example.org/{comp.id}": {
            "title": "A",
            "content": "Site: Agendamentos exclusivamente por telefone.",
            "claims": [{"claim_type": "process_signal", "value": "Agendamentos exclusivamente por telefone", "excerpt": "Site: Agendamentos exclusivamente por telefone.", "kind": "fact", "single_valued": True}],
        },
        f"https://b.example.org/{comp.id}": {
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
        recipient=phone,
        channel="whatsapp",
        approved_by="borges",
        as_of=daytime(),
    )
    return camp, comp, draft, issued


def test_variable_reply_delay_contact_hours_and_cadence_window(env):
    _, _, _, _, _, _, _, policies, _, dispatcher, _ = env
    for _ in range(10):
        delay = policies.next_reply_delay()
        assert timedelta(minutes=1) <= delay <= timedelta(minutes=30)

    camp1, _, d1, iss1 = seed_approved(env, "Clínica A", "+5541999996101")
    camp2, _, d2, iss2 = seed_approved(env, "Clínica B", "+5541999996102")

    # Outside contact hours (03:00 UTC) blocked
    night = datetime(2026, 12, 7, 3, 0, tzinfo=timezone.utc)
    assert policies.check_send_allowed(camp1.id, "+5541999996101", "whatsapp", as_of=night).reason == "outside_contact_hours"

    # First send succeeds at 14:00
    t0 = daytime()
    dispatcher.send_initial_outreach(
        campaign_id=camp1.id,
        company_id=d1.company_id,
        draft_id=d1.id,
        approval_id=iss1["approval_id"],
        approval_token=iss1["token"],
        recipient="+5541999996101",
        channel="whatsapp",
        idempotency_key="cad-1",
        as_of=t0,
    )

    # Different recipient within 5 minutes is blocked by cadence window
    with pytest.raises(ChannelDeliveryError, match="inter_recipient_cadence_window"):
        dispatcher.send_initial_outreach(
            campaign_id=camp2.id,
            company_id=d2.company_id,
            draft_id=d2.id,
            approval_id=iss2["approval_id"],
            approval_token=iss2["token"],
            recipient="+5541999996102",
            channel="whatsapp",
            idempotency_key="cad-2",
            as_of=t0 + timedelta(minutes=2),
        )

    # After 5+ minutes succeeds
    sent2 = dispatcher.send_initial_outreach(
        campaign_id=camp2.id,
        company_id=d2.company_id,
        draft_id=d2.id,
        approval_id=iss2["approval_id"],
        approval_token=iss2["token"],
        recipient="+5541999996102",
        channel="whatsapp",
        idempotency_key="cad-2b",
        as_of=t0 + timedelta(minutes=6),
    )
    assert sent2["status"] == "sent"


def test_global_suppression_across_campaigns_and_auto_pause_allows_research(env):
    repo, _, detector, qualifier, _, _, _, policies, _, dispatcher, conversations = env
    t0 = daytime()
    camp1, comp1, d1, iss1 = seed_approved(env, "Clínica Sup1", "+5541999996201")
    sent = dispatcher.send_initial_outreach(
        campaign_id=camp1.id,
        company_id=comp1.id,
        draft_id=d1.id,
        approval_id=iss1["approval_id"],
        approval_token=iss1["token"],
        recipient="+5541999996201",
        channel="whatsapp",
        idempotency_key="sup-1",
        as_of=t0,
    )
    # Queue an agent reply, then receive opt-out
    dispatcher.queue_reply(
        conversation_id=sent["conversation_id"],
        recipient="+5541999996201",
        channel="whatsapp",
        content="Seguimos por aqui",
        idempotency_key="sup-q",
        scheduled_for=t0 + timedelta(minutes=10),
    )
    conversations.set_attendance_mode(sent["conversation_id"], "auto_authorized")
    dispatcher.receive_inbound(
        "whatsapp",
        {"external_message_id": "in-sup", "sender": "+5541999996201", "content": "Pare de me chamar, remova meu número"},
        as_of=t0 + timedelta(minutes=1),
    )
    res = conversations.process_inbound(sent["conversation_id"], as_of=t0 + timedelta(minutes=1))
    assert res["action"] == "suppressed_opt_out"
    assert policies.is_suppressed("+5541999996201") is True
    assert dispatcher.dispatch_due(as_of=t0 + timedelta(minutes=20)) == []

    # Suppressed recipient blocked in a completely different campaign
    camp2, _, d2, iss2 = seed_approved(env, "Clínica Sup2", "+55 (41) 99999-6201")
    with pytest.raises(ChannelDeliveryError, match="recipient_suppressed"):
        dispatcher.send_initial_outreach(
            campaign_id=camp2.id,
            company_id=d2.company_id,
            draft_id=d2.id,
            approval_id=iss2["approval_id"],
            approval_token=iss2["token"],
            recipient="+5541999996201",
            channel="whatsapp",
            idempotency_key="sup-2",
            as_of=t0 + timedelta(minutes=10),
        )

    # High refusal count triggers PAUSED >= 24h, while research/qualification still succeed
    policies.register_refusal("+5541999996202", channel="whatsapp", reason="opt_out", as_of=t0)
    reg = policies.register_refusal("+5541999996203", channel="whatsapp", reason="opt_out", as_of=t0)
    assert reg["protection_state"] == "PAUSED"
    state = policies.get_protection_state()
    assert state["state"] == "PAUSED" and state["paused_until"] is not None
    assert policies.check_send_allowed(camp2.id, "+5541999996299", "whatsapp", as_of=t0 + timedelta(hours=1)).allowed is False

    # Research & qualification remain allowed during PAUSED
    assert detector.detect(camp2.id, d2.company_id)["status"] == "hypotheses"
    assert qualifier.evaluate(camp2.id, d2.company_id)["matching_status"] == "matched"

    # Cannot resume before paused_until without force; requires human actor
    with pytest.raises(ValueError, match="human actor"):
        policies.resume_sending(approved_by="system", force=True)
    with pytest.raises(ValueError, match="Protection pause active"):
        policies.resume_sending(approved_by="borges", as_of=t0 + timedelta(hours=12))
    resumed = policies.resume_sending(approved_by="borges", as_of=t0 + timedelta(hours=25))
    assert resumed["state"] == "NORMAL"

    # Protection audit is immutable
    with repo.db.transaction() as conn:
        with pytest.raises(sqlite3.IntegrityError, match="audit is immutable"):
            conn.execute("UPDATE spector_protection_audit SET actor='fake'")


def test_caution_mode_caps_and_bootstrap_wiring(env, tmp_path):
    _, _, _, _, _, _, _, policies, _, _, _ = env
    t0 = daytime()
    for i in range(9):
        policies.record_delivery_event("sent", campaign_id=None, recipient=f"+554198888000{i}", channel="whatsapp", as_of=t0)
    policies.register_refusal("+5541988880099", channel="whatsapp", reason="opt_out", as_of=t0)
    # 1 refusal / 9 sends = 11.1% >= 10% caution_refusal_rate (< 25% max) -> CAUTION
    assert policies.get_protection_state()["state"] == "CAUTION"

    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        auto_start=False,
    )
    app.start()
    try:
        assert app.spector_policies.repository.db.db_path == app.db.db_path
        assert app.spector_channels.policy_guard is app.spector_policies
        assert app.spector_conversations.policy_guard is app.spector_policies
        assert app.migration_runner.applied_versions()[-1] == 17
        with pytest.raises(RuntimeError, match="disabled"):
            app.spector_policies.get_protection_state()
    finally:
        app.stop()
