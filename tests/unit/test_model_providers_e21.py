"""Offline contract and provider-swappability tests for OROS-F21 (E2-01, E2-17)."""

from __future__ import annotations

import json

import httpx
import pytest

from backend.config.config_manager import ConfigManager
from backend.contracts.models import ModelMessage, ModelRequest
from backend.core.model_router import DefaultModelRouter
from backend.infrastructure.models import (
    CloudBudgetExceededError,
    InferenceRuntime,
    LlamaCppModelProvider,
    LocalModelProvider,
    ModelProviderError,
    OpenAIModelProvider,
    create_model_provider,
)
from backend.infrastructure.models.consumption import ConsumptionManager
from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS


def _cfg(provider: str = "local") -> ConfigManager:
    mgr = ConfigManager(legacy_json_path=None)
    mgr.load()
    mgr.update({"models": {"default_provider": provider}})
    return mgr


def _req(prompt: str = "Olá O.R.O.S.") -> ModelRequest:
    return ModelRequest(
        messages=[ModelMessage(role="user", content=prompt)],
        max_tokens=64,
        temperature=0.0,
    )


def test_local_provider_structured_tools_health_and_unload() -> None:
    seen_paths: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen_paths.append(req.url.path)
        if req.url.path == "/api/ps":
            return httpx.Response(200, json={"models": [{"name": "qwen2.5:3b"}]})
        if req.url.path == "/api/generate":
            payload = json.loads(req.content)
            assert payload["keep_alive"] == 0
            return httpx.Response(200, json={"done": True})
        if req.url.path == "/api/chat":
            payload = json.loads(req.content)
            if "format" in payload:
                return httpx.Response(
                    200,
                    json={
                        "model": payload["model"],
                        "message": {"content": '{"status":"ok"}'},
                        "prompt_eval_count": 10,
                        "eval_count": 5,
                        "eval_duration": 250_000_000,
                    },
                )
            if "tools" in payload:
                return httpx.Response(
                    200,
                    json={
                        "model": payload["model"],
                        "message": {
                            "content": "",
                            "tool_calls": [{"function": {"name": "clock", "arguments": {}}}],
                        },
                        "prompt_eval_count": 12,
                        "eval_count": 4,
                        "eval_duration": 200_000_000,
                    },
                )
        return httpx.Response(404)

    cfg = _cfg("local")
    with httpx.Client(transport=httpx.MockTransport(handler), base_url="http://localhost") as client:
        provider = LocalModelProvider(cfg, client=client)
        health = provider.health_check()
        assert health.healthy is True
        assert health.loaded_models == ["qwen2.5:3b"]

        structured = provider.generate_structured(
            _req("Retorne status ok"),
            {"type": "object", "properties": {"status": {"type": "string"}}, "required": ["status"]},
        )
        assert structured.structured_output == {"status": "ok"}
        assert structured.usage.tokens_per_second == 20.0

        tools_resp = provider.generate_with_tools(
            _req("Verifique a hora"),
            [{"type": "function", "function": {"name": "clock", "parameters": {"type": "object"}}}],
        )
        assert tools_resp.tool_calls[0]["function"]["name"] == "clock"
        assert provider.unload("qwen2.5:3b") is True
        assert seen_paths == ["/api/ps", "/api/chat", "/api/chat", "/api/generate"]


