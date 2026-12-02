"""Operational evidence contract (Section 3.1 & 7.2)."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import Field, model_validator

from .common import BaseContract, make_id, utc_now


class EvidenceType(str, Enum):
    """Categories of verifiable execution evidence."""

    LOG = "log"
    TOOL_OUTPUT = "tool_output"
    FILE_MODIFICATION = "file_modification"
    TEST_RESULT = "test_result"
    EXTERNAL_CONFIRMATION = "external_confirmation"
    SYSTEM_OBSERVATION = "system_observation"


class Evidence(BaseContract):
    """Verifiable evidence linking an action/task to an observed outcome."""

    id: str = Field(default_factory=lambda: make_id("ev"), min_length=1)
    task_id: str | None = None
    action_ref: str | None = None
    evidence_type: EvidenceType
    source: str = Field(min_length=1)
    observed_result: str = Field(min_length=1)
    timestamp: datetime = Field(default_factory=utc_now)
    artifact_ref: str | None = None
    reliability: float = Field(default=1.0, ge=0.0, le=1.0)
    verified_by_system: bool = True
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _require_task_or_action_ref(self) -> "Evidence":
        if not self.task_id and not self.action_ref:
            raise ValueError("Evidence requires at least one of task_id or action_ref")
        return self
