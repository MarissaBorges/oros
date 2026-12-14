"""Tests for SPECTOR-BI-11 runtime/SSE streaming, BI-12 endpoints/export, and GP-07 Config API."""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

import django
import httpx
import pytest
from django.test import Client

import backend.app.bootstrap as bootstrap_mod
from backend.spector import views as spector_views
from backend.spector.business.discovery import (
    CallableDiscoveryProvider,
    MultiSourceDiscoveryOrchestrator,
)
from backend.spector.business.enrichment_engine import WebEnrichmentEngine
from backend.spector.business.entity_resolution import EntityCandidate
from backend.spector.business.evidence import FieldEvidence, merge_field_evidence
from backend.spector.business.schemas import FieldStatus
from backend.spector.digital.deep_scan import DeepScanner
from backend.spector.digital.lighthouse import LighthouseAdapter
from backend.spector.digital.quick_scan import QuickScanner
from backend.spector.providers.cnpj_local import CNPJIntelligenceService, LocalCNPJIndex
from backend.spector.runtime import RuntimeConcurrencyConfig, SpectorBIRuntime

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")
django.setup()


@pytest.fixture()
def isolated_bi_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("OROS_CFG__SPECTOR__ENABLED", "true")
    monkeypatch.setenv("OROS_CFG__SYSTEM__OFFLINE_MODE", "hybrid")
    bootstrap_mod.reset_application()
    spector_views._BI_RUNTIMES.clear()
    app = bootstrap_mod.create_application(
        db_path=tmp_path / "oros-bi-test.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        auto_start=True,
    )
    bootstrap_mod._APP_SINGLETON = app
    yield app
    spector_views._BI_RUNTIMES.clear()
    bootstrap_mod.reset_application()


def test_runtime_end_to_end_sse_events_and_leticia_rufino(tmp_path: Path) -> None:
    index = LocalCNPJIndex(db_path=tmp_path / "cnpj.sqlite3", dataset_version="2026-12", uf_scope="GO")
    index.build_from_records(
        [
            {
                "cnpj": "11.222.333/0001-81",
                "razao_social": "LETICIA RUFINO ARQUITETURA E DESIGN LTDA",
                "nome_fantasia": "Letícia Rufino Arquitetura Design",
                "situacao_cadastral": "ATIVA",
                "address": "Rua Rosemar Paranhos, 24",
                "city": "Catalão",
                "state": "GO",
            }
        ]
    )

    def osm_fn(intent, limit, page):
        return [
            EntityCandidate(
                id="osm_lr",
                source="openstreetmap",
                name="Letícia Rufino Interior Design",
                address="Rua Rosemar Paranhos, 24",
                city="Catalão",
                state="GO",
                category="interior_design",
            )
        ]

    def broken_fn(intent, limit, page):
        raise RuntimeError("Directory offline")

    def http_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "leticiarufino.com.br" in url:
            return httpx.Response(
                200,
                text=(
                    "<html lang='pt-BR'><head><title>Letícia Rufino Arquitetura Design</title></head>"
                    "<body><h1>Letícia Rufino</h1><p>Catalão, Rua Rosemar Paranhos, 24</p>"
                    "<a href='https://wa.me/5564999887766'>WhatsApp</a></body></html>"
                ),
            )
        return httpx.Response(404)

    http_client = httpx.Client(transport=httpx.MockTransport(http_handler))
    web_enricher = WebEnrichmentEngine(
        search_fn=lambda q, l: [{"title": "Letícia Rufino Arquitetura", "url": "https://leticiarufino.com.br"}],
        http_client=http_client,
    )
    quick = QuickScanner(http_client=http_client, probe_robots_sitemap=False)
    deep = DeepScanner(
        quick_scanner=quick,
        lighthouse_adapter=LighthouseAdapter(runner_fn=lambda url: {"categories": {"performance": {"score": 0.48}}}),
    )

    runtime = SpectorBIRuntime(
        discovery_orchestrator=MultiSourceDiscoveryOrchestrator(
            [
                CallableDiscoveryProvider("openstreetmap", osm_fn),
                CallableDiscoveryProvider("broken_dir", broken_fn),
            ]
        ),
        web_enricher=web_enricher,
        cnpj_service=CNPJIntelligenceService(local_index=index),
        quick_scanner=quick,
        deep_scanner=deep,
        concurrency=RuntimeConcurrencyConfig(business_enrichment=2, http_requests=4),
    )

    session = runtime.start_search("Encontre arquitetos em Catalão", run_async=False)
    assert session.status == "completed"
    stream_text = "".join(session.iter_sse())
    for required_event in (
        "search.started",
        "discovery.started",
        "business.discovered",
        "provider.unavailable",
        "enrichment.started",
        "business.updated",
        "evidence.verified",
        "analysis.started",
        "analysis.completed",
        "opportunity.updated",
        "search.completed",
    ):
        assert f"event: {required_event}" in stream_text

    snap = session.snapshot()
    assert len(snap["dossiers"]) == 1
    dossier = snap["dossiers"][0]
    assert dossier["website"] == "https://leticiarufino.com.br"
    assert dossier["field_attributes"]["website"]["status"] == FieldStatus.VERIFIED.value
    assert dossier["document_number"] == "11.222.333/0001-81"
    assert not any(o["opportunity_type"] == "CREATE_WEBSITE" for o in dossier["opportunities"])
    assert dossier["primary_opportunity"] != "CREATE_WEBSITE"
    assert any(o["opportunity_type"] in ("SEO_SERVICES", "REDESIGN_WEBSITE") for o in dossier["opportunities"])


