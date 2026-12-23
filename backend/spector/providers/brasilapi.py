"""Remote public CNPJ providers (BrasilAPI, Minha Receita, CNPJa, ReceitaWS) with LGPD minimization."""

from __future__ import annotations

from typing import Any

import httpx
from pydantic import Field

from backend.contracts.common import BaseContract
from backend.spector.business.normalization import format_cnpj, is_valid_cnpj, normalize_cnpj, normalize_uf
from backend.spector.security import validate_public_url


class CNPJRecord(BaseContract):
    """Normalized corporate registration record without unnecessary personal PII."""

    cnpj: str
    razao_social: str
    nome_fantasia: str | None = None
    cnae_principal: str | None = None
    cnae_principal_descricao: str | None = None
    cnaes_secundarios: list[str] = Field(default_factory=list)
    data_abertura: str | None = None
    situacao_cadastral: str | None = None
    is_active: bool = True
    natureza_juridica: str | None = None
    quadro_societario: list[dict[str, str]] = Field(default_factory=list)
    capital_social: float | None = None
    porte_cadastral: str | None = None
    opcao_simples: bool | None = None
    opcao_mei: bool | None = None
    address: str | None = None
    city: str | None = None
    state: str | None = None
    phone: str | None = None
    email: str | None = None
    source: str = "brasilapi"
    source_url: str | None = None
    dataset_version: str | None = None


def _sanitize_partners(raw_qsa: list[Any]) -> list[dict[str, str]]:
    """Keep only partner name and corporate role; drop CPF/birth/personal PII per LGPD."""
    partners: list[dict[str, str]] = []
    for item in raw_qsa or []:
        if not isinstance(item, dict):
            continue
        name = str(
            item.get("nome_socio")
            or item.get("nome")
            or ((item.get("person") or {}).get("name") if isinstance(item.get("person"), dict) else "")
            or ""
        ).strip()
        if not name:
            continue
        role = str(
            item.get("qualificacao_socio")
            or item.get("qual")
            or ((item.get("role") or {}).get("text") if isinstance(item.get("role"), dict) else "")
            or "Sócio"
        ).strip()
        partners.append({"name": name, "role": role})
    return partners


def _is_active_status(status: str | None) -> bool:
    clean = (status or "").strip().upper()
    if not clean:
        return True
    return clean == "ATIVA" or clean.startswith("02")


