"""Isolated Google Places API (New) provider adapter with Zero-Cost & License enforcement."""

from __future__ import annotations

from typing import Any, Callable

from backend.config.schema import GooglePlacesConfig
from backend.intelligence.credentials.manager import CredentialManager
from backend.spector.billing.google_places.quota_manager import QuotaManager
from backend.spector.billing.google_places.sku_resolver import GooglePlacesRequestSpec
from backend.spector.billing.google_places.zero_cost_gateway import ZeroCostGateway
from backend.spector.business.entity_resolution import EntityCandidate
from backend.spector.business.evidence import is_source_persistable
from backend.spector.business.schemas import FieldEvidence

from .quota_router import IntelligentQuotaRouter
from .transport import GooglePlacesTransport


class GooglePlacesProvider:
    """Conditional Google Places adapter producing non-persistable candidates + attribution."""

    name = "google_places"
    attribution_text = "Powered by Google"

    def __init__(
        self,
        *,
        config: GooglePlacesConfig,
        quota_manager: QuotaManager,
        credential_manager: CredentialManager | None = None,
        api_key_provider: Callable[[], str | None] | None = None,
        transport: GooglePlacesTransport | None = None,
        fallback_fn: Callable[[str, int], list[EntityCandidate]] | None = None,
    ) -> None:
        self.config = config
        self.quota_manager = quota_manager
        self.credential_manager = credential_manager
        self.transport = transport or GooglePlacesTransport()
        self.fallback_fn = fallback_fn

        def _resolve_key() -> str | None:
            if api_key_provider is not None:
                return api_key_provider()
            if self.credential_manager is not None:
                return self.credential_manager.active_key_for_provider("google_places")
            return None

        self.gateway = ZeroCostGateway(
            config=config,
            quota_manager=quota_manager,
            transport=self.transport,
            credential_getter=_resolve_key,
        )
        self.router = IntelligentQuotaRouter(
            gateway=self.gateway, quota_manager=quota_manager
        )

    def search_text(
        self,
        query: str,
        *,
        limit: int = 20,
        search_id: str | None = None,
    ) -> dict[str, Any]:
        """Search places through ZeroCostGateway, falling back to free providers when blocked."""

        def _fallback(req: GooglePlacesRequestSpec, reason: str) -> list[EntityCandidate]:
            if self.fallback_fn is not None:
                return self.fallback_fn(query, limit)
            return []

        result = self.router.execute_search(
            query,
            require_contact_fields=True,
            search_id=search_id,
            fallback_handler=_fallback,
        )

        if result.used_fallback or not result.used_google_places:
            candidates = result.payload if isinstance(result.payload, list) else []
            return {
                "candidates": candidates[:limit],
                "used_google_places": False,
                "used_fallback": result.used_fallback,
                "blocked_reason": result.blocked_reason,
                "attribution": None,
            }

        raw_places = list((result.payload or {}).get("places") or [])
        candidates: list[EntityCandidate] = []
        for idx, item in enumerate(raw_places[:limit]):
            if not isinstance(item, dict):
                continue
            place_id = str(item.get("id") or f"gp_{idx}")
            disp = item.get("displayName")
            name = (
                str(disp.get("text") or "").strip()
                if isinstance(disp, dict)
                else str(disp or "").strip()
            )
            if not name:
                continue
            loc = item.get("location") if isinstance(item.get("location"), dict) else {}
            phone = item.get("nationalPhoneNumber") or item.get("internationalPhoneNumber")
            maps_uri = str(item.get("googleMapsUri") or f"https://maps.google.com/?q=place_id:{place_id}")
            candidates.append(
                EntityCandidate(
                    id=f"gp_{place_id}",
                    source=self.name,
                    source_entity_id=place_id,
                    source_url=maps_uri,
                    name=name,
                    website=item.get("websiteUri"),
                    phone=phone,
                    address=item.get("formattedAddress"),
                    lat=loc.get("latitude"),
                    lon=loc.get("longitude"),
                    category=item.get("primaryType"),
                    extra={
                        "place_id": place_id,
                        "business_status": item.get("businessStatus"),
                        "rating": item.get("rating"),
                        "user_rating_count": item.get("userRatingCount"),
                        "opening_hours": item.get("regularOpeningHours"),
                        "attribution": self.attribution_text,
                        "persistable": False,
                    },
                )
            )

        return {
            "candidates": candidates,
            "used_google_places": True,
            "used_fallback": False,
            "sku_key": result.sku_key,
            "attribution": self.attribution_text,
            "ephemeral_evidence": [
                FieldEvidence(
                    source=self.name,
                    method="identity_match",
                    persistable=is_source_persistable(self.name, "website"),
                    notes="ephemeral_licensed_response",
                )
            ],
        }
