"""Deterministic Google BigQuery + Base dos Dados regional CNPJ feeder (0 LLM tokens, Zero-Cost)."""

from __future__ import annotations

import os
import re
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable

_INFLIGHT_LOCK = threading.Lock()
_INFLIGHT_IMPORTS: set[tuple[str, str, str]] = set()
_MAX_META_QUERY_BYTES = 20 * 1024**2
_MIN_META_MAX_BYTES_BILLED = 10 * 1024**2

import httpx
from pydantic import Field

from backend.contracts.common import BaseContract
from backend.spector.billing.bigquery_zero_cost import (
    BigQueryReservation,
    BigQueryZeroCostController,
)
from backend.spector.business.normalization import format_cnpj, is_valid_cnpj, normalize_cnpj
from backend.spector.providers.brasilapi import CNPJRecord, _is_active_status
from backend.spector.providers.cnpj_local import LocalCNPJIndex

BQ_READONLY_SCOPES = ("https://www.googleapis.com/auth/bigquery.readonly",)
BQ_API_BASE = "https://bigquery.googleapis.com/bigquery/v2"
CLOUD_BILLING_API_BASE = "https://cloudbilling.googleapis.com/v1"

_VALID_UFS = frozenset(
    {
        "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS", "MG",
        "PA", "PB", "PR", "PE", "PI", "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO",
    }
)
_IBGE_7_RE = re.compile(r"^\d{7}$")
_COMPETENCIA_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_PARTITION_8_RE = re.compile(r"^(\d{4})(\d{2})(\d{2})$")
_PARTITION_6_RE = re.compile(r"^(\d{4})(\d{2})$")
_SAFE_IDENT_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")

_RFB_SITUACAO_MAP = {
    "1": "NULA",
    "01": "NULA",
    "2": "ATIVA",
    "02": "ATIVA",
    "3": "SUSPENSA",
    "03": "SUSPENSA",
    "4": "INAPTA",
    "04": "INAPTA",
    "8": "BAIXADA",
    "08": "BAIXADA",
}
_RFB_PORTE_MAP = {
    "0": "NAO INFORMADO",
    "00": "NAO INFORMADO",
    "1": "MICRO EMPRESA",
    "01": "MICRO EMPRESA",
    "3": "EMPRESA DE PEQUENO PORTE",
    "03": "EMPRESA DE PEQUENO PORTE",
    "5": "DEMAIS",
    "05": "DEMAIS",
}


class BigQueryAuthStatus(BaseContract):
    """Redacted Google auth status (never includes tokens, keys, or JSON secrets)."""

    status: str = "missing"  # adc_available | service_account_file | missing | error
    auth_method: str | None = None
    project_id: str | None = None
    detail: str | None = None


class BigQueryError(RuntimeError):
    """Raised on BigQuery API, validation, or Zero-Cost policy errors."""


def validate_uf(uf: str) -> str:
    clean = (uf or "").strip().upper()
    if clean not in _VALID_UFS:
        raise ValueError(f"Invalid Brazilian UF: {uf!r}")
    return clean


def validate_ibge_municipality(code: str) -> str:
    clean = (code or "").strip()
    if not _IBGE_7_RE.match(clean):
        raise ValueError(f"Invalid 7-digit IBGE municipality code: {code!r}")
    return clean


def validate_competencia(comp: str) -> str:
    clean = (comp or "").strip()
    if _COMPETENCIA_RE.match(clean):
        return clean
    m8 = _PARTITION_8_RE.match(clean)
    if m8:
        return f"{m8.group(1)}-{m8.group(2)}-{m8.group(3)}"
    m6 = _PARTITION_6_RE.match(clean)
    if m6:
        return f"{m6.group(1)}-{m6.group(2)}-01"
    raise ValueError(f"Invalid competencia date (expected YYYY-MM-DD, YYYYMMDD, or YYYYMM): {comp!r}")


def _validate_identifier(value: str, label: str) -> str:
    clean = (value or "").strip()
    if not _SAFE_IDENT_RE.match(clean):
        raise ValueError(f"Invalid BigQuery {label}: {value!r}")
    return clean


def build_competence_discovery_query(
    dataset_project: str = "basedosdados",
    dataset_name: str = "br_rf_cnpj",
) -> str:
    """Zero-byte metadata query over INFORMATION_SCHEMA.PARTITIONS for common competences."""
    proj = _validate_identifier(dataset_project, "dataset_project")
    ds = _validate_identifier(dataset_name, "dataset_name")
    return (
        f"SELECT e.partition_id "
        f"FROM `{proj}.{ds}.INFORMATION_SCHEMA.PARTITIONS` AS e "
        f"JOIN `{proj}.{ds}.INFORMATION_SCHEMA.PARTITIONS` AS emp "
        f"  ON e.partition_id = emp.partition_id "
        f"WHERE e.table_name = 'estabelecimentos' "
        f"  AND emp.table_name = 'empresas' "
        f"  AND e.partition_id IS NOT NULL "
        f"  AND REGEXP_CONTAINS(e.partition_id, r'^[0-9]{{6}}([0-9]{{2}})?$') "
        f"GROUP BY e.partition_id "
        f"ORDER BY e.partition_id DESC "
        f"LIMIT 24"
    )


