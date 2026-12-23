"""Tests for SPECTOR-GP-10 Intelligent Quota Router and SPECTOR-BI-05 attribution."""

from __future__ import annotations

from pathlib import Path

from backend.config.schema import GooglePlacesConfig
from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.spector.billing.google_places.quota_manager import QuotaManager
from backend.spector.providers.google_places.provider import GooglePlacesProvider
from backend.spector.providers.google_places.quota_router import IntelligentQuotaRouter


def test_quota_router_skips_redundant_details_and_downgrades_when_exhausted(tmp_path: Path) -> None:
    db = SQLiteDatabase(tmp_path / "router.sqlite3")
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    qm = QuotaManager(
        db,
        distribution_mode="intensive",
        enforce_daily_limit=False,
        enforce_minute_limit=False,
        per_search_limit=None,
    )

    class MockTransport:
        def send(self, req, *, api_key, field_mask_header, _gateway_token=None):
            return {
                "places": [
                    {
                        "id": "ChIJ_1",
                        "displayName": {"text": "Letícia Rufino Arquitetura Design"},
                        "formattedAddress": "Rua Rosemar Paranhos, 24, Catalão - GO",
                        "primaryType": "architect",
                        "websiteUri": "https://leticiarufino.com.br",
                        "nationalPhoneNumber": "(64) 3441-2776",
                        "rating": 4.9,
                        "userRatingCount": 50,
                        "googleMapsUri": "https://maps.google.com/?cid=1",
                    },
                    {
                        "id": "ChIJ_2",
                        "displayName": {"text": "Escritório Sem Site"},
                        "formattedAddress": "Rua B, 10",
                    },
                ]
            }

    provider = GooglePlacesProvider(
        config=GooglePlacesConfig(
            enabled=True,
            licensing_authorized=True,
            exclusive_billing_declared=True,
            billing_account_ref="acct-router",
        ),
        quota_manager=qm,
        api_key_provider=lambda: "AIza-sim-key",
        transport=MockTransport(),
    )

    res = provider.search_text("arquitetos em Catalão")
    assert res["used_google_places"] is True
    assert res["attribution"] == "Powered by Google"
    assert res["sku_key"] == "text_search_enterprise"
    assert len(res["candidates"]) == 2
    assert res["candidates"][0].extra["persistable"] is False

    # Only ChIJ_2 needs follow-up details; ChIJ_1 already has website, phone, and rating
    pending = IntelligentQuotaRouter.filter_places_needing_details(
        [
            {"id": "ChIJ_1", "websiteUri": "https://leticiarufino.com.br", "nationalPhoneNumber": "123", "rating": 4.9},
            {"id": "ChIJ_2"},
        ]
    )
    assert pending == ["ChIJ_2"]

    # Exhaust text_search_enterprise (1 used + 949 = 950) -> router downgrades to text_search_pro
    for _ in range(949):
        r = qm.reserve_atomic(
            billing_account_ref="acct-router",
            sku_key="text_search_enterprise",
            endpoint="places:searchText",
            bypass_rate_limit=True,
        )
        qm.finalize(r)

    plan = provider.router.plan_business_search("arquitetos em Catalão")
    assert plan.selected_sku == "text_search_pro"
