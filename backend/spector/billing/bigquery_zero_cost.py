"""Dedicated BigQuery Zero-Cost byte quota controller (decoupled from Google Places SKUs)."""

from __future__ import annotations

import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import Field

from backend.contracts.common import BaseContract, utc_now

OFFICIAL_BQ_FREE_TIER_BYTES = 1_099_511_627_776  # 1 TiB/month on-demand query processing (Free Tier / Sandbox)
DEFAULT_SAFETY_MARGIN_PERCENT = 10
DEFAULT_MAX_BYTES_PER_QUERY = 10 * 1024**3  # 10 GiB conservative cap per query
DEFAULT_QUOTA_DB_PATH = Path("data/spector-bigquery-quota.sqlite3")


class BigQueryReservation(BaseContract):
    """Result of an atomic Zero-Cost byte reservation check."""

    allowed: bool
    idempotency_key: str
    project_id: str
    billing_period: str
    query_kind: str
    estimated_bytes: int = 0
    max_bytes_billed: int = 0
    status: str = "blocked"
    reason: str | None = None
    reused_existing: bool = False
    snapshot: dict[str, Any] = Field(default_factory=dict)


class BigQueryZeroCostController:
    """Fail-closed persistent SQLite byte budget controller for BigQuery Sandbox/Zero-Cost."""

    def __init__(
        self,
        db_path: Path | str = DEFAULT_QUOTA_DB_PATH,
        *,
        monthly_free_limit_bytes: int = OFFICIAL_BQ_FREE_TIER_BYTES,
        safety_margin_percent: int = DEFAULT_SAFETY_MARGIN_PERCENT,
        max_bytes_per_query: int = DEFAULT_MAX_BYTES_PER_QUERY,
        sandbox_only: bool = True,
        allow_paid_queries: bool = False,
    ) -> None:
        self.db_path = Path(db_path)
        self.monthly_free_limit_bytes = max(0, int(monthly_free_limit_bytes))
        self.safety_margin_percent = max(1, min(50, int(safety_margin_percent)))
        self.max_bytes_per_query = max(0, int(max_bytes_per_query))
        self.sandbox_only = bool(sandbox_only)
        self.allow_paid_queries = bool(allow_paid_queries)
        self._lock = threading.Lock()
        self._init_db()

    @property
    def effective_monthly_limit_bytes(self) -> int:
        return int(self.monthly_free_limit_bytes * (1.0 - self.safety_margin_percent / 100.0))

    @staticmethod
    def period_key(now: datetime | None = None) -> str:
        dt = now or datetime.now(UTC)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        return dt.astimezone(UTC).strftime("%Y-%m")

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), timeout=15.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 15000")
        return conn

    def _init_db(self) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS bigquery_byte_quota (
                        project_id TEXT NOT NULL,
                        billing_period TEXT NOT NULL,
                        free_limit_bytes INTEGER NOT NULL,
                        effective_limit_bytes INTEGER NOT NULL,
                        reserved_bytes INTEGER NOT NULL DEFAULT 0,
                        consumed_bytes INTEGER NOT NULL DEFAULT 0,
                        billed_bytes INTEGER NOT NULL DEFAULT 0,
                        uncertain_bytes INTEGER NOT NULL DEFAULT 0,
                        updated_at TEXT NOT NULL,
                        PRIMARY KEY (project_id, billing_period)
                    )
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS bigquery_job_ledger (
                        idempotency_key TEXT PRIMARY KEY,
                        project_id TEXT NOT NULL,
                        billing_period TEXT NOT NULL,
                        job_id TEXT,
                        query_kind TEXT NOT NULL,
                        estimated_bytes INTEGER NOT NULL DEFAULT 0,
                        max_bytes_billed INTEGER NOT NULL DEFAULT 0,
                        processed_bytes INTEGER,
                        billed_bytes INTEGER,
                        status TEXT NOT NULL,
                        reason TEXT,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    )
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS bigquery_circuit_state (
                        project_id TEXT PRIMARY KEY,
                        blocked INTEGER NOT NULL DEFAULT 0,
                        reason TEXT,
                        updated_at TEXT NOT NULL
                    )
                    """
                )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
            finally:
                conn.close()

    def _ensure_quota_row(
        self, conn: sqlite3.Connection, project_id: str, billing_period: str, now_iso: str
    ) -> sqlite3.Row:
        eff = self.effective_monthly_limit_bytes
        conn.execute(
            """
            INSERT OR IGNORE INTO bigquery_byte_quota (
                project_id, billing_period, free_limit_bytes, effective_limit_bytes,
                reserved_bytes, consumed_bytes, billed_bytes, uncertain_bytes, updated_at
            ) VALUES (?, ?, ?, ?, 0, 0, 0, 0, ?)
            """,
            (project_id, billing_period, self.monthly_free_limit_bytes, eff, now_iso),
        )
        conn.execute(
            """
            UPDATE bigquery_byte_quota
               SET free_limit_bytes = ?, effective_limit_bytes = ?
             WHERE project_id = ? AND billing_period = ?
            """,
            (self.monthly_free_limit_bytes, eff, project_id, billing_period),
        )
        row = conn.execute(
            "SELECT * FROM bigquery_byte_quota WHERE project_id = ? AND billing_period = ?",
            (project_id, billing_period),
        ).fetchone()
        assert row is not None
        return row

    def _record_blocked(
        self,
        *,
        project_id: str,
        billing_period: str,
        idempotency_key: str,
        query_kind: str,
        estimated_bytes: int,
        max_bytes_billed: int,
        reason: str,
    ) -> BigQueryReservation:
        now_iso = utc_now().isoformat()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    """
                    INSERT OR IGNORE INTO bigquery_job_ledger (
                        idempotency_key, project_id, billing_period, job_id, query_kind,
                        estimated_bytes, max_bytes_billed, processed_bytes, billed_bytes,
                        status, reason, created_at, updated_at
                    ) VALUES (?, ?, ?, NULL, ?, ?, ?, NULL, NULL, 'blocked', ?, ?, ?)
                    """,
                    (
                        idempotency_key,
                        project_id,
                        billing_period,
                        query_kind,
                        max(0, estimated_bytes),
                        max(0, max_bytes_billed),
                        reason,
                        now_iso,
                        now_iso,
                    ),
                )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
            finally:
                conn.close()
        return BigQueryReservation(
            allowed=False,
            idempotency_key=idempotency_key,
            project_id=project_id,
            billing_period=billing_period,
            query_kind=query_kind,
            estimated_bytes=max(0, estimated_bytes),
            max_bytes_billed=max(0, max_bytes_billed),
            status="blocked",
            reason=reason,
            snapshot=self.snapshot(project_id, billing_period=billing_period) if project_id else {},
        )

    def check_policy_and_reserve(
        self,
        *,
        project_id: str,
        estimated_bytes: int | None,
        billing_state: str,
        query_kind: str,
        idempotency_key: str,
        max_bytes_billed: int | None = None,
        billing_period: str | None = None,
    ) -> BigQueryReservation:
        """Atomically verify Zero-Cost policy and reserve dry-run bytes before running a BigQuery job."""
        clean_project = (project_id or "").strip()
        period = billing_period or self.period_key()
        safe_est = int(estimated_bytes) if estimated_bytes is not None else 0
        eff_max_query = min(
            int(max_bytes_billed) if max_bytes_billed is not None else self.max_bytes_per_query,
            self.max_bytes_per_query,
        )

        if not clean_project:
            return self._record_blocked(
                project_id="",
                billing_period=period,
                idempotency_key=idempotency_key,
                query_kind=query_kind,
                estimated_bytes=safe_est,
                max_bytes_billed=eff_max_query,
                reason="invalid_project_id",
            )
        if self.allow_paid_queries:
            return self._record_blocked(
                project_id=clean_project,
                billing_period=period,
                idempotency_key=idempotency_key,
                query_kind=query_kind,
                estimated_bytes=safe_est,
                max_bytes_billed=eff_max_query,
                reason="paid_queries_forbidden_in_zero_cost",
            )
        norm_billing = (billing_state or "unknown").strip().casefold()
        if self.sandbox_only and norm_billing != "sandbox":
            return self._record_blocked(
                project_id=clean_project,
                billing_period=period,
                idempotency_key=idempotency_key,
                query_kind=query_kind,
                estimated_bytes=safe_est,
                max_bytes_billed=eff_max_query,
                reason="billing_state_unverified_or_enabled",
            )
        if not self.sandbox_only and norm_billing == "unknown":
            return self._record_blocked(
                project_id=clean_project,
                billing_period=period,
                idempotency_key=idempotency_key,
                query_kind=query_kind,
                estimated_bytes=safe_est,
                max_bytes_billed=eff_max_query,
                reason="billing_state_unknown",
            )
        if estimated_bytes is None or int(estimated_bytes) < 0:
            return self._record_blocked(
                project_id=clean_project,
                billing_period=period,
                idempotency_key=idempotency_key,
                query_kind=query_kind,
                estimated_bytes=0,
                max_bytes_billed=eff_max_query,
                reason="dry_run_estimate_missing",
            )
        if eff_max_query <= 0 or safe_est > eff_max_query:
            return self._record_blocked(
                project_id=clean_project,
                billing_period=period,
                idempotency_key=idempotency_key,
                query_kind=query_kind,
                estimated_bytes=safe_est,
                max_bytes_billed=eff_max_query,
                reason="exceeds_max_bytes_per_query",
            )

        now_iso = utc_now().isoformat()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                cb = conn.execute(
                    "SELECT blocked, reason FROM bigquery_circuit_state WHERE project_id = ?",
                    (clean_project,),
                ).fetchone()
                if cb and int(cb["blocked"]):
                    reason = f"circuit_breaker_open:{cb['reason'] or 'unspecified'}"
                    conn.execute("ROLLBACK")
                    return BigQueryReservation(
                        allowed=False,
                        idempotency_key=idempotency_key,
                        project_id=clean_project,
                        billing_period=period,
                        query_kind=query_kind,
                        estimated_bytes=safe_est,
                        max_bytes_billed=eff_max_query,
                        status="blocked",
                        reason=reason,
                        snapshot=self.snapshot(clean_project, billing_period=period),
                    )

                existing = conn.execute(
                    "SELECT * FROM bigquery_job_ledger WHERE idempotency_key = ?",
                    (idempotency_key,),
                ).fetchone()
                if existing is not None:
                    ex_status = str(existing["status"])
                    conn.execute("ROLLBACK")
                    if ex_status == "reserved":
                        return BigQueryReservation(
                            allowed=True,
                            idempotency_key=idempotency_key,
                            project_id=str(existing["project_id"]),
                            billing_period=str(existing["billing_period"]),
                            query_kind=str(existing["query_kind"]),
                            estimated_bytes=int(existing["estimated_bytes"]),
                            max_bytes_billed=int(existing["max_bytes_billed"]),
                            status="reserved",
                            reason="idempotent_reuse_reserved",
                            reused_existing=True,
                            snapshot=self.snapshot(clean_project, billing_period=period),
                        )
                    return BigQueryReservation(
                        allowed=False,
                        idempotency_key=idempotency_key,
                        project_id=clean_project,
                        billing_period=period,
                        query_kind=query_kind,
                        estimated_bytes=safe_est,
                        max_bytes_billed=eff_max_query,
                        status="blocked",
                        reason=f"duplicate_idempotency_key:{ex_status}",
                        reused_existing=True,
                        snapshot=self.snapshot(clean_project, billing_period=period),
                    )

                qrow = self._ensure_quota_row(conn, clean_project, period, now_iso)
                eff_limit = int(qrow["effective_limit_bytes"])
                accounted = int(qrow["consumed_bytes"]) + int(qrow["reserved_bytes"]) + int(qrow["uncertain_bytes"])
                if accounted + safe_est > eff_limit:
                    conn.execute(
                        """
                        INSERT INTO bigquery_job_ledger (
                            idempotency_key, project_id, billing_period, job_id, query_kind,
                            estimated_bytes, max_bytes_billed, processed_bytes, billed_bytes,
                            status, reason, created_at, updated_at
                        ) VALUES (?, ?, ?, NULL, ?, ?, ?, NULL, NULL, 'blocked', 'monthly_zero_cost_limit_exceeded', ?, ?)
                        """,
                        (
                            idempotency_key,
                            clean_project,
                            period,
                            query_kind,
                            safe_est,
                            eff_max_query,
                            now_iso,
                            now_iso,
                        ),
                    )
                    conn.execute("COMMIT")
                    return BigQueryReservation(
                        allowed=False,
                        idempotency_key=idempotency_key,
                        project_id=clean_project,
                        billing_period=period,
                        query_kind=query_kind,
                        estimated_bytes=safe_est,
                        max_bytes_billed=eff_max_query,
                        status="blocked",
                        reason="monthly_zero_cost_limit_exceeded",
                        snapshot=self.snapshot(clean_project, billing_period=period),
                    )

                conn.execute(
                    """
                    UPDATE bigquery_byte_quota
                       SET reserved_bytes = reserved_bytes + ?, updated_at = ?
                     WHERE project_id = ? AND billing_period = ?
                    """,
                    (safe_est, now_iso, clean_project, period),
                )
                conn.execute(
                    """
                    INSERT INTO bigquery_job_ledger (
                        idempotency_key, project_id, billing_period, job_id, query_kind,
                        estimated_bytes, max_bytes_billed, processed_bytes, billed_bytes,
                        status, reason, created_at, updated_at
                    ) VALUES (?, ?, ?, NULL, ?, ?, ?, NULL, NULL, 'reserved', NULL, ?, ?)
                    """,
                    (
                        idempotency_key,
                        clean_project,
                        period,
                        query_kind,
                        safe_est,
                        eff_max_query,
                        now_iso,
                        now_iso,
                    ),
                )
                conn.execute("COMMIT")
            except Exception:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
            finally:
                conn.close()

        return BigQueryReservation(
            allowed=True,
            idempotency_key=idempotency_key,
            project_id=clean_project,
            billing_period=period,
            query_kind=query_kind,
            estimated_bytes=safe_est,
            max_bytes_billed=eff_max_query,
            status="reserved",
            reason=None,
            snapshot=self.snapshot(clean_project, billing_period=period),
        )

    def reconcile_job(
        self,
        reservation: BigQueryReservation,
        *,
        job_id: str | None,
        processed_bytes: int | None,
        billed_bytes: int | None,
    ) -> dict[str, Any]:
        """Reconcile a reserved job with real BigQuery statistics; missing stats stay uncertain."""
        now_iso = utc_now().isoformat()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                led = conn.execute(
                    "SELECT status, estimated_bytes FROM bigquery_job_ledger WHERE idempotency_key = ?",
                    (reservation.idempotency_key,),
                ).fetchone()
                if led is None or str(led["status"]) != "reserved":
                    conn.execute("COMMIT")
                    return self.snapshot(reservation.project_id, billing_period=reservation.billing_period)

                est = int(led["estimated_bytes"])
                qrow = self._ensure_quota_row(conn, reservation.project_id, reservation.billing_period, now_iso)
                eff_limit = int(qrow["effective_limit_bytes"])
                new_reserved = max(0, int(qrow["reserved_bytes"]) - est)

                if processed_bytes is None:
                    new_uncertain = int(qrow["uncertain_bytes"]) + est
                    conn.execute(
                        """
                        UPDATE bigquery_byte_quota
                           SET reserved_bytes = ?, uncertain_bytes = ?, updated_at = ?
                         WHERE project_id = ? AND billing_period = ?
                        """,
                        (new_reserved, new_uncertain, now_iso, reservation.project_id, reservation.billing_period),
                    )
                    conn.execute(
                        """
                        UPDATE bigquery_job_ledger
                           SET job_id = ?, status = 'uncertain', reason = 'missing_job_byte_stats', updated_at = ?
                         WHERE idempotency_key = ?
                        """,
                        (job_id, now_iso, reservation.idempotency_key),
                    )
                else:
                    real_processed = max(0, int(processed_bytes))
                    real_billed = max(0, int(billed_bytes)) if billed_bytes is not None else 0
                    charge_bytes = max(real_processed, real_billed)
                    new_consumed = int(qrow["consumed_bytes"]) + charge_bytes
                    new_billed = int(qrow["billed_bytes"]) + real_billed
                    conn.execute(
                        """
                        UPDATE bigquery_byte_quota
                           SET reserved_bytes = ?, consumed_bytes = ?, billed_bytes = ?, updated_at = ?
                         WHERE project_id = ? AND billing_period = ?
                        """,
                        (new_reserved, new_consumed, new_billed, now_iso, reservation.project_id, reservation.billing_period),
                    )
                    conn.execute(
                        """
                        UPDATE bigquery_job_ledger
                           SET job_id = ?, processed_bytes = ?, billed_bytes = ?, status = 'consumed', reason = NULL, updated_at = ?
                         WHERE idempotency_key = ?
                        """,
                        (job_id, real_processed, real_billed, now_iso, reservation.idempotency_key),
                    )
                    if new_billed > eff_limit or (new_consumed + int(qrow["uncertain_bytes"])) > eff_limit:
                        conn.execute(
                            """
                            INSERT OR REPLACE INTO bigquery_circuit_state (project_id, blocked, reason, updated_at)
                            VALUES (?, 1, 'monthly_limit_breached', ?)
                            """,
                            (reservation.project_id, now_iso),
                        )
                conn.execute("COMMIT")
            except Exception:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
            finally:
                conn.close()
        return self.snapshot(reservation.project_id, billing_period=reservation.billing_period)

    def mark_uncertain(
        self,
        reservation: BigQueryReservation,
        *,
        reason: str,
        job_id: str | None = None,
    ) -> dict[str, Any]:
        """Keep estimated bytes counted when a dispatched job fails or is interrupted."""
        now_iso = utc_now().isoformat()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                led = conn.execute(
                    "SELECT status, estimated_bytes FROM bigquery_job_ledger WHERE idempotency_key = ?",
                    (reservation.idempotency_key,),
                ).fetchone()
                if led is None or str(led["status"]) != "reserved":
                    conn.execute("COMMIT")
                    return self.snapshot(reservation.project_id, billing_period=reservation.billing_period)

                est = int(led["estimated_bytes"])
                qrow = self._ensure_quota_row(conn, reservation.project_id, reservation.billing_period, now_iso)
                new_reserved = max(0, int(qrow["reserved_bytes"]) - est)
                new_uncertain = int(qrow["uncertain_bytes"]) + est
                conn.execute(
                    """
                    UPDATE bigquery_byte_quota
                       SET reserved_bytes = ?, uncertain_bytes = ?, updated_at = ?
                     WHERE project_id = ? AND billing_period = ?
                    """,
                    (new_reserved, new_uncertain, now_iso, reservation.project_id, reservation.billing_period),
                )
                conn.execute(
                    """
                    UPDATE bigquery_job_ledger
                       SET job_id = COALESCE(?, job_id), status = 'uncertain', reason = ?, updated_at = ?
                     WHERE idempotency_key = ?
                    """,
                    (job_id, reason, now_iso, reservation.idempotency_key),
                )
                conn.execute("COMMIT")
            except Exception:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
            finally:
                conn.close()
        return self.snapshot(reservation.project_id, billing_period=reservation.billing_period)

    def release_unexecuted(self, reservation: BigQueryReservation, *, reason: str) -> None:
        """Release a reservation ONLY when the BigQuery request was never dispatched."""
        now_iso = utc_now().isoformat()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                led = conn.execute(
                    "SELECT status, estimated_bytes FROM bigquery_job_ledger WHERE idempotency_key = ?",
                    (reservation.idempotency_key,),
                ).fetchone()
                if led is not None and str(led["status"]) == "reserved":
                    est = int(led["estimated_bytes"])
                    conn.execute(
                        """
                        UPDATE bigquery_byte_quota
                           SET reserved_bytes = MAX(0, reserved_bytes - ?), updated_at = ?
                         WHERE project_id = ? AND billing_period = ?
                        """,
                        (est, now_iso, reservation.project_id, reservation.billing_period),
                    )
                    conn.execute(
                        """
                        UPDATE bigquery_job_ledger
                           SET status = 'failed', reason = ?, updated_at = ?
                         WHERE idempotency_key = ?
                        """,
                        (reason, now_iso, reservation.idempotency_key),
                    )
                conn.execute("COMMIT")
            except Exception:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
            finally:
                conn.close()

    def trip_circuit(self, project_id: str, reason: str) -> None:
        now_iso = utc_now().isoformat()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    """
                    INSERT OR REPLACE INTO bigquery_circuit_state (project_id, blocked, reason, updated_at)
                    VALUES (?, 1, ?, ?)
                    """,
                    (project_id, reason, now_iso),
                )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
            finally:
                conn.close()

    def snapshot(self, project_id: str, *, billing_period: str | None = None) -> dict[str, Any]:
        period = billing_period or self.period_key()
        eff_limit = self.effective_monthly_limit_bytes
        clean_project = (project_id or "").strip()
        if not clean_project:
            return {
                "project_id": "",
                "billing_period": period,
                "mode": "zero_cost",
                "sandbox_only": self.sandbox_only,
                "allow_paid_queries": False,
                "monthly_free_limit_bytes": self.monthly_free_limit_bytes,
                "safety_margin_percent": self.safety_margin_percent,
                "effective_monthly_limit_bytes": eff_limit,
                "max_bytes_per_query": self.max_bytes_per_query,
                "consumed_bytes": 0,
                "reserved_bytes": 0,
                "uncertain_bytes": 0,
                "billed_bytes": 0,
                "available_bytes": eff_limit,
                "circuit_breaker": {"blocked": False, "reason": None},
                "blocked_jobs_count": 0,
                "recent_jobs": [],
            }
        conn = self._connect()
        try:
            qrow = conn.execute(
                "SELECT * FROM bigquery_byte_quota WHERE project_id = ? AND billing_period = ?",
                (clean_project, period),
            ).fetchone()
            cb = conn.execute(
                "SELECT blocked, reason FROM bigquery_circuit_state WHERE project_id = ?",
                (clean_project,),
            ).fetchone()
            blocked_cnt = int(
                conn.execute(
                    "SELECT COUNT(*) FROM bigquery_job_ledger WHERE project_id = ? AND billing_period = ? AND status = 'blocked'",
                    (clean_project, period),
                ).fetchone()[0]
            )
            recent = [
                {
                    "idempotency_key": str(r["idempotency_key"]),
                    "query_kind": str(r["query_kind"]),
                    "status": str(r["status"]),
                    "estimated_bytes": int(r["estimated_bytes"]),
                    "processed_bytes": int(r["processed_bytes"]) if r["processed_bytes"] is not None else None,
                    "billed_bytes": int(r["billed_bytes"]) if r["billed_bytes"] is not None else None,
                    "reason": r["reason"],
                    "updated_at": str(r["updated_at"]),
                }
                for r in conn.execute(
                    """
                    SELECT idempotency_key, query_kind, status, estimated_bytes, processed_bytes, billed_bytes, reason, updated_at
                      FROM bigquery_job_ledger
                     WHERE project_id = ?
                     ORDER BY updated_at DESC
                     LIMIT 10
                    """,
                    (clean_project,),
                ).fetchall()
            ]
        finally:
            conn.close()

        consumed = int(qrow["consumed_bytes"]) if qrow else 0
        reserved = int(qrow["reserved_bytes"]) if qrow else 0
        uncertain = int(qrow["uncertain_bytes"]) if qrow else 0
        billed = int(qrow["billed_bytes"]) if qrow else 0
        available = max(0, eff_limit - consumed - reserved - uncertain)
        return {
            "project_id": clean_project,
            "billing_period": period,
            "mode": "zero_cost",
            "sandbox_only": self.sandbox_only,
            "allow_paid_queries": False,
            "monthly_free_limit_bytes": self.monthly_free_limit_bytes,
            "safety_margin_percent": self.safety_margin_percent,
            "effective_monthly_limit_bytes": eff_limit,
            "max_bytes_per_query": self.max_bytes_per_query,
            "consumed_bytes": consumed,
            "reserved_bytes": reserved,
            "uncertain_bytes": uncertain,
            "billed_bytes": billed,
            "available_bytes": available,
            "circuit_breaker": {
                "blocked": bool(cb and int(cb["blocked"])),
                "reason": str(cb["reason"]) if (cb and cb["reason"]) else None,
            },
            "blocked_jobs_count": blocked_cnt,
            "recent_jobs": recent,
        }
