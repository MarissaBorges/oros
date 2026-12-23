"""Transactional repositories for Spector's structured commercial records."""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from backend.contracts.common import make_id, utc_now
from backend.infrastructure.persistence.database import SQLiteDatabase

from . import models

if TYPE_CHECKING:
    from .business.opportunity_intelligence import QualifiedOpportunityReport
    from .business.pain_intelligence import PainIntelligenceReport
    from .business.pricing_engine import PricingReport
    from .business.research_controller import CompetitiveIntelligence


TABLES: dict[type[models.Entity], str] = {
    models.Campaign: "spector_campaign",
    models.Company: "spector_company",
    models.Contact: "spector_contact",
    models.Evidence: "spector_evidence",
    models.ProblemHypothesis: "spector_problem_hypothesis",
    models.LeadQualification: "spector_lead_qualification",
    models.OutreachDraft: "spector_outreach_draft",
    models.Conversation: "spector_conversation",
    models.ConversationMessage: "spector_conversation_message",
    models.Handoff: "spector_handoff",
    models.Service: "spector_service",
    models.ServiceVersion: "spector_service_version",
}

JSON_FIELDS = {
    "target_business_types", "target_profile", "configuration", "social_profiles",
    "missing_information", "personalization_context", "current_agent_state", "metadata",
    "problems_solved", "benefits", "deliverables", "requirements", "limitations",
    "case_studies", "sales_arguments", "objections", "responses_to_objections",
    "keywords", "snapshot", "partners", "enrichment_sources", "field_attributes",
}
LINKS = {models.Campaign: ("service_ids", "spector_campaign_service", "campaign_id", "service_id"),
         models.ProblemHypothesis: ("supporting_evidence", "spector_hypothesis_evidence", "hypothesis_id", "evidence_id")}


def _document_key(value: str | None) -> str | None:
    if not value:
        return None
    key = re.sub(r"[^A-Za-z0-9]", "", value).upper()
    if len(key) < 5:
        raise ValueError("Document number is too short for deduplication")
    return key


def _domain(value: str | None) -> str | None:
    if not value:
        return None
    parsed = urlsplit(value if "://" in value else "https://" + value)
    if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username:
        raise ValueError("Invalid company website")
    host = parsed.hostname.lower().rstrip(".")
    if host.startswith("www."):
        host = host[4:]
    return host.encode("idna").decode("ascii")


