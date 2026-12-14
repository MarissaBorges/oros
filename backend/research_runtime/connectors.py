"""Conectores de busca para o O.R.O.S. Research Runtime.

Suporta SearXNG (metabuscador auto-hospedado) como fonte primária, com fallback
para o DuckDuckGo HTML existente em ``backend.research``. Todas as buscas
respeitam o gate de URL pública (SSRF) e o isolamento de dados externos.
"""

from __future__ import annotations

import html
import json
import os
import re
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus, urlparse
from urllib.request import Request, urlopen

import httpx

from backend.config.config_manager import ConfigManager
from backend.contracts.common import utc_now
from backend.security.input_validation import isolate_external


def _validate_url(url: str) -> str:
    from backend.tools.web import validate_public_http_url

    return validate_public_http_url(url)


def _read_env_secret(key: str) -> str:
    val = (os.environ.get(key) or "").strip()
    if val:
        return val
    try:
        from dotenv import dotenv_values

        env_path = Path(__file__).resolve().parents[2] / ".env"
        if env_path.is_file():
            return str(dotenv_values(env_path).get(key) or "").strip()
    except Exception:
        pass
    return ""


class SearchResult:
    """Resultado padronizado de uma consulta de busca."""

    def __init__(
        self,
        *,
        title: str,
        url: str,
        snippet: str = "",
        source: str = "",
        fetched_at: str | None = None,
    ) -> None:
        self.title = title
        self.url = url
        self.snippet = snippet
        self.source = source
        self.fetched_at = fetched_at or utc_now().isoformat()

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "url": self.url,
            "snippet": self.snippet,
            "source": self.source,
            "fetched_at": self.fetched_at,
        }


