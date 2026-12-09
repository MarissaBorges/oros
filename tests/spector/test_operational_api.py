import json
import os
from datetime import datetime, timezone
from pathlib import Path

import django
import httpx
import pytest
from django.test import Client

import backend.app.bootstrap as bootstrap_mod
from backend.spector import views as spector_views
from backend.spector.channels import WhatsAppWebBotAdapter
from backend.spector.discovery import StructuredSourceConnector

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")
django.setup()


@pytest.fixture()
def isolated_spector_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("OROS_CFG__SPECTOR__ENABLED", raising=False)
    monkeypatch.delenv("SPECTOR_WHATSAPP_BOT_URL", raising=False)
    bootstrap_mod.reset_application()
    app = bootstrap_mod.create_application(
        db_path=tmp_path / "oros-spector-test.sqlite3",
        log_dir=tmp_path / "logs",
        auto_start=True,
    )
    bootstrap_mod._APP_SINGLETON = app
    yield app
    bootstrap_mod.reset_application()


def test_spector_status_contract_unchanged(isolated_spector_app) -> None:
    res = Client().get("/api/spector/status")
    assert res.status_code == 200
    assert res.json() == {"module": "spector", "enabled": False}


def test_spector_overview_works_when_disabled_and_toggles(isolated_spector_app) -> None:
    client = Client(HTTP_HOST="localhost")
    ov = client.get("/api/spector/overview")
    assert ov.status_code == 200
    data = ov.json()
    assert data["module"] == "spector"
    assert data["enabled"] is False
    assert data["active"] is False
    assert data["timestamps"] == {
        "last_run_at": None,
        "last_search_at": None,
        "last_message_sent_at": None,
    }
    assert any(s["name"] == "web_search" for s in data["sources"])
    assert data["whatsapp"]["provider"] == "simulated"

    toggled = client.post(
        "/api/spector/toggle",
        data=json.dumps({"enabled": True}),
        content_type="application/json",
    )
    assert toggled.status_code == 200
    assert toggled.json()["enabled"] is True
    assert toggled.json()["overview"]["enabled"] is True

    sources_res = client.get("/api/spector/discovery/sources")
    assert sources_res.status_code == 200
    assert len(sources_res.json()["sources"]) >= 1


def test_spector_whatsapp_qr_and_bot_adapter(isolated_spector_app, monkeypatch: pytest.MonkeyPatch) -> None:
    client = Client(HTTP_HOST="localhost")

    # Simulated mode QR generation
    qr_res = client.post("/api/spector/whatsapp/qr")
    assert qr_res.status_code == 200
    qr_data = qr_res.json()
    assert qr_data["status"] == "qr_ready"
    assert qr_data["connected"] is False
    assert qr_data["provider"] == "simulated"
    assert qr_data["qr_code"].startswith("spector-sim://")

    st_res = client.get("/api/spector/whatsapp/status")
    assert st_res.status_code == 200
    assert st_res.json()["status"] == "qr_ready"

    disc_res = client.post("/api/spector/whatsapp/disconnect")
    assert disc_res.status_code == 200
    assert disc_res.json()["status"] == "disconnected"

    # Mocked WhatsAppWebBotAdapter HTTP bridge
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/session":
            return httpx.Response(200, json={"connected": True, "status": "connected", "phone": "+5511999990000"})
        if request.url.path == "/session/qr":
            return httpx.Response(
                200,
                json={"status": "qr_ready", "qr": "2@REAL_WA_QR_PAYLOAD", "qr_expires_at": "2026-12-08T15:00:00Z"},
            )
        if request.url.path == "/session/disconnect":
            return httpx.Response(200, json={"connected": False, "status": "disconnected"})
        return httpx.Response(404)

    mock_client = httpx.Client(transport=httpx.MockTransport(handler))
    bot_adapter = WhatsAppWebBotAdapter("http://127.0.0.1:3001", client=mock_client)
    isolated_spector_app.spector_channels.register_adapter(bot_adapter)

    bot_qr = client.post("/api/spector/whatsapp/qr")
    assert bot_qr.status_code == 200
    assert bot_qr.json()["provider"] == "whatsapp_web_bot"
    assert bot_qr.json()["qr_code"] == "2@REAL_WA_QR_PAYLOAD"

    bot_st = client.get("/api/spector/whatsapp/status")
    assert bot_st.status_code == 200
    assert bot_st.json()["connected"] is True
    assert bot_st.json()["phone_number"] == "+5511999990000"


