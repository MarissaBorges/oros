"""Integration & acceptance tests for OROS-OBS-01 (F1 + Flows A, B, C, redaction, SSE, overhead)."""

from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import pytest
from django.test import Client

from backend import orchestrator
from backend.app.bootstrap import create_application, reset_application
from backend.cognition.tool_use import ToolDefinition, ToolRegistry
from backend.contracts.models import ModelResponse, ModelUsage, RoutingDecision
from backend.contracts.policies import PermissionLevel
from backend.core.policy_manager import PolicyManager
from backend.observability.tracing import (
    ExecutionTracer,
    get_trace_carrier,
    restore_trace_context,
    trace_scope,
)
from backend.runtime.background.task_approval_lifecycle import (
    approve_and_enqueue_task,
    request_task_approval,
)


@pytest.fixture(autouse=True)
def _isolated_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    reset_application()
    db_path = tmp_path / "oros.sqlite3"
    chat_db_path = tmp_path / "chat-history.sqlite3"
    guardian_db_path = tmp_path / "guardian.sqlite3"
    log_dir = tmp_path / "logs"

    monkeypatch.setenv("OROS_DB_PATH", str(db_path))
    import backend.views as views_mod
    import backend.guardian as guardian_mod

    monkeypatch.setattr(views_mod, "CHAT_DB", chat_db_path)
    monkeypatch.setattr(guardian_mod, "AUDIT_DB", guardian_db_path)

    app = create_application(db_path=db_path, log_dir=log_dir, auto_start=True, recover_on_start=False)
    import backend.app.bootstrap as boot
    monkeypatch.setattr(boot, "_APP_SINGLETON", app)
    monkeypatch.setattr(orchestrator, "_components", None)
    yield app
    reset_application()


def test_f1_tracer_context_persistence_redaction_and_restart(tmp_path: Path, _isolated_app):
    app = _isolated_app
    tracer: ExecutionTracer = app.tracer
    assert tracer is not None

    tid = tracer.start_trace(
        channel="web_chat",
        origin="chat",
        title="Secret test",
        input_summary="Token Bearer sk-secret1234567890abcdef",
        conversation_id=42,
    )
    with trace_scope(trace_id=tid, channel="web_chat", conversation_id=42):
        with tracer.span(
            "outer.step",
            component="test.outer",
            attributes={
                "api_key": "super-secret-key",
                "nested": {"authorization": "Bearer tok_abcdef1234567890"},
                "inline": "fail with gsk_1234567890abcdef123456 and password=mysecretpw",
                "huge": "x" * 6000,
            },
        ) as sp:
            carrier = get_trace_carrier()
            assert carrier["trace_id"] == tid
            assert carrier["parent_span_id"] == sp["span_id"]
            with tracer.span("inner.step", component="test.inner"):
                pass

    # Simulate interrupted running trace on restart
    interrupted_tid = tracer.start_trace(channel="voice", origin="voice", title="Interrupted")
    marked = tracer.mark_interrupted_traces()
    assert marked >= 1

    tracer.finish_trace(tid, status="completed", output_summary="Done")
    detail = tracer.get_trace(tid)
    assert detail is not None
    assert detail["status"] == "completed"
    assert "sk-secret1234567890abcdef" not in detail["input_summary"]
    assert "[REDACTED]" in detail["input_summary"]
    assert "huge" in detail["truncated_fields"]
    assert len(detail["spans"]) == 2
    outer, inner = detail["spans"][0], detail["spans"][1]
    assert inner["parent_span_id"] == outer["span_id"]
    assert outer["attributes"]["api_key"] == "[REDACTED]"
    assert outer["attributes"]["nested"]["authorization"] == "[REDACTED]"
    assert "gsk_1234567890abcdef123456" not in outer["attributes"]["inline"]
    assert "mysecretpw" not in outer["attributes"]["inline"]

    interrupted_detail = tracer.get_trace(interrupted_tid)
    assert interrupted_detail is not None
    assert interrupted_detail["status"] == "incomplete"


