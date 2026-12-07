"""F13 content-bound, recipient-bound, single-use send approval tests."""

from datetime import timedelta
import json
import os
import sqlite3

import django
import pytest
from django.test import Client

from backend.app.bootstrap import create_application
from backend.autonomy.permissions.approval_manager import ApprovalManager
from backend.contracts.common import utc_now
from backend.core.event_bus import EventBus
from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.spector import views
from backend.spector.approvals import ApprovalError, OutreachApprovalService
from backend.spector.campaigns import CampaignManager
from backend.spector.dossier import OpportunityDossierService
from backend.spector.models import Company, OutreachDraft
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
    db = SQLiteDatabase(tmp_path / "approvals.sqlite3")
    assert MigrationRunner(db, ALL_MIGRATIONS).apply_pending() == list(range(1, 19))
    repo = SpectorRepository(db)
    bus = EventBus()
    gw_approvals = ApprovalManager(db)
    catalog = ServiceCatalog(repo)
    detector = ProblemDetectionEngine(repo)
    qualifier = QualificationEngine(repo, detector)
    strategy = SalesStrategyEngine(repo, qualifier)
    campaigns = CampaignManager(repo, events=bus)
    approvals = OutreachApprovalService(repo, approval_manager=gw_approvals, campaigns=campaigns)
    dossier = OpportunityDossierService(
        repo, campaigns, detector, qualifier, strategy, approvals=approvals
    )
    return repo, catalog, detector, qualifier, strategy, campaigns, approvals, dossier


