"""Tests for SPECTOR-BI-06 local DuckDB/SQLite CNPJ intelligence and BrasilAPI."""

from __future__ import annotations

from pathlib import Path

import httpx

from backend.spector.business.entity_resolution import EntityCandidate
from backend.spector.business.schemas import FieldStatus
from backend.spector.providers.brasilapi import BrasilAPICNPJProvider, CNPJRecord
from backend.spector.providers.cnpj_local import CNPJIntelligenceService, LocalCNPJIndex


def test_local_cnpj_discovery_without_user_cnpj_and_no_inferred_financials(tmp_path: Path) -> None:
    index = LocalCNPJIndex(db_path=tmp_path / "cnpj.sqlite3", dataset_version="2026-12", uf_scope="GO")
    count = index.build_from_records(
        [
            CNPJRecord(
                cnpj="11.222.333/0001-81",
                razao_social="LETICIA RUFINO ARQUITETURA E DESIGN LTDA",
                nome_fantasia="Letícia Rufino Arquitetura Design",
                cnae_principal="7111100",
                cnae_principal_descricao="Serviços de arquitetura",
                data_abertura="2020-02-10",
                situacao_cadastral="ATIVA",
                natureza_juridica="Sociedade Empresária Limitada",
                quadro_societario=[{"name": "LETICIA RUFINO", "role": "Sócio-Administrador"}],
                capital_social=50000.0,
                porte_cadastral="ME",
                opcao_simples=True,
                opcao_mei=False,
                address="Rua Rosemar Paranhos, 24",
                city="Catalão",
                state="GO",
            )
        ]
    )
    assert count == 1
    assert index.metadata()["dataset_version"] == "2026-12"

    service = CNPJIntelligenceService(local_index=index)
    cand = EntityCandidate(
        id="c1",
        source="openstreetmap",
        name="Letícia Rufino Interior Design",
        address="Rua Rosemar Paranhos, 24",
        city="Catalão",
        state="GO",
    )
    res = service.discover_and_verify(cand)
    assert res.matched is True
    assert res.ambiguous is False
    assert res.llm_tokens_used == 0
    assert res.record is not None
    assert res.record.cnpj == "11.222.333/0001-81"
    assert res.field_attributes["cnpj"].status == FieldStatus.VERIFIED
    # Capital social is NOT revenue; porte is NOT employee count
    assert "revenue" not in res.field_attributes
    assert "employee_count" not in res.field_attributes


def test_ambiguous_cnpj_never_auto_associated_and_closed_company_flagged(tmp_path: Path) -> None:
    index = LocalCNPJIndex(db_path=tmp_path / "amb.sqlite3", dataset_version="2026-12", uf_scope="GO")
    index.build_from_records(
        [
            CNPJRecord(
                cnpj="11.222.333/0001-81",
                razao_social="ALFA ARQUITETURA LTDA",
                nome_fantasia="Alfa Arquitetura",
                situacao_cadastral="ATIVA",
                city="Catalão",
                state="GO",
            ),
            CNPJRecord(
                cnpj="19.131.243/0001-97",
                razao_social="ALFA ARQUITETURA E URBANISMO LTDA",
                nome_fantasia="Alfa Arquitetura",
                situacao_cadastral="BAIXADA",
                city="Catalão",
                state="GO",
            ),
        ]
    )
    service = CNPJIntelligenceService(local_index=index)
    amb_cand = EntityCandidate(
        id="amb",
        source="openstreetmap",
        name="Alfa Arquitetura",
        city="Catalão",
        state="GO",
    )
    amb_res = service.discover_and_verify(amb_cand)
    assert amb_res.matched is False
    assert amb_res.ambiguous is True
    assert amb_res.field_attributes["cnpj"].status == FieldStatus.CONFLICTING

    # Explicit closed CNPJ lookup flags is_active=False and situacao_cadastral=BAIXADA
    closed_res = service.discover_and_verify(
        amb_cand.model_copy(update={"cnpj": "19.131.243/0001-97"})
    )
    assert closed_res.matched is True
    assert closed_res.record is not None
    assert closed_res.record.is_active is False
    assert closed_res.field_attributes["registration_status"].value == "BAIXADA"


def test_brasilapi_provider_strips_personal_cpf_and_falls_back_to_minha_receita() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "brasilapi.com.br" in url:
            return httpx.Response(503)
        if "minhareceita.org" in url:
            return httpx.Response(
                200,
                json={
                    "razao_social": "CLINICA EXEMPLO LTDA",
                    "nome_fantasia": "Clínica Exemplo",
                    "cnae_fiscal": "8630504",
                    "descricao_situacao_cadastral": "ATIVA",
                    "municipio": "CATALAO",
                    "uf": "GO",
                    "qsa": [
                        {
                            "nome_socio": "JOAO DA SILVA",
                            "qualificacao_socio": "Sócio-Administrador",
                            "cnpj_cpf_do_socio": "123.456.789-00",
                        }
                    ],
                },
            )
        return httpx.Response(404)

    provider = BrasilAPICNPJProvider(http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    rec = provider.lookup("11.222.333/0001-81")
    assert rec is not None
    assert rec.source == "minha_receita"
    assert rec.quadro_societario == [{"name": "JOAO DA SILVA", "role": "Sócio-Administrador"}]
