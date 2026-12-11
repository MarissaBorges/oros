"""Provedor Semantic Scholar API — busca acadêmica (sem chave obrigatória para uso limitado)."""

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

logger = logging.getLogger("oros.research.providers.semantic_scholar")


class SemanticScholarProvider(SearchProvider):
    """Busca acadêmica via Semantic Scholar API (https://api.semanticscholar.org)."""

    BASE_URL = "https://api.semanticscholar.org/graph/v1/paper/search"

    def __init__(
        self,
        timeout: float = 15.0,
        retry_policy=None,
        circuit_breaker=None,
        api_key: str | None = None,
    ) -> None:
        super().__init__("semantic_scholar", timeout=timeout, retry_policy=retry_policy, circuit_breaker=circuit_breaker)
        self.api_key = api_key

    def health_check(self) -> str:  # type: ignore[override]
        from .base import ProviderStatus
        start = time.time()
        try:
            headers = {"User-Agent": "OROSResearch/1.0"}
            if self.api_key:
                headers["x-api-key"] = self.api_key
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(
                    self.BASE_URL,
                    params={"query": "test", "limit": 1, "fields": "title,url"},
                    headers=headers,
                )
                if resp.status_code == 200:
                    return ProviderStatus.CLOSED
                if resp.status_code == 429:
                    return ProviderStatus.OPEN
                return ProviderStatus.OPEN
        except Exception as exc:  # noqa: BLE001
            logger.debug("Semantic Scholar health check falhou: %s", exc)
            return ProviderStatus.OPEN

    def search(self, query: str, limit: int = 5) -> ProviderSearchResult:
        """Busca trabalhos acadêmicos no Semantic Scholar."""
        start = time.time()
        try:
            fields = "title,url,abstract,year,authors,citationCount,externalIds,venue"
            headers: dict[str, str] = {"User-Agent": "OROSResearch/1.0"}
            if self.api_key:
                headers["x-api-key"] = self.api_key
            params = {
                "query": query,
                "limit": min(limit, 100),
                "fields": fields,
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
            results = []
            for item in data.get("data", [])[:limit]:
                external_ids = item.get("externalIds") or {}
                authors = [a.get("name", "") for a in (item.get("authors") or [])[:3]]
                results.append({
                    "id": item.get("paperId", ""),
                    "title": item.get("title", ""),
                    "url": item.get("url", ""),
                    "year": item.get("year"),
                    "authors": authors,
                    "cited_by_count": item.get("citationCount", 0),
                    "venue": item.get("venue", ""),
                    "abstract": (item.get("abstract") or "")[:500],
                    "doi": external_ids.get("DOI", ""),
                    "source": "semantic_scholar",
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


__all__ = ["SemanticScholarProvider"]
