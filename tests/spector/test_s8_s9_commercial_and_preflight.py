"""S8 + S9 tests: Zero-Cost preflight, credential safety, pricing config API, SSE reconnection, Browser Use check."""

from __future__ import annotations

import ast
import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

import django
import httpx
import pytest
from django.test import Client

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")
django.setup()

import backend.app.bootstrap as bootstrap_mod
from backend.config.schema import GooglePlacesConfig
from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.spector import views as spector_views
from backend.spector.billing.google_places.policies import (
    DirectTransportAccessError,
    FieldMaskPolicyError,
)
from backend.spector.billing.google_places.quota_manager import QuotaManager
from backend.spector.billing.google_places.sku_resolver import GooglePlacesRequestSpec, SKUResolver
from backend.spector.business.discovery import CallableDiscoveryProvider, MultiSourceDiscoveryOrchestrator
from backend.spector.business.enrichment_engine import WebEnrichmentEngine
from backend.spector.business.entity_resolution import EntityCandidate
from backend.spector.digital.quick_scan import QuickScanner
from backend.spector.providers.google_places.provider import GooglePlacesProvider
from backend.spector.providers.google_places.transport import GooglePlacesTransport
from backend.spector.runtime import SpectorBIRuntime

_FAKE_SECRET = "AIzaSyTEST_SECRET_NEVER_LEAK_1234567890"


@pytest.fixture()
def isolated_s8_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("OROS_CFG__SPECTOR__ENABLED", "true")
    monkeypatch.setenv("OROS_CFG__SYSTEM__OFFLINE_MODE", "hybrid")
    bootstrap_mod.reset_application()
    spector_views._BI_RUNTIMES.clear()
    app = bootstrap_mod.create_application(
        db_path=tmp_path / "oros-s8-test.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        auto_start=True,
    )
    bootstrap_mod._APP_SINGLETON = app
    yield app
    spector_views._BI_RUNTIMES.clear()
    bootstrap_mod.reset_application()


