"""Provedor arXiv API — pré-impressos acadêmicos (sem chave obrigatória)."""

from __future__ import annotations

import logging
import re
import time
from typing import Any

import httpx

from .base import (
    SearchProvider,
    ProviderSearchResult,
    SearchResultSemantics,
)

logger = logging.getLogger("oros.research.providers.arxiv")


class ArxivProvider(SearchProvider):
    """Busca pré-impressos via arXiv API (https://export.arxiv.org/api/query)."""

    BASE_URL = "https://export.arxiv.org/api/query"

    def __init__(
        self,
        timeout: float = 15.0,
        retry_policy=None,
        circuit_breaker=None,
    ) -> None:
        super().__init__("arxiv", timeout=timeout, retry_policy=retry_policy, circuit_breaker=circuit_breaker)

    def health_check(self) -> str:  # type: ignore[override]
        from .base import ProviderStatus
        start = time.time()
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(
                    self.BASE_URL,
                    params={"search_query": "all:test", "max_results": 1},
                    headers={"User-Agent": "OROSResearch/1.0"},
                )
                if resp.status_code == 200:
                    return ProviderStatus.CLOSED
                return ProviderStatus.OPEN
        except Exception as exc:  # noqa: BLE001
            logger.debug("arXiv health check falhou: %s", exc)
            return ProviderStatus.OPEN

    def search(self, query: str, limit: int = 5) -> ProviderSearchResult:
        """Busca pré-impressos no arXiv."""
        start = time.time()
        try:
            params = {
                "search_query": f'all:{query}',
                "start": 0,
                "max_results": min(limit, 100),
            }
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(self.BASE_URL, params=params, headers={"User-Agent": "OROSResearch/1.0"})

            if resp.status_code != 200:
                return ProviderSearchResult(
                    provider=self.name,
                    query=query,
                    semantics=SearchResultSemantics.ERROR,
                    error=f"HTTP {resp.status_code}",
                    error_type="api_error",
                    latency_ms=(time.time() - start) * 1000,
                )

            xml = resp.text
            results = self._parse_arxiv_xml(xml)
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

    def _parse_arxiv_xml(self, xml: str) -> list[dict[str, Any]]:
        """Parse simplificado do XML do arXiv (sem dependência externa)."""
        results: list[dict[str, Any]] = []
        # Dividir por entrada
        entries = re.findall(r"<entry>(.*?)</entry>", xml, re.DOTALL)
        for entry in entries:
            title = self._extract_tag(entry, "title")
            arxiv_id = self._extract_tag(entry, "id")
            summary = self._extract_tag(entry, "summary")
            published = self._extract_tag(entry, "published")
            # Extrair autores
            authors = re.findall(
                r"<author>.*?<name>(.*?)</name>.*?</author>", entry, re.DOTALL
            )
            # Extrair link PDF
            pdf_url = ""
            pdf_match = re.search(r'<link[^>]*title="pdf"[^>]*href="(.*?)"', entry)
            if pdf_match:
                pdf_url = pdf_match.group(1)
            # Extrair DOI se houver
            doi = self._extract_tag(entry, "doi") or ""
            results.append({
                "id": arxiv_id,
                "title": title.strip() if title else "",
                "url": arxiv_id or "",
                "pdf_url": pdf_url,
                "year": published[:4] if published else None,
                "authors": [a.strip() for a in authors if a.strip()],
                "cited_by_count": 0,
                "type": "preprint",
                "doi": doi,
                "abstract": summary.strip()[:500] if summary else "",
                "source": "arxiv",
            })
        return results

    @staticmethod
    def _extract_tag(xml: str, tag: str) -> str | None:
        m = re.search(fr"<{tag}[^>]*>(.*?)</{tag}>", xml, re.DOTALL)
        if m:
            return m.group(1).strip()
        return None


__all__ = ["ArxivProvider"]
