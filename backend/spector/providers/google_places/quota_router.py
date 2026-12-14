"""Intelligent Quota Router optimizing free-tier SKU selection and fallback."""

from __future__ import annotations

from typing import Any, Callable

from backend.contracts.common import BaseContract
from backend.spector.billing.google_places.quota_manager import QuotaManager
from backend.spector.billing.google_places.sku_resolver import GooglePlacesRequestSpec
from backend.spector.billing.google_places.zero_cost_gateway import (
    GatewayExecutionResult,
    ZeroCostGateway,
)

from .request_planner import GooglePlacesRequestPlanner


class RoutingPlan(BaseContract):
    """Chosen minimum-cost execution plan across Google Places SKUs or free fallbacks."""

    selected_sku: str | None = None
    use_free_fallback: bool = False
    reason: str
    requests: list[GooglePlacesRequestSpec] = []


class IntelligentQuotaRouter:
    """Select the lowest-cost compatible SKU and skip redundant Place Details calls."""

    def __init__(
        self,
        *,
        gateway: ZeroCostGateway,
        quota_manager: QuotaManager,
        planner: GooglePlacesRequestPlanner | None = None,
    ) -> None:
        self.gateway = gateway
        self.quota_manager = quota_manager
        self.planner = planner or GooglePlacesRequestPlanner()

    def _sku_available(self, billing_account_ref: str, sku_key: str) -> int | None:
        snap = self.quota_manager.snapshot(billing_account_ref)
        for item in snap["skus"]:
            if item["key"] == sku_key:
                return item["available"]
        return 0

    def plan_business_search(
        self,
        query: str,
        *,
        require_contact_fields: bool = True,
        search_id: str | None = None,
    ) -> RoutingPlan:
        """Choose cheapest SKU path; downgrade to Pro / IDs Only or free fallback if exhausted."""
        acct = self.gateway.config.billing_account_ref
        if not self.gateway.config.enabled or not self.gateway.config.licensing_authorized:
            return RoutingPlan(
                use_free_fallback=True,
                reason="google_places_disabled_or_unlicensed",
            )

        if require_contact_fields:
            ent_avail = self._sku_available(acct, "text_search_enterprise")
            if ent_avail is None or ent_avail > 0:
                req = self.planner.plan_text_search(query, need="enterprise", search_id=search_id)
                return RoutingPlan(
                    selected_sku="text_search_enterprise",
                    reason="single_text_search_enterprise_avoids_per_place_details",
                    requests=[req],
                )

        pro_avail = self._sku_available(acct, "text_search_pro")
        if pro_avail is None or pro_avail > 0:
            req = self.planner.plan_text_search(query, need="pro", search_id=search_id)
            return RoutingPlan(
                selected_sku="text_search_pro",
                reason="downgraded_to_text_search_pro_enterprise_exhausted",
                requests=[req],
            )

        # Fallback to IDs Only + Place Details Essentials/Free enrichment if Pro also exhausted
        req = self.planner.plan_text_search(query, need="ids_only", search_id=search_id)
        return RoutingPlan(
            selected_sku="text_search_ids_only",
            reason="downgraded_to_ids_only_unlimited",
            requests=[req],
        )

    @staticmethod
    def filter_places_needing_details(places: list[dict[str, Any]]) -> list[str]:
        """Avoid redundant Place Details when Text Search Enterprise already returned contacts."""
        pending_ids: list[str] = []
        for place in places:
            pid = str(place.get("id") or "").strip()
            if not pid:
                continue
            has_site = bool(place.get("websiteUri"))
            has_phone = bool(place.get("nationalPhoneNumber") or place.get("internationalPhoneNumber"))
            has_rating = place.get("rating") is not None
            if not (has_site and has_phone and has_rating):
                pending_ids.append(pid)
        return pending_ids

    def execute_search(
        self,
        query: str,
        *,
        require_contact_fields: bool = True,
        search_id: str | None = None,
        fallback_handler: Callable[[GooglePlacesRequestSpec, str], Any] | None = None,
    ) -> GatewayExecutionResult:
        plan = self.plan_business_search(
            query, require_contact_fields=require_contact_fields, search_id=search_id
        )
        if plan.use_free_fallback or not plan.requests:
            dummy_req = self.planner.plan_text_search(query, need="ids_only", search_id=search_id)
            payload = fallback_handler(dummy_req, plan.reason) if fallback_handler else None
            return GatewayExecutionResult(
                used_google_places=False,
                used_fallback=bool(fallback_handler),
                blocked_reason=plan.reason,
                payload=payload,
            )
        return self.gateway.execute(plan.requests[0], fallback_handler=fallback_handler)
