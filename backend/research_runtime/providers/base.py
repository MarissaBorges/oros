"""Classes base para provedores de busca do O.R.O.S. Research Runtime.

Fornece:
- SearchProvider: interface base para todos os provedores
- ProviderSearchResult: resultado padronizado de um provedor
- ProviderStatus: status de health check
- SearchResultSemantics: semântica de resultado (SUCCESS, EMPTY, PARTIAL, UNAVAILABLE, ERROR)
- CircuitBreaker: evita chamadas repetidas a provedores com falha
- RetryPolicy: retry com backoff exponencial
- ProviderMetrics: registro de latência e taxa de sucesso
"""

from __future__ import annotations

import time
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


logger = logging.getLogger("oros.research.providers")


class SearchResultSemantics(Enum):
    """Semântica do resultado de uma pesquisa."""

    SUCCESS = "success"      # Pesquisa concluída com resultados
    EMPTY = "empty"          # Fontes consultadas, nenhuma informação encontrada
    PARTIAL = "partial"      # Apenas parte das fontes respondeu
    UNAVAILABLE = "unavailable"  # Nenhuma fonte disponível
    ERROR = "error"          # Falha interna na execução


class ProviderStatus(Enum):
    """Status de um provedor no circuit breaker."""

    CLOSED = "closed"        # Funcionando normalmente
    OPEN = "open"            # Bloqueado por falhas recentes
    HALF_OPEN = "half_open"  # Testando se se recuperou


@dataclass
class ProviderSearchResult:
    """Resultado padronizado de um provedor de busca."""

    provider: str
    query: str
    semantics: SearchResultSemantics
    results: list[dict[str, Any]] = field(default_factory=list)
    latency_ms: float = 0.0
    error: str | None = None
    error_type: str | None = None  # "network" | "timeout" | "api_error" | "rate_limit" | "unknown"
    timestamp: float = field(default_factory=time.time)
    provider_results: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "query": self.query,
            "semantics": self.semantics.value,
            "results": self.results,
            "latency_ms": self.latency_ms,
            "error": self.error,
            "error_type": self.error_type,
            "timestamp": self.timestamp,
            "provider_results": self.provider_results,
        }


@dataclass
class ProviderMetrics:
    """Métricas de um provedor (latência e taxa de sucesso)."""

    total_requests: int = 0
    successful_requests: int = 0
    failed_requests: int = 0
    total_latency_ms: float = 0.0
    last_success: float | None = None
    last_failure: float | None = None

    @property
    def success_rate(self) -> float:
        if self.total_requests == 0:
            return 0.0
        return self.successful_requests / self.total_requests

    @property
    def avg_latency_ms(self) -> float:
        if self.total_requests == 0:
            return 0.0
        return self.total_latency_ms / self.total_requests

    def record(self, latency_ms: float, success: bool) -> None:
        self.total_requests += 1
        self.total_latency_ms += latency_ms
        if success:
            self.successful_requests += 1
            self.last_success = time.time()
        else:
            self.failed_requests += 1
            self.last_failure = time.time()


class CircuitBreaker:
    """Circuit breaker para evitar chamadas repetidas a provedores com falha."""

    def __init__(
        self,
        failure_threshold: int = 5,
        recovery_timeout: float = 30.0,
        half_open_max_calls: int = 3,
    ) -> None:
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.half_open_max_calls = half_open_max_calls
        self.status = ProviderStatus.CLOSED
        self.failure_count = 0
        self.last_failure_time: float | None = None
        self.half_open_calls = 0

    def can_execute(self) -> bool:
        """Verifica se o circuito permite execução."""
        if self.status == ProviderStatus.CLOSED:
            return True
        if self.status == ProviderStatus.OPEN:
            if self.last_failure_time and (
                time.time() - self.last_failure_time >= self.recovery_timeout
            ):
                self.status = ProviderStatus.HALF_OPEN
                self.half_open_calls = 0
                return True
            return False
        if self.status == ProviderStatus.HALF_OPEN:
            if self.half_open_calls < self.half_open_max_calls:
                self.half_open_calls += 1
                return True
            return False
        return False

    def record_success(self) -> None:
        """Registra sucesso e fecha o circuito."""
        self.status = ProviderStatus.CLOSED
        self.failure_count = 0
        self.half_open_calls = 0

    def record_failure(self) -> None:
        """Registra falha e pode abrir o circuito."""
        self.failure_count += 1
        self.last_failure_time = time.time()
        if self.status == ProviderStatus.HALF_OPEN:
            self.status = ProviderStatus.OPEN
        elif self.failure_count >= self.failure_threshold:
            self.status = ProviderStatus.OPEN


