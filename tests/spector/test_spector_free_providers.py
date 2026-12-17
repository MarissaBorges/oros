"""Tests for free-only cloud providers (Groq, Gemini, OpenRouter) in Intelligence and Spector."""

from __future__ import annotations

import json
import os
from types import SimpleNamespace

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")

import django

django.setup()

import litellm
import pytest
from django.test import Client

from backend.app.bootstrap import create_application
from backend.config.config_manager import ConfigManager
from backend.contracts.models import ModelMessage, ModelRequest
from backend.core.model_router import DefaultModelRouter
from backend.infrastructure.models import InferenceRuntime, ModelProviderError
from backend.infrastructure.models.consumption import ConsumptionManager
from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.infrastructure.persistence.repositories.configs import SQLiteConfigRepository
from backend.intelligence import api_views as intelligence_api
from backend.intelligence.credentials import api as credentials_api
from backend.intelligence.credentials.manager import CredentialManager
from backend.intelligence.gateway import litellm_client
from backend.intelligence.gateway.litellm_client import LiteLLMAdapter
from backend.intelligence.providers.catalog import is_free_cloud_model, normalize_litellm_model
from backend.spector.inference import SpectorInference


def test_normalize_litellm_model_handles_multi_segment_and_rejects_cross_provider():
    assert normalize_litellm_model("groq", "openai/gpt-oss-20b") == "groq/openai/gpt-oss-20b"
    assert normalize_litellm_model("groq", "groq/openai/gpt-oss-20b") == "groq/openai/gpt-oss-20b"
    assert normalize_litellm_model("openrouter", "openrouter/free") == "openrouter/openrouter/free"
    assert (
        normalize_litellm_model("openrouter", "nvidia/nemotron-3.5-super-vl:free")
        == "openrouter/nvidia/nemotron-3.5-super-vl:free"
    )
    assert (
        normalize_litellm_model("openrouter", "openrouter/nvidia/nemotron-3.5-super-vl:free")
        == "openrouter/nvidia/nemotron-3.5-super-vl:free"
    )
    assert normalize_litellm_model("gemini", "gemini-3.5-flash-lite") == "gemini/gemini-3.5-flash-lite"
    assert normalize_litellm_model("gemini", "gemini/gemini-3.5-flash-lite") == "gemini/gemini-3.5-flash-lite"
    with pytest.raises(ValueError):
        normalize_litellm_model("openai", "gemini/foo")


def test_is_free_cloud_model_accepts_only_verified_free_models():
    assert is_free_cloud_model("groq", "openai/gpt-oss-20b") is True
    assert is_free_cloud_model("groq-2", "qwen/qwen3.8-27b") is True
    assert is_free_cloud_model("gemini", "gemini-3.5-flash-lite") is True
    assert is_free_cloud_model("openrouter", "openrouter/free") is True
    assert is_free_cloud_model("openrouter", "openrouter/openrouter/free") is True
    assert is_free_cloud_model("openrouter", "nvidia/nemotron-3.5-super-vl:free") is True

    assert is_free_cloud_model("openrouter", "openrouter/auto") is False
    assert is_free_cloud_model("openai", "gpt-4o") is False
    assert is_free_cloud_model("gemini", "gemini-2.5-pro") is False
    assert is_free_cloud_model("gemini", "gemini-3.1-pro-preview") is False
    assert is_free_cloud_model("groq", "llama-3.1-8b-instant") is False


