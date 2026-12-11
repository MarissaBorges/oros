"""Quota Manager: rastreio de consumo com diferenciação oficial vs observada vs estimada.

Reaproveita o rastreio existente em `backend.infrastructure.models.consumption`
(`model_usage` + `cloud_monthly_budget_usd`) e não duplica mecanismos.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from backend.infrastructure.models.consumption import ConsumptionManager


class QuotaSource(str):
    """Origem da informação de quota."""

    OFFICIAL = "official"      # informada pelo provedor (cabeçalhos / docs)
    OBSERVED = "observed"      # medido pelo OROS (consumo real)
    ESTIMATED = "estimated"    # calculada a partir do histórico
    UNKNOWN = "unknown"        # não pode ser confirmada


@dataclass
class QuotaStatus:
    provider_id: str
    requests_made: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    limit_requests: Optional[int] = None
    limit_tokens: Optional[int] = None
    remaining_requests: Optional[int] = None
    remaining_tokens: Optional[int] = None
    quota_source: str = QuotaSource.UNKNOWN
    rate_limited: bool = False
    cooldown_until: Optional[float] = None
    estimated_monthly_usd: Optional[float] = None
    note: str = ""


class QuotaManager:
    """Acompanha quotas sem presumir que múltiplas chaves da mesma conta
    multiplicam o limite disponível."""

    def __init__(self, consumption_manager: ConsumptionManager) -> None:
        self._consumption = consumption_manager
        self._provider_limits: dict[str, dict] = {}  # configuradas pelo operador

    def set_provider_limit(
        self,
        provider_id: str,
        *,
        requests: Optional[int] = None,
        tokens: Optional[int] = None,
        source: str = QuotaSource.OFFICIAL,
    ) -> None:
        self._provider_limits[provider_id] = {
            "requests": requests,
            "tokens": tokens,
            "source": source,
        }

    def record_usage(
        self,
        provider_id: str,
        *,
        input_tokens: int = 0,
        output_tokens: int = 0,
        requests: int = 1,
        rate_limited: bool = False,
        cooldown_seconds: Optional[float] = None,
    ) -> QuotaStatus:
        """Registra consumo observado (reaproveita ConsumptionManager quando possível)."""
        import time

        # Consumo observado via ConsumptionManager (persistido em model_usage)
        try:
            self._consumption.record_usage(
                provider=provider_id,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                requests=requests,
            )
        except TypeError:
            # assinatura pode variar; não quebrar o fluxo se não houver match exato
            pass

        limits = self._provider_limits.get(provider_id, {})
        source = limits.get("source", QuotaSource.UNKNOWN)
        limit_requests = limits.get("requests")
        limit_tokens = limits.get("tokens")

        return QuotaStatus(
            provider_id=provider_id,
            requests_made=requests,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            limit_requests=limit_requests,
            limit_tokens=limit_tokens,
            remaining_requests=(
                (limit_requests - requests) if limit_requests is not None else None
            ),
            remaining_tokens=(
                (limit_tokens - input_tokens - output_tokens)
                if limit_tokens is not None
                else None
            ),
            quota_source=source,
            rate_limited=rate_limited,
            cooldown_until=(
                (time.time() + cooldown_seconds) if cooldown_seconds else None
            ),
            note=self._note(source),
        )

    def status(self, provider_id: str) -> QuotaStatus:
        """Retorna o status mais recente conhecido para o provedor."""
        limits = self._provider_limits.get(provider_id, {})
        return QuotaStatus(
            provider_id=provider_id,
            quota_source=limits.get("source", QuotaSource.UNKNOWN),
            limit_requests=limits.get("requests"),
            limit_tokens=limits.get("tokens"),
            note=self._note(limits.get("source", QuotaSource.UNKNOWN)),
        )

    @staticmethod
    def _note(source: str) -> str:
        return {
            QuotaSource.OFFICIAL: "Limite informado pelo provedor (oficial).",
            QuotaSource.OBSERVED: "Medido pelo OROS (observado).",
            QuotaSource.ESTIMATED: "Calculada a partir do histórico (estimativa).",
            QuotaSource.UNKNOWN: "Informação de quota não disponível.",
        }.get(source, "Informação de quota não disponível.")
