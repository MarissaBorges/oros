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
        self._usage_state: dict[str, dict[str, Any]] = {}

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
        if provider_id not in self._usage_state:
            base_reqs = base_in = base_out = 0
            if provider_id not in ("local", "llama_cpp"):
                try:
                    ms = self._consumption.monthly_status(provider=provider_id)
                    base_reqs = int(ms.get("requests", 0))
                    base_in = int(ms.get("input_tokens", 0))
                    base_out = int(ms.get("output_tokens", 0))
                except Exception:
                    pass
            self._usage_state[provider_id] = {
                "requests": base_reqs,
                "input_tokens": base_in,
                "output_tokens": base_out,
                "rate_limited": False,
                "cooldown_until": None,
            }
        state = self._usage_state[provider_id]
        state["requests"] += requests
        state["input_tokens"] += input_tokens
        state["output_tokens"] += output_tokens
        state["rate_limited"] = bool(rate_limited)
        state["cooldown_until"] = (time.time() + cooldown_seconds) if cooldown_seconds else None

        limits = self._provider_limits.get(provider_id, {})
        source = limits.get("source", QuotaSource.OBSERVED if limits else QuotaSource.UNKNOWN)
        limit_requests = limits.get("requests")
        limit_tokens = limits.get("tokens")

        return QuotaStatus(
            provider_id=provider_id,
            requests_made=state["requests"],
            input_tokens=state["input_tokens"],
            output_tokens=state["output_tokens"],
            limit_requests=limit_requests,
            limit_tokens=limit_tokens,
            remaining_requests=(
                (limit_requests - state["requests"]) if limit_requests is not None else None
            ),
            remaining_tokens=(
                (limit_tokens - state["input_tokens"] - state["output_tokens"])
                if limit_tokens is not None
                else None
            ),
            quota_source=source,
            rate_limited=rate_limited,
            cooldown_until=state["cooldown_until"],
            note=self._note(source),
        )

    def status(self, provider_id: str) -> QuotaStatus:
        """Retorna o status mais recente conhecido para o provedor."""
        import time

        limits = self._provider_limits.get(provider_id, {})
        state = self._usage_state.get(provider_id)
        db_reqs = db_in = db_out = 0
        if provider_id not in ("local", "llama_cpp"):
            try:
                ms = self._consumption.monthly_status(provider=provider_id)
                db_reqs = int(ms.get("requests", 0))
                db_in = int(ms.get("input_tokens", 0))
                db_out = int(ms.get("output_tokens", 0))
            except Exception:
                pass
        if state is None:
            reqs, in_tok, out_tok = db_reqs, db_in, db_out
            cooldown_until = None
            rate_limited = False
        else:
            reqs = max(int(state.get("requests", 0)), db_reqs)
            in_tok = max(int(state.get("input_tokens", 0)), db_in)
            out_tok = max(int(state.get("output_tokens", 0)), db_out)
            cooldown_until = state.get("cooldown_until")
            rate_limited = bool(state.get("rate_limited", False))
        if rate_limited and cooldown_until is not None and time.time() >= cooldown_until:
            rate_limited = False
            state["rate_limited"] = False
            state["cooldown_until"] = None
        limit_requests = limits.get("requests")
        limit_tokens = limits.get("tokens")
        if limit_requests is not None and reqs >= limit_requests:
            rate_limited = True
        if limit_tokens is not None and (in_tok + out_tok) >= limit_tokens:
            rate_limited = True
        try:
            if provider_id not in ("local", "llama_cpp") and self._consumption.balance().get("remaining_usd", 1.0) <= 0.0:
                rate_limited = True
        except Exception:
            pass
        return QuotaStatus(
            provider_id=provider_id,
            requests_made=reqs,
            input_tokens=in_tok,
            output_tokens=out_tok,
            quota_source=limits.get("source", QuotaSource.UNKNOWN),
            limit_requests=limit_requests,
            limit_tokens=limit_tokens,
            remaining_requests=(limit_requests - reqs) if limit_requests is not None else None,
            remaining_tokens=(limit_tokens - in_tok - out_tok) if limit_tokens is not None else None,
            rate_limited=rate_limited,
            cooldown_until=cooldown_until,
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
