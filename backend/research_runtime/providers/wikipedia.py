"""Provedor Wikipedia API — enciclopédia livre (sem chave obrigatória)."""

from __future__ import annotations

import logging
import time
from typing import Any

import httpx

from .base import (
    SearchProvider,
    ProviderSearchResult,
    SearchResultSemantics,
)

logger = logging.getLogger("oros.research.providers.wikipedia")


class WikipediaProvider(SearchProvider):
    """Busca artigos via Wikipedia API (https://pt.wikipedia.org/w/api.php)."""

    BASE_URL = "https://pt.wikipedia.org/w/api.php"

    def __init__(
        self,
        timeout: float = 15.0,
        retry_policy=None,
        circuit_breaker=None,
        language: str = "pt",
    ) -> None:
        super().__init__("wikipedia", timeout=timeout, retry_policy=retry_policy, circuit_breaker=circuit_breaker)
        self.language = language
        self.base_url = f"https://{language}.wikipedia.org/w/api.php"

    def health_check(self) -> str:  # type: ignore[override]
        from .base import ProviderStatus
        start = time.time()
        try:
            params = {
                "action": "query",
                "list": "search",
                "srsearch": "test",
                "format": "json",
                "srlimit": 1,
            }
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(
                    self.base_url,
                    params=params,
                    headers={"User-Agent": "OROSResearch/1.0"},
                )
                if resp.status_code == 200:
                    return ProviderStatus.CLOSED
                return ProviderStatus.OPEN
        except Exception as exc:  # noqa: BLE001
            logger.debug("Wikipedia health check falhou: %s", exc)
            return ProviderStatus.OPEN

    def search(self, query: str, limit: int = 5) -> ProviderSearchResult:
        """Busca artigos na Wikipedia."""
        start = time.time()
        try:
            params = {
                "action": "query",
                "list": "search",
                "srsearch": query,
                "format": "json",
                "srlimit": min(limit, 50),
            }
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(
                    self.base_url,
                    params=params,
                    headers={"User-Agent": "OROSResearch/1.0"},
                )

            if resp.status_code != 200:
                return ProviderSearchResult(
                    provider=self.name,
                    query=query,
                    semantics=SearchResultSemantics.ERROR,
                    error=f"HTTP {resp.status_code}",
                    error_type="api_error",
                    latency_ms=(time.time() - start) * 1000,
                )

            data = resp.json()
            search_results = data.get("query", {}).get("search", [])
            results = []
            for item in search_results[:limit]:
                title = item.get("title", "")
                snippet = item.get("snippet", "")
                # Remover tags HTML do snippet
                snippet_clean = __import__("re").sub(r"<[^>]+>", "", snippet)
                results.append({
                    "id": title,
                    "title": title,
                    "url": f"https://{self.language}.wikipedia.org/wiki/{title.replace(' ', '_')}",
                    "year": None,
                    "authors": [],
                    "cited_by_count": 0,
                    "venue": "Wikipedia",
                    "type": "encyclopedia",
                    "doi": "",
                    "snippet": snippet_clean,
                    "source": "wikipedia",
                })

            semantics = SearchResultSemantics.SUCCESS if results else SearchResultSemantics.EMPTY
            return ProviderSearchResult(
                provider=self.name,
                query=query,
                semantics=semantics,
                results=results,
                latency_ms=(time.time() - start) * 1000,
            )
        except Exception as exc:  # noqa: BLE001
            return ProviderSearchResult(
                provider=self.name,
                query=query,
                semantics=SearchResultSemantics.ERROR,
                error=str(exc),
                error_type=self._classify_error(exc),
                latency_ms=(time.time() - start) * 1000,
            )


__all__ = ["WikipediaProvider"]