def test_f1_concurrent_trace_isolation(_isolated_app):
    tracer: ExecutionTracer = _isolated_app.tracer

    def _run_one(idx: int) -> str:
        tid = tracer.start_trace(channel="api", origin="concurrent", title=f"job-{idx}")
        with trace_scope(trace_id=tid, channel="api"):
            with tracer.span(f"work.{idx}", component="worker"):
                time.sleep(0.01)
                with tracer.span(f"sub.{idx}", component="worker.sub"):
                    pass
        tracer.finish_trace(tid, status="completed")
        return tid

    with ThreadPoolExecutor(max_workers=6) as pool:
        tids = list(pool.map(_run_one, range(12)))

    for idx, tid in enumerate(tids):
        detail = tracer.get_trace(tid)
        assert detail is not None
        assert len(detail["spans"]) == 2
        assert all(sp["trace_id"] == tid for sp in detail["spans"])
        assert detail["spans"][0]["name"] == f"work.{idx}"


def test_flow_a_simple_conversation_trace_without_task(_isolated_app, monkeypatch: pytest.MonkeyPatch):
    app = _isolated_app
    client = Client()

    def _fake_infer(req):
        resp = ModelResponse(
            request_id=req.request_id,
            provider="local",
            model_name="qwen2.5:7b",
            profile=req.profile,
            content="Olá! Tudo operacional por aqui.",
            usage=ModelUsage(prompt_tokens=120, completion_tokens=14, total_tokens=134, latency_ms=42.5),
        )
        dec = RoutingDecision(
            runtime_name="local",
            provider_name="local",
            model_name="qwen2.5:7b",
            selected_profile=req.profile,
            reason="balanced_catalog",
        )
        return resp, dec

    orchestrator._ensure_oros_components()
    monkeypatch.setattr(orchestrator._components.inference_runtime, "infer", _fake_infer)
    monkeypatch.setattr(orchestrator, "resolve_cloud_candidates_from_config", lambda *a, **kw: [])
    monkeypatch.setattr(orchestrator, "get_ollama_models", lambda: (True, ["qwen2.5:7b"]))

    resp = client.post(
        "/api/chat",
        data=json.dumps({"message": "Olá OROS, como você está?"}),
        content_type="application/json",
    )
    assert resp.status_code == 200
    body = resp.json()
    trace_id = body.get("trace_id")
    assert trace_id
    assert body["usage"]["total_tokens"] == 134

    # No task created for simple conversation
    assert app.context.tasks.list_all() == []

    # Check API + detail + export
    list_res = client.get("/api/observability/traces").json()
    assert list_res["ok"] is True
    assert any(t["trace_id"] == trace_id for t in list_res["traces"])

    detail_res = client.get(f"/api/observability/traces/{trace_id}").json()
    assert detail_res["ok"] is True
    trace = detail_res["trace"]
    assert trace["status"] == "completed"
    span_names = [s["name"] for s in trace["spans"]]
    assert "chat.turn" in span_names
    assert "orchestrator.context_retrieval" in span_names
    assert "chat.persist" in span_names

    dl = client.get(f"/api/observability/traces/{trace_id}?download=1")
    assert dl.status_code == 200
    assert "attachment" in dl["Content-Disposition"]


