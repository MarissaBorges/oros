"""Request planner mapping business discovery/enrichment needs to minimal FieldMasks."""

from __future__ import annotations

from typing import Literal

from backend.spector.billing.google_places.sku_resolver import GooglePlacesRequestSpec

from .field_masks import (
    DETAILS_ENTERPRISE_ATMOSPHERE_FIELDS,
    DETAILS_ENTERPRISE_FIELDS,
    DETAILS_ESSENTIALS_FIELDS,
    DETAILS_IDS_ONLY_FIELDS,
    DETAILS_PRO_FIELDS,
    SEARCH_ENTERPRISE_ATMOSPHERE_FIELDS,
    SEARCH_ENTERPRISE_FIELDS,
    SEARCH_IDS_ONLY_FIELDS,
    SEARCH_PRO_FIELDS,
)


class GooglePlacesRequestPlanner:
    """Build minimal-tier Places API (New) requests without requesting unnecessary fields."""

    @staticmethod
    def plan_text_search(
        text_query: str,
        *,
        need: Literal["ids_only", "pro", "enterprise", "enterprise_atmosphere"] = "enterprise",
        page_token: str | None = None,
        page_size: int = 20,
        search_id: str | None = None,
        is_retry: bool = False,
    ) -> GooglePlacesRequestSpec:
        mask_map = {
            "ids_only": list(SEARCH_IDS_ONLY_FIELDS),
            "pro": list(SEARCH_PRO_FIELDS),
            "enterprise": list(SEARCH_ENTERPRISE_FIELDS),
            "enterprise_atmosphere": list(SEARCH_ENTERPRISE_ATMOSPHERE_FIELDS),
        }
        params: dict = {
            "textQuery": text_query.strip(),
            "languageCode": "pt-BR",
            "regionCode": "BR",
            "pageSize": max(1, min(page_size, 20)),
        }
        if page_token:
            params["pageToken"] = page_token
        return GooglePlacesRequestSpec(
            endpoint="places:searchText",
            field_mask=mask_map[need],
            params=params,
            is_retry=is_retry,
            is_pagination=bool(page_token),
            search_id=search_id,
        )

    @staticmethod
    def plan_nearby_search(
        *,
        lat: float,
        lon: float,
        radius_meters: float = 15000.0,
        included_types: list[str] | None = None,
        need: Literal["pro", "enterprise", "enterprise_atmosphere"] = "enterprise",
        max_result_count: int = 20,
        search_id: str | None = None,
    ) -> GooglePlacesRequestSpec:
        mask_map = {
            "pro": list(SEARCH_PRO_FIELDS),
            "enterprise": list(SEARCH_ENTERPRISE_FIELDS),
            "enterprise_atmosphere": list(SEARCH_ENTERPRISE_ATMOSPHERE_FIELDS),
        }
        fields = mask_map[need]
        params: dict = {
            "locationRestriction": {
                "circle": {
                    "center": {"latitude": lat, "longitude": lon},
                    "radius": float(radius_meters),
                }
            },
            "languageCode": "pt-BR",
            "maxResultCount": max(1, min(max_result_count, 20)),
        }
        if included_types:
            params["includedTypes"] = list(included_types)
        return GooglePlacesRequestSpec(
            endpoint="places:searchNearby",
            field_mask=fields,
            params=params,
            search_id=search_id,
        )

    @staticmethod
    def plan_place_details(
        place_id: str,
        *,
        need: Literal["ids_only", "essentials", "pro", "enterprise", "enterprise_atmosphere"] = "enterprise",
        search_id: str | None = None,
        is_retry: bool = False,
    ) -> GooglePlacesRequestSpec:
        clean_id = place_id.strip()
        if clean_id.startswith("places/"):
            clean_id = clean_id[len("places/"):]
        mask_map = {
            "ids_only": list(DETAILS_IDS_ONLY_FIELDS),
            "essentials": list(DETAILS_ESSENTIALS_FIELDS),
            "pro": list(DETAILS_PRO_FIELDS),
            "enterprise": list(DETAILS_ENTERPRISE_FIELDS),
            "enterprise_atmosphere": list(DETAILS_ENTERPRISE_ATMOSPHERE_FIELDS),
        }
        return GooglePlacesRequestSpec(
            endpoint=f"places/{clean_id}",
            field_mask=mask_map[need],
            is_retry=is_retry,
            search_id=search_id,
        )
