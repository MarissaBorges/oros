"""Minimal streaming importer for official Receita Federal Open Data CNPJ CSV/ZIP files.

Builds or updates LocalCNPJIndex via atomic writes so any failure preserves
the previous valid index intact. Supports both local files and streaming
capital-only downloads from Receita Federal Dados Abertos.
"""

from __future__ import annotations

import csv
import io
import os
import re
import sqlite3
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any, Callable, Iterator
from urllib.parse import urljoin

import httpx

from backend.contracts.common import utc_now
from backend.spector.business.normalization import (
    format_cnpj,
    is_valid_cnpj,
    normalize_text,
    normalize_uf,
)

from .brasilapi import CNPJRecord
from .cnpj_local import LocalCNPJIndex

_SITUACAO_MAP: dict[str, str] = {
    "01": "NULA",
    "02": "ATIVA",
    "03": "SUSPENSA",
    "04": "INAPTA",
    "08": "BAIXADA",
}

_PORTE_MAP: dict[str, str] = {
    "00": "NAO INFORMADO",
    "01": "ME",
    "03": "EPP",
    "05": "DEMAIS",
}

RFB_OPEN_DATA_BASE_URL = "https://arquivos.receitafederal.gov.br/public.php/webdav/"
RFB_WEBDAV_SHARE_TOKEN = os.getenv("OROS_RFB_WEBDAV_TOKEN", "YggdBLfdninEJX9")

BRAZILIAN_CAPITALS: tuple[tuple[str, str, str], ...] = (
    ("AC", "Rio Branco", "1200401"),
    ("AL", "Maceió", "2704302"),
    ("AP", "Macapá", "1600303"),
    ("AM", "Manaus", "1302603"),
    ("BA", "Salvador", "2927408"),
    ("CE", "Fortaleza", "2304400"),
    ("DF", "Brasília", "5300108"),
    ("ES", "Vitória", "3205309"),
    ("GO", "Goiânia", "5208707"),
    ("MA", "São Luís", "2111300"),
    ("MT", "Cuiabá", "5103403"),
    ("MS", "Campo Grande", "5002704"),
    ("MG", "Belo Horizonte", "3106200"),
    ("PA", "Belém", "1501402"),
    ("PB", "João Pessoa", "2507507"),
    ("PR", "Curitiba", "4106902"),
    ("PE", "Recife", "2611606"),
    ("PI", "Teresina", "2211001"),
    ("RJ", "Rio de Janeiro", "3304557"),
    ("RN", "Natal", "2408102"),
    ("RS", "Porto Alegre", "4314902"),
    ("RO", "Porto Velho", "1100205"),
    ("RR", "Boa Vista", "1400100"),
    ("SC", "Florianópolis", "4205407"),
    ("SP", "São Paulo", "3550308"),
    ("SE", "Aracaju", "2800308"),
    ("TO", "Palmas", "1721000"),
)


def _parse_rfb_date(raw: str | None) -> str | None:
    digits = re.sub(r"\D", "", str(raw or ""))
    if len(digits) == 8 and digits != "00000000":
        return f"{digits[:4]}-{digits[4:6]}-{digits[6:8]}"
    return None


def _parse_br_capital(raw: str | None) -> float | None:
    text = str(raw or "").strip()
    if not text:
        return None
    normalized = text.replace(".", "").replace(",", ".")
    try:
        return float(normalized)
    except ValueError:
        return None


def _iter_rfb_rows(path: Path) -> Iterator[list[str]]:
    if not path.exists():
        raise FileNotFoundError(f"Arquivo da Receita Federal não encontrado: {path}")
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path, "r") as zf:
            members = [n for n in zf.namelist() if not n.endswith("/")]
            if not members:
                return
            for member in members:
                with zf.open(member, "r") as raw_fh:
                    wrapper = io.TextIOWrapper(raw_fh, encoding="latin-1", errors="replace", newline="")
                    reader = csv.reader(wrapper, delimiter=";", quotechar='"')
                    for row in reader:
                        if row:
                            yield row
        return
    with path.open("r", encoding="latin-1", errors="replace", newline="") as fh:
        reader = csv.reader(fh, delimiter=";", quotechar='"')
        for row in reader:
            if row:
                yield row


def _load_municipios(path: Path) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for row in _iter_rfb_rows(path):
        if len(row) < 2:
            continue
        code = row[0].strip().zfill(4)
        name = row[1].strip()
        if code and name:
            mapping[code] = name
    if not mapping:
        raise ValueError(f"Tabela oficial de municípios vazia ou inválida: {path}")
    return mapping


