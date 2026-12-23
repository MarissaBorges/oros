"""Financial reconciliation comparing internal ledger against external Google Cloud usage."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from backend.contracts.common import BaseContract, utc_now
from backend.infrastructure.persistence.database import SQLiteDatabase

from .billing_cycle import BillingCycleManager
from .financial_circuit_breaker import FinancialCircuitBreaker
from .policies import SKUCatalog
from .quota_repository import QuotaRepository


class ReconciliationOutcome(BaseContract):
    billing_account_ref: str
    billing_period: str
    discrepancy_detected: bool = False
    cost_detected: bool = False
    blocked: bool = False
    reasons: list[str] = []
    conservative_totals: dict[str, int] = {}


class BillingReconciler:
    """Apply conservative max(internal, external) consumption and trip breaker on any cost."""

    def __init__(
        self,
        db: SQLiteDatabase,
        *,
        catalog: SKUCatalog | None = None,
        cycle_manager: BillingCycleManager | None = None,
    ) -> None:
        self.db = db
        self.repo = QuotaRepository(db)
        self.breaker = FinancialCircuitBreaker(db)
        self.catalog = catalog or SKUCatalog.load()
        self.cycle_manager = cycle_manager or BillingCycleManager("America/Los_Angeles")

    def reconcile(
        self,
        *,
        billing_account_ref: str,
        external_usage_by_sku: dict[str, int] | None = None,
        reported_cost_usd: float = 0.0,
        block_on_discrepancy: bool = False,
        now: datetime | None = None,
    ) -> ReconciliationOutcome:
        window = self.cycle_manager.current_window(now)
        reasons: list[str] = []
        discrepancy = False
        cost_detected = reported_cost_usd > 0.0
        conservative_totals: dict[str, int] = {}

        if cost_detected:
            reasons.append(f"positive_cost_detected:${reported_cost_usd:.4f}")

        if external_usage_by_sku is None:
            # Unknown external consumption -> fail-closed precautionary block
            self.breaker.trip(
                billing_account_ref,
                reason="external_consumption_unknown",
                detected_cost_usd=reported_cost_usd,
            )
            return ReconciliationOutcome(
                billing_account_ref=billing_account_ref,
                billing_period=window.billing_period,
                discrepancy_detected=True,
                cost_detected=cost_detected,
                blocked=True,
                reasons=[*reasons, "external_consumption_unknown"],
            )

        with self.repo.immediate_transaction() as conn:
            for sku_key, ext_count in external_usage_by_sku.items():
                entry = self.catalog.skus.get(sku_key)
                sku_id = entry.sku_id if entry else sku_key
                row = self.repo.get_or_init_quota(
                    conn,
                    billing_account_ref=billing_account_ref,
                    sku_id=sku_id,
                    billing_period=window.billing_period,
                    free_limit=entry.monthly_free_limit if entry else None,
                    internal_limit=entry.internal_monthly_limit if entry else None,
                )
                internal_total = int(row["consumed"]) + int(row["uncertain"])
                conservative = max(internal_total, int(ext_count))
                conservative_totals[sku_key] = conservative
                if int(ext_count) > internal_total:
                    discrepancy = True
                    reasons.append(f"external_exceeds_internal:{sku_key}:{ext_count}>{internal_total}")
                    conn.execute(
                        """UPDATE google_places_quota
                           SET external_consumed = MAX(external_consumed, ?), updated_at = ?
                           WHERE billing_account_ref=? AND sku_id=? AND billing_period=?""",
                        (int(ext_count), utc_now().isoformat(), billing_account_ref, sku_id, window.billing_period),
                    )
                if entry and entry.internal_monthly_limit is not None and int(ext_count) >= entry.internal_monthly_limit:
                    reasons.append(f"external_reached_internal_limit:{sku_key}")

        should_block = cost_detected or (block_on_discrepancy and discrepancy)
        if should_block:
            self.breaker.trip(
                billing_account_ref,
                reason="; ".join(reasons),
                detected_cost_usd=reported_cost_usd,
            )

        return ReconciliationOutcome(
            billing_account_ref=billing_account_ref,
            billing_period=window.billing_period,
            discrepancy_detected=discrepancy,
            cost_detected=cost_detected,
            blocked=should_block,
            reasons=reasons,
            conservative_totals=conservative_totals,
        )
