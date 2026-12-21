from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from backend import orchestrator
from backend.app.bootstrap import create_application
from backend.cognition.tool_use import ToolDefinition
from backend.contracts.models import ModelResponse, ModelUsage, RoutingDecision
from backend.contracts.policies import PermissionLevel
from backend.infrastructure.models.provider import ModelProviderError


def test_post_tool_fallback_preserves_observations_without_reexecution(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        auto_start=False,
        recover_on_start=False,
    )
    app.start()
    try:
        exec_count = 0

        def _fake_tool(_args: dict[str, Any]) -> dict[str, Any]:
            nonlocal exec_count
            exec_count += 1
            return {"ok": True, "ping": "pong"}

        app.tool_registry.register(
            ToolDefinition(
                name="val01_ping",
                description="Ping test tool",
                parameters={"type": "object", "properties": {}, "additionalProperties": False},
                domain="diagnostics",
                permission=PermissionLevel.P0,
                specialist="diagnostics",
                handler=_fake_tool,
            )
        )

        infer_calls = 0

        def _fake_infer(req):
            nonlocal infer_calls
            infer_calls += 1
            if infer_calls == 1:
                return (
                    ModelResponse(
                        request_id=req.request_id,
                        provider="openai",
                        model_name="qwen/qwen3.8-27b",
                        profile=req.profile,
                        content="",
                        tool_calls=[{"id": "call_val01_1", "type": "function", "function": {"name": "val01_ping", "arguments": "{}"}}],
                        usage=ModelUsage(prompt_tokens=10, completion_tokens=5, total_tokens=15),
                    ),
                    RoutingDecision(
                        runtime_name="openai",
                        provider_name="groq",
                        model_name="qwen/qwen3.8-27b",
                        selected_profile=req.profile,
                        reason="test",
                    ),
                )
            raise ModelProviderError("Simulated post-tool turn-2 failure")

        fallback_prompts: list[str] = []

        def _fake_ask_ollama(prompt: str, **_kw):
            fallback_prompts.append(prompt)
            return "Ping concluído com sucesso.", None, "qwen3:4b-instruct"

        monkeypatch.setattr(app.inference_runtime, "infer", _fake_infer)
        legacy_ce = orchestrator._LegacyContextEngine(app.prompt_registry.current, max_context_chars=1200)
        cog_eng = type(app.cognitive_engine)(app.inference_runtime, legacy_ce, app.tool_registry)
        monkeypatch.setattr(orchestrator, "_components", type("C", (), {
            "cognitive_engine": cog_eng,
            "inference_runtime": app.inference_runtime,
            "context_engine": legacy_ce,
            "config_manager": app.context.config_manager,
        })())
        monkeypatch.setattr(orchestrator, "resolve_cloud_candidates_from_config", lambda *a, **kw: [("groq", "qwen/qwen3.8-27b")])
        monkeypatch.setattr(orchestrator, "get_ollama_models", lambda: (True, ["qwen3:4b-instruct"]))
        monkeypatch.setattr(orchestrator, "ask_ollama", _fake_ask_ollama)
        monkeypatch.setattr(orchestrator, "select_tools_for_query", lambda *_a, **_kw: [type("T", (), {"spec": type("S", (), {"name": "val01_ping", "description": "Ping", "parameters": {}, "category": "diagnostics"})()})()])

        payload = orchestrator.run_orchestrator("Execute val01_ping", history=[])
        assert exec_count == 1
        assert len(fallback_prompts) == 1
        assert "<resultado_ferramentas>" in fallback_prompts[0]
        assert "val01_ping" in fallback_prompts[0]
        assert len(payload["tools_used"]) == 1
        assert payload["tools_used"][0]["name"] == "val01_ping"
        assert payload["tools_used"][0]["call_id"] == "call_val01_1"
        assert payload["tools_used"][0]["evidence_id"]
    finally:
        app.stop()


