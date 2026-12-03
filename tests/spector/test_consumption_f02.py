import pytest

from backend.config.config_manager import ConfigManager
from backend.contracts.models import ModelCatalogEntry, ModelMessage, ModelProfile, ModelRequest, ModelResponse, ModelUsage
from backend.core.model_router import DefaultModelRouter
from backend.infrastructure.models import CloudBudgetExceededError, InferenceRuntime, ModelProviderError
from backend.infrastructure.models.consumption import ConsumptionManager
from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.spector.inference import SpectorInference


def setup(tmp_path):
    cfg = ConfigManager(legacy_json_path=None)
    cfg.load()
    cfg.update({"models": {"cloud_monthly_budget_usd": 0.01, "cloud_prices_per_million": {"gpt-test": [1.0, 2.0, 0.5]}},
                "spector": {"enabled": True, "default_provider": "openai", "openai_model": "gpt-test", "max_output_tokens": 64}})
    db = SQLiteDatabase(tmp_path / "usage.sqlite3")
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    return cfg, db


def request():
    return ModelRequest(messages=[ModelMessage(role="user", content="hello")], model_name="gpt-test", max_tokens=64,
                        metadata={"module": "spector", "campaign_id": "camp-1", "task_id": "task-1", "agent_id": "agent-1"})


def test_persistent_cost_cached_tokens_and_attribution(tmp_path):
    cfg, db = setup(tmp_path)
    ledger = ConsumptionManager(cfg, db)
    req = request()
    ledger.reserve(req, "openai", "gpt-test")
    resp = ModelResponse(request_id=req.request_id, provider="openai", model_name="gpt-test", profile=req.profile,
                         content="ok", usage=ModelUsage(prompt_tokens=10, cached_input_tokens=4, completion_tokens=5))
    ledger.settle(resp)
    assert ConsumptionManager(cfg, SQLiteDatabase(db.db_path)).balance()["spent_usd"] == pytest.approx((6 + 4 * .5 + 5 * 2) / 1_000_000)
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM model_usage WHERE request_id=?", (req.request_id,)).fetchone()
    assert (row["input_tokens"], row["output_tokens"], row["cached_input_tokens"]) == (10, 5, 4)
    assert (row["model"], row["provider"], row["campaign_id"], row["task_id"], row["agent_id"]) == ("gpt-test", "openai", "camp-1", "task-1", "agent-1")
    cfg.update({"models": {"cloud_monthly_budget_usd": 0.00002}})
    with pytest.raises(CloudBudgetExceededError):
        ConsumptionManager(cfg, SQLiteDatabase(db.db_path)).reserve(request(), "openai", "gpt-test")


def test_budget_blocks_before_provider_and_survives_restart(tmp_path):
    cfg, db = setup(tmp_path)
    cfg.update({"models": {"cloud_monthly_budget_usd": 0.00001}})
    class NeverCall:
        def infer(self, _): raise AssertionError("provider called")
    provider = NeverCall()
    runtime = InferenceRuntime(provider, DefaultModelRouter(cfg), providers={"openai": provider},
                               consumption_manager=ConsumptionManager(cfg, db))
    with pytest.raises(CloudBudgetExceededError):
        SpectorInference(cfg, runtime).run("research", [ModelMessage(role="user", content="hello")])
    assert ConsumptionManager(cfg, SQLiteDatabase(db.db_path)).balance()["spent_usd"] == 0


def test_unknown_price_fails_closed(tmp_path):
    cfg, db = setup(tmp_path)
    cfg.update({"spector": {"openai_model": "unknown"}})
    with pytest.raises(ModelProviderError, match="price"):
        ConsumptionManager(cfg, db).reserve(ModelRequest(messages=[ModelMessage(role="user", content="hi")], max_tokens=10), "openai", "unknown")


def test_local_catalog_fallback_and_incompatible_models(tmp_path):
    cfg, db = setup(tmp_path)
    cfg.update({"spector": {"default_provider": "local"}, "models": {"catalog": [
        ModelCatalogEntry(model_name="heavy", runtime="local", profiles=[ModelProfile.KNOWLEDGE], estimated_vram_mb=4000).model_dump(),
        ModelCatalogEntry(model_name="light", runtime="local", profiles=[ModelProfile.GENERAL], estimated_vram_mb=1000).model_dump(),
    ]}})
    seen = []
    class FakeLocal:
        def infer(self, req):
            seen.append(req.model_name)
            return ModelResponse(request_id=req.request_id, provider="local", model_name=req.model_name, profile=req.profile, content="ok")
        def unload(self, _=None): return True
    local = FakeLocal()
    runtime = InferenceRuntime(local, DefaultModelRouter(cfg), providers={"local": local}, consumption_manager=ConsumptionManager(cfg, db))
    _, decision = SpectorInference(cfg, runtime).run("research", [ModelMessage(role="user", content="hi")])
    assert decision.model_name == "light" and decision.fallback_used
    assert seen == ["light"]
    cfg.update({"models": {"catalog": []}})
    with pytest.raises(ValueError, match="No configured local model"):
        SpectorInference(cfg, runtime).run("research", [ModelMessage(role="user", content="hi")])
    cfg.update({"models": {"catalog": [ModelCatalogEntry(model_name="plain", runtime="local", supports_tools=False).model_dump()]}})
    with pytest.raises(ValueError, match="supports requested capabilities"):
        SpectorInference(cfg, runtime).run("research", [ModelMessage(role="user", content="hi")], tools=[{"type": "function"}])
    assert seen == ["light"]


def test_local_provider_failure_tries_another_compatible_model(tmp_path):
    cfg, db = setup(tmp_path)
    cfg.update({"spector": {"default_provider": "local"}, "models": {"catalog": [
        ModelCatalogEntry(model_name="first", runtime="local", estimated_vram_mb=1000, quality_score=.9).model_dump(),
        ModelCatalogEntry(model_name="second", runtime="local", estimated_vram_mb=1000, quality_score=.8).model_dump(),
    ]}})
    calls = []
    class FailFirst:
        def infer(self, req):
            calls.append(req.model_name)
            if req.model_name == "first":
                raise ModelProviderError("model unavailable")
            return ModelResponse(request_id=req.request_id, provider="local", model_name=req.model_name, profile=req.profile, content="ok")
        def unload(self, _=None): return True
    local = FailFirst()
    runtime = InferenceRuntime(local, DefaultModelRouter(cfg), providers={"local": local}, consumption_manager=ConsumptionManager(cfg, db))
    result, decision = SpectorInference(cfg, runtime).run("discovery", [ModelMessage(role="user", content="hi")])
    assert calls == ["first", "second"]
    assert result.model_name == "second" and decision.fallback_used