class SearchConnector:
    """Executa consultas de busca contra um metabuscador (SearXNG) com fallback DDG."""

    def __init__(
        self,
        *,
        config_manager: ConfigManager | None = None,
        searxng_url: str | None = None,
        tavily_api_key: str | None = None,
        timeout: float = 20.0,
        max_results: int = 8,
    ) -> None:
        self.config_manager = config_manager
        self.timeout = timeout
        self.max_results = max_results
        self.tavily_api_key = (
            tavily_api_key if tavily_api_key is not None else _read_env_secret("TAVILY_API_KEY")
        ).strip()
        if searxng_url is not None:
            self.searxng_url = searxng_url.rstrip("/")
        elif config_manager is not None:
            self.searxng_url = config_manager.get().research_runtime.searxng_url.rstrip("/")
        else:
            self.searxng_url = "http://127.0.0.1:8081"

    def _cfg(self) -> ConfigManager | None:
        return self.config_manager

    def _is_offline_strict(self) -> bool:
        try:
            cfg = self._cfg()
            if cfg is None:
                return False
            return cfg.get().system.offline_mode == "strict"
        except Exception:
            return False

    def search(self, query: str, limit: int | None = None) -> list[SearchResult]:
        """Busca consultas no SearXNG; fallback para Tavily e DuckDuckGo se indisponível.

        Nunca lança exceção: se todas as fontes falharem, retorna lista vazia
        para que a pesquisa continue sem quebrar o fluxo do Answer Engine.
        """
        if self._is_offline_strict():
            return []
        limit = limit or self.max_results
        # SearXNG primário (estruturado, sem scraping de DOM alheio)
        try:
            searx_results = self._search_searxng(query, limit)
            if searx_results:
                return searx_results
        except Exception:  # noqa: BLE001
            pass

        if self.tavily_api_key:
            try:
                tavily_results = self._search_tavily(query, limit)
                if tavily_results:
                    return tavily_results
            except Exception:  # noqa: BLE001
                pass

        # Fallback para o scraping direto do DDG (mesmo comportamento legado)
        try:
            return self._search_ddg(query, limit)
        except Exception:  # noqa: BLE001
            return []

    def _search_tavily(self, query: str, limit: int) -> list[SearchResult]:
        url = _validate_url("https://api.tavily.com/search")
        payload = {
            "api_key": self.tavily_api_key,
            "query": query,
            "max_results": min(limit, 10),
            "search_depth": "basic",
        }
        with httpx.Client(timeout=min(self.timeout, 12.0)) as client:
            resp = client.post(url, json=payload, headers={"User-Agent": "OROSResearch/1.0"})
            resp.raise_for_status()
            data = resp.json()

        results: list[SearchResult] = []
        for item in (data.get("results") or [])[:limit]:
            if not isinstance(item, dict):
                continue
            raw_url = str(item.get("url") or "").strip()
            try:
                safe_url = _validate_url(raw_url)
            except Exception:
                continue
            title = str(item.get("title") or safe_url).strip() or safe_url
            snippet = str(item.get("content") or item.get("snippet") or "").strip()
            results.append(
                SearchResult(
                    title=title,
                    url=safe_url,
                    snippet=snippet,
                    source="tavily",
                )
            )
        return results

    def _search_searxng(self, query: str, limit: int) -> list[SearchResult]:
        url = f"{self.searxng_url}/search"
        params = {
            "q": query,
            "format": "json",
            "language": "pt-BR",
        }
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.get(url, params=params, headers={"User-Agent": "OROSResearch/1.0"})
            resp.raise_for_status()
            data = resp.json()

        results: list[SearchResult] = []
        for item in data.get("results", [])[:limit]:
            raw_url = str(item.get("url") or "").strip()
            try:
                safe_url = _validate_url(raw_url)
            except Exception:
                continue
            title = str(item.get("title") or safe_url).strip() or safe_url
            snippet = str(item.get("content") or item.get("snippet") or "").strip()
            results.append(
                SearchResult(
                    title=title,
                    url=safe_url,
                    snippet=snippet,
                    source="searxng",
                )
            )
        return results

    def _search_ddg(self, query: str, limit: int) -> list[SearchResult]:
        """Fallback: scraping direto do DuckDuckGo HTML (comportamento legado)."""
        from backend.research import search as ddg_search

        raw = ddg_search(query, max_results=limit)
        results: list[SearchResult] = []
        for item in raw:
            raw_url = str(item.get("url") or "").strip()
            try:
                safe_url = _validate_url(raw_url)
            except Exception:
                continue
            title = str(item.get("title") or safe_url).strip() or safe_url
            snippet = str(item.get("snippet") or "").strip()
            results.append(
                SearchResult(title=title, url=safe_url, snippet=snippet, source="duckduckgo")
            )
        return results

    def extract(self, url: str, max_chars: int = 6000) -> dict[str, Any]:
        """Extrai conteúdo de uma página (searxng quando disponível, senão extrator direto)."""
        safe_url = validate_public_http_url(url)
        try:
            return self._extract_searxng(safe_url, max_chars)
        except Exception:
            return self._extract_direct(safe_url, max_chars)

    def _extract_searxng(self, url: str, max_chars: int) -> dict[str, Any]:
        safe_url = _validate_url(url)
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.get(
                f"{self.searxng_url}/extract",
                params={"url": url, "max_chars": max_chars},
                headers={"User-Agent": "OROSResearch/1.0"},
            )
            resp.raise_for_status()
            data = resp.json()
        if not isinstance(data, dict) or not data.get("ok"):
            return {"ok": False, "url": url, "error": "searxng extract failed"}
        text = str(data.get("text") or "")[:max_chars]
        title = str(data.get("title") or url).strip() or url
        isolated = isolate_external(f"web:{url}", text or title, max_chars=min(max_chars, 6000))
        return {
            "ok": True,
            "url": url,
            "title": title,
            "text": text,
            "isolated_record": isolated,
            "source": "searxng",
        }

    def _extract_direct(self, url: str, max_chars: int) -> dict[str, Any]:
        from backend.research import extract as ddg_extract

        result = ddg_extract(url, max_chars=max_chars)
        if not isinstance(result, dict) or not result.get("ok"):
            return {"ok": False, "url": url, "error": "direct extract failed"}
        text = str(result.get("text") or "")[:max_chars]
        title = str(result.get("title") or url).strip() or url
        isolated = isolate_external(f"web:{url}", text or title, max_chars=min(max_chars, 6000))
        return {
            "ok": True,
            "url": url,
            "title": title,
            "text": text,
            "isolated_record": isolated,
            "source": "duckduckgo",
        }


__all__ = ["SearchConnector", "SearchResult"]