def test_strict_offline_blocks_web_tools_before_network(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    net_called = False

    def _forbid_search(*_a, **_kw):
        nonlocal net_called
        net_called = True
        return [{"title": "Should not run", "url": "https://example.com", "snippet": "x"}]

    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        auto_start=False,
        recover_on_start=False,
        web_search_fn=_forbid_search,
    )
    app.start()
    try:
        app.context.config_manager.update({"system": {"offline_mode": "strict"}})
        obs = app.tool_registry.execute(
            {"id": "call_web_1", "type": "function", "function": {"name": "web_search", "arguments": json.dumps({"query": "test"})}},
            allowed_names={"web_search"},
        )
        assert obs.allowed is False
        assert obs.status in {"blocked", "failed"}
        assert net_called is False
    finally:
        app.stop()


def test_on_observation_preserves_multi_tool_partial_failure_and_pending_approval(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        auto_start=False,
        recover_on_start=False,
    )
    app.start()
    try:
        app.tool_registry.register(
            ToolDefinition(
                name="val01_ok",
                description="OK tool",
                parameters={"type": "object", "properties": {}, "additionalProperties": False},
                domain="diagnostics",
                permission=PermissionLevel.P0,
                specialist="diagnostics",
                handler=lambda _a: {"ok": True, "val": 1},
            )
        )
        app.tool_registry.register(
            ToolDefinition(
                name="val01_fail",
                description="Failing tool",
                parameters={"type": "object", "properties": {}, "additionalProperties": False},
                domain="diagnostics",
                permission=PermissionLevel.P0,
                specialist="diagnostics",
                handler=lambda _a: (_ for _ in ()).throw(RuntimeError("boom")),
            )
        )
        app.tool_registry.register(
            ToolDefinition(
                name="val01_p2",
                description="P2 tool",
                parameters={"type": "object", "properties": {}, "additionalProperties": False},
                domain="system",
                permission=PermissionLevel.P2,
                specialist="system",
                handler=lambda _a: {"ok": True},
            )
        )

        infer_calls = 0

        def _fake_infer(req):
            nonlocal infer_calls
            infer_calls += 1
            if infer_calls == 1:
                return (
                    ModelResponse(
                        request_id=req.request_id,
                        provider="openai",
                        model_name="qwen/qwen3.8-27b",
                        profile=req.profile,
                        content="",
                        tool_calls=[
                            {"id": "c_ok", "type": "function", "function": {"name": "val01_ok", "arguments": "{}"}},
                            {"id": "c_fail", "type": "function", "function": {"name": "val01_fail", "arguments": "{}"}},
                            {"id": "c_p2", "type": "function", "function": {"name": "val01_p2", "arguments": "{}"}},
                        ],
                        usage=ModelUsage(prompt_tokens=10, completion_tokens=5, total_tokens=15),
                    ),
                    RoutingDecision(
                        runtime_name="openai",
                        provider_name="groq",
                        model_name="qwen/qwen3.8-27b",
                        selected_profile=req.profile,
                        reason="test",
                    ),
                )
            raise ModelProviderError("Simulated post-tool turn-2 failure")

        fallback_prompts: list[str] = []
        monkeypatch.setattr(app.inference_runtime, "infer", _fake_infer)
        legacy_ce = orchestrator._LegacyContextEngine(app.prompt_registry.current, max_context_chars=1200)
        cog_eng = type(app.cognitive_engine)(app.inference_runtime, legacy_ce, app.tool_registry)
        monkeypatch.setattr(orchestrator, "_components", type("C", (), {
            "cognitive_engine": cog_eng,
            "inference_runtime": app.inference_runtime,
            "context_engine": legacy_ce,
            "config_manager": app.context.config_manager,
        })())
        monkeypatch.setattr(orchestrator, "resolve_cloud_candidates_from_config", lambda *a, **kw: [("groq", "qwen/qwen3.8-27b")])
        monkeypatch.setattr(orchestrator, "get_ollama_models", lambda: (True, ["qwen3:4b-instruct"]))
        monkeypatch.setattr(orchestrator, "ask_ollama", lambda p, **_kw: (fallback_prompts.append(p) or "Parcial", None, "qwen3:4b-instruct"))
        monkeypatch.setattr(
            orchestrator,
            "select_tools_for_query",
            lambda *_a, **_kw: [
                type("T", (), {"spec": type("S", (), {"name": n, "description": n, "parameters": {}, "category": "diagnostics"})()})()
                for n in ("val01_ok", "val01_fail", "val01_p2")
            ],
        )

        payload = orchestrator.run_orchestrator("Run 3 tools", history=[])
        by_name = {t["name"]: t for t in payload["tools_used"]}
        assert set(by_name.keys()) == {"val01_ok", "val01_fail", "val01_p2"}
        assert by_name["val01_ok"]["ok"] is True
        assert by_name["val01_fail"]["ok"] is False
        assert by_name["val01_p2"]["status"] == "awaiting_approval"
        assert by_name["val01_p2"]["approval_id"]
        assert "<resultado_ferramentas>" in fallback_prompts[0]
        assert "val01_p2" in fallback_prompts[0]
    finally:
        app.stop()