class RetryPolicy:
    """Política de retry com backoff exponencial."""

    def __init__(
        self,
        max_retries: int = 3,
        base_delay: float = 1.0,
        max_delay: float = 30.0,
        backoff_factor: float = 2.0,
    ) -> None:
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.backoff_factor = backoff_factor

    def delay(self, attempt: int) -> float:
        """Calcula o delay para a tentativa dada (baseada em 0)."""
        delay = self.base_delay * (self.backoff_factor**attempt)
        return min(delay, self.max_delay)


class SearchProvider(ABC):
    """Interface base para provedores de busca."""

    def __init__(
        self,
        name: str,
        timeout: float = 15.0,
        retry_policy: RetryPolicy | None = None,
        circuit_breaker: CircuitBreaker | None = None,
    ) -> None:
        self.name = name
        self.timeout = timeout
        self.retry_policy = retry_policy or RetryPolicy()
        self.circuit_breaker = circuit_breaker or CircuitBreaker()
        self.metrics = ProviderMetrics()

    @abstractmethod
    def health_check(self) -> ProviderStatus:
        """Verifica se o provedor está disponível."""
        ...

    @abstractmethod
    def search(self, query: str, limit: int = 5) -> ProviderSearchResult:
        """Executa uma busca e retorna resultados padronizados."""
        ...

    def is_available(self) -> bool:
        """Verifica se o provedor pode ser chamado (circuit breaker + health)."""
        return self.circuit_breaker.can_execute()

    def _classify_error(self, exc: Exception) -> str:
        """Classifica o tipo de erro."""
        exc_name = type(exc).__name__
        exc_msg = str(exc).lower()
        if "timeout" in exc_name.lower() or "timeout" in exc_msg:
            return "timeout"
        if "rate limit" in exc_msg or "429" in exc_msg:
            return "rate_limit"
        if "connect" in exc_name.lower() or "connect" in exc_msg or "name resolution" in exc_msg or "network" in exc_msg or "gaierror" in exc_name.lower():
            return "network"
        if "40" in exc_msg or "50" in exc_msg:
            return "api_error"
        return "unknown"

    def _record_result(self, result: ProviderSearchResult) -> None:
        """Registra métricas e atualiza circuit breaker."""
        failed = result.semantics in (SearchResultSemantics.ERROR, SearchResultSemantics.UNAVAILABLE)
        self.metrics.record(result.latency_ms, not failed)
        if failed:
            self.circuit_breaker.record_failure()
        else:
            self.circuit_breaker.record_success()

    def search_with_retry(self, query: str, limit: int = 5) -> ProviderSearchResult:
        """Executa busca com retry e circuit breaker."""
        if not self.circuit_breaker.can_execute():
            return ProviderSearchResult(
                provider=self.name,
                query=query,
                semantics=SearchResultSemantics.UNAVAILABLE,
                error="circuit breaker open",
                error_type="circuit_breaker",
            )

        last_result: ProviderSearchResult | None = None
        for attempt in range(self.retry_policy.max_retries + 1):
            start = time.time()
            try:
                result = self.search(query, limit)
                result.latency_ms = (time.time() - start) * 1000
                self._record_result(result)
                if result.semantics != SearchResultSemantics.ERROR:
                    return result
                last_result = result
            except Exception as exc:  # noqa: BLE001
                try:
                    error_type = self._classify_error(exc)
                    error_msg = str(exc) if exc else "exceção sem mensagem"
                except Exception:
                    error_type = "unknown"
                    error_msg = "exceção não capturada"
                result = ProviderSearchResult(
                    provider=self.name,
                    query=query,
                    semantics=SearchResultSemantics.ERROR,
                    error=error_msg,
                    error_type=error_type,
                    latency_ms=(time.time() - start) * 1000,
                )
                self._record_result(result)
                last_result = result

            if attempt < self.retry_policy.max_retries:
                if last_result and last_result.error_type == "network":
                    break
                delay = self.retry_policy.delay(attempt)
                exc_msg = last_result.error if last_result and last_result.error else "erro desconhecido"
                logger.warning(
                    "Provedor %s falhou (tentativa %d/%d), retry em %.1fs: %s",
                    self.name, attempt + 1, self.retry_policy.max_retries + 1, delay, exc_msg,
                )
                time.sleep(delay)

        return last_result or ProviderSearchResult(
            provider=self.name,
            query=query,
            semantics=SearchResultSemantics.ERROR,
            error="max retries exceeded",
            error_type="unknown",
        )


__all__ = [
    "SearchResultSemantics",
    "ProviderStatus",
    "ProviderSearchResult",
    "ProviderMetrics",
    "CircuitBreaker",
    "RetryPolicy",
    "SearchProvider",
]
