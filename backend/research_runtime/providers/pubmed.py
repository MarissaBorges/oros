"""Provedor PubMed API — literatura biomédica (sem chave obrigatória para uso limitado)."""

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

logger = logging.getLogger("oros.research.providers.pubmed")


class PubMedProvider(SearchProvider):
    """Busca literatura biomédica via NCBI PubMed E-utilities (https://eutils.ncbi.nlm.nih.gov)."""

    BASE_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
    SUMMARY_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"

    def __init__(
        self,
        timeout: float = 15.0,
        retry_policy=None,
        circuit_breaker=None,
        email: str | None = None,
        api_key: str | None = None,
    ) -> None:
        super().__init__("pubmed", timeout=timeout, retry_policy=retry_policy, circuit_breaker=circuit_breaker)
        self.email = email
        self.api_key = api_key

    def health_check(self) -> str:  # type: ignore[override]
        from .base import ProviderStatus
        start = time.time()
        try:
            params = {
                "db": "pubmed",
                "term": "test",
                "retmax": 1,
                "retmode": "json",
            }
            if self.email:
                params["email"] = self.email
            if self.api_key:
                params["api_key"] = self.api_key
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(self.BASE_URL, params=params)
                if resp.status_code == 200:
                    return ProviderStatus.CLOSED
                return ProviderStatus.OPEN
        except Exception as exc:  # noqa: BLE001
            logger.debug("PubMed health check falhou: %s", exc)
            return ProviderStatus.OPEN

    def search(self, query: str, limit: int = 5) -> ProviderSearchResult:
        """Busca artigos no PubMed."""
        start = time.time()
        try:
            # Passo 1: buscar IDs
            params = {
                "db": "pubmed",
                "term": query,
                "retmax": min(limit, 100),
                "retmode": "json",
                "sort": "relevance",
            }
            if self.email:
                params["email"] = self.email
            if self.api_key:
                params["api_key"] = self.api_key
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(self.BASE_URL, params=params)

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
            id_list = data.get("esearchresult", {}).get("idlist", [])
            if not id_list:
                return ProviderSearchResult(
                    provider=self.name,
                    query=query,
                    semantics=SearchResultSemantics.EMPTY,
                    results=[],
                    latency_ms=(time.time() - start) * 1000,
                )

            # Passo 2: buscar resumos dos IDs
            results = self._fetch_summaries(id_list[:limit])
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

    def _fetch_summaries(self, ids: list[str]) -> list[dict[str, Any]]:
        """Busca resumos detalhados de IDs do PubMed."""
        try:
            params = {
                "db": "pubmed",
                "id": ",".join(ids),
                "retmode": "json",
            }
            if self.email:
                params["email"] = self.email
            if self.api_key:
                params["api_key"] = self.api_key
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(self.SUMMARY_URL, params=params)

            if resp.status_code != 200:
                return []

            data = resp.json()
            result = data.get("result", {})
            uids = result.get("uids", [])
            items = []
            for uid in uids:
                item = result.get(uid, {})
                authors = [a.get("name", "") for a in item.get("authors", [])[:3]]
                pub_date = item.get("pubdate", "")
                year = None
                if pub_date:
                    m = __import__("re").match(r"(\d{4})", pub_date)
                    if m:
                        year = int(m.group(1))
                items.append({
                    "id": uid,
                    "title": item.get("title", ""),
                    "url": f"https://pubmed.ncbi.nlm.nih.gov/{uid}/",
                    "year": year,
                    "authors": authors,
                    "cited_by_count": 0,
                    "venue": item.get("fulljournalname", ""),
                    "type": "article",
                    "doi": item.get("elocationid", "") or "",
                    "source": "pubmed",
                })
            return items
        except Exception:  # noqa: BLE001
            return []


__all__ = ["PubMedProvider"]
