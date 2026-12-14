"""Tests for SPECTOR-BI-02 unified evidence semantics and Letícia Rufino regression."""

from __future__ import annotations

from pathlib import Path

import httpx

from backend.config.config_manager import ConfigManager
from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.spector.business.evidence import (
    build_attributes_from_company,
    compute_confidence,
    confirm_absence,
    filter_persistable_attributes,
    merge_field_evidence,
    record_not_found,
    record_unavailable,
)
from backend.spector.business.schemas import FieldAttribute, FieldEvidence, FieldStatus
from backend.spector.enrichment import CorporateEnrichmentService
from backend.spector.models import Company
from backend.spector.repository import SpectorRepository


def test_all_seven_field_statuses_and_deterministic_confidence() -> None:
    expected = {
        "VERIFIED",
        "UNVERIFIED",
        "NOT_FOUND",
        "NOT_SEARCHED",
        "UNAVAILABLE",
        "CONFLICTING",
        "ABSENCE_CONFIRMED",
    }
    assert {s.value for s in FieldStatus} == expected

    ev1 = FieldEvidence(source="openstreetmap", method="osm_tag", observed_value="(64) 3441-2776")
    ev2 = FieldEvidence(source="official_website", method="identity_match", observed_value="(64) 3441-2776")

    assert compute_confidence([], FieldStatus.NOT_SEARCHED) == 0.0
    assert compute_confidence([], FieldStatus.UNAVAILABLE) == 0.0
    assert 0.0 < compute_confidence([], FieldStatus.NOT_FOUND, checked_sources=["searxng"]) <= 0.45

    c_unverified = compute_confidence([ev1], FieldStatus.UNVERIFIED, checked_sources=["openstreetmap"])
    c_verified_single = compute_confidence([ev2], FieldStatus.VERIFIED, checked_sources=["official_website"])
    c_verified_multi = compute_confidence(
        [ev1, ev2], FieldStatus.VERIFIED, checked_sources=["openstreetmap", "official_website"]
    )
    assert c_unverified <= 0.79
    assert c_verified_multi > c_verified_single

    c_conflict = compute_confidence([ev1, ev2], FieldStatus.CONFLICTING, checked_sources=["openstreetmap", "official_website"])
    assert c_conflict < c_verified_single

    c_absent = compute_confidence(
        [], FieldStatus.ABSENCE_CONFIRMED, checked_sources=["searxng", "official_website"]
    )
    assert c_absent >= 0.75


def test_empty_values_remain_not_searched_and_never_overwrite() -> None:
    attr = FieldAttribute(field="website")
    assert attr.status == FieldStatus.NOT_SEARCHED

    ev_empty = FieldEvidence(source="openstreetmap", method="osm_tag", observed_value=None)
    after_empty = merge_field_evidence(attr, "website", None, ev_empty)
    assert after_empty.status == FieldStatus.NOT_SEARCHED
    assert after_empty.value is None

    ev_site = FieldEvidence(
        source="official_website",
        source_url="https://leticiarufino.com.br",
        method="identity_match",
        observed_value="https://leticiarufino.com.br",
    )
    verified_attr = merge_field_evidence(after_empty, "website", "https://leticiarufino.com.br", ev_site, verified=True)
    assert verified_attr.status == FieldStatus.VERIFIED

    still_verified = merge_field_evidence(verified_attr, "website", "", ev_empty)
    assert still_verified.status == FieldStatus.VERIFIED
    assert still_verified.value == "https://leticiarufino.com.br"

    # Single not-found must not downgrade existing verified fact or confirm absence alone
    still_verified = record_not_found(still_verified, "website", source="searxng")
    assert still_verified.status == FieldStatus.VERIFIED

    only_not_found = record_not_found(None, "website", source="searxng")
    assert only_not_found.status == FieldStatus.NOT_FOUND

    # Absence confirmation requires >= 2 independent sources without unavailability
    not_confirmed_yet = confirm_absence(
        only_not_found, "website", checked_sources=["searxng"], evidence_list=[]
    )
    assert not_confirmed_yet.status == FieldStatus.NOT_FOUND

    confirmed = confirm_absence(
        only_not_found, "website", checked_sources=["searxng", "cnpj_local"], evidence_list=[]
    )
    assert confirmed.status == FieldStatus.ABSENCE_CONFIRMED


