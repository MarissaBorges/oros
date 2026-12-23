"""Local CNPJ intelligence index (DuckDB/Parquet or SQLite/JSONL) and matching service."""

from __future__ import annotations

import fcntl
import json
import os
import re
import shutil
import sqlite3
import threading
import uuid
from collections.abc import Iterable
from pathlib import Path
from typing import Any

_REGION_WRITE_LOCK = threading.RLock()

from pydantic import Field

from backend.contracts.common import BaseContract, utc_now
from backend.spector.business.entity_resolution import EntityCandidate
from backend.spector.business.evidence import (
    SOURCE_RELIABILITY,
    merge_field_evidence,
    record_not_found,
)
from backend.spector.business.normalization import (
    format_cnpj,
    fuzzy_token_set_ratio,
    fuzzy_token_sort_ratio,
    is_valid_cnpj,
    normalize_address,
    normalize_category,
    normalize_cnpj,
    normalize_company_name,
    normalize_text,
    normalize_uf,
)
from backend.spector.business.schemas import FieldAttribute, FieldConflict, FieldEvidence, FieldStatus

from .brasilapi import BrasilAPICNPJProvider, CNPJRecord, _is_active_status

try:
    import duckdb as _duckdb
except ImportError:  # pragma: no cover - optional runtime dependency
    _duckdb = None


class CNPJDiscoveryResult(BaseContract):
    matched: bool = False
    ambiguous: bool = False
    record: CNPJRecord | None = None
    candidates: list[CNPJRecord] = Field(default_factory=list)
    confidence: float = 0.0
    reasons: list[str] = Field(default_factory=list)
    field_attributes: dict[str, FieldAttribute] = Field(default_factory=dict)
    llm_tokens_used: int = 0


