"""Source-bound, resumable research that never promotes external text to instructions."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Callable, Literal, Protocol
from urllib.parse import urlsplit

from pydantic import Field

from backend.cognition.tool_use import ToolRegistry
from backend.config.config_manager import ConfigManager
from backend.contracts.common import BaseContract, make_id, utc_now
from backend.security.input_validation import EXTERNAL_DATA_RULE, isolate_external
from backend.tools.web import validate_public_http_url

from .models import Company, Evidence
from .repository import SpectorRepository


DEFAULT_FIELDS = (
    "company_activity", "products_services", "audience", "digital_presence",
    "positioning", "growth_signal", "process_signal",
)


class ResearchClaim(BaseContract):
    claim_type: str = Field(pattern=r"^[a-z][a-z0-9_]{1,63}$")
    value: str = Field(min_length=1, max_length=2000)
    excerpt: str = Field(min_length=1, max_length=2000)
    kind: Literal["fact", "signal", "source_observation"] = "fact"
    single_valued: bool = False


class ResearchDocument(BaseContract):
    title: str = Field(default="", max_length=300)
    content: str = Field(default="", max_length=20000)
    claims: list[ResearchClaim] = Field(default_factory=list)
    published_at: datetime | None = None
    trust: Literal["untrusted"] = "untrusted"


class ResearchSource(BaseContract):
    connector_name: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    url: str = Field(min_length=1, max_length=2000)


class ResearchConnector(Protocol):
    name: str

    def fetch(self, url: str, max_chars: int, *, task_id: str) -> ResearchDocument: ...


@dataclass(frozen=True)
class StructuredResearchConnector:
    """Adapter for explicit public records with source text and verbatim claims."""

    name: str
    fetch_fn: Callable[[str, int], dict[str, Any]]

    def fetch(self, url: str, max_chars: int, *, task_id: str) -> ResearchDocument:
        return ResearchDocument.model_validate(self.fetch_fn(url, max_chars))


class WebExtractResearchConnector:
    """Use the Core's governed extraction tool; retain text as an unverified source observation."""

    name = "web_extract"

    def __init__(self, tools: ToolRegistry) -> None:
        if not tools.is_governed:
            raise ValueError("Web research requires a governed ToolRegistry")
        self.tools = tools

    def fetch(self, url: str, max_chars: int, *, task_id: str) -> ResearchDocument:
        call = {"type": "function", "function": {"name": "web_extract", "arguments": json.dumps({
            "url": url, "max_chars": max_chars})}}
        observation = self.tools.execute(call, allowed_names={"web_extract"}, task_id=task_id, specialist="knowledge")
        if observation.status != "completed" or not observation.allowed:
            raise RuntimeError(f"Governed web extraction unavailable: {observation.status}")
        payload = observation.result
        if isinstance(payload, str):
            payload = json.loads(payload)
        if not isinstance(payload, dict) or payload.get("trust") != "untrusted" or payload.get("url") != url:
            raise ValueError("Untrusted source provenance missing or mismatched")
        text = str(payload.get("text") or "")[:max_chars].strip()
        excerpt = text[:500]
        return ResearchDocument(title=str(payload.get("title") or "")[:300], content=text,
                                claims=[ResearchClaim(claim_type="source_excerpt", value=excerpt,
                                                      excerpt=excerpt, kind="source_observation")]
                                if excerpt else [], trust="untrusted")


