"""Tests for SPECTOR Phase 2 S1 & S2: v030 additive migration & Google Places extensions."""

from __future__ import annotations

from pathlib import Path

from backend.config.schema import GooglePlacesConfig, GooglePlacesRequestsConfig
from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.spector.billing.google_places.quota_manager import QuotaManager
from backend.spector.billing.google_places.reconciliation import BillingReconciler
from backend.spector.business.discovery import parse_search_intent
from backend.spector.business.entity_resolution import EntityCandidate
from backend.spector.providers.google_places import (
    DETAILS_ENTERPRISE_ATMOSPHERE_FIELDS,
    GooglePlacesDiscoveryProvider,
    GooglePlacesProvider,
)


class _RecordingTransport:
    def __init__(self, responses: list[dict]) -> None:
        self.responses = list(responses)
        self.calls: list[dict] = []

    def send(self, req, *, api_key, field_mask_header, _gateway_token=None):
        self.calls.append(
            {"endpoint": req.endpoint, "field_mask": field_mask_header, "params": dict(req.params)}
        )
        return self.responses.pop(0) if self.responses else {}


def test_place_details_atmosphere_reviews_when_authorized(tmp_path: Path) -> None:
    db = SQLiteDatabase(tmp_path / "gp_s2_atm.sqlite3")
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    qm = QuotaManager(db, distribution_mode="intensive", enforce_daily_limit=False)
    transport = _RecordingTransport(
        [
            {
                "id": "ChIJ_test_1",
                "displayName": {"text": "Clínica Horizonte"},
                "rating": 4.2,
                "userRatingCount": 112,
                "reviewSummary": {"text": {"text": "Elogios ao atendimento, críticas à demora no WhatsApp."}},
                "editorialSummary": {"text": "Clínica odontológica completa."},
                "reviews": [
                    {
                        "rating": 2,
                        "text": {"text": "Demoram muito para responder no WhatsApp.", "languageCode": "pt-BR"},
                        "authorAttribution": {"displayName": "Maria"},
                        "relativePublishTimeDescription": "há 2 semanas",
                        "publishTime": "2026-12-01T12:00:00Z",
                    }
                ],
            }
        ]
    )
    cfg = GooglePlacesConfig(
        enabled=True,
        licensing_authorized=True,
        exclusive_billing_declared=True,
        billing_account_ref="acct-s2-atm",
        requests=GooglePlacesRequestsConfig(auto_fetch_reviews=True),
    )
    provider = GooglePlacesProvider(
        config=cfg,
        quota_manager=qm,
        api_key_provider=lambda: "AIza-test-key",
        transport=transport,
    )
    res = provider.get_place_details("places/ChIJ_test_1", include_reviews=True)
    assert res["used_google_places"] is True
    assert res["sku_key"] == "place_details_enterprise_atmosphere"
    assert len(res["reviews"]) == 1
    assert res["reviews"][0]["rating"] == 2
    assert res["reviews"][0]["author_name"] == "Maria"
    assert "WhatsApp" in res["review_summary"]
    assert res["editorial_summary"] == "Clínica odontológica completa."
    assert transport.calls[0]["endpoint"] == "places/ChIJ_test_1"
    for field in ("reviews", "reviewSummary", "editorialSummary"):
        assert field in DETAILS_ENTERPRISE_ATMOSPHERE_FIELDS


def test_place_details_downgrades_when_auto_fetch_reviews_disabled(tmp_path: Path) -> None:
    db = SQLiteDatabase(tmp_path / "gp_s2_noatm.sqlite3")
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    qm = QuotaManager(db, distribution_mode="intensive", enforce_daily_limit=False)
    transport = _RecordingTransport([{"id": "ChIJ_test_2", "rating": 4.5}])
    cfg = GooglePlacesConfig(
        enabled=True,
        licensing_authorized=True,
        exclusive_billing_declared=True,
        billing_account_ref="acct-s2-noatm",
        requests=GooglePlacesRequestsConfig(auto_fetch_reviews=False),
    )
    provider = GooglePlacesProvider(
        config=cfg,
        quota_manager=qm,
        api_key_provider=lambda: "AIza-test-key",
        transport=transport,
    )
    res = provider.get_place_details("ChIJ_test_2", include_reviews=True)
    assert res["used_google_places"] is True
    assert res["sku_key"] == "place_details_enterprise"
    assert "reviews" not in transport.calls[0]["field_mask"]