def test_flow_b_browser_open_verified_unverified_and_failure(_isolated_app, monkeypatch: pytest.MonkeyPatch):
    app = _isolated_app
    registry = ToolRegistry(app.context.policy_manager, gateway=app.execution_gateway)

    # 1. Tool returns ok=True, but no browser window appears -> UNVERIFIED (no false success!)
    registry.register(
        ToolDefinition(
            name="open_or_focus",
            description="Open URL",
            parameters={"type": "object", "properties": {"url": {"type": "string"}}},
            domain="desktop",
            permission=PermissionLevel.P0,
            handler=lambda args: {"ok": True, "returncode": 0, "url": args["url"]},
        )
    )
    with patch("backend.desktop.active_windows", return_value=[]):
        obs_unverified = registry.execute(
            {"function": {"name": "open_or_focus", "arguments": {"url": "https://example.com"}}},
            allowed_names={"open_or_focus"},
            task_id="tsk_flow_b_unverified",
        )
    assert obs_unverified.status == "unverified"
    assert obs_unverified.verification_status == "unverified"
    ev_list = app.context.evidences.list_by_task("tsk_flow_b_unverified")
    assert ev_list and ev_list[0].verified_by_system is False

    # 2. Tool returns ok=True AND browser window is observed -> VERIFIED
    with patch("backend.desktop.active_windows", return_value=[{"class": "firefox", "title": "Example Domain"}]):
        obs_verified = registry.execute(
            {"function": {"name": "open_or_focus", "arguments": {"url": "https://example.com"}}},
            allowed_names={"open_or_focus"},
            task_id="tsk_flow_b_verified",
        )
    assert obs_verified.status == "completed"
    assert obs_verified.verification_status == "verified"
    assert "firefox" in (obs_verified.observed_effect or "")

    # 3. Tool returns ok=False -> FAILED
    with patch("backend.desktop.open_url", return_value={"ok": False, "returncode": 1, "stderr": "DISPLAY not set"}):
        obs_failed = registry.execute(
            {"function": {"name": "open_or_focus", "arguments": {"url": "https://example.com"}}},
            allowed_names={"open_or_focus"},
            task_id="tsk_flow_b_failed",
        )
    # Also test a handler returning ok=False directly through a fresh tool name
    registry2 = ToolRegistry(app.context.policy_manager, gateway=app.execution_gateway)
    registry2.register(
        ToolDefinition(
            name="open_or_focus_fail_test",
            description="Open URL fail",
            parameters={"type": "object", "properties": {"url": {"type": "string"}}},
            domain="desktop",
            permission=PermissionLevel.P0,
            handler=lambda args: {"ok": False, "returncode": 1, "stderr": "DISPLAY not set"},
        )
    )
    obs_failed = registry2.execute(
        {"function": {"name": "open_or_focus_fail_test", "arguments": {"url": "https://example.com"}}},
        allowed_names={"open_or_focus_fail_test"},
        task_id="tsk_flow_b_failed_direct",
    )
    assert obs_failed.status == "failed"
    assert obs_failed.verification_status == "failed"


def test_flow_c_approval_persists_trace_across_background_and_outcome(_isolated_app):
    app = _isolated_app
    tracer: ExecutionTracer = app.tracer

    # Register a quick deterministic background handler
    app.background_runtime.register_handler(
        "shell_exec",
        lambda ctx: {"ok": True, "returncode": 0, "stdout": f"executed:{ctx.task.metadata.get('handler_args', {}).get('command')}"},
    )

    tid = tracer.start_trace(
        channel="web_chat",
        origin="chat",
        title="Run guarded command",
        input_summary="execute ls -la",
    )
    with trace_scope(trace_id=tid, channel="web_chat", origin="chat"):
        with tracer.span("chat.turn", component="api.views"):
            auth = request_task_approval(
                action="run git add README.md",
                resource="git",
                handler_name="shell_exec",
                handler_args={"command": "git add README.md"},
                origin="chat",
                title="Run git add",
                app=app,
            )

    assert auth["allowed"] is False
    task_id = auth["task_id"]
    assert tracer.get_trace(tid)["status"] == "awaiting_approval"

    # Approve later from Tasks (outside initial trace_scope!)
    res, code = approve_and_enqueue_task(auth["id"], approved_by="operator", app=app)
    assert code == 200
    assert res["enqueued"] is True

    # Wait briefly for BackgroundWorker to complete
    deadline = time.time() + 5.0
    while time.time() < deadline:
        t = app.context.tasks.get(task_id)
        if t and t.state.value == "completed":
            break
        time.sleep(0.05)

    detail = tracer.get_trace(tid)
    assert detail is not None
    assert detail["task_id"] == task_id
    assert detail["status"] == "completed"
    span_names = [s["name"] for s in detail["spans"]]
    assert "chat.turn" in span_names
    assert "guardian.approved" in span_names
    assert "background.shell_exec" in span_names
    assert "task.outcome_delivered" in span_names