def test_conflicting_evidence_preserved_without_silent_overwrite() -> None:
    ev_a = FieldEvidence(source="openstreetmap", method="osm_tag", observed_value="(64) 3441-2776")
    ev_b = FieldEvidence(source="brasilapi", method="cnpj_registry", observed_value="(64) 3441-9999")

    attr = merge_field_evidence(None, "phone", "(64) 3441-2776", ev_a)
    conflicted = merge_field_evidence(attr, "phone", "(64) 3441-9999", ev_b)

    assert conflicted.status == FieldStatus.CONFLICTING
    assert len(conflicted.conflicts) == 2
    assert {c.value for c in conflicted.conflicts} == {"(64) 3441-2776", "(64) 3441-9999"}


def test_license_policy_blocks_google_places_persistence_in_repository(tmp_path: Path) -> None:
    db = SQLiteDatabase(tmp_path / "license.sqlite3")
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    repo = SpectorRepository(db)

    gp_ev = FieldEvidence(
        source="google_places",
        source_url="https://maps.google.com/?cid=123",
        method="identity_match",
        observed_value="https://restrito.example.com.br",
    )
    osm_ev = FieldEvidence(
        source="openstreetmap",
        method="osm_tag",
        observed_value="Rua Rosemar Paranhos, 24",
    )
    gp_place_id_ev = FieldEvidence(
        source="google_places",
        method="identity_match",
        observed_value="ChIJ123456",
    )

    website_attr = merge_field_evidence(None, "website", "https://restrito.example.com.br", gp_ev)
    address_attr = merge_field_evidence(None, "address", "Rua Rosemar Paranhos, 24", osm_ev)
    place_id_attr = merge_field_evidence(None, "place_id", "ChIJ123456", gp_place_id_ev)

    company = Company(
        legal_name="Empresa Teste Licenca",
        city="Catalao",
        state="GO",
        country="BR",
        field_attributes={
            "website": website_attr.model_dump(mode="json"),
            "address": address_attr.model_dump(mode="json"),
            "place_id": place_id_attr.model_dump(mode="json"),
        },
    )
    saved = repo.save(company)
    assert saved.field_attributes["address"]["value"] == "Rua Rosemar Paranhos, 24"
    assert saved.field_attributes["website"]["value"] is None
    assert saved.field_attributes["website"]["status"] == FieldStatus.NOT_SEARCHED.value
    assert saved.field_attributes["place_id"]["value"] == "ChIJ123456"

    # Direct filter check as well
    filtered = filter_persistable_attributes(company.field_attributes)
    assert filtered["website"]["value"] is None


def test_backward_compatibility_with_legacy_company_records(tmp_path: Path) -> None:
    db = SQLiteDatabase(tmp_path / "legacy.sqlite3")
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    repo = SpectorRepository(db)

    with db.transaction() as conn:
        conn.execute(
            """INSERT INTO spector_company
               (id, legal_name, city, state, country, source_status, created_at, updated_at)
               VALUES ('spc_legacy1', 'Escritório Legado', 'Catalão', 'GO', 'BR', 'observed',
                       '2026-12-01T00:00:00Z', '2026-12-01T00:00:00Z')"""
        )

    loaded = repo.get(Company, "spc_legacy1")
    assert loaded is not None
    assert loaded.field_attributes == {}
    attrs = build_attributes_from_company(loaded)
    assert attrs.get("legal_name").value == "Escritório Legado"
    assert attrs.get("legal_name").status == FieldStatus.UNVERIFIED
    assert attrs.get("website").status == FieldStatus.NOT_SEARCHED
    assert attrs.get("cnpj").status == FieldStatus.NOT_SEARCHED


