"""Concurrency stress test: 10,000 simulated simultaneous requests must never exceed quota."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.spector.billing.google_places.quota_manager import QuotaManager


def test_10000_concurrent_requests_never_exceed_internal_quota(tmp_path: Path) -> None:
    db = SQLiteDatabase(tmp_path / "gp_concurrency.sqlite3")
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()

    qm = QuotaManager(
        db,
        distribution_mode="intensive",
        enforce_daily_limit=False,
        enforce_minute_limit=False,
        per_search_limit=None,
    )

    def worker(_: int) -> bool:
        res = qm.reserve_atomic(
            billing_account_ref="acct-stress",
            sku_key="text_search_enterprise",
            endpoint="places:searchText",
            bypass_rate_limit=True,
        )
        if res.authorized:
            qm.finalize(res)
            return True
        return False

    with ThreadPoolExecutor(max_workers=32) as pool:
        outcomes = list(pool.map(worker, range(10_000)))

    authorized_count = sum(1 for ok in outcomes if ok)
    assert authorized_count == 950

    snap = qm.snapshot("acct-stress")
    ent = next(s for s in snap["skus"] if s["key"] == "text_search_enterprise")
    assert ent["consumed"] == 950
    assert ent["reserved"] == 0
    assert ent["available"] == 0
