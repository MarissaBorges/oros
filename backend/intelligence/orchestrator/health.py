"""Health Monitor: estados operacionais de provedores (subordinado ao router)."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Optional

from . import ProviderState


@dataclass
class ProviderHealthSnapshot:
    provider_id: str
    state: ProviderState = ProviderState.HEALTHY
    latency_ms: float = 0.0
    last_error: Optional[str] = None
    checked_at: float = field(default_factory=time.time)
    consecutive_failures: int = 0
    consecutive_successes: int = 0


class HealthMonitor:
    """Acompanha o estado de saúde de cada provedor.

    Não toma decisões de roteamento sozinho: expõe snapshots que o
    Model Router consome na seleção.
    """

    def __init__(self) -> None:
        self._snapshots: dict[str, ProviderHealthSnapshot] = {}

    def snapshot(self, provider_id: str) -> ProviderHealthSnapshot:
        return self._snapshots.get(
            provider_id, ProviderHealthSnapshot(provider_id=provider_id)
        )

    def record_success(self, provider_id: str, latency_ms: float = 0.0) -> None:
        snap = self._snapshots.setdefault(
            provider_id, ProviderHealthSnapshot(provider_id=provider_id)
        )
        snap.consecutive_failures = 0
        snap.consecutive_successes += 1
        snap.latency_ms = latency_ms
        snap.last_error = None
        if snap.state in (ProviderState.DEGRADED, ProviderState.RATE_LIMITED):
            snap.state = ProviderState.HEALTHY
        snap.checked_at = time.time()

    def record_failure(
        self,
        provider_id: str,
        error: str,
        *,
        state: ProviderState = ProviderState.UNAVAILABLE,
        latency_ms: float = 0.0,
    ) -> None:
        snap = self._snapshots.setdefault(
            provider_id, ProviderHealthSnapshot(provider_id=provider_id)
        )
        snap.consecutive_successes = 0
        snap.consecutive_failures += 1
        snap.last_error = error
        snap.latency_ms = latency_ms
        snap.state = state
        snap.checked_at = time.time()

    def set_state(self, provider_id: str, state: ProviderState) -> None:
        snap = self._snapshots.setdefault(
            provider_id, ProviderHealthSnapshot(provider_id=provider_id)
        )
        snap.state = state
        snap.checked_at = time.time()

    def all_snapshots(self) -> dict[str, ProviderHealthSnapshot]:
        return dict(self._snapshots)