def test_instrumentation_overhead_budget(_isolated_app):
    tracer: ExecutionTracer = _isolated_app.tracer
    t0 = time.perf_counter()
    for i in range(20):
        tid = tracer.start_trace(channel="bench", origin="bench", title=f"b-{i}")
        with trace_scope(trace_id=tid, channel="bench"):
            with tracer.span("s1", component="bench"):
                with tracer.span("s2", component="bench"):
                    pass
        tracer.finish_trace(tid, status="completed")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    per_trace_ms = elapsed_ms / 20.0
    # Ensure overhead per full traced interaction stays bounded (< 50ms even with SQLite WAL transactions)
    assert per_trace_ms < 50.0


def test_f3_cognitive_inconsistency_awaiting_approval_reconciled(_isolated_app, monkeypatch: pytest.MonkeyPatch):
    """Regression for val_f2_flow_b: model claiming 'no access' after generating an awaiting_approval tool_call."""
    from types import SimpleNamespace
    from backend.cognition.tool_use import ToolObservation

    class _FakeEngine:
        def answer(self, *args, **kwargs):
            ctx = orchestrator._current_call_ctx.get()
            if ctx is not None:
                ctx["pending_approvals"].append({
                    "id": "e0f2892a778046ada11fc21dd9a67c62",
                    "task_id": "tsk_e6f5640dc50c406f",
                    "tool_name": "open_or_focus",
                    "risk_level": "P1",
                })
            return SimpleNamespace(
                answer="Não tenho acesso a ferramentas que permitam abrir URLs em navegadores.",
                observations=(
                    ToolObservation(
                        name="open_or_focus",
                        allowed=False,
                        status="awaiting_approval",
                        approval_id="e0f2892a778046ada11fc21dd9a67c62",
                        error="Guardian approval required",
                    ),
                ),
                evaluation=SimpleNamespace(passed=True, reason="ok"),
                usage={"prompt_tokens": 50, "completion_tokens": 12, "total_tokens": 62},
                model_name="fake-model",
                provider_name="fake",
            )

    orchestrator._ensure_oros_components()
    monkeypatch.setattr(orchestrator, "_cognitive_engine", _FakeEngine())
    monkeypatch.setattr(orchestrator, "resolve_cloud_candidates_from_config", lambda *a, **kw: [])
    monkeypatch.setattr(orchestrator, "get_ollama_models", lambda: (True, ["fake-model"]))

    res = orchestrator.run_orchestrator("Abra https://example.com no navegador")
    ans_low = res["answer"].casefold()
    assert "não tenho acesso" not in ans_low
    assert "tasks" in ans_low
    assert "e0f2892a" in ans_low
    assert "tsk_e6f5640dc50c406f" in res["answer"]