class SpectorRepository:
    def __init__(self, db: SQLiteDatabase) -> None:
        self.db = db

    @staticmethod
    def _table(record_type: type[models.Entity]) -> str:
        try:
            return TABLES[record_type]
        except KeyError as exc:
            raise ValueError("Unsupported Spector record type") from exc

    def _validate_links(self, conn: sqlite3.Connection, record: models.Record) -> None:
        if isinstance(record, models.Contact) and record.source_id:
            source = conn.execute("SELECT company_id FROM spector_evidence WHERE id=?", (record.source_id,)).fetchone()
            if source is None or source["company_id"] != record.company_id:
                raise ValueError("Contact source must belong to the same company")
        if isinstance(record, models.ProblemHypothesis):
            for evidence_id in record.supporting_evidence:
                source = conn.execute("SELECT company_id,campaign_id FROM spector_evidence WHERE id=?", (evidence_id,)).fetchone()
                if source is None or source["company_id"] != record.company_id or source["campaign_id"] != record.campaign_id:
                    raise ValueError("Hypothesis evidence must match company and campaign")
            if record.verification_status == "verified" and not record.supporting_evidence:
                raise ValueError("Verified hypothesis requires supporting evidence")
        if isinstance(record, (models.OutreachDraft, models.Conversation)) and record.contact_id:
            contact = conn.execute("SELECT company_id FROM spector_contact WHERE id=?", (record.contact_id,)).fetchone()
            if contact is None or contact["company_id"] != record.company_id:
                raise ValueError("Contact must belong to the same company")
        if isinstance(record, models.OutreachDraft):
            if record.approval_status == "approved" or record.sent_at or record.approved_by or record.approved_at:
                raise ValueError("Approval and sending require a governed F13/F14 flow")
            if record.problem_hypothesis_id:
                hypothesis = conn.execute("SELECT company_id,campaign_id FROM spector_problem_hypothesis WHERE id=?", (record.problem_hypothesis_id,)).fetchone()
                if hypothesis is None or (hypothesis["company_id"], hypothesis["campaign_id"]) != (record.company_id, record.campaign_id):
                    raise ValueError("Draft hypothesis must match company and campaign")

    def save(self, record: models.Record, *, expected_version: int | None = None) -> models.Record:
        record_type = type(record)
        table = self._table(record_type)
        data = record.model_dump(mode="json")
        link = LINKS.get(record_type)
        if link:
            data.pop(link[0])
        if isinstance(record, models.Company):
            from .business.evidence import filter_persistable_attributes

            data["document_key"] = _document_key(record.document_number)
            data["website_domain"] = _domain(record.website)
            data["field_attributes"] = filter_persistable_attributes(data.get("field_attributes") or {})
        for field in JSON_FIELDS & data.keys():
            data[field + "_json"] = json.dumps(data.pop(field), ensure_ascii=False, sort_keys=True)
        with self.db.transaction() as conn:
            self._validate_links(conn, record)
            exists = conn.execute(f"SELECT created_at FROM {table} WHERE id=?", (record.id,)).fetchone()
            if expected_version is not None:
                if not isinstance(record, models.Service) or expected_version < 1:
                    raise ValueError("Expected version applies only to existing services")
                current = conn.execute("SELECT COALESCE(MAX(version),0) FROM spector_service_version WHERE service_id=?",
                                       (record.id,)).fetchone()[0]
                if not exists or current != expected_version:
                    raise ValueError("Service version conflict")
            if exists:
                if record_type in (models.ConversationMessage, models.ServiceVersion):
                    raise ValueError("Append-only Spector record cannot be updated")
                data["created_at"] = exists["created_at"]
                if "updated_at" in data:
                    data["updated_at"] = utc_now().isoformat()
                assignments = ",".join(f"{key}=?" for key in data if key != "id")
                conn.execute(f"UPDATE {table} SET {assignments} WHERE id=?",
                             (*[value for key, value in data.items() if key != "id"], record.id))
                action = "updated"
            else:
                columns = ",".join(data)
                placeholders = ",".join("?" for _ in data)
                conn.execute(f"INSERT INTO {table} ({columns}) VALUES ({placeholders})", tuple(data.values()))
                action = "created"
            if link:
                field, link_table, owner_col, target_col = link
                conn.execute(f"DELETE FROM {link_table} WHERE {owner_col}=?", (record.id,))
                conn.executemany(f"INSERT INTO {link_table} ({owner_col},{target_col}) VALUES (?,?)",
                                 [(record.id, target_id) for target_id in dict.fromkeys(getattr(record, field))])
            snapshot = self._get_in_conn(conn, record_type, record.id)
            assert snapshot is not None
            conn.execute("INSERT INTO spector_record_history (entity_type,entity_id,action,snapshot_json,changed_at) VALUES (?,?,?,?,?)",
                         (record_type.__name__, record.id, action, snapshot.model_dump_json(), utc_now().isoformat()))
            if isinstance(record, models.Service):
                version = conn.execute("SELECT COALESCE(MAX(version),0)+1 FROM spector_service_version WHERE service_id=?", (record.id,)).fetchone()[0]
                conn.execute("INSERT INTO spector_service_version (id,service_id,version,snapshot_json,change_description,created_at) VALUES (?,?,?,?,?,?)",
                             (make_id("spv"), record.id, version, snapshot.model_dump_json(), action, utc_now().isoformat()))
        return snapshot

    def _get_in_conn(self, conn: sqlite3.Connection, record_type: type[models.Entity], record_id: str) -> models.Record | None:
        table = self._table(record_type)
        row = conn.execute(f"SELECT * FROM {table} WHERE id=?", (record_id,)).fetchone()
        if row is None:
            return None
        payload = {}
        for field in record_type.model_fields:
            if field in JSON_FIELDS:
                raw_json = row[field + "_json"] if (field + "_json") in row.keys() else None
                default_val = "{}" if field in ("target_profile", "configuration", "social_profiles", "personalization_context", "current_agent_state", "metadata", "snapshot", "field_attributes") else "[]"
                payload[field] = json.loads(raw_json or default_val)
            elif field in LINKS.get(record_type, ())[:1]:
                _, link_table, owner_col, target_col = LINKS[record_type]
                payload[field] = [r[0] for r in conn.execute(f"SELECT {target_col} FROM {link_table} WHERE {owner_col}=? ORDER BY {target_col}", (record_id,))]
            else:
                payload[field] = row[field]
        return record_type.model_validate(payload)

    def get(self, record_type: type[models.Entity], record_id: str) -> models.Record | None:
        with self.db.connect() as conn:
            return self._get_in_conn(conn, record_type, record_id)

    def list(self, record_type: type[models.Entity], *, parent_field: str | None = None,
             parent_id: str | None = None, limit: int = 100) -> list[models.Record]:
        table = self._table(record_type)
        if not 1 <= limit <= 1000:
            raise ValueError("Invalid list limit")
        if parent_field and (parent_field not in record_type.model_fields or parent_field not in
                             {"company_id", "campaign_id", "conversation_id", "service_id"}):
            raise ValueError("Invalid parent filter")
        if bool(parent_field) != bool(parent_id):
            raise ValueError("Parent field and ID must be provided together")
        where = f"WHERE {parent_field}=?" if parent_field else ""
        params = (parent_id, limit) if parent_field else (limit,)
        with self.db.connect() as conn:
            rows = conn.execute(f"SELECT id FROM {table} {where} ORDER BY created_at DESC,id LIMIT ?", params).fetchall()
            return [record for row in rows if (record := self._get_in_conn(conn, record_type, row["id"])) is not None]

    def history(self, record_type: type[models.Entity], record_id: str) -> list[dict[str, Any]]:
        self._table(record_type)
        with self.db.connect() as conn:
            rows = conn.execute("SELECT action,snapshot_json,changed_at FROM spector_record_history WHERE entity_type=? AND entity_id=? ORDER BY id",
                                (record_type.__name__, record_id)).fetchall()
        return [{"action": row["action"], "snapshot": json.loads(row["snapshot_json"]),
                 "changed_at": row["changed_at"]} for row in rows]

    def find_company(self, *, document_number: str | None = None, website: str | None = None) -> models.Company | None:
        key = _document_key(document_number)
        domain = _domain(website)
        if not key and not domain:
            raise ValueError("Reliable company identifier required")
        with self.db.connect() as conn:
            document_row = conn.execute("SELECT id FROM spector_company WHERE document_key=?", (key,)).fetchone() if key else None
            domain_row = conn.execute("SELECT id FROM spector_company WHERE website_domain=?", (domain,)).fetchone() if domain else None
            if document_row and domain_row and document_row["id"] != domain_row["id"]:
                raise ValueError("Document and domain identify different companies")
            row = document_row or domain_row
            return self._get_in_conn(conn, models.Company, row["id"]) if row else None

    def company_candidates(self, *, legal_name: str, city: str, state: str,
                           country: str) -> list[models.Company]:
        """Find exact name/location candidates for human review, without auto-merging."""
        parts = [legal_name.strip(), city.strip(), state.strip(), country.strip()]
        if not all(parts):
            raise ValueError("Name and full location are required for candidate lookup")
        with self.db.connect() as conn:
            rows = conn.execute("""
                SELECT id FROM spector_company
                WHERE lower(trim(legal_name))=lower(?) AND lower(trim(city))=lower(?)
                  AND lower(trim(state))=lower(?) AND lower(trim(country))=lower(?)
                ORDER BY created_at,id LIMIT 100
            """, tuple(parts)).fetchall()
            return [candidate for row in rows
                    if (candidate := self._get_in_conn(conn, models.Company, row["id"])) is not None]

    def link_company(self, campaign_id: str, company_id: str) -> bool:
        """Attach an identified company to a campaign without duplicating it."""
        with self.db.transaction() as conn:
            inserted = conn.execute("""
                INSERT OR IGNORE INTO spector_campaign_company (campaign_id,company_id,discovered_at)
                VALUES (?,?,?)
            """, (campaign_id, company_id, utc_now().isoformat()))
            return inserted.rowcount == 1

    def campaign_companies(self, campaign_id: str) -> list[models.Company]:
        with self.db.connect() as conn:
            rows = conn.execute("SELECT company_id FROM spector_campaign_company WHERE campaign_id=? ORDER BY discovered_at,company_id",
                                (campaign_id,)).fetchall()
            return [company for row in rows
                    if (company := self._get_in_conn(conn, models.Company, row["company_id"])) is not None]

    # ------------------------------------------------------------------
    # v030 additive Opportunity Intelligence persistence helpers
    # ------------------------------------------------------------------

    def save_investigation_session(
        self,
        session_id: str,
        *,
        query: str,
        city: str = "",
        state: str = "",
        status: str,
        provider_status: dict[str, Any] | None = None,
        metrics: dict[str, Any] | None = None,
    ) -> None:
        now_iso = utc_now().isoformat()
        with self.db.transaction() as conn:
            existing = conn.execute(
                "SELECT created_at FROM spector_investigation_session WHERE session_id=?",
                (session_id,),
            ).fetchone()
            created_at = existing["created_at"] if existing is not None else now_iso
            conn.execute(
                """INSERT OR REPLACE INTO spector_investigation_session
                   (session_id, query, city, state, status, provider_status_json, metrics_json, created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (
                    session_id,
                    query,
                    city,
                    state,
                    status,
                    json.dumps(provider_status or {}, ensure_ascii=False, sort_keys=True),
                    json.dumps(metrics or {}, ensure_ascii=False, sort_keys=True),
                    created_at,
                    now_iso,
                ),
            )

    def save_pain_intelligence(
        self,
        company_id: str,
        session_id: str | None,
        report: PainIntelligenceReport,
    ) -> None:
        with self.db.transaction() as conn:
            if session_id is None:
                conn.execute(
                    "DELETE FROM spector_pain_report WHERE company_id=? AND session_id IS NULL",
                    (company_id,),
                )
                conn.execute(
                    "DELETE FROM spector_pain_cluster WHERE company_id=? AND session_id IS NULL",
                    (company_id,),
                )
            else:
                conn.execute(
                    "DELETE FROM spector_pain_report WHERE company_id=? AND session_id=?",
                    (company_id, session_id),
                )
                conn.execute(
                    "DELETE FROM spector_pain_cluster WHERE company_id=? AND session_id=?",
                    (company_id, session_id),
                )

            # ToS-safe rule: persist raw report text ONLY for persistable sources (never raw google_places reviews).
            from .business.evidence import is_source_persistable

            for r in report.reports:
                if not is_source_persistable(r.source):
                    continue
                conn.execute(
                    """INSERT INTO spector_pain_report
                       (id, company_id, session_id, source, source_url, author_hash, rating, published_at,
                        raw_text_excerpt, content_hash, is_negative, dedup_group_id, platform_bias_weight, created_at)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        r.id,
                        company_id,
                        session_id,
                        r.source,
                        r.source_url,
                        None,  # PII minimization: do not persist pseudonymous author identifiers
                        r.rating,
                        r.published_at,
                        r.raw_text_excerpt,
                        r.content_hash,
                        1 if r.is_negative else 0,
                        r.dedup_group_id,
                        r.platform_bias_weight,
                        r.created_at,
                    ),
                )

            for c in report.clusters:
                conn.execute(
                    """INSERT INTO spector_pain_cluster
                       (id, company_id, session_id, pain_key, title, category, report_count, negative_count,
                        frequency_score, recency_score, severity_score, temporal_recurrence_score,
                        corroboration_score, resolution_status, tech_feasibility_score, confidence_score,
                        solvable_by_portfolio, sources_json, evidence_ids_json, created_at)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        c.id,
                        company_id,
                        session_id,
                        c.pain_key,
                        c.title,
                        c.category,
                        c.report_count,
                        c.negative_count,
                        c.frequency_score,
                        c.recency_score,
                        c.severity_score,
                        c.temporal_recurrence_score,
                        c.corroboration_score,
                        c.resolution_status,
                        c.tech_feasibility_score,
                        c.confidence_score,
                        1 if c.solvable_by_portfolio else 0,
                        json.dumps(c.sources, ensure_ascii=False, sort_keys=True),
                        json.dumps(c.evidence_ids, ensure_ascii=False),
                        c.created_at,
                    ),
                )

    def list_pain_clusters(self, company_id: str, *, session_id: str | None = None) -> list[dict[str, Any]]:
        with self.db.connect() as conn:
            if session_id is None:
                rows = conn.execute(
                    "SELECT * FROM spector_pain_cluster WHERE company_id=? ORDER BY solvable_by_portfolio DESC, confidence_score DESC",
                    (company_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM spector_pain_cluster WHERE company_id=? AND session_id=? ORDER BY solvable_by_portfolio DESC, confidence_score DESC",
                    (company_id, session_id),
                ).fetchall()
        return [
            {
                "id": row["id"],
                "company_id": row["company_id"],
                "session_id": row["session_id"],
                "pain_key": row["pain_key"],
                "title": row["title"],
                "category": row["category"],
                "report_count": row["report_count"],
                "negative_count": row["negative_count"],
                "frequency_score": row["frequency_score"],
                "recency_score": row["recency_score"],
                "severity_score": row["severity_score"],
                "temporal_recurrence_score": row["temporal_recurrence_score"],
                "corroboration_score": row["corroboration_score"],
                "resolution_status": row["resolution_status"],
                "tech_feasibility_score": row["tech_feasibility_score"],
                "confidence_score": row["confidence_score"],
                "solvable_by_portfolio": bool(row["solvable_by_portfolio"]),
                "sources": json.loads(row["sources_json"] or "{}"),
                "evidence_ids": json.loads(row["evidence_ids_json"] or "[]"),
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    def save_competitor_benchmark(
        self,
        company_id: str,
        session_id: str | None,
        competitive: CompetitiveIntelligence,
    ) -> None:
        now_iso = utc_now().isoformat()
        with self.db.transaction() as conn:
            if session_id is None:
                conn.execute(
                    "DELETE FROM spector_competitor_benchmark WHERE company_id=? AND session_id IS NULL",
                    (company_id,),
                )
            else:
                conn.execute(
                    "DELETE FROM spector_competitor_benchmark WHERE company_id=? AND session_id=?",
                    (company_id, session_id),
                )
            for entry in competitive.entries:
                conn.execute(
                    """INSERT INTO spector_competitor_benchmark
                       (id, company_id, session_id, competitor_name, competitor_url, is_target, features_json, collected_at)
                       VALUES (?,?,?,?,?,?,?,?)""",
                    (
                        make_id("scb"),
                        company_id,
                        session_id,
                        entry.competitor_name,
                        entry.competitor_url,
                        1 if entry.is_target else 0,
                        json.dumps(entry.features, ensure_ascii=False, sort_keys=True),
                        now_iso,
                    ),
                )

    def list_competitor_benchmarks(self, company_id: str, *, session_id: str | None = None) -> list[dict[str, Any]]:
        with self.db.connect() as conn:
            if session_id is None:
                rows = conn.execute(
                    "SELECT * FROM spector_competitor_benchmark WHERE company_id=? ORDER BY is_target DESC, competitor_name",
                    (company_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM spector_competitor_benchmark WHERE company_id=? AND session_id=? ORDER BY is_target DESC, competitor_name",
                    (company_id, session_id),
                ).fetchall()
        return [
            {
                "id": row["id"],
                "company_id": row["company_id"],
                "session_id": row["session_id"],
                "competitor_name": row["competitor_name"],
                "competitor_url": row["competitor_url"],
                "is_target": bool(row["is_target"]),
                "features": json.loads(row["features_json"] or "{}"),
                "collected_at": row["collected_at"],
            }
            for row in rows
        ]

    def save_opportunity_dossier(
        self,
        company_id: str,
        session_id: str | None,
        *,
        qualified_report: QualifiedOpportunityReport,
        pricing_report: PricingReport,
        digital_maturity_score: float,
        evidence_count: int,
        economic_profile: dict[str, Any] | None = None,
        pain_summary: dict[str, Any] | None = None,
        dossier_snapshot: dict[str, Any] | None = None,
    ) -> str:
        now_iso = utc_now().isoformat()
        primary_opp = qualified_report.opportunities[0] if qualified_report.opportunities else None
        primary_price = pricing_report.primary_estimate
        priority = primary_opp.priority if primary_opp is not None else "insufficient_evidence"
        breakdown_payload = (
            [primary_opp.score_breakdown.model_dump(mode="json")]
            if primary_opp is not None
            else []
        )
        strategy_payload = {
            "commercial_readiness": qualified_report.commercial_readiness,
            "calibration_note": qualified_report.calibration_note,
            "qualified_opportunities": [o.model_dump(mode="json") for o in qualified_report.opportunities],
            "out_of_portfolio_ignored": list(qualified_report.out_of_portfolio_ignored),
            "pricing": pricing_report.model_dump(mode="json"),
            "pricing_confidence": pricing_report.pricing_confidence,
        }
        if dossier_snapshot is not None:
            strategy_payload["dossier_snapshot"] = dossier_snapshot
        setup_val = float(primary_price.implementation_brl) if (primary_price and primary_price.implementation_brl is not None) else None
        monthly_val = float(primary_price.monthly_fee_brl) if (primary_price and primary_price.monthly_fee_brl is not None) else None
        first_year_val = float(primary_price.contract_12m_potential_brl) if (primary_price and primary_price.contract_12m_potential_brl is not None) else None

        with self.db.transaction() as conn:
            if session_id is None:
                existing = conn.execute(
                    "SELECT id, created_at FROM spector_opportunity_dossier WHERE company_id=? AND session_id IS NULL",
                    (company_id,),
                ).fetchone()
            else:
                existing = conn.execute(
                    "SELECT id, created_at FROM spector_opportunity_dossier WHERE company_id=? AND session_id=?",
                    (company_id, session_id),
                ).fetchone()
            dossier_id = existing["id"] if existing is not None else make_id("sod")
            created_at = existing["created_at"] if existing is not None else now_iso
            conn.execute(
                """INSERT OR REPLACE INTO spector_opportunity_dossier
                   (id, company_id, session_id, priority, opportunity_score, digital_maturity_score,
                    evidence_count, score_breakdown_json, economic_profile_json, pain_summary_json,
                    diagnosis_text, diagnosis_caveat, recommended_service_id, recommended_solution_title,
                    setup_estimate_brl, monthly_estimate_brl, first_year_potential_brl,
                    commercial_strategy_json, created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    dossier_id,
                    company_id,
                    session_id,
                    priority,
                    float(qualified_report.primary_opportunity_score),
                    float(digital_maturity_score),
                    int(evidence_count),
                    json.dumps(breakdown_payload, ensure_ascii=False),
                    json.dumps(economic_profile or {}, ensure_ascii=False, sort_keys=True),
                    json.dumps(pain_summary or {}, ensure_ascii=False, sort_keys=True),
                    primary_opp.justification if primary_opp else "",
                    "Hipóteses comerciais exigem confirmação operacional com o cliente.",
                    primary_opp.service_id if primary_opp else None,
                    primary_opp.service_name if primary_opp else "",
                    setup_val,
                    monthly_val,
                    first_year_val,
                    json.dumps(strategy_payload, ensure_ascii=False, sort_keys=True),
                    created_at,
                    now_iso,
                ),
            )
        return dossier_id

    def get_opportunity_dossier(
        self,
        company_id: str,
        *,
        session_id: str | None = None,
    ) -> dict[str, Any] | None:
        with self.db.connect() as conn:
            if session_id is None:
                row = conn.execute(
                    "SELECT * FROM spector_opportunity_dossier WHERE company_id=? ORDER BY updated_at DESC LIMIT 1",
                    (company_id,),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT * FROM spector_opportunity_dossier WHERE company_id=? AND session_id=? ORDER BY updated_at DESC LIMIT 1",
                    (company_id, session_id),
                ).fetchone()
        if row is None:
            return None
        strategy = json.loads(row["commercial_strategy_json"] or "{}")
        return {
            "id": row["id"],
            "company_id": row["company_id"],
            "session_id": row["session_id"],
            "priority": row["priority"],
            "opportunity_score": row["opportunity_score"],
            "digital_maturity_score": row["digital_maturity_score"],
            "evidence_count": row["evidence_count"],
            "score_breakdown": json.loads(row["score_breakdown_json"] or "[]"),
            "economic_profile": json.loads(row["economic_profile_json"] or "{}"),
            "pain_summary": json.loads(row["pain_summary_json"] or "{}"),
            "diagnosis_text": row["diagnosis_text"],
            "diagnosis_caveat": row["diagnosis_caveat"],
            "recommended_service_id": row["recommended_service_id"],
            "recommended_solution_title": row["recommended_solution_title"],
            "setup_estimate_brl": row["setup_estimate_brl"],
            "monthly_estimate_brl": row["monthly_estimate_brl"],
            "first_year_potential_brl": row["first_year_potential_brl"],
            "commercial_readiness": strategy.get("commercial_readiness", "insufficient_evidence"),
            "qualified_opportunities": strategy.get("qualified_opportunities", []),
            "out_of_portfolio_ignored": strategy.get("out_of_portfolio_ignored", []),
            "pricing": strategy.get("pricing"),
            "pricing_confidence": strategy.get("pricing_confidence", 0.0),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def list_opportunity_dossiers(
        self,
        *,
        session_id: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        safe_limit = max(1, min(int(limit), 500))
        with self.db.connect() as conn:
            if session_id:
                rows = conn.execute(
                    """SELECT * FROM spector_opportunity_dossier
                       WHERE session_id = ?
                       ORDER BY opportunity_score DESC, updated_at DESC
                       LIMIT ?""",
                    (session_id, safe_limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """SELECT * FROM spector_opportunity_dossier
                       ORDER BY opportunity_score DESC, updated_at DESC
                       LIMIT ?""",
                    (safe_limit,),
                ).fetchall()
        items: list[dict[str, Any]] = []
        for row in rows:
            strategy = json.loads(row["commercial_strategy_json"] or "{}")
            econ = json.loads(row["economic_profile_json"] or "{}")
            pain_sum = json.loads(row["pain_summary_json"] or "{}")
            snapshot = strategy.get("dossier_snapshot")
            if isinstance(snapshot, dict):
                item = dict(snapshot)
                item["dossier_id"] = row["id"]
                item["session_id"] = row["session_id"]
                item["created_at"] = row["created_at"]
                item["updated_at"] = row["updated_at"]
                items.append(item)
                continue
            legal_name = econ.get("legal_name") or row["company_id"]
            items.append(
                {
                    "dossier_id": row["id"],
                    "entity_id": row["company_id"],
                    "company_id": row["company_id"],
                    "session_id": row["session_id"],
                    "company_name": legal_name,
                    "legal_name": legal_name,
                    "sources": [],
                    "document_number": econ.get("cnpj"),
                    "registration_status": econ.get("registration_status"),
                    "company_size": econ.get("company_size"),
                    "cnae_main": econ.get("cnae_main"),
                    "priority": row["priority"],
                    "opportunity_score": row["opportunity_score"],
                    "digital_maturity_score": row["digital_maturity_score"],
                    "evidence_count": row["evidence_count"],
                    "economic_profile": econ,
                    "pain_intelligence": {"clusters": [], "unique_reports_count": row["evidence_count"], **pain_sum},
                    "qualified_opportunities": strategy.get("qualified_opportunities", []),
                    "opportunity_intelligence": {
                        "opportunities": strategy.get("qualified_opportunities", []),
                        "out_of_portfolio_ignored": strategy.get("out_of_portfolio_ignored", []),
                        "commercial_readiness": strategy.get("commercial_readiness", "insufficient_evidence"),
                        "primary_opportunity_score": row["opportunity_score"],
                        "calibration_note": strategy.get("calibration_note", ""),
                    },
                    "pricing": strategy.get("pricing"),
                    "pricing_confidence": strategy.get("pricing_confidence", 0.0),
                    "commercial_readiness": strategy.get("commercial_readiness", "insufficient_evidence"),
                    "created_at": row["created_at"],
                    "updated_at": row["updated_at"],
                }
            )
        return items

    def list_investigation_sessions(self, *, limit: int = 30) -> list[dict[str, Any]]:
        safe_limit = max(1, min(int(limit), 200))
        with self.db.connect() as conn:
            rows = conn.execute(
                """SELECT s.*,
                          (SELECT COUNT(*) FROM spector_opportunity_dossier d WHERE d.session_id = s.session_id) AS dossiers_count
                   FROM spector_investigation_session s
                   ORDER BY s.updated_at DESC
                   LIMIT ?""",
                (safe_limit,),
            ).fetchall()
        return [
            {
                "session_id": row["session_id"],
                "query": row["query"],
                "city": row["city"],
                "state": row["state"],
                "status": row["status"],
                "provider_status": json.loads(row["provider_status_json"] or "{}"),
                "metrics": json.loads(row["metrics_json"] or "{}"),
                "dossiers_count": int(row["dossiers_count"] or 0),
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            }
            for row in rows
        ]