def test_spector_manual_discovery_and_approved_outreach_send(
    isolated_spector_app, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = Client(HTTP_HOST="localhost")

    # Enable Spector
    assert client.post("/api/spector/toggle", data=json.dumps({"enabled": True}), content_type="application/json").status_code == 200

    # Register a deterministic structured discovery source
    isolated_spector_app.spector_discovery.register(
        StructuredSourceConnector(
            name="local_directory",
            search_fn=lambda query, limit: [
                {
                    "name": "Acme Automação Ltda",
                    "source_url": "https://acme-exemplo.com.br/contato",
                    "website": "https://acme-exemplo.com.br",
                    "city": "São Paulo",
                    "state": "SP",
                    "country": "BR",
                    "public_contact_name": "Carlos Silva",
                    "quality": 0.9,
                }
            ],
        )
    )

    run_res = client.post(
        "/api/spector/discovery/run",
        data=json.dumps(
            {
                "query": "automação industrial",
                "target_market": "Indústria",
                "target_region": "São Paulo",
                "sources": ["local_directory"],
                "max_queries": 2,
                "max_candidates": 5,
            }
        ),
        content_type="application/json",
    )
    assert run_res.status_code == 200
    run_payload = run_res.json()
    assert run_payload["ok"] is True
    assert len(run_payload["hits"]) == 1
    assert run_payload["hits"][0]["company_name"] == "Acme Automação Ltda"
    assert run_payload["last_search_at"] is not None

    company_id = run_payload["hits"][0]["company_id"]
    campaign_id = run_payload["campaign_id"]

    # Fix UTC time inside allowed contact hours (08..20 UTC) for deterministic policy check
    fixed_now = datetime(2026, 12, 8, 14, 0, 0, tzinfo=timezone.utc)
    monkeypatch.setattr("backend.spector.approvals.utc_now", lambda: fixed_now)
    monkeypatch.setattr("backend.spector.channels.utc_now", lambda: fixed_now)
    monkeypatch.setattr("backend.spector.policies.utc_now", lambda: fixed_now)
    monkeypatch.setattr(spector_views, "utc_now", lambda: fixed_now)

    send_res = client.post(
        "/api/spector/outreach/send",
        data=json.dumps(
            {
                "campaign_id": campaign_id,
                "company_id": company_id,
                "contact_name": "Carlos Silva",
                "recipient": "+5511988887777",
                "content": "Olá Carlos, notei oportunidades de automação na Acme.",
                "channel": "whatsapp",
                "approved_by": "Senhor",
            }
        ),
        content_type="application/json",
    )
    assert send_res.status_code == 201
    send_data = send_res.json()
    assert send_data["ok"] is True
    assert send_data["outbox"]["status"] == "sent"
    assert send_data["last_message_sent_at"] is not None

    # Verify overview reflects timestamps, counts and opportunity
    ov = client.get("/api/spector/overview").json()
    assert ov["timestamps"]["last_search_at"] is not None
    assert ov["timestamps"]["last_message_sent_at"] is not None
    assert ov["timestamps"]["last_run_at"] is not None
    assert ov["counts"]["messages_sent"] == 1
    assert ov["counts"]["companies_total"] >= 1
    assert any(o["company_id"] == company_id for o in ov["recent_opportunities"])


def test_spector_operational_endpoints_reject_non_loopback_and_enforce_rbac_when_tokens_exist(
    isolated_spector_app,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from django.conf import settings

    remote = Client(HTTP_HOST="localhost", REMOTE_ADDR="192.168.1.99")
    assert remote.get("/api/spector/overview").status_code == 403

    monkeypatch.setenv("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost,100.124.55.102")
    monkeypatch.setattr(settings, "ALLOWED_HOSTS", ["127.0.0.1", "localhost", "100.124.55.102"])
    tailscale_ok = Client(HTTP_HOST="100.124.55.102", REMOTE_ADDR="100.124.55.10")
    assert tailscale_ok.get("/api/spector/overview").status_code == 200
    lan_on_ts_host = Client(HTTP_HOST="100.124.55.102", REMOTE_ADDR="192.168.1.99")
    assert lan_on_ts_host.get("/api/spector/overview").status_code == 403

    local = Client(HTTP_HOST="localhost")
    isolated_spector_app.context.config_manager.update({"spector": {"enabled": True}})
    isolated_spector_app.spector_security.issue_token(label="ops", role="admin", created_by="pytest")
    assert local.get("/api/spector/overview").status_code == 401
