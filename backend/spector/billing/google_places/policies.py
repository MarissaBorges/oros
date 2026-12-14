"""Fail-closed financial policies, catalog validation, and alert thresholds."""

from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import yaml
from pydantic import Field

from backend.contracts.common import BaseContract

DEFAULT_CATALOG_PATH = Path(__file__).resolve().parent / "sku_catalog.yaml"

BASELINE_FREE_LIMITS: dict[str, int | None] = {
    "autocomplete_requests": 10000,
    "autocomplete_session_usage": None,
    "place_details_ids_only": None,
    "place_details_essentials": 10000,
    "text_search_ids_only": None,
    "nearby_search_pro": 5000,
    "place_details_pro": 5000,
    "text_search_pro": 5000,
    "nearby_search_enterprise": 1000,
    "place_details_enterprise": 1000,
    "text_search_enterprise": 1000,
    "nearby_search_enterprise_atmosphere": 1000,
    "place_details_enterprise_atmosphere": 1000,
    "text_search_enterprise_atmosphere": 1000,
    "place_details_photos": 1000,
}


class ZeroCostBlockedError(RuntimeError):
    """Base error raised when fail-closed zero-cost policy blocks a Google Places request."""


class FieldMaskPolicyError(ZeroCostBlockedError):
    """Raised on wildcard, unknown, empty, or legacy API requests."""


class QuotaExhaustedError(ZeroCostBlockedError):
    """Raised when monthly, daily, minute, or per-search quota is exhausted."""


class CatalogExpiredError(ZeroCostBlockedError):
    """Raised when the SKU catalog is expired, unknown, or shows unexpected pricing drift."""


class DirectTransportAccessError(ZeroCostBlockedError):
    """Raised when code attempts to call GooglePlacesTransport directly bypassing ZeroCostGateway."""


class LicensingNotAuthorizedError(ZeroCostBlockedError):
    """Raised when Google Places prospecting is not authorized by licensing/config."""


class FinancialCircuitOpenError(ZeroCostBlockedError):
    """Raised when financial circuit breaker is open (detected cost, discrepancy, or DB error)."""


class CatalogEntry(BaseContract):
    key: str
    sku_id: str
    display_name: str
    endpoint: str
    category: str
    monthly_free_limit: int | None = None
    internal_monthly_limit: int | None = None
    daily_default_limit: int = 30
    minute_limit: int = 15
    safety_margin: float = 0.05
    allow_paid_overage: bool = False
    currency: str = "USD"
    price_per_1000_after_free: float = 0.0
    billing_unit: str = "request"
    special_conditions: str = ""
    verified_at: str
    doc_url: str
    enabled: bool = True


class SKUCatalog(BaseContract):
    catalog_version: str
    verified_at: str
    doc_url: str
    skus: dict[str, CatalogEntry] = Field(default_factory=dict)
    adjacent_disabled_services: dict[str, dict[str, Any]] = Field(default_factory=dict)

    @classmethod
    def load(cls, path: Path | None = None) -> SKUCatalog:
        target = Path(path or DEFAULT_CATALOG_PATH)
        raw = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
        skus_raw = raw.get("skus") or {}
        entries: dict[str, CatalogEntry] = {}
        for key, item in skus_raw.items():
            entries[key] = CatalogEntry.model_validate({"key": key, **item})
        return cls(
            catalog_version=str(raw.get("catalog_version") or ""),
            verified_at=str(raw.get("verified_at") or ""),
            doc_url=str(raw.get("doc_url") or ""),
            skus=entries,
            adjacent_disabled_services=dict(raw.get("adjacent_disabled_services") or {}),
        )

    def get_sku(self, key: str) -> CatalogEntry:
        entry = self.skus.get(key)
        if entry is None:
            raise CatalogExpiredError(f"Unknown Google Places SKU: {key}")
        if not entry.enabled or entry.allow_paid_overage:
            raise ZeroCostBlockedError(f"SKU disabled or overage forbidden: {key}")
        return entry

    def validate_freshness_and_limits(
        self,
        *,
        today: date | None = None,
        max_age_days: int = 90,
        expected_free_limits: dict[str, int | None] | None = None,
        sku_key: str | None = None,
    ) -> None:
        """Fail-closed validation against stale catalog or unexpected Google free-tier changes."""
        ref_date = today or datetime.now(timezone.utc).date()
        keys_to_check = [sku_key] if sku_key else list(self.skus.keys())
        baselines = expected_free_limits if expected_free_limits is not None else BASELINE_FREE_LIMITS

        for key in keys_to_check:
            entry = self.get_sku(key)
            try:
                ver_date = date.fromisoformat(entry.verified_at)
            except ValueError as exc:
                raise CatalogExpiredError(f"Invalid verified_at date for {key}") from exc
            if (ref_date - ver_date).days > max_age_days:
                raise CatalogExpiredError(
                    f"SKU catalog entry '{key}' expired (verified_at={entry.verified_at})"
                )
            if key in baselines and entry.monthly_free_limit != baselines[key]:
                raise CatalogExpiredError(
                    f"Free limit changed unexpectedly for '{key}': "
                    f"expected={baselines[key]} actual={entry.monthly_free_limit}"
                )


def compute_alert_level(consumed_total: int, internal_limit: int | None) -> dict[str, Any]:
    """Return quota usage percentage and operational alert policy level."""
    if internal_limit is None:
        return {"percent": 0.0, "level": "unlimited", "action": "normal"}
    if internal_limit <= 0:
        return {"percent": 100.0, "level": "blocked", "action": "absolute_block"}
    pct = round((consumed_total / internal_limit) * 100.0, 1)
    if consumed_total >= internal_limit:
        return {"percent": min(100.0, pct), "level": "blocked", "action": "absolute_block"}
    if pct >= 90.0:
        return {"percent": pct, "level": "critical", "action": "reserve_relevant_enrichment"}
    if pct >= 75.0:
        return {"percent": pct, "level": "warning", "action": "prefer_cheaper_skus"}
    if pct >= 50.0:
        return {"percent": pct, "level": "info", "action": "informative_alert"}
    return {"percent": pct, "level": "normal", "action": "normal"}
