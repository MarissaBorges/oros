"""Deterministic multi-source collectors (curl_cffi+bs4 & pinned browser-use==0.13.11)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .browser_use_collector import (
        DeterministicBrowserUseCollector,
        detect_chromium_path,
        parse_google_maps_feed_html,
    )
    from .http_collector import (
        HttpBs4Collector,
        is_google_maps_url,
        needs_browser_rendering,
        parse_html_to_source_result,
    )
    from .hybrid_collector import CollectionStrategy, HybridMultiSourceCollector
    from .schemas import (
        FEATURE_KEYS,
        SEGMENT_PROFILES,
        CollectedReport,
        CollectedSourceResult,
        CollectionBudget,
        FeatureState,
        InvestigationProfile,
        default_unknown_features,
    )

__all__ = [
    "CollectedReport",
    "CollectedSourceResult",
    "CollectionBudget",
    "CollectionStrategy",
    "DeterministicBrowserUseCollector",
    "FEATURE_KEYS",
    "FeatureState",
    "HttpBs4Collector",
    "HybridMultiSourceCollector",
    "InvestigationProfile",
    "SEGMENT_PROFILES",
    "default_unknown_features",
    "detect_chromium_path",
    "is_google_maps_url",
    "needs_browser_rendering",
    "parse_google_maps_feed_html",
    "parse_html_to_source_result",
]


def __getattr__(name: str) -> Any:
    if name in {"DeterministicBrowserUseCollector", "detect_chromium_path", "parse_google_maps_feed_html"}:
        from . import browser_use_collector

        return getattr(browser_use_collector, name)
    if name in {"HttpBs4Collector", "is_google_maps_url", "needs_browser_rendering", "parse_html_to_source_result"}:
        from . import http_collector

        return getattr(http_collector, name)
    if name in {"CollectionStrategy", "HybridMultiSourceCollector"}:
        from . import hybrid_collector

        return getattr(hybrid_collector, name)
    if name in {
        "CollectedReport",
        "CollectedSourceResult",
        "CollectionBudget",
        "FEATURE_KEYS",
        "FeatureState",
        "InvestigationProfile",
        "SEGMENT_PROFILES",
        "default_unknown_features",
    }:
        from . import schemas

        return getattr(schemas, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
