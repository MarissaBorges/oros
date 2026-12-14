"""FieldMask intelligence and deterministic SKU resolver for Google Places API (New)."""

from __future__ import annotations

from typing import Any

from backend.contracts.common import BaseContract

from .policies import FieldMaskPolicyError

# Highest-tier billing order
_TIER_RANK = {
    "ids_only": 0,
    "essentials": 1,
    "pro": 2,
    "enterprise": 3,
    "enterprise_atmosphere": 4,
}

# Text Search & Nearby Search field -> tier map (Places API New)
_SEARCH_FIELD_TIERS: dict[str, str] = {
    # IDs Only
    "places.id": "ids_only",
    "places.name": "ids_only",
    "nextPageToken": "ids_only",
    # Pro (includes address/location/displayName/primaryType on Search endpoints)
    "places.formattedAddress": "pro",
    "places.shortFormattedAddress": "pro",
    "places.addressComponents": "pro",
    "places.adrFormatAddress": "pro",
    "places.location": "pro",
    "places.viewport": "pro",
    "places.plusCode": "pro",
    "places.displayName": "pro",
    "places.primaryType": "pro",
    "places.primaryTypeDisplayName": "pro",
    "places.types": "pro",
    "places.businessStatus": "pro",
    "places.googleMapsUri": "pro",
    "places.utcOffsetMinutes": "pro",
    "places.iconMaskBaseUri": "pro",
    "places.iconBackgroundColor": "pro",
    "places.photos": "pro",
    # Enterprise
    "places.websiteUri": "enterprise",
    "places.nationalPhoneNumber": "enterprise",
    "places.internationalPhoneNumber": "enterprise",
    "places.rating": "enterprise",
    "places.userRatingCount": "enterprise",
    "places.regularOpeningHours": "enterprise",
    "places.currentOpeningHours": "enterprise",
    "places.regularSecondaryOpeningHours": "enterprise",
    "places.currentSecondaryOpeningHours": "enterprise",
    "places.priceLevel": "enterprise",
    "places.priceRange": "enterprise",
    # Enterprise + Atmosphere
    "places.reviews": "enterprise_atmosphere",
    "places.editorialSummary": "enterprise_atmosphere",
    "places.generativeSummary": "enterprise_atmosphere",
    "places.reviewSummary": "enterprise_atmosphere",
    "places.dineIn": "enterprise_atmosphere",
    "places.delivery": "enterprise_atmosphere",
    "places.takeout": "enterprise_atmosphere",
    "places.curbsidePickup": "enterprise_atmosphere",
    "places.reservable": "enterprise_atmosphere",
    "places.servesBreakfast": "enterprise_atmosphere",
    "places.servesLunch": "enterprise_atmosphere",
    "places.servesDinner": "enterprise_atmosphere",
    "places.servesBeer": "enterprise_atmosphere",
    "places.servesWine": "enterprise_atmosphere",
    "places.servesBrunch": "enterprise_atmosphere",
    "places.servesVegetarianFood": "enterprise_atmosphere",
    "places.outdoorSeating": "enterprise_atmosphere",
    "places.liveMusic": "enterprise_atmosphere",
    "places.menuForChildren": "enterprise_atmosphere",
    "places.servesCocktails": "enterprise_atmosphere",
    "places.servesDessert": "enterprise_atmosphere",
    "places.servesCoffee": "enterprise_atmosphere",
    "places.goodForChildren": "enterprise_atmosphere",
    "places.allowsDogs": "enterprise_atmosphere",
    "places.restroom": "enterprise_atmosphere",
    "places.goodForGroups": "enterprise_atmosphere",
    "places.goodForWatchingSports": "enterprise_atmosphere",
    "places.paymentOptions": "enterprise_atmosphere",
    "places.parkingOptions": "enterprise_atmosphere",
    "places.accessibilityOptions": "enterprise_atmosphere",
}

