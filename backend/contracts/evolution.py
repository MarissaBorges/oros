"""Self-evolution proposal contracts (Section 3.1 & 12)."""

from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import ConfigDict, Field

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
    VALIDATED = "validated"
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


class EvolutionChangeSet(BaseContract):
    """Immutable staged candidate and the exact baseline needed for rollback."""

    model_config = ConfigDict(
        extra="forbid",
        validate_assignment=True,
        str_strip_whitespace=False,
    )

    proposal_id: str = Field(min_length=1)
    target_path: str = Field(min_length=1)
    kind: str = Field(pattern=r"^(prompt|config|file)$")
    baseline_text: str
    candidate_text: str = Field(min_length=1)
    baseline_hash: str = Field(min_length=64, max_length=64)
    candidate_hash: str = Field(min_length=64, max_length=64)
    version_from: str | None = None
    version_to: str = Field(min_length=1)
    created_at: datetime = Field(default_factory=utc_now)
