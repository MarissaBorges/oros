"""Tests for S9 Residual: gap-driven ResearchController, Receita Federal provenance, LocalCNPJIndex, RFB importer, fail-closed Browser Use."""

from __future__ import annotations

import asyncio
import sqlite3
import zipfile
from pathlib import Path
from typing import Any

import httpx
import pytest

from backend.spector.business.entity_resolution import EntityCandidate, ResolvedEntity
from backend.spector.business.evidence import (
    PROVENANCE_FAMILIES,
    compute_confidence,
    confirm_absence,
    merge_field_evidence,
    provenance_family_for,
    summarize_evidence_provenance,
)
from backend.spector.business.enrichment_engine import WebEnrichmentEngine
from backend.spector.business.research_controller import (
    GAP_SOURCE_MATRIX,
    ResearchController,
)
from backend.spector.business.schemas import FieldAttribute, FieldEvidence, FieldStatus
from backend.spector.collectors.browser_use_collector import DeterministicBrowserUseCollector
from backend.spector.collectors.schemas import CollectedSourceResult, CollectionBudget
from backend.spector.digital.lighthouse import LighthouseAdapter
from backend.spector.digital.quick_scan import QuickScanner
from backend.spector.providers.brasilapi import BrasilAPICNPJProvider, CNPJRecord
from backend.spector.providers.cnpj_local import CNPJIntelligenceService, LocalCNPJIndex
from backend.spector.providers.receita_importer import import_receita_open_data


def _valid_cnpj(base8: str, ordem4: str = "0001") -> str:
    body12 = f"{base8:0>8}{ordem4:0>4}"
    w1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    s1 = sum(int(d) * w for d, w in zip(body12, w1)) % 11
    d1 = 0 if s1 < 2 else 11 - s1
    body13 = f"{body12}{d1}"
    w2 = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    s2 = sum(int(d) * w for d, w in zip(body13, w2)) % 11
    d2 = 0 if s2 < 2 else 11 - s2
    return f"{body13}{d2}"


def test_provenance_family_groups_receita_federal_without_false_corroboration() -> None:
    for provider in ("cnpj_local", "brasilapi", "minha_receita", "cnpja", "cnpj_ws", "receitaws"):
        assert PROVENANCE_FAMILIES[provider] == "receita_federal"
        assert provenance_family_for(provider) == "receita_federal"

    ev_local = FieldEvidence(source="cnpj_local", method="cnpj_registry", observed_value="80000.0")
    ev_brapi = FieldEvidence(source="brasilapi", method="cnpj_registry", observed_value="80000.0")
    ev_mr = FieldEvidence(source="minha_receita", method="cnpj_registry", observed_value="80000.0")

    # Single Receita Federal mirror vs 2 mirrors sharing the same origin MUST have identical confidence!
    c1 = compute_confidence([ev_local], FieldStatus.UNVERIFIED, checked_sources=["cnpj_local"])
    c2 = compute_confidence([ev_local, ev_brapi, ev_mr], FieldStatus.UNVERIFIED, checked_sources=["cnpj_local", "brasilapi", "minha_receita"])
    assert c2 == c1

    # Merging 2 RFB mirrors MUST NOT promote UNVERIFIED -> VERIFIED as independent corroboration
    m1 = merge_field_evidence(None, "share_capital", 80000.0, ev_local, verified=False)
    m2 = merge_field_evidence(m1, "share_capital", 80000.0, ev_brapi, verified=False)
    assert m2.status == FieldStatus.UNVERIFIED
    prov = summarize_evidence_provenance(m2.evidence)
    assert prov["providers_count"] == 2
    assert prov["independent_origins_count"] == 1
    assert prov["registry_consistency_confirmed"] is True
    assert prov["independent_corroboration"] is False

    # Independent origin (official_website) DOES corroborate!
    ev_site = FieldEvidence(source="official_website", method="json_ld", observed_value="80000.0")
    m3 = merge_field_evidence(m2, "share_capital", 80000.0, ev_site, verified=False)
    assert m3.status == FieldStatus.VERIFIED
    assert summarize_evidence_provenance(m3.evidence)["independent_corroboration"] is True

    # Two RFB mirrors MUST NOT satisfy ABSENCE_CONFIRMED (>=2 independent origins required)
    not_abs = confirm_absence(None, "website", checked_sources=["cnpj_local", "brasilapi"], evidence_list=[])
    assert not_abs.status == FieldStatus.NOT_FOUND


