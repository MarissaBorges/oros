"""Common helpers and strict Pydantic v2 base contract for O.R.O.S."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict


def utc_now() -> datetime:
    """Return a timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


def make_id(prefix: str) -> str:
    """Generate a deterministic-prefix unique identifier."""
    clean = prefix.strip("_") or "id"
    return f"{clean}_{uuid.uuid4().hex[:16]}"


class BaseContract(BaseModel):
    """Strict immutable-schema contract shared across all O.R.O.S. layers."""

    model_config = ConfigDict(
        extra="forbid",
        validate_assignment=True,
        str_strip_whitespace=True,
    )
