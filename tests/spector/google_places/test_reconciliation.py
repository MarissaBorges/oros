"""Tests for SPECTOR-GP-08 & GP-09: external reconciliation, positive cost block, catalog drift."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from backend.config.schema import GooglePlacesConfig
from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.spector.billing.google_places.policies import CatalogExpiredError, SKUCatalog
from backend.spector.billing.google_places.quota_manager import QuotaManager
from backend.spector.billing.google_places.reconciliation import BillingReconciler
from backend.spector.billing.google_places.sku_resolver import GooglePlacesRequestSpec
from backend.spector.billing.google_places.zero_cost_gateway import ZeroCostGateway


def test_external_consumption_and_positive_cost_trigger_global_block(tmp_path: Path) -> None:
    db = SQLiteDatabase(tmp_path / "gp_reconcile.sqlite3")
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()

    qm = QuotaManager(db, distribution_mode="intensive", enforce_daily_limit=False)
    reconciler = BillingReconciler(db)

    # External Google Cloud console reports 900 calls even though OROS recorded 0
    outcome = reconciler.reconcile(
        billing_account_ref="acct-rec",
        external_usage_by_sku={"text_search_enterprise": 900},
        reported_cost_usd=0.0,
    )
    assert outcome.discrepancy_detected is True
    assert outcome.conservative_totals["text_search_enterprise"] == 900
    assert outcome.blocked is False

    snap = qm.snapshot("acct-rec")
    ent = next(s for s in snap["skus"] if s["key"] == "text_search_enterprise")
    assert ent["available"] == 50  # 950 - 900 conservative!

    # Any positive reported cost triggers immediate persistent global block
    cost_outcome = reconciler.reconcile(
        billing_account_ref="acct-rec",
        external_usage_by_sku={"text_search_enterprise": 1001},
        reported_cost_usd=0.035,
    )
    assert cost_outcome.cost_detected is True
    assert cost_outcome.blocked is True

    res = qm.reserve_atomic(
        billing_account_ref="acct-rec",
        sku_key="text_search_pro",
        endpoint="places:searchText",
    )
    assert res.authorized is False
    assert "circuit_breaker_open" in res.reason


def test_catalog_expiration_and_google_limit_change_fail_closed(tmp_path: Path) -> None:
    db = SQLiteDatabase(tmp_path / "gp_cat.sqlite3")
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    qm = QuotaManager(db)
    catalog = SKUCatalog.load()

    # 1. Expired catalog (> 90 days old) blocks calls
    with pytest.raises(CatalogExpiredError):
        catalog.validate_freshness_and_limits(today=date(2027, 6, 1), max_age_days=90)

    # 2. Simulated Google free-tier reduction detected -> blocks calls fail-closed
    class DummyTransport:
        def send(self, req, *, api_key, field_mask_header, _gateway_token=None):
            return {"places": []}

    cfg = GooglePlacesConfig(
        enabled=True,
        licensing_authorized=True,
        exclusive_billing_declared=True,
        billing_account_ref="acct-drift",
    )
    gw = ZeroCostGateway(
        config=cfg,
        quota_manager=qm,
        transport=DummyTransport(),
        credential_getter=lambda: "AIza-key",
        expected_free_limits={"text_search_enterprise": 500},  # changed from 1000!
    )
    res = gw.execute(
        GooglePlacesRequestSpec(endpoint="places:searchText", field_mask=["places.id", "places.websiteUri"])
    )
    assert res.used_google_places is False
    assert "Free limit changed unexpectedly" in (res.blocked_reason or "")
