"""Cognitive entry point combining context, routed inference, and gated tools."""

from __future__ import annotations

import json
from dataclasses import dataclass

from backend.contracts.common import make_id
from backend.contracts.models import ModelMessage, ModelProfile
from backend.infrastructure.models.inference_runtime import InferenceRuntime
from backend.security.input_validation import isolate_external
from .context_engine import ContextEngine, ContextItem
from .evaluator import Evaluation, Evaluator
from .tool_use import ToolObservation, ToolRegistry


@dataclass(frozen=True)
class CognitiveResult:
    answer: str
    observations: tuple[ToolObservation, ...]
    evaluation: Evaluation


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
        for turn in range(max_tool_rounds + 1):
            response, _ = self.runtime.infer(request)
            if not response.tool_calls:
                errors = [obs.error for obs in observations if obs.error]
                evaluation = self.evaluator.evaluate(
                    response.content, criteria=criteria or [], tool_errors=errors
                )
                return CognitiveResult(response.content, tuple(observations), evaluation)
            if turn == max_tool_rounds:
                return CognitiveResult(
                    response.content,
                    tuple(observations),
                    Evaluation(False, "Tool round limit reached"),
                )
            awaiting_approval = False
            for call in response.tool_calls:
                fn_name = str(((call.get("function") or {}).get("name") or "")) if isinstance(call, dict) else ""
                observation = self.tools.execute(
                    call,
                    allowed_names=set(names),
                    task_id=resolved_task_id,
                    approval_id=(approvals or {}).get(fn_name),
                    specialist=specialist,
                )
                observations.append(observation)
                if observation.status == "awaiting_approval":
                    awaiting_approval = True
                record = {
                    "name": observation.name,
                    "status": observation.status,
                    "allowed": observation.allowed,
                    "result": observation.result,
                    "error": observation.error,
                    "action_ref": observation.action_ref,
                    "approval_id": observation.approval_id,
                    "evidence_id": observation.evidence_id,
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
