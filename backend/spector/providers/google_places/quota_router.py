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

    def _check_operational_gate(self) -> str | None:
        cfg = self.gateway.config
        if not cfg.enabled or not cfg.licensing_authorized:
            return "google_places_disabled_or_unlicensed"
        if cfg.billing.require_exclusive_billing_declaration and not cfg.exclusive_billing_declared:
            return "google_places_exclusive_billing_not_declared"
        return None

    def plan_business_search(
        self,
        query: str,
        *,
        require_contact_fields: bool = True,
        search_id: str | None = None,
    ) -> RoutingPlan:
        """Choose cheapest SKU path; downgrade to Pro / IDs Only or free fallback if exhausted."""
        acct = self.gateway.config.billing_account_ref
        if gate_reason := self._check_operational_gate():
            return RoutingPlan(
                use_free_fallback=True,
                reason=gate_reason,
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

    def plan_nearby_search(
        self,
        lat: float,
        lon: float,
        *,
        radius_meters: float = 15000.0,
        included_types: list[str] | None = None,
        require_contact_fields: bool = True,
        search_id: str | None = None,
    ) -> RoutingPlan:
        """Choose cheapest Nearby Search SKU or fall back when exhausted/disabled."""
        acct = self.gateway.config.billing_account_ref
        if gate_reason := self._check_operational_gate():
            return RoutingPlan(
                use_free_fallback=True,
                reason=gate_reason,
            )

        if require_contact_fields:
            ent_avail = self._sku_available(acct, "nearby_search_enterprise")
            if ent_avail is None or ent_avail > 0:
                req = self.planner.plan_nearby_search(
                    lat=lat,
                    lon=lon,
                    radius_meters=radius_meters,
                    included_types=included_types,
                    need="enterprise",
                    search_id=search_id,
                )
                return RoutingPlan(
                    selected_sku="nearby_search_enterprise",
                    reason="nearby_search_enterprise_preferred",
                    requests=[req],
                )

        pro_avail = self._sku_available(acct, "nearby_search_pro")
        if pro_avail is None or pro_avail > 0:
            req = self.planner.plan_nearby_search(
                lat=lat,
                lon=lon,
                radius_meters=radius_meters,
                included_types=included_types,
                need="pro",
                search_id=search_id,
            )
            return RoutingPlan(
                selected_sku="nearby_search_pro",
                reason="downgraded_to_nearby_search_pro_enterprise_exhausted",
                requests=[req],
            )

        return RoutingPlan(
            use_free_fallback=True,
            reason="nearby_search_quota_exhausted",
        )

    def plan_place_details(
        self,
        place_id: str,
        *,
        include_reviews: bool = False,
        search_id: str | None = None,
    ) -> RoutingPlan:
        """Choose cheapest Place Details SKU, enabling Atmosphere only when explicitly allowed."""
        acct = self.gateway.config.billing_account_ref
        if gate_reason := self._check_operational_gate():
            return RoutingPlan(
                use_free_fallback=True,
                reason=gate_reason,
            )

        if include_reviews and self.gateway.config.requests.auto_fetch_reviews:
            atm_avail = self._sku_available(acct, "place_details_enterprise_atmosphere")
            if atm_avail is None or atm_avail > 0:
                req = self.planner.plan_place_details(
                    place_id, need="enterprise_atmosphere", search_id=search_id
                )
                return RoutingPlan(
                    selected_sku="place_details_enterprise_atmosphere",
                    reason="place_details_enterprise_atmosphere_reviews_authorized",
                    requests=[req],
                )

        for sku_key, need in (
            ("place_details_enterprise", "enterprise"),
            ("place_details_pro", "pro"),
            ("place_details_essentials", "essentials"),
            ("place_details_ids_only", "ids_only"),
        ):
            avail = self._sku_available(acct, sku_key)
            if avail is None or avail > 0:
                req = self.planner.plan_place_details(place_id, need=need, search_id=search_id)
                return RoutingPlan(
                    selected_sku=sku_key,
                    reason=f"selected_{sku_key}",
                    requests=[req],
                )

        return RoutingPlan(
            use_free_fallback=True,
            reason="place_details_quota_exhausted",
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

    def execute_nearby_search(
        self,
        lat: float,
        lon: float,
        *,
        radius_meters: float = 15000.0,
        included_types: list[str] | None = None,
        require_contact_fields: bool = True,
        search_id: str | None = None,
        fallback_handler: Callable[[GooglePlacesRequestSpec, str], Any] | None = None,
    ) -> GatewayExecutionResult:
        plan = self.plan_nearby_search(
            lat,
            lon,
            radius_meters=radius_meters,
            included_types=included_types,
            require_contact_fields=require_contact_fields,
            search_id=search_id,
        )
        if plan.use_free_fallback or not plan.requests:
            dummy_req = self.planner.plan_nearby_search(
                lat=lat,
                lon=lon,
                radius_meters=radius_meters,
                included_types=included_types,
                need="pro",
                search_id=search_id,
            )
            payload = fallback_handler(dummy_req, plan.reason) if fallback_handler else None
            return GatewayExecutionResult(
                used_google_places=False,
                used_fallback=bool(fallback_handler),
                blocked_reason=plan.reason,
                payload=payload,
            )
        return self.gateway.execute(plan.requests[0], fallback_handler=fallback_handler)

    def execute_place_details(
        self,
        place_id: str,
        *,
        include_reviews: bool = False,
        search_id: str | None = None,
        fallback_handler: Callable[[GooglePlacesRequestSpec, str], Any] | None = None,
    ) -> GatewayExecutionResult:
        plan = self.plan_place_details(
            place_id, include_reviews=include_reviews, search_id=search_id
        )
        if plan.use_free_fallback or not plan.requests:
            dummy_req = self.planner.plan_place_details(place_id, need="ids_only", search_id=search_id)
            payload = fallback_handler(dummy_req, plan.reason) if fallback_handler else None
            return GatewayExecutionResult(
                used_google_places=False,
                used_fallback=bool(fallback_handler),
                blocked_reason=plan.reason,
                payload=payload,
            )
        return self.gateway.execute(plan.requests[0], fallback_handler=fallback_handler)