class LocalCNPJIndex:
    """Local regional/national CNPJ lookup index supporting DuckDB+Parquet or SQLite fallback."""

    def __init__(
        self,
        *,
        db_path: Path | None = None,
        parquet_path: Path | None = None,
        dataset_version: str = "local-v1",
        uf_scope: str = "GO",
        create_if_missing: bool = True,
    ) -> None:
        self.db_path = Path(db_path) if db_path else None
        self.parquet_path = Path(parquet_path) if parquet_path else None
        self.dataset_version = dataset_version
        self.uf_scope = normalize_uf(uf_scope) or uf_scope
        self.imported_at: str = utc_now().isoformat()
        if self.db_path is not None and (create_if_missing or self.db_path.exists()):
            if create_if_missing:
                self._init_sqlite()
            else:
                self._load_meta_readonly()

    def _load_meta_readonly(self) -> None:
        if self.db_path is None or not self.db_path.exists():
            return
        try:
            conn = sqlite3.connect(f"file:{self.db_path}?mode=ro", uri=True)
            conn.row_factory = sqlite3.Row
            try:
                rows = conn.execute("SELECT key, value FROM cnpj_index_meta").fetchall()
                meta = {str(r["key"]): str(r["value"]) for r in rows}
                if meta.get("dataset_version"):
                    self.dataset_version = meta["dataset_version"]
                if meta.get("uf_scope"):
                    self.uf_scope = meta["uf_scope"]
                if meta.get("imported_at"):
                    self.imported_at = meta["imported_at"]
            finally:
                conn.close()
        except sqlite3.Error:
            return

    @classmethod
    def open_existing(
        cls,
        db_path: Path | None = None,
        *,
        parquet_path: Path | None = None,
    ) -> "LocalCNPJIndex":
        """Open an existing CNPJ index without creating an empty database file."""
        return cls(db_path=db_path, parquet_path=parquet_path, create_if_missing=False)

    @staticmethod
    def inspect_health(
        db_path: Path | None = None,
        *,
        parquet_path: Path | None = None,
    ) -> dict[str, Any]:
        """Strictly read-only health/integrity check (never creates files or exposes secrets)."""
        target = Path(db_path) if db_path else None
        info: dict[str, Any] = {
            "status": "missing",
            "available": False,
            "path": str(target) if target else "",
            "records_count": 0,
            "dataset_version": None,
            "uf_scope": None,
            "municipality_scope": None,
            "competencia": None,
            "origin": None,
            "imported_at": None,
            "reason": "index_file_not_found",
        }
        if target is None or not target.exists():
            if parquet_path and Path(parquet_path).exists() and _duckdb is not None:
                return {**info, "status": "available", "available": True, "path": str(parquet_path), "reason": None}
            return info

        try:
            conn = sqlite3.connect(f"file:{target}?mode=ro", uri=True)
            conn.row_factory = sqlite3.Row
            try:
                qc = conn.execute("PRAGMA quick_check").fetchone()
                if not qc or str(qc[0]).lower() != "ok":
                    return {**info, "status": "corrupt", "reason": "sqlite_quick_check_failed"}
                tbls = {
                    str(r[0])
                    for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
                }
                if "cnpj_local_index" not in tbls:
                    return {**info, "status": "corrupt", "reason": "missing_cnpj_local_index_table"}
                count = int(conn.execute("SELECT COUNT(*) FROM cnpj_local_index").fetchone()[0])
                meta: dict[str, str] = {}
                if "cnpj_index_meta" in tbls:
                    meta = {
                        str(r["key"]): str(r["value"])
                        for r in conn.execute("SELECT key, value FROM cnpj_index_meta").fetchall()
                    }
                regions: list[dict[str, Any]] = []
                if "cnpj_regional_coverage" in tbls:
                    regions = [
                        {
                            "region_key": str(r["region_key"]),
                            "uf": str(r["uf"]),
                            "municipality_ibge": str(r["municipality_ibge"]),
                            "municipality_name": str(r["municipality_name"] or ""),
                            "competencia": str(r["competencia"]),
                            "records_count": int(r["records_count"]),
                            "provider": str(r["provider"]),
                            "primary_origin": str(r["primary_origin"]),
                            "source_table": str(r["source_table"]),
                            "imported_at": str(r["imported_at"]),
                        }
                        for r in conn.execute(
                            "SELECT * FROM cnpj_regional_coverage ORDER BY uf, municipality_name, municipality_ibge"
                        ).fetchall()
                    ]
                latest_comp = max((rg["competencia"] for rg in regions), default=meta.get("competencia"))
                info.update(
                    {
                        "records_count": count,
                        "dataset_version": meta.get("dataset_version"),
                        "uf_scope": meta.get("uf_scope"),
                        "municipality_scope": meta.get("municipality_scope"),
                        "competencia": latest_comp,
                        "origin": meta.get("origin"),
                        "imported_at": meta.get("imported_at"),
                        "regions": regions,
                        "indexed_municipalities_count": len(regions),
                    }
                )
                if count <= 0:
                    return {**info, "status": "empty", "available": False, "reason": "index_contains_zero_records"}
                return {**info, "status": "available", "available": True, "reason": None}
            finally:
                conn.close()
        except sqlite3.Error as exc:
            return {**info, "status": "corrupt", "available": False, "reason": f"sqlite_error:{type(exc).__name__}"}

    def _connect_sqlite(self) -> sqlite3.Connection:
        assert self.db_path is not None
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_sqlite_conn(self, conn: sqlite3.Connection) -> None:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS cnpj_local_index (
                cnpj14 TEXT PRIMARY KEY,
                razao_social TEXT NOT NULL,
                nome_fantasia TEXT,
                norm_razao TEXT NOT NULL,
                norm_fantasia TEXT NOT NULL,
                cnae_principal TEXT,
                city TEXT,
                norm_city TEXT,
                state TEXT,
                municipality_ibge TEXT,
                address TEXT,
                situacao_cadastral TEXT,
                dataset_version TEXT NOT NULL,
                payload_json TEXT NOT NULL
            )
            """
        )
        cols = {str(r[1]) for r in conn.execute("PRAGMA table_info(cnpj_local_index)").fetchall()}
        if "municipality_ibge" not in cols:
            conn.execute("ALTER TABLE cnpj_local_index ADD COLUMN municipality_ibge TEXT")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_cnpj_local_loc ON cnpj_local_index(state, norm_city)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_cnpj_local_region ON cnpj_local_index(state, municipality_ibge)")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS cnpj_regional_coverage (
                region_key TEXT PRIMARY KEY,
                uf TEXT NOT NULL,
                municipality_ibge TEXT NOT NULL,
                municipality_name TEXT,
                competencia TEXT NOT NULL,
                records_count INTEGER NOT NULL,
                provider TEXT NOT NULL,
                primary_origin TEXT NOT NULL,
                source_table TEXT NOT NULL,
                imported_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS cnpj_index_meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "INSERT OR REPLACE INTO cnpj_index_meta (key, value) VALUES ('dataset_version', ?)",
            (self.dataset_version,),
        )
        conn.execute(
            "INSERT OR REPLACE INTO cnpj_index_meta (key, value) VALUES ('uf_scope', ?)",
            (self.uf_scope,),
        )
        conn.execute(
            "INSERT OR REPLACE INTO cnpj_index_meta (key, value) VALUES ('imported_at', ?)",
            (self.imported_at,),
        )

    def _init_sqlite(self) -> None:
        with self._connect_sqlite() as conn:
            self._init_sqlite_conn(conn)

    @staticmethod
    def list_regional_coverage(db_path: Path | None) -> list[dict[str, Any]]:
        """Read per-municipality coverage rows strictly read-only."""
        if db_path is None or not Path(db_path).exists():
            return []
        try:
            conn = sqlite3.connect(f"file:{Path(db_path)}?mode=ro", uri=True)
            conn.row_factory = sqlite3.Row
            try:
                tbls = {str(r[0]) for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
                if "cnpj_regional_coverage" not in tbls:
                    return []
                return [
                    dict(r)
                    for r in conn.execute(
                        "SELECT * FROM cnpj_regional_coverage ORDER BY uf, municipality_name, municipality_ibge"
                    ).fetchall()
                ]
            finally:
                conn.close()
        except sqlite3.Error:
            return []

    def has_regional_coverage(
        self,
        uf: str,
        municipality_ibge: str,
        *,
        min_competencia: str | None = None,
    ) -> dict[str, Any] | None:
        clean_uf = normalize_uf(uf)
        clean_ibge = (municipality_ibge or "").strip()
        if not clean_uf or not clean_ibge:
            return None
        for rg in self.list_regional_coverage(self.db_path):
            if rg.get("uf") == clean_uf and rg.get("municipality_ibge") == clean_ibge:
                if int(rg.get("records_count") or 0) <= 0:
                    return None
                if min_competencia and str(rg.get("competencia") or "") < min_competencia:
                    return None
                return rg
        return None

    def upsert_region_records(
        self,
        records: Iterable[CNPJRecord | dict[str, Any]],
        *,
        uf: str,
        municipality_ibge: str,
        municipality_name: str = "",
        competencia: str,
        provider: str = "bigquery_basedosdados",
        source_table: str = "basedosdados.br_rf_cnpj.estabelecimentos",
        primary_origin: str = "receita_federal",
    ) -> dict[str, Any]:
        """Atomically update one municipality while preserving every other indexed municipality."""
        if self.db_path is None:
            raise ValueError("db_path is required to publish regional CNPJ records")
        clean_uf = normalize_uf(uf)
        if not clean_uf or len(clean_uf) != 2:
            raise ValueError(f"Invalid UF: {uf!r}")
        clean_ibge = (municipality_ibge or "").strip()
        if not re.match(r"^\d{7}$", clean_ibge):
            raise ValueError(f"Invalid 7-digit IBGE municipality code: {municipality_ibge!r}")
        clean_comp = (competencia or "").strip()
        if not re.match(r"^\d{4}-\d{2}(?:-\d{2})?$", clean_comp):
            raise ValueError(f"Invalid competencia: {competencia!r}")

        deduped: dict[str, CNPJRecord] = {}
        for item in records:
            rec = item if isinstance(item, CNPJRecord) else CNPJRecord.model_validate(item)
            cnpj14 = normalize_cnpj(rec.cnpj)
            if not cnpj14 or not is_valid_cnpj(cnpj14):
                continue
            deduped[cnpj14] = rec.model_copy(
                update={
                    "cnpj": format_cnpj(cnpj14),
                    "state": clean_uf,
                    "city": rec.city or municipality_name or None,
                    "source": rec.source or provider,
                    "source_url": rec.source_url or f"bigquery://{source_table}",
                    "dataset_version": clean_comp,
                    "is_active": _is_active_status(rec.situacao_cadastral),
                }
            )
        if not deduped:
            raise ValueError("empty_or_invalid_region_batch")

        now_iso = utc_now().isoformat()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        lock_path = self.db_path.with_name(f"{self.db_path.name}.lock")
        tmp_path = self.db_path.with_name(f"{self.db_path.name}.tmp.{os.getpid()}.{uuid.uuid4().hex[:8]}")
        with _REGION_WRITE_LOCK:
            with lock_path.open("a+b") as lock_fh:
                fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)
                try:
                    if self.db_path.exists():
                        shutil.copy2(self.db_path, tmp_path)
                    conn = sqlite3.connect(str(tmp_path))
                    conn.row_factory = sqlite3.Row
                    try:
                        self._init_sqlite_conn(conn)
                        conn.execute(
                            "DELETE FROM cnpj_local_index WHERE state = ? AND municipality_ibge = ?",
                            (clean_uf, clean_ibge),
                        )
                        for cnpj14, rec in deduped.items():
                            conn.execute(
                                """
                                INSERT OR REPLACE INTO cnpj_local_index (
                                    cnpj14, razao_social, nome_fantasia, norm_razao, norm_fantasia,
                                    cnae_principal, city, norm_city, state, municipality_ibge, address,
                                    situacao_cadastral, dataset_version, payload_json
                                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                                """,
                                (
                                    cnpj14,
                                    rec.razao_social,
                                    rec.nome_fantasia,
                                    normalize_text(rec.razao_social),
                                    normalize_text(rec.nome_fantasia),
                                    rec.cnae_principal,
                                    rec.city,
                                    normalize_text(rec.city),
                                    clean_uf,
                                    clean_ibge,
                                    rec.address,
                                    rec.situacao_cadastral,
                                    clean_comp,
                                    rec.model_dump_json(),
                                ),
                            )
                        region_key = f"{clean_uf}:{clean_ibge}"
                        conn.execute(
                            """
                            INSERT OR REPLACE INTO cnpj_regional_coverage (
                                region_key, uf, municipality_ibge, municipality_name, competencia,
                                records_count, provider, primary_origin, source_table, imported_at
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                region_key,
                                clean_uf,
                                clean_ibge,
                                municipality_name.strip() or None,
                                clean_comp,
                                len(deduped),
                                provider,
                                primary_origin,
                                source_table,
                                now_iso,
                            ),
                        )
                        ufs = sorted(
                            {
                                str(r[0])
                                for r in conn.execute("SELECT DISTINCT uf FROM cnpj_regional_coverage").fetchall()
                                if r[0]
                            }
                            | {clean_uf}
                        )
                        conn.execute(
                            "INSERT OR REPLACE INTO cnpj_index_meta (key, value) VALUES ('dataset_version', ?)",
                            (clean_comp,),
                        )
                        conn.execute(
                            "INSERT OR REPLACE INTO cnpj_index_meta (key, value) VALUES ('competencia', ?)",
                            (clean_comp,),
                        )
                        conn.execute(
                            "INSERT OR REPLACE INTO cnpj_index_meta (key, value) VALUES ('origin', ?)",
                            (primary_origin,),
                        )
                        conn.execute(
                            "INSERT OR REPLACE INTO cnpj_index_meta (key, value) VALUES ('uf_scope', ?)",
                            (",".join(ufs),),
                        )
                        conn.execute(
                            "INSERT OR REPLACE INTO cnpj_index_meta (key, value) VALUES ('imported_at', ?)",
                            (now_iso,),
                        )
                        conn.commit()
                        qc = conn.execute("PRAGMA quick_check").fetchone()
                        if not qc or str(qc[0]).lower() != "ok":
                            raise RuntimeError("sqlite_quick_check_failed")
                        saved_count = int(
                            conn.execute(
                                "SELECT COUNT(*) FROM cnpj_local_index WHERE state = ? AND municipality_ibge = ?",
                                (clean_uf, clean_ibge),
                            ).fetchone()[0]
                        )
                        if saved_count <= 0:
                            raise RuntimeError("empty_region_after_publish")
                    finally:
                        conn.close()
                    os.replace(tmp_path, self.db_path)
                    self.dataset_version = clean_comp
                    self.imported_at = now_iso
                    return {
                        "region_key": f"{clean_uf}:{clean_ibge}",
                        "uf": clean_uf,
                        "municipality_ibge": clean_ibge,
                        "municipality_name": municipality_name.strip(),
                        "competencia": clean_comp,
                        "records_count": len(deduped),
                        "provider": provider,
                        "primary_origin": primary_origin,
                        "source_table": source_table,
                        "imported_at": now_iso,
                    }
                except Exception:
                    tmp_path.unlink(missing_ok=True)
                    raise
                finally:
                    fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)

    def metadata(self) -> dict[str, Any]:
        backend = "duckdb_parquet" if (self.parquet_path and _duckdb is not None) else "sqlite"
        count = 0
        if self.db_path and self.db_path.exists():
            with self._connect_sqlite() as conn:
                count = int(conn.execute("SELECT COUNT(*) FROM cnpj_local_index").fetchone()[0])
        return {
            "backend": backend,
            "dataset_version": self.dataset_version,
            "uf_scope": self.uf_scope,
            "imported_at": self.imported_at,
            "records_count": count,
        }

    def build_from_records(
        self,
        records: list[CNPJRecord | dict[str, Any]],
        *,
        dataset_version: str | None = None,
    ) -> int:
        if self.db_path is None:
            raise ValueError("db_path is required to populate SQLite local CNPJ index")
        version = dataset_version or self.dataset_version
        self.dataset_version = version
        self._init_sqlite()
        inserted = 0
        with self._connect_sqlite() as conn:
            for item in records:
                rec = item if isinstance(item, CNPJRecord) else CNPJRecord.model_validate(item)
                cnpj14 = normalize_cnpj(rec.cnpj)
                if not cnpj14 or not is_valid_cnpj(cnpj14):
                    continue
                rec = rec.model_copy(
                    update={
                        "cnpj": format_cnpj(cnpj14),
                        "source": "cnpj_local",
                        "dataset_version": version,
                        "is_active": _is_active_status(rec.situacao_cadastral),
                    }
                )
                conn.execute(
                    """
                    INSERT OR REPLACE INTO cnpj_local_index (
                        cnpj14, razao_social, nome_fantasia, norm_razao, norm_fantasia,
                        cnae_principal, city, norm_city, state, address,
                        situacao_cadastral, dataset_version, payload_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        cnpj14,
                        rec.razao_social,
                        rec.nome_fantasia,
                        normalize_text(rec.razao_social),
                        normalize_text(rec.nome_fantasia),
                        rec.cnae_principal,
                        rec.city,
                        normalize_text(rec.city),
                        normalize_uf(rec.state) or None,
                        rec.address,
                        rec.situacao_cadastral,
                        version,
                        rec.model_dump_json(),
                    ),
                )
                inserted += 1
        return inserted

    def load_jsonl(self, path: Path, *, dataset_version: str | None = None) -> int:
        items: list[dict[str, Any]] = []
        with Path(path).open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    items.append(json.loads(line))
        return self.build_from_records(items, dataset_version=dataset_version)

    def _query_parquet_duckdb(self, sql: str, params: list[Any]) -> list[CNPJRecord]:
        if _duckdb is None or self.parquet_path is None or not self.parquet_path.exists():
            return []
        con = _duckdb.connect(":memory:")
        try:
            rows = con.execute(sql, params).fetchall()
            cols = [desc[0] for desc in con.description]
            out: list[CNPJRecord] = []
            for row in rows:
                d = dict(zip(cols, row))
                d.setdefault("source", "cnpj_local")
                d.setdefault("dataset_version", self.dataset_version)
                out.append(CNPJRecord.model_validate(d))
            return out
        finally:
            con.close()

    def lookup_by_cnpj(self, raw_cnpj: str) -> CNPJRecord | None:
        cnpj14 = normalize_cnpj(raw_cnpj)
        if not cnpj14 or not is_valid_cnpj(cnpj14):
            return None
        if self.parquet_path and _duckdb is not None and self.parquet_path.exists():
            rows = self._query_parquet_duckdb(
                f"SELECT * FROM read_parquet(?) WHERE regexp_replace(cnpj, '[^0-9]', '', 'g') = ? LIMIT 1",
                [str(self.parquet_path), cnpj14],
            )
            if rows:
                return rows[0]
        if self.db_path and self.db_path.exists():
            with self._connect_sqlite() as conn:
                row = conn.execute(
                    "SELECT payload_json FROM cnpj_local_index WHERE cnpj14 = ?", (cnpj14,)
                ).fetchone()
                if row:
                    return CNPJRecord.model_validate_json(row["payload_json"])
        return None

    def search_by_name_location(
        self,
        name: str,
        *,
        city: str = "",
        state: str = "",
        cnae: str = "",
        address: str = "",
        category: str = "",
        limit: int = 10,
    ) -> list[CNPJRecord]:
        cleaned_name = _strip_city_and_subtitle(name, city)
        norm_name = normalize_company_name(cleaned_name)
        norm_city = normalize_text(city)
        city_tokens = set(norm_city.split()) if norm_city else set()
        tokens = [t for t in norm_name.tokens if len(t) >= 3 and t not in city_tokens]
        if not tokens:
            tokens = [t for t in normalize_company_name(name).tokens if len(t) >= 3]
        uf = normalize_uf(state)
        cnae_digits = re_digits(cnae) or _CATEGORY_CNAE_PREFIXES.get(normalize_category(category) or "", "")
        addr_num = normalize_address(address).number if address else ""

        if self.parquet_path and _duckdb is not None and self.parquet_path.exists():
            clauses = ["1=1"]
            params: list[Any] = [str(self.parquet_path)]
            if uf:
                clauses.append("upper(coalesce(state, '')) = ?")
                params.append(uf)
            if norm_city:
                clauses.append("lower(coalesce(city, '')) LIKE ?")
                params.append(f"%{norm_city}%")
            if tokens:
                clauses.append(
                    "(" + " OR ".join("lower(coalesce(razao_social,'') || ' ' || coalesce(nome_fantasia,'')) LIKE ?" for _ in tokens[:3]) + ")"
                )
                for t in tokens[:3]:
                    params.append(f"%{t}%")
            params.append(limit)
            return self._query_parquet_duckdb(
                f"SELECT * FROM read_parquet(?) WHERE {' AND '.join(clauses)} LIMIT ?",
                params,
            )

        if not self.db_path or not self.db_path.exists():
            return []

        clauses = ["1=1"]
        params = []
        if uf:
            clauses.append("state = ?")
            params.append(uf)
        if norm_city:
            clauses.append("norm_city = ?")
            params.append(norm_city)
        if cnae:
            clauses.append("cnae_principal LIKE ?")
            params.append(f"{re_digits(cnae)}%")
        if tokens:
            token_sql = " OR ".join(
                "(norm_razao LIKE ? OR norm_fantasia LIKE ?)" for _ in tokens[:3]
            )
            clauses.append(f"({token_sql})")
            for tok in tokens[:3]:
                like = f"%{tok}%"
                params.extend([like, like])

        order_parts: list[str] = []
        order_params: list[Any] = []
        if addr_num:
            order_parts.append("CASE WHEN address LIKE ? THEN 0 ELSE 1 END")
            order_params.append(f"%, {addr_num}%")
        if len(tokens) >= 2:
            match_expr = " + ".join(
                "CASE WHEN (norm_razao LIKE ? OR norm_fantasia LIKE ?) THEN 1 ELSE 0 END" for _ in tokens[:3]
            )
            order_parts.append(f"({match_expr}) DESC")
            for tok in tokens[:3]:
                like = f"%{tok}%"
                order_params.extend([like, like])
        if cnae_digits:
            order_parts.append("CASE WHEN cnae_principal LIKE ? THEN 0 ELSE 1 END")
            order_params.append(f"{cnae_digits}%")
        order_parts.append("CASE WHEN upper(coalesce(situacao_cadastral,'')) IN ('ATIVA','02','2') THEN 0 ELSE 1 END")

        eff_limit = max(1, min(limit, 50))
        sql = (
            f"SELECT payload_json FROM cnpj_local_index WHERE {' AND '.join(clauses)} "
            f"ORDER BY {', '.join(order_parts)} LIMIT ?"
        )
        all_params = [*params, *order_params, eff_limit]
        with self._connect_sqlite() as conn:
            rows = conn.execute(sql, tuple(all_params)).fetchall()
            return [CNPJRecord.model_validate_json(r["payload_json"]) for r in rows]


_CATEGORY_CNAE_PREFIXES: dict[str, str] = {
    "dentistry": "8630",
    "healthcare": "8630",
    "pharmacy": "4771",
    "food_service": "5611",
    "fitness": "9313",
    "legal": "6911",
    "accounting": "6920",
    "beauty": "9602",
}


def _strip_city_and_subtitle(name: str, city: str = "") -> str:
    """Strip marketing subtitle after ' - ' and city tokens for fair trade/legal name comparison."""
    head = (name or "").split(" - ", 1)[0].strip() or (name or "")
    norm_city_tokens = set(normalize_text(city).split()) if city else set()
    if not norm_city_tokens:
        return head
    kept = [tok for tok in normalize_text(head).split() if tok not in norm_city_tokens]
    return " ".join(kept) if kept else head


def re_digits(text: str) -> str:
    return "".join(ch for ch in text if ch.isdigit())


class CNPJIntelligenceService:
    """Discover and verify CNPJ registrations without guessing financial or headcount facts."""

    def __init__(
        self,
        *,
        local_index: LocalCNPJIndex | None = None,
        remote_provider: BrasilAPICNPJProvider | None = None,
    ) -> None:
        self.local_index = local_index
        self.remote_provider = remote_provider

    @staticmethod
    def verify_cnpj_match(
        candidate: EntityCandidate, record: CNPJRecord
    ) -> tuple[bool, float, list[str]]:
        """Validate whether a CNPJRecord belongs to candidate before associating."""
        reasons: list[str] = []
        if candidate.cnpj:
            c14 = normalize_cnpj(candidate.cnpj)
            r14 = normalize_cnpj(record.cnpj)
            if c14 and r14 and c14 == r14:
                return True, 0.99, ["cnpj_explicit_match"]

        cand_state = normalize_uf(candidate.state)
        rec_state = normalize_uf(record.state)
        if cand_state and rec_state and cand_state != rec_state:
            return False, 0.0, ["state_mismatch"]

        cand_city = normalize_text(candidate.city)
        rec_city = normalize_text(record.city)
        if cand_city and rec_city and cand_city != rec_city:
            return False, 0.0, ["city_mismatch"]

        cand_variants = [normalize_company_name(candidate.name)]
        stripped_cand = _strip_city_and_subtitle(candidate.name, candidate.city or "")
        if stripped_cand:
            cand_variants.append(normalize_company_name(stripped_cand))
        rec_names = []
        for n in (record.nome_fantasia, record.razao_social):
            if not n:
                continue
            rec_names.append(normalize_company_name(n))
            stripped_rn = _strip_city_and_subtitle(n, record.city or candidate.city or "")
            if stripped_rn:
                rec_names.append(normalize_company_name(stripped_rn))

        name_score = 0.0
        for cn in cand_variants:
            for rn in rec_names:
                brand_sim = max(
                    fuzzy_token_sort_ratio(cn.brand_core, rn.brand_core),
                    fuzzy_token_set_ratio(cn.brand_core, rn.brand_core),
                ) / 100.0
                core_sim = max(
                    fuzzy_token_sort_ratio(cn.core, rn.core),
                    fuzzy_token_set_ratio(cn.core, rn.core),
                ) / 100.0
                name_score = max(name_score, brand_sim, core_sim)

        if name_score < 0.72:
            return False, round(name_score * 0.5, 3), ["insufficient_name_similarity"]
        reasons.append("name_match")

        score = 0.55 * name_score
        if cand_city and rec_city and cand_city == rec_city:
            score += 0.25
            reasons.append("city_match")

        cnae_prefix = _CATEGORY_CNAE_PREFIXES.get(normalize_category(candidate.category) or "", "")
        if cnae_prefix and record.cnae_principal and re_digits(record.cnae_principal).startswith(cnae_prefix):
            score += 0.08
            reasons.append("cnae_segment_match")

        if candidate.address and record.address:
            a1 = normalize_address(candidate.address)
            a2 = normalize_address(record.address)
            if a1.street and a2.street:
                street_sim = fuzzy_token_sort_ratio(a1.street, a2.street) / 100.0
                street_set_sim = fuzzy_token_set_ratio(a1.street, a2.street) / 100.0
                numbers_match = bool(a1.number and a2.number and a1.number == a2.number)
                if (street_sim >= 0.80 or (street_set_sim >= 0.80 and numbers_match)) and (
                    not a1.number or not a2.number or a1.number == a2.number
                ):
                    score += 0.20
                    reasons.append("address_match")
                elif street_set_sim < 0.50 or (a1.number and a2.number and a1.number != a2.number):
                    score -= 0.25
                    reasons.append("address_mismatch")

        score = round(max(0.0, min(0.98, score)), 3)
        return score >= 0.72, score, reasons

    def discover_and_verify(
        self,
        candidate: EntityCandidate,
        *,
        existing_attributes: dict[str, FieldAttribute] | None = None,
    ) -> CNPJDiscoveryResult:
        """Discover CNPJ locally (zero tokens) or via public APIs, rejecting ambiguous matches."""
        attrs: dict[str, FieldAttribute] = dict(existing_attributes or {})
        candidates_found: list[CNPJRecord] = []

        if candidate.cnpj:
            valid_cnpj14 = normalize_cnpj(candidate.cnpj)
            if valid_cnpj14 and is_valid_cnpj(valid_cnpj14):
                rec = self.local_index.lookup_by_cnpj(valid_cnpj14) if self.local_index else None
                # Only consult remote API when we have a valid CNPJ and local index missed or lacks key fields.
                local_incomplete = rec is not None and (
                    not rec.razao_social
                    or rec.capital_social is None
                    or not rec.cnae_principal
                    or not rec.porte_cadastral
                    or not rec.situacao_cadastral
                )
                if (rec is None or local_incomplete) and self.remote_provider is not None:
                    remote_rec = self.remote_provider.lookup(valid_cnpj14)
                    if remote_rec is not None:
                        candidates_found.append(remote_rec)
                if rec is not None:
                    candidates_found.append(rec)

        if not candidates_found and self.local_index is not None:
            candidates_found.extend(
                self.local_index.search_by_name_location(
                    candidate.name,
                    city=candidate.city or "",
                    state=candidate.state or "",
                    address=candidate.address or "",
                    category=candidate.category or "",
                    limit=25,
                )
            )

        scored: list[tuple[CNPJRecord, float, list[str]]] = []
        for rec in candidates_found:
            ok, sc, reasons = self.verify_cnpj_match(candidate, rec)
            if ok:
                scored.append((rec, sc, reasons))

        if not scored:
            attrs["cnpj"] = record_not_found(
                attrs.get("cnpj"),
                "cnpj",
                source="cnpj_local" if self.local_index else "brasilapi",
                method="cnpj_registry",
            )
            return CNPJDiscoveryResult(
                matched=False,
                candidates=candidates_found,
                field_attributes=attrs,
                llm_tokens_used=0,
            )

        scored.sort(key=lambda x: (x[1], 1 if _is_active_status(x[0].situacao_cadastral) else 0), reverse=True)
        # Prefer an active successor over an inactive/BAIXADA legacy registration ONLY when corroborated by address_match.
        if (
            len(scored) >= 2
            and scored[0][0].cnpj != scored[1][0].cnpj
            and (scored[0][1] - scored[1][1]) < 0.12
        ):
            top_active = _is_active_status(scored[0][0].situacao_cadastral)
            second_active = _is_active_status(scored[1][0].situacao_cadastral)
            top_addr = "address_match" in scored[0][2]
            second_addr = "address_match" in scored[1][2]
            if not top_active and second_active and second_addr:
                scored[0], scored[1] = scored[1], scored[0]
            elif not (top_active and not second_active and top_addr):
                # Ambiguity check: preserve fail-closed rejection when active status isn't corroborated by address.
                conflicts = [
                    FieldConflict(
                        value=rec.cnpj,
                        normalized_value=normalize_cnpj(rec.cnpj),
                        evidence=[
                            FieldEvidence(
                                source=rec.source,
                                provenance_family="receita_federal",
                                reference_date=rec.dataset_version,
                                source_url=rec.source_url,
                                method="cnpj_registry",
                                observed_value=rec.cnpj,
                                match_score=sc,
                                source_reliability=SOURCE_RELIABILITY.get(rec.source, 0.9),
                            )
                        ],
                    )
                    for rec, sc, _ in scored[:2]
                ]
                attrs["cnpj"] = FieldAttribute(
                    field="cnpj",
                    value=None,
                    status=FieldStatus.CONFLICTING,
                    confidence=0.35,
                    conflicts=conflicts,
                    checked_sources=[scored[0][0].source],
                )
                return CNPJDiscoveryResult(
                    matched=False,
                    ambiguous=True,
                    candidates=[s[0] for s in scored],
                    confidence=scored[0][1],
                    reasons=["ambiguous_cnpj_candidates"],
                    field_attributes=attrs,
                    llm_tokens_used=0,
                )

        winner, win_score, win_reasons = scored[0]
        src = winner.source or "cnpj_local"
        rel = SOURCE_RELIABILITY.get(src, 0.94)

        def _merge(field: str, val: Any, verified: bool = True) -> None:
            if val is None or val == "" or val == []:
                return
            attrs[field] = merge_field_evidence(
                attrs.get(field),
                field,
                val,
                FieldEvidence(
                    source=src,
                    provenance_family="receita_federal",
                    reference_date=winner.dataset_version,
                    source_url=winner.source_url,
                    method="cnpj_registry",
                    observed_value=val,
                    match_score=win_score,
                    source_reliability=rel,
                ),
                verified=verified,
            )

        _merge("cnpj", winner.cnpj)
        _merge("legal_name", winner.razao_social)
        _merge("trade_name", winner.nome_fantasia)
        _merge("cnae_main", winner.cnae_principal)
        _merge("company_size", winner.porte_cadastral)
        _merge("legal_nature", winner.natureza_juridica)
        _merge("share_capital", winner.capital_social)
        _merge("registration_status", winner.situacao_cadastral)
        _merge("founded_at", winner.data_abertura)
        _merge("partners", winner.quadro_societario)
        if winner.phone:
            _merge("rfb_phone", winner.phone)
            if not (attrs.get("phone") and attrs["phone"].value):
                _merge("phone", winner.phone)
        if winner.opcao_mei is True:
            _merge("tax_regime", "MEI")
        elif winner.opcao_simples is True:
            _merge("tax_regime", "Simples Nacional")
        elif winner.opcao_simples is False:
            _merge("tax_regime", "Regime Normal")
        # Never infer revenue from capital_social or employee count from porte_cadastral.

        return CNPJDiscoveryResult(
            matched=True,
            ambiguous=False,
            record=winner,
            candidates=[s[0] for s in scored],
            confidence=win_score,
            reasons=win_reasons,
            field_attributes=attrs,
            llm_tokens_used=0,
        )
