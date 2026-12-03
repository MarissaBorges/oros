import json

import httpx
import pytest

from backend.config.config_manager import ConfigManager
from backend.contracts.models import ModelMessage, ModelResponse
from backend.core.model_router import DefaultModelRouter
from backend.infrastructure.models import InferenceRuntime, ModelProviderError, OpenAIModelProvider
from backend.infrastructure.models.consumption import ConsumptionManager
from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.spector.inference import SpectorInference


def config():
    cfg = ConfigManager(legacy_json_path=None)
    cfg.load()
    cfg.update({"spector": {"enabled": True, "default_provider": "openai", "openai_model": "gpt-test", "max_output_tokens": 64}})
    cfg.update({"models": {"cloud_prices_per_million": {"gpt-test": [1.0, 2.0, 0.5]}}})
    return cfg


def ledger(cfg, tmp_path):
    db = SQLiteDatabase(tmp_path / "usage.sqlite3")
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    return ConsumptionManager(cfg, db)


def message():
    return [ModelMessage(role="user", content="Olá")]


def test_responses_payload_structured_and_tools(tmp_path):
    seen = []
    schema = {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"], "additionalProperties": False}

    def handler(req):
        seen.append((req.url.path, json.loads(req.content)))
        return httpx.Response(200, json={"status": "completed", "model": "gpt-test", "output": [
            {"type": "message", "content": [{"type": "output_text", "text": '{"ok":true}'}]},
            {"type": "function_call", "call_id": "call_1", "name": "clock", "arguments": "{}"},
        ], "usage": {"input_tokens": 3, "output_tokens": 7}})

    cfg = config()
    with httpx.Client(transport=httpx.MockTransport(handler), base_url="https://api.openai.com") as client:
        cloud = OpenAIModelProvider(cfg, client=client)
        runtime = InferenceRuntime(cloud, DefaultModelRouter(cfg), providers={"openai": cloud}, consumption_manager=ledger(cfg, tmp_path))
        result, decision = SpectorInference(cfg, runtime).run("research", message(), response_schema=schema, tools=[{"type": "function", "function": {"name": "clock", "parameters": {"type": "object"}}}])
    assert decision.runtime_name == "openai"
    assert result.structured_output == {"ok": True}
    assert result.tool_calls == [{"id": "call_1", "type": "function", "function": {"name": "clock", "arguments": {}}}]
    assert result.usage.total_tokens == 10
    path, payload = seen[0]
    assert path == "/v1/responses"
    assert payload["store"] is False
    assert payload["max_output_tokens"] == 64
    assert payload["text"]["format"]["type"] == "json_schema"
    assert payload["tools"][0]["name"] == "clock"


def test_per_task_provider_switch_uses_same_spector_entrypoint(tmp_path):
    cfg = config()
    cfg.update({"spector": {"task_providers": {"discovery": "local"}}})
    class FakeProvider:
        def __init__(self, name): self.name = name
        def infer(self, req): return ModelResponse(request_id=req.request_id, provider=self.name, model_name=req.model_name or "local", profile=req.profile, content=self.name)
        def unload(self, model_name=None): return True
    local, cloud = FakeProvider("local"), FakeProvider("openai")
    runtime = InferenceRuntime(local, DefaultModelRouter(cfg), providers={"local": local, "openai": cloud}, consumption_manager=ledger(cfg, tmp_path))
    spector = SpectorInference(cfg, runtime)
    assert spector.run("discovery", message())[0].provider == "local"
    assert spector.run("research", message())[0].provider == "openai"


def test_disabled_module_and_missing_openai_provider_fail_closed():
    cfg = config()
    class LocalOnly:
        def infer(self, _): raise AssertionError("must not call local provider")
    local = LocalOnly()
    runtime = InferenceRuntime(local, DefaultModelRouter(cfg), providers={"local": local})
    with pytest.raises(ModelProviderError, match="unavailable"):
        SpectorInference(cfg, runtime).run("research", message())
    cfg.update({"spector": {"enabled": False}})
    with pytest.raises(RuntimeError, match="disabled"):
        SpectorInference(cfg, runtime).run("research", message())


@pytest.mark.parametrize("body", [
    {"status": "completed", "output": [{"type": "message", "content": [{"type": "output_text", "text": '{"ok":"wrong"}'}]}]},
    {"status": "incomplete", "output": []},
])
def test_invalid_or_incomplete_structured_response_fails(body):
    cfg = config()
    with httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(200, json=body)), base_url="https://api.openai.com") as client:
        provider = OpenAIModelProvider(cfg, client=client)
        schema = {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]}
        from backend.contracts.models import ModelRequest
        with pytest.raises(ModelProviderError):
            provider.infer(ModelRequest(messages=message(), response_schema=schema))


def test_timeout_is_provider_error():
    cfg = config()
    def timeout(_): raise httpx.ReadTimeout("timed out")
    with httpx.Client(transport=httpx.MockTransport(timeout), base_url="https://api.openai.com") as client:
        provider = OpenAIModelProvider(cfg, client=client)
        from backend.contracts.models import ModelRequest
        with pytest.raises(ModelProviderError, match="inference failed"):
            provider.infer(ModelRequest(messages=message()))