def build_regional_cnpj_query(
    *,
    dataset_project: str = "basedosdados",
    dataset_name: str = "br_rf_cnpj",
    include_simples: bool = False,
) -> str:
    """Build parameterized, partition-pruned SQL with explicit non-PII columns (no SELECT *)."""
    proj = _validate_identifier(dataset_project, "dataset_project")
    ds = _validate_identifier(dataset_name, "dataset_name")
    simples_cols = ""
    simples_join = ""
    if include_simples:
        simples_cols = ", s.opcao_simples, s.opcao_mei"
        simples_join = f" LEFT JOIN `{proj}.{ds}.simples` AS s ON s.cnpj_basico = e.cnpj_basico"

    return (
        "SELECT "
        "CAST(e.cnpj AS STRING) AS cnpj, "
        "CAST(e.cnpj_basico AS STRING) AS cnpj_basico, "
        "CAST(e.identificador_matriz_filial AS STRING) AS identificador_matriz_filial, "
        "e.nome_fantasia, "
        "CAST(e.situacao_cadastral AS STRING) AS situacao_cadastral, "
        "CAST(e.data_inicio_atividade AS STRING) AS data_inicio_atividade, "
        "CAST(e.cnae_fiscal_principal AS STRING) AS cnae_fiscal_principal, "
        "CAST(e.cnae_fiscal_secundaria AS STRING) AS cnae_fiscal_secundaria, "
        "e.sigla_uf, "
        "CAST(e.id_municipio AS STRING) AS id_municipio, "
        "CAST(e.id_municipio_rf AS STRING) AS id_municipio_rf, "
        "e.tipo_logradouro, "
        "e.logradouro, "
        "e.numero, "
        "e.complemento, "
        "e.bairro, "
        "CAST(e.cep AS STRING) AS cep, "
        "CAST(e.ddd_1 AS STRING) AS ddd_1, "
        "CAST(e.telefone_1 AS STRING) AS telefone_1, "
        "e.email, "
        "emp.razao_social, "
        "CAST(emp.natureza_juridica AS STRING) AS natureza_juridica, "
        "emp.capital_social, "
        "CAST(emp.porte AS STRING) AS porte"
        f"{simples_cols} "
        f"FROM `{proj}.{ds}.estabelecimentos` AS e "
        f"JOIN `{proj}.{ds}.empresas` AS emp "
        f"  ON e.cnpj_basico = emp.cnpj_basico "
        f" AND e.data_referencia = emp.data_referencia"
        f"{simples_join} "
        "WHERE e.data_referencia = @competencia "
        "  AND emp.data_referencia = @competencia "
        "  AND e.sigla_uf = @uf "
        "  AND CAST(e.id_municipio AS STRING) = @id_municipio"
    )


def _query_parameters(competencia: str, uf: str, id_municipio: str) -> list[dict[str, Any]]:
    return [
        {"name": "competencia", "parameterType": {"type": "DATE"}, "parameterValue": {"value": competencia}},
        {"name": "uf", "parameterType": {"type": "STRING"}, "parameterValue": {"value": uf}},
        {"name": "id_municipio", "parameterType": {"type": "STRING"}, "parameterValue": {"value": id_municipio}},
    ]


def _parse_bool_flag(raw: Any) -> bool | None:
    if raw is None or raw == "":
        return None
    if isinstance(raw, bool):
        return raw
    clean = str(raw).strip().upper()
    if clean in {"S", "SIM", "TRUE", "1", "T"}:
        return True
    if clean in {"N", "NAO", "NÃO", "FALSE", "0", "F"}:
        return False
    return None


def _parse_capital(raw: Any) -> float | None:
    if raw is None or raw == "":
        return None
    try:
        return float(str(raw).replace(",", "."))
    except (ValueError, TypeError):
        return None


def _row_to_dict(schema_fields: list[dict[str, Any]], row: dict[str, Any]) -> dict[str, Any]:
    cells = row.get("f") or []
    out: dict[str, Any] = {}
    for idx, field in enumerate(schema_fields):
        name = str(field.get("name") or "")
        if not name:
            continue
        out[name] = cells[idx].get("v") if idx < len(cells) and isinstance(cells[idx], dict) else None
    return out


def _map_row_to_cnpj_record(
    row: dict[str, Any],
    *,
    competencia: str,
    source_table: str,
    municipality_name: str = "",
) -> CNPJRecord | None:
    """Convert a BigQuery row into a normalized CNPJRecord; never derives revenue from capital_social."""
    cnpj14 = normalize_cnpj(str(row.get("cnpj") or ""))
    if not cnpj14 or not is_valid_cnpj(cnpj14):
        return None
    razao = str(row.get("razao_social") or "").strip()
    if not razao:
        return None

    sit_raw = str(row.get("situacao_cadastral") or "").strip()
    situacao = _RFB_SITUACAO_MAP.get(sit_raw, sit_raw or None)
    porte_raw = str(row.get("porte") or "").strip()
    porte = _RFB_PORTE_MAP.get(porte_raw, porte_raw or None)

    addr_parts = [
        " ".join(p for p in (str(row.get("tipo_logradouro") or "").strip(), str(row.get("logradouro") or "").strip()) if p),
        str(row.get("numero") or "").strip(),
        str(row.get("complemento") or "").strip(),
        str(row.get("bairro") or "").strip(),
        str(row.get("cep") or "").strip(),
    ]
    address = ", ".join(p for p in addr_parts if p) or None

    ddd1 = str(row.get("ddd_1") or "").strip()
    tel1 = str(row.get("telefone_1") or "").strip()
    phone = f"({ddd1}) {tel1}" if ddd1 and tel1 else (tel1 or None)

    sec_raw = str(row.get("cnae_fiscal_secundaria") or "").strip()
    sec_list = [s.strip() for s in sec_raw.split(",") if s.strip()] if sec_raw else []

    return CNPJRecord(
        cnpj=format_cnpj(cnpj14),
        razao_social=razao,
        nome_fantasia=str(row.get("nome_fantasia") or "").strip() or None,
        cnae_principal=str(row.get("cnae_fiscal_principal") or "").strip() or None,
        cnaes_secundarios=sec_list,
        data_abertura=str(row.get("data_inicio_atividade") or "").strip() or None,
        situacao_cadastral=situacao,
        is_active=_is_active_status(situacao),
        natureza_juridica=str(row.get("natureza_juridica") or "").strip() or None,
        quadro_societario=[],  # minimized: no personal partner PII loaded here
        capital_social=_parse_capital(row.get("capital_social")),
        porte_cadastral=porte,
        opcao_simples=_parse_bool_flag(row.get("opcao_simples")),
        opcao_mei=_parse_bool_flag(row.get("opcao_mei")),
        address=address,
        city=municipality_name.strip() or None,
        state=str(row.get("sigla_uf") or "").strip().upper() or None,
        phone=phone,
        email=str(row.get("email") or "").strip().lower() or None,
        source="bigquery_basedosdados",
        source_url=f"bigquery://{source_table}",
        dataset_version=competencia,
    )


def _is_bd_pro_or_access_error(status_code: int, body_text: str) -> bool:
    if status_code not in (400, 403):
        return False
    low = (body_text or "").casefold()
    return any(
        tok in low
        for tok in ("access denied", "bd pro", "bd_pro", "permission denied", "forbidden", "not authorized")
    )


