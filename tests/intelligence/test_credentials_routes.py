"""Provider and credential paths dispatch both supported HTTP methods."""

import json
import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")

import django
django.setup()

from django.test import Client

from backend.intelligence.credentials import api as credentials_api
from backend.infrastructure.persistence.database import SQLiteDatabase
from backend.infrastructure.persistence.migrations.v019_credentials import MIGRATION_V019


def test_provider_registration_route_repairs_missing_tables(tmp_path, monkeypatch):
    monkeypatch.setattr(credentials_api, "_DB_PATH", tmp_path / "oros.sqlite3")
    monkeypatch.setenv("OROS_MASTER_KEY", "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA")
    client = Client()

    initial = client.get("/api/intelligence/providers")
    assert initial.status_code == 200
    assert initial.json()["providers"] == []
    catalog = client.get("/api/intelligence/providers/catalog")
    assert "openai" in {p["provider_id"] for p in catalog.json()["providers"]}
    assert all(not p["added"] for p in catalog.json()["providers"])

    selected = client.post("/api/intelligence/providers", data=json.dumps({"provider_id": "openai"}), content_type="application/json")
    assert selected.status_code == 200
    selected_list = client.get("/api/intelligence/providers").json()["providers"]
    assert [p["provider_id"] for p in selected_list] == ["openai"]
    assert selected_list[0]["endpoint"] is None

    registered = client.post(
        "/api/intelligence/providers",
        data=json.dumps({"provider_id": "test-provider", "name": "Teste", "type": "cloud"}),
        content_type="application/json",
    )
    assert registered.status_code == 200
    assert registered.json()["provider_id"] == "test-provider"

    listing = client.get("/api/intelligence/providers")
    assert "test-provider" in {provider["provider_id"] for provider in listing.json()["providers"]}
    edited = client.patch(
        "/api/intelligence/providers/test-provider",
        data=json.dumps({"name": "Teste editado", "endpoint": "https://example.com/v1", "priority": 12, "status": "disabled"}),
        content_type="application/json",
    )
    assert edited.status_code == 200
    updated = next(p for p in client.get("/api/intelligence/providers").json()["providers"] if p["provider_id"] == "test-provider")
    assert (updated["name"], updated["endpoint"], updated["priority"], updated["status"]) == (
        "Teste editado", "https://example.com/v1", 12, "disabled",
    )
    credentials = client.get("/api/intelligence/providers/test-provider/credentials")
    assert credentials.status_code == 200
    assert credentials.json()["credentials"] == []
    saved = client.post(
        "/api/intelligence/providers/test-provider/credentials",
        data=json.dumps({"key": "test-secret-key"}),
        content_type="application/json",
    )
    assert saved.status_code == 200
    assert saved.json()["credential_id"]
    provider = next(p for p in client.get("/api/intelligence/providers").json()["providers"] if p["provider_id"] == "test-provider")
    assert provider["credentials"][0]["masked_key"] != "test-secret-key"

    calls = []
    monkeypatch.setattr("litellm.completion", lambda **kwargs: calls.append(kwargs) or object())
    checked = client.post(
        f"/api/intelligence/credentials/{saved.json()['credential_id']}/validate",
        data=json.dumps({"model": "test-model", "auth_state": "invalid"}),
        content_type="application/json",
    )
    assert checked.status_code == 200
    assert checked.json()["auth_state"] == "valid"
    assert calls[0]["model"] == "test-provider/test-model"
    assert calls[0]["api_key"] == "test-secret-key"


def test_previous_provider_with_credentials_remains_visible(tmp_path, monkeypatch):
    db_path = tmp_path / "previous.sqlite3"
    db = SQLiteDatabase(db_path)
    with db.transaction() as conn:
        MIGRATION_V019.apply(conn)
        conn.execute("INSERT INTO intelligence_providers VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                     ("openai", "OpenAI", "cloud", None, "available", 0, "2026-01-01", "2026-01-01"))
        conn.execute("INSERT INTO intelligence_credentials VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                     ("old-key", "openai", "encrypted", "****", 1, "pending", "2026-01-01", None))
    monkeypatch.setattr(credentials_api, "_DB_PATH", db_path)
    rows = Client().get("/api/intelligence/providers").json()["providers"]
    assert [row["provider_id"] for row in rows] == ["openai"]


def test_same_provider_can_be_added_twice_with_separate_keys(tmp_path, monkeypatch):
    monkeypatch.setattr(credentials_api, "_DB_PATH", tmp_path / "oros.sqlite3")
    monkeypatch.delenv("OROS_MASTER_KEY", raising=False)
    client = Client()
    first = client.post("/api/intelligence/providers", data='{"provider_id":"openai"}', content_type="application/json")
    second = client.post("/api/intelligence/providers", data='{"provider_id":"openai"}', content_type="application/json")
    assert first.json()["provider_id"] == "openai"
    assert second.json()["provider_id"] == "openai-2"
    catalog = client.get("/api/intelligence/providers/catalog").json()["providers"]
    assert next(p for p in catalog if p["provider_id"] == "openai")["added_count"] == 2
    providers = client.get("/api/intelligence/providers").json()["providers"]
    assert {p["litellm_provider"] for p in providers} == {"openai"}
    for provider_id, secret in (("openai", "first-secret"), ("openai-2", "second-secret")):
        response = client.post(f"/api/intelligence/providers/{provider_id}/credentials",
                               data=json.dumps({"key": secret}), content_type="application/json")
        assert response.status_code == 200, response.content
        if provider_id == "openai-2":
            second_credential_id = response.json()["credential_id"]
    key_path = (tmp_path / "oros.sqlite3").with_suffix(".master-key")
    assert key_path.exists()
    assert key_path.stat().st_mode & 0o077 == 0
    manager = credentials_api._manager(None)
    assert manager.active_key_for_provider("openai") == "first-secret"
    assert manager.active_key_for_provider("openai-2") == "second-secret"
    edited = client.patch("/api/intelligence/providers/openai-2",
                          data=json.dumps({"name": "Conta secundária", "endpoint": "https://example.com/v1"}),
                          content_type="application/json")
    assert edited.status_code == 200
    assert manager.get_provider("openai-2").name == "Conta secundária"
    assert manager.get_provider("openai").endpoint is None
    calls = []
    monkeypatch.setattr("litellm.completion", lambda **kwargs: calls.append(kwargs) or object())
    verified = client.post(f"/api/intelligence/credentials/{second_credential_id}/validate",
                           data=json.dumps({"model": "gpt-4o-mini"}), content_type="application/json")
    assert verified.status_code == 200
    assert calls[0]["model"] == "openai/gpt-4o-mini"
    assert calls[0]["api_key"] == "second-secret"
    assert calls[0]["api_base"] == "https://example.com/v1"
