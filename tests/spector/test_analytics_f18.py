"""F18 commercial analytics, token/cost provider breakdown, trace correlation, and metrics API tests."""

from datetime import datetime, timezone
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
from backend.spector.analytics import SpectorAnalytics
from backend.spector.approvals import OutreachApprovalService
from backend.spector.campaigns import CampaignManager
from backend.spector.channels import OutreachDispatcher, SimulatedChannelAdapter
from backend.spector.conversations import ConversationManager
from backend.spector.handoff import HandoffService
from backend.spector.models import Company, OutreachDraft
from backend.spector.policies import OutreachPolicyGuard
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
    db = SQLiteDatabase(tmp_path / "analytics.sqlite3")
    assert MigrationRunner(db, ALL_MIGRATIONS).apply_pending() == list(range(1, 19))
    repo = SpectorRepository(db)
    bus = EventBus()
    catalog = ServiceCatalog(repo)
    detector = ProblemDetectionEngine(repo)
    qualifier = QualificationEngine(repo, detector)
    strategy = SalesStrategyEngine(repo, qualifier)
    campaigns = CampaignManager(repo, events=bus)
    approvals = OutreachApprovalService(repo, campaigns=campaigns)
    policies = OutreachPolicyGuard(repo)
    adapter = SimulatedChannelAdapter("whatsapp")
    dispatcher = OutreachDispatcher(repo, approvals, campaigns=campaigns, policy_guard=policies, adapters=[adapter])
    conversations = ConversationManager(repo, dispatcher, campaigns=campaigns, policy_guard=policies)
    handoff = HandoffService(repo, conversations, dispatcher, campaigns=campaigns, events=bus)
    conversations.handoff_service = handoff
    analytics = SpectorAnalytics(repo)
    return repo, catalog, detector, qualifier, strategy, campaigns, approvals, policies, dispatcher, conversations, analytics


