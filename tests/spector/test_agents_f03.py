from pathlib import Path

import httpx
import pytest

from backend.app.bootstrap import create_application
from backend.cognition.tool_use import ToolDefinition
from backend.contracts.models import ModelProfile, ModelResponse
from backend.contracts.policies import PermissionLevel
from backend.contracts.tasks import Task, TaskState
from backend.runtime.background.resource_manager import ResourceSnapshot
from backend.infrastructure.models.local_provider import LocalModelProvider
from backend.infrastructure.models.openai_provider import OpenAIModelProvider
from backend.infrastructure.models.provider import ModelProviderError


def app_for_test(tmp_path: Path):
    app = create_application(db_path=tmp_path / "oros.sqlite3", log_dir=tmp_path / "logs",
                             legacy_json_path=None, recover_on_start=False,
                             resource_probe=lambda: ResourceSnapshot(cpu_percent=5, ram_percent=20, disk_free_gb=50))
    app.context.config_manager.update({"spector": {"enabled": True}})
    return app


class FakeInference:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def run(self, role, messages, **kwargs):
        self.requests.append((role, kwargs))
        return self.responses.pop(0), None


def response(text="ok", calls=None):
    return ModelResponse(request_id="req_f03", provider="local", model_name="fake", profile=ModelProfile.GENERAL,
                         content=text, tool_calls=calls or [])


def tool(name, permission, seen):
    return ToolDefinition(name=name, description=name, parameters={"type": "object", "properties": {}, "additionalProperties": False},
                          domain="diagnostics" if permission == PermissionLevel.P0 else "packages",
                          permission=permission, specialist="discovery",
                          handler=lambda _: seen.append(name) or {"ok": True})


def call(name):
    return {"id": "call_f03", "type": "function", "function": {"name": name, "arguments": {}}}


def test_allowed_tool_uses_gateway_and_records_events_and_logs(tmp_path):
    app = app_for_test(tmp_path)
    try:
        seen = []
        app.tool_registry.register(tool("spector_probe", PermissionLevel.P0, seen))
        agents = app.spector_agents
        agents.register_capabilities("discovery", ["spector_probe"])
        agents.inference = FakeInference([response(calls=[call("spector_probe")]), response("done")])
        result = agents.run("discovery", "inspect", task_id="tsk_spector_allowed")
        assert result.status == "completed" and seen == ["spector_probe"]
        assert result.observations[0].evidence_id
        assert agents.inference.requests[0][1]["attribution"]["task_id"] == "tsk_spector_allowed"
        assert {e.event_type for e in app.context.events.list_events(limit=20)} >= {"spector.agent_started", "spector.agent_finished"}
        assert any(row["component"] == "security.execution_gateway" for row in app.execution_gateway.logs.list_by_task("tsk_spector_allowed"))
    finally:
        app.stop()


def test_unapproved_tool_stops_then_human_approval_allows_it(tmp_path):
    app = app_for_test(tmp_path)
    try:
        seen = []
        app.tool_registry.register(tool("spector_sensitive", PermissionLevel.P3, seen))
        agents = app.spector_agents
        agents.register_capabilities("discovery", ["spector_sensitive"])
        agents.inference = FakeInference([response(calls=[call("spector_sensitive")])])
        pending = agents.run("discovery", "sensitive", task_id="tsk_spector_approval")
        assert pending.status == "awaiting_approval" and not seen
        approval_id = pending.observations[0].approval_id
        assert approval_id
        with pytest.raises(ValueError):
            app.approval_manager.approve(approval_id, approved_by="model")
        assert app.approval_manager.approve(approval_id, approved_by="local_user")
        agents.inference = FakeInference([response(calls=[call("spector_sensitive")]), response("done")])
        allowed = agents.run("discovery", "sensitive", task_id="tsk_spector_approval",
                             approvals={"spector_sensitive": approval_id})
        assert allowed.status == "completed" and seen == ["spector_sensitive"]
    finally:
        app.stop()


def test_unregistered_or_unenabled_tool_and_guardian_failure_do_not_execute(tmp_path, monkeypatch):
    app = app_for_test(tmp_path)
    try:
        seen = []
        app.tool_registry.register(tool("spector_private", PermissionLevel.P0, seen))
        agents = app.spector_agents
        agents.inference = FakeInference([response(calls=[call("spector_private")])])
        denied = agents.run("discovery", "try", task_id="tsk_spector_denied")
        assert denied.status == "blocked" and not seen
        agents.register_capabilities("discovery", ["spector_private"])
        def fail_guardian(*_args, **_kwargs):
            raise RuntimeError("guardian unavailable")
        monkeypatch.setattr(app.execution_gateway.permissions, "evaluate", fail_guardian)
        agents.inference = FakeInference([response(calls=[call("spector_private")])])
        with pytest.raises(RuntimeError, match="guardian unavailable"):
            agents.run("discovery", "try", task_id="tsk_spector_guardian")
        assert not seen
        assert any(row["status"] == "failed" for row in app.execution_gateway.logs.list_by_task("tsk_spector_guardian"))
    finally:
        app.stop()


