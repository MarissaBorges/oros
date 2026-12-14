"""Transactional repositories for Spector's structured commercial records."""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit

from backend.contracts.common import make_id, utc_now
from backend.infrastructure.persistence.database import SQLiteDatabase

from . import models
from .business.evidence import filter_persistable_attributes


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
