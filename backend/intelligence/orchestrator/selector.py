"""Estratégia de seleção do Model Router (subordinada a model_router.py).

Considera tipo de tarefa, capacidades, prioridade do usuário, disponibilidade,
quota conhecida, latência observada, limites de hardware, qualidade e histórico
de falhas. Não duplica a lógica de VRAM já presente em model_router.py.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from backend.contracts.models import ModelProfile, ModelRequest

from . import ProviderState
from .circuit_breaker import CircuitBreaker
from .health import HealthMonitor, ProviderHealthSnapshot
from .quotas import QuotaManager, QuotaSource


@dataclass
class SelectionInput:
    request: ModelRequest
    provider_health: dict[str, ProviderHealthSnapshot]
    circuit_states: dict[str, ProviderState]
    quota_status: dict[str, QuotaStatus]
    available_vram_mb: Optional[int] = None
    user_priority: Optional[str] = None


@dataclass
class SelectionOutput:
    chosen_provider: str
    chosen_model: str
    reason: str
    skipped: list[str] = None  # provedores pulados e por que


class ModelSelector:
    """Regras de seleção que alimentam o model_router.py.

    O router continua sendo o único a tomar a decisão final; este módulo apenas
    pontua e filtra candidatos com base em disponibilidade, quota e health.
    """

    def __init__(
        self,
        health: HealthMonitor,
        breaker: CircuitBreaker,
        quotas: QuotaManager,
    ) -> None:
        self._health = health
        self._breaker = breaker
        self._quotas = quotas

    def select(
        self,
        candidates: list[tuple[str, str]],  # (provider_id, model_name)
        input: SelectionInput,
    ) -> SelectionOutput:
        skipped: list[str] = []
        viable: list[tuple[str, str, float]] = []  # (provider, model, score)

        for provider_id, model_name in candidates:
            health = input.provider_health.get(provider_id)
            state = input.circuit_states.get(provider_id, ProviderState.HEALTHY)
            quota = input.quota_status.get(provider_id)

            # 1. circuit breaker / health: provedores bloqueados são pulados
            if not self._breaker.allow_request(provider_id):
                skipped.append(f"{provider_id}:{state.value}")
                continue
            if health is not None and health.state.blocks_new_requests():
                skipped.append(f"{provider_id}:{health.state.value}")
                continue

            # 2. quota esgotada
            if quota is not None and quota.rate_limited:
                skipped.append(f"{provider_id}:rate_limited")
                continue

            # 3. pontuação baseada em prioridade do usuário, health e latência
            score = 1.0
            if input.user_priority and provider_id == input.user_priority:
                score += 2.0
            if health is not None:
                if health.state == ProviderState.DEGRADED:
                    score *= 0.5
                score -= min(health.latency_ms / 1000.0, 1.0) * 0.5

            # 4. preferência por modelos com quota oficial conhecida (não estimada)
            if quota is not None and quota.quota_source == QuotaSource.OFFICIAL:
                score += 0.5

            viable.append((provider_id, model_name, score))

        if not viable:
            return SelectionOutput(
                chosen_provider="",
                chosen_model="",
                reason="no_viable_provider",
                skipped=skipped,
            )

        # escolhe o de maior score; empate desfaz por ordem de lista (prioridade do catálogo)
        viable.sort(key=lambda x: x[2], reverse=True)
        provider, model, score = viable[0]
        return SelectionOutput(
            chosen_provider=provider,
            chosen_model=model,
            reason=f"selected_by_score:{score:.2f}",
            skipped=skipped,
        )