def seed_draft(env):
    repo, catalog, detector, qualifier, strategy, campaigns, _, _ = env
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
    camp = campaigns.create_campaign({"name": "Campanha Aprovação", "status": "active", "service_ids": [svc.id]})
    comp = repo.save(
        Company(
            legal_name="Clínica Ômega",
            industry="Clínica médica",
            phone="+55 41 99999-2222",
            website="https://omega.example.org",
        )
    )
    repo.link_company(camp.id, comp.id)
    docs = {
        "https://a.example.org/omega": {
            "title": "A",
            "content": "Site: Agendamentos exclusivamente por telefone.",
            "claims": [{"claim_type": "process_signal", "value": "Agendamentos exclusivamente por telefone", "excerpt": "Site: Agendamentos exclusivamente por telefone.", "kind": "fact", "single_valued": True}],
        },
        "https://b.example.org/omega": {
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
    return camp, comp, draft


def test_approve_unchanged_draft_and_single_use_consume(env):
    repo, _, _, _, _, _, approvals, _ = env
    camp, comp, draft = seed_draft(env)

    issued = approvals.approve_draft(
        campaign_id=camp.id,
        company_id=comp.id,
        draft_id=draft.id,
        recipient="+55 41 99999-2222",
        channel="whatsapp",
        approved_by="borges",
    )
    assert issued["status"] == "approved"
    assert issued["gateway_approval_id"] is not None

    # get() never returns raw token or token_sha256
    meta = approvals.get(issued["approval_id"])
    assert "token" not in meta and "token_sha256" not in meta
    assert meta["audit"][0]["action"] == "approved"

    consumed = approvals.verify_and_consume(
        issued["approval_id"],
        token=issued["token"],
        recipient="+55 41 99999-2222",
        channel="whatsapp",
        message=draft.message,
        idempotency_key="send-1",
    )
    assert consumed["status"] == "consumed"

    # Reuse rejected
    with pytest.raises(ApprovalError, match="status=consumed"):
        approvals.verify_and_consume(
            issued["approval_id"],
            token=issued["token"],
            recipient="+55 41 99999-2222",
            channel="whatsapp",
            message=draft.message,
            idempotency_key="send-2",
        )
    assert repo.get(OutreachDraft, draft.id).sent_at is None


def test_expired_altered_recipient_and_edit_after_approval_revoke(env):
    repo, _, _, _, _, _, approvals, dossier = env
    camp, comp, draft = seed_draft(env)

    # 1. Expired approval rejected
    exp_issued = approvals.approve_draft(
        campaign_id=camp.id,
        company_id=comp.id,
        draft_id=draft.id,
        recipient="+55 41 99999-2222",
        channel="whatsapp",
        approved_by="borges",
        ttl_seconds=60,
        as_of=utc_now() - timedelta(seconds=120),
    )
    with pytest.raises(ApprovalError, match="expired"):
        approvals.verify_and_consume(
            exp_issued["approval_id"],
            token=exp_issued["token"],
            recipient="+55 41 99999-2222",
            channel="whatsapp",
            message=draft.message,
            idempotency_key="exp-1",
        )

    # 2. Altered recipient invalidates & revokes approval
    issued2 = approvals.approve_draft(
        campaign_id=camp.id,
        company_id=comp.id,
        draft_id=draft.id,
        recipient="+55 41 99999-2222",
        channel="whatsapp",
        approved_by="borges",
    )
    with pytest.raises(ApprovalError, match="invalidated"):
        approvals.verify_and_consume(
            issued2["approval_id"],
            token=issued2["token"],
            recipient="+55 41 98888-0000",
            channel="whatsapp",
            message=draft.message,
            idempotency_key="alt-rec",
        )
    assert approvals.get(issued2["approval_id"])["status"] == "revoked"

    # 3. Editing draft via dossier immediately revokes active approval
    issued3 = approvals.approve_draft(
        campaign_id=camp.id,
        company_id=comp.id,
        draft_id=draft.id,
        recipient="+55 41 99999-2222",
        channel="whatsapp",
        approved_by="borges",
    )
    dossier.edit_draft_message(
        camp.id,
        comp.id,
        draft_id=draft.id,
        message="Olá! Podemos confirmar se o agendamento ainda é feito por telefone?",
    )
    assert approvals.get(issued3["approval_id"])["status"] == "revoked"
    assert repo.get(OutreachDraft, draft.id).approval_status == "draft"


def test_rejects_non_human_actor_and_manual_revocation_and_immutability(env):
    repo, _, _, _, _, _, approvals, _ = env
    camp, comp, draft = seed_draft(env)

    for bad_actor in ("", "model", "llm", "assistant", "agent", "spector"):
        with pytest.raises(ApprovalError, match="human actor"):
            approvals.approve_draft(
                campaign_id=camp.id,
                company_id=comp.id,
                draft_id=draft.id,
                recipient="+55 41 99999-2222",
                channel="whatsapp",
                approved_by=bad_actor,
            )

    issued = approvals.approve_draft(
        campaign_id=camp.id,
        company_id=comp.id,
        draft_id=draft.id,
        recipient="+55 41 99999-2222",
        channel="whatsapp",
        approved_by="borges",
    )
    revoked = approvals.revoke(issued["approval_id"], actor="borges", reason="review_abort")
    assert revoked["status"] == "revoked"
    assert repo.get(OutreachDraft, draft.id).approval_status == "revoked"

    with repo.db.transaction() as conn:
        with pytest.raises(sqlite3.IntegrityError, match="audit is immutable"):
            conn.execute("UPDATE spector_send_approval_audit SET actor='other'")
        with pytest.raises(sqlite3.IntegrityError, match="cannot be deleted"):
            conn.execute("DELETE FROM spector_send_approval WHERE id=?", (issued["approval_id"],))


def test_http_approve_send_rejects_blind_approved_true_and_hash_mismatch(env, monkeypatch):
    from backend.spector.security import SpectorSecurityService

    repo, _, _, _, _, campaigns, approvals, dossier = env
    camp, comp, draft = seed_draft(env)
    sec = SpectorSecurityService(repo)
    _, op_token = sec.issue_token(label="test-admin", role="admin", created_by="pytest")
    monkeypatch.setattr(views, "_enabled", lambda: True)
    monkeypatch.setattr(views, "_campaigns", lambda: campaigns)
    monkeypatch.setattr(views, "_approvals", lambda: approvals)
    monkeypatch.setattr(views, "_dossier", lambda: dossier)
    monkeypatch.setattr(views, "_security", lambda: sec)

    client = Client(enforce_csrf_checks=True, HTTP_HOST="localhost", HTTP_AUTHORIZATION=f"Bearer {op_token}")
    panel = client.get("/api/spector/panel")
    assert panel.status_code == 200 and b"Aprovar envio" in panel.content
    headers = {"HTTP_X_CSRFTOKEN": client.cookies["csrftoken"].value}

    # Naive approved=True without bound fields & hash is rejected
    naive = client.post(
        f"/api/spector/campaigns/{camp.id}/opportunities/{comp.id}/draft/approve",
        data=json.dumps({"approved": True}),
        content_type="application/json",
        **headers,
    )
    assert naive.status_code == 400

    # Hash mismatch is rejected with 409
    stale = client.post(
        f"/api/spector/campaigns/{camp.id}/opportunities/{comp.id}/draft/approve",
        data=json.dumps(
            {
                "draft_id": draft.id,
                "recipient": "+55 41 99999-2222",
                "channel": "whatsapp",
                "approved_by": "borges",
                "expected_content_sha256": "deadbeef",
            }
        ),
        content_type="application/json",
        **headers,
    )
    assert stale.status_code == 409

    # Dossier exposes expected content_sha256; approving with exact hash succeeds
    dos = client.get(f"/api/spector/campaigns/{camp.id}/opportunities/{comp.id}").json()
    expected_hash = dos["approach"]["approval"]["content_sha256"]
    ok = client.post(
        f"/api/spector/campaigns/{camp.id}/opportunities/{comp.id}/draft/approve",
        data=json.dumps(
            {
                "draft_id": draft.id,
                "recipient": "+55 41 99999-2222",
                "channel": "whatsapp",
                "approved_by": "borges",
                "expected_content_sha256": expected_hash,
            }
        ),
        content_type="application/json",
        **headers,
    )
    assert ok.status_code == 201
    app_id = ok.json()["approval_id"]
    detail = client.get(f"/api/spector/approvals/{app_id}")
    assert detail.status_code == 200 and "token_sha256" not in detail.json()

    rev = client.post(
        f"/api/spector/approvals/{app_id}/revoke",
        data=json.dumps({"actor": "borges", "reason": "cancelado"}),
        content_type="application/json",
        **headers,
    )
    assert rev.status_code == 200 and rev.json()["status"] == "revoked"


def test_bootstrap_wires_approvals_and_respects_disabled_flag(tmp_path):
    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        auto_start=False,
    )
    app.start()
    try:
        assert app.spector_approvals.repository.db.db_path == app.db.db_path
        assert app.spector_dossier.approvals is app.spector_approvals
        assert app.migration_runner.applied_versions()[-1] == 18
        with pytest.raises(RuntimeError, match="disabled"):
            app.spector_approvals.get("ssa_missing")
    finally:
        app.stop()