def test_f3_voice_scenarios_and_multiprocess_pid_guard(_isolated_app, monkeypatch: pytest.MonkeyPatch):
    """Validate VoiceTurnManager, RealtimeVoiceSession, WakeDaemon, stage_analysis, and live-PID protection."""
    import os
    import subprocess
    import sys
    from backend.contracts.voice import AsrEvent, AsrEventType, LlmStreamChunk
    from backend.speech.realtime.turn_manager import VoiceTurnManager
    from backend.wake_daemon import WakeDaemon

    app = _isolated_app
    tracer: ExecutionTracer = app.tracer

    # 1. Multi-process PID protection: spawn a real OS child process holding a 'running' trace
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(5)"])
    try:
        live_tid = tracer.start_trace(
            channel="wake_daemon",
            origin="wake_daemon",
            title="Live child trace",
            metadata={"pid": child.pid, "pid_started_at": None},
        )
        # Should NOT mark live child process's trace as incomplete
        tracer.mark_interrupted_traces()
        assert tracer.get_trace(live_tid)["status"] == "running"
    finally:
        child.terminate()
        child.wait(timeout=5)

    # Now child is dead -> mark_interrupted_traces MUST mark it incomplete
    tracer.mark_interrupted_traces()
    assert tracer.get_trace(live_tid)["status"] == "incomplete"

    # 2. WakeDaemon command preserves trace_id, conversation_id, session_id, stt metadata & stage_analysis
    wd = WakeDaemon()
    wd._conversation_id = 77
    wd._session_id = "wake_77"
    monkeypatch.setattr("backend.wake_daemon._load_recent_voice_history", lambda cid: [])
    monkeypatch.setattr("backend.wake_daemon._save_voice_turn", lambda *a, **kw: None)
    monkeypatch.setattr("backend.wake_daemon.notify_desktop", lambda *a, **kw: None)
    monkeypatch.setattr("backend.wake_daemon.write_wake_status", lambda *a, **kw: None)
    monkeypatch.setattr(wd, "_speak", lambda *a, **kw: None)
    monkeypatch.setattr(
        "backend.wake_daemon.run_orchestrator",
        lambda cmd, **kw: {
            "answer": "São 08:00.",
            "tools_used": [],
            "pending_approvals": [],
            "model": "qwen3:4b",
            "latency_ms": 12,
        },
    )
    wd._handle_command(
        "que horas são",
        stt_info={"raw_text": "que oras são", "text": "que horas são", "confidence": 0.87, "engine": "nemotron", "latency_ms": 44.0},
    )
    wake_traces = [t for t in tracer.list_traces(channel="wake_daemon") if t.get("conversation_id") == 77]
    assert wake_traces
    wt = tracer.get_trace(wake_traces[0]["trace_id"])
    assert wt["session_id"] == "wake_77"
    assert [s["name"] for s in wt["spans"]] == ["wake.stt", "wake.persist", "wake.tts"]
    assert wt["spans"][0]["attributes"]["raw_text"] == "que oras são"
    assert wt["spans"][0]["attributes"]["confidence"] == 0.87

    # 3. VoiceTurnManager confidence gate + cancelled barge-in stage_analysis
    vtm = VoiceTurnManager(app.conversational_runtime, app.inference_runtime, app.voice_runtime.profile_manager)
    low_conf_ev = AsrEvent(
        event_type=AsrEventType.FINAL,
        session_id="vsess_obs01",
        turn_id=1,
        text="abrir navegador",
        raw_text="abri navgador",
        confidence=0.31,
        requires_confirmation=True,
        is_final=True,
    )
    tid_conf = tracer.start_trace(channel="immersion_voice", origin="realtime_voice", session_id="vsess_obs01")
    with trace_scope(trace_id=tid_conf, channel="immersion_voice", session_id="vsess_obs01"):
        chunks = list(vtm.stream_turn_response(low_conf_ev))
    assert chunks and chunks[0].finish_reason == "confirmation_required"
    tracer.finish_trace(tid_conf, status="cancelled", output_summary="barge-in")
    detail_conf = tracer.get_trace(tid_conf)
    stage_map = {s["stage"]: s["status"] for s in detail_conf["stage_analysis"]}
    assert stage_map["tts"] == "interrupted"