def test_search_nearby_routes_enterprise_then_pro_then_fallback(tmp_path: Path) -> None:
    db = SQLiteDatabase(tmp_path / "gp_s2_nearby.sqlite3")
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    qm = QuotaManager(db, distribution_mode="intensive", enforce_daily_limit=False)
    transport = _RecordingTransport(
        [
            {"places": [{"id": "nb_1", "displayName": {"text": "Odonto Centro"}, "rating": 4.6}]},
            {"places": [{"id": "nb_2", "displayName": {"text": "Odonto Sul"}}]},
        ]
    )
    cfg = GooglePlacesConfig(
        enabled=True,
        licensing_authorized=True,
        exclusive_billing_declared=True,
        billing_account_ref="acct-s2-nb",
    )
    fallback_calls: list[str] = []

    def _fb(q: str, limit: int) -> list[EntityCandidate]:
        fallback_calls.append(q)
        return [EntityCandidate(id="fb_1", source="browser_use_maps", name="Fallback Clínica")]

    provider = GooglePlacesProvider(
        config=cfg,
        quota_manager=qm,
        api_key_provider=lambda: "AIza-test-key",
        transport=transport,
        fallback_fn=_fb,
    )
    # 1. Enterprise available
    r1 = provider.search_nearby(-18.165, -47.946, included_types=["dentist"], limit=5)
    assert r1["used_google_places"] is True
    assert r1["sku_key"] == "nearby_search_enterprise"
    assert r1["candidates"][0].name == "Odonto Centro"

    # Exhaust nearby_search_enterprise -> downgrade to nearby_search_pro
    with db.transaction() as conn:
        conn.execute(
            "UPDATE google_places_quota SET consumed = internal_limit WHERE billing_account_ref=? AND sku_id=?",
            ("acct-s2-nb", qm.catalog.get_sku("nearby_search_enterprise").sku_id),
        )
    r2 = provider.search_nearby(-18.165, -47.946, included_types=["dentist"], limit=5)
    assert r2["used_google_places"] is True
    assert r2["sku_key"] == "nearby_search_pro"
    assert r2["candidates"][0].name == "Odonto Sul"

    # Exhaust nearby_search_pro -> automatic fallback
    with db.transaction() as conn:
        conn.execute(
            "UPDATE google_places_quota SET consumed = internal_limit WHERE billing_account_ref=? AND sku_id=?",
            ("acct-s2-nb", qm.catalog.get_sku("nearby_search_pro").sku_id),
        )
    r3 = provider.search_nearby(-18.165, -47.946, included_types=["dentist"], limit=5)
    assert r3["used_google_places"] is False
    assert r3["used_fallback"] is True
    assert r3["blocked_reason"] == "nearby_search_quota_exhausted"
    assert len(fallback_calls) == 1
    assert r3["candidates"][0].source == "browser_use_maps"


def test_discovery_provider_uses_fallback_when_disabled(tmp_path: Path) -> None:
    db = SQLiteDatabase(tmp_path / "gp_s2_disc.sqlite3")
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    qm = QuotaManager(db)
    cfg = GooglePlacesConfig(enabled=False, licensing_authorized=False)
    provider = GooglePlacesProvider(
        config=cfg,
        quota_manager=qm,
        fallback_fn=lambda q, lim: [EntityCandidate(id="fb_d1", source="browser_use_maps", name=f"FB:{q}")],
    )
    adapter = GooglePlacesDiscoveryProvider(provider)
    intent = parse_search_intent("clínica odontológica Catalão GO")
    found = adapter.discover(intent, limit=5)
    assert len(found) == 1
    assert found[0].source == "browser_use_maps"


def test_reconciler_blocks_when_block_on_discrepancy_true(tmp_path: Path) -> None:
    db = SQLiteDatabase(tmp_path / "gp_s2_rec.sqlite3")
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    reconciler = BillingReconciler(db)
    outcome = reconciler.reconcile(
        billing_account_ref="acct-s2-disc",
        external_usage_by_sku={"text_search_enterprise": 10},
        reported_cost_usd=0.0,
        block_on_discrepancy=True,
    )
    assert outcome.discrepancy_detected is True
    assert outcome.blocked is True
    blocked, _reason = reconciler.breaker.is_blocked("acct-s2-disc")
    assert blocked is True


def test_v030_migration_is_additive_and_preserves_legacy_tables(tmp_path: Path) -> None:
    db = SQLiteDatabase(tmp_path / "gp_s2_v030.sqlite3")
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    with db.connect() as conn:
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        expected_new = {
            "spector_investigation_session",
            "spector_pain_report",
            "spector_pain_cluster",
            "spector_competitor_benchmark",
            "spector_opportunity_dossier",
        }
        assert expected_new.issubset(tables)
        # WhatsApp / campaign tables preserved intact
        for legacy in ("spector_campaign", "spector_conversation", "spector_handoff", "spector_outbox_message"):
            assert legacy in tables
        svc_cols = {
            row[1] for row in conn.execute("PRAGMA table_info(spector_service)").fetchall()
        }
        for col in (
            "setup_price_min_brl",
            "setup_price_max_brl",
            "monthly_price_min_brl",
            "monthly_price_max_brl",
            "target_pain_keys_json",
        ):
            assert col in svc_cols