def test_background_task_is_persisted_and_bounded(tmp_path):
    app = app_for_test(tmp_path)
    try:
        agents = app.spector_agents
        agents.inference = FakeInference([response("observed model reply")])
        task = agents.submit("discovery", "inspect")
        done = app.background_runtime.wait_for_task(task.id, timeout=5)
        assert done and done.state == TaskState.COMPLETED
        assert done.result["answer"] == "observed model reply"
        assert app.context.tasks.get(task.id).state == TaskState.COMPLETED
        with pytest.raises(ValueError, match="Tool round"):
            agents.run("discovery", "x", task_id="tsk_limit", max_tool_rounds=4)
    finally:
        app.stop()


def test_same_agent_uses_local_and_openai_mock_then_reports_provider_failure(tmp_path):
    app = app_for_test(tmp_path)
    def local_reply(req):
        return httpx.Response(200, json={"model": "qwen2.5:3b", "message": {"content": "local answer"},
                                         "prompt_eval_count": 5, "eval_count": 2})
    def cloud_reply(req):
        return httpx.Response(200, json={"status": "completed", "model": "gpt-4o-mini",
                                         "output": [{"type": "message", "content": [{"type": "output_text", "text": "cloud answer"}]}],
                                         "usage": {"input_tokens": 12, "output_tokens": 3}})
    try:
        with httpx.Client(transport=httpx.MockTransport(local_reply), base_url="http://localhost") as local_client, \
             httpx.Client(transport=httpx.MockTransport(cloud_reply), base_url="https://api.openai.com") as cloud_client:
            app.inference_runtime.providers["local"] = LocalModelProvider(app.context.config_manager, client=local_client)
            app.inference_runtime.providers["openai"] = OpenAIModelProvider(app.context.config_manager, client=cloud_client)
            first = app.spector_agents.run("discovery", "find", task_id="tsk_local")
            assert first.answer == "local answer" and first.provider == "local"
            app.context.config_manager.update({"spector": {"task_providers": {"discovery": "openai"}}})
            second = app.spector_agents.run("discovery", "find", task_id="tsk_cloud")
            assert second.answer == "cloud answer" and second.provider == "openai"
            assert app.inference_runtime.consumption_manager.balance()["spent_usd"] > 0
        def timeout(_): raise httpx.ReadTimeout("simulated")
        with httpx.Client(transport=httpx.MockTransport(timeout), base_url="https://api.openai.com") as failed_client:
            app.inference_runtime.providers["openai"] = OpenAIModelProvider(app.context.config_manager, client=failed_client)
            with pytest.raises(ModelProviderError):
                app.spector_agents.run("discovery", "find", task_id="tsk_cloud_failure")
            assert any(row["status"] == "failed" for row in app.execution_gateway.logs.list_by_task("tsk_cloud_failure"))
    finally:
        app.stop()


def test_persisted_agent_task_recovers_after_restart(tmp_path):
    db_path = tmp_path / "oros.sqlite3"
    kwargs = dict(db_path=db_path, log_dir=tmp_path / "logs", legacy_json_path=None,
                  auto_start=False,
                  resource_probe=lambda: ResourceSnapshot(cpu_percent=5, ram_percent=20, disk_free_gb=50))
    first = create_application(**kwargs)
    first.start()
    first.context.config_manager.update({"spector": {"enabled": True}}, persist=True)
    first.stop()
    task = Task(description="Recover Spector", origin="spector.agent", state=TaskState.QUEUED,
                metadata={"handler_name": "spector_agent_task", "recoverable": True, "idempotent": True,
                          "handler_args": {"role": "discovery", "prompt": "resume"}})
    first.context.tasks.save(task)
    restarted = create_application(**kwargs, recover_on_start=True)
    restarted.spector_agents.inference = FakeInference([response("recovered")])
    try:
        restarted.start()
        done = restarted.background_runtime.wait_for_task(task.id, timeout=5)
        assert done and done.state == TaskState.COMPLETED
        assert done.result["answer"] == "recovered"
    finally:
        restarted.stop()


def test_openai_function_call_is_executed_only_through_gateway(tmp_path):
    app = app_for_test(tmp_path)
    seen = []
    app.tool_registry.register(tool("spector_clock", PermissionLevel.P0, seen))
    app.spector_agents.register_capabilities("discovery", ["spector_clock"])
    app.context.config_manager.update({"spector": {"task_providers": {"discovery": "openai"}}})
    calls = 0
    def cloud_reply(_req):
        nonlocal calls
        calls += 1
        output = ([{"type": "function_call", "call_id": "call_gateway", "name": "spector_clock", "arguments": "{}"}]
                  if calls == 1 else [{"type": "message", "content": [{"type": "output_text", "text": "verified"}]}])
        return httpx.Response(200, json={"status": "completed", "model": "gpt-4o-mini", "output": output,
                                         "usage": {"input_tokens": 10, "output_tokens": 4}})
    try:
        with httpx.Client(transport=httpx.MockTransport(cloud_reply), base_url="https://api.openai.com") as client:
            app.inference_runtime.providers["openai"] = OpenAIModelProvider(app.context.config_manager, client=client)
            result = app.spector_agents.run("discovery", "check", task_id="tsk_cloud_tool")
        assert result.status == "completed" and result.answer == "verified"
        assert seen == ["spector_clock"]
        assert result.observations[0].evidence_id
        assert calls == 2
    finally:
        app.stop()
