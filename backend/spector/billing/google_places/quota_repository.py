"""Thread-safe and process-safe SQLite repository for Google Places zero-cost quotas."""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from backend.contracts.common import utc_now
from backend.infrastructure.persistence.database import SQLiteDatabase

_DB_LOCKS_GUARD = threading.Lock()
_DB_LOCKS: dict[Path, threading.RLock] = {}


def _lock_for(db_path: Path) -> threading.RLock:
    resolved = db_path.resolve()
    with _DB_LOCKS_GUARD:
        lock = _DB_LOCKS.get(resolved)
        if lock is None:
            lock = threading.RLock()
            _DB_LOCKS[resolved] = lock
        return lock


class QuotaRepository:
    """Atomic SQLite persistence for Google Places SKU quotas, daily caps, and circuit state."""

    def __init__(self, db: SQLiteDatabase) -> None:
        self.db = db
        self._lock = _lock_for(db.db_path)

    @contextmanager
    def immediate_transaction(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            with self.db.transaction() as conn:
                if not conn.in_transaction:
                    conn.execute("BEGIN IMMEDIATE")
                yield conn

    def get_or_init_quota(
        self,
        conn: sqlite3.Connection,
        *,
        billing_account_ref: str,
        sku_id: str,
        billing_period: str,
        free_limit: int | None,
        internal_limit: int | None,
    ) -> dict[str, Any]:
        row = conn.execute(
            """SELECT * FROM google_places_quota
               WHERE billing_account_ref=? AND sku_id=? AND billing_period=?""",
            (billing_account_ref, sku_id, billing_period),
        ).fetchone()
        if row is not None:
            return dict(row)
        now = utc_now().isoformat()
        conn.execute(
            """INSERT INTO google_places_quota (
                   billing_account_ref, sku_id, billing_period,
                   free_limit, internal_limit, reserved, consumed, uncertain, external_consumed, updated_at
               ) VALUES (?, ?, ?, ?, ?, 0, 0, 0, 0, ?)""",
            (billing_account_ref, sku_id, billing_period, free_limit, internal_limit, now),
        )
        return {
            "billing_account_ref": billing_account_ref,
            "sku_id": sku_id,
            "billing_period": billing_period,
            "free_limit": free_limit,
            "internal_limit": internal_limit,
            "reserved": 0,
            "consumed": 0,
            "uncertain": 0,
            "external_consumed": 0,
            "updated_at": now,
        }

    def get_daily_consumed(
        self,
        conn: sqlite3.Connection,
        *,
        billing_account_ref: str,
        sku_id: str,
        billing_day: str,
    ) -> int:
        row = conn.execute(
            """SELECT consumed FROM google_places_daily_usage
               WHERE billing_account_ref=? AND sku_id=? AND billing_day=?""",
            (billing_account_ref, sku_id, billing_day),
        ).fetchone()
        return int(row["consumed"]) if row else 0

    def increment_daily_consumed(
        self,
        conn: sqlite3.Connection,
        *,
        billing_account_ref: str,
        sku_id: str,
        billing_day: str,
        units: int,
    ) -> None:
        now = utc_now().isoformat()
        conn.execute(
            """INSERT INTO google_places_daily_usage (billing_account_ref, sku_id, billing_day, consumed, updated_at)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(billing_account_ref, sku_id, billing_day)
               DO UPDATE SET consumed = consumed + excluded.consumed, updated_at = excluded.updated_at""",
            (billing_account_ref, sku_id, billing_day, units, now),
        )

    def read_period_rows(self, *, billing_account_ref: str, billing_period: str) -> list[dict[str, Any]]:
        with self._lock:
            with self.db.connect() as conn:
                rows = conn.execute(
                    """SELECT * FROM google_places_quota
                       WHERE billing_account_ref=? AND billing_period=?""",
                    (billing_account_ref, billing_period),
                ).fetchall()
        return [dict(r) for r in rows]

    def get_circuit_state(self, billing_account_ref: str) -> dict[str, Any]:
        with self._lock:
            with self.db.connect() as conn:
                row = conn.execute(
                    "SELECT * FROM google_places_circuit_state WHERE billing_account_ref=?",
                    (billing_account_ref,),
                ).fetchone()
        if row is None:
            return {
                "billing_account_ref": billing_account_ref,
                "blocked": False,
                "reason": "",
                "detected_cost_usd": 0.0,
                "updated_at": "",
            }
        data = dict(row)
        data["blocked"] = bool(data["blocked"])
        return data

    def set_circuit_state(
        self,
        billing_account_ref: str,
        *,
        blocked: bool,
        reason: str = "",
        detected_cost_usd: float = 0.0,
    ) -> None:
        now = utc_now().isoformat()
        with self.immediate_transaction() as conn:
            conn.execute(
                """INSERT INTO google_places_circuit_state (billing_account_ref, blocked, reason, detected_cost_usd, updated_at)
                   VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT(billing_account_ref)
                   DO UPDATE SET blocked=excluded.blocked, reason=excluded.reason,
                                 detected_cost_usd=MAX(google_places_circuit_state.detected_cost_usd, excluded.detected_cost_usd),
                                 updated_at=excluded.updated_at""",
                (billing_account_ref, 1 if blocked else 0, reason[:400], float(detected_cost_usd), now),
            )
