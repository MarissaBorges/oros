"""Tests for Spector Maps discovery, Brazilian corporate enrichment, geo scopes, and API endpoints."""

from __future__ import annotations

import json
import os
from pathlib import Path

import django
import httpx
import pytest
from django.test import Client

import backend.app.bootstrap as bootstrap_mod
from backend.config.config_manager import ConfigManager
from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.spector import views as spector_views
from backend.spector.enrichment import (
    CorporateEnrichmentService,
    GeoSearchScope,
    GoogleMapsWebConnector,
    MapsBusinessConnector,
    evaluate_offer_eligibility,
    extract_cnpjs_from_text,
    extract_rating_and_reviews,
    format_cnpj,
    is_social_or_directory_url,
    is_valid_cnpj,
)
from backend.spector.models import Company, Evidence
from backend.spector.repository import SpectorRepository

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")
django.setup()


@pytest.fixture()
def isolated_spector_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("OROS_CFG__SPECTOR__ENABLED", "true")
    monkeypatch.setenv("OROS_CFG__SYSTEM__OFFLINE_MODE", "hybrid")
    monkeypatch.delenv("SPECTOR_WHATSAPP_BOT_URL", raising=False)
    bootstrap_mod.reset_application()
    app = bootstrap_mod.create_application(
        db_path=tmp_path / "oros-maps-test.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        auto_start=True,
    )
    bootstrap_mod._APP_SINGLETON = app
    yield app
    bootstrap_mod.reset_application()


def test_cnpj_validation_formatting_and_extraction() -> None:
    assert is_valid_cnpj("11.222.333/0001-81")
    assert is_valid_cnpj("19131243000197")
    assert not is_valid_cnpj("11111111111111")
    assert not is_valid_cnpj("11.222.333/0001-99")
    assert format_cnpj("11222333000181") == "11.222.333/0001-81"

    snippet = "Razão Social X - CNPJ 11.222.333/0001-81 e inválido 12.345.678/0001-00 e 19131243000197."
    assert extract_cnpjs_from_text(snippet) == ["11222333000181", "19131243000197"]


def test_geo_search_scope_regional_estadual_federal() -> None:
    regional = GeoSearchScope(scope="regional", city="Campinas", state="São Paulo", region="RMC", radius_km=40)
    assert regional.resolved_state() == "SP"
    assert regional.build_location_label() == "Campinas, RMC, SP"
    assert regional.build_search_locations()[0]["city"] == "Campinas"

    est_cap = GeoSearchScope(scope="estadual", state="PR", state_mode="capital_only")
    assert est_cap.build_location_label() == "Curitiba, PR"
    assert est_cap.build_search_locations() == [{"city": "Curitiba", "state": "PR", "region": "", "label": "Curitiba PR"}]

    est_cities = GeoSearchScope(scope="estadual", state="MG", state_mode="specific_cities", specific_cities=["Uberlândia", "Juiz de Fora"])
    locs = est_cities.build_search_locations()
    assert [loc["city"] for loc in locs] == ["Uberlândia", "Juiz de Fora"]

    fed_macro = GeoSearchScope(scope="federal", macro_region="Sul", capitals_only=True)
    assert [loc["state"] for loc in fed_macro.build_search_locations()] == ["PR", "RS", "SC"]
    assert all(loc["city"] for loc in fed_macro.build_search_locations())

    fed_states = GeoSearchScope(scope="federal", states=["SP", "BA"])
    assert [loc["state"] for loc in fed_states.build_search_locations()] == ["SP", "BA"]


