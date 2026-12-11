"""SearXNG JSON API provider; independent sources keep working if it fails."""

from __future__ import annotations

import time
import logging

import httpx

from .base import ProviderSearchResult, ProviderStatus, SearchProvider, SearchResultSemantics

logger = logging.getLogger("oros.research.providers.searxng")


class SearxngProvider(SearchProvider):
    def __init__(self, url: str = "http://127.0.0.1:8081", timeout: float = 10.0) -> None:
        super().__init__("searxng", timeout=timeout)
        self.url = url.rstrip("/")

    def health_check(self) -> ProviderStatus:
        try:
            response = httpx.get(f"{self.url}/healthz", timeout=self.timeout)
            return ProviderStatus.CLOSED if response.status_code == 200 else ProviderStatus.OPEN
        except httpx.HTTPError:
            return ProviderStatus.OPEN

    def search(self, query: str, limit: int = 5) -> ProviderSearchResult:
        started = time.monotonic()
        try:
            response = httpx.get(
                f"{self.url}/search",
                params={"q": query, "format": "json"},
                timeout=self.timeout,
            )
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
                raise ValueError("Resposta JSON inválida do SearXNG")
            results = [
                {"title": item.get("title") or item["url"],
                 "url": item["url"], "snippet": item.get("content") or "",
                 "source": self.name}
                for item in payload["results"]
                if isinstance(item, dict) and item.get("url")
            ][:limit]
            return ProviderSearchResult(
                self.name, query,
                SearchResultSemantics.SUCCESS if results else SearchResultSemantics.EMPTY,
                results=results, latency_ms=(time.monotonic() - started) * 1000,
            )
        except Exception as exc:
            logger.warning("Falha no SearXNG: %s", type(exc).__name__)
            return ProviderSearchResult(
                self.name, query, SearchResultSemantics.ERROR,
                error=type(exc).__name__, error_type=self._classify_error(exc),
                latency_ms=(time.monotonic() - started) * 1000,
            )
