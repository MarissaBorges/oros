"""Unified data contract and evidence semantics for business attributes."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import Field

from backend.contracts.common import BaseContract, utc_now


class FieldStatus(str, Enum):
    """Mandatory per-attribute epistemic states for SPECTOR BI."""

    VERIFIED = "VERIFIED"
    UNVERIFIED = "UNVERIFIED"
    NOT_FOUND = "NOT_FOUND"
    NOT_SEARCHED = "NOT_SEARCHED"
    UNAVAILABLE = "UNAVAILABLE"
    CONFLICTING = "CONFLICTING"
    ABSENCE_CONFIRMED = "ABSENCE_CONFIRMED"


STANDARD_COMPANY_FIELDS: tuple[str, ...] = (
    "legal_name",
    "trade_name",
    "cnpj",
    "website",
    "phone",
    "whatsapp",
    "email",
    "address",
    "city",
    "state",
    "coordinates",
    "category",
    "cnae_main",
    "company_size",
    "legal_nature",
    "tax_regime",
    "share_capital",
    "registration_status",
    "founded_at",
    "partners",
    "social_profiles",
    "rating",
    "reviews_count",
    "opening_hours",
)


class FieldEvidence(BaseContract):
    """Provenance record for a single observation supporting or refuting an attribute."""

    source: str = Field(min_length=1, max_length=120)
    provenance_family: str | None = None
    reference_date: str | None = None
    source_url: str | None = None
    retrieved_at: str = Field(default_factory=lambda: utc_now().isoformat())
    method: str = Field(min_length=1, max_length=120)
    observed_value: Any = None
    match_score: float = Field(default=1.0, ge=0.0, le=1.0)
    source_reliability: float = Field(default=0.7, ge=0.0, le=1.0)
    persistable: bool = True
    notes: str | None = None


class FieldConflict(BaseContract):
    """Preserved divergent value when sources disagree without silent overwriting."""

    value: Any
    normalized_value: str | None = None
    evidence: list[FieldEvidence] = Field(default_factory=list)


class FieldAttribute(BaseContract):
    """Per-attribute state, value, deterministic confidence, and provenance."""

    field: str = Field(min_length=1, max_length=120)
    value: Any = None
    status: FieldStatus = FieldStatus.NOT_SEARCHED
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    evidence: list[FieldEvidence] = Field(default_factory=list)
    conflicts: list[FieldConflict] = Field(default_factory=list)
    checked_sources: list[str] = Field(default_factory=list)
    updated_at: str = Field(default_factory=lambda: utc_now().isoformat())


class BusinessDossierAttributes(BaseContract):
    """Collection of per-attribute evidence states for a business entity."""

    attributes: dict[str, FieldAttribute] = Field(default_factory=dict)

    def get(self, field: str) -> FieldAttribute:
        """Return existing attribute or an explicit NOT_SEARCHED placeholder."""
        return self.attributes.get(field) or FieldAttribute(field=field)

    def set(self, attribute: FieldAttribute) -> None:
        """Store or replace an attribute slot by field name."""
        self.attributes[attribute.field] = attribute

    def ensure_standard_fields(self) -> BusinessDossierAttributes:
        """Populate any missing standard fields as NOT_SEARCHED (never NOT_FOUND)."""
        for field_name in STANDARD_COMPANY_FIELDS:
            if field_name not in self.attributes:
                self.attributes[field_name] = FieldAttribute(field=field_name)
        return self

    def to_dict(self) -> dict[str, Any]:
        """Serialize attributes as a JSON-compatible mapping keyed by field name."""
        return {
            key: attr.model_dump(mode="json")
            for key, attr in self.attributes.items()
        }

    def to_persistable_dict(self) -> dict[str, Any]:
        """Serialize attributes stripping non-persistable licensed source values."""
        from .evidence import filter_persistable_attributes

        return filter_persistable_attributes(self.to_dict())
