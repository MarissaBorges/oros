"""Mandatory Zero-Cost Gateway enforcing licensing, catalog, reservation, and fallback."""

from __future__ import annotations

from datetime import date
from typing import Any, Callable

from backend.config.schema import GooglePlacesConfig
from backend.contracts.common import BaseContract

from .policies import (
    CatalogExpiredError,
    LicensingNotAuthorizedError,
    SKUCatalog,
    ZeroCostBlockedError,
)
from .quota_manager import QuotaManager, QuotaReservation
from .sku_resolver import GooglePlacesRequestSpec, ResolvedSKU, SKUResolver

_GATEWAY_AUTH_TOKEN = object()


def _verify_gateway_token(token: object) -> bool:
    return token is _GATEWAY_AUTH_TOKEN


class GatewayExecutionResult(BaseContract):
    used_google_places: bool
    used_fallback: bool
    sku_key: str | None = None
    reservation_id: str | None = None
    blocked_reason: str | None = None
    payload: Any = None


class ZeroCostGateway:
    """Single authorized gateway for all Google Places API calls."""

    def __init__(
        self,
        *,
        config: GooglePlacesConfig,
        quota_manager: QuotaManager,
        transport: Any,
        credential_getter: Callable[[], str | None],
        catalog: SKUCatalog | None = None,
        sku_resolver: SKUResolver | None = None,
        expected_free_limits: dict[str, int | None] | None = None,
    ) -> None:
        self.config = config
        self.quota_manager = quota_manager
        self.transport = transport
        self.credential_getter = credential_getter
        self.catalog = catalog or quota_manager.catalog
        self.sku_resolver = sku_resolver or SKUResolver()
        self.expected_free_limits = expected_free_limits

    def _validate_policy_and_auth(self, resolved: ResolvedSKU, *, today: date | None = None) -> str:
        if not self.config.enabled:
            raise ZeroCostBlockedError("google_places_disabled")
        if not self.config.licensing_authorized:
            raise LicensingNotAuthorizedError("google_places_licensing_not_authorized")
        if (
            self.config.billing.require_exclusive_billing_declaration
            and not self.config.exclusive_billing_declared
        ):
            raise ZeroCostBlockedError("google_places_exclusive_billing_not_declared")
        if self.config.billing.allow_paid_overage:
            raise ZeroCostBlockedError("paid_overage_forbidden")

        api_key = (self.credential_getter() or "").strip()
        if not api_key:
            raise ZeroCostBlockedError("google_places_api_key_missing")

        if self.config.billing.block_on_catalog_expiration:
            self.catalog.validate_freshness_and_limits(
                today=today,
                max_age_days=self.config.billing.max_catalog_age_days,
                expected_free_limits=self.expected_free_limits,
                sku_key=resolved.sku_key,
            )
        else:
            self.catalog.get_sku(resolved.sku_key)

        if resolved.sku_key == "place_details_photos" and not self.config.requests.auto_fetch_photos:
            raise ZeroCostBlockedError("photos_sku_disabled_by_policy")
        if resolved.tier == "enterprise_atmosphere" and not self.config.requests.auto_fetch_reviews:
            raise ZeroCostBlockedError("atmosphere_reviews_disabled_by_policy")

        return api_key

    def execute(
        self,
        request: GooglePlacesRequestSpec,
        *,
        fallback_handler: Callable[[GooglePlacesRequestSpec, str], Any] | None = None,
        today: date | None = None,
    ) -> GatewayExecutionResult:
        """Execute a Google Places request only if all zero-cost & quota checks pass."""
        resolved: ResolvedSKU | None = None
        reservation: QuotaReservation | None = None
        try:
            resolved = self.sku_resolver.resolve(request)
            api_key = self._validate_policy_and_auth(resolved, today=today)
            reservation = self.quota_manager.reserve_atomic(
                billing_account_ref=self.config.billing_account_ref,
                sku_key=resolved.sku_key,
                endpoint=resolved.endpoint,
                field_mask=resolved.field_mask_header,
                units=1,
                search_id=request.search_id,
            )
            if not reservation.authorized:
                if fallback_handler is not None and self.config.routing.automatic_fallback:
                    fb_data = fallback_handler(request, reservation.reason)
                    return GatewayExecutionResult(
                        used_google_places=False,
                        used_fallback=True,
                        sku_key=resolved.sku_key,
                        blocked_reason=reservation.reason,
                        payload=fb_data,
                    )
                return GatewayExecutionResult(
                    used_google_places=False,
                    used_fallback=False,
                    sku_key=resolved.sku_key,
                    blocked_reason=reservation.reason,
                )
        except (ZeroCostBlockedError, CatalogExpiredError) as exc:
            reason = str(exc)
            if fallback_handler is not None and self.config.routing.automatic_fallback:
                fb_data = fallback_handler(request, reason)
                return GatewayExecutionResult(
                    used_google_places=False,
                    used_fallback=True,
                    sku_key=resolved.sku_key if resolved else None,
                    blocked_reason=reason,
                    payload=fb_data,
                )
            return GatewayExecutionResult(
                used_google_places=False,
                used_fallback=False,
                sku_key=resolved.sku_key if resolved else None,
                blocked_reason=reason,
            )

        try:
            response = self.transport.send(
                request,
                api_key=api_key,
                field_mask_header=resolved.field_mask_header,
                _gateway_token=_GATEWAY_AUTH_TOKEN,
            )
            self.quota_manager.finalize(reservation, http_status=200)
            return GatewayExecutionResult(
                used_google_places=True,
                used_fallback=False,
                sku_key=resolved.sku_key,
                reservation_id=reservation.reservation_id,
                payload=response,
            )
        except Exception as exc:
            self.quota_manager.mark_uncertain(
                reservation,
                reason=f"{type(exc).__name__}:{str(exc)[:220]}",
                http_status=getattr(exc, "http_status", None),
            )
            if fallback_handler is not None and self.config.routing.automatic_fallback:
                fb_data = fallback_handler(request, f"transport_error:{type(exc).__name__}")
                return GatewayExecutionResult(
                    used_google_places=False,
                    used_fallback=True,
                    sku_key=resolved.sku_key,
                    reservation_id=reservation.reservation_id,
                    blocked_reason=f"transport_error:{type(exc).__name__}",
                    payload=fb_data,
                )
            raise
