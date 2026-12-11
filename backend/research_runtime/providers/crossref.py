"""Provedor Crossref API — metadados de publicações acadêmicas (sem chave obrigatória)."""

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

logger = logging.getLogger("oros.research.providers.crossref")


class CrossrefProvider(SearchProvider):
    """Busca metadados de publicações via Crossref API (https://api.crossref.org)."""

    BASE_URL = "https://api.crossref.org/works"

    def __init__(
        self,
        timeout: float = 15.0,
        retry_policy=None,
        circuit_breaker=None,
        email: str | None = None,
    ) -> None:
        super().__init__("crossref", timeout=timeout, retry_policy=retry_policy, circuit_breaker=circuit_breaker)
        self.email = email

    def health_check(self) -> str:  # type: ignore[override]
        from .base import ProviderStatus
        start = time.time()
        try:
            headers = {"User-Agent": f"OROSResearch/1.0 (mailto:{self.email})" if self.email else "OROSResearch/1.0"}
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(
                    self.BASE_URL,
                    params={"query": "test", "rows": 1},
                    headers=headers,
                )
                if resp.status_code == 200:
                    return ProviderStatus.CLOSED
                if resp.status_code == 429:
                    return ProviderStatus.OPEN
                return ProviderStatus.OPEN
        except Exception as exc:  # noqa: BLE001
            logger.debug("Crossref health check falhou: %s", exc)
            return ProviderStatus.OPEN

    def search(self, query: str, limit: int = 5) -> ProviderSearchResult:
        """Busca publicações no Crossref."""
        start = time.time()
        try:
            headers = {
                "User-Agent": f"OROSResearch/1.0 (mailto:{self.email})" if self.email else "OROSResearch/1.0"
            }
            params = {
                "query": query,
                "rows": min(limit, 100),
            }
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(self.BASE_URL, params=params, headers=headers)

            if resp.status_code == 429:
                return ProviderSearchResult(
                    provider=self.name,
                    query=query,
                    semantics=SearchResultSemantics.UNAVAILABLE,
                    error="rate limited",
                    error_type="rate_limit",
                    latency_ms=(time.time() - start) * 1000,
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
            items = data.get("message", {}).get("items", [])
            results = []
            for item in items[:limit]:
                authors = []
                for au in (item.get("author") or [])[:3]:
                    given = au.get("given", "")
                    family = au.get("family", "")
                    name = f"{given} {family}".strip() or family
                    if name:
                        authors.append(name)
                published = item.get("published") or {}
                date_parts = published.get("date-parts", [[None]])[0]
                year = date_parts[0] if date_parts else None
                results.append({
                    "id": item.get("DOI", ""),
                    "title": (item.get("title") or [""])[0] if item.get("title") else "",
                    "url": item.get("URL", ""),
                    "year": year,
                    "authors": authors,
                    "cited_by_count": item.get("citation-count", 0),
                    "venue": (item.get("container-title") or [""])[0] if item.get("container-title") else "",
                    "type": item.get("type", ""),
                    "doi": item.get("DOI", ""),
                    "source": "crossref",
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


__all__ = ["CrossrefProvider"]
