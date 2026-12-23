"""Normalized status and item contracts for external data integrations."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import Field

from .common import BaseContract, utc_now


class IntegrationState(StrEnum):
    AVAILABLE = "available"
    STALE = "stale"
    UNAVAILABLE = "unavailable"
    UNAUTHORIZED = "unauthorized"
    RATE_LIMITED = "rate_limited"
    ERROR = "error"


class IntegrationStatus(BaseContract):
    provider: str = Field(min_length=1)
    state: IntegrationState
    source: str | None = None
    collected_at: datetime | None = None
    valid_until: datetime | None = None
    cached: bool = False
    checked_at: datetime = Field(default_factory=utc_now)
    error_code: str | None = None
    authorization_required: bool = False


class NewsItem(BaseContract):
    id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    source: str = Field(min_length=1)
    url: str = Field(min_length=1)
    summary: str | None = None
    category: str | None = None
    published_at: datetime | None = None
    collected_at: datetime = Field(default_factory=utc_now)
    image_url: str | None = None
    relevance: float | None = Field(default=None, ge=0, le=1)
    selection_reason: str | None = None
    newsletter_id: str | None = None
    kind: str | None = None
    source_type: str | None = None
    original_url: str | None = None
    sender: str | None = None
    message_id: str | None = None
    labels: list[str] = Field(default_factory=list)
    destinations: list[str] = Field(default_factory=list)
    technology_availability: str | None = None
    license: str | None = None
    practical_impact: str | None = None
    oros_applicability: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