@pytest.mark.parametrize(
    ("provider_id", "explicit_model", "expected_litellm_model"),
    [
        ("groq", None, "groq/openai/gpt-oss-20b"),
        ("groq", "openai/gpt-oss-20b", "groq/openai/gpt-oss-20b"),
        ("gemini", None, "gemini/gemini-3.5-flash-lite"),
        ("openrouter", None, "openrouter/openrouter/free"),
        ("openrouter", "openrouter/free", "openrouter/openrouter/free"),
        ("openrouter", "nvidia/nemotron-3.5-super-vl:free", "openrouter/nvidia/nemotron-3.5-super-vl:free"),
    ],
)
def test_validate_credential_defaults_and_accepts_slash_models(
    tmp_path, monkeypatch, provider_id, explicit_model, expected_litellm_model
):
    monkeypatch.setattr(credentials_api, "_DB_PATH", tmp_path / "oros.sqlite3")
    monkeypatch.setenv("OROS_MASTER_KEY", "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA")
    client = Client()
    client.post("/api/intelligence/providers", data=json.dumps({"provider_id": provider_id}), content_type="application/json")
    saved = client.post(
        f"/api/intelligence/providers/{provider_id}/credentials",
        data=json.dumps({"key": f"secret-{provider_id}"}),
        content_type="application/json",
    ).json()

    calls = []
    monkeypatch.setattr("litellm.completion", lambda **kwargs: calls.append(kwargs) or object())
    payload = {"model": explicit_model} if explicit_model else {}
    resp = client.post(
        f"/api/intelligence/credentials/{saved['credential_id']}/validate",
        data=json.dumps(payload),
        content_type="application/json",
    )
    assert resp.status_code == 200, resp.content
    assert resp.json()["auth_state"] == "valid"
    assert calls[0]["model"] == expected_litellm_model


def test_litellm_adapter_rotates_active_keys_on_rate_limit(tmp_path, monkeypatch):
    monkeypatch.setenv("OROS_MASTER_KEY", "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA")
    db = SQLiteDatabase(tmp_path / "rotate.sqlite3")
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    mgr = CredentialManager(db)
    mgr.add_catalog_provider("groq")
    mgr.add_credential(provider_id="groq", key="key-one")
    mgr.add_credential(provider_id="groq", key="key-two")

    seen_keys = []

    def fake_completion(**kwargs):
        seen_keys.append(kwargs["api_key"])
        if kwargs["api_key"] == "key-one":
            raise litellm.RateLimitError(message="rate limited", llm_provider="groq", model="openai/gpt-oss-20b")
        return SimpleNamespace(
            model="openai/gpt-oss-20b",
            choices=[SimpleNamespace(message=SimpleNamespace(content="OK", tool_calls=[]))],
            usage=SimpleNamespace(prompt_tokens=4, completion_tokens=2, total_tokens=6),
        )

    monkeypatch.setattr(litellm_client.litellm, "completion", fake_completion)
    adapter = LiteLLMAdapter(credentials=mgr)
    req = ModelRequest(
        messages=[ModelMessage(role="user", content="ping")],
        model_name="openai/gpt-oss-20b",
        max_tokens=16,
        metadata={"api_provider": "groq"},
    )
    resp = adapter.infer(req)
    assert resp.content == "OK"
    assert seen_keys == ["key-one", "key-two"]