def test_local_cnpj_index_health_states_and_no_silent_creation(tmp_path: Path) -> None:
    missing = tmp_path / "does_not_exist.sqlite3"
    h_missing = LocalCNPJIndex.inspect_health(missing)
    assert h_missing["status"] == "missing"
    assert h_missing["available"] is False
    assert not missing.exists()

    # open_existing MUST NOT create an empty file
    LocalCNPJIndex.open_existing(missing)
    assert not missing.exists()

    # Empty valid SQLite schema -> status == "empty", available == False
    empty_db = tmp_path / "empty.sqlite3"
    LocalCNPJIndex(db_path=empty_db, create_if_missing=True)
    h_empty = LocalCNPJIndex.inspect_health(empty_db)
    assert h_empty["status"] == "empty"
    assert h_empty["available"] is False

    # Corrupt file -> status == "corrupt", available == False
    corrupt_db = tmp_path / "corrupt.sqlite3"
    corrupt_db.write_bytes(b"not a sqlite database")
    h_corrupt = LocalCNPJIndex.inspect_health(corrupt_db)
    assert h_corrupt["status"] == "corrupt"
    assert h_corrupt["available"] is False

    # Populated index -> available == True
    ok_db = tmp_path / "ok.sqlite3"
    idx = LocalCNPJIndex(db_path=ok_db, dataset_version="2026-12", uf_scope="GO")
    idx.build_from_records(
        [
            CNPJRecord(
                cnpj=_valid_cnpj("11222333"),
                razao_social="CLINICA SORRISO LTDA",
                nome_fantasia="Clínica Sorriso",
                situacao_cadastral="ATIVA",
                porte_cadastral="ME",
                capital_social=50000.0,
                city="Catalão",
                state="GO",
            )
        ]
    )
    h_ok = LocalCNPJIndex.inspect_health(ok_db)
    assert h_ok["status"] == "available"
    assert h_ok["available"] is True
    assert h_ok["records_count"] == 1
    assert h_ok["dataset_version"] == "2026-12"


def test_receita_importer_rfb_codes_municipality_filter_and_atomic_rollback(tmp_path: Path) -> None:
    # Fixture using official RFB municipality code 9301 for Catalão (NOT IBGE 5205109!)
    cnpj_cat = _valid_cnpj("12345678", "0001")
    cnpj_gyn = _valid_cnpj("87654321", "0001")

    mun_csv = tmp_path / "Municipios.csv"
    mun_csv.write_text("9301;CATALAO\n9373;GOIANIA\n", encoding="latin-1")

    est_zip = tmp_path / "Estabelecimentos0.zip"
    est_rows = "\n".join(
        [
            # 21+ columns required; cols: 0=basico,1=ordem,2=dv,4=fantasia,5=sit,10=inicio,11=cnae,13=tipo,14=logr,15=num,17=bairro,19=uf,20=mun_cod
            f"{cnpj_cat[:8]};{cnpj_cat[8:12]};{cnpj_cat[12:]};1;CLINICA CATALAO;02;20200101;00;;;20180315;8630503;;AVENIDA;20 DE AGOSTO;100;;CENTRO;75701010;GO;9301",
            f"{cnpj_gyn[:8]};{cnpj_gyn[8:12]};{cnpj_gyn[12:]};1;LOJA GOIANIA;02;20200101;00;;;20190510;4711302;;RUA;10;200;;SETOR OESTE;74120020;GO;9373",
        ]
    )
    with zipfile.ZipFile(est_zip, "w") as zf:
        zf.writestr("ESTAB.CSV", est_rows.encode("latin-1"))

    emp_csv = tmp_path / "Empresas0.csv"
    emp_csv.write_text(
        "\n".join(
            [
                f"{cnpj_cat[:8]};CLINICA CATALAO SERVICOS LTDA;2062;49;150000,50;01;",
                f"{cnpj_gyn[:8]};LOJA GOIANIA COMERCIO LTDA;2062;49;90000,00;03;",
            ]
        ),
        encoding="latin-1",
    )

    out_db = tmp_path / "spector-cnpj-local.sqlite3"
    res = import_receita_open_data(
        municipios_path=mun_csv,
        estabelecimentos_paths=[est_zip],
        empresas_paths=[emp_csv],
        output_db_path=out_db,
        uf="GO",
        municipality="Catalão",
        competencia="2026-12",
    )
    assert res["ok"] is True
    assert res["inserted"] == 1
    assert res["health"]["competencia"] == "2026-12"
    assert res["health"]["origin"] == "receita_federal_dados_abertos"

    idx = LocalCNPJIndex.open_existing(out_db)
    found = idx.search_by_name_location("Clínica Catalão", city="Catalão", state="GO")
    assert len(found) == 1
    assert found[0].razao_social == "CLINICA CATALAO SERVICOS LTDA"
    assert found[0].capital_social == 150000.50
    assert found[0].porte_cadastral == "ME"
    assert found[0].situacao_cadastral == "ATIVA"

    # Rollback safety: failed re-import (unknown municipality) MUST preserve existing valid index intact!
    with pytest.raises(ValueError, match="não encontrado"):
        import_receita_open_data(
            municipios_path=mun_csv,
            estabelecimentos_paths=[est_zip],
            empresas_paths=[emp_csv],
            output_db_path=out_db,
            uf="GO",
            municipality="Cidade Inexistente",
            competencia="2027-01",
        )
    after_fail = LocalCNPJIndex.inspect_health(out_db)
    assert after_fail["available"] is True
    assert after_fail["records_count"] == 1
    assert after_fail["competencia"] == "2026-12"