# Place Details field -> tier map (Essentials covers address/location)
_DETAILS_FIELD_TIERS: dict[str, str] = {
    # IDs Only
    "id": "ids_only",
    "name": "ids_only",
    # Essentials
    "formattedAddress": "essentials",
    "shortFormattedAddress": "essentials",
    "addressComponents": "essentials",
    "adrFormatAddress": "essentials",
    "location": "essentials",
    "viewport": "essentials",
    "plusCode": "essentials",
    "photos": "essentials",
    # Pro
    "displayName": "pro",
    "primaryType": "pro",
    "primaryTypeDisplayName": "pro",
    "types": "pro",
    "businessStatus": "pro",
    "googleMapsUri": "pro",
    "utcOffsetMinutes": "pro",
    "iconMaskBaseUri": "pro",
    "iconBackgroundColor": "pro",
    # Enterprise
    "websiteUri": "enterprise",
    "nationalPhoneNumber": "enterprise",
    "internationalPhoneNumber": "enterprise",
    "rating": "enterprise",
    "userRatingCount": "enterprise",
    "regularOpeningHours": "enterprise",
    "currentOpeningHours": "enterprise",
    "regularSecondaryOpeningHours": "enterprise",
    "currentSecondaryOpeningHours": "enterprise",
    "priceLevel": "enterprise",
    "priceRange": "enterprise",
    # Enterprise + Atmosphere
    "reviews": "enterprise_atmosphere",
    "editorialSummary": "enterprise_atmosphere",
    "generativeSummary": "enterprise_atmosphere",
    "reviewSummary": "enterprise_atmosphere",
    "dineIn": "enterprise_atmosphere",
    "delivery": "enterprise_atmosphere",
    "takeout": "enterprise_atmosphere",
    "curbsidePickup": "enterprise_atmosphere",
    "reservable": "enterprise_atmosphere",
    "servesBreakfast": "enterprise_atmosphere",
    "servesLunch": "enterprise_atmosphere",
    "servesDinner": "enterprise_atmosphere",
    "servesBeer": "enterprise_atmosphere",
    "servesWine": "enterprise_atmosphere",
    "servesBrunch": "enterprise_atmosphere",
    "servesVegetarianFood": "enterprise_atmosphere",
    "outdoorSeating": "enterprise_atmosphere",
    "liveMusic": "enterprise_atmosphere",
    "menuForChildren": "enterprise_atmosphere",
    "servesCocktails": "enterprise_atmosphere",
    "servesDessert": "enterprise_atmosphere",
    "servesCoffee": "enterprise_atmosphere",
    "goodForChildren": "enterprise_atmosphere",
    "allowsDogs": "enterprise_atmosphere",
    "restroom": "enterprise_atmosphere",
    "goodForGroups": "enterprise_atmosphere",
    "goodForWatchingSports": "enterprise_atmosphere",
    "paymentOptions": "enterprise_atmosphere",
    "parkingOptions": "enterprise_atmosphere",
    "accessibilityOptions": "enterprise_atmosphere",
}

_SEARCH_ENDPOINT_SKUS: dict[str, dict[str, str]] = {
    "places:searchText": {
        "ids_only": "text_search_ids_only",
        "essentials": "text_search_pro",
        "pro": "text_search_pro",
        "enterprise": "text_search_enterprise",
        "enterprise_atmosphere": "text_search_enterprise_atmosphere",
    },
    "places:searchNearby": {
        # Nearby Search has no IDs Only SKU; lowest tier is Pro
        "ids_only": "nearby_search_pro",
        "essentials": "nearby_search_pro",
        "pro": "nearby_search_pro",
        "enterprise": "nearby_search_enterprise",
        "enterprise_atmosphere": "nearby_search_enterprise_atmosphere",
    },
}

_DETAILS_ENDPOINT_SKUS: dict[str, str] = {
    "ids_only": "place_details_ids_only",
    "essentials": "place_details_essentials",
    "pro": "place_details_pro",
    "enterprise": "place_details_enterprise",
    "enterprise_atmosphere": "place_details_enterprise_atmosphere",
}


class GooglePlacesRequestSpec(BaseContract):
    """Validated request descriptor before billing reservation."""

    endpoint: str
    field_mask: list[str] = []
    params: dict[str, Any] = {}
    session_token: str | None = None
    session_complete_with_details: bool = False
    is_retry: bool = False
    is_pagination: bool = False
    search_id: str | None = None