def test_bloco_a_strict_offline_blocks_research_and_ingest(tmp_path: Path) -> None:
    from django.test import Client
    from backend.app.bootstrap import get_application
    from backend.research_runtime.runtime import OROSResearchRuntime

    app = get_application()
    orig = app.context.config_manager.get().system.offline_mode
    try:
        app.context.config_manager.update({"system": {"offline_mode": "strict"}})
        c = Client()
        for ep, body in (
            ("/api/research", {"query": "sqlite wal", "save_to_vault": False}),
            ("/api/research/stream", {"query": "sqlite wal"}),
            ("/api/ingest/docs", {"url": "https://docs.python.org"}),
            ("/api/ingest/repo", {"url": "https://github.com/python/cpython"}),
        ):
            resp = c.post(ep, data=json.dumps(body), content_type="application/json")
            assert resp.status_code == 403, f"{ep} returned {resp.status_code}"
            assert resp.json().get("error") == "blocked_offline"

        rt = OROSResearchRuntime(config_manager=app.context.config_manager, enable_adaptive=False)
        sid = rt.start("sqlite wal")
        events = list(rt._execute_stream(rt._sessions[sid]))
        assert events[-1][0] == "error"
        assert events[-1][1]["error"] == "blocked_offline"
    finally:
        app.context.config_manager.update({"system": {"offline_mode": orig}})


def test_bloco_a_consumption_release_monthly_status_and_health_breaker(tmp_path: Path) -> None:
    from backend.contracts.models import ModelMessage, ModelProfile, ModelRequest
    from backend.infrastructure.models.consumption import ConsumptionManager

    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        auto_start=False,
        recover_on_start=False,
    )
    app.start()
    try:
        cm = app.inference_runtime.consumption_manager
        assert cm is not None
        req = ModelRequest(
            request_id="req_fail_release",
            profile=ModelProfile.GENERAL,
            model_name="gpt-4o-mini",
            messages=[ModelMessage(role="user", content="oi")],
            max_tokens=100,
            metadata={"preferred_runtime": "openai", "api_provider": "groq"},
        )
        cm.reserve(req, "groq", "gpt-4o-mini")
        assert cm.monthly_status()["requests"] == 1
        cm.release("req_fail_release")
        status = cm.monthly_status()
        assert status["requests"] == 0
        assert status["usd"] == 0.0

        req2 = ModelRequest(
            request_id="req_settle_ok",
            profile=ModelProfile.GENERAL,
            model_name="gpt-4o-mini",
            messages=[ModelMessage(role="user", content="oi")],
            max_tokens=100,
        )
        cm.reserve(req2, "groq", "gpt-4o-mini")
        cm.settle(
            ModelResponse(
                request_id="req_settle_ok",
                provider="groq",
                model_name="gpt-4o-mini",
                profile=ModelProfile.GENERAL,
                content="ok",
                usage=ModelUsage(prompt_tokens=1000, completion_tokens=500, total_tokens=1500),
            )
        )
        st2 = cm.monthly_status()
        assert st2["requests"] == 1
        assert st2["settled_requests"] == 1
        assert st2["input_tokens"] == 1000
        assert st2["output_tokens"] == 500
        assert st2["usd"] > 0.0

        app.inference_runtime._record_provider_outcome("groq", ok=False, error="503", latency_ms=50.0)
        assert app.inference_runtime.router._health_monitor.snapshot("groq").consecutive_failures == 1
        assert app.inference_runtime.router._circuit_breaker.entry("groq").failure_count == 1
        app.inference_runtime._record_provider_outcome("groq", ok=True, latency_ms=20.0)
        assert app.inference_runtime.router._health_monitor.snapshot("groq").consecutive_failures == 0
        assert app.inference_runtime.router._circuit_breaker.entry("groq").failure_count == 0
    finally:
        app.stop()


