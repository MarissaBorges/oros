"""Tests for SPECTOR S9 Residual: BigQuery Zero-Cost regional CNPJ integration."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from django.test import Client

from backend.spector.billing.bigquery_zero_cost import (
    OFFICIAL_BQ_FREE_TIER_BYTES,
    BigQueryZeroCostController,
)
from backend.spector.business.entity_resolution import EntityCandidate, ResolvedEntity
from backend.spector.business.evidence import summarize_evidence_provenance
from backend.spector.business.research_controller import GAP_SOURCE_MATRIX, ResearchController
from backend.spector.business.schemas import FieldEvidence
from backend.spector.providers.bigquery_cnpj import (
    BigQueryCNPJAdapter,
    BigQueryError,
    build_competence_discovery_query,
    build_regional_cnpj_query,
    validate_ibge_municipality,
    validate_uf,
)
from backend.spector.providers.brasilapi import CNPJRecord
from backend.spector.providers.cnpj_local import CNPJIntelligenceService, LocalCNPJIndex

# Valid Brazilian CNPJs (modulo-11 check digits)
CNPJ_CATALAO_1 = "11.222.333/0001-81"
CNPJ_CATALAO_2 = "11.444.777/0001-61"
CNPJ_GOIANIA_1 = "33.000.167/0001-01"
CNPJ_INVALID = "12.345.678/0001-00"


def _make_bq_schema(include_simples: bool = False) -> dict:
    names = [
        "cnpj", "cnpj_basico", "identificador_matriz_filial", "nome_fantasia",
        "situacao_cadastral", "data_inicio_atividade", "cnae_fiscal_principal",
        "cnae_fiscal_secundaria", "sigla_uf", "id_municipio", "id_municipio_rf",
        "tipo_logradouro", "logradouro", "numero", "complemento", "bairro",
        "cep", "ddd_1", "telefone_1", "email", "razao_social",
        "natureza_juridica", "capital_social", "porte",
    ]
    if include_simples:
        names.extend(["opcao_simples", "opcao_mei"])
    return {"fields": [{"name": n} for n in names]}


def _bq_row(cnpj: str, razao: str, fantasia: str, ibge: str, uf: str = "GO", capital: str = "50000") -> dict:
    digits = "".join(c for c in cnpj if c.isdigit())
    vals = [
        digits, digits[:8], "1", fantasia,
        "2", "2020-01-15", "8630503", "8630504",
        uf, ibge, "9301",
        "RUA", "PRINCIPAL", "100", "", "CENTRO",
        "75701000", "64", "34410000", "contato@empresa.example", razao,
        "2062", capital, "1",
    ]
    return {"f": [{"v": v} for v in vals]}


def _make_transport(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_sql_builder_parameterized_partitioned_no_select_star():
    sql = build_regional_cnpj_query(include_simples=False)
    assert "SELECT *" not in sql.upper()
    assert "e.data_referencia = @competencia" in sql
    assert "emp.data_referencia = @competencia" in sql
    assert "e.cnpj_basico = emp.cnpj_basico" in sql
    assert "e.sigla_uf = @uf" in sql
    assert "CAST(e.id_municipio AS STRING) = @id_municipio" in sql
    assert "CAST(e.cnpj AS STRING)" in sql
    assert "basedosdados.br_rf_cnpj.simples" not in sql
    assert "5205109" not in sql  # never hardcode Catalão

    sql_simples = build_regional_cnpj_query(include_simples=True)
    assert "basedosdados.br_rf_cnpj.simples" in sql_simples
    assert "s.opcao_simples" in sql_simples

    meta_sql = build_competence_discovery_query()
    assert "INFORMATION_SCHEMA.PARTITIONS" in meta_sql
    assert "LIMIT 24" in meta_sql

    with pytest.raises(ValueError):
        validate_uf("ZZ")
    with pytest.raises(ValueError):
        validate_ibge_municipality("52051")


def test_common_competence_discovery_and_bd_pro_fallback(tmp_path: Path):
    calls: list[dict] = []

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content.decode())
        if "configuration" in body and body["configuration"].get("dryRun"):
            q = body["configuration"]["query"]
            if "INFORMATION_SCHEMA.PARTITIONS" in q["query"]:
                return httpx.Response(200, json={"statistics": {"totalBytesProcessed": "524288"}})
            comp = next(p["parameterValue"]["value"] for p in q["queryParameters"] if p["name"] == "competencia")
            calls.append({"dryRun": True, "competencia": comp})
            if comp == "2026-11-01":
                return httpx.Response(403, text="Access Denied: BD Pro required for latest partition")
            return httpx.Response(200, json={"statistics": {"totalBytesProcessed": "250000000"}})
        calls.append(body)
        if "INFORMATION_SCHEMA.PARTITIONS" in body["query"]:
            return httpx.Response(
                200,
                json={
                    "schema": {"fields": [{"name": "partition_id"}]},
                    "rows": [
                        {"f": [{"v": "20261101"}]},
                        {"f": [{"v": "20260901"}]},
                    ],
                },
            )
        return httpx.Response(200, json={"totalBytesProcessed": "250000000"})

    qc = BigQueryZeroCostController(tmp_path / "bq.sqlite3")
    adapter = BigQueryCNPJAdapter(
        enabled=True,
        project_id="oros-data-test",
        quota_controller=qc,
        http_client=_make_transport(handler),
        token_provider=lambda: "fake-token",
        billing_checker=lambda _: "sandbox",
    )
    disc = adapter.discover_latest_common_competencia("GO", "5205109")
    assert disc["competencia"] == "2026-09-01"
    assert disc["estimated_bytes"] == 250_000_000
    assert "newest_restricted_bd_pro:2026-11-01->using_free:2026-09-01" == disc["lag_note"]
    assert calls[0]["maximumBytesBilled"] == "10485760"
    assert calls[1]["dryRun"] is True
    assert calls[2]["dryRun"] is True


def test_zero_cost_controller_fail_closed_policies(tmp_path: Path):
    qc = BigQueryZeroCostController(
        tmp_path / "bq.sqlite3",
        monthly_free_limit_bytes=OFFICIAL_BQ_FREE_TIER_BYTES,
        safety_margin_percent=10,
        max_bytes_per_query=1_000_000,
        sandbox_only=True,
        allow_paid_queries=False,
    )
    # Missing project
    r0 = qc.check_policy_and_reserve(
        project_id="", estimated_bytes=100, billing_state="sandbox", query_kind="q", idempotency_key="k0"
    )
    assert not r0.allowed and r0.reason == "invalid_project_id"
    # Billing enabled blocked under sandbox_only
    r1 = qc.check_policy_and_reserve(
        project_id="p1", estimated_bytes=100, billing_state="billing_enabled", query_kind="q", idempotency_key="k1"
    )
    assert not r1.allowed and r1.reason == "billing_state_unverified_or_enabled"
    # Unknown billing blocked fail-closed
    r2 = qc.check_policy_and_reserve(
        project_id="p1", estimated_bytes=100, billing_state="unknown", query_kind="q", idempotency_key="k2"
    )
    assert not r2.allowed and r2.reason == "billing_state_unverified_or_enabled"
    # Missing dry-run estimate blocked
    r3 = qc.check_policy_and_reserve(
        project_id="p1", estimated_bytes=None, billing_state="sandbox", query_kind="q", idempotency_key="k3"
    )
    assert not r3.allowed and r3.reason == "dry_run_estimate_missing"
    # Exceeds max_bytes_per_query blocked
    r4 = qc.check_policy_and_reserve(
        project_id="p1", estimated_bytes=2_000_000, billing_state="sandbox", query_kind="q", idempotency_key="k4"
    )
    assert not r4.allowed and r4.reason == "exceeds_max_bytes_per_query"
    # Paid queries forbidden even if someone sets allow_paid_queries=True
    qc_paid = BigQueryZeroCostController(tmp_path / "bq_paid.sqlite3", allow_paid_queries=True)
    r5 = qc_paid.check_policy_and_reserve(
        project_id="p1", estimated_bytes=100, billing_state="sandbox", query_kind="q", idempotency_key="k5"
    )
    assert not r5.allowed and r5.reason == "paid_queries_forbidden_in_zero_cost"


def test_zero_cost_concurrency_idempotency_and_uncertain_accounting(tmp_path: Path):
    qc = BigQueryZeroCostController(
        tmp_path / "bq.sqlite3",
        monthly_free_limit_bytes=1_000_000,
        safety_margin_percent=10,  # effective limit = 900_000
        max_bytes_per_query=600_000,
    )
    barrier = threading.Barrier(3)
    results: dict[int, bool] = {}
    res_lock = threading.Lock()

    def worker(i: int) -> None:
        barrier.wait()
        res = qc.check_policy_and_reserve(
            project_id="proj-c",
            estimated_bytes=500_000,
            billing_state="sandbox",
            query_kind="import",
            idempotency_key=f"conc-{i}",
        )
        with res_lock:
            results[i] = res.allowed

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    # Only 1 of 3 parallel 500k reservations can fit inside 900k effective cap!
    assert list(results.values()).count(True) == 1
    assert list(results.values()).count(False) == 2

    # Idempotency: reusing the actual winning reserved key returns reused_existing=True
    winner_idx = next(k for k, v in results.items() if v)
    dup = qc.check_policy_and_reserve(
        project_id="proj-c",
        estimated_bytes=500_000,
        billing_state="sandbox",
        query_kind="import",
        idempotency_key=f"conc-{winner_idx}",
    )
    assert dup.allowed and dup.reused_existing

    # Uncertain accounting keeps bytes counted (never silently refunded)
    qc.mark_uncertain(dup, reason="network_drop", job_id="job-x")
    snap = qc.snapshot("proj-c")
    assert snap["reserved_bytes"] == 0
    assert snap["uncertain_bytes"] == 500_000
    assert snap["available_bytes"] == 400_000

    # Duplicate after uncertain is blocked
    dup_after = qc.check_policy_and_reserve(
        project_id="proj-c",
        estimated_bytes=100_000,
        billing_state="sandbox",
        query_kind="import",
        idempotency_key=f"conc-{winner_idx}",
    )
    assert not dup_after.allowed and "duplicate_idempotency_key:uncertain" == dup_after.reason


def test_import_paginated_reuse_preservation_and_invalid_rejection(tmp_path: Path):
    index_path = tmp_path / "cnpj-local.sqlite3"
    qc = BigQueryZeroCostController(tmp_path / "bq.sqlite3")
    query_calls = 0

    def handler(req: httpx.Request) -> httpx.Response:
        nonlocal query_calls
        if req.method == "GET" and "/queries/job-1" in str(req.url):
            return httpx.Response(
                200,
                json={
                    "schema": _make_bq_schema(),
                    "rows": [
                        _bq_row(CNPJ_CATALAO_2, "OTICA CENTRAL LTDA", "OTICA CENTRAL", "5205109", "GO", "80000"),
                        _bq_row(CNPJ_INVALID, "EMPRESA INVALIDA", "INVALIDA", "5205109", "GO", "1000"),
                    ],
                },
            )
        body = json.loads(req.content.decode())
        if "configuration" in body and body["configuration"].get("dryRun"):
            q = body["configuration"]["query"]["query"]
            if "INFORMATION_SCHEMA.PARTITIONS" in q:
                return httpx.Response(200, json={"statistics": {"totalBytesProcessed": "524288"}})
            return httpx.Response(200, json={"statistics": {"totalBytesProcessed": "150000000"}})
        if "INFORMATION_SCHEMA.PARTITIONS" in body["query"]:
            return httpx.Response(
                200,
                json={
                    "schema": {"fields": [{"name": "partition_id"}]},
                    "rows": [{"f": [{"v": "20260901"}]}],
                },
            )
        if body.get("dryRun"):
            return httpx.Response(200, json={"totalBytesProcessed": "150000000"})

        # Verify maximumBytesBilled is ALWAYS passed on data queries!
        assert "maximumBytesBilled" in body and int(body["maximumBytesBilled"]) > 0
        query_calls += 1
        ibge = next(p["parameterValue"]["value"] for p in body["queryParameters"] if p["name"] == "id_municipio")
        if ibge == "5205109":
            return httpx.Response(
                200,
                json={
                    "jobReference": {"jobId": "job-1"},
                    "totalBytesProcessed": "140000000",
                    "totalBytesBilled": "0",
                    "schema": _make_bq_schema(),
                    "rows": [_bq_row(CNPJ_CATALAO_1, "CLINICA CATALAO LTDA", "CLINICA CATALAO", "5205109", "GO", "100000")],
                    "pageToken": "page-2",
                },
            )
        return httpx.Response(
            200,
            json={
                "jobReference": {"jobId": "job-2"},
                "totalBytesProcessed": "120000000",
                "totalBytesBilled": "0",
                "schema": _make_bq_schema(),
                "rows": [_bq_row(CNPJ_GOIANIA_1, "PETRO GOIANIA SA", "PETRO GOIANIA", "5208707", "GO", "500000")],
            },
        )

    adapter = BigQueryCNPJAdapter(
        enabled=True,
        project_id="oros-data-test",
        quota_controller=qc,
        http_client=_make_transport(handler),
        token_provider=lambda: "fake-token",
        billing_checker=lambda _: "sandbox",
    )

    # 1. Import Catalão–GO (paginated, rejects invalid CNPJ row)
    res1 = adapter.import_region_to_local_index(
        index_path=index_path,
        uf="GO",
        municipality_ibge="5205109",
        municipality_name="Catalão",
    )
    assert res1["ok"] and res1["status"] == "imported"
    assert res1["records_imported"] == 2
    assert res1["rejected_rows"] == 1
    assert res1["processed_bytes"] == 140_000_000
    assert res1["billed_bytes"] == 0
    assert res1["llm_tokens_used"] == 0

    # 2. Reuse local index on second call (0 extra BQ queries!)
    res_reuse = adapter.import_region_to_local_index(
        index_path=index_path,
        uf="GO",
        municipality_ibge="5205109",
        municipality_name="Catalão",
    )
    assert res_reuse["ok"] and res_reuse["status"] == "reused_local"
    assert query_calls == 1

    # 3. Import Goiânia–GO preserves Catalão–GO records
    res2 = adapter.import_region_to_local_index(
        index_path=index_path,
        uf="GO",
        municipality_ibge="5208707",
        municipality_name="Goiânia",
    )
    assert res2["ok"] and res2["records_imported"] == 1
    health = LocalCNPJIndex.inspect_health(index_path)
    assert health["available"] and health["records_count"] == 3
    assert health["indexed_municipalities_count"] == 2

    # 4. Failed empty update preserves previous DB intact
    idx = LocalCNPJIndex.open_existing(index_path)
    with pytest.raises(ValueError, match="empty_or_invalid_region_batch"):
        idx.upsert_region_records(
            [CNPJRecord(cnpj=CNPJ_INVALID, razao_social="INVALID")],
            uf="GO",
            municipality_ibge="5205109",
            municipality_name="Catalão",
            competencia="2026-10-01",
        )
    assert LocalCNPJIndex.inspect_health(index_path)["records_count"] == 3
    assert idx.lookup_by_cnpj(CNPJ_CATALAO_1) is not None
    assert idx.lookup_by_cnpj(CNPJ_GOIANIA_1) is not None

    # 5. Reconciled quota stats reflect both jobs
    snap = qc.snapshot("oros-data-test")
    assert snap["consumed_bytes"] == 260_000_000
    assert snap["reserved_bytes"] == 0
    assert snap["billed_bytes"] == 0


def test_shared_receita_federal_provenance():
    ev = [
        FieldEvidence(source="bigquery_basedosdados", method="cnpj_registry", observed_value="100000"),
        FieldEvidence(source="brasilapi", method="cnpj_registry", observed_value="100000"),
    ]
    prov = summarize_evidence_provenance(ev)
    assert prov["providers_count"] == 2
    assert prov["independent_origins"] == ["receita_federal"]
    assert prov["independent_origins_count"] == 1
    assert prov["registry_consistency_confirmed"] is True
    assert prov["independent_corroboration"] is False


def test_research_controller_regional_feeder_once_per_region_and_fallback(tmp_path: Path):
    assert any(r.gap == "regional_cnpj_feeder" and r.primary_source == "bigquery_basedosdados" for r in GAP_SOURCE_MATRIX)

    feed_calls: list[tuple[str, str]] = []
    index_path = tmp_path / "cnpj-rc.sqlite3"
    idx = LocalCNPJIndex(db_path=index_path)

    def feeder(uf: str, city: str) -> dict:
        feed_calls.append((uf, city))
        idx.upsert_region_records(
            [
                CNPJRecord(
                    cnpj=CNPJ_CATALAO_1,
                    razao_social="CLINICA CATALAO LTDA",
                    nome_fantasia="Clínica Catalão",
                    cnae_principal="8630503",
                    situacao_cadastral="ATIVA",
                    capital_social=100000.0,
                    porte_cadastral="MICRO EMPRESA",
                    city="Catalão",
                    state="GO",
                    source="bigquery_basedosdados",
                )
            ],
            uf="GO",
            municipality_ibge="5205109",
            municipality_name="Catalão",
            competencia="2026-09-01",
        )
        return {"status": "imported", "records_imported": 1}

    rc = ResearchController(
        cnpj_service=CNPJIntelligenceService(local_index=idx, remote_provider=None),
        regional_feeder=feeder,
    )

    for eid in ("e1", "e2"):
        ent = ResolvedEntity(
            entity_id=eid,
            canonical_name="Clínica Catalão",
            members=[EntityCandidate(source="google_places", name="Clínica Catalão", city="Catalão", state="GO")],
        )
        res = rc.investigate(ent, auto_quick_scan=False)
        assert res.llm_tokens_used == 0
        assert res.economic.annual_revenue_status == "unknown"  # never derived from capital_social
        assert res.economic.share_capital_brl == 100000.0

    # Feeder ran AT MOST ONCE for (GO, Catalão), never per company
    assert feed_calls == [("GO", "Catalão")]

    # Graceful fallback when BigQuery feeder is blocked
    rc_blocked = ResearchController(
        cnpj_service=CNPJIntelligenceService(local_index=None, remote_provider=None),
        regional_feeder=lambda uf, city: {"status": "blocked", "reason": "auth_missing"},
    )
    ent_b = ResolvedEntity(
        entity_id="eb",
        canonical_name="Loja Sem Índice",
        members=[EntityCandidate(source="google_places", name="Loja Sem Índice", city="Uberlândia", state="MG")],
    )
    res_b = rc_blocked.investigate(ent_b, auto_quick_scan=False)
    assert any(t.gap == "regional_cnpj_feeder" and t.status == "blocked" for t in res_b.investigation_trace)
    assert res_b.llm_tokens_used == 0


def test_bigquery_api_endpoints_and_security(tmp_path: Path):
    client = Client(HTTP_HOST="127.0.0.1:8000", REMOTE_ADDR="127.0.0.1")

    r_status = client.get("/api/spector/bigquery/status")
    assert r_status.status_code == 200
    data = r_status.json()
    assert data["ok"] is True
    assert "quota" in data and "auth" in data and "index" in data
    assert "api_key" not in json.dumps(data).casefold()
    assert data["config"]["allow_paid_queries"] is False

    # Reject allow_paid_queries=True
    r_paid = client.post(
        "/api/spector/bigquery/config",
        data=json.dumps({"allow_paid_queries": True}),
        content_type="application/json",
    )
    assert r_paid.status_code == 400

    # Estimate fails closed without ADC/project
    with patch("backend.spector.views._bigquery_adapter") as mock_adapter:
        fake_ad = BigQueryCNPJAdapter(
            enabled=True,
            project_id="",
            quota_controller=BigQueryZeroCostController(tmp_path / "bq.sqlite3"),
        )
        mock_adapter.return_value = fake_ad
        r_est = client.post(
            "/api/spector/bigquery/estimate",
            data=json.dumps({"uf": "GO", "municipality_ibge": "5205109"}),
            content_type="application/json",
        )
        assert r_est.status_code == 409
        assert r_est.json()["ok"] is False

    # Google Places Zero-Cost licensing gate untouched
    r_gp = client.get("/api/spector/google-places/quota")
    assert r_gp.status_code == 200
    assert r_gp.json()["config"]["allow_paid_overage"] is False
    assert r_gp.json()["config"]["mode"] == "zero_cost"

    # Config payload exposes bigquery summary without breaking existing keys
    r_cfg = client.get("/api/spector/config")
    assert r_cfg.status_code == 200
    assert "bigquery" in r_cfg.json()["config"]
    assert "google_places" in r_cfg.json()["config"]
    assert "cnpj_local" in r_cfg.json()["config"]

    # WhatsApp endpoint preserved
    r_wa = client.get("/api/spector/whatsapp/status")
    assert r_wa.status_code == 200


def test_bigquery_import_error_marks_uncertain(tmp_path: Path):
    def failing_handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content.decode())
        if "configuration" in body and body["configuration"].get("dryRun"):
            q = body["configuration"]["query"]["query"]
            if "INFORMATION_SCHEMA.PARTITIONS" in q:
                return httpx.Response(200, json={"statistics": {"totalBytesProcessed": "524288"}})
            return httpx.Response(200, json={"statistics": {"totalBytesProcessed": "100000000"}})
        if "INFORMATION_SCHEMA.PARTITIONS" in body["query"]:
            return httpx.Response(
                200,
                json={"schema": {"fields": [{"name": "partition_id"}]}, "rows": [{"f": [{"v": "20260901"}]}]},
            )
        return httpx.Response(500, text="Backend error")

    qc = BigQueryZeroCostController(tmp_path / "bq.sqlite3")
    adapter = BigQueryCNPJAdapter(
        enabled=True,
        project_id="oros-data-err",
        quota_controller=qc,
        http_client=_make_transport(failing_handler),
        token_provider=lambda: "fake-token",
        billing_checker=lambda _: "sandbox",
    )
    with pytest.raises(BigQueryError):
        adapter.import_region_to_local_index(
            index_path=tmp_path / "cnpj-err.sqlite3",
            uf="GO",
            municipality_ibge="5205109",
            municipality_name="Catalão",
        )
    snap = qc.snapshot("oros-data-err")
    assert snap["reserved_bytes"] == 0
    assert snap["uncertain_bytes"] == 100_000_000


def test_ibge_municipality_resolver_exact_and_reverse(tmp_path: Path):
    from backend.spector.providers.ibge_municipality import (
        ibge_catalog_status,
        resolve_by_ibge_code,
        resolve_municipality_ibge,
    )

    cat_path = tmp_path / "ibge_fixture.json"
    cat_path.write_text(
        json.dumps(
            {
                "source": "IBGE API de Localidades",
                "fetched_at": "2026-12-21T00:00:00+00:00",
                "count": 2,
                "rows": [
                    ["5205109", "GO", "Catalão"],
                    ["5208707", "GO", "Goiânia"],
                ],
            }
        ),
        encoding="utf-8",
    )
    st = ibge_catalog_status(cat_path)
    assert st["available"] is True and st["count"] == 2

    m1 = resolve_municipality_ibge("Catalao", "go", catalog_path=cat_path)
    m2 = resolve_municipality_ibge("CATALÃO", "GO", catalog_path=cat_path)
    assert m1 is not None and m1.ibge_code == "5205109" and m1.canonical_name == "Catalão"
    assert m2 is not None and m2.ibge_code == "5205109"
    assert resolve_municipality_ibge("Catalão", "SP", catalog_path=cat_path) is None
    assert resolve_municipality_ibge("Cidade Inexistente", "GO", catalog_path=cat_path) is None

    rev = resolve_by_ibge_code("5208707", catalog_path=cat_path)
    assert rev is not None and rev.canonical_name == "Goiânia" and rev.uf == "GO"
    assert resolve_by_ibge_code("123", catalog_path=cat_path) is None


def test_standalone_module_imports_no_circular_error():
    import subprocess
    import sys

    for mod in (
        "backend.spector.providers.bigquery_cnpj",
        "backend.spector.providers.cnpj_local",
        "backend.spector.providers.brasilapi",
        "backend.spector.business.research_controller",
    ):
        proc = subprocess.run([sys.executable, "-c", f"import {mod}"], capture_output=True, text=True)
        assert proc.returncode == 0, f"Failed importing {mod}: {proc.stderr}"


def test_concurrent_upsert_preserves_both_municipalities(tmp_path: Path):
    index_path = tmp_path / "cnpj-conc.sqlite3"
    idx = LocalCNPJIndex(db_path=index_path)
    barrier = threading.Barrier(2)
    errors: list[Exception] = []

    def writer(cnpj: str, razao: str, ibge: str, city: str) -> None:
        try:
            barrier.wait()
            idx.upsert_region_records(
                [CNPJRecord(cnpj=cnpj, razao_social=razao, city=city, state="GO", situacao_cadastral="ATIVA")],
                uf="GO",
                municipality_ibge=ibge,
                municipality_name=city,
                competencia="2026-09-01",
            )
        except Exception as exc:
            errors.append(exc)

    t1 = threading.Thread(target=writer, args=(CNPJ_CATALAO_1, "CATALAO LTDA", "5205109", "Catalão"))
    t2 = threading.Thread(target=writer, args=(CNPJ_GOIANIA_1, "GOIANIA SA", "5208707", "Goiânia"))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    assert errors == []
    health = LocalCNPJIndex.inspect_health(index_path)
    assert health["available"] is True
    assert health["records_count"] == 2
    assert health["indexed_municipalities_count"] == 2
    assert idx.lookup_by_cnpj(CNPJ_CATALAO_1) is not None
    assert idx.lookup_by_cnpj(CNPJ_GOIANIA_1) is not None


def test_concurrent_duplicate_import_guard_blocks_second_job(tmp_path: Path):
    index_path = tmp_path / "cnpj-dup.sqlite3"
    entered = threading.Event()
    release = threading.Event()
    data_calls = 0

    def handler(req: httpx.Request) -> httpx.Response:
        nonlocal data_calls
        body = json.loads(req.content.decode())
        if "configuration" in body and body["configuration"].get("dryRun"):
            q = body["configuration"]["query"]["query"]
            if "INFORMATION_SCHEMA.PARTITIONS" in q:
                return httpx.Response(200, json={"statistics": {"totalBytesProcessed": "524288"}})
            return httpx.Response(200, json={"statistics": {"totalBytesProcessed": "100000000"}})
        if "INFORMATION_SCHEMA.PARTITIONS" in body["query"]:
            return httpx.Response(
                200,
                json={"schema": {"fields": [{"name": "partition_id"}]}, "rows": [{"f": [{"v": "20260901"}]}]},
            )
        data_calls += 1
        entered.set()
        release.wait(timeout=5)
        return httpx.Response(
            200,
            json={
                "jobComplete": True,
                "jobReference": {"jobId": "job-dup", "location": "US"},
                "totalBytesProcessed": "100000000",
                "totalBytesBilled": "0",
                "schema": _make_bq_schema(),
                "rows": [_bq_row(CNPJ_CATALAO_1, "CLINICA CATALAO LTDA", "CLINICA CATALAO", "5205109")],
            },
        )

    qc = BigQueryZeroCostController(tmp_path / "bq.sqlite3")
    adapter = BigQueryCNPJAdapter(
        enabled=True,
        project_id="oros-data-dup",
        quota_controller=qc,
        http_client=_make_transport(handler),
        token_provider=lambda: "fake-token",
        billing_checker=lambda _: "sandbox",
    )

    out: dict[str, dict] = {}

    def run_first():
        out["first"] = adapter.import_region_to_local_index(
            index_path=index_path, uf="GO", municipality_ibge="5205109", municipality_name="Catalão"
        )

    t1 = threading.Thread(target=run_first)
    t1.start()
    assert entered.wait(timeout=5)
    out["second"] = adapter.import_region_to_local_index(
        index_path=index_path, uf="GO", municipality_ibge="5205109", municipality_name="Catalão"
    )
    release.set()
    t1.join(timeout=5)

    assert out["first"]["ok"] is True
    assert out["second"]["ok"] is False
    assert out["second"]["reason"] == "concurrent_region_import_in_progress"
    assert data_calls == 1


def test_async_job_poll_location_header_meta_cap_and_official_stats(tmp_path: Path):
    seen_headers: list[str | None] = []
    meta_max_billed: list[str | None] = []
    poll_count = 0

    def handler(req: httpx.Request) -> httpx.Response:
        nonlocal poll_count
        seen_headers.append(req.headers.get("X-Goog-User-Project"))
        if req.method == "GET" and "/queries/job-async" in str(req.url):
            assert req.url.params.get("location") == "US"
            poll_count += 1
            if poll_count == 1:
                return httpx.Response(200, json={"jobComplete": False, "jobReference": {"jobId": "job-async", "location": "US"}})
            return httpx.Response(
                200,
                json={
                    "jobComplete": True,
                    "jobReference": {"jobId": "job-async", "location": "US"},
                    "schema": _make_bq_schema(),
                    "rows": [_bq_row(CNPJ_CATALAO_1, "CLINICA CATALAO LTDA", "CLINICA CATALAO", "5205109")],
                },
            )
        if req.method == "GET" and "/jobs/job-async" in str(req.url):
            assert req.url.params.get("location") == "US"
            return httpx.Response(
                200,
                json={"statistics": {"query": {"totalBytesProcessed": "123456789", "totalBytesBilled": "0", "cacheHit": False}}},
            )
        body = json.loads(req.content.decode())
        if "configuration" in body and body["configuration"].get("dryRun"):
            q = body["configuration"]["query"]
            if "INFORMATION_SCHEMA.PARTITIONS" in q["query"]:
                return httpx.Response(200, json={"statistics": {"totalBytesProcessed": "524288"}})
            return httpx.Response(200, json={"statistics": {"totalBytesProcessed": "120000000"}})
        if "INFORMATION_SCHEMA.PARTITIONS" in body["query"]:
            meta_max_billed.append(body.get("maximumBytesBilled"))
            return httpx.Response(
                200,
                json={
                    "jobComplete": True,
                    "schema": {"fields": [{"name": "partition_id"}]},
                    "rows": [{"f": [{"v": "20260901"}]}],
                },
            )
        return httpx.Response(
            200,
            json={"jobComplete": False, "jobReference": {"jobId": "job-async", "location": "US"}},
        )

    qc = BigQueryZeroCostController(tmp_path / "bq.sqlite3")
    adapter = BigQueryCNPJAdapter(
        enabled=True,
        project_id="oros-data-async",
        quota_controller=qc,
        http_client=_make_transport(handler),
        token_provider=lambda: "fake-token",
        billing_checker=lambda _: "sandbox",
    )
    res = adapter.import_region_to_local_index(
        index_path=tmp_path / "cnpj-async.sqlite3",
        uf="GO",
        municipality_ibge="5205109",
        municipality_name="Catalão",
    )
    assert res["ok"] is True
    assert res["job_id"] == "job-async"
    assert res["location"] == "US"
    assert res["processed_bytes"] == 123_456_789
    assert poll_count == 2
    assert meta_max_billed and int(meta_max_billed[0]) > 0
    assert all(h == "oros-data-async" for h in seen_headers)
    assert qc.snapshot("oros-data-async")["consumed_bytes"] == 123_456_789


def test_auto_prepare_region_attaches_fresh_local_index(tmp_path: Path):
    index_path = tmp_path / "cnpj-auto.sqlite3"
    feed_calls = 0

    def feeder(uf: str, city: str) -> dict:
        nonlocal feed_calls
        feed_calls += 1
        idx = LocalCNPJIndex(db_path=index_path)
        idx.upsert_region_records(
            [
                CNPJRecord(
                    cnpj=CNPJ_CATALAO_1,
                    razao_social="CLINICA AUTO LTDA",
                    nome_fantasia="Clínica Auto",
                    situacao_cadastral="ATIVA",
                    cnae_principal="8630503",
                    capital_social=90000.0,
                    porte_cadastral="MICRO EMPRESA",
                    city="Catalão",
                    state="GO",
                    source="bigquery_basedosdados",
                )
            ],
            uf="GO",
            municipality_ibge="5205109",
            municipality_name="Catalão",
            competencia="2026-09-01",
        )
        return {"status": "imported", "index_path": str(index_path), "records_imported": 1}

    rc = ResearchController(
        cnpj_service=CNPJIntelligenceService(local_index=None, remote_provider=None),
        regional_feeder=feeder,
    )
    ent = ResolvedEntity(
        entity_id="auto-1",
        canonical_name="Clínica Auto",
        members=[EntityCandidate(source="google_places", name="Clínica Auto", city="Catalão", state="GO")],
    )
    res = rc.investigate(ent, auto_quick_scan=False)
    assert feed_calls == 1
    assert res.economic.cnpj == CNPJ_CATALAO_1
    assert res.economic.share_capital_brl == 90000.0
    assert res.economic.annual_revenue_status == "unknown"
    assert res.llm_tokens_used == 0


def test_billing_check_omits_user_project_and_rls_yyyymm_probe_flow(tmp_path: Path):
    seen_billing_headers: list[dict] = []
    seen_bq_headers: list[dict] = []

    def handler(req: httpx.Request) -> httpx.Response:
        if "cloudbilling.googleapis.com" in str(req.url):
            seen_billing_headers.append(dict(req.headers))
            return httpx.Response(200, json={"projectId": "oros-data-rls", "billingEnabled": False})
        seen_bq_headers.append(dict(req.headers))
        if req.method == "GET" and "/tables/estabelecimentos$202609" in str(req.url):
            return httpx.Response(200, json={"numBytes": "16031412432", "numRows": "73366147"})
        if req.method == "GET" and "/tables/empresas$202609" in str(req.url):
            return httpx.Response(200, json={"numBytes": "5870501333", "numRows": "70081764"})
        body = json.loads(req.content.decode())
        if "configuration" in body and body["configuration"].get("dryRun"):
            q = body["configuration"]["query"]["query"]
            if "INFORMATION_SCHEMA.PARTITIONS" in q:
                return httpx.Response(200, json={"statistics": {"totalBytesProcessed": "0"}})
            return httpx.Response(
                200,
                json={"statistics": {"rowLevelSecurityStatistics": {"rowLevelSecurityApplied": True}}},
            )
        if "INFORMATION_SCHEMA.PARTITIONS" in body["query"]:
            return httpx.Response(
                200,
                json={
                    "jobComplete": True,
                    "schema": {"fields": [{"name": "partition_id"}]},
                    "rows": [{"f": [{"v": "202612"}]}, {"f": [{"v": "202609"}]}],
                },
            )
        if "SELECT DISTINCT CAST(data_referencia" in body["query"]:
            return httpx.Response(
                200,
                json={
                    "jobComplete": True,
                    "jobReference": {"jobId": "probe-1", "location": "US"},
                    "totalBytesProcessed": "10485760",
                    "totalBytesBilled": "10485760",
                    "schema": {"fields": [{"name": "data_referencia"}]},
                    "rows": [{"f": [{"v": "2026-09-01"}]}],
                },
            )
        raise AssertionError(f"Unexpected request: {req.url}")

    qc = BigQueryZeroCostController(tmp_path / "bq.sqlite3", max_bytes_per_query=10 * 1024**3)
    adapter = BigQueryCNPJAdapter(
        enabled=True,
        project_id="oros-data-rls",
        quota_controller=qc,
        http_client=_make_transport(handler),
        token_provider=lambda: "fake-token",
    )
    est = adapter.estimate_regional_import("GO", "5205109")
    assert est["ok"] is True
    assert est["billing_state"] == "sandbox"
    assert est["competencia"] == "2026-09-01"
    assert est["rls_applied"] is True
    assert est["estimate_method"] == "rls_bounded_by_maximum_bytes_billed"
    assert est["estimated_bytes"] == 10 * 1024**3
    assert est["competencia_lag_note"] == "newest_restricted_bd_pro:2026-12-01->using_free:2026-09-01"
    assert seen_billing_headers and "x-goog-user-project" not in {k.lower() for k in seen_billing_headers[0]}
    assert seen_bq_headers and all(
        {k.lower(): v for k, v in h.items()}.get("x-goog-user-project") == "oros-data-rls"
        for h in seen_bq_headers
    )
    assert qc.snapshot("oros-data-rls")["consumed_bytes"] == 10_485_760


def test_missing_dry_run_bytes_without_rls_stays_fail_closed(tmp_path: Path):
    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content.decode())
        if "configuration" in body and body["configuration"].get("dryRun"):
            return httpx.Response(200, json={"statistics": {"query": {"statementType": "SELECT"}}})
        raise AssertionError("Must not dispatch query when dryRun omits bytes without RLS")

    qc = BigQueryZeroCostController(tmp_path / "bq.sqlite3")
    adapter = BigQueryCNPJAdapter(
        enabled=True,
        project_id="oros-data-fail",
        quota_controller=qc,
        http_client=_make_transport(handler),
        token_provider=lambda: "fake-token",
        billing_checker=lambda _: "sandbox",
    )
    est = adapter.estimate_regional_import("GO", "5205109", competencia="2026-09-01")
    assert est["ok"] is False
    assert est["blocked_reason"] == "dry_run_estimate_missing"

