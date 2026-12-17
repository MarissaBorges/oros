"""Cognitive entry point combining context, routed inference, and gated tools."""

from __future__ import annotations

import json
from contextlib import nullcontext
from dataclasses import dataclass
from typing import Any

from backend.contracts.common import make_id
from backend.contracts.models import ModelMessage, ModelProfile
from backend.infrastructure.models.inference_runtime import InferenceRuntime
from backend.observability.tracing import get_active_tracer
from backend.security.input_validation import isolate_external
from .context_engine import ContextEngine, ContextItem
from .evaluator import Evaluation, Evaluator
from .tool_use import ToolObservation, ToolRegistry


@dataclass(frozen=True)
class CognitiveResult:
    answer: str
    observations: tuple[ToolObservation, ...]
    evaluation: Evaluation
    routing_decision: dict[str, Any] | None = None
    usage: dict[str, Any] | None = None
    model_name: str | None = None
    provider_name: str | None = None


class CognitiveEngine:
    def __init__(
        self,
        runtime: InferenceRuntime,
        context: ContextEngine,
        tools: ToolRegistry,
        evaluator: Evaluator | None = None,
    ) -> None:
        self.runtime = runtime
        self.context = context
        self.tools = tools
        self.evaluator = evaluator or Evaluator()

    def answer(
        self,
        message: str,
        *,
        profile: ModelProfile = ModelProfile.GENERAL,
        history: list[ModelMessage] | None = None,
        context: list[ContextItem] | None = None,
        enabled_tools: list[str] | None = None,
        criteria: list[str] | None = None,
        max_tool_rounds: int = 2,
        task_id: str | None = None,
        specialist: str | None = None,
        approvals: dict[str, str] | None = None,
    ) -> CognitiveResult:
        if not 0 <= max_tool_rounds <= 5:
            raise ValueError("Invalid tool round budget")
        names = enabled_tools or []
        resolved_task_id = (task_id or "").strip() or make_id("cogtask")
        request = self.context.build_request(
            message, profile=profile, history=history or [], context=context or []
        )
        request.tools = self.tools.schemas(names)
        observations: list[ToolObservation] = []
        tracer = get_active_tracer()
        last_decision: dict[str, Any] | None = None
        last_model: str | None = None
        last_provider: str | None = None
        agg_usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
        for turn in range(max_tool_rounds + 1):
            response, decision = self.runtime.infer(request)
            if decision is not None:
                last_decision = decision.model_dump(mode="json") if hasattr(decision, "model_dump") else dict(decision)
                last_model = getattr(decision, "model_name", None) or response.model_name
                last_provider = getattr(decision, "provider_name", None) or response.provider
            if getattr(response, "usage", None) is not None:
                agg_usage["prompt_tokens"] += int(getattr(response.usage, "prompt_tokens", 0) or 0)
                agg_usage["completion_tokens"] += int(getattr(response.usage, "completion_tokens", 0) or 0)
                agg_usage["total_tokens"] += int(getattr(response.usage, "total_tokens", 0) or 0)
            if not response.tool_calls:
                errors = [obs.error for obs in observations if obs.error]
                evaluation = self.evaluator.evaluate(
                    response.content, criteria=criteria or [], tool_errors=errors
                )
                return CognitiveResult(
                    response.content,
                    tuple(observations),
                    evaluation,
                    routing_decision=last_decision,
                    usage=agg_usage,
                    model_name=last_model,
                    provider_name=last_provider,
                )
            if turn == max_tool_rounds:
                return CognitiveResult(
                    response.content,
                    tuple(observations),
                    Evaluation(False, "Tool round limit reached"),
                    routing_decision=last_decision,
                    usage=agg_usage,
                    model_name=last_model,
                    provider_name=last_provider,
                )
            awaiting_approval = False
            for call in response.tool_calls:
                fn_name = str(((call.get("function") or {}).get("name") or "")) if isinstance(call, dict) else ""
                call_id = str(call.get("id") or "") if isinstance(call, dict) else ""
                fn_args = ((call.get("function") or {}).get("arguments") or {}) if isinstance(call, dict) else {}
                span_cm = (
                    tracer.span(
                        f"tool.{fn_name or 'unknown'}",
                        component="cognition.tool_use",
                        task_id=resolved_task_id,
                        tool_call_id=call_id or None,
                        attributes={"tool_name": fn_name, "arguments": fn_args},
                    )
                    if tracer is not None
                    else nullcontext(None)
                )
                with span_cm as tool_span:
                    observation = self.tools.execute(
                        call,
                        allowed_names=set(names),
                        task_id=resolved_task_id,
                        approval_id=(approvals or {}).get(fn_name),
                        specialist=specialist,
                    )
                    if isinstance(tool_span, dict):
                        tool_span["approval_id"] = observation.approval_id
                        tool_span["status"] = "error" if observation.status == "failed" else (
                            "awaiting_approval" if observation.status == "awaiting_approval" else "ok"
                        )
                        tool_span["attributes"].update({
                            "allowed": observation.allowed,
                            "execution_status": observation.status,
                            "verification_status": observation.verification_status,
                            "observed_effect": observation.observed_effect,
                            "action_ref": observation.action_ref,
                            "approval_id": observation.approval_id,
                            "evidence_id": observation.evidence_id,
                            "raw_result": observation.result,
                            "error": observation.error,
                        })
                observations.append(observation)
                if observation.status == "awaiting_approval":
                    awaiting_approval = True
                record = {
                    "name": observation.name,
                    "status": observation.status,
                    "allowed": observation.allowed,
                    "verification_status": observation.verification_status,
                    "observed_effect": observation.observed_effect,
                    "result": observation.result,
                    "error": observation.error,
                    "action_ref": observation.action_ref,
                    "approval_id": observation.approval_id,
                    "evidence_id": observation.evidence_id,
                    **(
                        {
                            "instruction": (
                                f"Tool '{observation.name}' IS available and queued for operator approval "
                                f"(approval_id={observation.approval_id}). Inform the user it awaits approval in Tasks; "
                                "do NOT claim you lack access to the tool or that it already executed."
                            )
                        }
                        if observation.status == "awaiting_approval"
                        else {}
                    ),
                }
                request.messages.append(
                    ModelMessage(
                        role="user",
                        content="Tool observation data: "
                        + isolate_external(
                            "tool.result",
                            json.dumps(record, ensure_ascii=False, default=str),
                            max_chars=4000,
                        ),
                    )
                )
            if awaiting_approval:
                # Prevent retrying an unapproved action in the same turn; let the model report approval_id.
                request.tools = []
        raise AssertionError("Unreachable tool loop")