def test_browser_use_collector_pinned_and_zero_llm_imports() -> None:
    pyproject = Path("pyproject.toml").read_text(encoding="utf-8")
    assert "browser-use==0.13.11" in pyproject

    src = Path("backend/spector/collectors/browser_use_collector.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    forbidden = {"openai", "anthropic", "litellm", "groq", "google.genai"}
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    for mod in forbidden:
        assert all(not imp.startswith(mod) for imp in imported), f"Forbidden cloud/LLM import: {mod}"


def test_zero_cost_preflight_blocks_direct_transport_wildcard_legacy_and_overage(tmp_path: Path) -> None:
    db = SQLiteDatabase(tmp_path / "gp_s9.sqlite3")
    MigrationRunner(db, list(ALL_MIGRATIONS)).apply_pending()
    qm = QuotaManager(db)

    # 1. Direct transport bypass forbidden
    transport = GooglePlacesTransport()
    with pytest.raises(DirectTransportAccessError):
        transport.send(
            GooglePlacesRequestSpec(endpoint="places:searchText", field_mask=["places.id"]),
            api_key=_FAKE_SECRET,
            field_mask_header="places.id",
        )

    # 2. Wildcard & legacy API forbidden
    resolver = SKUResolver()
    with pytest.raises(FieldMaskPolicyError):
        resolver.resolve(GooglePlacesRequestSpec(endpoint="places:searchText", field_mask=["*"]))
    with pytest.raises(FieldMaskPolicyError):
        resolver.resolve(GooglePlacesRequestSpec(endpoint="maps/api/place/textsearch/json", field_mask=["places.id"]))

    # 3. Licensing not authorized blocks real call
    calls = {"sent": 0}

    def _counting_http(req: httpx.Request) -> httpx.Response:
        calls["sent"] += 1
        return httpx.Response(200, json={"places": []})

    provider = GooglePlacesProvider(
        config=GooglePlacesConfig(enabled=True, licensing_authorized=False),
        quota_manager=qm,
        api_key_provider=lambda: _FAKE_SECRET,
        transport=GooglePlacesTransport(http_client=httpx.Client(transport=httpx.MockTransport(_counting_http))),
    )
    res = provider.search_text("clinicas em Catalao")
    assert res["used_google_places"] is False
    assert res["blocked_reason"] == "google_places_disabled_or_unlicensed"
    assert calls["sent"] == 0

    # 4. Concurrent atomic reservations never exceed limit & PT month rollover resets period
    t_nov = datetime(2026, 11, 30, 20, 0, tzinfo=timezone.utc)
    t_dec = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)  # >= 08:00 UTC is Dec 1 in PT
    results = []
    lock = threading.Lock()

    def _worker() -> None:
        r = qm.reserve_atomic(
            billing_account_ref="acct-conc",
            sku_key="text_search_enterprise",
            endpoint="places:searchText",
            now=t_nov,
            bypass_rate_limit=True,
        )
        with lock:
            results.append(r)

    threads = [threading.Thread(target=_worker) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert all(r.authorized for r in results)
    for r in results[:2]:
        qm.finalize(r)
    for r in results[2:]:
        qm.mark_uncertain(r, reason="timeout_test")

    snap_nov = qm.snapshot("acct-conc", now=t_nov)
    sku_nov = next(s for s in snap_nov["skus"] if s["key"] == "text_search_enterprise")
    assert sku_nov["consumed"] == 2
    assert sku_nov["uncertain"] == 4

    snap_dec = qm.snapshot("acct-conc", now=t_dec)
    sku_dec = next(s for s in snap_dec["skus"] if s["key"] == "text_search_enterprise")
    assert sku_dec["committed"] == 0


def test_credential_never_leaks_and_pricing_config_api_validates(isolated_s8_app) -> None:
    client = Client(HTTP_HOST="127.0.0.1:8000", REMOTE_ADDR="127.0.0.1")

    # Reject paid overage
    bad_gp = client.post(
        "/api/spector/google-places/config",
        data=json.dumps({"allow_paid_overage": True}),
        content_type="application/json",
    )
    assert bad_gp.status_code == 400

    # Save credential via native store (never echo secret)
    ok_gp = client.post(
        "/api/spector/google-places/config",
        data=json.dumps({"enabled": True, "licensing_authorized": False, "api_key": _FAKE_SECRET}),
        content_type="application/json",
    )
    assert ok_gp.status_code == 200
    assert ok_gp.json()["credential_configured"] is True
    assert _FAKE_SECRET not in ok_gp.content.decode("utf-8")

    # Reject invalid pricing (margin + tax >= 1 and hourly_cost <= 0)
    bad_p1 = client.post(
        "/api/spector/config",
        data=json.dumps({"pricing": {"hourly_cost_brl": -10}}),
        content_type="application/json",
    )
    assert bad_p1.status_code == 400
    bad_p2 = client.post(
        "/api/spector/config",
        data=json.dumps({"pricing": {"hourly_cost_brl": 120, "target_margin_rate": 0.7, "proportional_tax_rate": 0.3}}),
        content_type="application/json",
    )
    assert bad_p2.status_code == 400

    # Valid pricing saves & returns configured + browser_use + 12 catalog services
    ok_cfg = client.post(
        "/api/spector/config",
        data=json.dumps({"pricing": {"hourly_cost_brl": 120.0, "target_margin_rate": 0.30, "proportional_tax_rate": 0.10}}),
        content_type="application/json",
    )
    assert ok_cfg.status_code == 200
    cfg_payload = ok_cfg.json()["config"]
    assert cfg_payload["pricing"]["configured"] is True
    assert cfg_payload["browser_use"]["version"] == "0.13.11"
    assert len(cfg_payload["service_catalog"]) == 12

    for endpoint in ("/api/spector/google-places/quota", "/api/spector/config", "/api/spector/overview"):
        resp = client.get(endpoint)
        assert resp.status_code == 200
        assert _FAKE_SECRET not in resp.content.decode("utf-8")


def test_bi_search_sse_reconnect_and_tos_sanitization(isolated_s8_app) -> None:
    http_client = httpx.Client(
        transport=httpx.MockTransport(
            lambda req: httpx.Response(200, text="<html><head><title>Clínica S8</title></head><body><h1>Clínica S8</h1></body></html>")
        )
    )
    rt = SpectorBIRuntime(
        discovery_orchestrator=MultiSourceDiscoveryOrchestrator(
            [
                CallableDiscoveryProvider(
                    "google_places",
                    lambda intent, limit, page: [
                        EntityCandidate(
                            id="s8_1",
                            source="google_places",
                            name="Clínica S8",
                            website="https://clinicas8.example",
                            city="Catalão",
                            state="GO",
                            category="dentistry",
                            extra={
                                "reviews": [
                                    {
                                        "source": "google_places",
                                        "rating": 1.0,
                                        "published_at": "2026-12-10",
                                        "text": "GOOGLE_RAW_MUST_NOT_APPEAR_IN_DETAIL demora no WhatsApp.",
                                    },
                                    {
                                        "source": "reclame_aqui",
                                        "rating": 1.0,
                                        "published_at": "2026-12-12",
                                        "text": "RECLAME_AQUI_ALLOWED falta de retorno no WhatsApp.",
                                    },
                                ]
                            },
                        )
                    ],
                )
            ]
        ),
        web_enricher=WebEnrichmentEngine(http_client=http_client),
        quick_scanner=QuickScanner(http_client=http_client, probe_robots_sitemap=False),
    )
    spector_views._BI_RUNTIMES[id(isolated_s8_app)] = rt

    client = Client(HTTP_HOST="127.0.0.1:8000", REMOTE_ADDR="127.0.0.1")
    started = client.post(
        "/api/spector/bi/search",
        data=json.dumps({"query": "dentistas", "city": "Catalão", "state": "GO", "objective": "automação", "max_candidates": 5, "run_async": False}),
        content_type="application/json",
    )
    assert started.status_code == 200
    body_text = started.content.decode("utf-8")
    assert "GOOGLE_RAW_MUST_NOT_APPEAR_IN_DETAIL" not in body_text
    assert _FAKE_SECRET not in body_text
    sid = started.json()["session"]["session_id"]
    assert started.json()["session"]["objective"] == "automação"

    detail = client.get(f"/api/spector/bi/search/{sid}")
    assert detail.status_code == 200
    assert "GOOGLE_RAW_MUST_NOT_APPEAR_IN_DETAIL" not in detail.content.decode("utf-8")
    assert "quota_summary" in detail.json()["session"]

    # SSE reconnection from after_seq skips earlier events cleanly
    stream_all = "".join(b.decode("utf-8") for b in client.get(f"/api/spector/bi/search/{sid}/stream?after_seq=0").streaming_content)
    assert "event: intelligence.updated" in stream_all
    assert "event: opportunity.updated" in stream_all
    assert "event: pricing.updated" in stream_all
    last_seq = detail.json()["session"]["last_seq"]
    stream_tail = "".join(
        b.decode("utf-8") for b in client.get(f"/api/spector/bi/search/{sid}/stream?after_seq={last_seq}").streaming_content
    )
    assert "event: search.started" not in stream_tail


def test_exclusive_billing_declaration_gate_and_placeholder_honesty(tmp_path: Path) -> None:
    db = SQLiteDatabase(tmp_path / "gp_excl.sqlite3")
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    qm = QuotaManager(db)
    calls = {"sent": 0}

    def _counting_http(req: httpx.Request) -> httpx.Response:
        calls["sent"] += 1
        return httpx.Response(200, json={"places": [{"id": "ChIJ_1", "displayName": {"text": "Clínica Ok"}}]})

    transport = GooglePlacesTransport(http_client=httpx.Client(transport=httpx.MockTransport(_counting_http)))

    # 1. licensing_authorized=True without exclusive_billing_declared blocks fail-closed
    cfg_blocked = GooglePlacesConfig(
        enabled=True,
        licensing_authorized=True,
        exclusive_billing_declared=False,
    )
    assert cfg_blocked.is_placeholder_billing_ref is True
    assert cfg_blocked.billing_account_status == "unverified_placeholder"
    assert cfg_blocked.licensing_status == "operator_authorized_unverified_legal"

    provider_blocked = GooglePlacesProvider(
        config=cfg_blocked,
        quota_manager=qm,
        api_key_provider=lambda: _FAKE_SECRET,
        transport=transport,
    )
    res_blocked = provider_blocked.search_text("clínicas odontológicas Catalão GO")
    assert res_blocked["used_google_places"] is False
    assert res_blocked["blocked_reason"] == "google_places_exclusive_billing_not_declared"
    assert calls["sent"] == 0

    # Direct gateway check also enforces exclusive_billing_declared fail-closed
    gw_req = provider_blocked.router.planner.plan_text_search("clínicas odontológicas Catalão GO", need="enterprise")
    gw_blocked = provider_blocked.gateway.execute(gw_req)
    assert gw_blocked.used_google_places is False
    assert gw_blocked.blocked_reason == "google_places_exclusive_billing_not_declared"
    assert calls["sent"] == 0

    # 2. Both declared with placeholder ref allows execution through ZeroCostGateway without claiming verified
    cfg_ok = GooglePlacesConfig(
        enabled=True,
        licensing_authorized=True,
        licensing_authorization_mode="operator_declared",
        exclusive_billing_declared=True,
    )
    assert cfg_ok.is_placeholder_billing_ref is True
    assert cfg_ok.billing_account_status == "operator_declared_exclusive"
    assert cfg_ok.billing.mode == "zero_cost"
    assert cfg_ok.billing.allow_paid_overage is False
    assert cfg_ok.billing.safety_margin_percent == 5

    provider_ok = GooglePlacesProvider(
        config=cfg_ok,
        quota_manager=qm,
        api_key_provider=lambda: _FAKE_SECRET,
        transport=transport,
    )
    res_ok = provider_ok.search_text("clínicas odontológicas Catalão GO")
    assert res_ok["used_google_places"] is True
    assert res_ok["sku_key"] == "text_search_enterprise"
    assert calls["sent"] == 1


def test_google_places_config_api_records_operator_declarations(isolated_s8_app) -> None:
    client = Client(HTTP_HOST="127.0.0.1:8000", REMOTE_ADDR="127.0.0.1")

    # Enable with explicit operator authorization + exclusive billing declaration
    resp = client.post(
        "/api/spector/google-places/config",
        data=json.dumps({
            "enabled": True,
            "licensing_authorized": True,
            "exclusive_billing_declared": True,
            "api_key": _FAKE_SECRET,
        }),
        content_type="application/json",
    )
    assert resp.status_code == 200
    assert _FAKE_SECRET not in resp.content.decode("utf-8")
    cfg = resp.json()["config"]
    assert cfg["licensing_authorized"] is True
    assert cfg["licensing_authorization_mode"] == "operator_declared"
    assert cfg["licensing_status"] == "operator_authorized_unverified_legal"
    assert cfg["licensing_authorized_by"]
    assert cfg["licensing_authorized_at"]
    assert cfg["exclusive_billing_declared"] is True
    assert cfg["exclusive_billing_declared_by"]
    assert cfg["exclusive_billing_declared_at"]
    assert cfg["billing_account_is_placeholder"] is True
    assert cfg["billing_account_verified"] is False
    assert cfg["billing_account_status"] == "operator_declared_exclusive"
    assert cfg["mode"] == "zero_cost"
    assert cfg["allow_paid_overage"] is False

    # Paid overage remains strictly rejected
    bad = client.post(
        "/api/spector/google-places/config",
        data=json.dumps({"allow_paid_overage": True}),
        content_type="application/json",
    )
    assert bad.status_code == 400

    # Revoking clears operator attribution metadata
    revoked = client.post(
        "/api/spector/google-places/config",
        data=json.dumps({"licensing_authorized": False, "exclusive_billing_declared": False}),
        content_type="application/json",
    )
    assert revoked.status_code == 200
    rcfg = revoked.json()["config"]
    assert rcfg["licensing_authorization_mode"] == "none"
    assert rcfg["licensing_authorized_at"] == ""
    assert rcfg["exclusive_billing_declared_at"] == ""
    assert rcfg["billing_account_status"] == "unverified_placeholder"


def test_http_403_records_sanitized_gcp_reason_and_falls_back(tmp_path: Path) -> None:
    db = SQLiteDatabase(tmp_path / "gp_403.sqlite3")
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    qm = QuotaManager(db)

    def _forbidden(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            403,
            json={
                "error": {
                    "code": 403,
                    "status": "PERMISSION_DENIED",
                    "message": f"Places API (New) has not been used for key {_FAKE_SECRET}.",
                    "details": [{"reason": "SERVICE_DISABLED"}],
                }
            },
        )

    cfg = GooglePlacesConfig(
        enabled=True,
        licensing_authorized=True,
        licensing_authorization_mode="operator_declared",
        exclusive_billing_declared=True,
    )
    provider = GooglePlacesProvider(
        config=cfg,
        quota_manager=qm,
        api_key_provider=lambda: _FAKE_SECRET,
        transport=GooglePlacesTransport(http_client=httpx.Client(transport=httpx.MockTransport(_forbidden))),
        fallback_fn=lambda q, lim: [],
    )
    res = provider.search_text("clínicas odontológicas Catalão GO")
    assert res["used_google_places"] is False
    assert res["used_fallback"] is True

    with db.transaction() as conn:
        row = conn.execute(
            "SELECT status, http_status, reason FROM google_places_usage_ledger ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
    assert row is not None
    assert row["status"] == "uncertain"
    assert row["http_status"] == 403
    assert "SERVICE_DISABLED" in row["reason"]
    assert _FAKE_SECRET not in row["reason"]
