"""Hybrid collector: fast httpx+bs4 first, deterministic browser-use==0.13.11 only when JS is required."""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from backend.spector.business.entity_resolution import EntityCandidate

from .browser_use_collector import DeterministicBrowserUseCollector
from .http_collector import HttpBs4Collector, is_google_maps_url
from .schemas import CollectedSourceResult, CollectionBudget

CollectionStrategy = Literal["httpx_first", "httpx_only", "browser_only"]
_MAX_URL_CACHE_ENTRIES = 256


class HybridMultiSourceCollector:
    """Coordinate httpx+bs4 and deterministic browser-use==0.13.11 under strict budgets.

    Never escalates or bypasses CAPTCHA/403/429 blocks or invalid SSRF-blocked URLs.
    """

    def __init__(
        self,
        *,
        http_collector: HttpBs4Collector | None = None,
        browser_collector: DeterministicBrowserUseCollector | None = None,
        strategy: CollectionStrategy = "httpx_first",
        enable_cache: bool = True,
    ) -> None:
        self.http_collector = http_collector or HttpBs4Collector()
        self.browser_collector = browser_collector or DeterministicBrowserUseCollector()
        self.strategy = strategy
        self.enable_cache = enable_cache
        self._cache: dict[tuple[str, str], CollectedSourceResult] = {}
        self._cache_lock = threading.Lock()

    def collect_url(
        self,
        url: str,
        *,
        source: str = "official_website",
        budget: CollectionBudget | None = None,
    ) -> CollectedSourceResult:
        eff_budget = budget or CollectionBudget()
        cache_key = (source.strip().casefold(), url.strip())
        if self.enable_cache and cache_key[1]:
            with self._cache_lock:
                cached = self._cache.get(cache_key)
                if cached is not None:
                    return cached.model_copy(deep=True)

        if self.strategy == "browser_only":
            res = self.browser_collector.collect_url(url, source=source, budget=eff_budget)
        elif self.strategy == "httpx_first" and is_google_maps_url(url):
            res = self.browser_collector.collect_url(url, source=source, budget=eff_budget)
        else:
            http_res = self.http_collector.collect_url(url, source=source, budget=eff_budget)
            if self.strategy == "httpx_only":
                res = http_res
            elif http_res.status == "js_required":
                res = self.browser_collector.collect_url(url, source=source, budget=eff_budget)
            else:
                # Never escalate blocked (CAPTCHA/403/429) or invalid_url results.
                res = http_res

        if self.enable_cache and cache_key[1] and res.status in ("ok", "blocked", "invalid_url"):
            with self._cache_lock:
                if len(self._cache) >= _MAX_URL_CACHE_ENTRIES:
                    self._cache.pop(next(iter(self._cache)))
                self._cache[cache_key] = res.model_copy(deep=True)
        return res

    def fallback_maps_search(self, query: str, limit: int = 10) -> list[EntityCandidate]:
        """Lazy Google Maps fallback invoked only when Google Places is unavailable/exhausted."""
        return self.browser_collector.search_google_maps(query, limit=limit)