def test_gap_driven_controller_skips_satisfied_sources_blocks_remote_without_cnpj_and_resolves_local(tmp_path: Path) -> None:
    assert len(GAP_SOURCE_MATRIX) == 11

    cnpj_val = _valid_cnpj("22333444", "0001")
    db_path = tmp_path / "cnpj.sqlite3"
    idx = LocalCNPJIndex(db_path=db_path, dataset_version="2026-12", uf_scope="GO")
    idx.build_from_records(
        [
            CNPJRecord(
                cnpj=cnpj_val,
                razao_social="ODONTO CATALAO LTDA",
                nome_fantasia="Odonto Catalão",
                cnae_principal="8630503",
                porte_cadastral="EPP",
                situacao_cadastral="ATIVA",
                capital_social=120000.0,
                address="Av. 20 de Agosto, 100",
                city="Catalão",
                state="GO",
            )
        ]
    )

    remote_calls = {"count": 0}

    class _CountingRemote(BrasilAPICNPJProvider):
        def lookup(self, raw_cnpj: str) -> CNPJRecord | None:
            remote_calls["count"] += 1
            return None

    web_calls = {"count": 0}

    class _CountingWeb(WebEnrichmentEngine):
        def enrich_entity(self, entity: ResolvedEntity, existing_attributes=None):  # type: ignore[override]
            web_calls["count"] += 1
            return super().enrich_entity(entity, existing_attributes=existing_attributes)

    http_client = httpx.Client(
        transport=httpx.MockTransport(
            lambda req: httpx.Response(200, text="<html><head><title>Odonto Catalão</title></head><body><h1>Odonto Catalão</h1></body></html>")
        )
    )
    controller = ResearchController(
        web_enricher=_CountingWeb(http_client=http_client),
        cnpj_service=CNPJIntelligenceService(local_index=idx, remote_provider=_CountingRemote()),
        quick_scanner=QuickScanner(http_client=http_client, probe_robots_sitemap=False),
        collector=None,
    )

    # Case 1: website + phone verified, NO CNPJ given -> local index resolves CNPJ, web_enrichment AND remote API SKIPPED!
    ent = ResolvedEntity(
        entity_id="e_gap1",
        canonical_name="Odonto Catalão",
        sources=["google_places"],
        members=[
            EntityCandidate(
                id="m1",
                source="google_places",
                name="Odonto Catalão",
                website="https://odontocatalao.example",
                phone="(64) 3441-1000",
                address="Av. 20 de Agosto, 100",
                city="Catalão",
                state="GO",
                extra={"rating": 4.2},
            )
        ],
        field_attributes={
            "website": FieldAttribute(field="website", value="https://odontocatalao.example", status=FieldStatus.VERIFIED, confidence=0.95),
            "phone": FieldAttribute(field="phone", value="(64) 3441-1000", status=FieldStatus.VERIFIED, confidence=0.95),
            "city": FieldAttribute(field="city", value="Catalão", status=FieldStatus.VERIFIED, confidence=0.95),
            "state": FieldAttribute(field="state", value="GO", status=FieldStatus.VERIFIED, confidence=0.95),
        },
    )
    res = controller.investigate(ent, session_id="spb_gap1")
    assert res.llm_tokens_used == 0
    assert res.economic.cnpj is not None
    assert web_calls["count"] == 0
    assert remote_calls["count"] == 0
    trace_map = {(t.gap, t.source): t for t in res.investigation_trace}
    assert trace_map[("cnpj", "cnpj_local")].status == "consulted"
    assert trace_map[("website", "web_enrichment")].status == "skipped"
    assert trace_map[("economic_registry", "cnpj_remote_api")].status == "skipped"

    # Case 2: No local match & no valid CNPJ -> remote CNPJ API MUST NOT be called!
    ent_unknown = ResolvedEntity(
        entity_id="e_gap2",
        canonical_name="Empresa Fantasma XYZ",
        sources=["google_places"],
        members=[EntityCandidate(id="m2", source="google_places", name="Empresa Fantasma XYZ", city="Catalão", state="GO")],
        field_attributes={"city": FieldAttribute(field="city", value="Catalão", status=FieldStatus.VERIFIED, confidence=0.9)},
    )
    res2 = controller.investigate(ent_unknown, session_id="spb_gap2")
    assert remote_calls["count"] == 0
    assert any(t.source == "cnpj_remote_api" and t.reason == "prerequisite_missing:valid_cnpj" for t in res2.investigation_trace)


def test_browser_use_immediate_fail_closed_no_antibot_wait() -> None:
    collector = DeterministicBrowserUseCollector(
        allow_private_urls=True,
        resolve_dns=False,
        html_fetcher=lambda url, budget: ("<html><title>Um momento…</title><body>Verificando se você é humano</body></html>", 200),
    )
    assert collector.challenge_timeout_seconds == 0.0
    res = collector.collect_url("https://example.com/blocked", source="reclame_aqui", budget=CollectionBudget(timeout_seconds=5.0))
    assert res.status == "blocked"
    assert res.notes == "anti_bot_challenge"
    assert res.latency_ms < 1000.0  # immediate fail-closed, never waits 15s


def test_classify_page_access_no_false_positive_and_all_states() -> None:
    from backend.spector.business.enrichment_engine import classify_page_access
    from backend.spector.collectors.http_collector import parse_html_to_source_result

    # Full HTTP 200 page with recaptcha key inside <script> JSON (real Reclame Aqui regression)
    padding = " ".join(["Reclamação de atraso na entrega do pedido sem retorno do atendimento."] * 25)
    ra_html = (
        "<html><head><title>Empresa Exemplo - Reclame Aqui</title>"
        '<script>window.__ENV__={"PUBLIC_RECAPTCHA_KEY_INVISIBLE":"6Lcc23EUAAAAAH2CA69DBOEmA39ZQa"};</script>'
        "</head><body>"
        f"<p>{padding}</p>"
        '<article><h3 id="complaint-title-abc1"><a href="/x/">Atraso na entrega sem explicação</a></h3>'
        '<p id="complaint-desc-abc1">Comprei o produto e não recebi na data prometida.</p></article>'
        '<article><h3 id="complaint-title-abc2"><a href="/y/">Não consigo cancelar e atendimento não responde</a></h3>'
        '<p id="complaint-desc-abc2">Estou há dias tentando falar com o suporte e ninguém responde.</p></article>'
        "</body></html>"
    )
    assert classify_page_access(ra_html, status_code=200)[0] == "ok"
    parsed = parse_html_to_source_result(
        ra_html,
        url="https://www.reclameaqui.com.br/empresa/exemplo/",
        source="reclame_aqui",
        engine_used="httpx_bs4",
        http_status=200,
    )
    assert parsed.status == "ok"
    assert len(parsed.reports) == 2
    assert all(r.author_hash is None for r in parsed.reports)

    # Distinct block states
    assert classify_page_access("<html><title>Um momento…</title><body>Verificando se você é humano</body></html>")[0] == "anti_bot_challenge"
    assert classify_page_access("<html><title>Verify</title><body>Complete the captcha to continue</body></html>")[0] == "captcha_interactive"
    assert classify_page_access("<html><body>Forbidden</body></html>", status_code=403)[0] == "access_denied"
    assert classify_page_access("<html><body>Access Denied</body></html>", status_code=200)[0] == "access_denied"

    # Timeout reported distinctly as unavailable (not blocked)
    def _timeout_fetch(url: str, budget: CollectionBudget) -> tuple[str, int | None]:
        raise TimeoutError("slow network")

    bu_to = DeterministicBrowserUseCollector(allow_private_urls=True, resolve_dns=False, html_fetcher=_timeout_fetch)
    assert bu_to.page_ready_timeout_seconds == 15.0
    res_to = bu_to.collect_url("https://example.com/slow", source="official_website")
    assert res_to.status == "unavailable"
    assert res_to.notes == "timeout"


def test_standalone_collector_import_no_circular_error() -> None:
    import subprocess
    import sys

    proc = subprocess.run(
        [sys.executable, "-c", "import backend.spector.collectors.http_collector"],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr


def test_lighthouse_graceful_degradation_never_fabricates_metrics(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("shutil.which", lambda name: None)
    adapter = LighthouseAdapter()
    rep = adapter.run("https://example.com")
    assert rep.available is False
    assert rep.performance_score is None
    assert rep.seo_score is None
    assert rep.reason == "lighthouse_not_installed"


def test_rfb_capitals_downloader_imports_only_capitals_and_preserves_bigquery_interior(tmp_path: Path) -> None:
    from backend.spector.providers.receita_importer import download_and_import_rfb_capitals

    out_db = tmp_path / "spector-cnpj-local.sqlite3"
    # Pre-seed Catalão (GO) as if imported via BigQuery
    cnpj_cat_bq = _valid_cnpj("11112222", "0001")
    idx_seed = LocalCNPJIndex(db_path=out_db, create_if_missing=True)
    idx_seed.upsert_region_records(
        [
            CNPJRecord(
                cnpj=cnpj_cat_bq,
                razao_social="CLINICA INTERIOR CATALAO LTDA",
                nome_fantasia="CLINICA INTERIOR",
                cnae_principal="8630503",
                situacao_cadastral="ATIVA",
                city="Catalão",
                state="GO",
                source="bigquery_basedosdados",
            )
        ],
        uf="GO",
        municipality_ibge="5205109",
        municipality_name="Catalão",
        competencia="2026-06-01",
    )

    cnpj_gyn = _valid_cnpj("33334444", "0001")
    cnpj_gyn_baixada = _valid_cnpj("33335555", "0001")
    cnpj_sp = _valid_cnpj("66667777", "0001")
    cnpj_anapolis = _valid_cnpj("88889999", "0001")

    fixtures_dir = tmp_path / "rfb_src"
    fixtures_dir.mkdir()

    def _make_zip(name: str, inner_name: str, text: str) -> Path:
        zp = fixtures_dir / name
        with zipfile.ZipFile(zp, "w") as zf:
            zf.writestr(inner_name, text.encode("latin-1"))
        return zp

    mun_zip = _make_zip("Municipios.zip", "MUN.CSV", "9373;GOIANIA\n7107;SAO PAULO\n9221;ANAPOLIS\n")
    est_zip = _make_zip(
        "Estabelecimentos0.zip",
        "EST.CSV",
        "\n".join(
            [
                f"{cnpj_gyn[:8]};{cnpj_gyn[8:12]};{cnpj_gyn[12:]};1;CLINICA GOIANIA;02;20200101;00;;;20180315;8630503;;AVENIDA;T-63;100;;BUENO;74230100;GO;9373",
                f"{cnpj_gyn_baixada[:8]};{cnpj_gyn_baixada[8:12]};{cnpj_gyn_baixada[12:]};1;BAIXADA GOIANIA;08;20200101;00;;;20180315;8630503;;RUA;1;10;;CENTRO;74000000;GO;9373",
                f"{cnpj_sp[:8]};{cnpj_sp[8:12]};{cnpj_sp[12:]};1;TECH PAULISTA;02;20200101;00;;;20190110;6201501;;AVENIDA;PAULISTA;1000;;BELA VISTA;01310100;SP;7107",
                f"{cnpj_anapolis[:8]};{cnpj_anapolis[8:12]};{cnpj_anapolis[12:]};1;LOJA ANAPOLIS;02;20200101;00;;;20200501;4711302;;RUA;15;50;;CENTRO;75000000;GO;9221",
            ]
        ),
    )
    emp_zip = _make_zip(
        "Empresas0.zip",
        "EMP.CSV",
        "\n".join(
            [
                f"{cnpj_gyn[:8]};CLINICA GOIANIA LTDA;2062;49;200000,00;01;",
                f"{cnpj_gyn_baixada[:8]};BAIXADA GOIANIA LTDA;2062;49;10000,00;01;",
                f"{cnpj_sp[:8]};TECH PAULISTA SA;2054;49;500000,00;05;",
                f"{cnpj_anapolis[:8]};LOJA ANAPOLIS LTDA;2062;49;50000,00;01;",
            ]
        ),
    )

    def _fake_http(url: str) -> str:
        if url.endswith("/webdav/"):
            return '<a href="2026-10/">2026-10/</a><a href="2026-12/">2026-12/</a>'
        return (
            '<a href="Municipios.zip">Municipios.zip</a>'
            '<a href="Estabelecimentos0.zip">Estabelecimentos0.zip</a>'
            '<a href="Empresas0.zip">Empresas0.zip</a>'
        )

    def _fake_dl(url: str, dest: Path) -> Path:
        src = {"Municipios.zip": mun_zip, "Estabelecimentos0.zip": est_zip, "Empresas0.zip": emp_zip}[url.rsplit("/", 1)[-1]]
        import shutil
        shutil.copy2(src, dest)
        return dest

    res = download_and_import_rfb_capitals(
        output_db_path=out_db,
        active_only=True,
        http_get=_fake_http,
        download_fn=_fake_dl,
    )
    assert res["ok"] is True
    assert res["competencia"] == "2026-12"
    assert res["capitals_count"] == 2
    assert res["records_imported"] == 2

    idx_after = LocalCNPJIndex(db_path=out_db)
    assert idx_after.lookup_by_cnpj(cnpj_gyn) is not None
    assert idx_after.lookup_by_cnpj(cnpj_sp) is not None
    # Inactive (BAIXADA) and non-capital (Anápolis) were filtered out
    assert idx_after.lookup_by_cnpj(cnpj_gyn_baixada) is None
    assert idx_after.lookup_by_cnpj(cnpj_anapolis) is None
    # BigQuery-imported interior Catalão was PRESERVED
    assert idx_after.lookup_by_cnpj(cnpj_cat_bq) is not None
    regions = {r["municipality_ibge"] for r in LocalCNPJIndex.inspect_health(out_db)["regions"]}
    assert {"5205109", "5208707", "3550308"}.issubset(regions)


def test_discover_latest_rfb_release_parses_webdav_multistatus_xml() -> None:
    from backend.spector.providers.receita_importer import discover_latest_rfb_release

    def _fake_propfind(url: str) -> str:
        if url.endswith("/webdav/"):
            return (
                '<?xml version="1.0"?>'
                '<d:multistatus xmlns:d="DAV:">'
                "<d:response><d:href>/public.php/webdav/</d:href></d:response>"
                "<d:response><d:href>/public.php/webdav/2026-11/</d:href></d:response>"
                "<d:response><d:href>/public.php/webdav/2026-12/</d:href></d:response>"
                "</d:multistatus>"
            )
        return (
            '<?xml version="1.0"?>'
            '<d:multistatus xmlns:d="DAV:">'
            "<d:response><d:href>/public.php/webdav/2026-12/</d:href></d:response>"
            "<d:response><d:href>/public.php/webdav/2026-12/Municipios.zip</d:href></d:response>"
            "<d:response><d:href>/public.php/webdav/2026-12/Empresas0.zip</d:href></d:response>"
            "<d:response><d:href>/public.php/webdav/2026-12/Estabelecimentos0.zip</d:href></d:response>"
            "</d:multistatus>"
        )

    comp, urls = discover_latest_rfb_release(http_get=_fake_propfind)
    assert comp == "2026-12"
    assert urls["municipios"] == ["https://arquivos.receitafederal.gov.br/public.php/webdav/2026-12/Municipios.zip"]
    assert urls["empresas"] == ["https://arquivos.receitafederal.gov.br/public.php/webdav/2026-12/Empresas0.zip"]
    assert urls["estabelecimentos"] == ["https://arquivos.receitafederal.gov.br/public.php/webdav/2026-12/Estabelecimentos0.zip"]