class BrasilAPICNPJProvider:
    """Lookup CNPJ metadata via BrasilAPI with Minha Receita, CNPJa, and ReceitaWS fallback."""

    def __init__(
        self,
        *,
        http_client: httpx.Client | None = None,
        timeout: float = 8.0,
    ) -> None:
        self.http_client = http_client
        self.timeout = timeout

    def lookup(self, raw_cnpj: str) -> CNPJRecord | None:
        cnpj14 = normalize_cnpj(raw_cnpj)
        if not cnpj14 or not is_valid_cnpj(cnpj14):
            return None

        endpoints = (
            ("brasilapi", validate_public_url(f"https://brasilapi.com.br/api/cnpj/v1/{cnpj14}")),
            ("minha_receita", validate_public_url(f"https://minhareceita.org/{cnpj14}")),
            ("cnpja", validate_public_url(f"https://open.cnpja.com/office/{cnpj14}")),
            ("receitaws", validate_public_url(f"https://receitaws.com.br/v1/cnpj/{cnpj14}")),
        )
        own_client = self.http_client is None
        client = self.http_client or httpx.Client(
            timeout=self.timeout, headers={"User-Agent": "OROS-Spector/1.0"}
        )
        try:
            for source_name, url in endpoints:
                try:
                    resp = client.get(url)
                    if resp.status_code != 200:
                        continue
                    data = resp.json()
                    if not isinstance(data, dict):
                        continue
                    if source_name == "receitaws" and data.get("status") == "ERROR":
                        continue
                    return self._normalize(source_name, url, cnpj14, data)
                except Exception:
                    continue
        finally:
            if own_client:
                client.close()
        return None

    @staticmethod
    def _normalize(source: str, url: str, cnpj14: str, data: dict[str, Any]) -> CNPJRecord:
        if source in ("brasilapi", "minha_receita"):
            sec = [
                str(c.get("codigo") or "").strip()
                for c in (data.get("cnaes_secundarios") or [])
                if isinstance(c, dict) and c.get("codigo")
            ]
            situacao = str(data.get("descricao_situacao_cadastral") or "").strip() or None
            addr = ", ".join(
                p for p in (
                    f"{data.get('logradouro', '')} {data.get('numero', '')}".strip(),
                    str(data.get("bairro") or "").strip(),
                ) if p
            ) or None
            cap_raw = data.get("capital_social")
            capital = float(cap_raw) if cap_raw not in (None, "") else None
            return CNPJRecord(
                cnpj=format_cnpj(cnpj14),
                razao_social=str(data.get("razao_social") or "").strip() or format_cnpj(cnpj14),
                nome_fantasia=str(data.get("nome_fantasia") or "").strip() or None,
                cnae_principal=str(data.get("cnae_fiscal") or "").strip() or None,
                cnae_principal_descricao=str(data.get("cnae_fiscal_descricao") or "").strip() or None,
                cnaes_secundarios=sec,
                data_abertura=str(data.get("data_inicio_atividade") or "").strip() or None,
                situacao_cadastral=situacao,
                is_active=_is_active_status(situacao),
                natureza_juridica=str(data.get("natureza_juridica") or "").strip() or None,
                quadro_societario=_sanitize_partners(data.get("qsa") or []),
                capital_social=capital,
                porte_cadastral=str(data.get("porte") or "").strip() or None,
                opcao_simples=data.get("opcao_pelo_simples") if data.get("opcao_pelo_simples") is not None else None,
                opcao_mei=data.get("opcao_pelo_mei") if data.get("opcao_pelo_mei") is not None else None,
                address=addr,
                city=str(data.get("municipio") or "").strip() or None,
                state=normalize_uf(data.get("uf")) or None,
                phone=str(data.get("ddd_telefone_1") or "").strip() or None,
                email=str(data.get("email") or "").strip() or None,
                source=source,
                source_url=url,
            )

        if source == "cnpja":
            comp = data.get("company") if isinstance(data.get("company"), dict) else {}
            nat = comp.get("nature") if isinstance(comp.get("nature"), dict) else {}
            size = comp.get("size") if isinstance(comp.get("size"), dict) else {}
            simples = comp.get("simples") if isinstance(comp.get("simples"), dict) else {}
            simei = comp.get("simei") if isinstance(comp.get("simei"), dict) else {}
            main_act = data.get("mainActivity") if isinstance(data.get("mainActivity"), dict) else {}
            st = data.get("status") if isinstance(data.get("status"), dict) else {}
            addr_obj = data.get("address") if isinstance(data.get("address"), dict) else {}
            situacao = str(st.get("text") or "").strip() or None
            phones = data.get("phones") or []
            emails = data.get("emails") or []
            return CNPJRecord(
                cnpj=format_cnpj(cnpj14),
                razao_social=str(comp.get("name") or data.get("name") or format_cnpj(cnpj14)).strip(),
                nome_fantasia=str(data.get("alias") or "").strip() or None,
                cnae_principal=str(main_act.get("id") or "").strip() or None,
                cnae_principal_descricao=str(main_act.get("text") or "").strip() or None,
                cnaes_secundarios=[
                    str(s.get("id") or "").strip()
                    for s in (data.get("sideActivities") or [])
                    if isinstance(s, dict) and s.get("id")
                ],
                data_abertura=str(data.get("founded") or "").strip() or None,
                situacao_cadastral=situacao,
                is_active=_is_active_status(situacao),
                natureza_juridica=str(nat.get("text") or "").strip() or None,
                quadro_societario=_sanitize_partners(comp.get("members") or []),
                capital_social=float(comp["equity"]) if comp.get("equity") not in (None, "") else None,
                porte_cadastral=str(size.get("acronym") or size.get("text") or "").strip() or None,
                opcao_simples=simples.get("optant"),
                opcao_mei=simei.get("optant"),
                address=", ".join(
                    p for p in (
                        f"{addr_obj.get('street', '')} {addr_obj.get('number', '')}".strip(),
                        str(addr_obj.get("district") or "").strip(),
                    ) if p
                ) or None,
                city=str(addr_obj.get("city") or "").strip() or None,
                state=normalize_uf(addr_obj.get("state")) or None,
                phone=(
                    f"{phones[0].get('area', '')}{phones[0].get('number', '')}".strip()
                    if phones and isinstance(phones[0], dict) else None
                ),
                email=(
                    str(emails[0].get("address") or "").strip()
                    if emails and isinstance(emails[0], dict) else None
                ),
                source="cnpja",
                source_url=url,
            )

        # receitaws
        ativ = data.get("atividade_principal") or []
        sec_ativ = data.get("atividades_secundarias") or []
        situacao = str(data.get("situacao") or "").strip() or None
        raw_cap = str(data.get("capital_social") or "").replace(",", ".").strip()
        try:
            cap = float(raw_cap) if raw_cap else None
        except ValueError:
            cap = None
        simples = data.get("simples") if isinstance(data.get("simples"), dict) else {}
        simei = data.get("simei") if isinstance(data.get("simei"), dict) else {}
        return CNPJRecord(
            cnpj=format_cnpj(cnpj14),
            razao_social=str(data.get("nome") or format_cnpj(cnpj14)).strip(),
            nome_fantasia=str(data.get("fantasia") or "").strip() or None,
            cnae_principal=str(ativ[0].get("code") or "").strip() if ativ and isinstance(ativ[0], dict) else None,
            cnae_principal_descricao=str(ativ[0].get("text") or "").strip() if ativ and isinstance(ativ[0], dict) else None,
            cnaes_secundarios=[
                str(a.get("code") or "").strip()
                for a in sec_ativ
                if isinstance(a, dict) and a.get("code")
            ],
            data_abertura=str(data.get("abertura") or "").strip() or None,
            situacao_cadastral=situacao,
            is_active=_is_active_status(situacao),
            natureza_juridica=str(data.get("natureza_juridica") or "").strip() or None,
            quadro_societario=_sanitize_partners(data.get("qsa") or []),
            capital_social=cap,
            porte_cadastral=str(data.get("porte") or "").strip() or None,
            opcao_simples=simples.get("optant"),
            opcao_mei=simei.get("optant"),
            address=", ".join(
                p for p in (
                    f"{data.get('logradouro', '')} {data.get('numero', '')}".strip(),
                    str(data.get("bairro") or "").strip(),
                ) if p
            ) or None,
            city=str(data.get("municipio") or "").strip() or None,
            state=normalize_uf(data.get("uf")) or None,
            phone=str(data.get("telefone") or "").strip() or None,
            email=str(data.get("email") or "").strip() or None,
            source="receitaws",
            source_url=url,
        )
