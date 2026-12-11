"""Provedor agregado que combina múltiplos provedores de busca."""

from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor, wait
from typing import Any

from .base import (
    SearchProvider,
    ProviderSearchResult,
    SearchResultSemantics,
)

logger = logging.getLogger("oros.research.providers.multi")


class MultiProvider(SearchProvider):
    """Agrega múltiplos provedores e retorna resultados com semântica correta.

    Semântica:
    - SUCCESS: pelo menos um provedor retornou resultados
    - EMPTY: todos os provedores disponíveis consultados, nenhum resultado
    - PARTIAL: alguns provedores falharam, mas pelo menos um retornou resultados
    - UNAVAILABLE: nenhum provedor está disponível (todos em circuit breaker ou erro de conexão)
    - ERROR: falha interna na execução do agregador
    """

    def __init__(
        self,
        providers: list[SearchProvider] | None = None,
        timeout: float = 15.0,
        retry_policy=None,
        circuit_breaker=None,
    ) -> None:
        super().__init__("multi", timeout=timeout, retry_policy=retry_policy, circuit_breaker=circuit_breaker)
        self.providers: list[SearchProvider] = providers or []

    def register(self, provider: SearchProvider) -> None:
        """Registra um novo provedor."""
        self.providers.append(provider)

    def health_check(self) -> str:  # type: ignore[override]
        from .base import ProviderStatus
        # MultiProvider está disponível se pelo menos um provedor estiver
        for p in self.providers:
            if p.is_available():
                return ProviderStatus.CLOSED
        return ProviderStatus.OPEN

    def search(self, query: str, limit: int = 5) -> ProviderSearchResult:
        """Executa busca em todos os provedores disponíveis."""
        start = time.time()
        if not self.providers:
            return ProviderSearchResult(
                provider=self.name,
                query=query,
                semantics=SearchResultSemantics.UNAVAILABLE,
                error="nenhum provedor registrado",
                error_type="configuration",
                latency_ms=(time.time() - start) * 1000,
            )

        # Verificar quais provedores estão disponíveis
        try:
            available = [p for p in self.providers if p.is_available()]
        except Exception:
            logger.exception("Falha interna ao verificar provedores")
            return ProviderSearchResult(
                provider=self.name, query=query, semantics=SearchResultSemantics.ERROR,
                error="falha interna ao verificar provedores", error_type="internal",
                latency_ms=(time.time() - start) * 1000,
            )
        if not available:
            return ProviderSearchResult(
                provider=self.name,
                query=query,
                semantics=SearchResultSemantics.UNAVAILABLE,
                error="todos os provedores indisponíveis (circuit breaker)",
                error_type="circuit_breaker",
                latency_ms=(time.time() - start) * 1000,
            )

        # Executar busca em todos os provedores disponíveis (em paralelo)
        all_results: list[dict[str, Any]] = []
        provider_results: list[ProviderSearchResult] = []
        failed_providers = len(self.providers) - len(available)
        responded_providers = 0

        def _search_provider(provider: SearchProvider) -> ProviderSearchResult:
            return provider.search_with_retry(query, min(limit, 5))

        executor = ThreadPoolExecutor(max_workers=len(available))
        try:
            future_to_provider = {
                executor.submit(_search_provider, p): p for p in available
            }
            done, pending = wait(future_to_provider, timeout=self.timeout)
            for future in pending:
                provider = future_to_provider[future]
                future.cancel()
                failed_providers += 1
                provider_results.append(ProviderSearchResult(
                    provider=provider.name, query=query,
                    semantics=SearchResultSemantics.UNAVAILABLE,
                    error="aggregate timeout", error_type="timeout",
                ))
                logger.warning("Provedor %s excedeu timeout agregado", provider.name)
            for future in done:
                provider = future_to_provider[future]
                try:
                    result = future.result()
                    provider_results.append(result)
                    if result.semantics in (SearchResultSemantics.ERROR, SearchResultSemantics.UNAVAILABLE):
                        failed_providers += 1
                        logger.warning(
                            "Provedor %s falhou: %s",
                            provider.name, result.error or "erro desconhecido",
                        )
                    else:
                        responded_providers += 1
                        all_results.extend(result.results)
                except Exception as exc_inner:  # noqa: BLE001
                    failed_providers += 1
                    exc_msg = str(exc_inner) if exc_inner else "exceção sem mensagem"
                    logger.error(
                        "Provedor %s lançou exceção: %s", provider.name, exc_msg
                    )
                    provider_results.append(ProviderSearchResult(
                        provider=provider.name,
                        query=query,
                        semantics=SearchResultSemantics.ERROR,
                        error=exc_msg,
                        error_type="unknown",
                        latency_ms=0.0,
                    ))
        except Exception:
            logger.exception("Falha interna no agregador de pesquisa")
            return ProviderSearchResult(
                provider=self.name, query=query, semantics=SearchResultSemantics.ERROR,
                error="falha interna no agregador", error_type="internal",
                latency_ms=(time.time() - start) * 1000,
            )
        finally:
            executor.shutdown(wait=False, cancel_futures=True)

        # Determinar semântica
        has_results = len(all_results) > 0

        if responded_providers == 0:
            semantics = SearchResultSemantics.UNAVAILABLE
        elif failed_providers > 0:
            semantics = SearchResultSemantics.PARTIAL
        elif has_results:
            semantics = SearchResultSemantics.SUCCESS
        else:
            semantics = SearchResultSemantics.EMPTY

        # Intercalar fontes para que o limite não esconda todos os provedores
        # que concluíram depois do primeiro.
        seen = set()
        unique_results = []
        by_provider = {r.provider: r.results for r in provider_results}
        for offset in range(limit):
            for provider in self.providers:
                items = by_provider.get(provider.name, [])
                if offset >= len(items):
                    continue
                result = items[offset]
                key = result.get("url", "") or result.get("title", "")
                if key and key not in seen:
                    seen.add(key)
                    unique_results.append(result)
                    if len(unique_results) >= limit:
                        break
            if len(unique_results) >= limit:
                break

        latency_ms = (time.time() - start) * 1000
        return ProviderSearchResult(
            provider=self.name,
            query=query,
            semantics=semantics,
            results=unique_results,
            latency_ms=latency_ms,
            provider_results=[r.to_dict() for r in provider_results],
        )

    def get_provider_status(self) -> dict[str, str]:
        """Retorna o status de cada provedor."""
        return {p.name: p.circuit_breaker.status.value for p in self.providers}

    def get_metrics(self) -> dict[str, dict[str, Any]]:
        """Retorna métricas de cada provedor."""
        return {
            p.name: {
                "total_requests": p.metrics.total_requests,
                "successful_requests": p.metrics.successful_requests,
                "failed_requests": p.metrics.failed_requests,
                "success_rate": p.metrics.success_rate,
                "avg_latency_ms": p.metrics.avg_latency_ms,
                "circuit_breaker": p.circuit_breaker.status.value,
            }
            for p in self.providers
        }


__all__ = ["MultiProvider"]