class BigQueryCNPJAdapter:
    """Thin REST v2 BigQuery adapter feeding LocalCNPJIndex under strict Zero-Cost guarantees."""

    def __init__(
        self,
        *,
        enabled: bool = False,
        project_id: str = "",
        credentials_path: str = "",
        dataset_project: str = "basedosdados",
        dataset_name: str = "br_rf_cnpj",
        quota_controller: BigQueryZeroCostController | None = None,
        http_client: httpx.Client | None = None,
        token_provider: Callable[[], str] | None = None,
        billing_checker: Callable[[str], str] | None = None,
        timeout: float = 30.0,
    ) -> None:
        self.enabled = bool(enabled)
        self.project_id = (project_id or "").strip()
        self.credentials_path = (credentials_path or "").strip()
        self.dataset_project = _validate_identifier(dataset_project, "dataset_project")
        self.dataset_name = _validate_identifier(dataset_name, "dataset_name")
        self.quota_controller = quota_controller or BigQueryZeroCostController()
        self._http_client = http_client
        self._token_provider = token_provider
        self._billing_checker = billing_checker
        self.timeout = timeout
        self._quota_project_id: str | None = None

    def _auth_headers(self, token: str, *, json_body: bool = False) -> dict[str, str]:
        headers = {"Authorization": f"Bearer {token}"}
        if json_body:
            headers["Content-Type"] = "application/json"
        quota_proj = (self._quota_project_id or self.project_id or "").strip()
        if quota_proj:
            headers["X-Goog-User-Project"] = quota_proj
        return headers

    def _client(self) -> tuple[httpx.Client, bool]:
        if self._http_client is not None:
            return self._http_client, False
        return httpx.Client(timeout=self.timeout), True

    def inspect_auth(self) -> BigQueryAuthStatus:
        """Inspect Google auth availability without exposing tokens or secret contents."""
        if self._token_provider is not None:
            return BigQueryAuthStatus(
                status="adc_available",
                auth_method="injected_provider",
                project_id=self.project_id or None,
                detail="ok",
            )
        if self.credentials_path:
            sa_path = Path(self.credentials_path).expanduser()
            if not sa_path.exists():
                return BigQueryAuthStatus(
                    status="missing",
                    auth_method="service_account_file",
                    project_id=self.project_id or None,
                    detail="credentials_file_not_found",
                )
            try:
                from google.oauth2 import service_account

                creds = service_account.Credentials.from_service_account_file(
                    str(sa_path),
                    scopes=list(BQ_READONLY_SCOPES),
                )
                return BigQueryAuthStatus(
                    status="service_account_file",
                    auth_method="service_account_file",
                    project_id=self.project_id or getattr(creds, "project_id", None),
                    detail="service_account_loaded",
                )
            except Exception as exc:
                return BigQueryAuthStatus(
                    status="error",
                    auth_method="service_account_file",
                    project_id=self.project_id or None,
                    detail=f"service_account_error:{type(exc).__name__}",
                )

        env_creds = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "").strip()
        adc_default = Path.home() / ".config" / "gcloud" / "application_default_credentials.json"
        if not env_creds and not adc_default.exists():
            return BigQueryAuthStatus(
                status="missing",
                auth_method="adc",
                project_id=self.project_id or None,
                detail="adc_not_configured",
            )
        try:
            import google.auth

            creds, detected_project = google.auth.default(scopes=list(BQ_READONLY_SCOPES))
            qp = getattr(creds, "quota_project_id", None) or detected_project
            if qp:
                self._quota_project_id = str(qp)
            return BigQueryAuthStatus(
                status="adc_available",
                auth_method="adc",
                project_id=self.project_id or detected_project,
                detail="adc_loaded",
            )
        except Exception as exc:
            return BigQueryAuthStatus(
                status="error",
                auth_method="adc",
                project_id=self.project_id or None,
                detail=f"adc_error:{type(exc).__name__}",
            )

    def _get_access_token(self) -> str:
        if self._token_provider is not None:
            return self._token_provider()
        from google.auth.transport.requests import Request as GoogleAuthRequest

        if self.credentials_path:
            from google.oauth2 import service_account

            creds = service_account.Credentials.from_service_account_file(
                str(Path(self.credentials_path).expanduser()),
                scopes=list(BQ_READONLY_SCOPES),
            )
        else:
            import google.auth

            creds, detected_project = google.auth.default(scopes=list(BQ_READONLY_SCOPES))
            qp = getattr(creds, "quota_project_id", None) or detected_project
            if qp:
                self._quota_project_id = str(qp)
        if not creds.valid:
            creds.refresh(GoogleAuthRequest())
        token = getattr(creds, "token", None)
        if not token:
            raise BigQueryError("failed_to_acquire_google_access_token")
        return str(token)

    def check_billing_state(self, *, token: str | None = None) -> str:
        """Return 'sandbox', 'billing_enabled', or 'unknown' (fail-closed)."""
        if self._billing_checker is not None:
            raw = str(self._billing_checker(self.project_id) or "unknown").strip().casefold()
            return raw if raw in {"sandbox", "billing_enabled", "unknown"} else "unknown"
        if not self.project_id:
            return "unknown"
        try:
            bearer = token or self._get_access_token()
            client, should_close = self._client()
            try:
                resp = client.get(
                    f"{CLOUD_BILLING_API_BASE}/projects/{self.project_id}/billingInfo",
                    headers={"Authorization": f"Bearer {bearer}"},
                )
            finally:
                if should_close:
                    client.close()
            if resp.status_code != 200:
                return "unknown"
            data = resp.json()
            if "billingEnabled" not in data:
                return "unknown"
            return "billing_enabled" if bool(data.get("billingEnabled")) else "sandbox"
        except Exception:
            return "unknown"

    def list_recent_project_jobs(self, *, max_results: int = 20, token: str | None = None) -> dict[str, Any]:
        """Read-only audit of recent BigQuery jobs in the project (including external consumption)."""
        if not self.project_id:
            return {"ok": False, "reason": "bigquery_project_id_not_configured", "jobs": []}
        bearer = token or self._get_access_token()
        client, should_close = self._client()
        try:
            resp = client.get(
                f"{BQ_API_BASE}/projects/{self.project_id}/jobs",
                headers=self._auth_headers(bearer),
                params={"projection": "full", "maxResults": max(1, min(int(max_results), 50))},
            )
        finally:
            if should_close:
                client.close()
        if resp.status_code != 200:
            return {"ok": False, "reason": f"jobs_list_http_{resp.status_code}", "jobs": []}
        jobs: list[dict[str, Any]] = []
        total_processed = 0
        total_billed = 0
        for item in (resp.json().get("jobs") or []):
            stats = item.get("statistics") or {}
            qstats = stats.get("query") or {}
            proc = int(qstats.get("totalBytesProcessed") or stats.get("totalBytesProcessed") or 0)
            billed = int(qstats.get("totalBytesBilled") or 0)
            total_processed += proc
            total_billed += billed
            jobs.append(
                {
                    "job_id": ((item.get("jobReference") or {}).get("jobId")),
                    "location": ((item.get("jobReference") or {}).get("location")),
                    "state": item.get("state"),
                    "total_bytes_processed": proc,
                    "total_bytes_billed": billed,
                    "cache_hit": qstats.get("cacheHit"),
                    "creation_time": stats.get("creationTime"),
                }
            )
        return {
            "ok": True,
            "jobs_count": len(jobs),
            "total_bytes_processed": total_processed,
            "total_bytes_billed": total_billed,
            "jobs": jobs,
        }

    def _post_query(self, body: dict[str, Any], *, token: str) -> httpx.Response:
        if not self.project_id:
            raise BigQueryError("bigquery_project_id_not_configured")
        client, should_close = self._client()
        try:
            return client.post(
                f"{BQ_API_BASE}/projects/{self.project_id}/queries",
                headers=self._auth_headers(token, json_body=True),
                json=body,
            )
        finally:
            if should_close:
                client.close()

    def _get_query_results(
        self,
        job_id: str,
        *,
        token: str,
        page_token: str | None = None,
        location: str | None = None,
        timeout_ms: int = 10000,
    ) -> httpx.Response:
        params: dict[str, Any] = {"maxResults": 10000, "timeoutMs": timeout_ms}
        if page_token:
            params["pageToken"] = page_token
        if location:
            params["location"] = location
        client, should_close = self._client()
        try:
            return client.get(
                f"{BQ_API_BASE}/projects/{self.project_id}/queries/{job_id}",
                headers=self._auth_headers(token),
                params=params,
            )
        finally:
            if should_close:
                client.close()

    def _get_job_stats(self, job_id: str, *, token: str, location: str | None = None) -> dict[str, Any] | None:
        params: dict[str, Any] = {}
        if location:
            params["location"] = location
        client, should_close = self._client()
        try:
            resp = client.get(
                f"{BQ_API_BASE}/projects/{self.project_id}/jobs/{job_id}",
                headers=self._auth_headers(token),
                params=params,
            )
        except Exception:
            return None
        finally:
            if should_close:
                client.close()
        if resp.status_code != 200:
            return None
        stats = (resp.json().get("statistics") or {})
        qstats = stats.get("query") or {}
        if qstats.get("totalBytesProcessed") is None and stats.get("totalBytesProcessed") is None:
            return None
        return {
            "processed_bytes": int(qstats.get("totalBytesProcessed") or stats.get("totalBytesProcessed") or 0),
            "billed_bytes": int(qstats.get("totalBytesBilled") or 0),
            "cache_hit": bool(qstats.get("cacheHit", False)),
        }

    def _post_dry_run_job(self, query_cfg: dict[str, Any], *, token: str) -> httpx.Response:
        if not self.project_id:
            raise BigQueryError("bigquery_project_id_not_configured")
        client, should_close = self._client()
        try:
            return client.post(
                f"{BQ_API_BASE}/projects/{self.project_id}/jobs",
                headers=self._auth_headers(token, json_body=True),
                json={"configuration": {"dryRun": True, "query": query_cfg}},
            )
        finally:
            if should_close:
                client.close()

    @staticmethod
    def _extract_dry_run_stats(data: dict[str, Any]) -> tuple[int | None, bool]:
        stats = data.get("statistics") or {}
        qstats = stats.get("query") or {}
        raw_bytes = (
            stats.get("totalBytesProcessed")
            if stats.get("totalBytesProcessed") is not None
            else qstats.get("totalBytesProcessed")
            if qstats.get("totalBytesProcessed") is not None
            else data.get("totalBytesProcessed")
        )
        rls_applied = bool((stats.get("rowLevelSecurityStatistics") or {}).get("rowLevelSecurityApplied"))
        return (int(raw_bytes) if raw_bytes is not None else None), rls_applied

    def get_partition_metadata(self, table_name: str, partition_id: str, *, token: str) -> dict[str, Any]:
        """Zero-byte metadata fetch for a specific table partition."""
        tbl = _validate_identifier(table_name, "table_name")
        pid = _validate_identifier(partition_id, "partition_id")
        client, should_close = self._client()
        try:
            resp = client.get(
                f"{BQ_API_BASE}/projects/{self.dataset_project}/datasets/{self.dataset_name}/tables/{tbl}${pid}",
                headers=self._auth_headers(token),
            )
        finally:
            if should_close:
                client.close()
        if resp.status_code != 200:
            return {"ok": False, "status_code": resp.status_code, "num_bytes": None, "num_rows": None}
        body = resp.json()
        return {
            "ok": True,
            "num_bytes": int(body["numBytes"]) if body.get("numBytes") is not None else None,
            "num_rows": int(body["numRows"]) if body.get("numRows") is not None else None,
        }

    def _probe_rls_free_competencia(
        self,
        clean_uf: str,
        candidates_pid: list[str],
        candidates_comp: list[str],
        *,
        billing_state: str,
        token: str,
    ) -> dict[str, Any]:
        """Under BigQuery RLS, probe newest actually visible free data_referencia for @uf."""
        probe_cap = min(2 * 1024**3, self.quota_controller.max_bytes_per_query or 2 * 1024**3)
        probe_sql = (
            f"SELECT DISTINCT CAST(data_referencia AS STRING) AS data_referencia "
            f"FROM `{self.dataset_project}.{self.dataset_name}.estabelecimentos` "
            f"WHERE sigla_uf = @uf "
            f"  AND data_referencia >= DATE_SUB(CURRENT_DATE(), INTERVAL 36 MONTH) "
            f"ORDER BY data_referencia DESC "
            f"LIMIT 12"
        )
        res = self.quota_controller.check_policy_and_reserve(
            project_id=self.project_id,
            estimated_bytes=probe_cap,
            billing_state=billing_state,
            query_kind="rls_free_competencia_probe",
            idempotency_key=f"bq-probe:{self.project_id}:{clean_uf}:{uuid.uuid4().hex[:12]}",
            max_bytes_billed=probe_cap,
        )
        if not res.allowed:
            raise BigQueryError(f"rls_probe_blocked:{res.reason}")
        try:
            resp = self._post_query(
                {
                    "query": probe_sql,
                    "useLegacySql": False,
                    "maximumBytesBilled": str(res.max_bytes_billed),
                    "parameterMode": "NAMED",
                    "queryParameters": [
                        {"name": "uf", "parameterType": {"type": "STRING"}, "parameterValue": {"value": clean_uf}}
                    ],
                    "timeoutMs": 30000,
                },
                token=token,
            )
            if resp.status_code != 200:
                self.quota_controller.mark_uncertain(res, reason=f"probe_http_{resp.status_code}")
                raise BigQueryError(f"rls_probe_failed:http_{resp.status_code}")
            body = resp.json()
            job_ref = body.get("jobReference") or {}
            job_id = str(job_ref.get("jobId") or "") or None
            job_loc = str(job_ref.get("location") or "") or None
            polls = 0
            while body.get("jobComplete") is False:
                polls += 1
                if polls > 10 or not job_id:
                    self.quota_controller.mark_uncertain(res, reason="probe_incomplete", job_id=job_id)
                    raise BigQueryError("rls_probe_incomplete")
                pr = self._get_query_results(job_id, token=token, location=job_loc, timeout_ms=10000)
                if pr.status_code != 200:
                    self.quota_controller.mark_uncertain(res, reason=f"probe_poll_http_{pr.status_code}", job_id=job_id)
                    raise BigQueryError(f"rls_probe_poll_failed:http_{pr.status_code}")
                body = pr.json()
            proc = int(body["totalBytesProcessed"]) if body.get("totalBytesProcessed") is not None else None
            billed = int(body["totalBytesBilled"]) if body.get("totalBytesBilled") is not None else (0 if proc is not None else None)
            if job_id:
                ost = self._get_job_stats(job_id, token=token, location=job_loc)
                if ost is not None:
                    proc = ost["processed_bytes"]
                    billed = ost["billed_bytes"]
            self.quota_controller.reconcile_job(res, job_id=job_id, processed_bytes=proc, billed_bytes=billed)
        except BigQueryError:
            raise
        except Exception as exc:
            self.quota_controller.mark_uncertain(res, reason=f"probe_error:{type(exc).__name__}")
            raise BigQueryError(f"rls_probe_error:{type(exc).__name__}") from exc

        common_ym = {c[:7]: p for c, p in zip(candidates_comp, candidates_pid)}
        fields = ((body.get("schema") or {}).get("fields")) or []
        visible_dates: list[str] = []
        for row in body.get("rows") or []:
            val = _row_to_dict(fields, row).get("data_referencia")
            if val:
                try:
                    visible_dates.append(validate_competencia(str(val)))
                except ValueError:
                    continue
        chosen_comp = None
        chosen_pid = None
        for d in visible_dates:
            ym = d[:7]
            if ym in common_ym:
                chosen_comp = d
                chosen_pid = common_ym[ym]
                break
        if not chosen_comp or not chosen_pid:
            raise BigQueryError("no_visible_free_competencia_under_rls")

        newest_pid = candidates_pid[0]
        newest_comp = candidates_comp[0]
        lag_note = (
            f"newest_restricted_bd_pro:{newest_comp}->using_free:{chosen_comp}"
            if chosen_comp[:7] < newest_comp[:7]
            else None
        )
        est_meta = self.get_partition_metadata("estabelecimentos", chosen_pid, token=token)
        emp_meta = self.get_partition_metadata("empresas", chosen_pid, token=token)
        return {
            "competencia": chosen_comp,
            "partition_id": chosen_pid,
            "newest_common_partition": newest_pid,
            "candidates": candidates_comp,
            "visible_dates": visible_dates,
            "estimated_bytes": self.quota_controller.max_bytes_per_query,
            "estimate_method": "rls_bounded_by_maximum_bytes_billed",
            "rls_applied": True,
            "lag_note": lag_note,
            "probe_processed_bytes": proc,
            "probe_billed_bytes": billed,
            "partition_bytes": {
                "empresas": emp_meta.get("num_bytes"),
                "estabelecimentos": est_meta.get("num_bytes"),
            },
        }

    def discover_latest_common_competencia(
        self,
        uf: str,
        municipality_ibge: str,
        *,
        include_simples: bool = False,
        token: str | None = None,
        billing_state: str | None = None,
    ) -> dict[str, Any]:
        """Discover newest common accessible free data_referencia across empresas & estabelecimentos."""
        clean_uf = validate_uf(uf)
        clean_ibge = validate_ibge_municipality(municipality_ibge)
        bearer = token or self._get_access_token()

        meta_sql = build_competence_discovery_query(self.dataset_project, self.dataset_name)
        meta_dry = self._post_dry_run_job({"query": meta_sql, "useLegacySql": False}, token=bearer)
        if meta_dry.status_code != 200:
            raise BigQueryError(f"competence_discovery_dry_run_failed:http_{meta_dry.status_code}")
        meta_est_raw, _ = self._extract_dry_run_stats(meta_dry.json())
        meta_est = int(meta_est_raw) if meta_est_raw is not None else 0
        meta_cap = min(_MAX_META_QUERY_BYTES, self.quota_controller.max_bytes_per_query or _MAX_META_QUERY_BYTES)
        if meta_est > meta_cap:
            raise BigQueryError(f"competence_discovery_exceeds_meta_cap:{meta_est}>{meta_cap}")
        meta_max_billed = max(_MIN_META_MAX_BYTES_BILLED, meta_est)

        meta_resp = self._post_query(
            {
                "query": meta_sql,
                "useLegacySql": False,
                "maximumBytesBilled": str(meta_max_billed),
                "timeoutMs": 30000,
            },
            token=bearer,
        )
        if meta_resp.status_code != 200:
            raise BigQueryError(f"competence_discovery_failed:http_{meta_resp.status_code}")
        meta_json = meta_resp.json()
        if meta_json.get("jobComplete") is False:
            raise BigQueryError("competence_discovery_incomplete")
        fields = ((meta_json.get("schema") or {}).get("fields")) or []
        candidates_pid: list[str] = []
        candidates_comp: list[str] = []
        for row in meta_json.get("rows") or []:
            d = _row_to_dict(fields, row)
            pid = d.get("partition_id")
            if pid:
                try:
                    candidates_comp.append(validate_competencia(str(pid)))
                    candidates_pid.append(str(pid).strip())
                except ValueError:
                    continue
        if not candidates_comp:
            raise BigQueryError("no_common_competencia_partitions_found")

        sql = build_regional_cnpj_query(
            dataset_project=self.dataset_project,
            dataset_name=self.dataset_name,
            include_simples=include_simples,
        )
        newest = candidates_comp[0]
        lag_note: str | None = None
        for idx, comp in enumerate(candidates_comp):
            dry_resp = self._post_dry_run_job(
                {
                    "query": sql,
                    "useLegacySql": False,
                    "parameterMode": "NAMED",
                    "queryParameters": _query_parameters(comp, clean_uf, clean_ibge),
                },
                token=bearer,
            )
            if dry_resp.status_code == 200:
                est_bytes, rls_applied = self._extract_dry_run_stats(dry_resp.json())
                if rls_applied and est_bytes is None:
                    bstate = billing_state or self.check_billing_state(token=bearer)
                    return self._probe_rls_free_competencia(
                        clean_uf,
                        candidates_pid,
                        candidates_comp,
                        billing_state=bstate,
                        token=bearer,
                    )
                if idx > 0:
                    lag_note = f"newest_restricted_bd_pro:{newest}->using_free:{comp}"
                return {
                    "competencia": comp,
                    "candidates": candidates_comp,
                    "estimated_bytes": est_bytes,
                    "estimate_method": "dry_run_exact",
                    "rls_applied": rls_applied,
                    "lag_note": lag_note,
                }
            if _is_bd_pro_or_access_error(dry_resp.status_code, dry_resp.text):
                continue
            raise BigQueryError(f"dry_run_failed:http_{dry_resp.status_code}")
        raise BigQueryError("all_competencia_partitions_restricted")

    def estimate_regional_import(
        self,
        uf: str,
        municipality_ibge: str,
        *,
        competencia: str | None = None,
        include_simples: bool = False,
    ) -> dict[str, Any]:
        """Run mandatory Zero-Cost dryRun=True estimate without executing paid scans."""
        clean_uf = validate_uf(uf)
        clean_ibge = validate_ibge_municipality(municipality_ibge)
        auth = self.inspect_auth()
        if auth.status not in ("adc_available", "service_account_file"):
            return {
                "ok": False,
                "blocked_reason": f"auth_{auth.status}:{auth.detail}",
                "auth_status": auth.model_dump(),
                "billing_state": "unknown",
                "uf": clean_uf,
                "municipality_ibge": clean_ibge,
                "estimated_bytes": None,
                "within_budget": False,
            }
        if not self.project_id:
            return {
                "ok": False,
                "blocked_reason": "bigquery_project_id_not_configured",
                "auth_status": auth.model_dump(),
                "billing_state": "unknown",
                "uf": clean_uf,
                "municipality_ibge": clean_ibge,
                "estimated_bytes": None,
                "within_budget": False,
            }
        bearer = self._get_access_token()
        billing_state = self.check_billing_state(token=bearer)
        lag_note: str | None = None
        estimate_method = "dry_run_exact"
        rls_applied = False
        partition_bytes: dict[str, int | None] | None = None
        if competencia:
            target_comp = validate_competencia(competencia)
            sql = build_regional_cnpj_query(
                dataset_project=self.dataset_project,
                dataset_name=self.dataset_name,
                include_simples=include_simples,
            )
            dry_resp = self._post_dry_run_job(
                {
                    "query": sql,
                    "useLegacySql": False,
                    "parameterMode": "NAMED",
                    "queryParameters": _query_parameters(target_comp, clean_uf, clean_ibge),
                },
                token=bearer,
            )
            if dry_resp.status_code != 200:
                return {
                    "ok": False,
                    "blocked_reason": f"dry_run_failed:http_{dry_resp.status_code}",
                    "billing_state": billing_state,
                    "uf": clean_uf,
                    "municipality_ibge": clean_ibge,
                    "competencia": target_comp,
                    "estimated_bytes": None,
                    "within_budget": False,
                }
            estimated_bytes, rls_applied = self._extract_dry_run_stats(dry_resp.json())
            if rls_applied and estimated_bytes is None:
                estimated_bytes = self.quota_controller.max_bytes_per_query
                estimate_method = "rls_bounded_by_maximum_bytes_billed"
                ym_pid = target_comp[:4] + target_comp[5:7]
                partition_bytes = {
                    "empresas": self.get_partition_metadata("empresas", ym_pid, token=bearer).get("num_bytes"),
                    "estabelecimentos": self.get_partition_metadata("estabelecimentos", ym_pid, token=bearer).get("num_bytes"),
                }
        else:
            disc = self.discover_latest_common_competencia(
                clean_uf,
                clean_ibge,
                include_simples=include_simples,
                token=bearer,
                billing_state=billing_state,
            )
            target_comp = disc["competencia"]
            estimated_bytes = disc["estimated_bytes"]
            lag_note = disc.get("lag_note")
            estimate_method = str(disc.get("estimate_method") or "dry_run_exact")
            rls_applied = bool(disc.get("rls_applied", False))
            partition_bytes = disc.get("partition_bytes")

        snap = self.quota_controller.snapshot(self.project_id)
        max_q = int(snap["max_bytes_per_query"])
        avail = int(snap["available_bytes"])
        blocked_reason: str | None = None
        if self.quota_controller.sandbox_only and billing_state != "sandbox":
            blocked_reason = "billing_state_unverified_or_enabled"
        elif billing_state == "unknown":
            blocked_reason = "billing_state_unknown"
        elif estimated_bytes is None:
            blocked_reason = "dry_run_estimate_missing"
        elif estimated_bytes > max_q:
            blocked_reason = "exceeds_max_bytes_per_query"
        elif estimated_bytes > avail:
            blocked_reason = "monthly_zero_cost_limit_exceeded"
        elif snap["circuit_breaker"]["blocked"]:
            blocked_reason = f"circuit_breaker_open:{snap['circuit_breaker']['reason']}"

        return {
            "ok": blocked_reason is None,
            "uf": clean_uf,
            "municipality_ibge": clean_ibge,
            "competencia": target_comp,
            "competencia_lag_note": lag_note,
            "include_simples": bool(include_simples),
            "estimated_bytes": estimated_bytes,
            "estimate_method": estimate_method,
            "rls_applied": rls_applied,
            "partition_bytes": partition_bytes,
            "max_bytes_billed": max_q,
            "available_bytes": avail,
            "billing_state": billing_state,
            "within_budget": blocked_reason is None,
            "blocked_reason": blocked_reason,
            "auth_status": auth.model_dump(),
        }

    def import_region_to_local_index(
        self,
        *,
        index_path: Path,
        uf: str,
        municipality_ibge: str,
        municipality_name: str = "",
        competencia: str | None = None,
        force_refresh: bool = False,
        include_simples: bool = False,
        on_progress: Callable[[dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        """Run the 10-step deterministic regional feed from BigQuery into LocalCNPJIndex."""
        clean_uf = validate_uf(uf)
        clean_ibge = validate_ibge_municipality(municipality_ibge)
        target_comp_arg = validate_competencia(competencia) if competencia else None

        def _prog(stage: str, **extra: Any) -> None:
            if on_progress is not None:
                on_progress({"stage": stage, "uf": clean_uf, "municipality_ibge": clean_ibge, **extra})

        inflight_key = (str(Path(index_path).resolve()), clean_uf, clean_ibge)
        with _INFLIGHT_LOCK:
            if inflight_key in _INFLIGHT_IMPORTS:
                return {
                    "ok": False,
                    "status": "blocked",
                    "reason": "concurrent_region_import_in_progress",
                    "uf": clean_uf,
                    "municipality_ibge": clean_ibge,
                    "llm_tokens_used": 0,
                }
            _INFLIGHT_IMPORTS.add(inflight_key)

        try:
            return self._import_region_locked(
                index_path=index_path,
                clean_uf=clean_uf,
                clean_ibge=clean_ibge,
                municipality_name=municipality_name,
                target_comp_arg=target_comp_arg,
                force_refresh=force_refresh,
                include_simples=include_simples,
                _prog=_prog,
            )
        finally:
            with _INFLIGHT_LOCK:
                _INFLIGHT_IMPORTS.discard(inflight_key)

    def _import_region_locked(
        self,
        *,
        index_path: Path,
        clean_uf: str,
        clean_ibge: str,
        municipality_name: str,
        target_comp_arg: str | None,
        force_refresh: bool,
        include_simples: bool,
        _prog: Callable[..., None],
    ) -> dict[str, Any]:
        _prog("checking_local_coverage")
        existing = LocalCNPJIndex.open_existing(index_path).has_regional_coverage(
            clean_uf, clean_ibge, min_competencia=target_comp_arg
        )
        if existing and not force_refresh:
            _prog("reused_local", records_count=existing["records_count"], competencia=existing["competencia"])
            return {
                "ok": True,
                "status": "reused_local",
                "uf": clean_uf,
                "municipality_ibge": clean_ibge,
                "municipality_name": existing.get("municipality_name") or municipality_name,
                "competencia": existing["competencia"],
                "records_imported": existing["records_count"],
                "rejected_rows": 0,
                "estimated_bytes": 0,
                "processed_bytes": 0,
                "billed_bytes": 0,
                "llm_tokens_used": 0,
            }

        if not self.enabled:
            return {"ok": False, "status": "blocked", "reason": "bigquery_disabled", "llm_tokens_used": 0}
        if not self.project_id:
            return {"ok": False, "status": "blocked", "reason": "bigquery_project_id_not_configured", "llm_tokens_used": 0}

        auth = self.inspect_auth()
        if auth.status not in ("adc_available", "service_account_file"):
            return {"ok": False, "status": "blocked", "reason": f"auth_{auth.status}:{auth.detail}", "llm_tokens_used": 0}

        _prog("preflight_dry_run")
        estimate = self.estimate_regional_import(
            clean_uf,
            clean_ibge,
            competencia=target_comp_arg,
            include_simples=include_simples,
        )
        if not estimate.get("ok"):
            return {
                "ok": False,
                "status": "blocked",
                "reason": estimate.get("blocked_reason") or "preflight_blocked",
                "estimate": estimate,
                "llm_tokens_used": 0,
            }

        target_comp = str(estimate["competencia"])
        est_bytes = int(estimate["estimated_bytes"])
        max_billed = int(estimate["max_bytes_billed"])
        billing_state = str(estimate["billing_state"])
        idem_key = f"bq:{self.project_id}:{clean_uf}:{clean_ibge}:{target_comp}:s{int(include_simples)}:{uuid.uuid4().hex[:12]}"

        reservation: BigQueryReservation = self.quota_controller.check_policy_and_reserve(
            project_id=self.project_id,
            estimated_bytes=est_bytes,
            billing_state=billing_state,
            query_kind="regional_cnpj_import",
            idempotency_key=idem_key,
            max_bytes_billed=max_billed,
        )
        if not reservation.allowed:
            return {
                "ok": False,
                "status": "blocked",
                "reason": reservation.reason or "quota_reservation_blocked",
                "estimate": estimate,
                "llm_tokens_used": 0,
            }

        _prog("executing_query", estimated_bytes=est_bytes, competencia=target_comp)
        source_table = f"{self.dataset_project}.{self.dataset_name}.estabelecimentos"
        sql = build_regional_cnpj_query(
            dataset_project=self.dataset_project,
            dataset_name=self.dataset_name,
            include_simples=include_simples,
        )
        bearer = self._get_access_token()
        dispatched = False
        job_id: str | None = None
        job_location: str | None = None
        processed_bytes: int | None = None
        billed_bytes: int | None = None
        cache_hit: bool | None = None
        records: list[CNPJRecord] = []
        rejected_rows = 0

        try:
            dispatched = True
            resp = self._post_query(
                {
                    "query": sql,
                    "useLegacySql": False,
                    "dryRun": False,
                    "maximumBytesBilled": str(reservation.max_bytes_billed),
                    "parameterMode": "NAMED",
                    "queryParameters": _query_parameters(target_comp, clean_uf, clean_ibge),
                    "maxResults": 10000,
                    "timeoutMs": 30000,
                },
                token=bearer,
            )
            if resp.status_code != 200:
                if "bytesbilledlimitexceeded" in resp.text.casefold():
                    self.quota_controller.reconcile_job(
                        reservation, job_id=None, processed_bytes=0, billed_bytes=0
                    )
                    return {
                        "ok": False,
                        "status": "blocked",
                        "reason": "exceeds_max_bytes_per_query_runtime",
                        "competencia": target_comp,
                        "max_bytes_billed": reservation.max_bytes_billed,
                        "llm_tokens_used": 0,
                    }
                self.quota_controller.mark_uncertain(reservation, reason=f"http_{resp.status_code}")
                raise BigQueryError(f"bigquery_query_failed:http_{resp.status_code}")

            page = resp.json()
            job_ref = page.get("jobReference") or {}
            job_id = str(job_ref.get("jobId") or "") or None
            job_location = str(job_ref.get("location") or "") or None

            poll_attempts = 0
            while page.get("jobComplete") is False:
                poll_attempts += 1
                if poll_attempts > 12 or not job_id:
                    self.quota_controller.mark_uncertain(reservation, reason="bigquery_job_incomplete", job_id=job_id)
                    raise BigQueryError("bigquery_job_incomplete")
                poll_resp = self._get_query_results(job_id, token=bearer, location=job_location, timeout_ms=10000)
                if poll_resp.status_code != 200:
                    self.quota_controller.mark_uncertain(
                        reservation, reason=f"poll_http_{poll_resp.status_code}", job_id=job_id
                    )
                    raise BigQueryError(f"bigquery_poll_failed:http_{poll_resp.status_code}")
                page = poll_resp.json()
                if page.get("jobComplete") is False:
                    time.sleep(0.5)

            if page.get("totalBytesProcessed") is not None:
                processed_bytes = int(page["totalBytesProcessed"])
            if page.get("totalBytesBilled") is not None:
                billed_bytes = int(page["totalBytesBilled"])
            elif processed_bytes is not None:
                billed_bytes = 0
            if page.get("cacheHit") is not None:
                cache_hit = bool(page["cacheHit"])

            fields = ((page.get("schema") or {}).get("fields")) or []
            while True:
                for raw_row in page.get("rows") or []:
                    row_dict = _row_to_dict(fields, raw_row)
                    rec = _map_row_to_cnpj_record(
                        row_dict,
                        competencia=target_comp,
                        source_table=source_table,
                        municipality_name=municipality_name,
                    )
                    if rec is None:
                        rejected_rows += 1
                    else:
                        records.append(rec)
                next_token = page.get("pageToken")
                if not next_token or not job_id:
                    break
                page_resp = self._get_query_results(
                    job_id,
                    token=bearer,
                    page_token=str(next_token),
                    location=job_location,
                )
                if page_resp.status_code != 200:
                    self.quota_controller.mark_uncertain(
                        reservation, reason=f"pagination_http_{page_resp.status_code}", job_id=job_id
                    )
                    raise BigQueryError(f"bigquery_pagination_failed:http_{page_resp.status_code}")
                page = page_resp.json()
                if page.get("jobComplete") is False:
                    self.quota_controller.mark_uncertain(
                        reservation, reason="pagination_job_incomplete", job_id=job_id
                    )
                    raise BigQueryError("bigquery_job_incomplete")
                if not fields:
                    fields = ((page.get("schema") or {}).get("fields")) or []

            if job_id:
                official_stats = self._get_job_stats(job_id, token=bearer, location=job_location)
                if official_stats is not None:
                    processed_bytes = official_stats["processed_bytes"]
                    billed_bytes = official_stats["billed_bytes"]
                    cache_hit = official_stats["cache_hit"]

            self.quota_controller.reconcile_job(
                reservation,
                job_id=job_id,
                processed_bytes=processed_bytes,
                billed_bytes=billed_bytes,
            )
        except BigQueryError:
            raise
        except Exception as exc:
            if dispatched:
                self.quota_controller.mark_uncertain(reservation, reason=f"runtime_error:{type(exc).__name__}", job_id=job_id)
            else:
                self.quota_controller.release_unexecuted(reservation, reason=f"pre_dispatch:{type(exc).__name__}")
            raise BigQueryError(f"bigquery_import_interrupted:{type(exc).__name__}") from exc

        if not records:
            raise BigQueryError("empty_or_invalid_region_result")

        _prog("publishing_local_index", records_count=len(records), rejected_rows=rejected_rows)
        idx = LocalCNPJIndex(db_path=index_path, create_if_missing=False)
        publish_meta = idx.upsert_region_records(
            records,
            uf=clean_uf,
            municipality_ibge=clean_ibge,
            municipality_name=municipality_name,
            competencia=target_comp,
            provider="bigquery_basedosdados",
            source_table=source_table,
            primary_origin="receita_federal",
        )
        _prog("completed", records_count=publish_meta["records_count"], competencia=target_comp)
        return {
            "ok": True,
            "status": "imported",
            "uf": clean_uf,
            "municipality_ibge": clean_ibge,
            "municipality_name": municipality_name,
            "competencia": target_comp,
            "competencia_lag_note": estimate.get("competencia_lag_note"),
            "job_id": job_id,
            "location": job_location,
            "cache_hit": cache_hit,
            "records_imported": publish_meta["records_count"],
            "rejected_rows": rejected_rows,
            "estimated_bytes": est_bytes,
            "processed_bytes": processed_bytes,
            "billed_bytes": billed_bytes,
            "source_table": source_table,
            "primary_origin": "receita_federal",
            "llm_tokens_used": 0,
        }

    def status(self, index_path: Path) -> dict[str, Any]:
        """Return redacted operational, financial, and coverage status."""
        auth = self.inspect_auth()
        billing_state = "unknown"
        if auth.status in ("adc_available", "service_account_file") and self.project_id:
            if self._billing_checker is not None:
                billing_state = self.check_billing_state()
        quota = self.quota_controller.snapshot(self.project_id)
        health = LocalCNPJIndex.inspect_health(index_path)
        return {
            "enabled": self.enabled,
            "project_id": self.project_id,
            "dataset": f"{self.dataset_project}.{self.dataset_name}",
            "auth": auth.model_dump(),
            "billing_state": billing_state,
            "quota": quota,
            "index": health,
            "llm_tokens_used": 0,
        }
