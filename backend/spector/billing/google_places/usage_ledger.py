"""Immutable audit ledger for Google Places requests, reservations, outcomes, and blocks."""

from __future__ import annotations

import sqlite3
from typing import Any

from backend.contracts.common import make_id, utc_now
from backend.infrastructure.persistence.database import SQLiteDatabase


class UsageLedger:
    """Append/update audit trail in google_places_usage_ledger."""

    def __init__(self, db: SQLiteDatabase) -> None:
        self.db = db

    @staticmethod
    def record_reserved(
        conn: sqlite3.Connection,
        *,
        reservation_id: str,
        billing_account_ref: str,
        sku_id: str,
        billing_period: str,
        endpoint: str,
        field_mask: str,
        units: int,
        search_id: str | None = None,
    ) -> None:
        conn.execute(
            """INSERT INTO google_places_usage_ledger (
                   id, reservation_id, billing_account_ref, sku_id, billing_period,
                   endpoint, field_mask, units, status, search_id, created_at
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'reserved', ?, ?)""",
            (
                make_id("gpl"),
                reservation_id,
                billing_account_ref,
                sku_id,
                billing_period,
                endpoint,
                field_mask,
                units,
                search_id,
                utc_now().isoformat(),
            ),
        )

    @staticmethod
    def record_finalized(
        conn: sqlite3.Connection,
        *,
        reservation_id: str,
        status: str,
        http_status: int | None = None,
        estimated_cost_usd: float = 0.0,
        reason: str | None = None,
    ) -> None:
        conn.execute(
            """UPDATE google_places_usage_ledger
               SET status=?, http_status=?, estimated_cost_usd=?, reason=?, finalized_at=?
               WHERE reservation_id=?""",
            (
                status,
                http_status,
                float(estimated_cost_usd),
                reason[:240] if reason else None,
                utc_now().isoformat(),
                reservation_id,
            ),
        )

    def count_blocked(self, *, billing_account_ref: str, billing_period: str) -> int:
        with self.db.connect() as conn:
            row = conn.execute(
                """SELECT COUNT(*) FROM google_places_usage_ledger
                   WHERE billing_account_ref=? AND billing_period=? AND status='blocked'""",
                (billing_account_ref, billing_period),
            ).fetchone()
            return int(row[0]) if row else 0

    def record_blocked_attempt(
        self,
        *,
        billing_account_ref: str,
        sku_id: str,
        billing_period: str,
        endpoint: str,
        field_mask: str,
        reason: str,
        search_id: str | None = None,
    ) -> None:
        now = utc_now().isoformat()
        with self.db.transaction() as conn:
            conn.execute(
                """INSERT INTO google_places_usage_ledger (
                       id, reservation_id, billing_account_ref, sku_id, billing_period,
                       endpoint, field_mask, units, status, search_id, reason, created_at, finalized_at
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, 'blocked', ?, ?, ?, ?)""",
                (
                    make_id("gpl"),
                    make_id("blk"),
                    billing_account_ref,
                    sku_id,
                    billing_period,
                    endpoint,
                    field_mask,
                    search_id,
                    reason[:240],
                    now,
                    now,
                ),
            )

    def recent_entries(self, *, billing_account_ref: str, limit: int = 50) -> list[dict[str, Any]]:
        with self.db.connect() as conn:
            rows = conn.execute(
                """SELECT * FROM google_places_usage_ledger
                   WHERE billing_account_ref=?
                   ORDER BY created_at DESC LIMIT ?""",
                (billing_account_ref, limit),
            ).fetchall()
        return [dict(r) for r in rows]
