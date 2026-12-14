"""Persistent financial circuit breaker for Google Places zero-cost protection."""

from __future__ import annotations

from typing import Any

from backend.infrastructure.persistence.database import SQLiteDatabase

from .quota_repository import QuotaRepository


class FinancialCircuitBreaker:
    """Persistently halt Google Places execution on any detected cost, drift, or DB failure."""

    def __init__(self, db: SQLiteDatabase) -> None:
        self.repo = QuotaRepository(db)

    def is_blocked(self, billing_account_ref: str) -> tuple[bool, str]:
        try:
            state = self.repo.get_circuit_state(billing_account_ref)
            return bool(state["blocked"]), str(state["reason"] or "")
        except Exception as exc:
            return True, f"circuit_state_unreadable:{exc}"

    def trip(
        self,
        billing_account_ref: str,
        *,
        reason: str,
        detected_cost_usd: float = 0.0,
    ) -> None:
        self.repo.set_circuit_state(
            billing_account_ref,
            blocked=True,
            reason=reason,
            detected_cost_usd=detected_cost_usd,
        )

    def reset(self, billing_account_ref: str, *, operator_reason: str) -> None:
        if not operator_reason.strip():
            raise ValueError("Explicit operator reason required to reset financial circuit breaker")
        self.repo.set_circuit_state(
            billing_account_ref,
            blocked=False,
            reason=f"reset:{operator_reason.strip()}",
            detected_cost_usd=0.0,
        )

    def status(self, billing_account_ref: str) -> dict[str, Any]:
        return self.repo.get_circuit_state(billing_account_ref)