def test_bloco_a_residual_quotas_concurrency_uncertain_timeout_and_breaker_recovery(tmp_path: Path) -> None:
    import concurrent.futures
    from backend.contracts.models import ModelMessage, ModelProfile, ModelRequest
    from backend.infrastructure.models.provider import CloudBudgetExceededError

    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        auto_start=False,
        recover_on_start=False,
    )
    app.start()
    try:
        cm = app.inference_runtime.consumption_manager
        assert cm is not None
        router = app.inference_runtime.router

        # 1. Uncertain transport failure (timeout) preserves reserved_usd instead of zeroing
        req_to = ModelRequest(
            request_id="req_timeout_uncertain",
            profile=ModelProfile.GENERAL,
            model_name="gpt-4o-mini",
            messages=[ModelMessage(role="user", content="timeout test")],
            max_tokens=100,
        )
        cm.reserve(req_to, "groq", "gpt-4o-mini")
        cm.mark_uncertain("req_timeout_uncertain")
        assert cm.monthly_status()["requests"] == 1
        assert cm.monthly_status()["usd"] > 0.0

        # 2. CircuitBreaker trips after 3 failures and recovers after cooldown
        for _ in range(3):
            app.inference_runtime._record_provider_outcome("groq", ok=False, error="503", latency_ms=10.0)
        assert router.is_provider_available("groq") is False
        router._circuit_breaker.entry("groq").cooldown_until = 0.0
        assert router.is_provider_available("groq") is True
        app.inference_runtime._record_provider_outcome("groq", ok=True, latency_ms=10.0)

        # 3. QuotaManager limit blocks routing when reached
        router._quota_manager.set_provider_limit("openrouter", requests=1)
        assert router.is_provider_available("openrouter") is True
        router._quota_manager.record_usage("openrouter", requests=1)
        assert router.is_provider_available("openrouter") is False

        # 4. Concurrent reserve calls respect cloud_monthly_budget_usd
        app.context.config_manager.update({"models": {"cloud_monthly_budget_usd": 0.05}})
        def _try_reserve(i: int) -> bool:
            r = ModelRequest(
                request_id=f"req_conc_{i}",
                profile=ModelProfile.GENERAL,
                model_name="gpt-4o-mini",
                messages=[ModelMessage(role="user", content="concurrent")],
                max_tokens=200,
            )
            try:
                cm.reserve(r, "groq", "gpt-4o-mini")
                return True
            except CloudBudgetExceededError:
                return False

        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
            list(pool.map(_try_reserve, range(8)))
        assert cm.balance()["spent_usd"] <= 0.05 + 1e-9
    finally:
        app.stop()