def test_maps_business_connector_with_mocked_osm() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "nominatim.openstreetmap.org" in str(request.url):
            return httpx.Response(200, json=[{"lat": "-22.9099", "lon": "-47.0626"}])
        if "overpass" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "elements": [
                        {
                            "type": "node",
                            "id": 101,
                            "tags": {
                                "name": "Odonto Sorriso Campinas",
                                "amenity": "dentist",
                                "addr:street": "Av. Brasil",
                                "addr:housenumber": "1200",
                                "addr:suburb": "Guanabara",
                                "addr:city": "Campinas",
                                "addr:state": "SP",
                                "phone": "+55 19 3232-1000",
                                "website": "https://odontosorriso.example.com.br",
                            },
                        }
                    ]
                },
            )
        return httpx.Response(404)

    connector = MapsBusinessConnector(http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    candidates = connector.search(
        "clínicas odontológicas",
        limit=5,
        task_id="spd_test",
        geo={"scope": "regional", "city": "Campinas", "state": "SP", "radius_km": 25},
    )
    assert len(candidates) == 1
    item = candidates[0]
    assert item.name == "Odonto Sorriso Campinas"
    assert item.city == "Campinas"
    assert item.state == "SP"
    assert item.address == "Av. Brasil 1200, Guanabara"
    assert item.phone == "+55 19 3232-1000"
    assert item.website == "https://odontosorriso.example.com.br"
    assert "google.com/maps/search" in (item.maps_url or "")


def test_google_maps_web_connector_filters_articles_and_keeps_businesses() -> None:
    def fake_search(query: str, limit: int):
        return [
            {
                "title": "Top 10 Melhores Clínicas de Odontologia",
                "url": "https://g1.globo.com/saude/top-10-clinicas.html",
                "snippet": "Artigo geral de notícias.",
            },
            {
                "title": "Odontologia - Wikipédia",
                "url": "https://pt.wikipedia.org/wiki/Odontologia",
                "snippet": "Enciclopédia livre.",
            },
            {
                "title": "Clínica Sorriso Real - CNPJ 11.222.333/0001-81",
                "url": "https://casadosdados.com.br/solucao/cnpj/clinica-sorriso-real-11222333000181",
                "snippet": "Endereço em Campinas SP, telefone (19) 99888-7766.",
            },
            {
                "title": "Clínica Sorriso Real",
                "url": "https://www.google.com/maps/place/Clinica+Sorriso+Real",
                "snippet": "Clínica odontológica em Campinas (19) 3211-4455",
            },
        ]

    connector = GoogleMapsWebConnector(search_fn=fake_search)
    results = connector.search(
        "clínica odontológica",
        limit=10,
        task_id="spd_web",
        geo={"scope": "regional", "city": "Campinas", "state": "SP"},
    )
    assert len(results) == 2
    assert results[0].name == "Clínica Sorriso Real"
    assert results[0].document_number == "11.222.333/0001-81"
    assert results[0].website is None  # directory is not mistaken for company website
    assert results[1].maps_url == "https://www.google.com/maps/place/Clinica+Sorriso+Real"


def test_corporate_enrichment_brasilapi_receitaws_and_signals(tmp_path: Path) -> None:
    db = SQLiteDatabase(tmp_path / "enrich.sqlite3")
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    repo = SpectorRepository(db)

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "brasilapi.com.br/api/cnpj/v1/11222333000181" in url:
            return httpx.Response(
                200,
                json={
                    "razao_social": "SORRISO REAL ODONTOLOGIA LTDA",
                    "nome_fantasia": "Clínica Sorriso Real",
                    "natureza_juridica": "Sociedade Empresária Limitada",
                    "opcao_pelo_mei": False,
                    "opcao_pelo_simples": True,
                    "porte": "EPP",
                    "capital_social": 150000.0,
                    "cnae_fiscal": "8630504",
                    "cnae_fiscal_descricao": "Atividade odontológica",
                    "descricao_situacao_cadastral": "ATIVA",
                    "data_inicio_atividade": "2018-05-10",
                    "logradouro": "Av. Brasil",
                    "numero": "1200",
                    "bairro": "Guanabara",
                    "municipio": "CAMPINAS",
                    "uf": "SP",
                    "ddd_telefone_1": "1932321000",
                    "email": "contato@sorrisoreal.example.com.br",
                    "qsa": [{"nome_socio": "MARIA CLARA MENDES", "qualificacao_socio": "Sócio-Administrador"}],
                },
            )
        if "brasilapi.com.br/api/cnpj/v1/19131243000197" in url:
            return httpx.Response(404)
        if "open.cnpja.com/office/19131243000197" in url:
            return httpx.Response(404)
        if "receitaws.com.br/v1/cnpj/19131243000197" in url:
            return httpx.Response(
                200,
                json={
                    "status": "OK",
                    "nome": "JOAO CARLOS SILVA 12345678900",
                    "fantasia": "JC SERVICOS DIGITAIS",
                    "natureza_juridica": "213-5 - Empresário (Individual)",
                    "simei": {"optante": True},
                    "simples": {"optante": True},
                    "porte": "MICRO EMPRESA",
                    "capital_social": "5000.00",
                    "atividade_principal": [{"code": "6201-5/01", "text": "Desenvolvimento de programas"}],
                    "situacao": "ATIVA",
                    "abertura": "01/03/2021",
                    "logradouro": "Rua das Flores",
                    "numero": "45",
                    "bairro": "Centro",
                    "municipio": "CURITIBA",
                    "uf": "PR",
                    "telefone": "(41) 99999-1111",
                    "email": "joao@jc.example.com.br",
                },
            )
        return httpx.Response(404)

    def fake_search(query: str, limit: int):
        if "CNPJ" in query and "Sorriso" in query:
            return [
                {
                    "title": "Sorriso Real Odontologia Ltda",
                    "url": "https://casadosdados.com.br/11222333000181",
                    "snippet": "CNPJ 11.222.333/0001-81 em Campinas SP",
                }
            ]
        if "funcionários" in query and "Sorriso" in query:
            return [
                {
                    "title": "Clínica Sorriso Real | LinkedIn",
                    "url": "https://br.linkedin.com/company/sorriso-real",
                    "snippet": "Clínica em Campinas com 25 funcionários e faturamento anual de R$ 1,8 milhão.",
                }
            ]
        return []

    service = CorporateEnrichmentService(
        repo,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        search_fn=fake_search,
        extract_fn=lambda u, m: {},
    )

    ltda = service.enrich_company_candidate(
        {"company_name": "Clínica Sorriso Real", "city": "Campinas", "state": "SP", "source_name": "google_maps_places"}
    )
    assert ltda["document_number"] == "11.222.333/0001-81"
    assert ltda["legal_name"] == "SORRISO REAL ODONTOLOGIA LTDA"
    assert ltda["trade_name"] == "Clínica Sorriso Real"
    assert ltda["owner_full_name"] == "MARIA CLARA MENDES"
    assert ltda["company_type"] == "LTDA"
    assert ltda["company_size"] == "EPP"
    assert ltda["employee_count_source"] == "observado"
    assert "25 funcionários" in ltda["employee_count_info"]
    assert ltda["revenue_source"] == "observado"
    assert "1,8 milhão" in ltda["revenue_info"]
    assert ltda["enrichment_status"] == "enriched"

    mei = service.enrich_company_candidate(
        {"company_name": "JC Serviços", "document_number": "19.131.243/0001-97", "city": "Curitiba", "state": "PR"}
    )
    assert mei["company_type"] == "MEI"
    assert mei["company_size"] == "MEI"
    assert mei["owner_full_name"] == "JOAO CARLOS SILVA"
    assert mei["employee_count_source"] == "nao_informado"
    assert "81 mil" in mei["revenue_info"]

    assert len(repo.list(Company)) == 2
    assert len(repo.list(Evidence)) >= 3


def test_strict_offline_location_detection(tmp_path: Path) -> None:
    db = SQLiteDatabase(tmp_path / "offline.sqlite3")
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    cfg = ConfigManager()
    cfg.update({"system": {"offline_mode": "strict"}}, persist=False)
    service = CorporateEnrichmentService(SpectorRepository(db), config=cfg)
    loc = service.detect_approximate_location()
    assert loc["detected"] is False
    assert loc["source"] == "offline"


def test_spector_config_and_scoped_discovery_api(isolated_spector_app, monkeypatch: pytest.MonkeyPatch) -> None:
    client = Client(HTTP_HOST="localhost")

    # 1. Save default operator location in /api/spector/config
    cfg_res = client.post(
        "/api/spector/config",
        data=json.dumps(
            {
                "default_city": "Campinas",
                "default_state": "sp",
                "default_region": "Região Metropolitana",
                "default_radius_km": 35,
                "auto_enrich_corporate": True,
            }
        ),
        content_type="application/json",
    )
    assert cfg_res.status_code == 200
    assert cfg_res.json()["config"]["default_city"] == "Campinas"
    assert cfg_res.json()["config"]["default_state"] == "SP"

    ov = client.get("/api/spector/overview").json()
    assert ov["config"]["default_city"] == "Campinas"
    assert len(ov["brazilian_states"]) == 27

    # 2. Mock Maps connectors and CorporateEnrichmentService for deterministic API test
    class FakeMapsConnector:
        name = "google_maps_places"

        def search(self, query: str, limit: int, *, task_id: str, geo=None):
            city = (geo or {}).get("city") or "Curitiba"
            state = (geo or {}).get("state") or "PR"
            return [
                {
                    "name": f"Clínica Modelo {city}",
                    "source_url": "https://www.google.com/maps/search/?api=1&query=Clinica+Modelo",
                    "website": f"https://clinicamodelo-{city.lower()}.example.com.br",
                    "city": city,
                    "state": state,
                    "country": "BR",
                    "address": "Rua Central, 100",
                    "phone": "+5519999998888",
                    "maps_url": "https://www.google.com/maps/search/?api=1&query=Clinica+Modelo",
                    "quality": 0.85,
                }
            ]

    isolated_spector_app.spector_discovery.connectors["google_maps_places"] = FakeMapsConnector()

    def fake_enrichment_factory():
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={
                    "razao_social": "CLINICA MODELO SERVICOS MEDICOS LTDA",
                    "nome_fantasia": "Clínica Modelo",
                    "natureza_juridica": "Sociedade Empresária Limitada",
                    "opcao_pelo_mei": False,
                    "opcao_pelo_simples": True,
                    "porte": "ME",
                    "capital_social": 50000.0,
                    "cnae_fiscal": "8630503",
                    "cnae_fiscal_descricao": "Atividade médica ambulatorial",
                    "descricao_situacao_cadastral": "ATIVA",
                    "municipio": "CAMPINAS",
                    "uf": "SP",
                    "qsa": [{"nome_socio": "CARLOS ALBERTO SOUZA", "qualificacao_socio": "Sócio-Administrador"}],
                },
            )

        return CorporateEnrichmentService(
            isolated_spector_app.spector_repository,
            http_client=httpx.Client(transport=httpx.MockTransport(handler)),
            search_fn=lambda q, l: [
                {
                    "title": "Clínica Modelo",
                    "url": "https://casadosdados.com.br/11222333000181",
                    "snippet": "CNPJ 11.222.333/0001-81 com 12 funcionários",
                }
            ],
            extract_fn=lambda u, m: {},
        )

    monkeypatch.setattr(spector_views, "_enrichment", fake_enrichment_factory)

    # Regional using saved default location
    reg_res = client.post(
        "/api/spector/discovery/run",
        data=json.dumps(
            {
                "query": "clínicas médicas",
                "scope": "regional",
                "sources": ["google_maps_places"],
                "max_candidates": 5,
            }
        ),
        content_type="application/json",
    )
    assert reg_res.status_code == 200
    reg_data = reg_res.json()
    assert reg_data["filters"]["city"] == "Campinas"
    assert reg_data["filters"]["state"] == "SP"
    assert len(reg_data["companies"]) == 1
    comp = reg_data["companies"][0]
    assert comp["document_number"] == "11.222.333/0001-81"
    assert comp["owner_full_name"] == "CARLOS ALBERTO SOUZA"
    assert comp["company_type"] == "LTDA"
    assert comp["company_size"] == "ME"
    assert "12 funcionários" in comp["employee_count_info"]
    assert reg_data["overview"]["indicators"]["companies_with_cnpj"] == 1

    # Regional overriding to another city & state
    other_res = client.post(
        "/api/spector/discovery/run",
        data=json.dumps(
            {
                "query": "clínicas médicas",
                "scope": "regional",
                "city": "Joinville",
                "state": "SC",
                "sources": ["google_maps_places"],
                "auto_enrich": False,
            }
        ),
        content_type="application/json",
    )
    assert other_res.status_code == 200
    assert other_res.json()["filters"]["city"] == "Joinville"
    assert other_res.json()["filters"]["state"] == "SC"
    assert other_res.json()["hits"][0]["city"] == "Joinville"

    # Explicit company enrich endpoint
    enrich_res = client.post(
        f"/api/spector/companies/{comp['company_id']}/enrich",
        data=json.dumps({}),
        content_type="application/json",
    )
    assert enrich_res.status_code == 200
    assert enrich_res.json()["company"]["legal_name"] == "CLINICA MODELO SERVICOS MEDICOS LTDA"


def test_rating_extraction_website_verification_and_offer_eligibility(tmp_path: Path) -> None:
    assert extract_rating_and_reviews("Restaurante Bom Sabor · 4,8 ★ (142)") == (4.8, 142)
    assert extract_rating_and_reviews("Nota 4.6/5 com 1.250 avaliações no Google") == (4.6, 1250)
    assert extract_rating_and_reviews("Sem nota numérica aqui") == (None, None)

    assert is_social_or_directory_url("https://www.instagram.com/padariaalfa")
    assert is_social_or_directory_url("https://linktr.ee/clinicasorriso")
    assert is_social_or_directory_url("https://casadosdados.com.br/empresa/123")
    assert not is_social_or_directory_url("https://www.clinicaalfa.com.br")

    ok_no_site, reason_no = evaluate_offer_eligibility("no_website", 4.8, 120)
    assert ok_no_site is True
    assert "Sem site próprio" in reason_no and "4.8" in reason_no

    ok_social, reason_soc = evaluate_offer_eligibility("social_only", 4.5, 45)
    assert ok_social is True
    assert "redes sociais" in reason_soc

    no_has_site, _ = evaluate_offer_eligibility("has_website", 4.9, 500)
    assert no_has_site is False

    low_rating, _ = evaluate_offer_eligibility("no_website", 3.4, 20, min_rating=4.0)
    assert low_rating is False

    db = SQLiteDatabase(tmp_path / "sitecheck.sqlite3")
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    repo = SpectorRepository(db)

    def site_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "ativa.example.com.br" in url:
            return httpx.Response(200)
        if "quebrado.example.com.br" in url:
            return httpx.Response(503)
        return httpx.Response(404)

    def site_search(query: str, limit: int):
        if "Instagram Only" in query and "site oficial" in query:
            return [{"title": "Instagram Only (@insta)", "url": "https://www.instagram.com/instaonly", "snippet": "Perfil"}]
        return []

    service = CorporateEnrichmentService(
        repo,
        http_client=httpx.Client(transport=httpx.MockTransport(site_handler)),
        search_fn=site_search,
        extract_fn=lambda u, m: {},
    )
    assert service.verify_company_website(name="Ativa", city="SP", state="SP", website="https://ativa.example.com.br", task_id="t1")["website_status"] == "has_website"
    assert service.verify_company_website(name="Quebrado", city="SP", state="SP", website="https://quebrado.example.com.br", task_id="t2")["website_status"] == "broken_website"
    assert service.verify_company_website(name="Instagram Only", city="SP", state="SP", website=None, task_id="t3")["website_status"] == "social_only"
    assert service.verify_company_website(name="Sem Nada", city="SP", state="SP", website=None, task_id="t4")["website_status"] == "no_website"


