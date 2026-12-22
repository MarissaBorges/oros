"""Regression tests for S9 post-homologation quality improvements (Fronts A, B, C, Zero-Cost)."""

from __future__ import annotations

import time
from pathlib import Path

from backend.config.schema import GooglePlacesConfig
from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.spector.billing.google_places.quota_manager import QuotaManager
from backend.spector.business.enrichment_engine import WebEnrichmentEngine, classify_page_access
from backend.spector.business.entity_resolution import EntityCandidate, EntityResolver
from backend.spector.business.normalization import (
    classify_digital_url,
    extract_location_from_address_components,
    is_corporate_domain,
    normalize_address,
    parse_city_state_from_address,
    resolve_verified_location,
)
from backend.spector.business.research_controller import (
    ResearchController,
    _build_feature_signals,
    _compute_digital_maturity_score,
)
from backend.spector.business.schemas import FieldAttribute, FieldStatus
from backend.spector.collectors.browser_use_collector import DeterministicBrowserUseCollector
from backend.spector.collectors.http_collector import HttpBs4Collector, parse_html_to_source_result
from backend.spector.collectors.hybrid_collector import HybridMultiSourceCollector
from backend.spector.collectors.schemas import CollectedSourceResult, CollectionBudget
from backend.spector.providers.cnpj_local import CNPJIntelligenceService, CNPJRecord, LocalCNPJIndex
from backend.spector.providers.google_places.field_masks import (
    SEARCH_ENTERPRISE_FIELDS,
    SEARCH_PRO_FIELDS,
)
from backend.spector.providers.google_places.provider import GooglePlacesProvider


def test_address_and_ibge_location_resolution_and_conflicts() -> None:
    # Written street numbers normalize cleanly ("Vinte de Agosto" == "20 de Agosto")
    assert normalize_address("Av. Vinte de Agosto, 2110 - Centro, Catalão - GO").street == "avenida 20 de agosto"
    assert normalize_address("AVENIDA 20 DE AGOSTO, 2110, SETOR CENTRAL").street == "avenida 20 de agosto"

    # Parsing formattedAddress (Brazilian Google Places pattern)
    assert parse_city_state_from_address("Av. João XXIII, 561 - São João, Catalão - GO, 75701-485") == ("Catalão", "GO")
    assert parse_city_state_from_address("Rua A, 10, Uberlandia/MG, Brasil") == ("Uberlandia", "MG")

    # Structured addressComponents
    comps = [
        {"types": ["administrative_area_level_2"], "longText": "Catalão", "shortText": "Catalão"},
        {"types": ["administrative_area_level_1"], "longText": "Goiás", "shortText": "GO"},
    ]
    assert extract_location_from_address_components(comps) == ("Catalão", "GO")

    # IBGE validation canonicalizes accent/case
    geo = resolve_verified_location(
        formatted_address="Av. Vinte de Agosto, 1820 - St. Central, Catalao - GO, 75701-010",
        fallback_city="Catalão",
        fallback_state="GO",
    )
    assert geo["city"] == "Catalão"
    assert geo["state"] == "GO"
    assert geo["ibge_code"] == "5205109"
    assert geo["ibge_verified"] is True
    assert geo["source"] == "formatted_address"
    assert geo["conflict"] is False

    # Conflicting search context MUST NOT silently overwrite place address
    geo_conflict = resolve_verified_location(
        formatted_address="Rua Paulista, 100 - Bela Vista, São Paulo - SP, 01310-000",
        fallback_city="Catalão",
        fallback_state="GO",
    )
    assert geo_conflict["city"] == "São Paulo"
    assert geo_conflict["state"] == "SP"
    assert geo_conflict["conflict"] is True