def test_bloco_b_turn2_cloud_success_system_prompt_warmup_and_runtime_message(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from django.test import Client
    from backend import orchestrator
    from backend.cognition.context_engine import ContextEngine

    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        auto_start=False,
        recover_on_start=False,
    )
    app.start()
    try:
        app.tool_registry.register(
            ToolDefinition(
                name="val01_b1_tool",
                description="B1 tool",
                parameters={"type": "object", "properties": {}, "additionalProperties": False},
                domain="diagnostics",
                permission=PermissionLevel.P0,
                specialist="diagnostics",
                handler=lambda _a: {"ok": True, "metric": 99},
            )
        )
        # B5: system_instructions goes into role="system", not External data records
        ce = ContextEngine(app.prompt_registry.current, max_context_chars=1200)
        req_built = ce.build_request("oi", system_instructions="INSTRUCAO_CONFIABILIDADE_OROS")
        assert req_built.messages[0].role == "system"
        assert "INSTRUCAO_CONFIABILIDADE_OROS" in req_built.messages[0].content
        assert all("External data records" not in m.content for m in req_built.messages)

        # B1: 2-turn tool loop uses distinct request_ids so ConsumptionManager never hits UNIQUE constraint
        turn_idx = 0
        seen_req_ids: list[str] = []

        def _two_turn_call(provider, req):
            nonlocal turn_idx
            turn_idx += 1
            seen_req_ids.append(req.request_id)
            if turn_idx == 1:
                return ModelResponse(
                    request_id=req.request_id,
                    provider="groq",
                    model_name="gpt-4o-mini",
                    profile=req.profile,
                    content="",
                    tool_calls=[{"id": "c_b1", "type": "function", "function": {"name": "val01_b1_tool", "arguments": "{}"}}],
                    usage=ModelUsage(prompt_tokens=100, completion_tokens=20, total_tokens=120),
                )
            return ModelResponse(
                request_id=req.request_id,
                provider="groq",
                model_name="gpt-4o-mini",
                profile=req.profile,
                content="Métrica confirmada: 99.",
                tool_calls=[],
                usage=ModelUsage(prompt_tokens=150, completion_tokens=15, total_tokens=165),
            )

        app.context.config_manager.update({"intelligence": {"execution_mode": "cloud"}})
        monkeypatch.setattr(app.inference_runtime.providers["openai"], "infer", lambda req: _two_turn_call(None, req))
        legacy_ce = orchestrator._LegacyContextEngine(app.prompt_registry.current, max_context_chars=1200)
        cog_eng = type(app.cognitive_engine)(app.inference_runtime, legacy_ce, app.tool_registry)
        monkeypatch.setattr(orchestrator, "_components", type("C", (), {
            "cognitive_engine": cog_eng,
            "inference_runtime": app.inference_runtime,
            "context_engine": legacy_ce,
            "config_manager": app.context.config_manager,
        })())
        monkeypatch.setattr(orchestrator, "resolve_cloud_candidates_from_config", lambda *a, **kw: [("groq", "gpt-4o-mini")])
        monkeypatch.setattr(
            orchestrator,
            "select_tools_for_query",
            lambda *_a, **_kw: [type("T", (), {"spec": type("S", (), {"name": "val01_b1_tool", "description": "B1", "parameters": {}, "category": "diagnostics"})()})()],
        )
        res_orch = orchestrator.run_orchestrator("Execute val01_b1_tool", history=[])
        assert res_orch["answer"] == "Métrica confirmada: 99."
        assert res_orch["runtime"] == "litellm"
        assert len(seen_req_ids) == 2 and seen_req_ids[0] != seen_req_ids[1]
        assert res_orch["usage"]["prompt_tokens"] == 250
        assert res_orch["usage"]["completion_tokens"] == 35

        # B3: /api/runtime/message with focus_timer metadata returns focus_sync
        c = Client()
        resp = c.post(
            "/api/runtime/message",
            data=json.dumps({"message": "Iniciando bloco de foco de 25 minutos", "metadata": {"source": "focus_timer"}}),
            content_type="application/json",
        )
        assert resp.status_code == 200
        assert resp.json()["intent"] == "focus_sync"

        # B4: get_warmup_state exposes structured status
        assert orchestrator.get_warmup_state()["status"] in {"idle", "warming", "ready", "failed"}
    finally:
        app.stop()


