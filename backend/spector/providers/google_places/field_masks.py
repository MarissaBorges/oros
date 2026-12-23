"""Curated FieldMask presets for Google Places API (New) by billing tier."""

from __future__ import annotations

SEARCH_IDS_ONLY_FIELDS: tuple[str, ...] = (
    "places.id",
    "places.name",
)

SEARCH_PRO_FIELDS: tuple[str, ...] = (
    "places.id",
    "places.displayName",
    "places.formattedAddress",
    "places.primaryType",
    "places.location",
    "places.businessStatus",
    "places.googleMapsUri",
)

SEARCH_ENTERPRISE_FIELDS: tuple[str, ...] = (
    *SEARCH_PRO_FIELDS,
    "places.websiteUri",
    "places.nationalPhoneNumber",
    "places.internationalPhoneNumber",
    "places.rating",
    "places.userRatingCount",
    "places.regularOpeningHours",
)

SEARCH_ENTERPRISE_ATMOSPHERE_FIELDS: tuple[str, ...] = (
    *SEARCH_ENTERPRISE_FIELDS,
    "places.reviews",
    "places.reviewSummary",
    "places.editorialSummary",
)

DETAILS_IDS_ONLY_FIELDS: tuple[str, ...] = ("id", "name")

DETAILS_ESSENTIALS_FIELDS: tuple[str, ...] = (
    "id",
    "formattedAddress",
    "location",
)

DETAILS_PRO_FIELDS: tuple[str, ...] = (
    *DETAILS_ESSENTIALS_FIELDS,
    "displayName",
    "primaryType",
    "businessStatus",
    "googleMapsUri",
)

DETAILS_ENTERPRISE_FIELDS: tuple[str, ...] = (
    *DETAILS_PRO_FIELDS,
    "websiteUri",
    "nationalPhoneNumber",
    "internationalPhoneNumber",
    "rating",
    "userRatingCount",
    "regularOpeningHours",
)

DETAILS_ENTERPRISE_ATMOSPHERE_FIELDS: tuple[str, ...] = (
    *DETAILS_ENTERPRISE_FIELDS,
    "reviews",
    "reviewSummary",
    "editorialSummary",
)