def test_google_places_candidate_resolves_location_and_separates_third_party_urls(tmp_path: Path) -> None:
    db = SQLiteDatabase(tmp_path / "gp_unit.sqlite3")
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    qm = QuotaManager(db)
    provider = GooglePlacesProvider(
        config=GooglePlacesConfig(enabled=False, licensing_authorized=False),
        quota_manager=qm,
    )

    cand_ig = provider._item_to_candidate(
        {
            "id": "place_vitoria",
            "displayName": {"text": "Vitória Clínica Odontológica - Dentista em Catalão"},
            "formattedAddress": "Av. Vinte de Agosto, 2110 - Centro, Catalão - GO, 75701-010",
            "nationalPhoneNumber": "(64) 99307-0747",
            "websiteUri": "https://www.instagram.com/clinicavitoria_/",
            "primaryType": "dentist",
        },
        0,
        fallback_city="Catalão",
        fallback_state="GO",
    )
    assert cand_ig is not None
    assert cand_ig.city == "Catalão"
    assert cand_ig.state == "GO"
    assert cand_ig.extra["ibge_code"] == "5205109"
    assert cand_ig.website is None
    assert cand_ig.extra["social_profiles"]["instagram"] == "https://www.instagram.com/clinicavitoria_/"
    assert cand_ig.extra["third_party_urls"][0]["category"] == "social_network"

    cand_dir = provider._item_to_candidate(
        {
            "id": "place_novva",
            "displayName": {"text": "Novva odonto Catalão"},
            "formattedAddress": "Av. João XXIII, 561 - São João, Catalão - GO, 75701-485",
            "websiteUri": "https://assistenciamedica.com.br/estabelecimentos/90922-novva-odonto-catalao",
            "primaryType": "dentist",
        },
        1,
    )
    assert cand_dir is not None
    assert cand_dir.city == "Catalão"
    assert cand_dir.state == "GO"
    assert cand_dir.website is None
    assert cand_dir.extra["third_party_urls"][0]["category"] == "business_directory"

    # Zero-Cost FieldMasks remain untouched (no addressComponents expansion required)
    assert "places.addressComponents" not in SEARCH_PRO_FIELDS
    assert "places.addressComponents" not in SEARCH_ENTERPRISE_FIELDS


