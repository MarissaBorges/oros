"""Atomic Quota Manager with multi-level caps, uncertain accounting, and fail-closed safety."""

from __future__ import annotations

import math
from datetime import datetime
from typing import Any, Literal

from backend.contracts.common import BaseContract, make_id, utc_now
from backend.infrastructure.persistence.database import SQLiteDatabase

from .billing_cycle import BillingCycleManager
from .policies import (
    CatalogEntry,
    FinancialCircuitOpenError,
    SKUCatalog,
    compute_alert_level,
)
from .quota_repository import QuotaRepository
from .rate_limiter import PlacesRateLimiter
from .usage_ledger import UsageLedger


class QuotaReservation(BaseContract):
    authorized: bool
    reservation_id: str | None = None
    sku_key: str
    sku_id: str
    billing_account_ref: str
    billing_period: str
    billing_day: str
    units: int = 1
    reason: str = ""
    remaining_after: int | None = None


class QuotaManager:
    """Transactional quota admission and settlement for Google Places zero-cost control."""

    def __init__(
        self,
        db: SQLiteDatabase,
        *,
        catalog: SKUCatalog | None = None,
        cycle_manager: BillingCycleManager | None = None,
        rate_limiter: PlacesRateLimiter | None = None,
        safety_margin: float = 0.05,
        distribution_mode: Literal["adaptive", "intensive"] = "adaptive",
        enforce_daily_limit: bool = True,
        enforce_minute_limit: bool = True,
        per_search_limit: int | None = 5,
    ) -> None:
        self.db = db
        self.repo = QuotaRepository(db)
        self.ledger = UsageLedger(db)
        self.catalog = catalog or SKUCatalog.load()
        self.cycle_manager = cycle_manager or BillingCycleManager("America/Los_Angeles")
        self.rate_limiter = rate_limiter or PlacesRateLimiter()
        self.safety_margin = safety_margin
        self.distribution_mode = distribution_mode
        self.enforce_daily_limit = enforce_daily_limit
        self.enforce_minute_limit = enforce_minute_limit
        self.per_search_limit = per_search_limit

    @staticmethod
    def _effective_internal_limit(entry: CatalogEntry, safety_margin: float) -> int | None:
        if entry.monthly_free_limit is None:
            return None
        computed = math.floor(entry.monthly_free_limit * (1.0 - safety_margin))
        if entry.internal_monthly_limit is not None:
            return min(entry.internal_monthly_limit, computed)
        return computed

    def reserve_atomic(
        self,
        *,
        billing_account_ref: str,
        sku_key: str,
        endpoint: str,
        field_mask: str = "",
        units: int = 1,
        search_id: str | None = None,
        now: datetime | None = None,
        bypass_rate_limit: bool = False,
    ) -> QuotaReservation:
        """Atomically verify circuit breaker + multi-level limits and reserve quota before sending."""
        if units < 1:
            raise ValueError("Reservation units must be >= 1")

        entry = self.catalog.get_sku(sku_key)
        window = self.cycle_manager.current_window(now)
        internal_limit = self._effective_internal_limit(entry, self.safety_margin)

        try:
            circuit = self.repo.get_circuit_state(billing_account_ref)
        except Exception as exc:
            # Fail-closed on DB read error/corruption
            raise FinancialCircuitOpenError(f"Quota DB unavailable (fail-closed): {exc}") from exc

        if circuit["blocked"]:
            return QuotaReservation(
                authorized=False,
                sku_key=sku_key,
                sku_id=entry.sku_id,
                billing_account_ref=billing_account_ref,
                billing_period=window.billing_period,
                billing_day=window.billing_day,
                units=units,
                reason=f"circuit_breaker_open:{circuit['reason']}",
            )

        if not bypass_rate_limit:
            ok_rate, rate_reason = self.rate_limiter.check_and_consume(
                billing_account_ref=billing_account_ref,
                sku_id=entry.sku_id,
                minute_limit=entry.minute_limit if self.enforce_minute_limit else None,
                search_id=search_id,
                per_search_limit=self.per_search_limit,
            )
            if not ok_rate:
                self.ledger.record_blocked_attempt(
                    billing_account_ref=billing_account_ref,
                    sku_id=entry.sku_id,
                    billing_period=window.billing_period,
                    endpoint=endpoint,
                    field_mask=field_mask,
                    reason=rate_reason,
                    search_id=search_id,
                )
                return QuotaReservation(
                    authorized=False,
                    sku_key=sku_key,
                    sku_id=entry.sku_id,
                    billing_account_ref=billing_account_ref,
                    billing_period=window.billing_period,
                    billing_day=window.billing_day,
                    units=units,
                    reason=rate_reason,
                )

        try:
            with self.repo.immediate_transaction() as conn:
                row = self.repo.get_or_init_quota(
                    conn,
                    billing_account_ref=billing_account_ref,
                    sku_id=entry.sku_id,
                    billing_period=window.billing_period,
                    free_limit=entry.monthly_free_limit,
                    internal_limit=internal_limit,
                )
                effective_used = max(int(row["consumed"]), int(row["external_consumed"]))
                total_committed = effective_used + int(row["reserved"]) + int(row["uncertain"])

                if internal_limit is not None:
                    available = internal_limit - total_committed
                    if available < units:
                        reason = f"monthly_quota_exhausted:{total_committed}/{internal_limit}"
                        return QuotaReservation(
                            authorized=False,
                            sku_key=sku_key,
                            sku_id=entry.sku_id,
                            billing_account_ref=billing_account_ref,
                            billing_period=window.billing_period,
                            billing_day=window.billing_day,
                            units=units,
                            reason=reason,
                            remaining_after=max(0, available),
                        )

                    if self.enforce_daily_limit and self.distribution_mode == "adaptive":
                        daily_used = self.repo.get_daily_consumed(
                            conn,
                            billing_account_ref=billing_account_ref,
                            sku_id=entry.sku_id,
                            billing_day=window.billing_day,
                        )
                        # Adaptive daily quota: floor((internal_limit - (total_committed - daily_used)) / days_remaining)
                        remaining_start_of_day = max(0, internal_limit - max(0, total_committed - daily_used))
                        adaptive_daily_cap = max(1, remaining_start_of_day // max(1, window.days_remaining))
                        if daily_used + units > adaptive_daily_cap:
                            return QuotaReservation(
                                authorized=False,
                                sku_key=sku_key,
                                sku_id=entry.sku_id,
                                billing_account_ref=billing_account_ref,
                                billing_period=window.billing_period,
                                billing_day=window.billing_day,
                                units=units,
                                reason=f"daily_adaptive_limit_reached:{daily_used}/{adaptive_daily_cap}",
                                remaining_after=available,
                            )

                reservation_id = make_id("gpr")
                now_iso = utc_now().isoformat()
                conn.execute(
                    """UPDATE google_places_quota
                       SET reserved = reserved + ?, updated_at = ?
                       WHERE billing_account_ref=? AND sku_id=? AND billing_period=?""",
                    (units, now_iso, billing_account_ref, entry.sku_id, window.billing_period),
                )
                self.repo.increment_daily_consumed(
                    conn,
                    billing_account_ref=billing_account_ref,
                    sku_id=entry.sku_id,
                    billing_day=window.billing_day,
                    units=units,
                )
                self.ledger.record_reserved(
                    conn,
                    reservation_id=reservation_id,
                    billing_account_ref=billing_account_ref,
                    sku_id=entry.sku_id,
                    billing_period=window.billing_period,
                    endpoint=endpoint,
                    field_mask=field_mask,
                    units=units,
                    search_id=search_id,
                )
                rem = (internal_limit - (total_committed + units)) if internal_limit is not None else None
                return QuotaReservation(
                    authorized=True,
                    reservation_id=reservation_id,
                    sku_key=sku_key,
                    sku_id=entry.sku_id,
                    billing_account_ref=billing_account_ref,
                    billing_period=window.billing_period,
                    billing_day=window.billing_day,
                    units=units,
                    remaining_after=rem,
                )
        except FinancialCircuitOpenError:
            raise
        except Exception as exc:
            # Fail-closed if SQLite transaction fails or DB is corrupted
            raise FinancialCircuitOpenError(f"Quota reservation DB failure (fail-closed): {exc}") from exc

    def finalize(self, reservation: QuotaReservation, *, http_status: int = 200) -> None:
        """Convert a reserved unit into consumed upon response."""
        if not reservation.authorized or not reservation.reservation_id:
            return
        with self.repo.immediate_transaction() as conn:
            conn.execute(
                """UPDATE google_places_quota
                   SET reserved = MAX(0, reserved - ?),
                       consumed = consumed + ?,
                       updated_at = ?
                   WHERE billing_account_ref=? AND sku_id=? AND billing_period=?""",
                (
                    reservation.units,
                    reservation.units,
                    utc_now().isoformat(),
                    reservation.billing_account_ref,
                    reservation.sku_id,
                    reservation.billing_period,
                ),
            )
            self.ledger.record_finalized(
                conn,
                reservation_id=reservation.reservation_id,
                status="consumed",
                http_status=http_status,
            )

    def mark_uncertain(
        self,
        reservation: QuotaReservation,
        *,
        reason: str = "timeout_or_disconnect",
        http_status: int | None = None,
    ) -> None:
        """Never refund quota on timeout/error: move reserved -> uncertain conservatively."""
        if not reservation.authorized or not reservation.reservation_id:
            return
        with self.repo.immediate_transaction() as conn:
            conn.execute(
                """UPDATE google_places_quota
                   SET reserved = MAX(0, reserved - ?),
                       uncertain = uncertain + ?,
                       updated_at = ?
                   WHERE billing_account_ref=? AND sku_id=? AND billing_period=?""",
                (
                    reservation.units,
                    reservation.units,
                    utc_now().isoformat(),
                    reservation.billing_account_ref,
                    reservation.sku_id,
                    reservation.billing_period,
                ),
            )
            self.ledger.record_finalized(
                conn,
                reservation_id=reservation.reservation_id,
                status="uncertain",
                http_status=http_status,
                reason=reason,
            )

    def snapshot(
        self,
        billing_account_ref: str,
        *,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        """Return full 15-SKU quota status, alerts, circuit state, and next PT reset."""
        window = self.cycle_manager.current_window(now)
        rows = {
            r["sku_id"]: r
            for r in self.repo.read_period_rows(
                billing_account_ref=billing_account_ref, billing_period=window.billing_period
            )
        }
        circuit = self.repo.get_circuit_state(billing_account_ref)
        skus_summary: list[dict[str, Any]] = []
        alerts: list[dict[str, Any]] = []

        for key, entry in self.catalog.skus.items():
            row = rows.get(entry.sku_id) or {}
            internal_limit = self._effective_internal_limit(entry, self.safety_margin)
            consumed = int(row.get("consumed", 0))
            external_consumed = int(row.get("external_consumed", 0))
            reserved = int(row.get("reserved", 0))
            uncertain = int(row.get("uncertain", 0))
            committed = max(consumed, external_consumed) + reserved + uncertain
            alert = compute_alert_level(committed, internal_limit)
            available = max(0, internal_limit - committed) if internal_limit is not None else None
            item = {
                "key": key,
                "sku_id": entry.sku_id,
                "display_name": entry.display_name,
                "category": entry.category,
                "free_limit": entry.monthly_free_limit,
                "internal_limit": internal_limit,
                "consumed": consumed,
                "external_consumed": external_consumed,
                "reserved": reserved,
                "uncertain": uncertain,
                "committed": committed,
                "available": available,
                "alert": alert,
            }
            skus_summary.append(item)
            if alert["level"] in ("info", "warning", "critical", "blocked"):
                alerts.append({"sku_key": key, "display_name": entry.display_name, **alert})

        return {
            "billing_account_ref": billing_account_ref,
            "billing_period": window.billing_period,
            "billing_day": window.billing_day,
            "next_reset_at": window.next_reset_at,
            "days_remaining": window.days_remaining,
            "budget_brl": 0.0,
            "safety_margin_percent": round(self.safety_margin * 100.0, 1),
            "circuit_breaker": circuit,
            "catalog_verified_at": self.catalog.verified_at,
            "blocked_requests_count": self.ledger.count_blocked(
                billing_account_ref=billing_account_ref, billing_period=window.billing_period
            ),
            "alerts": alerts,
            "skus": skus_summary,
        }
