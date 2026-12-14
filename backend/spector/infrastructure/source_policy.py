"""Source licensing, persistence, and export policy enforcement."""

from __future__ import annotations

from typing import Any

from backend.spector.business.evidence import (
    filter_persistable_attributes,
    is_source_persistable,
)

ATTRIBUTION_REQUIRED_SOURCES = frozenset({"openstreetmap", "google_places"})


class SourcePolicy:
    """Centralizes licensing constraints for persistence, export, and attribution."""

    @staticmethod
    def is_persistable(source: str, field: str | None = None) -> bool:
        return is_source_persistable(source, field)

    @staticmethod
    def is_exportable(source: str, field: str | None = None) -> bool:
        return is_source_persistable(source, field)

    @staticmethod
    def requires_attribution(source: str) -> bool:
        return (source or "").strip().casefold() in ATTRIBUTION_REQUIRED_SOURCES

    @staticmethod
    def strip_restricted_fields(raw_attributes: dict[str, Any]) -> dict[str, Any]:
        return filter_persistable_attributes(raw_attributes)
