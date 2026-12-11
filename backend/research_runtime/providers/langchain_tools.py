"""Optional LangChain search tools, invoked only when their API keys are present."""

from __future__ import annotations

import json
import importlib.util
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from pathlib import Path
from typing import Any

from .base import ProviderSearchResult, ProviderStatus, RetryPolicy, SearchProvider, SearchResultSemantics

logger = logging.getLogger("oros.research.providers.langchain")


def configured_tools() -> list[SearchProvider]:
    """Register paid tools only when credentials and optional packages exist."""
    try:
        from dotenv import dotenv_values
        values = dotenv_values(Path(__file__).resolve().parents[3] / ".env")
        for key in ("TAVILY_API_KEY", "EXA_API_KEY", "SERP_API_KEY"):
            if values.get(key):
                os.environ.setdefault(key, values[key])
    except ImportError:
        pass
    providers: list[SearchProvider] = []
    for name, key, package in (("tavily", "TAVILY_API_KEY", "langchain_tavily"),
                               ("exa", "EXA_API_KEY", "langchain_exa"),
                               ("google_scholar", "SERP_API_KEY", "langchain_community")):
        if os.getenv(key) and importlib.util.find_spec(package):
            providers.append(LangChainToolProvider(name))
    return providers


class LangChainToolProvider(SearchProvider):
    def __init__(self, name: str, timeout: float = 15.0) -> None:
        super().__init__(name, timeout=timeout, retry_policy=RetryPolicy(max_retries=1))

    def health_check(self) -> ProviderStatus:
        key = {"tavily": "TAVILY_API_KEY", "exa": "EXA_API_KEY", "google_scholar": "SERP_API_KEY"}.get(self.name)
        return ProviderStatus.CLOSED if key and os.getenv(key) else ProviderStatus.OPEN

    def _tool(self, limit: int):
        if self.name == "tavily":
            from langchain_tavily import TavilySearch

            return TavilySearch(max_results=limit, search_depth="basic", handle_tool_error=False)
        if self.name == "exa":
            from langchain_exa import ExaSearchResults

            return ExaSearchResults()
        if self.name == "google_scholar":
            from langchain_community.tools.google_scholar import GoogleScholarQueryRun
            from langchain_community.utilities.google_scholar import GoogleScholarAPIWrapper

            class CitedScholarWrapper(GoogleScholarAPIWrapper):
                def run(self, query: str) -> str:
                    data = self.google_scholar_engine({"q": query, "num": self.top_k_results}).get_dict()
                    if data.get("error"):
                        raise RuntimeError(data["error"])
                    return json.dumps(data.get("organic_results", [])[:self.top_k_results])

            return GoogleScholarQueryRun(api_wrapper=CitedScholarWrapper(top_k_results=limit))
        raise ValueError(f"Tool desconhecida: {self.name}")

    def search(self, query: str, limit: int = 5) -> ProviderSearchResult:
        started = time.monotonic()
        if self.health_check() != ProviderStatus.CLOSED:
            return ProviderSearchResult(self.name, query, SearchResultSemantics.UNAVAILABLE,
                                        error="credential missing", error_type="configuration")
        executor = ThreadPoolExecutor(max_workers=1)
        try:
            tool = self._tool(limit)
            args = {"query": query, "num_results": limit} if self.name == "exa" else query if self.name == "google_scholar" else {"query": query}
            future = executor.submit(tool.invoke, args)
            raw = future.result(timeout=self.timeout)
            if hasattr(raw, "results"):
                raw = raw.results
            if isinstance(raw, str):
                try:
                    raw = json.loads(raw)
                except json.JSONDecodeError as exc:
                    raise ValueError("Tool retornou texto em vez de resultados estruturados") from exc
            if isinstance(raw, dict):
                if raw.get("error"):
                    raise RuntimeError("Tool retornou erro")
                raw = raw.get("results", raw.get("organic_results", []))
            if not isinstance(raw, list):
                raise ValueError("Formato de resposta inválido da tool")
            results = []
            for item in raw[:limit]:
                if hasattr(item, "model_dump"):
                    item = item.model_dump()
                elif hasattr(item, "__dict__"):
                    item = vars(item)
                if not isinstance(item, dict):
                    continue
                url = item.get("url") or item.get("link") or ""
                if not url:
                    continue
                results.append({
                    "title": item.get("title") or url,
                    "url": url,
                    "snippet": item.get("content") or item.get("text") or item.get("summary") or item.get("snippet") or item.get("publication_info", {}).get("summary", ""),
                    "source": self.name,
                })
            logger.info("Tool %s respondeu: %d documentos", self.name, len(results))
            return ProviderSearchResult(self.name, query,
                                        SearchResultSemantics.SUCCESS if results else SearchResultSemantics.EMPTY,
                                        results=results, latency_ms=(time.monotonic() - started) * 1000)
        except FutureTimeout:
            logger.warning("Timeout na tool %s", self.name)
            return ProviderSearchResult(self.name, query, SearchResultSemantics.ERROR,
                                        error="timeout", error_type="timeout", latency_ms=(time.monotonic() - started) * 1000)
        except Exception as exc:
            logger.warning("Falha na tool %s: %s", self.name, type(exc).__name__)
            return ProviderSearchResult(self.name, query, SearchResultSemantics.ERROR,
                                        error=type(exc).__name__, error_type=self._classify_error(exc),
                                        latency_ms=(time.monotonic() - started) * 1000)
        finally:
            executor.shutdown(wait=False, cancel_futures=True)
