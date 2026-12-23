"""Tests for fail-closed DB failure, direct transport ban, zero-cost schema, and fallback."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from backend.config.schema import GooglePlacesBillingConfig, GooglePlacesConfig, GooglePlacesRequestsConfig
from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.spector.billing.google_places.policies import DirectTransportAccessError
from backend.spector.billing.google_places.quota_manager import QuotaManager
from backend.spector.billing.google_places.sku_resolver import GooglePlacesRequestSpec
from backend.spector.business.entity_resolution import EntityCandidate
from backend.spector.providers.google_places.provider import GooglePlacesProvider
from backend.spector.providers.google_places.transport import GooglePlacesTransport


def test_forbids_paid_overage_and_direct_transport_calls() -> None:
    with pytest.raises(ValidationError):
        GooglePlacesBillingConfig(allow_paid_overage=True)
    with pytest.raises(ValidationError):
        GooglePlacesRequestsConfig(allow_wildcard_fieldmask=True)

    transport = GooglePlacesTransport()
    with pytest.raises(DirectTransportAccessError):
        transport.send(
            GooglePlacesRequestSpec(endpoint="places:searchText", field_mask=["places.id"]),
            api_key="AIza-test",
            field_mask_header="places.id",
        )


def test_corrupted_db_fails_closed_and_abrupt_restart_preserves_usage(tmp_path: Path) -> None:
    db_file = tmp_path / "corrupt.sqlite3"
    db_file.write_bytes(b"NOT_A_VALID_SQLITE_DATABASE_HEADER")
    corrupt_db = SQLiteDatabase(db_file)
    qm_corrupt = QuotaManager(corrupt_db)

    with pytest.raises(Exception):
        qm_corrupt.reserve_atomic(
            billing_account_ref="acct-bad",
            sku_key="text_search_enterprise",
            endpoint="places:searchText",
        )

    # Abrupt close without teardown still preserves committed reservation/consumption
    real_db_path = tmp_path / "abrupt.sqlite3"
    db1 = SQLiteDatabase(real_db_path)
    MigrationRunner(db1, ALL_MIGRATIONS).apply_pending()
    qm1 = QuotaManager(db1, distribution_mode="intensive", enforce_daily_limit=False)
    res = qm1.reserve_atomic(
        billing_account_ref="acct-abrupt",
        sku_key="text_search_enterprise",
        endpoint="places:searchText",
    )
    assert res.authorized is True
    del qm1
    del db1

    db2 = SQLiteDatabase(real_db_path)
    qm2 = QuotaManager(db2)
    snap = qm2.snapshot("acct-abrupt")
    ent = next(s for s in snap["skus"] if s["key"] == "text_search_enterprise")
    # Still reserved (1 committed, 949 available) even without finalize()
    assert ent["reserved"] == 1
    assert ent["available"] == 949


def test_automatic_free_fallback_when_no_key_or_disabled(tmp_path: Path) -> None:
    db = SQLiteDatabase(tmp_path / "fallback.sqlite3")
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    qm = QuotaManager(db)

    fallback_cand = EntityCandidate(
        id="osm_fb",
        source="openstreetmap",
        name="Letícia Rufino Interior Design",
        city="Catalão",
        state="GO",
    )

    provider = GooglePlacesProvider(
        config=GooglePlacesConfig(
            enabled=True,
            licensing_authorized=True,
            exclusive_billing_declared=True,
        ),
        quota_manager=qm,
        api_key_provider=lambda: None,  # missing API key
        fallback_fn=lambda q, lim: [fallback_cand],
    )
    out = provider.search_text("arquitetos em Catalão")
    assert out["used_google_places"] is False
    assert out["used_fallback"] is True
    assert len(out["candidates"]) == 1
    assert out["candidates"][0].source == "openstreetmap"

    # Also when enabled=False (default), falls back cleanly
    disabled_provider = GooglePlacesProvider(
        config=GooglePlacesConfig(enabled=False, licensing_authorized=False),
        quota_manager=qm,
        api_key_provider=lambda: "AIza-key",
        fallback_fn=lambda q, lim: [fallback_cand],
    )
    out_dis = disabled_provider.search_text("arquitetos em Catalão")
    assert out_dis["used_google_places"] is False
    assert out_dis["used_fallback"] is True