def test_leticia_rufino_regression_discovers_website_from_independent_source(tmp_path: Path) -> None:
    db = SQLiteDatabase(tmp_path / "leticia_ok.sqlite3")
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    repo = SpectorRepository(db)

    def http_handler(request: httpx.Request) -> httpx.Response:
        if "leticiarufino.com.br" in str(request.url):
            return httpx.Response(200, text="<html><title>Letícia Rufino Arquitetura Design</title></html>")
        return httpx.Response(404)

    def web_search(query: str, limit: int):
        # Exact OSM name query misses; brand-core query finds the official website
        if "Interior Design" in query:
            return []
        if "Letícia Rufino" in query:
            return [
                {
                    "title": "Letícia Rufino Arquitetura Design — Catalão, GO",
                    "url": "https://leticiarufino.com.br",
                    "snippet": "Escritório de arquitetura e design de interiores em Catalão, Rua Rosemar Paranhos, 24.",
                }
            ]
        return []

    service = CorporateEnrichmentService(
        repo,
        http_client=httpx.Client(transport=httpx.MockTransport(http_handler)),
        search_fn=web_search,
        extract_fn=lambda u, m: {},
    )

    out = service.enrich_company_candidate(
        {
            "company_name": "Letícia Rufino Interior Design",
            "address": "Rua Rosemar Paranhos, 24",
            "city": "Catalão",
            "state": "GO",
            "maps_category": "interior_design",
            "maps_rating": 4.9,
            "maps_reviews_count": 50,
            "website": None,
            "source_name": "openstreetmap",
        }
    )

    assert out["website"] == "https://leticiarufino.com.br"
    assert out["website_status"] == "has_website"
    assert out["offer_eligible"] is False
    web_attr = out["field_attributes"]["website"]
    assert web_attr["status"] == FieldStatus.VERIFIED.value
    assert web_attr["value"] == "https://leticiarufino.com.br"
    assert web_attr["confidence"] >= 0.85


def test_leticia_rufino_regression_source_unavailable_never_offers_site(tmp_path: Path) -> None:
    db = SQLiteDatabase(tmp_path / "leticia_unavail.sqlite3")
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    repo = SpectorRepository(db)

    def failing_search(query: str, limit: int):
        raise RuntimeError("SearXNG unavailable")

    service = CorporateEnrichmentService(
        repo,
        http_client=httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(404))),
        search_fn=failing_search,
        extract_fn=lambda u, m: {},
    )

    out = service.enrich_company_candidate(
        {
            "company_name": "Letícia Rufino Interior Design",
            "address": "Rua Rosemar Paranhos, 24",
            "city": "Catalão",
            "state": "GO",
            "maps_rating": 4.9,
            "maps_reviews_count": 50,
            "website": None,
            "source_name": "openstreetmap",
        }
    )

    assert out["website"] is None
    assert out["website_status"] == "unknown"
    assert out["offer_eligible"] is False
    assert out["field_attributes"]["website"]["status"] == FieldStatus.UNAVAILABLE.value

    # Also verify strict offline mode never triggers false positive OFERTAR SITE
    cfg = ConfigManager()
    cfg.update({"system": {"offline_mode": "strict"}}, persist=False)
    offline_service = CorporateEnrichmentService(repo, config=cfg)
    check = offline_service.verify_company_website(
        name="Letícia Rufino Interior Design",
        city="Catalão",
        state="GO",
        website=None,
        task_id="t_off",
    )
    assert check["website_status"] == "unknown"
    assert check["field_status"] == FieldStatus.UNAVAILABLE.value
    assert record_unavailable(None, "website", source="searxng").status == FieldStatus.UNAVAILABLE