def test_local_cnpj_matching_catalao_clinics_and_active_vs_ambiguous(tmp_path: Path) -> None:
    idx = LocalCNPJIndex(db_path=tmp_path / "cnpj.sqlite3")
    idx.build_from_records(
        [
            CNPJRecord(
                cnpj="26698453000127",
                razao_social="ODONTO SERVICE LTDA",
                nome_fantasia="NOVVA ODONTO",
                cnae_principal="8630504",
                city="Catalão",
                state="GO",
                address="AVENIDA JOAO XXIII, 561, SALA 2, MAE DE DEUS, 75702130",
                situacao_cadastral="INAPTA",
            ),
            CNPJRecord(
                cnpj="55116442000190",
                razao_social="VITORIA CLINICA ODONTOLOGIA LTDA",
                nome_fantasia=None,
                cnae_principal="8630504",
                city="Catalão",
                state="GO",
                address="AVENIDA 20 DE AGOSTO, 2110, SALA 03, SETOR CENTRAL, 75701010",
                situacao_cadastral="ATIVA",
            ),
            CNPJRecord(
                cnpj="39432071000107",
                razao_social="AURICCHIO RIBEIRO LTDA",
                nome_fantasia="CLINICA UNIAO CATALAO",
                cnae_principal="8630504",
                city="Catalão",
                state="GO",
                address="AVENIDA 20 DE AGOSTO - ACESSO PARA RUA CORONEL AFONSO PARANHOS, 1820, CENTRO, 75701010",
                situacao_cadastral="ATIVA",
            ),
            CNPJRecord(
                cnpj="15589164000173",
                razao_social="NICOLAU NETO CLINICA ODONTOLOGICA LTDA",
                nome_fantasia="CLINICA UNIAO",
                cnae_principal="8630504",
                city="Catalão",
                state="GO",
                address="AVENIDA 20 DE AGOSTO, 1820, CENTRO, 75701010",
                situacao_cadastral="BAIXADA",
            ),
            # Two DISTINCT active clinics with identical names -> MUST remain ambiguous
            CNPJRecord(
                cnpj="67183733000180",
                razao_social="SORRISO DUPLO A LTDA",
                nome_fantasia="SORRISO DUPLO",
                cnae_principal="8630504",
                city="Catalão",
                state="GO",
                address="RUA A, 10, CENTRO, 75701010",
                situacao_cadastral="ATIVA",
            ),
            CNPJRecord(
                cnpj="30709395000167",
                razao_social="SORRISO DUPLO B LTDA",
                nome_fantasia="SORRISO DUPLO",
                cnae_principal="8630504",
                city="Catalão",
                state="GO",
                address="RUA B, 20, CENTRO, 75701010",
                situacao_cadastral="ATIVA",
            ),
        ]
    )
    svc = CNPJIntelligenceService(local_index=idx)

    r_novva = svc.discover_and_verify(
        EntityCandidate(
            id="c1",
            source="google_places",
            name="Novva odonto Catalão",
            city="Catalão",
            state="GO",
            address="Av. João XXIII, 561 - São João, Catalão - GO, 75701-485",
            category="dentist",
        )
    )
    assert r_novva.matched is True
    assert r_novva.record is not None
    assert r_novva.record.cnpj == "26.698.453/0001-27"

    r_vitoria = svc.discover_and_verify(
        EntityCandidate(
            id="c2",
            source="google_places",
            name="Vitória Clínica Odontológica - Dentista em Catalão",
            city="Catalão",
            state="GO",
            address="Av. Vinte de Agosto, 2110 - Centro, Catalão - GO, 75701-010",
            category="dentist",
        )
    )
    assert r_vitoria.matched is True
    assert r_vitoria.record is not None
    assert r_vitoria.record.cnpj == "55.116.442/0001-90"

    r_uniao = svc.discover_and_verify(
        EntityCandidate(
            id="c3",
            source="google_places",
            name="Clínica União Odontologia",
            city="Catalão",
            state="GO",
            address="Av. Vinte de Agosto, 1820 - 2° andar - St. Central, Catalão - GO, 75701-010",
            category="dentist",
        )
    )
    assert r_uniao.matched is True
    assert r_uniao.record is not None
    assert r_uniao.record.cnpj == "39.432.071/0001-07"
    assert r_uniao.record.situacao_cadastral == "ATIVA"

    # Two distinct active matches must still be rejected as ambiguous
    r_amb = svc.discover_and_verify(
        EntityCandidate(
            id="c_amb",
            source="google_places",
            name="Sorriso Duplo",
            city="Catalão",
            state="GO",
            category="dentist",
        )
    )
    assert r_amb.matched is False
    assert r_amb.ambiguous is True


def test_eight_category_url_classification_and_professional_site_safety() -> None:
    cases = [
        ("https://www.clinicapropria.com.br/", "official_website", True),
        ("https://www.instagram.com/clinicavitoria_/", "social_network", False),
        ("https://www.facebook.com/clinica/", "social_network", False),
        ("https://assistenciamedica.com.br/estabelecimentos/90922", "business_directory", False),
        ("https://www.tavily.com/knowledge/company/churrascaria-espettus", "business_directory", False),
        ("https://www.zoominfo.com/c/example/123", "business_directory", False),
        ("https://www.mercadolivre.com.br/loja", "marketplace", False),
        ("https://linktr.ee/clinica", "link_aggregator", False),
        ("https://www.doctoralia.com.br/dentista", "booking_platform", False),
        ("https://wa.me/5564999999999", "commercial_profile", False),
        ("https://pt.wikipedia.org/wiki/Odontologia", "unknown_url", False),
    ]
    for url, expected_cat, expected_own in cases:
        cls = classify_digital_url(url)
        assert cls.category == expected_cat, f"{url} -> {cls.category}"
        assert cls.is_own_institutional_site is expected_own
        assert is_corporate_domain(url) is expected_own

    # HTML parser never marks Instagram/Linktree/directory as professional_site=verified
    html = "<html><head><title>Perfil</title></head><body>" + ("Texto " * 40) + "</body></html>"
    parsed_ig = parse_html_to_source_result(
        html,
        url="https://www.instagram.com/clinicavitoria_/",
        source="official_website",
        engine_used="httpx_bs4",
        http_status=200,
    )
    assert parsed_ig.feature_signals["professional_site"] != "verified"

    # Unrelated institutional domain fails identity verification
    feats_unverified = _build_feature_signals(
        website_status=FieldStatus.UNVERIFIED,
        quick_scan=None,
        site_collection=CollectedSourceResult(
            source="official_website",
            url="https://outrodominio.com.br",
            engine_used="httpx_bs4",
            status="ok",
            feature_signals={"professional_site": "verified", "online_booking": "unknown", "automated_support": "unknown", "client_portal": "unknown", "auto_reminders": "unknown", "business_whatsapp": "unknown"},
        ),
        website_url="https://outrodominio.com.br",
        domain_identity_verified=False,
    )
    assert feats_unverified["professional_site"] != "verified"

    # Maturity score credits third-party presence modestly without institutional site bonus
    score_tp = _compute_digital_maturity_score(
        website_status=FieldStatus.NOT_FOUND,
        quick_scan=None,
        features=feats_unverified,
        social_profiles={"instagram": "https://www.instagram.com/x/"},
        third_party_presence=[{"url": "https://assistenciamedica.com.br/x", "category": "business_directory"}],
    )
    assert 0.0 < score_tp <= 10.0


