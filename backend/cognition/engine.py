"""Cognitive entry point combining context, routed inference, and gated tools."""

from __future__ import annotations

import json
from dataclasses import dataclass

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
    def __init__(self, runtime: InferenceRuntime, context: ContextEngine, tools: ToolRegistry, evaluator: Evaluator | None = None) -> None:
        self.runtime = runtime
        self.context = context
        self.tools = tools
        self.evaluator = evaluator or Evaluator()

    def answer(self, message: str, *, profile: ModelProfile = ModelProfile.GENERAL,
               history: list[ModelMessage] | None = None, context: list[ContextItem] | None = None,
               enabled_tools: list[str] | None = None, criteria: list[str] | None = None,
               max_tool_rounds: int = 2) -> CognitiveResult:
        if not 0 <= max_tool_rounds <= 5:
            raise ValueError("Invalid tool round budget")
        names = enabled_tools or []
        request = self.context.build_request(message, profile=profile, history=history or [], context=context or [])
        request.tools = self.tools.schemas(names)
        observations: list[ToolObservation] = []
        for turn in range(max_tool_rounds + 1):
            response, _ = self.runtime.infer(request)
            if not response.tool_calls:
                errors = [obs.error for obs in observations if obs.error]
                evaluation = self.evaluator.evaluate(response.content, criteria=criteria or [], tool_errors=errors)
                return CognitiveResult(response.content, tuple(observations), evaluation)
            if turn == max_tool_rounds:
                return CognitiveResult(response.content, tuple(observations), Evaluation(False, "Tool round limit reached"))
            for call in response.tool_calls:
                observation = self.tools.execute(call, allowed_names=set(names))
                observations.append(observation)
                record = {"name": observation.name, "allowed": observation.allowed,
                          "result": observation.result, "error": observation.error}
                request.messages.append(ModelMessage(role="user", content="Tool observation data: " + isolate_external(
                    "tool.result", json.dumps(record, ensure_ascii=False, default=str), max_chars=4000,
                )))
        raise AssertionError("Unreachable tool loop")
