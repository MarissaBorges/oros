"""Local CNPJ intelligence index (DuckDB/Parquet or SQLite/JSONL) and matching service."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from pydantic import Field

from backend.contracts.common import BaseContract, utc_now
from backend.spector.business.entity_resolution import EntityCandidate
from backend.spector.business.evidence import (
    SOURCE_RELIABILITY,
    merge_field_evidence,
    record_not_found,
)
from backend.spector.business.normalization import (
    fuzzy_token_set_ratio,
    fuzzy_token_sort_ratio,
    normalize_address,
    normalize_company_name,
    normalize_text,
)
from backend.spector.business.schemas import FieldAttribute, FieldConflict, FieldEvidence, FieldStatus
from backend.spector.enrichment import format_cnpj, is_valid_cnpj, normalize_cnpj, normalize_uf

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
    ) -> None:
        self.db_path = Path(db_path) if db_path else None
        self.parquet_path = Path(parquet_path) if parquet_path else None
        self.dataset_version = dataset_version
        self.uf_scope = normalize_uf(uf_scope) or uf_scope
        self.imported_at: str = utc_now().isoformat()
        if self.db_path is not None:
            self._init_sqlite()

    def _connect_sqlite(self) -> sqlite3.Connection:
        assert self.db_path is not None
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_sqlite(self) -> None:
        with self._connect_sqlite() as conn:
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
                    address TEXT,
                    situacao_cadastral TEXT,
                    dataset_version TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_cnpj_local_loc ON cnpj_local_index(state, norm_city)")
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
        limit: int = 10,
    ) -> list[CNPJRecord]:
        norm_name = normalize_company_name(name)
        tokens = [t for t in norm_name.tokens if len(t) >= 3]
        norm_city = normalize_text(city)
        uf = normalize_uf(state)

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

        sql = f"SELECT payload_json FROM cnpj_local_index WHERE {' AND '.join(clauses)} LIMIT ?"
        params.append(max(1, min(limit, 50)))
        with self._connect_sqlite() as conn:
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [CNPJRecord.model_validate_json(r["payload_json"]) for r in rows]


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

        cand_name = normalize_company_name(candidate.name)
        rec_names = [
            normalize_company_name(n)
            for n in (record.nome_fantasia, record.razao_social)
            if n
        ]
        name_score = 0.0
        for rn in rec_names:
            brand_sim = max(
                fuzzy_token_sort_ratio(cand_name.brand_core, rn.brand_core),
                fuzzy_token_set_ratio(cand_name.brand_core, rn.brand_core),
            ) / 100.0
            core_sim = max(
                fuzzy_token_sort_ratio(cand_name.core, rn.core),
                fuzzy_token_set_ratio(cand_name.core, rn.core),
            ) / 100.0
            name_score = max(name_score, brand_sim, core_sim)

        if name_score < 0.72:
            return False, round(name_score * 0.5, 3), ["insufficient_name_similarity"]
        reasons.append("name_match")

        score = 0.55 * name_score
        if cand_city and rec_city and cand_city == rec_city:
            score += 0.25
            reasons.append("city_match")

        if candidate.address and record.address:
            a1 = normalize_address(candidate.address)
            a2 = normalize_address(record.address)
            if a1.street and a2.street:
                street_sim = fuzzy_token_sort_ratio(a1.street, a2.street) / 100.0
                if street_sim >= 0.80 and (not a1.number or not a2.number or a1.number == a2.number):
                    score += 0.20
                    reasons.append("address_match")
                elif street_sim < 0.50 or (a1.number and a2.number and a1.number != a2.number):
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
            rec = self.local_index.lookup_by_cnpj(candidate.cnpj) if self.local_index else None
            if rec is None and self.remote_provider is not None:
                rec = self.remote_provider.lookup(candidate.cnpj)
            if rec is not None:
                candidates_found.append(rec)

        if not candidates_found and self.local_index is not None:
            candidates_found.extend(
                self.local_index.search_by_name_location(
                    candidate.name,
                    city=candidate.city or "",
                    state=candidate.state or "",
                    limit=10,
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

        scored.sort(key=lambda x: x[1], reverse=True)
        # Ambiguity check: two distinct CNPJs scoring closely must not auto-associate
        if len(scored) >= 2 and scored[0][0].cnpj != scored[1][0].cnpj and (scored[0][1] - scored[1][1]) < 0.12:
            conflicts = [
                FieldConflict(
                    value=rec.cnpj,
                    normalized_value=normalize_cnpj(rec.cnpj),
                    evidence=[
                        FieldEvidence(
                            source=rec.source,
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
