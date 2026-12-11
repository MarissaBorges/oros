"""Circuit Breaker: impede tentativas repetidas contra provedores falhos.

Estados: HEALTHY, DEGRADED, RATE_LIMITED, COOLDOWN, AUTH_ERROR, UNAVAILABLE, DISABLED.
Inclui política de recuperação (testes periódicos após cooldown).
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Optional

from .health import ProviderState


@dataclass
class CircuitBreakerEntry:
    provider_id: str
    state: ProviderState = ProviderState.HEALTHY
    failure_count: int = 0
    success_count: int = 0
    last_failure_at: Optional[float] = None
    last_success_at: Optional[float] = None
    cooldown_until: Optional[float] = None
    half_open_trial: bool = False


class CircuitBreaker:
    """Circuito por provedor com recuperação automática.

    - Falhas consecutivas levam o provedor para DEGRADED -> UNAVAILABLE.
    - Rate limit / auth error levam direto para RATE_LIMITED / AUTH_ERROR.
    - COOLDOWN suspende novas tentativas até o tempo expirar; então entra em
      half-open (tentativa de recuperação).
    """

    def __init__(
        self,
        *,
        failure_threshold: int = 3,
        cooldown_seconds: float = 60.0,
        half_open_max_trials: int = 1,
    ) -> None:
        self._failure_threshold = failure_threshold
        self._cooldown_seconds = cooldown_seconds
        self._half_open_max_trials = half_open_max_trials
        self._entries: dict[str, CircuitBreakerEntry] = {}

    def entry(self, provider_id: str) -> CircuitBreakerEntry:
        return self._entries.setdefault(
            provider_id, CircuitBreakerEntry(provider_id=provider_id)
        )

    def allow_request(self, provider_id: str) -> bool:
        """Retorna False se o provedor estiver em cooldown/desabilitado/etc."""
        ent = self.entry(provider_id)
        now = time.time()

        if ent.state == ProviderState.DISABLED:
            return False
        if ent.state == ProviderState.AUTH_ERROR:
            return False
        if ent.state == ProviderState.RATE_LIMITED:
            return False
        if ent.state == ProviderState.COOLDOWN:
            if ent.cooldown_until is not None and now >= ent.cooldown_until:
                # entra em half-open para tentar recuperação
                ent.state = ProviderState.HEALTHY
                ent.half_open_trial = True
                return True
            return False
        if ent.state == ProviderState.HEALTHY:
            return True
        if ent.state == ProviderState.DEGRADED:
            return True  # degraded ainda permite, mas com aviso
        if ent.state == ProviderState.UNAVAILABLE:
            if ent.cooldown_until is not None and now >= ent.cooldown_until:
                ent.state = ProviderState.HEALTHY
                ent.half_open_trial = True
                return True
            return False
        return True

    def record_success(self, provider_id: str) -> None:
        ent = self.entry(provider_id)
        ent.failure_count = 0
        ent.success_count += 1
        ent.last_success_at = time.time()
        ent.half_open_trial = False
        ent.state = ProviderState.HEALTHY

    def record_failure(
        self,
        provider_id: str,
        *,
        state: ProviderState = ProviderState.UNAVAILABLE,
        cooldown_seconds: Optional[float] = None,
    ) -> None:
        ent = self.entry(provider_id)
        ent.failure_count += 1
        ent.last_failure_at = time.time()
        ent.half_open_trial = False
        ent.state = state

        if state == ProviderState.RATE_LIMITED:
            ent.cooldown_until = (
                time.time() + (cooldown_seconds or self._cooldown_seconds)
            )
        elif state == ProviderState.AUTH_ERROR:
            ent.cooldown_until = None  # permanece até correção manual da credencial
        elif ent.failure_count >= self._failure_threshold:
            ent.cooldown_until = (
                time.time() + (cooldown_seconds or self._cooldown_seconds)
            )
            ent.state = ProviderState.COOLDOWN

    def reset(self, provider_id: str) -> None:
        """Reabilita um provedor (uso do operador via interface)."""
        if provider_id in self._entries:
            ent = self._entries[provider_id]
            ent.state = ProviderState.HEALTHY
            ent.failure_count = 0
            ent.cooldown_until = None
            ent.half_open_trial = False