def test_collector_cache_login_wall_budget_and_browser_timeout_preserved() -> None:
    # 1. Social login wall classifies as access_denied (never launches Chromium)
    state, reason = classify_page_access("<html><head><title>Entrar • Instagram</title></head><body>Log in to Instagram</body></html>")
    assert state == "access_denied"
    assert reason == "login_wall_required"

    # 2. Browser Use preserves legitimate 15s page ready timeout
    bu = DeterministicBrowserUseCollector(chromium_path="/usr/bin/chromium")
    assert bu.page_ready_timeout_seconds == 15.0

    # 3. HybridMultiSourceCollector caches identical URL results
    calls = {"http": 0}

    class _FakeHttp:
        def collect_url(self, url: str, *, source: str = "official_website", budget: CollectionBudget | None = None):
            calls["http"] += 1
            return CollectedSourceResult(source=source, url=url, engine_used="httpx_bs4", status="ok")

    hybrid = HybridMultiSourceCollector(http_collector=_FakeHttp(), browser_collector=bu)
    r1 = hybrid.collect_url("https://clinica.example", source="official_website")
    r2 = hybrid.collect_url("https://clinica.example", source="official_website")
    assert r1.status == "ok" and r2.status == "ok"
    assert calls["http"] == 1

    # 4. ResearchController records latency_ms, handles third-party website safely, and enforces entity budget
    class _SlowCollector:
        def collect_url(self, url: str, *, source: str = "official_website", budget: CollectionBudget | None = None):
            time.sleep(0.05)
            return CollectedSourceResult(source=source, url=url, engine_used="httpx_bs4", status="ok")

    entity = EntityResolver().resolve_batch(
        [
            EntityCandidate(
                id="ent_tp",
                source="google_places",
                name="Vitória Clínica Odontológica",
                address="Av. Vinte de Agosto, 2110 - Centro, Catalão - GO, 75701-010",
                website="https://www.instagram.com/clinicavitoria_/",
                category="dentist",
                extra={"social_profiles": {"instagram": "https://www.instagram.com/clinicavitoria_/"}},
            )
        ]
    ).entities[0]
    rc = ResearchController(
        web_enricher=WebEnrichmentEngine(search_fn=lambda q, lim: []),
        collector=_SlowCollector(),
        entity_budget_seconds=1.0,
        social_source_timeout_seconds=1.0,
    )
    res = rc.investigate(entity, auto_quick_scan=False)
    assert res.digital.website is None
    assert res.digital.website_status == FieldStatus.NOT_FOUND
    assert res.digital.feature_signals["professional_site"] != "verified"
    assert res.digital.website_classification == "social_network"
    assert res.digital.third_party_presence
    assert res.field_attributes["city"].value == "Catalão"
    assert res.field_attributes["state"].value == "GO"
    assert res.llm_tokens_used == 0
    assert any(log.latency_ms >= 0.0 for log in res.investigation_trace)
