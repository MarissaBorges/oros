import os
import re
from pathlib import Path

import django
from django.test import Client

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")
django.setup()

ROOT = Path(__file__).resolve().parent.parent.parent


def test_official_frontend_v2_index_and_assets_served() -> None:
    assert not (ROOT / "frontend-v2-test").exists()
    assert not (ROOT / "frontend" / "vault_server.py").exists()

    client = Client()
    index = client.get("/")
    assert index.status_code == 200
    assert "csrftoken" in index.cookies

    html = index.content.decode("utf-8")
    assert "window.__OROS_USER_PREFS__" in html
    assert 'href="css/tokens.css"' in html
    assert 'href="css/automations.css"' in html
    assert 'src="js/main.js"' in html
    for route in (
        "dashboard",
        "immersion",
        "projects",
        "knowledge",
        "research",
        "focus",
        "tasks",
        "activity",
        "memory",
        "command",
        "automations",
        "chat",
        "system",
        "config",
    ):
        assert f'data-route="{route}"' in html
    assert 'data-route="logs"' not in html
    assert 'data-route="pulse"' not in html
    assert html.index('data-route="chat"') < html.index('data-route="activity"') < html.index('data-route="system"')

    js_assets = [
        "js/main.js",
        "js/store.js",
        "js/shell.js",
        "js/view-content-fx.js",
        "js/api-client.js",
        "js/realtime-voice.js",
        "js/vault-client.js",
        "js/views/automations.js",
        "js/views/activity.js",
        "js/views/dashboard.js",
        "js/views/knowledge.js",
        "js/views/chat.js",
        "js/automations/contract.js",
        "js/automations/qr-encoder.js",
        "js/automations/registry.js",
        "js/automations/plugins/spector.js",
        "js/automations/plugins/builtin-oros.js",
    ]
    for asset in js_assets:
        res = client.get(f"/{asset}")
        assert res.status_code == 200, f"Asset failed: {asset}"
        assert "javascript" in res["Content-Type"], f"Wrong MIME for {asset}: {res['Content-Type']}"

    for css_asset in ("css/tokens.css", "css/shell.css", "css/modules.css", "css/automations.css", "css/kinetic.css"):
        res = client.get(f"/{css_asset}")
        assert res.status_code == 200, f"CSS failed: {css_asset}"
        assert "text/css" in res["Content-Type"], f"Wrong MIME for {css_asset}: {res['Content-Type']}"


def test_automations_css_has_zero_hardcoded_hex_colors() -> None:
    css = (ROOT / "frontend" / "css" / "automations.css").read_text(encoding="utf-8")
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", css), "automations.css must use tokens only, no hex literals"


def test_spector_plugin_and_automation_contract_present() -> None:
    spector_js = (ROOT / "frontend" / "js" / "automations" / "plugins" / "spector.js").read_text(encoding="utf-8")
    for token in (
        "renderPanel",
        "getStatus",
        "onThemeChange",
        "onDelegate",
        "/api/spector/overview",
        "/api/spector/toggle",
        "/api/spector/whatsapp/qr",
        "/api/spector/discovery/run",
        "/api/spector/outreach/send",
    ):
        assert token in spector_js, f"Missing {token} in spector.js"

    contract_js = (ROOT / "frontend" / "js" / "automations" / "contract.js").read_text(encoding="utf-8")
    assert "validateAutomationPlugin" in contract_js
    assert "createThemeBridge" in contract_js
    assert "MutationObserver" in contract_js
