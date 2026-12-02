"""Proactive initiative proposal contract (Section 3.1 & 8.5)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field

from .common import BaseContract, make_id, utc_now
from .evidence import Evidence
from .policies import PermissionLevel


class InitiativeProposal(BaseContract):
    """Structured proposal generated from an observed discovery."""

    id: str = Field(default_factory=lambda: make_id("init"), min_length=1)
    discovery: str = Field(min_length=1)
    evidences: list[Evidence] = Field(min_length=1)
    relevance: float = Field(ge=0.0, le=1.0)
    potential_impact: str = Field(min_length=1)
    priority: Literal["low", "medium", "high", "critical"]
    recommended_action: str = Field(min_length=1)
    required_permission: PermissionLevel
    justification: str = Field(min_length=1)
    source_task_id: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