def test_campaign_metrics_tokens_costs_and_trace_correlation(env, monkeypatch):
    repo, catalog, detector, qualifier, strategy, campaigns, approvals, policies, dispatcher, conversations, analytics = env
    svc = catalog.create(
        {
            "name": "Agenda Analytics",
            "status": "active",
            "short_description": "Agenda digital.",
            "full_description": "Fluxo para clínicas.",
            "target_market": "Clínicas",
            "problems_solved": ["Agendamentos exclusivamente por telefone"],
            "benefits": ["Menos filas"],
            "deliverables": ["Fluxo"],
        }
    )
    camp = campaigns.create_campaign({"name": "Camp Analytics", "status": "active", "service_ids": [svc.id]})
    c1 = repo.save(Company(legal_name="Clínica An 1", industry="Clínica", phone="+5541999997001"))
    c2 = repo.save(Company(legal_name="Clínica An 2", industry="Clínica", phone="+5541999997002"))
    repo.link_company(camp.id, c1.id)
    repo.link_company(camp.id, c2.id)
    with repo.db.transaction() as conn:
        CampaignManager.set_opportunity_state(conn, camp.id, c2.id, state="discarded")

    docs = {
        "https://a.example.org/an": {
            "title": "A",
            "content": "Site: Agendamentos exclusivamente por telefone.",
            "claims": [{"claim_type": "process_signal", "value": "Agendamentos exclusivamente por telefone", "excerpt": "Site: Agendamentos exclusivamente por telefone.", "kind": "fact", "single_valued": True}],
        },
        "https://b.example.org/an": {
            "title": "B",
            "content": "Guia: Agendamentos exclusivamente por telefone.",
            "claims": [{"claim_type": "process_signal", "value": "Agendamentos exclusivamente por telefone", "excerpt": "Guia: Agendamentos exclusivamente por telefone.", "kind": "fact", "single_valued": True}],
        },
    }
    res = ResearchEngine(repo, connectors=[StructuredResearchConnector("dir", lambda u, _: docs[u])])
    rid = res.start(camp.id, c1.id, sources=[ResearchSource(connector_name="dir", url=u) for u in docs], max_requests=2)
    res.execute_next(rid)
    res.execute_next(rid)
    detector.detect(camp.id, c1.id)
    qualifier.evaluate(camp.id, c1.id)
    strat = strategy.generate(camp.id, c1.id)
    draft = repo.get(OutreachDraft, strat["draft_id"])
    t0 = datetime(2026, 12, 7, 14, 0, tzinfo=timezone.utc)
    issued = approvals.approve_draft(
        campaign_id=camp.id,
        company_id=c1.id,
        draft_id=draft.id,
        recipient="+5541999997001",
        channel="whatsapp",
        approved_by="borges",
        as_of=t0,
    )
    sent = dispatcher.send_initial_outreach(
        campaign_id=camp.id,
        company_id=c1.id,
        draft_id=draft.id,
        approval_id=issued["approval_id"],
        approval_token=issued["token"],
        recipient="+5541999997001",
        channel="whatsapp",
        idempotency_key="an-1",
        as_of=t0,
    )
    dispatcher.receive_inbound(
        "whatsapp",
        {"external_message_id": "in-an1", "sender": "+5541999997001", "content": "Quero orçamento!"},
        as_of=t0,
    )
    conversations.process_inbound(sent["conversation_id"], as_of=t0)

    # Seed model_usage and trace spans
    with repo.db.transaction() as conn:
        conn.execute(
            """INSERT INTO model_usage
               (request_id, period, provider, model, module, campaign_id, task_id, agent_id,
                input_tokens, output_tokens, cached_input_tokens, reserved_usd, calculated_usd, status, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            ("req_an_1", "2026-12", "openai", "gpt-4o-mini", "spector", camp.id, "t1", "strategy", 500, 120, 0, 0.01, 0.0025, "settled", t0.isoformat()),
        )

    trace_id = "trc_camp_1"
    analytics.record_span(
        trace_id=trace_id,
        stage="research",
        status="completed",
        campaign_id=camp.id,
        task_id="t1",
        company_id=c1.id,
        agent_role="research",
        provider="local",
        model_name="qwen2.5:3b",
        tool_name="web_extract",
        source_ref="https://a.example.org/an",
        duration_ms=120.5,
        as_of=t0,
    )
    analytics.record_span(
        trace_id=trace_id,
        stage="outreach",
        status="completed",
        campaign_id=camp.id,
        task_id="t1",
        company_id=c1.id,
        duration_ms=15.0,
        as_of=t0,
    )

    metrics = analytics.campaign_metrics(camp.id)
    assert metrics["companies_discovered"] == 2
    assert metrics["companies_qualified"] == 1
    assert metrics["opportunities_discarded"] == 1
    assert metrics["messages_sent"] == 1
    assert metrics["replies_received"] == 1
    assert metrics["interests_identified"] == 1
    assert metrics["human_handoffs"] == 1
    assert metrics["tokens_and_costs"]["total_tokens"] == 620
    assert metrics["tokens_and_costs"]["total_cost_usd"] == 0.0025
    assert metrics["execution"]["span_count"] == 2
    assert metrics["execution"]["total_duration_ms"] == 135.5

    timeline = analytics.trace_timeline(trace_id)
    assert [s["stage"] for s in timeline] == ["research", "outreach"]
    assert timeline[0]["source_ref"] == "https://a.example.org/an"

    # Trace spans are immutable
    with repo.db.transaction() as conn:
        with pytest.raises(sqlite3.IntegrityError, match="trace span is immutable"):
            conn.execute("UPDATE spector_trace_span SET status='failed'")

    # HTTP routes
    from backend.spector.security import SpectorSecurityService

    sec = SpectorSecurityService(repo)
    _, op_token = sec.issue_token(label="test-admin", role="admin", created_by="pytest")
    monkeypatch.setattr(views, "_enabled", lambda: True)
    monkeypatch.setattr(views, "_analytics", lambda: analytics)
    monkeypatch.setattr(views, "_security", lambda: sec)
    client = Client(HTTP_HOST="localhost", HTTP_AUTHORIZATION=f"Bearer {op_token}")
    r_m = client.get(f"/api/spector/campaigns/{camp.id}/metrics")
    assert r_m.status_code == 200 and r_m.json()["human_handoffs"] == 1
    r_t = client.get(f"/api/spector/traces/{trace_id}")
    assert r_t.status_code == 200 and len(r_t.json()["spans"]) == 2


def test_bootstrap_wires_analytics_and_respects_disabled_flag(tmp_path):
    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        auto_start=False,
    )
    app.start()
    try:
        assert app.spector_analytics.repository.db.db_path == app.db.db_path
        assert app.migration_runner.applied_versions()[-1] == 18
        with pytest.raises(RuntimeError, match="disabled"):
            app.spector_analytics.global_summary()
    finally:
        app.stop()
