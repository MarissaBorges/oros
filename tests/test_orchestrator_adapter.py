"""Compatibility checks for the legacy chat adapter over CognitiveEngine."""

from types import SimpleNamespace

from backend import orchestrator
from backend.cognition.context_engine import ContextItem
from backend.cognition.engine import CognitiveEngine
from backend.contracts.models import ModelMessage, ModelRequest
from backend.infrastructure.models.inference_runtime import InferenceRuntime


def test_cognitive_adapter_preserves_history_tools_and_payload(monkeypatch):
    captured = {}

    class FakeCognitiveEngine:
        def answer(self, question, **kwargs):
            captured.update(question=question, **kwargs)
            return SimpleNamespace(answer="Olá, Senhor.", observations=())

    monkeypatch.setattr(orchestrator, "get_ollama_models", lambda: (True, ["qwen2.5:3b"]))
    monkeypatch.setattr(orchestrator, "search_sources", lambda *_args, **_kwargs: [])
    monkeypatch.setattr(orchestrator, "_gather_live_grounding", lambda *_args, **_kwargs: ("", []))
    monkeypatch.setattr(orchestrator, "_build_system_prompt", lambda **_kwargs: "Contexto local")
    monkeypatch.setattr(orchestrator, "_ensure_oros_components", lambda: None)
    monkeypatch.setattr(orchestrator, "_cognitive_engine", FakeCognitiveEngine())

    result = orchestrator.run_orchestrator(
        "Olá",
        history=[{"role": "user", "content": "Mensagem anterior"},
                 {"role": "assistant", "content": "Resposta anterior"}],
    )

    assert captured["history"] == [
        ModelMessage(role="user", content="Mensagem anterior"),
        ModelMessage(role="assistant", content="Resposta anterior"),
    ]
    assert captured["max_tool_rounds"] == 4
    assert captured["enabled_tools"] == []
    assert captured["context"] == [
        ContextItem(kind="legacy_chat", source="legacy_chat", content="Contexto local", priority=1.0)
    ]
    assert result["answer"] == "Olá Senhor."
    assert set(result) == {
        "ack", "answer", "steps", "sources", "tools_used", "pending_approvals",
        "model", "runtime", "turns", "usage", "latency_ms", "error",
    }
    assert orchestrator._current_call_ctx.get() is None


def test_cognitive_adapter_registers_all_legacy_tools():
    orchestrator._ensure_oros_components()
    names = {tool.name for tool in orchestrator._tool_registry.list_tools()}
    assert names == {tool.spec.name for tool in orchestrator.build_oros_tools()} | {"research_documents"}
    assert len(names) == 14


def test_legacy_model_selection_reaches_inference_request():
    orchestrator._ensure_oros_components()
    token = orchestrator._current_call_ctx.set({
        "model_name": "qwen2.5:3b", "temperature": 0.18, "max_tokens": 320,
    })
    try:
        request = orchestrator._context_engine.build_request("Teste")
    finally:
        orchestrator._current_call_ctx.reset(token)
    assert request.model_name == "qwen2.5:3b"
    assert request.temperature == 0.18
    assert request.max_tokens == 320


def test_guardian_blocks_risky_tool_before_gateway_execution(monkeypatch):
    orchestrator._ensure_oros_components()

    class PendingGuardian:
        def authorize(self, action, resource):
            return {"id": "guardian-test", "risk_level": 2, "status": "pending", "allowed": False}

    monkeypatch.setattr(orchestrator, "Guardian", PendingGuardian)
    events, pending, steps = [], [], []
    token = orchestrator._current_call_ctx.set({
        "on_event": events.append, "pending_approvals": pending, "steps": steps,
    })
    try:
        blocked = orchestrator._tool_registry.execute(
            {"function": {"name": "run_shell", "arguments": '{"command":"rm -rf /tmp/x"}'}},
            allowed_names={"run_shell"},
        )
    finally:
        orchestrator._current_call_ctx.reset(token)

    assert blocked.status == "awaiting_approval"
    assert blocked.allowed is False
    assert pending == [{"id": "guardian-test", "risk_level": 2, "status": "pending", "allowed": False}]
    assert [event["type"] for event in events] == ["tool_start", "approval_required", "tool_done"]


def test_safe_tool_executes_through_gateway():
    orchestrator._ensure_oros_components()
    result = orchestrator._tool_registry.execute(
        {"function": {"name": "get_current_time", "arguments": "{}"}},
        allowed_names={"get_current_time"},
    )
    assert result.status == "completed"
    assert result.allowed is True


