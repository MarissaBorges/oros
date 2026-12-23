"""Validated EVT-02 event, module, execution, and presentation contracts."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import Field, model_validator

from .common import BaseContract, utc_now

ModuleAvailability = Literal[
    "available", "not_configured", "unauthorized", "unavailable", "empty", "stale", "failed", "rate_limited",
]
DataCompleteness = Literal["complete", "partial"]


class EventModule(BaseContract):
    id: str = Field(min_length=1, max_length=80, pattern=r"^[a-z][a-z0-9_]*$")
    enabled: bool = True
    config: dict[str, Any] = Field(default_factory=dict, max_length=32)
    depends_on: list[str] = Field(default_factory=list, max_length=32)
    timeout_seconds: int = Field(default=30, ge=1, le=600)


class EventDefinition(BaseContract):
    id: str = Field(min_length=1, max_length=120, pattern=r"^[a-z][a-z0-9_]*$")
    name: str = Field(min_length=1, max_length=120)
    enabled: bool = True
    modules: list[EventModule] = Field(min_length=1, max_length=32)
    failure_policy: Literal["continue", "fail_fast"] = "continue"
    max_concurrency: int = Field(default=3, ge=1, le=8)
    timeout_seconds: int = Field(default=300, ge=1, le=1800)
    version: int = Field(default=1, ge=1)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def validate_sequence(self) -> "EventDefinition":
        ids = [module.id for module in self.modules]
        if len(ids) != len(set(ids)):
            raise ValueError("An event cannot repeat a module id")
        for module in self.modules:
            if any(dep not in ids for dep in module.depends_on):
                raise ValueError(f"Module '{module.id}' depends on an unknown module")
            if module.id in module.depends_on:
                raise ValueError(f"Module '{module.id}' cannot depend on itself")
        dependencies = {item.id: set(item.depends_on) for item in self.modules}
        visiting: set[str] = set()
        visited: set[str] = set()

        def visit(module_id: str) -> None:
            if module_id in visiting:
                raise ValueError("Event module dependencies cannot contain a cycle")
            if module_id in visited:
                return
            visiting.add(module_id)
            for dependency in dependencies[module_id]:
                visit(dependency)
            visiting.remove(module_id)
            visited.add(module_id)

        for module_id in dependencies:
            visit(module_id)
        return self


class ModuleResult(BaseContract):
    module_id: str
    status: Literal["pending", "running", "completed", "unavailable", "failed", "cancelled", "skipped", "indeterminate"]
    availability: ModuleAvailability | None = None
    data_completeness: DataCompleteness = "complete"
    data_schema_version: int = Field(default=1, ge=1)
    data: dict[str, Any] = Field(default_factory=dict)
    narration: list[dict[str, str]] = Field(default_factory=list)
    sources: list[dict[str, Any]] = Field(default_factory=list)
    external_calls: list[dict[str, Any]] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    latency_ms: float = Field(default=0, ge=0)
    tokens_used: int = Field(default=0, ge=0)
    cache_hit: bool = False
    started_at: datetime = Field(default_factory=utc_now)
    finished_at: datetime = Field(default_factory=utc_now)


class PresentationScene(BaseContract):
    id: str
    type: str
    module_id: str
    status: str
    availability: ModuleAvailability | None = None
    data_completeness: DataCompleteness = "complete"
    data_schema_version: int = Field(default=1, ge=1)
    data: dict[str, Any] = Field(default_factory=dict)
    narration: list[dict[str, str]] = Field(default_factory=list)
    semantic_markers: list[dict[str, Any]] = Field(default_factory=list)
    sources: list[dict[str, Any]] = Field(default_factory=list)
    external_calls: list[dict[str, Any]] = Field(default_factory=list)
    timestamp: datetime = Field(default_factory=utc_now)
    errors: list[str] = Field(default_factory=list)


class PresentationPayload(BaseContract):
    schema_version: Literal[1] = 1
    event_id: str
    execution_id: str
    activation_id: str
    trace_id: str
    status: Literal["pending", "running", "ready", "partial", "failed", "cancelled", "completed"]
    scenes: list[PresentationScene] = Field(default_factory=list)
    modules: list[ModuleResult] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime

