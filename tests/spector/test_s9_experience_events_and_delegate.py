"""Tests for persisted BI dossiers/sessions, RFB legal_name, outreach/send BI IDs, Via OROS delegate, and autonomous events."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import django
import pytest
from django.test import Client

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")
django.setup()

import backend.app.bootstrap as bootstrap_mod
from backend.spector import views as spector_views
from backend.spector.autonomous import (
    parse_delegate_intent,
    queue_first_outreach_drafts,
    run_spector_event_prospecting,
)
from backend.spector.business.enrichment_engine import WebEnrichmentEngine
from backend.spector.business.entity_resolution import EntityCandidate, ResolvedEntity
from backend.spector.business.pricing_engine import PricingEngine
from backend.spector.business.opportunity_intelligence import QualifiedOpportunityEngine
from backend.spector.business.research_controller import ResearchController
from backend.spector.business.schemas import FieldAttribute, FieldStatus
from backend.spector.models import OutreachDraft
from backend.spector.providers.brasilapi import CNPJRecord
from backend.spector.providers.cnpj_local import CNPJIntelligenceService, LocalCNPJIndex
from backend.spector.runtime import SpectorBIRuntime
from backend.spector.business.discovery import CallableDiscoveryProvider, MultiSourceDiscoveryOrchestrator


@pytest.fixture()
def isolated_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("OROS_CFG__SPECTOR__ENABLED", "true")
    monkeypatch.setenv("OROS_CFG__SYSTEM__OFFLINE_MODE", "hybrid")
    bootstrap_mod.reset_application()
    spector_views._BI_RUNTIMES.clear()
    app = bootstrap_mod.create_application(
        db_path=tmp_path / "oros-s9-exp.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        auto_start=True,
        recover_on_start=False,
    )
    bootstrap_mod._APP_SINGLETON = app
    yield app
    spector_views._BI_RUNTIMES.clear()
    bootstrap_mod.reset_application()


def _wait_event_exec(runner, execution_id: str, timeout: float = 25.0):
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        payload = runner.get_execution(execution_id)
        if payload and payload.status in {"completed", "partial", "failed", "cancelled"}:
            return payload
        time.sleep(0.03)
    raise AssertionError(f"Event execution {execution_id} did not finish")


def test_persisted_bi_dossiers_and_sessions_survive_runtime_clear(isolated_app) -> None:
    app = isolated_app
    repo = app.spector_repository
    client = Client()

    def _disc(intent, limit, page):
        return [
            EntityCandidate(
                id="gp_1",
                source="google_places",
                name="Clínica Sorriso Real",
                phone="+5564999991111",
                city="Catalão",
                state="GO",
                address="Av. 20 de Agosto, 100 - Catalão - GO",
            )
        ]

    enricher = WebEnrichmentEngine(search_fn=lambda q, n: [])
    runtime = SpectorBIRuntime(
        discovery_orchestrator=MultiSourceDiscoveryOrchestrator([CallableDiscoveryProvider("google_places", _disc)]),
        web_enricher=enricher,
        cnpj_service=CNPJIntelligenceService(local_index=None, remote_provider=None),
        repository=repo,
    )
    session = runtime.start_search(
        "clínicas odontológicas",
        default_city="Catalão",
        default_state="GO",
        auto_quick_scan=False,
        run_async=False,
    )
    assert session.status == "completed"

    # Simulate server restart / in-memory cache clear
    spector_views._BI_RUNTIMES.clear()

    d_res = client.get("/api/spector/bi/dossiers", HTTP_HOST="127.0.0.1:8000", REMOTE_ADDR="127.0.0.1")
    assert d_res.status_code == 200
    d_json = json.loads(d_res.content)
    assert d_json["count"] == 1
    assert d_json["dossiers"][0]["company_name"] == "Clínica Sorriso Real"
    assert d_json["dossiers"][0]["city"] == "Catalão"
    assert d_json["dossiers"][0]["session_id"] == session.session_id

    s_res = client.get("/api/spector/bi/sessions", HTTP_HOST="127.0.0.1:8000", REMOTE_ADDR="127.0.0.1")
    assert s_res.status_code == 200
    s_json = json.loads(s_res.content)
    assert s_json["count"] == 1
    assert s_json["sessions"][0]["session_id"] == session.session_id
    assert s_json["sessions"][0]["dossiers_count"] == 1


def test_rfb_legal_name_overrides_display_name_in_research_controller(tmp_path: Path) -> None:
    idx_path = tmp_path / "cnpj.sqlite3"
    idx = LocalCNPJIndex(db_path=idx_path)
    idx.build_from_records(
        [
            CNPJRecord(
                cnpj="55116442000190",
                razao_social="VITORIA CLINICA ODONTOLOGIA LTDA",
                nome_fantasia="Vitória Clínica",
                cnae_principal="8630504",
                situacao_cadastral="ATIVA",
                is_active=True,
                capital_social=200000.0,
                porte_cadastral="ME",
                address="Av. 20 de Agosto, 500",
                city="Catalão",
                state="GO",
                source="cnpj_local",
            )
        ]
    )
    ent = ResolvedEntity(
        entity_id="ent_rfb_1",
        canonical_name="Vitória Clínica Odontológica - Dentista em Catalão",
        sources=["google_places"],
        members=[
            EntityCandidate(
                id="gp_rfb_1",
                source="google_places",
                name="Vitória Clínica Odontológica - Dentista em Catalão",
                city="Catalão",
                state="GO",
                address="Av. 20 de Agosto, 500",
            )
        ],
        field_attributes={
            "legal_name": FieldAttribute(field="legal_name", value="Vitória Clínica Odontológica - Dentista em Catalão", status=FieldStatus.UNVERIFIED),
            "city": FieldAttribute(field="city", value="Catalão", status=FieldStatus.VERIFIED),
            "state": FieldAttribute(field="state", value="GO", status=FieldStatus.VERIFIED),
            "address": FieldAttribute(field="address", value="Av. 20 de Agosto, 500", status=FieldStatus.VERIFIED),
        },
    )
    ctrl = ResearchController(
        web_enricher=WebEnrichmentEngine(search_fn=lambda q, n: []),
        cnpj_service=CNPJIntelligenceService(local_index=idx, remote_provider=None),
    )
    res = ctrl.investigate(ent, auto_quick_scan=False)
    assert res.economic.cnpj == "55.116.442/0001-90"
    assert res.economic.legal_name == "VITORIA CLINICA ODONTOLOGIA LTDA"
    assert res.field_attributes["legal_name"].value == "VITORIA CLINICA ODONTOLOGIA LTDA"
    assert res.field_attributes["legal_name"].status == FieldStatus.VERIFIED
    assert res.field_attributes["trade_name"].value == "Vitória Clínica"


def test_outreach_send_accepts_bi_entity_id_without_404(isolated_app) -> None:
    client = Client()
    r = client.post(
        "/api/spector/outreach/send",
        data=json.dumps(
            {
                "company_id": "ent_bi_new_001",
                "company_name": "Clínica Alpha",
                "recipient": "+5564999992222",
                "content": "Olá! Podemos conversar 10 minutos sobre agendamento online?",
                "channel": "whatsapp",
                "approved_by": "Senhor",
            }
        ),
        content_type="application/json",
        HTTP_HOST="127.0.0.1:8000",
        REMOTE_ADDR="127.0.0.1",
    )
    assert r.status_code == 201, r.content
    body = json.loads(r.content)
    assert body["ok"] is True
    assert body["company_id"] == "ent_bi_new_001"
    assert body["approval_id"]


def test_autonomous_queue_and_human_approval_workflow(isolated_app) -> None:
    app = isolated_app
    repo = app.spector_repository
    client = Client()

    sample_dossiers = [
        {
            "entity_id": "ent_auto_ok",
            "company_id": "ent_auto_ok",
            "company_name": "Clínica Boa",
            "phone": "+5564999993333",
            "city": "Catalão",
            "state": "GO",
            "opportunity_score": 78.0,
            "commercial_readiness": "partial_economic_unknown",
            "pain_intelligence": {"clusters": [{"title": "Dificuldade de agendamento", "solvable_by_portfolio": True}]},
            "qualified_opportunities": [{"service_id": "online_scheduling", "service_name": "Agendamento Online", "priority": "high"}],
        },
        {
            "entity_id": "ent_auto_low",
            "company_id": "ent_auto_low",
            "company_name": "Baixo Score",
            "phone": "+5564999994444",
            "opportunity_score": 25.0,
            "commercial_readiness": "insufficient_evidence",
            "qualified_opportunities": [{"service_id": "web_development", "service_name": "Site", "priority": "low"}],
        },
        {
            "entity_id": "ent_auto_blocked",
            "company_id": "ent_auto_blocked",
            "company_name": "Inapta SA",
            "phone": "+5564999995555",
            "opportunity_score": 90.0,
            "commercial_readiness": "blocked_registration",
            "qualified_opportunities": [{"service_id": "web_development", "service_name": "Site", "priority": "high"}],
        },
    ]

    from backend.spector.models import Campaign
    repo.save(Campaign(id="cmp_test_auto", name="Campanha Auto Teste", status="active"))

    # Autonomous run helper creates pending_approval drafts ONLY (zero approvals, zero sends)
    stats1 = queue_first_outreach_drafts(
        repo,
        sample_dossiers,
        campaign_id="cmp_test_auto",
        event_id="spector_ev_test",
        min_opportunity_score=50.0,
    )
    assert stats1["queued_count"] == 1
    assert stats1["skipped_below_threshold"] == 1
    assert stats1["skipped_blocked"] == 1

    # Re-run deduplicates
    stats2 = queue_first_outreach_drafts(
        repo,
        sample_dossiers,
        campaign_id="cmp_test_auto",
        event_id="spector_ev_test",
        min_opportunity_score=50.0,
    )
    assert stats2["queued_count"] == 0
    assert stats2["skipped_duplicates"] == 1

    # Zero SendApproval rows must exist before human action!
    with repo.db.connect() as conn:
        approvals_before = conn.execute("SELECT COUNT(*) FROM spector_send_approval").fetchone()[0]
    assert approvals_before == 0

    # List pending queue via API
    p_res = client.get("/api/spector/outreach/pending", HTTP_HOST="127.0.0.1:8000", REMOTE_ADDR="127.0.0.1")
    assert p_res.status_code == 200
    p_body = json.loads(p_res.content)
    assert p_body["count"] == 1
    draft_id = p_body["drafts"][0]["draft_id"]

    # Reject non-human actor
    bad_actor = client.post(
        f"/api/spector/outreach/pending/{draft_id}/approve",
        data=json.dumps({"approved_by": "agent"}),
        content_type="application/json",
        HTTP_HOST="127.0.0.1:8000",
        REMOTE_ADDR="127.0.0.1",
    )
    assert bad_actor.status_code == 400

    # Approve with explicit human actor & edited message -> sends once
    ok_res = client.post(
        f"/api/spector/outreach/pending/{draft_id}/approve",
        data=json.dumps(
            {
                "approved_by": "Senhor",
                "message": "Olá Clínica Boa! Podemos conversar 10 minutos sobre agendamento online?",
                "recipient": "+5564999993333",
            }
        ),
        content_type="application/json",
        HTTP_HOST="127.0.0.1:8000",
        REMOTE_ADDR="127.0.0.1",
    )
    assert ok_res.status_code == 201, ok_res.content
    assert json.loads(ok_res.content)["approval_id"]

    # Reject path works cleanly on another draft
    stats3 = queue_first_outreach_drafts(
        repo,
        [{**sample_dossiers[0], "entity_id": "ent_reject_me", "company_id": "ent_reject_me", "company_name": "Rejeitar"}],
        campaign_id="cmp_test_auto",
    )
    rej_id = stats3["queued_draft_ids"][0]
    rej_res = client.post(
        f"/api/spector/outreach/pending/{rej_id}/reject",
        data=json.dumps({"reason": "fora_do_perfil"}),
        content_type="application/json",
        HTTP_HOST="127.0.0.1:8000",
        REMOTE_ADDR="127.0.0.1",
    )
    assert rej_res.status_code == 200
    assert json.loads(rej_res.content)["draft"]["approval_status"] == "rejected"
    assert repo.get(OutreachDraft, rej_id).sent_at is None


def test_autonomous_event_crud_and_runner_skips_presentation_window(isolated_app, monkeypatch: pytest.MonkeyPatch) -> None:
    app = isolated_app
    client = Client()
    opened_windows = []
    monkeypatch.setattr(app.event_runner.presentation_window, "open", lambda eid: opened_windows.append(eid))

    def _fake_prospecting(cfg, *, event_id=None, trigger_id=None):
        return {
            "session_id": "spb_fake_ev",
            "status": "completed",
            "query": cfg["query"],
            "dossiers_count": 2,
            "qualified_count": 1,
            "queued_drafts_count": 1,
            "queued_draft_ids": ["drf_fake"],
            "llm_tokens_used": 0,
        }

    app.event_runner.spector_prospecting_runner = _fake_prospecting

    # Create scheduled SPECTOR event
    create_res = client.post(
        "/api/spector/events",
        data=json.dumps(
            {
                "name": "Clínicas Catalão Diário",
                "query": "clínicas odontológicas",
                "city": "Catalão",
                "state": "GO",
                "max_candidates": 5,
                "min_opportunity_score": 55,
                "schedule_time": "08:30",
                "prepare_whatsapp_drafts": True,
            }
        ),
        content_type="application/json",
        HTTP_HOST="127.0.0.1:8000",
        REMOTE_ADDR="127.0.0.1",
    )
    assert create_res.status_code == 201, create_res.content
    ev = json.loads(create_res.content)["event"]
    ev_id = ev["id"]
    assert len(ev["triggers"]) == 2  # manual + schedule

    # Trigger manual execution
    run_res = client.post(
        f"/api/spector/events/{ev_id}/run",
        data="{}",
        content_type="application/json",
        HTTP_HOST="127.0.0.1:8000",
        REMOTE_ADDR="127.0.0.1",
    )
    assert run_res.status_code == 202, run_res.content
    exec_id = json.loads(run_res.content)["execution_id"]
    if not exec_id:
        act_id = json.loads(run_res.content)["activation"]["activation_id"]
        until = time.monotonic() + 3.0
        while not exec_id and time.monotonic() < until:
            exec_id = app.event_runner.find_execution(act_id)
            time.sleep(0.02)
    assert exec_id
    payload = _wait_event_exec(app.event_runner, exec_id)
    assert payload.status == "completed"
    assert payload.modules[0].data["queued_drafts_count"] == 1
    assert payload.modules[0].tokens_used == 0
    assert opened_windows == [], "SPECTOR-only autonomous events must not open fullscreen presentation window"

    # Toggle pause & resume
    tog_res = client.post(f"/api/spector/events/{ev_id}/toggle", data="{}", content_type="application/json", HTTP_HOST="127.0.0.1:8000", REMOTE_ADDR="127.0.0.1")
    assert tog_res.status_code == 200
    assert json.loads(tog_res.content)["event"]["enabled"] is False

    # Delete
    del_res = client.delete(f"/api/spector/events/{ev_id}/delete", HTTP_HOST="127.0.0.1:8000", REMOTE_ADDR="127.0.0.1")
    assert del_res.status_code == 200


def test_via_oros_delegate_intents_and_endpoint_zero_llm(isolated_app) -> None:
    assert parse_delegate_intent("gere o qr code whatsapp")["action"] == "whatsapp_qr"
    assert parse_delegate_intent("status do whatsapp")["action"] == "whatsapp_status"
    assert parse_delegate_intent("ver aprovações pendentes")["action"] == "pending_approvals"
    assert parse_delegate_intent("status e cotas google places")["action"] == "status"
    assert parse_delegate_intent("listar oportunidades")["action"] == "list_opportunities"
    ev_intent = parse_delegate_intent("agendar clínicas odontológicas em Catalão GO às 08:30", default_city="Catalão", default_state="GO")
    assert ev_intent["action"] == "create_event"
    assert ev_intent["time"] == "08:30"
    search_intent = parse_delegate_intent("busque 3 restaurantes em Catalão GO")
    assert search_intent["action"] == "search"
    assert search_intent["max_candidates"] == 3

    client = Client()
    for prompt, expected_action in (
        ("status e cotas", "status"),
        ("ver oportunidades", "list_opportunities"),
        ("aprovações pendentes", "pending_approvals"),
        ("listar eventos", "list_events"),
    ):
        r = client.post(
            "/api/spector/delegate",
            data=json.dumps({"prompt": prompt}),
            content_type="application/json",
            HTTP_HOST="127.0.0.1:8000",
            REMOTE_ADDR="127.0.0.1",
        )
        assert r.status_code == 200, r.content
        body = json.loads(r.content)
        assert body["action"] == expected_action
        assert body["llm_tokens_used"] == 0

    # Create autonomous event via Via OROS
    r_ev = client.post(
        "/api/spector/delegate",
        data=json.dumps({"prompt": "agendar 4 clínicas odontológicas em Catalão GO às 09:00"}),
        content_type="application/json",
        HTTP_HOST="127.0.0.1:8000",
        REMOTE_ADDR="127.0.0.1",
    )
    assert r_ev.status_code == 201, r_ev.content
    assert json.loads(r_ev.content)["action"] == "create_event"
    assert json.loads(r_ev.content)["target_tab"] == "events"


def test_opportunity_engine_never_emits_seo_or_site_audit_without_own_official_website() -> None:
    from backend.spector.business.pain_intelligence import PainIntelligenceReport
    from backend.spector.business.research_controller import (
        CompetitiveIntelligence,
        CustomerIntelligence,
        DigitalIntelligence,
        EconomicIntelligence,
        FourDimensionResearchResult,
        SufficiencyDecision,
    )
    from backend.spector.digital.quick_scan import QuickScanReport, TechnicalIssue

    bad_quick = QuickScanReport(
        url="https://clinica-exemplo.com.br",
        final_url="https://clinica-exemplo.com.br",
        status="ok",
        seo_score=40.0,
        issues=[
            TechnicalIssue(code="missing_title", dimension="seo", severity="medium", summary="no title"),
            TechnicalIssue(code="missing_meta", dimension="seo", severity="medium", summary="no meta"),
        ],
    )
    engine = QualifiedOpportunityEngine()
    base_kwargs = dict(
        entity_id="ent_guard",
        segment_profile="healthcare_dental",
        customer=CustomerIntelligence(pain_report=PainIntelligenceReport(company_id="ent_guard")),
        economic=EconomicIntelligence(),
        competitive=CompetitiveIntelligence(segment="healthcare_dental"),
        sufficiency=SufficiencyDecision(sufficient=False, reason="test"),
    )

    # (a) digital.website is None
    res_no_site = FourDimensionResearchResult(
        digital=DigitalIntelligence(website=None, website_classification="unknown_url"),
        quick_scan=bad_quick,
        **base_kwargs,
    )
    assert engine.evaluate(res_no_site).opportunities == []

    # (b) website_classification is social_network
    res_social = FourDimensionResearchResult(
        digital=DigitalIntelligence(website="https://instagram.com/clinica", website_classification="social_network"),
        quick_scan=bad_quick,
        **base_kwargs,
    )
    assert engine.evaluate(res_social).opportunities == []

    # (c) quick_scan redirected to Instagram
    redirect_quick = bad_quick.model_copy(update={"final_url": "https://instagram.com/clinica"})
    res_redirect = FourDimensionResearchResult(
        digital=DigitalIntelligence(website="https://clinica-exemplo.com.br", website_classification="official_website"),
        quick_scan=redirect_quick,
        **base_kwargs,
    )
    assert engine.evaluate(res_redirect).opportunities == []


def test_research_controller_demotes_site_redirecting_to_third_party() -> None:
    from backend.spector.digital.quick_scan import QuickScanReport

    class _RedirectScanner:
        def scan(self, url: str) -> QuickScanReport:
            return QuickScanReport(
                url=url,
                final_url="https://linktr.ee/clinicauniao",
                status="ok",
                seo_score=35.0,
            )

    ent = ResolvedEntity(
        entity_id="ent_redir_1",
        canonical_name="Clínica União",
        sources=["google_places"],
        members=[
            EntityCandidate(
                id="gp_redir_1",
                source="google_places",
                name="Clínica União",
                website="https://clinicauniao.com.br",
                city="Catalão",
                state="GO",
            )
        ],
        field_attributes={
            "website": FieldAttribute(field="website", value="https://clinicauniao.com.br", status=FieldStatus.VERIFIED),
            "city": FieldAttribute(field="city", value="Catalão", status=FieldStatus.VERIFIED),
            "state": FieldAttribute(field="state", value="GO", status=FieldStatus.VERIFIED),
        },
    )
    ctrl = ResearchController(
        web_enricher=WebEnrichmentEngine(search_fn=lambda q, n: []),
        cnpj_service=CNPJIntelligenceService(local_index=None, remote_provider=None),
        quick_scanner=_RedirectScanner(),
    )
    res = ctrl.investigate(ent, auto_quick_scan=True)
    assert res.digital.website is None
    assert res.quick_scan is None
    assert res.digital.website_classification == "link_aggregator"
    assert any("linktr.ee/clinicauniao" in tp["url"] for tp in res.digital.third_party_presence)
    assert QualifiedOpportunityEngine().evaluate(res).opportunities == []


def test_google_places_discovery_provider_reports_real_status_on_failure_and_fallback() -> None:
    from backend.spector.providers.google_places.provider import GooglePlacesDiscoveryProvider

    class _FakeGP:
        def __init__(self, resp):
            self._resp = resp

        def search_text(self, query, **kwargs):
            return self._resp

    # Unavailable / blocked with no candidates
    p_fail = GooglePlacesDiscoveryProvider(
        _FakeGP({"used_google_places": False, "used_fallback": False, "blocked_reason": "connect_error", "candidates": []})
    )
    orch_fail = MultiSourceDiscoveryOrchestrator([p_fail])
    r_fail = orch_fail.search("clínicas", max_candidates=3)
    assert r_fail.provider_status["google_places"] == "unavailable"
    assert r_fail.provider_errors["google_places"] == "connect_error"

    # Fallback returned candidates
    p_fb = GooglePlacesDiscoveryProvider(
        _FakeGP({
            "used_google_places": False,
            "used_fallback": True,
            "blocked_reason": "quota_exhausted",
            "candidates": [EntityCandidate(id="fb_1", source="browser_use", name="Clínica FB")],
        })
    )
    orch_fb = MultiSourceDiscoveryOrchestrator([p_fb])
    r_fb = orch_fb.search("clínicas", max_candidates=3)
    assert r_fb.provider_status["google_places"] == "fallback"
    assert r_fb.provider_errors["google_places"] == "quota_exhausted"


def test_research_controller_never_reports_official_website_when_site_is_unverified_or_absent() -> None:
    ent = ResolvedEntity(
        entity_id="ent_unverified_site_1",
        canonical_name="Clínica Sem Site Confirmado",
        sources=["google_places"],
        members=[
            EntityCandidate(
                id="gp_unv_1",
                source="google_places",
                name="Clínica Sem Site Confirmado",
                city="Catalão",
                state="GO",
            )
        ],
        field_attributes={
            "website": FieldAttribute(
                field="website",
                value="https://clinica-nao-confirmada.com.br",
                status=FieldStatus.NOT_FOUND,
            ),
            "city": FieldAttribute(field="city", value="Catalão", status=FieldStatus.VERIFIED),
            "state": FieldAttribute(field="state", value="GO", status=FieldStatus.VERIFIED),
        },
    )
    ctrl = ResearchController(
        web_enricher=WebEnrichmentEngine(search_fn=lambda q, n: []),
        cnpj_service=CNPJIntelligenceService(local_index=None, remote_provider=None),
    )
    res = ctrl.investigate(ent, auto_quick_scan=False)
    assert res.digital.website is None
    assert res.digital.website_classification == "unknown_url"


def test_first_outreach_message_identifies_synnet_and_avoids_catalog_jargon() -> None:
    from backend.spector.autonomous import build_first_outreach_message

    msg = build_first_outreach_message({
        "trade_name": "Clínica Sorriso",
        "city": "Catalão",
        "opportunities": [
            {
                "service_id": "seo_performance",
                "service_name": "SEO Técnico e Otimização de Performance Web",
                "priority": "high",
            }
        ],
        "pain_intelligence": {
            "clusters": [{"title": "Baixa visibilidade orgânica no Google", "solvable_by_portfolio": True}]
        },
    })
    assert "Synnet" in msg
    assert "Clínica Sorriso" in msg
    assert "Catalão" in msg
    assert "SEO Técnico e Otimização de Performance Web" not in msg
    assert "Acompanhei informações públicas" not in msg


def test_spector_config_persists_service_catalog_and_out_of_scope_for_whatsapp_ai(isolated_app) -> None:
    client = Client()
    get_res = client.get("/api/spector/config", HTTP_HOST="127.0.0.1:8000", REMOTE_ADDR="127.0.0.1")
    assert get_res.status_code == 200
    cfg_before = json.loads(get_res.content)["config"]
    assert len(cfg_before["service_catalog"]) == 12
    assert len(cfg_before["out_of_scope_items"]) >= 4

    post_res = client.post(
        "/api/spector/config",
        data=json.dumps(
            {
                "service_catalog_overrides": {
                    "mobile_apps": {"enabled": False},
                    "web_development": {
                        "enabled": True,
                        "name": "Sites e Landing Pages Synnet",
                        "pain_keys": ["broken_digital_experience", "order_delivery_tracking"],
                        "implementation_hours_range": [40, 120],
                        "monthly_maintenance_hours_range": [4, 12],
                        "limitations": ["Não inclui fotografia presencial"],
                    },
                },
                "out_of_scope_items": ["Não fazemos tráfego pago", "Não vendemos hardware"],
            }
        ),
        content_type="application/json",
        HTTP_HOST="127.0.0.1:8000",
        REMOTE_ADDR="127.0.0.1",
    )
    assert post_res.status_code == 200, post_res.content
    cfg_after = json.loads(post_res.content)["config"]
    assert cfg_after["out_of_scope_items"] == ["Não fazemos tráfego pago", "Não vendemos hardware"]
    by_id = {s["service_id"]: s for s in cfg_after["service_catalog"]}
    assert by_id["mobile_apps"]["enabled"] is False
    assert by_id["web_development"]["name"] == "Sites e Landing Pages Synnet"
    assert by_id["web_development"]["pain_keys"] == ["broken_digital_experience", "order_delivery_tracking"]
    assert by_id["web_development"]["implementation_hours_range"] == [40.0, 120.0]
    assert by_id["web_development"]["monthly_maintenance_hours_range"] == [4.0, 12.0]
    assert by_id["web_development"]["limitations"] == ["Não inclui fotografia presencial"]

    # WhatsApp knowledge context immediately reflects disabled services + custom out_of_scope
    from backend.spector.conversations import ConversationManager
    from backend.spector.models import Campaign, Company, Conversation

    repo = isolated_app.spector_repository
    camp = Campaign(name="Camp", objective="Prospectar")
    comp = Company(legal_name="Empresa Teste Ltda", trade_name="Empresa Teste")
    repo.save(camp)
    repo.save(comp)
    conv = Conversation(campaign_id=camp.id, company_id=comp.id, channel="whatsapp")
    repo.save(conv)

    cm = ConversationManager(repo, None)
    knowledge, _ = cm._build_spector_knowledge_context(conv, linked_service=None)
    cap_ids = {c["id"] for c in knowledge["portfolio_capabilities"]}
    assert "mobile_apps" not in cap_ids
    assert "web_development" in cap_ids
    assert knowledge["out_of_scope"] == ["Não fazemos tráfego pago", "Não vendemos hardware"]


def test_autonomous_event_allows_empty_query_objective_and_city_for_state_or_national_scope(isolated_app) -> None:
    client = Client()
    # Statewide search: no segment, no objective, no city, only state=GO
    res_state = client.post(
        "/api/spector/events",
        data=json.dumps({"query": "", "objective": "", "city": "", "state": "GO"}),
        content_type="application/json",
        HTTP_HOST="127.0.0.1:8000",
        REMOTE_ADDR="127.0.0.1",
    )
    assert res_state.status_code == 201, res_state.content
    ev_state = json.loads(res_state.content)["event"]
    assert ev_state["config"]["query"] == ""
    assert ev_state["config"]["city"] == ""
    assert ev_state["config"]["state"] == "GO"
    assert "Estado GO" in ev_state["name"]

    # Future national by objective: no segment, no city, no state, only objective
    res_fed = client.post(
        "/api/spector/events",
        data=json.dumps({"query": "", "objective": "agendamento online", "city": "", "state": ""}),
        content_type="application/json",
        HTTP_HOST="127.0.0.1:8000",
        REMOTE_ADDR="127.0.0.1",
    )
    assert res_fed.status_code == 201, res_fed.content
    ev_fed = json.loads(res_fed.content)["event"]
    assert ev_fed["config"]["state"] == ""
    assert ev_fed["config"]["objective"] == "agendamento online"
    assert "Nacional" in ev_fed["name"]

    # Runner handles empty query by falling back to objective or "empresas"
    seen_queries = []

    class _FakeSess:
        session_id = "spb_broad"
        def snapshot(self):
            return {"dossiers": []}

    class _FakeRuntime:
        def start_search(self, query, **kwargs):
            seen_queries.append((query, kwargs.get("default_city"), kwargs.get("default_state")))
            return _FakeSess()

    out1 = run_spector_event_prospecting({"query": "", "objective": "", "city": "", "state": "GO"}, runtime=_FakeRuntime())
    out2 = run_spector_event_prospecting({"query": "", "objective": "agendamento online", "city": "", "state": ""}, runtime=_FakeRuntime())
    assert out1["dossiers_count"] == 0
    assert out2["dossiers_count"] == 0
    assert seen_queries == [("empresas", "", "GO"), ("agendamento online", "", "")]


def test_first_outreach_message_mentions_managing_partner_when_available() -> None:
    from backend.spector.autonomous import build_first_outreach_message

    msg = build_first_outreach_message({
        "trade_name": "Clínica Sorriso",
        "city": "Catalão",
        "economic_profile": {
            "partners": [
                {"name": "MARIA CLARA", "role": "Sócio"},
                {"name": "JOÃO CARLOS SILVA", "role": "Sócio-Administrador"},
            ]
        },
        "qualified_opportunities": [
            {"service_id": "online_scheduling", "service_name": "Sistema de Agendamento"}
        ],
    })
    assert "João Carlos Silva" in msg
    assert "direcionar para João Carlos Silva" in msg