def import_receita_open_data(
    *,
    municipios_path: Path,
    estabelecimentos_paths: list[Path],
    empresas_paths: list[Path],
    output_db_path: Path,
    uf: str | None = None,
    municipality: str | None = None,
    competencia: str = "",
    origin: str = "receita_federal_dados_abertos",
    active_only: bool = False,
) -> dict[str, Any]:
    """Stream official RFB Open Data files into a verified LocalCNPJIndex with atomic swap."""
    output_db_path = Path(output_db_path)
    target_uf = normalize_uf(uf) if uf else ""
    target_mun_norm = normalize_text(municipality) if municipality else ""

    rfb_municipios = _load_municipios(Path(municipios_path))
    allowed_mun_codes: set[str] | None = None
    if target_mun_norm:
        allowed_mun_codes = {
            code for code, name in rfb_municipios.items() if normalize_text(name) == target_mun_norm
        }
        if not allowed_mun_codes:
            raise ValueError(
                f"Município '{municipality}' não encontrado na tabela oficial da Receita Federal."
            )

    estabs_by_basico: dict[str, list[dict[str, Any]]] = {}
    for est_path in estabelecimentos_paths:
        for row in _iter_rfb_rows(Path(est_path)):
            if len(row) < 21:
                continue
            row_uf = normalize_uf(row[19])
            row_mun_code = row[20].strip().zfill(4)
            if target_uf and row_uf != target_uf:
                continue
            if allowed_mun_codes is not None and row_mun_code not in allowed_mun_codes:
                continue
            sit_code = row[5].strip().zfill(2)
            if active_only and sit_code != "02":
                continue
            basico = row[0].strip().zfill(8)
            ordem = row[1].strip().zfill(4)
            dv = row[2].strip().zfill(2)
            cnpj14 = f"{basico}{ordem}{dv}"
            if not is_valid_cnpj(cnpj14):
                continue
            street_type = row[13].strip()
            street = row[14].strip()
            number = row[15].strip()
            district = row[17].strip() if len(row) > 17 else ""
            street_full = " ".join(p for p in (street_type, street) if p).strip()
            addr = ", ".join(
                p for p in (f"{street_full} {number}".strip(), district) if p
            ) or None
            estabs_by_basico.setdefault(basico, []).append(
                {
                    "cnpj14": cnpj14,
                    "nome_fantasia": row[4].strip() or None,
                    "situacao_cadastral": _SITUACAO_MAP.get(sit_code, sit_code or None),
                    "data_abertura": _parse_rfb_date(row[10]),
                    "cnae_principal": row[11].strip() or None,
                    "address": addr,
                    "city": rfb_municipios.get(row_mun_code) or None,
                    "state": row_uf or None,
                }
            )

    if not estabs_by_basico:
        raise ValueError(
            f"Nenhum estabelecimento encontrado para UF='{target_uf or '*'}' município='{municipality or '*'}'."
        )

    empresas_by_basico: dict[str, dict[str, Any]] = {}
    for emp_path in empresas_paths:
        for row in _iter_rfb_rows(Path(emp_path)):
            if len(row) < 6:
                continue
            basico = row[0].strip().zfill(8)
            if basico not in estabs_by_basico:
                continue
            empresas_by_basico[basico] = {
                "razao_social": row[1].strip() or basico,
                "natureza_juridica": row[2].strip() or None,
                "capital_social": _parse_br_capital(row[4]),
                "porte_cadastral": _PORTE_MAP.get(row[5].strip().zfill(2), row[5].strip() or None),
            }

    version = competencia or utc_now().strftime("%Y-%m")
    records: list[CNPJRecord] = []
    for basico, est_list in estabs_by_basico.items():
        emp = empresas_by_basico.get(basico) or {}
        razao = emp.get("razao_social") or ""
        if not razao:
            continue
        for est in est_list:
            records.append(
                CNPJRecord(
                    cnpj=format_cnpj(est["cnpj14"]),
                    razao_social=razao,
                    nome_fantasia=est["nome_fantasia"],
                    cnae_principal=est["cnae_principal"],
                    data_abertura=est["data_abertura"],
                    situacao_cadastral=est["situacao_cadastral"],
                    natureza_juridica=emp.get("natureza_juridica"),
                    capital_social=emp.get("capital_social"),
                    porte_cadastral=emp.get("porte_cadastral"),
                    address=est["address"],
                    city=est["city"],
                    state=est["state"],
                    source="cnpj_local",
                    dataset_version=version,
                )
            )

    if not records:
        raise ValueError("Nenhum registro completo após cruzar estabelecimentos e empresas pelo CNPJ básico.")

    output_db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_db_path.with_name(f"{output_db_path.name}.tmp.{os.getpid()}")
    if tmp_path.exists():
        tmp_path.unlink()

    try:
        idx = LocalCNPJIndex(
            db_path=tmp_path,
            dataset_version=version,
            uf_scope=target_uf or "BR",
            create_if_missing=True,
        )
        inserted = idx.build_from_records(records, dataset_version=version)
        with sqlite3.connect(str(tmp_path)) as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO cnpj_index_meta (key, value) VALUES (?, ?)",
                [
                    ("origin", origin),
                    ("competencia", version),
                    ("municipality_scope", municipality or "*"),
                ],
            )
            conn.commit()
        health = LocalCNPJIndex.inspect_health(tmp_path)
        if not health["available"] or inserted <= 0:
            raise ValueError(f"Índice gerado falhou na validação de integridade: {health}")
        os.replace(tmp_path, output_db_path)
        final_health = LocalCNPJIndex.inspect_health(output_db_path)
        return {
            "ok": True,
            "inserted": inserted,
            "output_path": str(output_db_path),
            "competencia": version,
            "uf": target_uf or "*",
            "municipality": municipality or "*",
            "health": final_health,
        }
    except Exception:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise


