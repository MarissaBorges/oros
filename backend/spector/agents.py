"""Bounded Spector agents using Core inference, tool registry and event bus."""

from __future__ import annotations

import json
from dataclasses import dataclass

from backend.cognition.tool_use import ToolObservation, ToolRegistry
from backend.config.config_manager import ConfigManager
from backend.contracts.events import Event
from backend.contracts.models import ModelMessage
from backend.contracts.policies import PermissionLevel
from backend.contracts.tasks import Task
from backend.core.event_bus import EventBus
from backend.infrastructure.persistence.repositories.execution_logs import SQLiteExecutionLogRepository
from backend.runtime.background.task_scheduler import BackgroundExecutionRuntime
from backend.security.input_validation import isolate_external

from .inference import SpectorInference


ROLES = frozenset({"discovery", "research", "analysis", "strategy", "outreach"})
ROLE_SPECIALISTS = {"discovery": {"discovery", "knowledge", "general"},
                    "research": {"research", "knowledge", "general"},
                    "analysis": {"analysis", "general"},
                    "strategy": {"strategy", "general"},
                    "outreach": {"outreach", "general"}}


@dataclass(frozen=True)
class AgentResult:
    task_id: str
    role: str
    status: str
    answer: str
    observations: tuple[ToolObservation, ...]
    provider: str
    model: str


class SpectorAgents:
    def __init__(self, config: ConfigManager, inference: SpectorInference,
                 tools: ToolRegistry, events: EventBus,
                 logs: SQLiteExecutionLogRepository) -> None:
        if not tools.is_governed:
            raise ValueError("Spector requires a ToolRegistry backed by ExecutionGateway")
        self.config = config
        self.inference = inference
        self.tools = tools
        self.events = events
        self.logs = logs
        self._capabilities: dict[str, tuple[str, ...]] = {role: () for role in ROLES}
        self._background: BackgroundExecutionRuntime | None = None

    def register_capabilities(self, role: str, names: list[str]) -> None:
        if role not in ROLES:
            raise ValueError("Unknown Spector role")
        known = {tool.name for tool in self.tools.list_tools() if tool.specialist in ROLE_SPECIALISTS[role]}
        if not set(names) <= known:
            raise ValueError("Tool is not registered for this role")
        self._capabilities[role] = tuple(dict.fromkeys(names))

    def capabilities(self, role: str) -> tuple[str, ...]:
        if role not in ROLES:
            raise ValueError("Unknown Spector role")
        return self._capabilities[role]

    def run(self, role: str, prompt: str, *, task_id: str,
            approvals: dict[str, str] | None = None,
            campaign_id: str | None = None, max_tool_rounds: int = 2) -> AgentResult:
        if role not in ROLES or not prompt.strip() or not task_id.strip():
            raise ValueError("Role, prompt and task_id are required")
        if not 0 <= max_tool_rounds <= 3:
            raise ValueError("Tool round limit must be 0..3")
        if not self.config.get().spector.enabled:
            raise RuntimeError("Spector is disabled")
        names = self._capabilities[role]
        messages = [ModelMessage(role="system", content=f"You are the Spector {role} agent. Report only supported findings; request tools only when needed."),
                    ModelMessage(role="user", content=prompt)]
        observations: list[ToolObservation] = []
        self.events.publish(Event(event_type="spector.agent_started", source="spector.agents",
                                  task_id=task_id, payload={"role": role}))
        try:
            for round_no in range(max_tool_rounds + 1):
                response, decision = self.inference.run(role, messages, tools=self.tools.schemas(list(names)) if round_no < max_tool_rounds else [],
                    attribution={"task_id": task_id, "agent_id": role, **({"campaign_id": campaign_id} if campaign_id else {})})
                if not response.tool_calls:
                    result = AgentResult(task_id, role, "completed", response.content, tuple(observations), response.provider, response.model_name)
                    break
                if round_no == max_tool_rounds:
                    result = AgentResult(task_id, role, "blocked", response.content, tuple(observations), response.provider, response.model_name)
                    break
                waiting = False
                for call in response.tool_calls:
                    name = str((call.get("function") or {}).get("name", "")) if isinstance(call, dict) else ""
                    observation = self.tools.execute(call, allowed_names=set(names), task_id=task_id,
                        approval_id=(approvals or {}).get(name), specialist=role)
                    observations.append(observation)
                    waiting |= observation.status == "awaiting_approval"
                    messages.append(ModelMessage(role="user", content="Tool observation: " + isolate_external(
                        "spector.tool", json.dumps({"name": observation.name, "status": observation.status,
                        "result": observation.result, "error": observation.error,
                        "approval_id": observation.approval_id}, ensure_ascii=False, default=str), max_chars=4000)))
                if waiting:
                    result = AgentResult(task_id, role, "awaiting_approval", response.content, tuple(observations), response.provider, response.model_name)
                    break
                if any(obs.status != "completed" for obs in observations):
                    result = AgentResult(task_id, role, "blocked", "", tuple(observations), response.provider, response.model_name)
                    break
        except Exception as exc:
            self.logs.record(component="spector.agent", action=role, status="failed", task_id=task_id,
                             details={"error_type": type(exc).__name__})
            self.events.publish(Event(event_type="spector.agent_failed", source="spector.agents",
                                      task_id=task_id, payload={"role": role, "error_type": type(exc).__name__}))
            raise
        self.logs.record(component="spector.agent", action=role, status=result.status, task_id=task_id,
                         details={"provider": result.provider, "model": result.model,
                                  "tool_calls": len(result.observations)})
        self.events.publish(Event(event_type="spector.agent_finished", source="spector.agents",
                                  task_id=task_id, payload={"role": role, "status": result.status}))
        return result

    def attach_background(self, runtime: BackgroundExecutionRuntime) -> None:
        self._background = runtime

        def handler(ctx):
            args = ctx.task.metadata.get("handler_args", {})
            ctx.check_cancelled()
            result = self.run(args["role"], args["prompt"], task_id=ctx.task.id,
                              campaign_id=args.get("campaign_id"))
            ctx.check_cancelled()
            if result.status != "completed":
                raise RuntimeError(f"Agent ended {result.status}")
            return {"answer": result.answer, "provider": result.provider, "model": result.model}

        runtime.register_handler("spector_agent_task", handler)

    def submit(self, role: str, prompt: str, *, campaign_id: str | None = None) -> Task:
        if self._background is None:
            raise RuntimeError("Spector background runtime is not attached")
        if not self.config.get().spector.enabled:
            raise RuntimeError("Spector is disabled")
        if role not in ROLES or not prompt.strip():
            raise ValueError("Invalid agent task")
        available = {tool.name: tool for tool in self.tools.list_tools()}
        if any(available[name].permission != PermissionLevel.P0 for name in self._capabilities[role]):
            raise ValueError("Background Spector tasks allow P0 tools only")
        task = Task(description=f"Spector {role}: {prompt[:120]}", origin="spector.agent")
        queued, _ = self._background.submit_task(task, handler_name="spector_agent_task",
            handler_args={"role": role, "prompt": prompt, "campaign_id": campaign_id}, recoverable=True,
            idempotent=True, pausable=True)
        return queued