def test_discovery_run_offer_mode_filters_high_rated_without_website(
    isolated_spector_app, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = Client(HTTP_HOST="localhost")

    class MultiMapsConnector:
        name = "google_maps_places"

        def search(self, query: str, limit: int, *, task_id: str, geo=None):
            return [
                {
                    "name": "Padaria Estrela",
                    "source_url": "https://www.google.com/maps/place/Padaria+Estrela",
                    "website": None,
                    "city": "Campinas",
                    "state": "SP",
                    "country": "BR",
                    "phone": "+5519988881111",
                    "maps_rating": 4.8,
                    "maps_reviews_count": 210,
                    "quality": 0.85,
                },
                {
                    "name": "Padaria Já Tem Site",
                    "source_url": "https://www.google.com/maps/place/Padaria+Site",
                    "website": "https://padariasite.example.com.br",
                    "city": "Campinas",
                    "state": "SP",
                    "country": "BR",
                    "phone": "+5519988882222",
                    "maps_rating": 4.9,
                    "maps_reviews_count": 300,
                    "quality": 0.85,
                },
                {
                    "name": "Padaria Nota Baixa",
                    "source_url": "https://www.google.com/maps/place/Padaria+Baixa",
                    "website": None,
                    "city": "Campinas",
                    "state": "SP",
                    "country": "BR",
                    "phone": "+5519988883333",
                    "maps_rating": 3.2,
                    "maps_reviews_count": 15,
                    "quality": 0.70,
                },
            ]

    isolated_spector_app.spector_discovery.connectors["google_maps_places"] = MultiMapsConnector()

    def offer_enrichment_factory():
        def handler(request: httpx.Request) -> httpx.Response:
            if "padariasite.example.com.br" in str(request.url):
                return httpx.Response(200)
            return httpx.Response(404)

        return CorporateEnrichmentService(
            isolated_spector_app.spector_repository,
            http_client=httpx.Client(transport=httpx.MockTransport(handler)),
            search_fn=lambda q, l: [],
            extract_fn=lambda u, m: {},
        )

    monkeypatch.setattr(spector_views, "_enrichment", offer_enrichment_factory)

    res = client.post(
        "/api/spector/discovery/run",
        data=json.dumps(
            {
                "query": "padaria",
                "scope": "regional",
                "city": "Campinas",
                "state": "SP",
                "sources": ["google_maps_places"],
                "min_rating": 4.0,
                "website_filter": "without_website",
                "only_offer_eligible": True,
                "max_candidates": 10,
            }
        ),
        content_type="application/json",
    )
    assert res.status_code == 200
    data = res.json()
    assert len(data["companies"]) == 1
    assert len(data["offer_list"]) == 1
    winner = data["offer_list"][0]
    assert winner["legal_name"] == "Padaria Estrela"
    assert winner["website_status"] == "no_website"
    assert winner["offer_eligible"] is True
    assert winner["maps_rating"] == 4.8
    assert data["overview"]["indicators"]["offer_eligible_count"] == 1
    assert data["overview"]["indicators"]["without_website_count"] >= 1


def test_partially_completed_web_search_returns_empty_without_runtime_error() -> None:
    from types import SimpleNamespace
    from backend.spector.discovery import WebSearchConnector

    captured_queries: list[str] = []

    class FakeGovernedToolRegistry:
        is_governed = True

        def execute(self, call, *, allowed_names, task_id=None, approval_id=None, specialist=None):
            args = json.loads(call["function"]["arguments"])
            captured_queries.append(args["query"])
            return SimpleNamespace(
                allowed=True,
                status="partially_completed",
                error=None,
                result=json.dumps({"query": args["query"], "trust": "untrusted", "results": [], "result_count": 0}),
            )

    registry = FakeGovernedToolRegistry()
    maps_web = GoogleMapsWebConnector(registry)
    assert maps_web.search("clinica", 5, task_id="spd_partial", geo={"scope": "regional", "city": "Catalao", "state": "GO"}) == []
    assert any("Catalao" in q for q in captured_queries)

    web_conn = WebSearchConnector(registry)
    assert web_conn.search("clinica Catalao", 5, task_id="spd_partial") == []


def test_maps_connector_broad_offer_query_and_dedup_cleanup() -> None:
    from urllib.parse import parse_qs

    seen_overpass_ql: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if "nominatim.openstreetmap.org" in str(request.url):
            return httpx.Response(200, json=[{"lat": "-18.1661", "lon": "-47.9445"}])
        if "overpass" in str(request.url):
            body = request.content.decode("utf-8", errors="ignore")
            ql = parse_qs(body).get("data", [body])[0]
            seen_overpass_ql.append(ql)
            return httpx.Response(
                200,
                json={
                    "elements": [
                        {
                            "type": "node",
                            "id": 1,
                            "tags": {"name": "Comércio Com Site", "shop": "supermarket", "website": "https://comsite.example.com.br"},
                        },
                        {
                            "type": "node",
                            "id": 2,
                            "tags": {"name": "Clínica Sem Site", "amenity": "clinic", "phone": "+55 64 99999-1111"},
                        },
                    ]
                },
            )
        return httpx.Response(404)

    connector = MapsBusinessConnector(http_client=httpx.Client(transport=httpx.MockTransport(handler)))

    # Empty query in Offer Mode triggers broad commercial POI Overpass clauses and prioritizes no-website first
    broad = connector.search(
        "",
        limit=5,
        task_id="spd_broad",
        geo={
            "scope": "regional",
            "city": "Catalao",
            "state": "GO",
            "region": "Goiandira, Ouvidor, Três Ranchos",
            "website_filter": "without_website",
            "only_offer_eligible": True,
        },
    )
    assert len(broad) == 2
    assert broad[0].name == "Clínica Sem Site"
    assert 'node["shop"]["name"]' in seen_overpass_ql[-1]

    # Duplicated query with regional location string gets cleanly reduced to 'clinica'
    connector.search(
        "clinica clinica Catalao, Goiandira, Ouvidor, Três Ranchos, GO",
        limit=5,
        task_id="spd_dedup",
        geo={"scope": "regional", "city": "Catalao", "state": "GO", "region": "Goiandira, Ouvidor, Três Ranchos"},
    )
    assert '["name"~"clinica",i]' in seen_overpass_ql[-1]
    assert "clinica clinica" not in seen_overpass_ql[-1]


def test_discovery_run_offer_mode_allows_empty_query_and_keeps_unrated_osm_businesses(
    isolated_spector_app, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = Client(HTTP_HOST="localhost")

    class BroadOfferConnector:
        name = "google_maps_places"

        def search(self, query: str, limit: int, *, task_id: str, geo=None):
            return [
                {
                    "name": "Clínica Sem Nota Maps",
                    "source_url": "https://www.google.com/maps/place/Clinica+Sem+Nota",
                    "website": None,
                    "city": "Catalao",
                    "state": "GO",
                    "country": "BR",
                    "phone": "+5564999991111",
                    "maps_rating": None,
                    "quality": 0.80,
                },
                {
                    "name": "Restaurante Estrela 4.8",
                    "source_url": "https://www.google.com/maps/place/Restaurante+Estrela",
                    "website": None,
                    "city": "Catalao",
                    "state": "GO",
                    "country": "BR",
                    "phone": "+5564999992222",
                    "maps_rating": 4.8,
                    "maps_reviews_count": 95,
                    "quality": 0.85,
                },
                {
                    "name": "Loja Nota Baixa",
                    "source_url": "https://www.google.com/maps/place/Loja+Baixa",
                    "website": None,
                    "city": "Catalao",
                    "state": "GO",
                    "country": "BR",
                    "maps_rating": 3.1,
                    "maps_reviews_count": 18,
                    "quality": 0.70,
                },
                {
                    "name": "Oficina Já Tem Site",
                    "source_url": "https://www.google.com/maps/place/Oficina+Site",
                    "website": "https://oficinasite.example.com.br",
                    "city": "Catalao",
                    "state": "GO",
                    "country": "BR",
                    "maps_rating": 4.9,
                    "maps_reviews_count": 210,
                    "quality": 0.85,
                },
            ]

    isolated_spector_app.spector_discovery.connectors["google_maps_places"] = BroadOfferConnector()

    def enrich_factory():
        def handler(request: httpx.Request) -> httpx.Response:
            if "oficinasite.example.com.br" in str(request.url):
                return httpx.Response(200)
            return httpx.Response(404)

        return CorporateEnrichmentService(
            isolated_spector_app.spector_repository,
            http_client=httpx.Client(transport=httpx.MockTransport(handler)),
            search_fn=lambda q, l: [],
            extract_fn=lambda u, m: {},
        )

    monkeypatch.setattr(spector_views, "_enrichment", enrich_factory)

    res = client.post(
        "/api/spector/discovery/run",
        data=json.dumps(
            {
                "query": "",
                "target_market": "",
                "offer_mode": True,
                "scope": "regional",
                "city": "Catalao",
                "state": "GO",
                "region": "Goiandira, Ouvidor, Três Ranchos",
                "sources": ["google_maps_places"],
                "min_rating": 4.0,
                "website_filter": "without_website",
                "only_offer_eligible": True,
                "max_candidates": 10,
            }
        ),
        content_type="application/json",
    )
    assert res.status_code == 200
    data = res.json()
    assert [c["legal_name"] for c in data["offer_list"]] == [
        "Restaurante Estrela 4.8",
        "Clínica Sem Nota Maps",
    ]
    assert "Avaliação não informada publicamente" in data["offer_list"][1]["offer_reason"]


def test_maps_connector_picks_urban_center_fails_over_mirrors_and_extracts_social() -> None:
    from urllib.parse import parse_qs

    called_overpass: list[str] = []
    captured_ql: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "nominatim.openstreetmap.org" in url:
            assert "limit=5" in url
            return httpx.Response(
                200,
                json=[
                    {
                        "class": "boundary",
                        "type": "administrative",
                        "lat": "-17.9783527",
                        "lon": "-47.7203731",
                        "boundingbox": ["-18.5000", "-17.4568", "-48.1724", "-47.2642"],
                    },
                    {
                        "class": "boundary",
                        "type": "administrative",
                        "lat": "-18.1702546",
                        "lon": "-47.9447082",
                        "boundingbox": ["-18.5000", "-17.8928", "-48.1724", "-47.6850"],
                    },
                ],
            )
        if "overpass" in url:
            called_overpass.append(url)
            body = request.content.decode("utf-8", errors="ignore")
            ql = parse_qs(body).get("data", [body])[0]
            captured_ql.append(ql)
            if "overpass.openstreetmap.fr" in url:
                return httpx.Response(200, json={"elements": [], "remark": "runtime error: Query timed out"})
            if "maps.mail.ru" in url:
                return httpx.Response(
                    200,
                    json={
                        "elements": [
                            {"type": "node", "id": 1, "tags": {"name": "odontologia", "amenity": "dentist"}},
                            {
                                "type": "node",
                                "id": 2,
                                "tags": {
                                    "name": "Donana Bistrô",
                                    "amenity": "restaurant",
                                    "addr:street": "Av. 20 de Agosto",
                                    "addr:housenumber": "500",
                                    "contact:instagram": "@donanabistro",
                                    "contact:email": "contato@donana.example.com.br",
                                    "contact:phone": "+55 64 99999-0000",
                                },
                            },
                        ]
                    },
                )
        return httpx.Response(502)

    connector = MapsBusinessConnector(http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    results = connector.search(
        "",
        limit=10,
        task_id="spd_urban",
        geo={"scope": "regional", "city": "Catalao", "state": "GO", "radius_km": 30},
    )
    assert len(results) == 1
    assert results[0].name == "Donana Bistrô"
    assert results[0].email == "contato@donana.example.com.br"
    assert results[0].social_profiles == {"instagram": "https://instagram.com/donanabistro"}
    assert "-18." in captured_ql[0] and "-17.97" not in captured_ql[0]
    assert len(called_overpass) >= 2


def test_google_maps_web_connector_rejects_directories_job_boards_and_portals() -> None:
    def fake_search(query: str, limit: int):
        return [
            {"title": "Catalão, GO | Guia de telefones, endereços, serviços e avaliações", "url": "https://www.guiamais.com.br/catalao-go", "snippet": ""},
            {"title": "Vagas de Catalão Go em Catalão, GO | Indeed", "url": "https://br.indeed.com/q-catal%C3%A3o-go-l-catal%C3%A3o,-go-vagas.html", "snippet": ""},
            {"title": "Empresas em Catalão – GO - Listapa", "url": "https://listapa.com.br/catalao-go", "snippet": ""},
            {"title": "Comércio e Varejo em Catalão-GO: 492 empresas | Listapa", "url": "https://listapa.com.br/catalao-go/comercio-e-varejo", "snippet": ""},
            {"title": "10 MELHORES Empresas e Indústrias Diversas em Catalão, GO - Guia Telefone", "url": "https://www.guiatelefone.com/empresas/catalao-go/comercio-de-produtos-e-servicos/empresas-e-industrias-diversas", "snippet": ""},
            {"title": "Lista telefônica online de empresas em Catalão - GO", "url": "https://www.empresafone.com.br/lista-cidade/empresas-na-cidade-de-catalao-go", "snippet": ""},
            {"title": "Empresas em Catalão (GO): lista com CNPJ e telefone", "url": "https://leadjet.com.br/empresas-em-catalao-go/", "snippet": ""},
            {"title": "Listas de Empresas em Goias (GO) - EmpresAqui", "url": "https://www.empresaqui.com.br/listas-de-empresas/GO/GOIAS", "snippet": ""},
            {"title": "Go Associados Consultoria Empresarial - Reclame AQUI", "url": "https://www.reclameaqui.com.br/empresa/go-associados/", "snippet": ""},
            {"title": "Reclamar contra serviço ou produto de empresas privadas", "url": "https://www.gov.br/pt-br/servicos/reclamar-contra-servico-ou-produto-de-empresas-privadas", "snippet": ""},
            {"title": "Avalie seu Perfil da Empresa no Google - Sebrae Goiás", "url": "https://sebrae.com.br/sites/PortalSebrae/ufs/go", "snippet": ""},
            {"title": "Bendita Brasa Churrascaria", "url": "https://www.google.com/maps/place/Bendita+Brasa", "snippet": "Restaurante em Catalão (64) 3441-1010 4,8 ★ (92)"},
        ]

    connector = GoogleMapsWebConnector(search_fn=fake_search)
    results = connector.search(
        "",
        limit=10,
        task_id="spd_clean",
        geo={"scope": "regional", "city": "Catalao", "state": "GO", "offer_mode": True},
    )
    assert [r.name for r in results] == ["Bendita Brasa Churrascaria"]
    assert results[0].maps_rating == 4.8
    assert results[0].phone == "(64) 3441-1010"


def test_probe_website_active_treats_antibot_403_and_429_as_online(tmp_path: Path) -> None:
    db = SQLiteDatabase(tmp_path / "probe.sqlite3")
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    repo = SpectorRepository(db)

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "blocked-bot.example.com.br" in url:
            return httpx.Response(403)
        if "ratelimited.example.com.br" in url:
            return httpx.Response(429)
        if "missing.example.com.br" in url:
            return httpx.Response(404)
        return httpx.Response(503)

    service = CorporateEnrichmentService(
        repo,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        search_fn=lambda q, l: [],
        extract_fn=lambda u, m: {},
    )
    assert service._probe_website_active("https://blocked-bot.example.com.br") is True
    assert service._probe_website_active("https://ratelimited.example.com.br") is True
    assert service._probe_website_active("https://missing.example.com.br") is False
    assert service._probe_website_active("https://down.example.com.br") is False


def test_enrich_batch_circuit_breaker_and_osm_social_only(tmp_path: Path) -> None:
    db = SQLiteDatabase(tmp_path / "batch.sqlite3")
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    repo = SpectorRepository(db)
    search_calls: list[str] = []

    def empty_search(query: str, limit: int):
        search_calls.append(query)
        return []

    service = CorporateEnrichmentService(
        repo,
        http_client=httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(404))),
        search_fn=empty_search,
        extract_fn=lambda u, m: {},
    )
    candidates = [
        {
            "company_name": f"Negócio Local {i}",
            "city": "Catalao",
            "state": "GO",
            "maps_url": f"https://www.google.com/maps/place/Negocio+{i}",
            "social_profiles": {"instagram": f"https://instagram.com/negocio{i}"} if i == 0 else {},
            "phone": f"+55649999000{i}",
        }
        for i in range(6)
    ]
    out = service.enrich_batch(candidates, max_items=6, only_offer_eligible=True)
    assert len(out) == 6
    assert out[0]["website_status"] == "social_only"
    assert out[0]["offer_eligible"] is True
    assert out[0]["social_profiles"] == {"instagram": "https://instagram.com/negocio0"}
    assert len(search_calls) == 4