def _extract_webdav_or_html_hrefs(body: str) -> list[str]:
    text = (body or "").strip()
    if "<" in text and ("multistatus" in text.lower() or ":href" in text.lower() or "<href>" in text.lower()):
        try:
            root = ET.fromstring(text)
            hrefs: list[str] = []
            for elem in root.iter():
                if elem.tag.lower().endswith("href") and elem.text:
                    hrefs.append(elem.text.strip())
            if hrefs:
                return hrefs
        except ET.ParseError:
            pass
    return re.findall(r'href=["\']?([^"\'>\s]+)["\']?', text, flags=re.IGNORECASE)


def discover_latest_rfb_release(
    *,
    base_url: str = RFB_OPEN_DATA_BASE_URL,
    share_token: str = RFB_WEBDAV_SHARE_TOKEN,
    competencia: str | None = None,
    timeout: float = 20.0,
    http_get: Callable[[str], str] | None = None,
) -> tuple[str, dict[str, list[str]]]:
    """Discover the latest YYYY-MM folder and ZIP URLs on Receita Federal Nextcloud WebDAV."""
    def _default_propfind(url: str) -> str:
        with httpx.Client(timeout=timeout, follow_redirects=True, auth=(share_token, "")) as client:
            resp = client.request("PROPFIND", url, headers={"Depth": "1"})
            if resp.status_code not in (200, 207):
                resp.raise_for_status()
            return resp.text

    getter = http_get or _default_propfind
    clean_base = base_url if base_url.endswith("/") else f"{base_url}/"
    target_comp = (competencia or "").strip()
    if not target_comp:
        root_body = getter(clean_base)
        comps: set[str] = set()
        for href in _extract_webdav_or_html_hrefs(root_body):
            m = re.search(r"(?:^|/)(\d{4}-\d{2})/?$", href.strip())
            if m:
                comps.add(m.group(1))
        if not comps:
            raise ValueError(f"Nenhuma competência YYYY-MM encontrada em {clean_base}")
        target_comp = sorted(comps)[-1]

    comp_url = urljoin(clean_base, f"{target_comp}/")
    dir_body = getter(comp_url)
    hrefs = [h for h in _extract_webdav_or_html_hrefs(dir_body) if h.lower().endswith(".zip")]
    municipios: list[str] = []
    empresas: list[str] = []
    estabelecimentos: list[str] = []
    for href in hrefs:
        fname = href.rstrip("/").rsplit("/", 1)[-1]
        full = urljoin(comp_url, href)
        low = fname.lower()
        if low.startswith("municipios"):
            municipios.append(full)
        elif low.startswith("empresas"):
            empresas.append(full)
        elif low.startswith("estabelecimentos"):
            estabelecimentos.append(full)

    if not municipios or not empresas or not estabelecimentos:
        raise ValueError(
            f"Arquivos obrigatórios (Municipios/Empresas/Estabelecimentos) ausentes em {comp_url}"
        )
    return target_comp, {
        "municipios": sorted(set(municipios)),
        "empresas": sorted(set(empresas)),
        "estabelecimentos": sorted(set(estabelecimentos)),
    }