def test_val01_residual_observability_semantics_and_research_network_fastfail() -> None:
    from backend.observability.tracing.tracer import analyze_trace_stages, derive_trace_semantics
    from backend.research_runtime.providers.base import RetryPolicy, SearchProvider

    # 1. document_import with verified evidence
    import_trace = {
        "trace_id": "t-imp",
        "channel": "knowledge",
        "origin": "knowledge",
        "status": "completed",
        "verification_status": "verified",
        "output_summary": "Documento importado (pdf): doc1",
        "metadata": {"flow_type": "document_import"},
        "evidences": [{"kind": "library_document", "summary": "entity_id=doc1"}],
        "spans": [{
            "name": "knowledge.document_import",
            "status": "ok",
            "attributes": {"flow_type": "document_import", "persisted": True, "effect_verified": True, "output_summary": "ok"},
        }],
    }
    sem_imp = derive_trace_semantics(import_trace)
    st_imp = {s["stage"]: s["status"] for s in analyze_trace_stages(import_trace)}
    assert sem_imp["request_intent"] == "document_import"
    assert sem_imp["execution_state"] == "executed"
    assert sem_imp["goal_outcome"] == "achieved"
    assert st_imp["context"] == "not_applicable"
    assert st_imp["inference"] == "not_applicable"
    assert st_imp["operation"] == "executed"
    assert st_imp["persistence"] == "executed"

    # 2. data_mutation without evidence -> unverified (never false achieved)
    unverif_trace = {
        "trace_id": "t-unv",
        "channel": "memory",
        "origin": "memory",
        "status": "completed",
        "verification_status": "not_applicable",
        "metadata": {"flow_type": "data_mutation"},
        "spans": [{"name": "memory.delete_learning", "status": "ok", "attributes": {"flow_type": "data_mutation"}}],
    }
    sem_unv = derive_trace_semantics(unverif_trace)
    assert sem_unv["request_intent"] == "data_mutation"
    assert sem_unv["execution_state"] == "executed"
    assert sem_unv["goal_outcome"] == "unverified"

    # 3. failed mutation -> failed / not_achieved
    fail_trace = {
        "trace_id": "t-fail",
        "channel": "memory",
        "origin": "memory",
        "status": "failed",
        "verification_status": "failed",
        "metadata": {"flow_type": "data_mutation"},
        "spans": [{"name": "memory.delete_learning", "status": "error", "error": "not found", "attributes": {"flow_type": "data_mutation"}}],
    }
    sem_fail = derive_trace_semantics(fail_trace)
    assert sem_fail["execution_state"] == "failed"
    assert sem_fail["goal_outcome"] == "not_achieved"

    # 4. Research SearchProvider does not sleep on network/connect failures
    calls = 0

    class _DeadNetProvider(SearchProvider):
        def health_check(self):
            return None

        def search(self, query: str, limit: int = 5):
            nonlocal calls
            calls += 1
            raise ConnectionError("ConnectError: connection refused")

    prov = _DeadNetProvider("dead_searxng", retry_policy=RetryPolicy(max_retries=3))
    res = prov.search_with_retry("test")
    assert res.error_type == "network"
    assert calls == 1

    # 5. WakeDaemon phonetic variant "Orus" / "Orus."
    from backend.wake_daemon import extract_wake_command
    assert extract_wake_command("Orus") == (True, "")
    assert extract_wake_command("Orus.") == (True, "")
    assert extract_wake_command("Orus, que horas são?") == (True, "que horas são?")


