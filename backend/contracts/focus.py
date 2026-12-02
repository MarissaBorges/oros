"""Focus objective and milestone contracts (Section 3.1 & 11.3)."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import Field

from .common import BaseContract, make_id, utc_now


class FocusStatus(str, Enum):
    """Lifecycle status of a user focus objective."""

    ACTIVE = "active"
    PAUSED = "paused"
    COMPLETED = "completed"
    ABANDONED = "abandoned"
    DEFERRED = "deferred"


class FocusStep(BaseContract):
    """Single actionable step within a FocusObjective."""

    title: str = Field(min_length=1)
    completed: bool = False
    notes: str = ""


class FocusObjective(BaseContract):
    """Tracked goal, deadline, steps, and priority change justifications."""

    id: str = Field(default_factory=lambda: make_id("foc"), min_length=1)
    description: str = Field(min_length=1)
    deadline: datetime | None = None
    priority: int = Field(default=3, ge=1, le=5)
    status: FocusStatus = FocusStatus.ACTIVE
    steps: list[FocusStep] = Field(default_factory=list)
    next_action: str = ""
    progress: float = Field(default=0.0, ge=0.0, le=100.0)
    blockers: list[str] = Field(default_factory=list)
    history: list[dict[str, Any]] = Field(default_factory=list)
    change_justifications: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
