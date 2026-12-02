"""Self-evolution proposal contracts (Section 3.1 & 12)."""

from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import Field

from .common import BaseContract, make_id, utc_now
from .evidence import Evidence


class EvolutionCategory(str, Enum):
    """Feedback categories from Section 12.3."""

    PREFERENCE = "preference"
    FACTUAL_CORRECTION = "factual_correction"
    BEHAVIORAL = "behavioral"
    NEW_CAPABILITY = "new_capability"
    ARCHITECTURAL = "architectural"


class EvolutionStatus(str, Enum):
    """Lifecycle states for a proposed system evolution."""

    PROPOSED = "proposed"
    AWAITING_APPROVAL = "awaiting_approval"
    APPROVED = "approved"
    TESTING = "testing"
    APPLIED = "applied"
    REJECTED = "rejected"
    ROLLED_BACK = "rolled_back"


class EvolutionProposal(BaseContract):
    """Auditable change proposal with validation evidence and rollback versions."""

    id: str = Field(default_factory=lambda: make_id("evo"), min_length=1)
    category: EvolutionCategory
    feedback_summary: str = Field(min_length=1)
    hypothesis: str = Field(min_length=1)
    target_components: list[str] = Field(default_factory=list)
    target_files: list[str] = Field(default_factory=list)
    requires_approval: bool = True
    status: EvolutionStatus = EvolutionStatus.PROPOSED
    version_from: str | None = None
    version_to: str | None = None
    justification: str = Field(min_length=1)
    evidences: list[Evidence] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
