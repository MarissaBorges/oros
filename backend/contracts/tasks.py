"""Task and TaskState contracts (Section 3.1)."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import Field, model_validator

from .common import BaseContract, make_id, utc_now
from .evidence import Evidence
from .policies import PermissionLevel


class TaskState(str, Enum):
    """Minimum execution states defined in Section 3.1."""

    CREATED = "created"
    QUEUED = "queued"
    PLANNING = "planning"
    AWAITING_APPROVAL = "awaiting_approval"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    PARTIALLY_COMPLETED = "partially_completed"
    FAILED = "failed"
    BLOCKED = "blocked"
    CANCELLED = "cancelled"


class Task(BaseContract):
    """Executable task contract with mandatory evidence for completion."""

    id: str = Field(default_factory=lambda: make_id("tsk"), min_length=1)
    description: str = Field(min_length=1)
    origin: str = Field(min_length=1)
    priority: int = Field(default=3, ge=1, le=5)
    dependencies: list[str] = Field(default_factory=list)
    required_resources: dict[str, Any] = Field(default_factory=dict)
    required_permissions: list[PermissionLevel] = Field(
        default_factory=lambda: [PermissionLevel.P0]
    )
    deadline: datetime | None = None
    state: TaskState = TaskState.CREATED
    result: dict[str, Any] | None = None
    evidences: list[Evidence] = Field(default_factory=list)
    parent_task_id: str | None = None
    session_id: str | None = None
    correlation_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def _require_evidence_when_completed(self) -> "Task":
        if self.state == TaskState.COMPLETED and len(self.evidences) == 0:
            raise ValueError(
                "Completed tasks require at least one supporting Evidence record"
            )
        return self
