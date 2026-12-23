"""Isolated Google Places API (New) provider adapter with Zero-Cost & License enforcement."""

from __future__ import annotations

import threading
from typing import Any, Callable

from backend.config.schema import GooglePlacesConfig
from backend.intelligence.credentials.manager import CredentialManager
from backend.spector.billing.google_places.quota_manager import QuotaManager
from backend.spector.billing.google_places.sku_resolver import GooglePlacesRequestSpec
from backend.spector.billing.google_places.zero_cost_gateway import ZeroCostGateway
from backend.spector.business.discovery import ParsedSearchIntent
from backend.spector.business.entity_resolution import EntityCandidate
from backend.spector.business.evidence import is_source_persistable
from backend.spector.business.normalization import classify_digital_url, resolve_verified_location
from backend.spector.business.schemas import FieldEvidence

from .quota_router import IntelligentQuotaRouter
from .transport import GooglePlacesTransport


def _extract_localized_text(raw: Any) -> str | None:
    if isinstance(raw, dict):
        text = raw.get("text")
        return str(text).strip() if text else None
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    return None


def _extract_reviews(item: dict[str, Any]) -> list[dict[str, Any]]:
    raw_reviews = item.get("reviews")
    if not isinstance(raw_reviews, list):
        return []
    reviews: list[dict[str, Any]] = []
    for rev in raw_reviews:
        if not isinstance(rev, dict):
            continue
        author_attr = rev.get("authorAttribution") if isinstance(rev.get("authorAttribution"), dict) else {}
        text_obj = rev.get("text") if isinstance(rev.get("text"), dict) else rev.get("originalText")
        text = _extract_localized_text(text_obj)
        reviews.append(
            {
                "author_name": str(author_attr.get("displayName") or "").strip() or None,
                "rating": rev.get("rating"),
                "text": text or "",
                "relative_publish_time": rev.get("relativePublishTimeDescription"),
                "publish_time": rev.get("publishTime"),
                "language_code": text_obj.get("languageCode") if isinstance(text_obj, dict) else None,
            }
        )
    return reviews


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

    def _item_to_candidate(
        self,
        item: dict[str, Any],
        idx: int,
        *,
        fallback_city: str | None = None,
        fallback_state: str | None = None,
    ) -> EntityCandidate | None:
        place_id = str(item.get("id") or f"gp_{idx}")
        name = _extract_localized_text(item.get("displayName")) or ""
        if not name:
            return None
        loc = item.get("location") if isinstance(item.get("location"), dict) else {}
        phone = item.get("nationalPhoneNumber") or item.get("internationalPhoneNumber")
        formatted_address = item.get("formattedAddress")
        maps_uri = str(item.get("googleMapsUri") or f"https://maps.google.com/?q=place_id:{place_id}")
        geo = resolve_verified_location(
            formatted_address=formatted_address,
            address_components=item.get("addressComponents"),
            fallback_city=fallback_city,
            fallback_state=fallback_state,
        )
        raw_website = str(item.get("websiteUri") or "").strip() or None
        url_cls = classify_digital_url(raw_website) if raw_website else None
        institutional_website = (
            raw_website if (url_cls is not None and url_cls.is_own_institutional_site) else None
        )
        extra: dict[str, Any] = {
            "place_id": place_id,
            "business_status": item.get("businessStatus"),
            "rating": item.get("rating"),
            "user_rating_count": item.get("userRatingCount"),
            "opening_hours": item.get("regularOpeningHours"),
            "attribution": self.attribution_text,
            "persistable": False,
            "ibge_code": geo["ibge_code"],
            "location_source": geo["source"],
            "location_conflict": geo["conflict"],
        }
        if raw_website and url_cls is not None and not url_cls.is_own_institutional_site:
            extra["third_party_urls"] = [
                {
                    "url": raw_website,
                    "category": url_cls.category,
                    "platform": url_cls.platform,
                    "source": self.name,
                }
            ]
            if url_cls.category == "social_network" and url_cls.platform:
                extra["social_profiles"] = {url_cls.platform: raw_website}
        reviews = _extract_reviews(item)
        if reviews:
            extra["reviews"] = reviews
        review_summary = _extract_localized_text(item.get("reviewSummary"))
        if review_summary:
            extra["review_summary"] = review_summary
        editorial_summary = _extract_localized_text(item.get("editorialSummary"))
        if editorial_summary:
            extra["editorial_summary"] = editorial_summary
        return EntityCandidate(
            id=f"gp_{place_id}",
            source=self.name,
            source_entity_id=place_id,
            source_url=maps_uri,
            name=name,
            website=institutional_website,
            phone=phone,
            address=formatted_address,
            city=geo["city"],
            state=geo["state"],
            lat=loc.get("latitude"),
            lon=loc.get("longitude"),
            category=item.get("primaryType"),
            extra=extra,
        )

    def _build_search_response(
        self,
        result: Any,
        limit: int,
        *,
        fallback_city: str | None = None,
        fallback_state: str | None = None,
    ) -> dict[str, Any]:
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
            cand = self._item_to_candidate(
                item,
                idx,
                fallback_city=fallback_city,
                fallback_state=fallback_state,
            )
            if cand is not None:
                candidates.append(cand)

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

    def search_text(
        self,
        query: str,
        *,
        limit: int = 20,
        search_id: str | None = None,
        fallback_city: str | None = None,
        fallback_state: str | None = None,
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
        return self._build_search_response(
            result,
            limit,
            fallback_city=fallback_city,
            fallback_state=fallback_state,
        )

    def search_nearby(
        self,
        lat: float,
        lon: float,
        *,
        radius_meters: float = 15000.0,
        included_types: list[str] | None = None,
        limit: int = 20,
        search_id: str | None = None,
    ) -> dict[str, Any]:
        """Nearby Search through ZeroCostGateway, falling back when blocked or exhausted."""

        def _fallback(req: GooglePlacesRequestSpec, reason: str) -> list[EntityCandidate]:
            if self.fallback_fn is not None:
                type_hint = " ".join(included_types or []).strip()
                fallback_query = type_hint or f"{lat:.4f},{lon:.4f}"
                return self.fallback_fn(fallback_query, limit)
            return []

        result = self.router.execute_nearby_search(
            lat,
            lon,
            radius_meters=radius_meters,
            included_types=included_types,
            require_contact_fields=True,
            search_id=search_id,
            fallback_handler=_fallback,
        )
        return self._build_search_response(result, limit)

    def get_place_details(
        self,
        place_id: str,
        *,
        include_reviews: bool = False,
        search_id: str | None = None,
    ) -> dict[str, Any]:
        """Fetch Place Details (optionally with Atmosphere reviews when policy allows)."""
        result = self.router.execute_place_details(
            place_id,
            include_reviews=include_reviews,
            search_id=search_id,
        )
        if result.used_fallback or not result.used_google_places or not isinstance(result.payload, dict):
            return {
                "details": None,
                "reviews": [],
                "review_summary": None,
                "editorial_summary": None,
                "used_google_places": False,
                "used_fallback": result.used_fallback,
                "sku_key": result.sku_key,
                "blocked_reason": result.blocked_reason,
                "attribution": None,
            }
        payload = result.payload
        return {
            "details": payload,
            "reviews": _extract_reviews(payload),
            "review_summary": _extract_localized_text(payload.get("reviewSummary")),
            "editorial_summary": _extract_localized_text(payload.get("editorialSummary")),
            "used_google_places": True,
            "used_fallback": False,
            "sku_key": result.sku_key,
            "blocked_reason": None,
            "attribution": self.attribution_text,
        }


class GooglePlacesDiscoveryProvider:
    """DiscoveryProviderProtocol adapter using GooglePlacesProvider as primary discovery source."""

    name = "google_places"

    def __init__(self, provider: GooglePlacesProvider) -> None:
        self.provider = provider
        self.last_status: str = "ok"
        self.last_error: str | None = None

    def discover(
        self,
        intent: ParsedSearchIntent,
        *,
        limit: int,
        page: int = 1,
        cancel_event: threading.Event | None = None,
    ) -> list[EntityCandidate]:
        if cancel_event is not None and cancel_event.is_set():
            self.last_status = "cancelled"
            self.last_error = None
            return []
        term = intent.expanded_terms[0] if intent.expanded_terms else intent.raw_query
        loc = " ".join(part for part in (intent.city, intent.state) if part).strip()
        query = f"{term} {loc}".strip() or intent.raw_query
        res = self.provider.search_text(
            query,
            limit=limit,
            fallback_city=intent.city or None,
            fallback_state=intent.state or None,
        )
        candidates = list(res.get("candidates") or [])
        if res.get("used_google_places"):
            self.last_status = "ok"
            self.last_error = None
        elif res.get("used_fallback") and candidates:
            self.last_status = "fallback"
            self.last_error = res.get("blocked_reason")
        else:
            self.last_status = "unavailable"
            self.last_error = res.get("blocked_reason") or "google_places_unavailable"
        return candidates