def test_turn_and_tool_events_use_oros_event_bus(monkeypatch):
    orchestrator._ensure_oros_components()
    observed = []
    subscription = orchestrator._event_bus.subscribe("cognition.*", observed.append)
    token = orchestrator._current_call_ctx.set({"turns": 0, "on_event": lambda _event: None})
    try:
        monkeypatch.setattr(InferenceRuntime, "infer", lambda _self, _request: (SimpleNamespace(), None))
        orchestrator._inference_runtime.infer(ModelRequest(messages=[ModelMessage(role="user", content="teste")]))
        orchestrator._tool_registry.execute(
            {"function": {"name": "get_current_time", "arguments": "{}"}},
            allowed_names={"get_current_time"},
        )
        assert orchestrator._current_call_ctx.get()["turns"] == 1
    finally:
        orchestrator._current_call_ctx.reset(token)
        orchestrator._event_bus.unsubscribe(subscription)
    assert [event.event_type for event in observed] == [
        "cognition.turn_started", "cognition.turn_ended",
        "cognition.tool_started", "cognition.tool_ended",
    ]


def _run_with_tool_calls(monkeypatch, calls, *, failing_tool=False):
    orchestrator._ensure_oros_components()
    responses = [SimpleNamespace(content="", tool_calls=calls),
                 SimpleNamespace(content="Resposta final.", tool_calls=[])]

    class FakeRuntime:
        def infer(self, _request):
            return responses.pop(0), None

    monkeypatch.setattr(orchestrator, "get_ollama_models", lambda: (True, ["qwen2.5:3b"]))
    monkeypatch.setattr(orchestrator, "search_sources", lambda *_args, **_kwargs: [])
    monkeypatch.setattr(orchestrator, "_gather_live_grounding", lambda *_args, **_kwargs: ("", []))
    monkeypatch.setattr(orchestrator, "_build_system_prompt", lambda **_kwargs: "Contexto local")
    monkeypatch.setattr(orchestrator, "select_tools_for_query", lambda *_args, **_kwargs: [orchestrator.GetCurrentTimeTool()])
    monkeypatch.setattr(orchestrator, "_cognitive_engine", CognitiveEngine(
        FakeRuntime(), orchestrator._context_engine, orchestrator._tool_registry,
    ))
    if failing_tool:
        monkeypatch.setattr(orchestrator.GetCurrentTimeTool, "execute", lambda _self, **_kwargs: (_ for _ in ()).throw(RuntimeError("falha controlada")))
    return orchestrator.run_orchestrator("Informe algo")


def test_cognitive_adapter_runs_multiple_tool_calls(monkeypatch):
    calls = [{"function": {"name": "get_current_time", "arguments": "{}"}} for _ in range(2)]
    result = _run_with_tool_calls(monkeypatch, calls)
    assert result["answer"] == "Resposta final."
    assert result["tools_used"] == [
        {"name": "get_current_time", "ok": True, "status": "completed", "error": None},
        {"name": "get_current_time", "ok": True, "status": "completed", "error": None},
    ]
    assert result["error"] is None


def test_cognitive_adapter_reports_tool_failure(monkeypatch):
    calls = [{"function": {"name": "get_current_time", "arguments": "{}"}}]
    result = _run_with_tool_calls(monkeypatch, calls, failing_tool=True)
    assert result["tools_used"] == [{
        "name": "get_current_time", "ok": False, "status": "failed",
        "error": "Execution failed without a verifiable result",
    }]
    assert "get_current_time falhou" in result["answer"]


def test_cognitive_adapter_returns_pending_guardian_approval(monkeypatch):
    orchestrator._ensure_oros_components()
    responses = [SimpleNamespace(content="", tool_calls=[
        {"function": {"name": "run_shell", "arguments": '{"command":"rm -rf /tmp/x"}'}}
    ]), SimpleNamespace(content="Aguardando aprovação.", tool_calls=[])]

    class FakeRuntime:
        def infer(self, _request):
            return responses.pop(0), None

    class PendingGuardian:
        def authorize(self, action, resource):
            return {"id": "guardian-test", "risk_level": 2, "status": "pending", "allowed": False}

    monkeypatch.setattr(orchestrator, "Guardian", PendingGuardian)
    monkeypatch.setattr(orchestrator, "get_ollama_models", lambda: (True, ["qwen2.5:3b"]))
    monkeypatch.setattr(orchestrator, "search_sources", lambda *_args, **_kwargs: [])
    monkeypatch.setattr(orchestrator, "_gather_live_grounding", lambda *_args, **_kwargs: ("", []))
    monkeypatch.setattr(orchestrator, "_build_system_prompt", lambda **_kwargs: "Contexto local")
    monkeypatch.setattr(orchestrator, "select_tools_for_query", lambda *_args, **_kwargs: [orchestrator.RunShellTool()])
    monkeypatch.setattr(orchestrator, "_cognitive_engine", CognitiveEngine(
        FakeRuntime(), orchestrator._context_engine, orchestrator._tool_registry,
    ))
    result = orchestrator.run_orchestrator("Execute uma ação", on_event=lambda _event: None)
    assert result["pending_approvals"][0]["id"] == "guardian-test"
    assert result["tools_used"] == [{
        "name": "run_shell", "ok": False, "status": "awaiting_approval",
        "error": "Guardian approval required",
    }]