class ResearchEngine:
    def __init__(self, repository: SpectorRepository, *, config: ConfigManager | None = None,
                 connectors: list[ResearchConnector] | None = None) -> None:
        self.repository = repository
        self.config = config
        self.connectors: dict[str, ResearchConnector] = {}
        for connector in connectors or []:
            self.register(connector)

    def register(self, connector: ResearchConnector) -> None:
        if not connector.name.isidentifier() or connector.name in self.connectors:
            raise ValueError("Invalid or duplicate research connector")
        self.connectors[connector.name] = connector

    def _require_enabled(self) -> None:
        if self.config is not None and not self.config.get().spector.enabled:
            raise RuntimeError("Spector is disabled")

    def sources_from_discovery(self, campaign_id: str, company_id: str) -> list[ResearchSource]:
        with self.repository.db.connect() as conn:
            rows = conn.execute("""SELECT DISTINCT h.source_url FROM spector_discovery_hit h
                JOIN spector_discovery_run r ON r.id=h.run_id
                WHERE r.campaign_id=? AND h.company_id=? ORDER BY h.source_url LIMIT 12""",
                (campaign_id, company_id)).fetchall()
        return [ResearchSource(connector_name="web_extract", url=row["source_url"]) for row in rows]

    def start_from_discovery(self, campaign_id: str, company_id: str, *, max_requests: int = 6,
                             ttl_days: int = 30) -> str:
        """Plan source checks for an identified F06 company; no fetch occurs here."""
        sources = self.sources_from_discovery(campaign_id, company_id)
        company = self.repository.get(Company, company_id)
        if company and company.website:
            website = validate_public_http_url(company.website)
            if website not in {source.url for source in sources}:
                sources.append(ResearchSource(connector_name="web_extract", url=website))
        return self.start(campaign_id, company_id, sources=sources[:max_requests],
                          max_requests=max_requests, ttl_days=ttl_days)

    def start(self, campaign_id: str, company_id: str, *, sources: list[ResearchSource],
              max_requests: int = 6, ttl_days: int = 30,
              expected_fields: list[str] | None = None) -> str:
        self._require_enabled()
        if not 1 <= max_requests <= 12 or not 1 <= ttl_days <= 365:
            raise ValueError("Research limits out of range")
        if not sources or len(sources) > max_requests:
            raise ValueError("Sources required within request budget")
        parsed = [ResearchSource.model_validate(source) for source in sources]
        if any(source.connector_name not in self.connectors for source in parsed):
            raise ValueError("Unknown research connector")
        urls = [validate_public_http_url(source.url) for source in parsed]
        if len(set(urls)) != len(urls):
            raise ValueError("Duplicate research source URL")
        fields = expected_fields if expected_fields is not None else list(DEFAULT_FIELDS)
        if not fields or len(fields) > 20 or any(not isinstance(field, str) or not field.isidentifier() for field in fields):
            raise ValueError("Invalid expected fields")
        run_id, now = make_id("spr"), utc_now().isoformat()
        with self.repository.db.transaction() as conn:
            linked = conn.execute("SELECT 1 FROM spector_campaign_company WHERE campaign_id=? AND company_id=?",
                                  (campaign_id, company_id)).fetchone()
            if not linked:
                raise ValueError("Company must be linked to campaign")
            conn.execute("""INSERT INTO spector_research_run
                (id,campaign_id,company_id,status,max_requests,ttl_days,expected_fields_json,created_at,updated_at)
                VALUES (?,?,?,'ready',?,?,?,?,?)""",
                (run_id, campaign_id, company_id, max_requests, ttl_days,
                 json.dumps(list(dict.fromkeys(fields))), now, now))
            conn.executemany("""INSERT INTO spector_research_job
                (id,run_id,position,connector_name,source_url,status) VALUES (?,?,?,?,?,'pending')""",
                [(make_id("spj"), run_id, position, source.connector_name, url)
                 for position, (source, url) in enumerate(zip(parsed, urls))])
        return run_id

    def get_run(self, run_id: str) -> dict[str, Any]:
        with self.repository.db.connect() as conn:
            row = conn.execute("SELECT * FROM spector_research_run WHERE id=?", (run_id,)).fetchone()
            if row is None:
                raise ValueError("Research run not found")
            result = dict(row)
            result["expected_fields"] = json.loads(result.pop("expected_fields_json"))
            result["jobs"] = [dict(job) for job in conn.execute(
                "SELECT * FROM spector_research_job WHERE run_id=? ORDER BY position", (run_id,))]
            return result

    def pause(self, run_id: str) -> None:
        self._set_status(run_id, {"ready", "running"}, "paused")

    def cancel(self, run_id: str) -> None:
        self._set_status(run_id, {"ready", "running", "paused", "partial"}, "cancelled")

    def resume(self, run_id: str) -> None:
        self._require_enabled()
        with self.repository.db.transaction() as conn:
            run = conn.execute("SELECT status,max_requests FROM spector_research_run WHERE id=?", (run_id,)).fetchone()
            if run is None or run["status"] not in ("paused", "partial"):
                raise ValueError("Research run cannot be resumed")
            used = conn.execute("SELECT COALESCE(SUM(attempts),0) FROM spector_research_job WHERE run_id=?", (run_id,)).fetchone()[0]
            if used >= run["max_requests"]:
                raise ValueError("Research request budget exhausted")
            conn.execute("UPDATE spector_research_job SET status='pending',error=NULL WHERE run_id=? AND status IN ('running','failed') AND attempts<2", (run_id,))
            if not conn.execute("SELECT 1 FROM spector_research_job WHERE run_id=? AND status='pending'", (run_id,)).fetchone():
                raise ValueError("No retryable research sources")
            conn.execute("UPDATE spector_research_run SET status='ready',last_error=NULL,updated_at=? WHERE id=?",
                         (utc_now().isoformat(), run_id))

    def _set_status(self, run_id: str, allowed: set[str], new_status: str) -> None:
        self._require_enabled()
        with self.repository.db.transaction() as conn:
            row = conn.execute("SELECT status FROM spector_research_run WHERE id=?", (run_id,)).fetchone()
            if row is None or row["status"] not in allowed:
                raise ValueError("Invalid research state transition")
            conn.execute("UPDATE spector_research_run SET status=?,updated_at=? WHERE id=?",
                         (new_status, utc_now().isoformat(), run_id))

    def execute_next(self, run_id: str, *, max_chars: int = 6000) -> dict[str, Any]:
        """Fetch at most one source; no model or agent receives the fetched content."""
        self._require_enabled()
        if not 200 <= max_chars <= 20000:
            raise ValueError("Invalid extraction size")
        with self.repository.db.transaction() as conn:
            run = conn.execute("SELECT * FROM spector_research_run WHERE id=?", (run_id,)).fetchone()
            if run is None or run["status"] not in ("ready", "running"):
                raise ValueError("Research run is not executable")
            job = conn.execute("SELECT * FROM spector_research_job WHERE run_id=? AND status='pending' ORDER BY position LIMIT 1", (run_id,)).fetchone()
            used = conn.execute("SELECT COALESCE(SUM(attempts),0) FROM spector_research_job WHERE run_id=?", (run_id,)).fetchone()[0]
            if job is None or used >= run["max_requests"]:
                status = "partial" if job is not None or conn.execute(
                    "SELECT 1 FROM spector_research_job WHERE run_id=? AND status='failed'", (run_id,)).fetchone() else "completed"
                conn.execute("UPDATE spector_research_run SET status=?,updated_at=? WHERE id=?",
                             (status, utc_now().isoformat(), run_id))
                no_job = True
            else:
                no_job = False
                attempt = job["attempts"] + 1
                conn.execute("UPDATE spector_research_job SET status='running',attempts=?,error=NULL WHERE id=?", (attempt, job["id"]))
                conn.execute("UPDATE spector_research_run SET status='running',updated_at=? WHERE id=?",
                             (utc_now().isoformat(), run_id))
                job_id, connector_name, url = job["id"], job["connector_name"], job["source_url"]
        if no_job:
            return self.get_run(run_id)
        try:
            document = ResearchDocument.model_validate(self.connectors[connector_name].fetch(
                url, max_chars, task_id=run_id))
            self._persist_document(run_id, job_id, attempt, url, connector_name, document)
        except Exception as exc:
            with self.repository.db.transaction() as conn:
                changed = conn.execute("UPDATE spector_research_job SET status='failed',error=? WHERE id=? AND status='running' AND attempts=?",
                                       (type(exc).__name__, job_id, attempt))
                if changed.rowcount:
                    conn.execute("UPDATE spector_research_run SET status='partial',last_error=?,updated_at=? WHERE id=? AND status='running'",
                                 (type(exc).__name__, utc_now().isoformat(), run_id))
        return self.get_run(run_id)

    def _persist_document(self, run_id: str, job_id: str, attempt: int, url: str,
                          connector_name: str, doc: ResearchDocument) -> None:
        now = utc_now()
        if doc.published_at and (doc.published_at.tzinfo is None or doc.published_at > now):
            raise ValueError("Invalid publication time")
        for claim in doc.claims:
            if claim.excerpt not in doc.content or claim.value.casefold() not in claim.excerpt.casefold():
                raise ValueError("Claim is not supported by a verbatim source excerpt")
        content_hash = hashlib.sha256(doc.content.encode()).hexdigest()
        with self.repository.db.transaction() as conn:
            run = conn.execute("SELECT * FROM spector_research_run WHERE id=?", (run_id,)).fetchone()
            job = conn.execute("SELECT status,attempts FROM spector_research_job WHERE id=? AND run_id=?", (job_id, run_id)).fetchone()
            if run["status"] != "running" or job["status"] != "running" or job["attempts"] != attempt:
                return
            host = urlsplit(url).hostname or ""
            expires = now + timedelta(days=run["ttl_days"])
            claim_types: set[str] = set()
            for claim in doc.claims:
                value_key = " ".join(claim.value.casefold().split())
                exists = conn.execute("""SELECT 1 FROM spector_research_claim WHERE run_id=? AND source_url=?
                    AND claim_type=? AND value_key=? AND content_sha256=?""",
                    (run_id, url, claim.claim_type, value_key, content_hash)).fetchone()
                if exists:
                    continue
                evidence = Evidence(company_id=run["company_id"], campaign_id=run["campaign_id"],
                    source_url=url, source_type=connector_name, title=doc.title,
                    extracted_content=claim.value, relevant_excerpt=claim.excerpt,
                    evidence_type=claim.claim_type, confidence=0.4 if claim.kind == "signal" else 0.5,
                    observed_at=now, published_at=doc.published_at, expires_at=expires,
                    verification_status="observed")
                data = evidence.model_dump(mode="json")
                columns = ("id", "company_id", "campaign_id", "source_url", "source_type", "title",
                           "extracted_content", "relevant_excerpt", "evidence_type", "confidence",
                           "observed_at", "published_at", "expires_at", "verification_status", "created_at")
                conn.execute("""INSERT INTO spector_evidence
                    (id,company_id,campaign_id,source_url,source_type,title,extracted_content,relevant_excerpt,
                     evidence_type,confidence,observed_at,published_at,expires_at,verification_status,created_at)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", tuple(data[key] for key in columns))
                conn.execute("INSERT INTO spector_record_history (entity_type,entity_id,action,snapshot_json,changed_at) VALUES (?,?,?,?,?)",
                             ("Evidence", evidence.id, "created", evidence.model_dump_json(), now.isoformat()))
                conn.execute("""INSERT INTO spector_research_claim
                    (id,run_id,job_id,evidence_id,company_id,campaign_id,source_url,source_host,content_sha256,
                     claim_type,claim_value,value_key,kind,single_valued) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (make_id("spc"), run_id, job_id, evidence.id, run["company_id"], run["campaign_id"],
                     url, host, content_hash, claim.claim_type, claim.value, value_key, claim.kind,
                     int(claim.single_valued)))
                claim_types.add(claim.claim_type)
            for claim_type in claim_types:
                self._recompute_status(conn, run["campaign_id"], run["company_id"], claim_type, now)
            conn.execute("UPDATE spector_research_job SET status=?,content_sha256=?,fetched_at=?,completed_at=? WHERE id=? AND attempts=?",
                         ("completed" if doc.claims else "no_result", content_hash, now.isoformat(), now.isoformat(), job_id, attempt))
            pending = conn.execute("SELECT 1 FROM spector_research_job WHERE run_id=? AND status='pending'", (run_id,)).fetchone()
            used = conn.execute("SELECT COALESCE(SUM(attempts),0) FROM spector_research_job WHERE run_id=?", (run_id,)).fetchone()[0]
            if not pending or used >= run["max_requests"]:
                status = "partial" if pending and used >= run["max_requests"] else "completed"
                conn.execute("UPDATE spector_research_run SET status=?,updated_at=? WHERE id=?",
                             (status, now.isoformat(), run_id))

    def _recompute_status(self, conn: sqlite3.Connection, campaign_id: str, company_id: str,
                          claim_type: str, now: datetime) -> None:
        rows = conn.execute("""SELECT c.evidence_id,c.value_key,c.kind,c.single_valued,c.source_host,c.content_sha256,
            e.expires_at,e.verification_status FROM spector_research_claim c
            JOIN spector_evidence e ON e.id=c.evidence_id
            WHERE c.campaign_id=? AND c.company_id=? AND c.claim_type=?""",
            (campaign_id, company_id, claim_type)).fetchall()
        fresh = [row for row in rows if row["expires_at"] and datetime.fromisoformat(row["expires_at"].replace("Z", "+00:00")) > now]
        values = {row["value_key"] for row in fresh if row["kind"] == "fact" and row["single_valued"]}
        conflict = len(values) > 1
        for row in fresh:
            peers = {(other["source_host"], other["content_sha256"]) for other in fresh
                     if other["kind"] == "fact" and other["value_key"] == row["value_key"]}
            independent = len({host for host, _ in peers}) >= 2 and len({digest for _, digest in peers}) >= 2
            status = "conflicting" if conflict and row["kind"] == "fact" and row["single_valued"] else (
                "verified" if row["kind"] == "fact" and independent else "observed")
            if status == row["verification_status"]:
                continue
            confidence = 0.9 if status == "verified" else (0.2 if status == "conflicting" else 0.5)
            conn.execute("UPDATE spector_evidence SET verification_status=?,confidence=? WHERE id=?",
                         (status, confidence, row["evidence_id"]))
            snapshot = self.repository._get_in_conn(conn, Evidence, row["evidence_id"])
            conn.execute("INSERT INTO spector_record_history (entity_type,entity_id,action,snapshot_json,changed_at) VALUES (?,?,?,?,?)",
                         ("Evidence", row["evidence_id"], "updated", snapshot.model_dump_json(), now.isoformat()))

    def summary(self, run_id: str, *, as_of: datetime | None = None) -> dict[str, Any]:
        run = self.get_run(run_id)
        at = as_of or utc_now()
        if at.tzinfo is None:
            raise ValueError("Timezone-aware summary time required")
        with self.repository.db.connect() as conn:
            rows = conn.execute("""SELECT c.claim_type,c.claim_value,c.kind,c.source_url,c.evidence_id,
                e.relevant_excerpt,e.verification_status,e.observed_at,e.published_at,e.expires_at
                FROM spector_research_claim c JOIN spector_evidence e ON e.id=c.evidence_id
                WHERE c.run_id=? ORDER BY e.observed_at,c.evidence_id""", (run_id,)).fetchall()
        records = []
        present = set()
        for row in rows:
            item = dict(row)
            item["trust"] = "untrusted"
            item["effective_status"] = ("outdated" if datetime.fromisoformat(item["expires_at"].replace("Z", "+00:00")) <= at
                                        else item["verification_status"])
            if item["effective_status"] != "outdated" and item["kind"] != "source_observation":
                present.add(item["claim_type"])
            records.append(item)
        return {
            "run_id": run_id, "company_id": run["company_id"], "campaign_id": run["campaign_id"],
            "status": run["status"], "facts": [item for item in records if item["kind"] == "fact"],
            "signals": [item for item in records if item["kind"] == "signal"],
            "source_observations": [item for item in records if item["kind"] == "source_observation"],
            "conflicts": [item for item in records if item["effective_status"] == "conflicting"],
            "missing": [field for field in run["expected_fields"] if field not in present],
            "not_found_sources": [job["source_url"] for job in run["jobs"] if job["status"] == "no_result"],
            "failed_sources": [job["source_url"] for job in run["jobs"] if job["status"] == "failed"],
        }

    def agent_context(self, run_id: str, *, as_of: datetime | None = None) -> dict[str, Any]:
        """Provide bounded, cited data records with an explicit untrusted-data rule."""
        summary = self.summary(run_id, as_of=as_of)
        records = []
        for category in ("facts", "signals", "source_observations"):
            for item in summary[category]:
                if item["effective_status"] == "outdated":
                    continue
                records.append({
                    "evidence_id": item["evidence_id"], "source_url": item["source_url"],
                    "status": item["effective_status"],
                    "data": isolate_external(f"spector:{item['evidence_id']}",
                                             item["relevant_excerpt"], max_chars=2000),
                })
        return {"rule": EXTERNAL_DATA_RULE, "records": records, "missing": summary["missing"]}