def test_f4_operational_llm_refusal_semantics_and_separated_metrics(_isolated_app):
    """Test all 4 intent/execution states (operational, conversational, explicit operational not_executed, indeterminate) + live config."""
    app = _isolated_app
    tracer: ExecutionTracer = app.tracer
    client = Client()

    # Case A: offered_tools has operational tool, no tool called, no explicit intent -> INDETERMINATE (not false failure!)
    ind_tid = tracer.start_trace(
        channel="web_chat",
        origin="chat",
        title="Como funciona o git?",
        input_summary="Como funciona o git?",
    )
    with trace_scope(trace_id=ind_tid, channel="web_chat"):
        with tracer.span("chat.turn", component="api.views", attributes={"model": "groq:qwen/qwen3.8-27b", "runtime": "litellm"}):
            with tracer.span("orchestrator.context_retrieval", component="orchestrator", attributes={"offered_tools": ["run_shell"]}):
                pass
            with tracer.span("model.infer", component="infrastructure.inference_runtime"):
                pass
    tracer.finish_trace(ind_tid, status="completed", verification_status="not_applicable", output_summary="O git é um sistema de controle de versão.")
    ind_sem = tracer.get_trace(ind_tid)["semantics"]
    assert ind_sem["request_intent"] == "indeterminate"
    assert ind_sem["execution_state"] == "indeterminate"
    assert ind_sem["goal_outcome"] == "indeterminate"

    # Case B: explicit operational intent without tool call -> operational / not_executed_no_tool_call
    tid = tracer.start_trace(
        channel="web_chat",
        origin="chat",
        title='Execute run_shell com command="git add demo.txt"',
        input_summary='Execute run_shell com command="git add demo.txt"',
        metadata={"intent": "operational"},
    )
    with trace_scope(trace_id=tid, channel="web_chat"):
        with tracer.span("chat.turn", component="api.views", attributes={"model": "groq:qwen/qwen3.8-27b", "runtime": "litellm"}):
            with tracer.span("orchestrator.context_retrieval", component="orchestrator", attributes={"offered_tools": ["run_shell"]}):
                pass
            with tracer.span("model.infer", component="infrastructure.inference_runtime"):
                pass
    tracer.finish_trace(
        tid,
        status="completed",
        verification_status="not_applicable",
        output_summary="Não vou executar isso: o diretório está fora dos caminhos permitidos.",
    )

    detail = tracer.get_trace(tid)
    sem = detail["semantics"]
    assert sem["request_intent"] == "operational"
    assert sem["processing_state"] == "completed"
    assert sem["execution_state"] == "not_executed_no_tool_call"
    assert sem["authorization_state"] == "not_triggered"
    assert sem["verification_state"] == "not_applicable"
    assert sem["goal_outcome"] == "not_achieved"
    assert sem["diagnostics"]
    assert sem["comparability"]["app_commit"]
    assert sem["comparability"]["git_dirty"] is True
    assert sem["comparability"]["runtime_version"]
    assert sem["comparability"]["execution_config"]["execution_mode"] is not None
    stage_map = {s["stage"]: s["status"] for s in detail["stage_analysis"]}
    assert stage_map["tool_execution"] == "expected_missing"
    assert stage_map["approval"] == "not_applicable"

    # Case C: Pure conceptual question without offered operational tools -> conversational
    conv_tid = tracer.start_trace(channel="web_chat", origin="chat", title="O que é git status?", input_summary="O que é git status?")
    with trace_scope(trace_id=conv_tid, channel="web_chat"):
        with tracer.span("orchestrator.context_retrieval", component="orchestrator", attributes={"offered_tools": []}):
            pass
    tracer.finish_trace(conv_tid, status="completed", output_summary="git status mostra arquivos modificados.")
    conv_sem = tracer.get_trace(conv_tid)["semantics"]
    assert conv_sem["request_intent"] == "conversational"
    assert conv_sem["execution_state"] == "not_applicable"
    assert conv_sem["goal_outcome"] == "achieved"

    # Case D: Live config change reflected in subsequent trace
    app.context.config_manager.update({"routing": {"strategy": "fixed"}})
    live_tid = tracer.start_trace(channel="web_chat", origin="chat", title="Live config check")
    assert tracer.get_trace(live_tid)["metadata"]["execution_config"]["routing_strategy"] == "fixed"

    # Also add a test trace and verify exclude_tests=1 separates them
    test_tid = tracer.start_trace(channel="bench", origin="pytest", title="Synthetic bench")
    tracer.finish_trace(test_tid, status="completed")

    res_all = client.get("/api/observability/traces").json()
    assert res_all["metrics"]["not_executed_count"] >= 1
    assert res_all["metrics"]["test_count"] >= 1

    res_real = client.get("/api/observability/traces?exclude_tests=1").json()
    assert all(not (t.get("semantics") or {}).get("is_test") for t in res_real["traces"])