class ResolvedSKU(BaseContract):
    sku_key: str
    tier: str
    endpoint: str
    field_mask_header: str


def normalize_endpoint(endpoint: str) -> str:
    clean = (endpoint or "").strip().lstrip("/")
    lower = clean.lower()
    if "maps/api/place" in lower or "googleapis.com/maps/api" in lower:
        raise FieldMaskPolicyError("Legacy Google Places API endpoints are strictly forbidden")
    if clean == "places:searchText":
        return "places:searchText"
    if clean == "places:searchNearby":
        return "places:searchNearby"
    if clean == "places:autocomplete":
        return "places:autocomplete"
    if clean.startswith("places/") and clean.endswith("/media") and "/photos/" in clean:
        return "places/{place_id}/photos/{photo}/media"
    if clean.startswith("places/") and "/" not in clean[len("places/"):]:
        return "places/{place_id}"
    raise FieldMaskPolicyError(f"Unsupported or unrecognized Google Places endpoint: {endpoint}")


def parse_field_mask(field_mask: list[str] | str | None) -> list[str]:
    if field_mask is None:
        return []
    if isinstance(field_mask, str):
        items = [part.strip() for part in field_mask.split(",") if part.strip()]
    else:
        items = [str(part).strip() for part in field_mask if str(part).strip()]
    for field in items:
        if "*" in field:
            raise FieldMaskPolicyError(f"Wildcard FieldMask is strictly forbidden: {field}")
    return list(dict.fromkeys(items))


class SKUResolver:
    """Resolve exact billable Google Places SKU from endpoint, FieldMask, and session state."""

    def resolve(self, request: GooglePlacesRequestSpec) -> ResolvedSKU:
        canonical_ep = normalize_endpoint(request.endpoint)
        fields = parse_field_mask(request.field_mask)

        if canonical_ep == "places/{place_id}/photos/{photo}/media":
            return ResolvedSKU(
                sku_key="place_details_photos",
                tier="photos",
                endpoint=canonical_ep,
                field_mask_header="",
            )

        if canonical_ep == "places:autocomplete":
            # Session Usage is free ONLY with a non-empty sessionToken AND confirmed completion with Place Details
            if (
                request.session_token
                and len(request.session_token.strip()) >= 8
                and request.session_complete_with_details
            ):
                sku_key = "autocomplete_session_usage"
            else:
                sku_key = "autocomplete_requests"
            return ResolvedSKU(
                sku_key=sku_key,
                tier="essentials",
                endpoint=canonical_ep,
                field_mask_header=",".join(fields),
            )

        if not fields:
            raise FieldMaskPolicyError(f"Explicit FieldMask is required for {canonical_ep}")

        if canonical_ep in ("places:searchText", "places:searchNearby"):
            highest_tier = "ids_only"
            for field in fields:
                tier = _SEARCH_FIELD_TIERS.get(field)
                if tier is None:
                    raise FieldMaskPolicyError(f"Unknown or unmapped search FieldMask field: {field}")
                if _TIER_RANK[tier] > _TIER_RANK[highest_tier]:
                    highest_tier = tier
            sku_key = _SEARCH_ENDPOINT_SKUS[canonical_ep][highest_tier]
            return ResolvedSKU(
                sku_key=sku_key,
                tier=highest_tier,
                endpoint=canonical_ep,
                field_mask_header=",".join(fields),
            )

        # places/{place_id}
        highest_tier = "ids_only"
        for field in fields:
            norm_field = field[len("places."):] if field.startswith("places.") else field
            tier = _DETAILS_FIELD_TIERS.get(norm_field)
            if tier is None:
                raise FieldMaskPolicyError(f"Unknown or unmapped Place Details field: {field}")
            if _TIER_RANK[tier] > _TIER_RANK[highest_tier]:
                highest_tier = tier
        sku_key = _DETAILS_ENDPOINT_SKUS[highest_tier]
        return ResolvedSKU(
            sku_key=sku_key,
            tier=highest_tier,
            endpoint=canonical_ep,
            field_mask_header=",".join(fields),
        )