def test_runtime_cancellation_and_failure_always_emit_terminal_event() -> None:
    gate = threading.Event()

    def slow_provider(intent, limit, page):
        gate.wait(timeout=1.0)
        return [EntityCandidate(id="x1", source="openstreetmap", name="Slow Co", city="Catalão")]

    runtime = SpectorBIRuntime(
        discovery_orchestrator=MultiSourceDiscoveryOrchestrator([CallableDiscoveryProvider("openstreetmap", slow_provider)])
    )
    session = runtime.start_search("arquitetos em Catalão", run_async=True)
    time.sleep(0.05)
    assert runtime.cancel_search(session.session_id) is True
    gate.set()
    session.done_event.wait(timeout=3.0)
    assert session.status == "cancelled"
    assert any(ev["event"] == "search.cancelled" for ev in session.events)

    # Unexpected exception in orchestrator emits search.failed
    class ExplodingOrch:
        def search(self, *args, **kwargs):
            raise ValueError("boom")

    fail_runtime = SpectorBIRuntime(discovery_orchestrator=ExplodingOrch())  # type: ignore[arg-type]
    fail_sess = fail_runtime.start_search("arquitetos", run_async=False)
    assert fail_sess.status == "failed"
    assert fail_sess.events[-1]["event"] == "search.failed"


def test_django_bi_endpoints_export_license_filter_and_google_places_config(
    isolated_bi_app, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = Client(HTTP_HOST="localhost")

    # Configure mock runtime with a google_places-tainted attribute + openstreetmap attribute
    def osm_fn(intent, limit, page):
        return [
            EntityCandidate(
                id="c1",
                source="openstreetmap",
                name="Escritório Teste",
                address="Rua A, 10",
                city="Catalão",
                state="GO",
            )
        ]

    rt = SpectorBIRuntime(
        discovery_orchestrator=MultiSourceDiscoveryOrchestrator([CallableDiscoveryProvider("openstreetmap", osm_fn)]),
        web_enricher=WebEnrichmentEngine(
            search_fn=lambda q, l: [],
            http_client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(404))),
        ),
        notification_manager=isolated_bi_app.notification_manager,
        quota_manager=spector_views._quota_manager(),
    )
    monkeypatch.setattr(spector_views, "_bi_runtime", lambda: rt)

    # 1. Start sync BI search and stream SSE
    start_res = client.post(
        "/api/spector/bi/search",
        data=json.dumps({"query": "arquitetos em Catalão", "run_async": False}),
        content_type="application/json",
    )
    assert start_res.status_code == 200
    sess_id = start_res.json()["session"]["session_id"]

    # Inject a google_places restricted field into session dossier to verify export strips it
    sess_obj = rt.get_session(sess_id)
    assert sess_obj is not None
    eid = next(iter(sess_obj.dossiers))
    gp_attr = merge_field_evidence(
        None,
        "website",
        "https://restricted-google.example.com",
        FieldEvidence(source="google_places", method="identity_match", observed_value="https://restricted-google.example.com"),
    )
    sess_obj.dossiers[eid]["website"] = "https://restricted-google.example.com"
    sess_obj.dossiers[eid]["field_attributes"]["website"] = gp_attr.model_dump(mode="json")

    stream_res = client.get(f"/api/spector/bi/search/{sess_id}/stream")
    assert stream_res.status_code == 200
    body = b"".join(stream_res.streaming_content).decode("utf-8")
    assert "event: search.completed" in body

    # 2. Export JSON & CSV must NOT leak non-persistable google_places data
    exp_json = client.get(f"/api/spector/bi/export?format=json&session_id={sess_id}")
    assert exp_json.status_code == 200
    exported_rec = exp_json.json()["records"][0]
    assert exported_rec["website"] is None
    assert exported_rec["field_attributes"]["website"]["status"] == "NOT_SEARCHED"

    exp_csv = client.get(f"/api/spector/bi/export?format=csv&session_id={sess_id}")
    assert exp_csv.status_code == 200
    assert "restricted-google.example.com" not in exp_csv.content.decode("utf-8")

    # 3. Google Places Quota (15 SKUs) & Config security (rejects paid overage & encrypts key)
    quota_res = client.get("/api/spector/google-places/quota")
    assert quota_res.status_code == 200
    q_data = quota_res.json()
    assert len(q_data["quota"]["skus"]) == 15
    assert q_data["config"]["allow_paid_overage"] is False

    bad_cfg = client.post(
        "/api/spector/google-places/config",
        data=json.dumps({"allow_paid_overage": True}),
        content_type="application/json",
    )
    assert bad_cfg.status_code == 400

    good_cfg = client.post(
        "/api/spector/google-places/config",
        data=json.dumps(
            {
                "enabled": False,
                "licensing_authorized": False,
                "distribution_mode": "intensive",
                "api_key": "AIzaSyFakeTestSecretValue12345",
            }
        ),
        content_type="application/json",
    )
    assert good_cfg.status_code == 200
    body_txt = good_cfg.content.decode("utf-8")
    assert good_cfg.json()["credential_configured"] is True
    assert "AIzaSyFakeTestSecretValue12345" not in body_txt