def test_spector_inference_free_providers_fallback_and_zero_cost(tmp_path, monkeypatch):
    monkeypatch.setenv("OROS_MASTER_KEY", "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA")
    app = create_application(db_path=tmp_path / "spector.sqlite3", legacy_json_path=None, auto_start=False)
    app.migration_runner.apply_pending()
    creds = app.context.credentials
    for pid in ("groq", "gemini", "openrouter"):
        creds.add_catalog_provider(pid)
        creds.add_credential(provider_id=pid, key=f"key-{pid}")

    cfg = app.context.config_manager
    cfg.update(
        {
            "spector": {
                "enabled": True,
                "default_provider": "groq",
                "free_models_only": True,
                "task_providers": {
                    "conversation_reply": "groq",
                    "research": "gemini",
                    "strategy": "openrouter",
                },
                "task_models": {
                    "conversation_reply": "qwen/qwen3.8-27b",
                    "research": "gemini-3.5-flash-lite",
                    "strategy": "openrouter/free",
                },
                "free_fallback_chain": [
                    "groq:openai/gpt-oss-20b",
                    "gemini:gemini-3.5-flash-lite",
                    "openrouter:openrouter/free",
                ],
            }
        }
    )

    attempted = []

    def fake_completion(**kwargs):
        attempted.append(kwargs["model"])
        if kwargs["model"] == "groq/qwen/qwen3.8-27b":
            raise litellm.ServiceUnavailableError(message="busy", llm_provider="groq", model="qwen/qwen3.8-27b")
        return SimpleNamespace(
            model="upstream-resolved-id",
            choices=[SimpleNamespace(message=SimpleNamespace(content="Resposta gratuita", tool_calls=[]))],
            usage=SimpleNamespace(prompt_tokens=100, completion_tokens=50, total_tokens=150),
        )

    monkeypatch.setattr(litellm_client.litellm, "completion", fake_completion)
    spector = app.spector_conversations.inference

    # 1. Blocks paid model when free_models_only=True
    cfg.update({"spector": {"task_models": {"qualification": "openrouter/auto"}, "task_providers": {"qualification": "openrouter"}}})
    with pytest.raises(ModelProviderError, match="gratuito"):
        spector.run("qualification", [ModelMessage(role="user", content="oi")])

    # 2. Falls back across free chain on provider failure and preserves reserved model for $0.00 settle
    resp, decision = spector.run("conversation_reply", [ModelMessage(role="user", content="oi")])
    assert resp.content == "Resposta gratuita"
    assert decision.provider_name == "groq"
    assert decision.model_name == "openai/gpt-oss-20b"
    assert attempted == ["groq/qwen/qwen3.8-27b", "groq/openai/gpt-oss-20b"]

    # 3. Routes gemini and openrouter and records $0.00 cost in ConsumptionManager
    r_gem, d_gem = spector.run("research", [ModelMessage(role="user", content="oi")])
    r_or, d_or = spector.run("strategy", [ModelMessage(role="user", content="oi")])
    assert (d_gem.provider_name, d_gem.model_name) == ("gemini", "gemini-3.5-flash-lite")
    assert (d_or.provider_name, r_or.model_name) == ("openrouter", "openrouter/free")
    assert ConsumptionManager(cfg, app.db).balance()["spent_usd"] == 0.0


def test_intelligence_models_endpoint_reads_sqlite_overrides(tmp_path, monkeypatch):
    db_path = tmp_path / "models.sqlite3"
    db = SQLiteDatabase(db_path)
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    SQLiteConfigRepository(db).set_override(
        "intelligence.routing_groups",
        {
            "oros-primary": ["groq:qwen/qwen3.8-27b", "openrouter:openrouter/free"],
            "oros-fast": ["groq:openai/gpt-oss-20b"],
            "oros-reasoning": ["groq:openai/gpt-oss-120b"],
            "oros-backup": ["gemini:gemini-3.5-flash-lite"],
            "oros-local": ["qwen2.5:3b"],
        },
        updated_by="test",
    )
    monkeypatch.setattr(intelligence_api, "_DB_PATH", db_path)
    resp = Client().get("/api/intelligence/models")
    assert resp.status_code == 200
    groups = resp.json()["routing_groups"]
    assert groups["oros-primary"] == ["groq:qwen/qwen3.8-27b", "openrouter:openrouter/free"]
    assert groups["oros-fast"] == ["groq:openai/gpt-oss-20b"]


def test_spector_companies_lookup_resolves_favorite_ids(tmp_path, monkeypatch):
    from backend.spector import views as spector_views
    from backend.spector.models import Company

    db_path = tmp_path / "spector_lookup.sqlite3"
    app = create_application(db_path=db_path, legacy_json_path=None, auto_start=True, recover_on_start=False)
    try:
        monkeypatch.setattr(spector_views, "get_application", lambda: app)
        repo = app.spector_repository
        saved = []
        for idx in range(30):
            c = Company(
                legal_name=f"Empresa Teste {idx} LTDA",
                trade_name=f"Empresa {idx}",
                city="Catalão",
                state="GO",
                maps_url=f"https://maps.example.org/{idx}",
            )
            repo.save(c)
            saved.append(c)

        client = Client(HTTP_HOST="localhost")
        resp = client.post(
            "/api/spector/companies/lookup",
            data=json.dumps({
                "ids": [
                    saved[0].id,
                    "https://maps.example.org/5",
                    "Empresa 12",
                    "inexistente",
                ]
            }),
            content_type="application/json",
        )
        assert resp.status_code == 200, resp.content
        body = resp.json()
        assert body["ok"] is True
        found_ids = {item["company_id"] for item in body["companies"]}
        assert found_ids == {saved[0].id, saved[5].id, saved[12].id}
    finally:
        app.stop()
