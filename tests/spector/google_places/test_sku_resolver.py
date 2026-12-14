"""Tests for SPECTOR-GP-01 and GP-02: all 15 SKUs, FieldMask checks, and Autocomplete rules."""

from __future__ import annotations

import pytest

from backend.spector.billing.google_places.policies import (
    FieldMaskPolicyError,
    SKUCatalog,
)
from backend.spector.billing.google_places.sku_resolver import (
    GooglePlacesRequestSpec,
    SKUResolver,
)


def test_catalog_contains_all_15_official_skus_with_five_percent_margin() -> None:
    catalog = SKUCatalog.load()
    assert len(catalog.skus) == 15

    # Essentials (5)
    assert catalog.get_sku("autocomplete_requests").internal_monthly_limit == 9500
    assert catalog.get_sku("autocomplete_session_usage").monthly_free_limit is None
    assert catalog.get_sku("place_details_ids_only").monthly_free_limit is None
    assert catalog.get_sku("place_details_essentials").internal_monthly_limit == 9500
    assert catalog.get_sku("text_search_ids_only").monthly_free_limit is None

    # Pro (3)
    for key in ("nearby_search_pro", "place_details_pro", "text_search_pro"):
        assert catalog.get_sku(key).internal_monthly_limit == 4750

    # Enterprise + Atmosphere + Photos (7)
    for key in (
        "nearby_search_enterprise",
        "place_details_enterprise",
        "text_search_enterprise",
        "nearby_search_enterprise_atmosphere",
        "place_details_enterprise_atmosphere",
        "text_search_enterprise_atmosphere",
        "place_details_photos",
    ):
        assert catalog.get_sku(key).internal_monthly_limit == 950
        assert catalog.get_sku(key).allow_paid_overage is False


def test_sku_resolver_covers_all_15_skus_and_autocomplete_conditions() -> None:
    resolver = SKUResolver()

    # 1. Text Search IDs Only
    assert resolver.resolve(
        GooglePlacesRequestSpec(endpoint="places:searchText", field_mask=["places.id", "places.name"])
    ).sku_key == "text_search_ids_only"

    # 2. Text Search Pro
    assert resolver.resolve(
        GooglePlacesRequestSpec(endpoint="places:searchText", field_mask=["places.id", "places.displayName", "places.formattedAddress"])
    ).sku_key == "text_search_pro"

    # 3. Text Search Enterprise
    assert resolver.resolve(
        GooglePlacesRequestSpec(
            endpoint="places:searchText",
            field_mask=["places.id", "places.displayName", "places.websiteUri", "places.nationalPhoneNumber", "places.rating"],
        )
    ).sku_key == "text_search_enterprise"

    # 4. Text Search Enterprise + Atmosphere
    assert resolver.resolve(
        GooglePlacesRequestSpec(endpoint="places:searchText", field_mask=["places.id", "places.reviews"])
    ).sku_key == "text_search_enterprise_atmosphere"

    # 5-7. Nearby Search Pro, Enterprise, Enterprise + Atmosphere
    assert resolver.resolve(
        GooglePlacesRequestSpec(endpoint="places:searchNearby", field_mask=["places.id", "places.displayName"])
    ).sku_key == "nearby_search_pro"
    assert resolver.resolve(
        GooglePlacesRequestSpec(endpoint="places:searchNearby", field_mask=["places.id", "places.websiteUri"])
    ).sku_key == "nearby_search_enterprise"
    assert resolver.resolve(
        GooglePlacesRequestSpec(endpoint="places:searchNearby", field_mask=["places.id", "places.editorialSummary"])
    ).sku_key == "nearby_search_enterprise_atmosphere"

    # 8-12. Place Details IDs Only, Essentials, Pro, Enterprise, Enterprise + Atmosphere
    assert resolver.resolve(
        GooglePlacesRequestSpec(endpoint="places/ChIJ123", field_mask=["id"])
    ).sku_key == "place_details_ids_only"
    assert resolver.resolve(
        GooglePlacesRequestSpec(endpoint="places/ChIJ123", field_mask=["id", "formattedAddress", "location"])
    ).sku_key == "place_details_essentials"
    assert resolver.resolve(
        GooglePlacesRequestSpec(endpoint="places/ChIJ123", field_mask=["id", "displayName", "formattedAddress"])
    ).sku_key == "place_details_pro"
    assert resolver.resolve(
        GooglePlacesRequestSpec(endpoint="places/ChIJ123", field_mask=["id", "websiteUri", "rating"])
    ).sku_key == "place_details_enterprise"
    assert resolver.resolve(
        GooglePlacesRequestSpec(endpoint="places/ChIJ123", field_mask=["id", "reviews"])
    ).sku_key == "place_details_enterprise_atmosphere"

    # 13. Place Details Photos
    assert resolver.resolve(
        GooglePlacesRequestSpec(endpoint="places/ChIJ123/photos/abc/media")
    ).sku_key == "place_details_photos"

    # 14-15. Autocomplete Requests vs Session Usage special conditions
    assert resolver.resolve(
        GooglePlacesRequestSpec(endpoint="places:autocomplete", session_token="tok_12345678", session_complete_with_details=False)
    ).sku_key == "autocomplete_requests"
    assert resolver.resolve(
        GooglePlacesRequestSpec(endpoint="places:autocomplete", session_token="tok_12345678", session_complete_with_details=True)
    ).sku_key == "autocomplete_session_usage"


def test_blocks_wildcard_unknown_fields_and_legacy_endpoints() -> None:
    resolver = SKUResolver()

    with pytest.raises(FieldMaskPolicyError):
        resolver.resolve(GooglePlacesRequestSpec(endpoint="places:searchText", field_mask=["*"]))

    with pytest.raises(FieldMaskPolicyError):
        resolver.resolve(GooglePlacesRequestSpec(endpoint="places:searchText", field_mask=["places.*"]))

    with pytest.raises(FieldMaskPolicyError):
        resolver.resolve(GooglePlacesRequestSpec(endpoint="places:searchText", field_mask=["places.inventedField"]))

    with pytest.raises(FieldMaskPolicyError):
        resolver.resolve(GooglePlacesRequestSpec(endpoint="places:searchText", field_mask=[]))

    with pytest.raises(FieldMaskPolicyError):
        resolver.resolve(GooglePlacesRequestSpec(endpoint="maps/api/place/textsearch/json", field_mask=["places.id"]))