def _default_download_file(
    url: str,
    dest: Path,
    timeout: float = 300.0,
    share_token: str = RFB_WEBDAV_SHARE_TOKEN,
) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    auth = (share_token, "") if "/public.php/webdav" in url else None
    with httpx.Client(timeout=timeout, follow_redirects=True, auth=auth) as client:
        with client.stream("GET", url) as resp:
            resp.raise_for_status()
            with dest.open("wb") as fh:
                for chunk in resp.iter_bytes(chunk_size=1024 * 1024):
                    if chunk:
                        fh.write(chunk)
    return dest


def download_and_import_rfb_capitals(
    *,
    output_db_path: Path,
    base_url: str = RFB_OPEN_DATA_BASE_URL,
    competencia: str | None = None,
    ufs: list[str] | None = None,
    active_only: bool = True,
    http_get: Callable[[str], str] | None = None,
    download_fn: Callable[[str, Path], Path] | None = None,
    on_progress: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Download RFB Open Data ZIPs streamingly, filter ONLY Brazilian capitals, and upsert into LocalCNPJIndex."""
    output_db_path = Path(output_db_path)
    emit = on_progress or (lambda _evt: None)
    dl = download_fn or _default_download_file
    allowed_ufs = {normalize_uf(u) for u in (ufs or []) if normalize_uf(u)}
    selected_capitals = [
        (uf, name, ibge)
        for uf, name, ibge in BRAZILIAN_CAPITALS
        if not allowed_ufs or uf in allowed_ufs
    ]
    if not selected_capitals:
        raise ValueError("Nenhuma capital selecionada para importação.")

    emit({"stage": "discovering_release", "records_imported": 0})
    comp, urls = discover_latest_rfb_release(
        base_url=base_url, competencia=competencia, http_get=http_get
    )

    with tempfile.TemporaryDirectory(prefix="oros_rfb_capitals_") as tmp_dir_str:
        work_dir = Path(tmp_dir_str)
        emit({"stage": "downloading_municipios", "competencia": comp})
        mun_zip = dl(urls["municipios"][0], work_dir / "Municipios.zip")
        rfb_municipios = _load_municipios(mun_zip)
        try:
            mun_zip.unlink()
        except OSError:
            pass

        name_to_cap: dict[str, tuple[str, str, str]] = {
            normalize_text(name): (uf, ibge, name) for uf, name, ibge in selected_capitals
        }
        code_to_cap: dict[str, tuple[str, str, str]] = {}
        for code, rfb_name in rfb_municipios.items():
            norm = normalize_text(rfb_name)
            if norm in name_to_cap:
                code_to_cap[code] = name_to_cap[norm]

        allowed_pairs: dict[tuple[str, str], tuple[str, str, str]] = {
            (cap_uf, code): (cap_uf, cap_ibge, cap_name)
            for code, (cap_uf, cap_ibge, cap_name) in code_to_cap.items()
        }
        if not allowed_pairs:
            raise ValueError("Nenhuma capital encontrada na tabela Municipios da Receita Federal.")

        estabs_by_basico: dict[str, list[dict[str, Any]]] = {}
        total_est = len(urls["estabelecimentos"])
        for idx_i, est_url in enumerate(urls["estabelecimentos"], start=1):
            fname = est_url.rsplit("/", 1)[-1] or f"Estabelecimentos{idx_i}.zip"
            emit({"stage": "downloading_estabelecimentos", "file": fname, "current": idx_i, "total": total_est})
            est_zip = dl(est_url, work_dir / fname)
            try:
                for row in _iter_rfb_rows(est_zip):
                    if len(row) < 21:
                        continue
                    row_uf = normalize_uf(row[19])
                    row_mun_code = row[20].strip().zfill(4)
                    cap_info = allowed_pairs.get((row_uf, row_mun_code))
                    if cap_info is None:
                        continue
                    sit_code = row[5].strip().zfill(2)
                    if active_only and sit_code != "02":
                        continue
                    basico = row[0].strip().zfill(8)
                    ordem = row[1].strip().zfill(4)
                    dv = row[2].strip().zfill(2)
                    cnpj14 = f"{basico}{ordem}{dv}"
                    if not is_valid_cnpj(cnpj14):
                        continue
                    street_type = row[13].strip()
                    street = row[14].strip()
                    number = row[15].strip()
                    district = row[17].strip() if len(row) > 17 else ""
                    street_full = " ".join(p for p in (street_type, street) if p).strip()
                    addr = ", ".join(
                        p for p in (f"{street_full} {number}".strip(), district) if p
                    ) or None
                    cap_uf, cap_ibge, cap_name = cap_info
                    estabs_by_basico.setdefault(basico, []).append(
                        {
                            "cnpj14": cnpj14,
                            "nome_fantasia": row[4].strip() or None,
                            "situacao_cadastral": _SITUACAO_MAP.get(sit_code, sit_code or None),
                            "data_abertura": _parse_rfb_date(row[10]),
                            "cnae_principal": row[11].strip() or None,
                            "address": addr,
                            "city": cap_name,
                            "state": cap_uf,
                            "ibge": cap_ibge,
                        }
                    )
            finally:
                try:
                    est_zip.unlink()
                except OSError:
                    pass

        if not estabs_by_basico:
            raise ValueError("Nenhum estabelecimento das capitais encontrado nos arquivos da Receita Federal.")

        empresas_by_basico: dict[str, dict[str, Any]] = {}
        total_emp = len(urls["empresas"])
        for idx_i, emp_url in enumerate(urls["empresas"], start=1):
            fname = emp_url.rsplit("/", 1)[-1] or f"Empresas{idx_i}.zip"
            emit({"stage": "downloading_empresas", "file": fname, "current": idx_i, "total": total_emp})
            emp_zip = dl(emp_url, work_dir / fname)
            try:
                for row in _iter_rfb_rows(emp_zip):
                    if len(row) < 6:
                        continue
                    basico = row[0].strip().zfill(8)
                    if basico not in estabs_by_basico:
                        continue
                    empresas_by_basico[basico] = {
                        "razao_social": row[1].strip() or basico,
                        "natureza_juridica": row[2].strip() or None,
                        "capital_social": _parse_br_capital(row[4]),
                        "porte_cadastral": _PORTE_MAP.get(row[5].strip().zfill(2), row[5].strip() or None),
                    }
            finally:
                try:
                    emp_zip.unlink()
                except OSError:
                    pass

    grouped: dict[tuple[str, str, str], list[CNPJRecord]] = {}
    for basico, est_list in estabs_by_basico.items():
        emp = empresas_by_basico.get(basico) or {}
        razao = emp.get("razao_social") or ""
        if not razao:
            continue
        for est in est_list:
            key = (est["state"], est["ibge"], est["city"])
            grouped.setdefault(key, []).append(
                CNPJRecord(
                    cnpj=format_cnpj(est["cnpj14"]),
                    razao_social=razao,
                    nome_fantasia=est["nome_fantasia"],
                    cnae_principal=est["cnae_principal"],
                    data_abertura=est["data_abertura"],
                    situacao_cadastral=est["situacao_cadastral"],
                    natureza_juridica=emp.get("natureza_juridica"),
                    capital_social=emp.get("capital_social"),
                    porte_cadastral=emp.get("porte_cadastral"),
                    address=est["address"],
                    city=est["city"],
                    state=est["state"],
                    source="receita_federal_dados_abertos",
                    source_url=f"rfb://{comp}/dados_abertos_cnpj",
                    dataset_version=comp,
                )
            )

    emit({"stage": "upserting_capitals", "capitals_total": len(grouped)})
    idx = LocalCNPJIndex(db_path=output_db_path, create_if_missing=True)
    total_inserted = 0
    capitals_imported: list[dict[str, Any]] = []
    for (cap_uf, cap_ibge, cap_name), cap_records in sorted(grouped.items()):
        res = idx.upsert_region_records(
            cap_records,
            uf=cap_uf,
            municipality_ibge=cap_ibge,
            municipality_name=cap_name,
            competencia=comp,
            provider="receita_federal_dados_abertos",
            source_table=f"dados_abertos_cnpj/{comp}",
            primary_origin="receita_federal",
        )
        cnt = int(res.get("records_count", len(cap_records)))
        total_inserted += cnt
        capitals_imported.append({"uf": cap_uf, "ibge": cap_ibge, "municipality": cap_name, "records": cnt})
        emit({"stage": "upserting_capitals", "records_imported": total_inserted, "last_capital": cap_name})

    final_health = LocalCNPJIndex.inspect_health(output_db_path)
    emit({"stage": "completed", "records_imported": total_inserted})
    return {
        "ok": True,
        "status": "imported",
        "competencia": comp,
        "active_only": active_only,
        "capitals_count": len(capitals_imported),
        "records_imported": total_inserted,
        "capitals": capitals_imported,
        "output_path": str(output_db_path),
        "health": final_health,
    }
