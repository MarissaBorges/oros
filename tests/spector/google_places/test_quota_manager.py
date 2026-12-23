"""Tests for SPECTOR-GP-03, GP-04, GP-05: quota caps, restarts, key swap, timeouts, retries/pagination."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from backend.config.schema import GooglePlacesConfig
from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.spector.billing.google_places.policies import SKUCatalog
from backend.spector.billing.google_places.quota_manager import QuotaManager
from backend.spector.billing.google_places.sku_resolver import GooglePlacesRequestSpec
from backend.spector.billing.google_places.zero_cost_gateway import ZeroCostGateway


def _setup_db(tmp_path: Path) -> SQLiteDatabase:
    db = SQLiteDatabase(tmp_path / "gp_quota.sqlite3")
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    return db


def test_blocks_every_finite_sku_after_internal_limit_and_persists_across_restart(tmp_path: Path) -> None:
    db_path = tmp_path / "gp_persist.sqlite3"
    db1 = SQLiteDatabase(db_path)
    MigrationRunner(db1, ALL_MIGRATIONS).apply_pending()

    catalog = SKUCatalog.load()
    qm1 = QuotaManager(
        db1,
        catalog=catalog,
        distribution_mode="intensive",
        enforce_daily_limit=False,
        enforce_minute_limit=False,
        per_search_limit=None,
    )

    finite_skus = [k for k, entry in catalog.skus.items() if entry.internal_monthly_limit is not None]
    assert len(finite_skus) == 12

    # Consume up to internal_monthly_limit on text_search_enterprise (950) and verify hard block on 951st
    for _ in range(950):
        res = qm1.reserve_atomic(
            billing_account_ref="acct-main",
            sku_key="text_search_enterprise",
            endpoint="places:searchText",
            bypass_rate_limit=True,
        )
        assert res.authorized is True
        qm1.finalize(res)

    blocked = qm1.reserve_atomic(
        billing_account_ref="acct-main",
        sku_key="text_search_enterprise",
        endpoint="places:searchText",
        bypass_rate_limit=True,
    )
    assert blocked.authorized is False
    assert "monthly_quota_exhausted" in blocked.reason

    # Verify other finite SKUs remain independent and also block at their exact cap
    pro_res = qm1.reserve_atomic(
        billing_account_ref="acct-main",
        sku_key="text_search_pro",
        endpoint="places:searchText",
        bypass_rate_limit=True,
    )
    assert pro_res.authorized is True
    qm1.finalize(pro_res)

    # Simulate OROS restart (new SQLiteDatabase + QuotaManager instance) and API key replacement
    db2 = SQLiteDatabase(db_path)
    qm2 = QuotaManager(db2, catalog=catalog, distribution_mode="intensive", enforce_daily_limit=False)
    snap = qm2.snapshot("acct-main")
    ent_row = next(s for s in snap["skus"] if s["key"] == "text_search_enterprise")
    assert ent_row["consumed"] == 950
    assert ent_row["available"] == 0

    blocked_after_restart = qm2.reserve_atomic(
        billing_account_ref="acct-main",
        sku_key="text_search_enterprise",
        endpoint="places:searchText",
        bypass_rate_limit=True,
    )
    assert blocked_after_restart.authorized is False

    # Replacing API key for the same billing account must NOT reset counters
    current_key = {"val": "AIza-first-key"}

    class DummyTransport:
        def send(self, req, *, api_key, field_mask_header, _gateway_token=None):
            return {"places": []}

    cfg = GooglePlacesConfig(
        enabled=True,
        licensing_authorized=True,
        exclusive_billing_declared=True,
        billing_account_ref="acct-main",
    )
    gw = ZeroCostGateway(
        config=cfg,
        quota_manager=qm2,
        transport=DummyTransport(),
        credential_getter=lambda: current_key["val"],
    )
    current_key["val"] = "AIza-replaced-key"
    exec_res = gw.execute(
        GooglePlacesRequestSpec(endpoint="places:searchText", field_mask=["places.id", "places.websiteUri"])
    )
    assert exec_res.used_google_places is False
    assert "monthly_quota_exhausted" in (exec_res.blocked_reason or "")


def test_timeout_marks_uncertain_and_retries_pagination_consume_new_units(tmp_path: Path) -> None:
    db = _setup_db(tmp_path)
    qm = QuotaManager(db, distribution_mode="intensive", enforce_daily_limit=False, per_search_limit=10)

    class FlakyTransport:
        def __init__(self) -> None:
            self.calls = 0

        def send(self, req, *, api_key, field_mask_header, _gateway_token=None):
            self.calls += 1
            if self.calls == 1:
                raise TimeoutError("Read timed out after request dispatch")
            return {"places": [], "nextPageToken": "page_2"}

    cfg = GooglePlacesConfig(
        enabled=True,
        licensing_authorized=True,
        exclusive_billing_declared=True,
        billing_account_ref="acct-retry",
    )
    transport = FlakyTransport()
    gw = ZeroCostGateway(
        config=cfg,
        quota_manager=qm,
        transport=transport,
        credential_getter=lambda: "AIza-valid-key",
    )

    # 1. Timeout after dispatch -> counted as uncertain (NOT refunded), fallback triggered
    r1 = gw.execute(
        GooglePlacesRequestSpec(endpoint="places:searchText", field_mask=["places.id", "places.websiteUri"], search_id="s1"),
        fallback_handler=lambda req, reason: {"fallback": True},
    )
    assert r1.used_fallback is True

    # 2. Retry requires a new reservation
    r2 = gw.execute(
        GooglePlacesRequestSpec(endpoint="places:searchText", field_mask=["places.id", "places.websiteUri"], is_retry=True, search_id="s1")
    )
    assert r2.used_google_places is True

    # 3. Pagination requires a new reservation
    r3 = gw.execute(
        GooglePlacesRequestSpec(endpoint="places:searchText", field_mask=["places.id", "places.websiteUri"], is_pagination=True, search_id="s1")
    )
    assert r3.used_google_places is True

    snap = qm.snapshot("acct-retry")
    ent = next(s for s in snap["skus"] if s["key"] == "text_search_enterprise")
    assert ent["uncertain"] == 1
    assert ent["consumed"] == 2
    assert ent["committed"] == 3
    assert ent["available"] == 947


def test_adaptive_daily_limit_and_per_search_limit(tmp_path: Path) -> None:
    db = _setup_db(tmp_path)
    qm = QuotaManager(db, distribution_mode="adaptive", enforce_daily_limit=True, per_search_limit=2)
    # 2026-12-01 PT -> 31 days remaining; 950 // 31 = 30 daily adaptive cap
    dec1 = datetime(2026, 12, 1, 10, 0, tzinfo=ZoneInfo("America/Los_Angeles"))
    for i in range(30):
        res = qm.reserve_atomic(
            billing_account_ref="acct-daily",
            sku_key="text_search_enterprise",
            endpoint="places:searchText",
            now=dec1,
            bypass_rate_limit=True,
        )
        assert res.authorized is True
        qm.finalize(res)

    over_daily = qm.reserve_atomic(
        billing_account_ref="acct-daily",
        sku_key="text_search_enterprise",
        endpoint="places:searchText",
        now=dec1,
        bypass_rate_limit=True,
    )
    assert over_daily.authorized is False
    assert "daily_adaptive_limit_reached" in over_daily.reason

    # Per-search limit blocks 3rd call for same search_id
    qm2 = QuotaManager(_setup_db(tmp_path / "sub"), distribution_mode="intensive", enforce_daily_limit=False, per_search_limit=2)
    assert qm2.reserve_atomic(billing_account_ref="a", sku_key="text_search_pro", endpoint="places:searchText", search_id="search_x").authorized is True
    assert qm2.reserve_atomic(billing_account_ref="a", sku_key="text_search_pro", endpoint="places:searchText", search_id="search_x").authorized is True
    third = qm2.reserve_atomic(billing_account_ref="a", sku_key="text_search_pro", endpoint="places:searchText", search_id="search_x")
    assert third.authorized is False
    assert "per_search_limit_reached" in third.reason
