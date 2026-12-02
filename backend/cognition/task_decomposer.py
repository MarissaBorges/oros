"""Validate model-proposed task decomposition before orchestration."""

from __future__ import annotations

from pydantic import Field, model_validator

from backend.contracts.common import BaseContract
from backend.contracts.models import ModelMessage, ModelRequest
from backend.infrastructure.models.inference_runtime import InferenceRuntime
from backend.security.input_validation import EXTERNAL_DATA_RULE, isolate_external


class PlanStep(BaseContract):
    id: str = Field(min_length=1)
    objective: str = Field(min_length=1)
    inputs: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    expected_result: str = Field(min_length=1)
    completion_criteria: list[str] = Field(min_length=1)
    tools: list[str] = Field(default_factory=list)


class TaskPlan(BaseContract):
    steps: list[PlanStep] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def validate_dependencies(self) -> "TaskPlan":
        seen: set[str] = set()
        for step in self.steps:
            if step.id in seen or any(dep not in seen for dep in step.dependencies):
                raise ValueError("Plan steps must be unique and topologically ordered")
            seen.add(step.id)
        return self


class TaskDecomposer:
    def __init__(self, runtime: InferenceRuntime) -> None:
        self._runtime = runtime

    def decompose(self, goal: str, *, context: str = "") -> TaskPlan:
        if not goal.strip():
            raise ValueError("Goal is required")
        request = ModelRequest(
            messages=[ModelMessage(role="system", content="Propose a concise plan as JSON. Do not execute tools. " + EXTERNAL_DATA_RULE),
                      ModelMessage(role="user", content=f"Goal: {goal}\nExternal context: {isolate_external('task.context', context, max_chars=3000)}")],
            response_schema=TaskPlan.model_json_schema(),
            metadata={"complexity": "high", "task_kind": "planning"},
        )
        response, _ = self._runtime.infer(request)
        return TaskPlan.model_validate(response.structured_output)
