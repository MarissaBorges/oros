"""Provedor OpenAlex API — busca acadêmica aberta (sem chave obrigatória)."""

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

logger = logging.getLogger("oros.research.providers.openalex")


class OpenAlexProvider(SearchProvider):
    """Busca acadêmica via OpenAlex API (https://api.openalex.org)."""

    BASE_URL = "https://api.openalex.org/works"

    def __init__(
        self,
        timeout: float = 15.0,
        retry_policy=None,
        circuit_breaker=None,
        email: str | None = None,
    ) -> None:
        super().__init__("openalex", timeout=timeout, retry_policy=retry_policy, circuit_breaker=circuit_breaker)
        self.email = email

    def health_check(self) -> str:  # type: ignore[override]
        from .base import ProviderStatus
        start = time.time()
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(
                    self.BASE_URL,
                    params={"search": "test", "per-page": 1},
                    headers={"User-Agent": f"OROSResearch/1.0 ({self.email})" if self.email else "OROSResearch/1.0"},
                )
                if resp.status_code == 200:
                    return ProviderStatus.CLOSED
                if resp.status_code == 429:
                    return ProviderStatus.OPEN
                return ProviderStatus.OPEN
        except Exception as exc:  # noqa: BLE001
            logger.debug("OpenAlex health check falhou: %s", exc)
            return ProviderStatus.OPEN

    def search(self, query: str, limit: int = 5) -> ProviderSearchResult:
        """Busca trabalhos acadêmicos no OpenAlex."""
        start = time.time()
        try:
            params: dict[str, Any] = {
                "search": query,
                "per-page": min(limit, 25),
                "select": "id,display_name,publication_year,doi,primary_location,authorships,cited_by_count,type",
            }
            headers = {"User-Agent": f"OROSResearch/1.0 ({self.email})" if self.email else "OROSResearch/1.0"}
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
            for item in data.get("results", [])[:limit]:
                # Extrair melhor localização (URL)
                primary_location = item.get("primary_location") or {}
                landing_url = primary_location.get("landing_page_url") or ""
                pdf_url = primary_location.get("pdf_url") or ""
                # Extrair autores
                authorships = item.get("authorships") or []
                authors = []
                for au in authorships[:3]:
                    author = au.get("author") or {}
                    if author.get("display_name"):
                        authors.append(author["display_name"])
                results.append({
                    "id": item.get("id", ""),
                    "title": item.get("display_name", ""),
                    "url": landing_url or pdf_url or "",
                    "pdf_url": pdf_url,
                    "year": item.get("publication_year"),
                    "authors": authors,
                    "cited_by_count": item.get("cited_by_count", 0),
                    "type": item.get("type", ""),
                    "doi": item.get("doi", ""),
                    "source": "openalex",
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


__all__ = ["OpenAlexProvider"]