def test_llama_cpp_provider_inference_tools_structured_health_and_unload() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/health":
            return httpx.Response(200, json={"status": "ok"})
        if req.url.path == "/v1/models":
            return httpx.Response(200, json={"data": [{"id": "qwen2.5-3b-q4_k_m.gguf"}]})
        if req.url.path == "/props":
            return httpx.Response(200, json={"default_generation_settings": {"n_ctx": 4096}})
        if req.url.path == "/v1/chat/completions":
            payload = json.loads(req.content)
            if "response_format" in payload:
                return httpx.Response(
                    200,
                    json={
                        "model": payload["model"],
                        "choices": [{"message": {"content": '{"ok":true}'}, "finish_reason": "stop"}],
                        "usage": {"prompt_tokens": 14, "completion_tokens": 6},
                        "timings": {"predicted_per_second": 38.5},
                    },
                )
            if "tools" in payload:
                return httpx.Response(
                    200,
                    json={
                        "model": payload["model"],
                        "choices": [
                            {
                                "message": {
                                    "content": None,
                                    "tool_calls": [
                                        {
                                            "id": "call_1",
                                            "type": "function",
                                            "function": {
                                                "name": "disk_check",
                                                "arguments": '{"path": "/home/borges/dev"}',
                                            },
                                        }
                                    ],
                                },
                                "finish_reason": "tool_calls",
                            }
                        ],
                        "usage": {"prompt_tokens": 20, "completion_tokens": 8},
                    },
                )
            return httpx.Response(
                200,
                json={
                    "model": payload["model"],
                    "choices": [{"message": {"content": "Pronto, senhor."}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 9, "completion_tokens": 4},
                    "timings": {"predicted_per_second": 42.0},
                },
            )
        return httpx.Response(404)

    cfg = _cfg("llama_cpp")
    with httpx.Client(transport=httpx.MockTransport(handler), base_url="http://localhost") as client:
        provider = LlamaCppModelProvider(cfg, client=client)
        health = provider.health_check()
        assert health.healthy is True
        assert health.provider == "llama_cpp"
        assert health.loaded_models == ["qwen2.5-3b-q4_k_m.gguf"]

        caps = provider.capabilities("qwen2.5:3b")
        assert caps.provider == "llama_cpp"
        assert caps.max_context_tokens == 4096

        chat = provider.infer(_req())
        assert chat.content == "Pronto, senhor."
        assert chat.usage.tokens_per_second == 42.0

        structured = provider.generate_structured(
            _req("JSON"),
            {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]},
        )
        assert structured.structured_output == {"ok": True}

        tool_resp = provider.generate_with_tools(
            _req("Check disk"),
            [{"type": "function", "function": {"name": "disk_check", "parameters": {"type": "object"}}}],
        )
        assert tool_resp.tool_calls[0]["function"]["arguments"] == {"path": "/home/borges/dev"}
        assert provider.unload() is False
        assert provider.metrics().successful_requests == 3

    with httpx.Client(
        transport=httpx.MockTransport(lambda _: httpx.Response(503, json={"status": "loading"})),
        base_url="http://localhost",
    ) as loading_client:
        loading = LlamaCppModelProvider(cfg, client=loading_client, on_unload=lambda _: True)
        assert loading.health_check().healthy is False
        assert loading.unload("qwen2.5:3b") is True


def test_openai_stub_disabled_budget_cap_and_swappability_e2_17(tmp_path) -> None:
    cfg = _cfg("openai")
    cfg.update({"models": {"default_model": "gpt-4o-mini", "profiles": {"general": "gpt-4o-mini"}}})
    stub = OpenAIModelProvider(cfg)
    assert stub.health_check().healthy is False
    with pytest.raises(ModelProviderError, match="requires an API key"):
        stub.infer(_req())

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/v1/models":
            return httpx.Response(200, json={"data": []})
        return httpx.Response(
            200,
            json={
                "model": "gpt-4o-mini",
                "status": "completed",
                "output": [{"type": "message", "content": [{"type": "output_text", "text": "Resposta cloud simulada."}]}],
                "usage": {"input_tokens": 10, "output_tokens": 5, "estimated_cost_usd": 6.0},
            },
        )

    with httpx.Client(transport=httpx.MockTransport(handler), base_url="https://api.openai.com") as client:
        cloud = OpenAIModelProvider(cfg, client=client)
        db = SQLiteDatabase(tmp_path / "usage.sqlite3")
        MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
        runtime = InferenceRuntime(cloud, DefaultModelRouter(cfg), providers={"openai": cloud}, consumption_manager=ConsumptionManager(cfg, db))
        resp, _ = runtime.infer(_req())
        assert resp.provider == "openai"
        assert cloud.budget_status().spent_usd == 6.0
        assert cloud.budget_status().blocked is False

        # Second call pushes spend to 12.0 >= 10.0 budget cap, blocking subsequent calls.
        runtime.infer(_req())
        assert cloud.budget_status().blocked is True
        with pytest.raises(CloudBudgetExceededError):
            runtime.infer(_req())


def test_provider_factory_switches_without_core_changes() -> None:
    assert isinstance(create_model_provider(_cfg("local")), LocalModelProvider)
    assert isinstance(create_model_provider(_cfg("llama_cpp")), LlamaCppModelProvider)
    assert isinstance(create_model_provider(_cfg("openai")), OpenAIModelProvider)
    with pytest.raises(ModelProviderError):
        create_model_provider(_cfg("unknown"))
