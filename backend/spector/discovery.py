"""Bounded, resumable discovery of company candidates from independent sources."""

from __future__ import annotations

import hashlib
import inspect
import json
import sqlite3
from dataclasses import dataclass
from typing import Any, Callable, Protocol

from pydantic import Field

from backend.cognition.tool_use import ToolRegistry
from backend.config.config_manager import ConfigManager
from backend.contracts.common import BaseContract, make_id, utc_now
from backend.tools.web import validate_public_http_url

from .models import Campaign, Company
from .repository import SpectorRepository, _document_key, _domain


class DiscoveryCandidate(BaseContract):
    """Source supplied identity hint, never a verified commercial finding."""

    name: str = Field(min_length=1, max_length=300)
    source_url: str = Field(min_length=1, max_length=2000)
    website: str | None = None
    document_number: str | None = None
    city: str | None = None
    state: str | None = None
    country: str | None = None
    public_contact_name: str | None = None
    address: str | None = None
    phone: str | None = None
    maps_url: str | None = None
    maps_category: str | None = None
    maps_rating: float | None = None
    maps_reviews_count: int | None = None
    email: str | None = None
    social_profiles: dict[str, str] = Field(default_factory=dict)
    snippet: str | None = None
    quality: float = Field(default=0.5, ge=0, le=1)


class DiscoveryConnector(Protocol):
    name: str

    def search(self, query: str, limit: int, *, task_id: str) -> list[Any]: ...


@dataclass(frozen=True)
class StructuredSourceConnector:
    """Adapter for a directory/public API returning explicit company records."""

    name: str
    search_fn: Callable[[str, int], list[dict[str, Any]]]

    def search(self, query: str, limit: int, *, task_id: str) -> list[Any]:
        return self.search_fn(query, limit)[:limit]


class WebSearchConnector:
    """Use the existing governed web_search tool without extracting page bodies."""

    name = "web_search"

    def __init__(self, tools: ToolRegistry) -> None:
        if not tools.is_governed:
            raise ValueError("Web discovery requires a governed ToolRegistry")
        self.tools = tools

    def search(self, query: str, limit: int, *, task_id: str) -> list[DiscoveryCandidate]:
        call = {"type": "function", "function": {"name": "web_search", "arguments": json.dumps({
            "query": query, "max_results": min(limit, 20)})}}
        observation = self.tools.execute(call, allowed_names={"web_search"}, task_id=task_id, specialist="knowledge")
        if observation.status not in ("completed", "partially_completed") or not observation.allowed:
            raise RuntimeError(observation.error or f"web_search gateway status: {observation.status}")
        payload = observation.result
        if isinstance(payload, str):
            payload = json.loads(payload)
        if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
            raise ValueError("Invalid web search response")
        if payload.get("error"):
            raise RuntimeError(str(payload["error"]))
        if payload.get("trust") != "untrusted":
            raise ValueError("Web search source trust marker missing")
        candidates = []
        for item in payload["results"][:limit]:
            if not isinstance(item, dict) or not item.get("title") or not item.get("url"):
                continue
            url = validate_public_http_url(str(item["url"]))
            # A result title is only a weak name hint. Do not equate a directory/article URL with company identity.
            candidates.append(DiscoveryCandidate(name=str(item["title"])[:300], source_url=url, quality=0.25))
        return candidates


class DiscoveryEngine:
    def __init__(self, repository: SpectorRepository, *, config: ConfigManager | None = None,
                 connectors: list[DiscoveryConnector] | None = None) -> None:
        self.repository = repository
        self.config = config
        self.connectors: dict[str, DiscoveryConnector] = {}
        self._hit_extras: dict[tuple[str, str], dict[str, Any]] = {}
        for connector in connectors or []:
            self.register(connector)

    def register(self, connector: DiscoveryConnector) -> None:
        if not connector.name.isidentifier() or connector.name in self.connectors:
            raise ValueError("Invalid or duplicate discovery source")
        self.connectors[connector.name] = connector

    def _require_enabled(self) -> None:
        if self.config is not None and not self.config.get().spector.enabled:
            raise RuntimeError("Spector is disabled")

    def start(self, campaign_id: str, *, sources: list[str], max_queries: int = 5,
              max_candidates: int = 20, excluded_domains: list[str] | None = None,
              filters: dict[str, Any] | None = None) -> str:
        self._require_enabled()
        if not 1 <= max_queries <= 20 or not 1 <= max_candidates <= 100:
            raise ValueError("Discovery limits out of range")
        if not sources or len(set(sources)) != len(sources) or any(name not in self.connectors for name in sources):
            raise ValueError("Unknown or repeated discovery source")
        campaign = self.repository.get(Campaign, campaign_id)
        if campaign is None or campaign.status != "active":
            raise ValueError("Active campaign required")
        filters_map = filters or {}
        is_offer_search = bool(
            filters_map.get("only_offer_eligible")
            or filters_map.get("offer_mode")
            or filters_map.get("website_filter") in ("without_website", "social_only")
        )
        terms = campaign.target_business_types or ([campaign.target_market] if campaign.target_market else [])
        terms = [term.strip() for term in terms if term and term.strip()]
        if not terms:
            if is_offer_search:
                terms = [""]
            else:
                raise ValueError("Campaign requires a target segment or market")
        region = campaign.target_region.strip()
        generic_markets = {"empresas locais", "empresas b2b locais", "empresas"}
        plan: list[tuple[str, str]] = []
        for term in terms:
            market_part = campaign.target_market.strip()
            if not market_part or market_part.casefold() == term.casefold():
                market_part = ""
            elif is_offer_search and not term and market_part.casefold() in generic_markets:
                market_part = ""
            query_text = " ".join(part for part in (term, market_part, region) if part).strip() or "Brasil"
            for source in sources:
                plan.append((source, query_text))
        plan = list(dict.fromkeys(plan))[:max_queries]
        excluded = sorted({_domain(value) for value in (excluded_domains or []) if value})
        filters_json = json.dumps(filters or {}, ensure_ascii=False)
        run_id, now = make_id("spd"), utc_now().isoformat()
        with self.repository.db.transaction() as conn:
            conn.execute("""INSERT INTO spector_discovery_run
                (id,campaign_id,status,max_queries,max_candidates,excluded_domains_json,filters_json,created_at,updated_at)
                VALUES (?,?,'ready',?,?,?,?,?,?)""",
                (run_id, campaign_id, max_queries, max_candidates, json.dumps(excluded), filters_json, now, now))
            conn.executemany("""INSERT INTO spector_discovery_query
                (id,run_id,position,source_name,query_text,status) VALUES (?,?,?,?,?,'pending')""",
                [(make_id("spq"), run_id, index, source, query) for index, (source, query) in enumerate(plan)])
        return run_id

    def get_run(self, run_id: str) -> dict[str, Any]:
        with self.repository.db.connect() as conn:
            row = conn.execute("SELECT * FROM spector_discovery_run WHERE id=?", (run_id,)).fetchone()
            if row is None:
                raise ValueError("Discovery run not found")
            result = dict(row)
            result["excluded_domains"] = json.loads(result.pop("excluded_domains_json"))
            raw_filters = result.pop("filters_json", "{}")
            result["filters"] = json.loads(raw_filters) if raw_filters else {}
            result["queries"] = [dict(item) for item in conn.execute(
                "SELECT * FROM spector_discovery_query WHERE run_id=? ORDER BY position", (run_id,))]
            return result

    def hits(self, run_id: str) -> list[dict[str, Any]]:
        self.get_run(run_id)
        with self.repository.db.connect() as conn:
            rows = [dict(row) for row in conn.execute(
                "SELECT * FROM spector_discovery_hit WHERE run_id=? ORDER BY discovered_at,id", (run_id,))]
        for row in rows:
            extra = self._hit_extras.get((run_id, row.get("fingerprint", "")))
            if extra:
                for key, val in extra.items():
                    if val is not None and not row.get(key):
                        row[key] = val
        return rows

    def pause(self, run_id: str) -> None:
        self._set_status(run_id, {"ready", "running"}, "paused")

    def cancel(self, run_id: str) -> None:
        self._set_status(run_id, {"ready", "running", "paused", "partial"}, "cancelled")

    def resume(self, run_id: str) -> None:
        self._require_enabled()
        with self.repository.db.transaction() as conn:
            row = conn.execute("SELECT status,max_queries FROM spector_discovery_run WHERE id=?", (run_id,)).fetchone()
            if row is None or row["status"] not in ("paused", "partial"):
                raise ValueError("Discovery run cannot be resumed")
            used = conn.execute("SELECT COALESCE(SUM(attempts),0) FROM spector_discovery_query WHERE run_id=?", (run_id,)).fetchone()[0]
            if used >= row["max_queries"]:
                raise ValueError("Discovery query budget exhausted")
            conn.execute("UPDATE spector_discovery_query SET status='pending',error=NULL WHERE run_id=? AND status IN ('running','failed') AND attempts<2", (run_id,))
            pending = conn.execute("SELECT 1 FROM spector_discovery_query WHERE run_id=? AND status='pending'", (run_id,)).fetchone()
            if not pending:
                raise ValueError("No retryable discovery queries")
            conn.execute("UPDATE spector_discovery_run SET status='ready',last_error=NULL,updated_at=? WHERE id=?",
                         (utc_now().isoformat(), run_id))

    def _set_status(self, run_id: str, allowed: set[str], new_status: str) -> None:
        self._require_enabled()
        with self.repository.db.transaction() as conn:
            row = conn.execute("SELECT status FROM spector_discovery_run WHERE id=?", (run_id,)).fetchone()
            if row is None or row["status"] not in allowed:
                raise ValueError("Invalid discovery state transition")
            conn.execute("UPDATE spector_discovery_run SET status=?,updated_at=? WHERE id=?",
                         (new_status, utc_now().isoformat(), run_id))

    def execute_next(self, run_id: str) -> dict[str, Any]:
        """Execute at most one persisted query; caller controls scheduling and cancellation."""
        self._require_enabled()
        no_query = False
        with self.repository.db.transaction() as conn:
            run = conn.execute("SELECT * FROM spector_discovery_run WHERE id=?", (run_id,)).fetchone()
            if run is None or run["status"] not in ("ready", "running"):
                raise ValueError("Discovery run is not executable")
            query = conn.execute("SELECT * FROM spector_discovery_query WHERE run_id=? AND status='pending' ORDER BY position LIMIT 1", (run_id,)).fetchone()
            used = conn.execute("SELECT COALESCE(SUM(attempts),0) FROM spector_discovery_query WHERE run_id=?", (run_id,)).fetchone()[0]
            if query is None or run["candidate_count"] >= run["max_candidates"] or used >= run["max_queries"]:
                failed = conn.execute("SELECT 1 FROM spector_discovery_query WHERE run_id=? AND status='failed'", (run_id,)).fetchone()
                status = "partial" if failed or (query is not None and used >= run["max_queries"]) else "completed"
                conn.execute("UPDATE spector_discovery_run SET status=?,updated_at=? WHERE id=?",
                             (status, utc_now().isoformat(), run_id))
                no_query = True
            else:
                now = utc_now().isoformat()
                conn.execute("UPDATE spector_discovery_query SET status='running',attempts=attempts+1,started_at=? WHERE id=?",
                             (now, query["id"]))
                conn.execute("UPDATE spector_discovery_run SET status='running',updated_at=? WHERE id=?", (now, run_id))
                source_name, query_text, query_id = query["source_name"], query["query_text"], query["id"]
                claim_attempt = query["attempts"] + 1
                remaining = run["max_candidates"] - run["candidate_count"]
        if no_query:
            return self.get_run(run_id)
        try:
            connector = self.connectors[source_name]
            raw_filters = run["filters_json"] if "filters_json" in run.keys() else "{}"
            run_filters = json.loads(raw_filters) if raw_filters else {}
            if "geo" in inspect.signature(connector.search).parameters:
                candidates = connector.search(query_text, min(remaining, 20), task_id=run_id, geo=run_filters)
            else:
                candidates = connector.search(query_text, min(remaining, 20), task_id=run_id)
            if not isinstance(candidates, list):
                raise ValueError("Discovery connector must return a list")
            for raw in candidates[:remaining]:
                if not self._query_active(run_id, query_id, claim_attempt):
                    break
                try:
                    candidate = DiscoveryCandidate.model_validate(raw)
                    self._persist_candidate(run_id, query_id, source_name, claim_attempt, candidate)
                except (ValueError, sqlite3.IntegrityError):
                    with self.repository.db.transaction() as conn:
                        conn.execute("UPDATE spector_discovery_run SET skipped_count=skipped_count+1 WHERE id=?", (run_id,))
            with self.repository.db.transaction() as conn:
                state = conn.execute("SELECT status FROM spector_discovery_run WHERE id=?", (run_id,)).fetchone()[0]
                active = conn.execute("SELECT 1 FROM spector_discovery_query WHERE id=? AND status='running' AND attempts=?",
                                      (query_id, claim_attempt)).fetchone()
                if state == "running" and active:
                    conn.execute("UPDATE spector_discovery_query SET status='completed',completed_at=? WHERE id=? AND attempts=?",
                                 (utc_now().isoformat(), query_id, claim_attempt))
                    pending = conn.execute("SELECT 1 FROM spector_discovery_query WHERE run_id=? AND status='pending'", (run_id,)).fetchone()
                    count, maximum = conn.execute("SELECT candidate_count,max_candidates FROM spector_discovery_run WHERE id=?", (run_id,)).fetchone()
                    used = conn.execute("SELECT COALESCE(SUM(attempts),0) FROM spector_discovery_query WHERE run_id=?", (run_id,)).fetchone()[0]
                    budget = conn.execute("SELECT max_queries FROM spector_discovery_run WHERE id=?", (run_id,)).fetchone()[0]
                    if not pending or count >= maximum or used >= budget:
                        status = "partial" if pending and count < maximum and used >= budget else "completed"
                        conn.execute("UPDATE spector_discovery_run SET status=?,updated_at=? WHERE id=?",
                                     (status, utc_now().isoformat(), run_id))
        except Exception as exc:
            with self.repository.db.transaction() as conn:
                changed = conn.execute("UPDATE spector_discovery_query SET status='failed',error=? WHERE id=? AND status='running' AND attempts=?",
                                       (f"{type(exc).__name__}: {str(exc)[:240]}", query_id, claim_attempt))
                if changed.rowcount:
                    conn.execute("UPDATE spector_discovery_run SET status='partial',last_error=?,updated_at=? WHERE id=? AND status='running'",
                                 (f"{type(exc).__name__}: {str(exc)[:240]}", utc_now().isoformat(), run_id))
        return self.get_run(run_id)

    def _query_active(self, run_id: str, query_id: str, attempt: int) -> bool:
        with self.repository.db.connect() as conn:
            row = conn.execute("""SELECT 1 FROM spector_discovery_query q JOIN spector_discovery_run r ON r.id=q.run_id
                WHERE r.id=? AND r.status='running' AND q.id=? AND q.status='running' AND q.attempts=?""",
                (run_id, query_id, attempt)).fetchone()
            return row is not None

    def _persist_candidate(self, run_id: str, query_id: str, source_name: str,
                           attempt: int, item: DiscoveryCandidate) -> None:
        source_url = validate_public_http_url(item.source_url)
        website = validate_public_http_url(item.website) if item.website else None
        domain = _domain(website)
        document_key = _document_key(item.document_number)
        name = item.name.strip()
        if not name or len(name) > 300:
            raise ValueError("Invalid company name")
        fingerprint = hashlib.sha256(json.dumps([source_name, source_url, name.casefold()], ensure_ascii=False).encode()).hexdigest()
        with self.repository.db.transaction() as conn:
            run = conn.execute("SELECT * FROM spector_discovery_run WHERE id=?", (run_id,)).fetchone()
            query = conn.execute("SELECT status,attempts FROM spector_discovery_query WHERE id=? AND run_id=?",
                                 (query_id, run_id)).fetchone()
            if (run["status"] != "running" or run["candidate_count"] >= run["max_candidates"]
                    or query is None or query["status"] != "running" or query["attempts"] != attempt):
                return
            if domain in json.loads(run["excluded_domains_json"]):
                return
            if conn.execute("SELECT 1 FROM spector_discovery_hit WHERE run_id=? AND fingerprint=?", (run_id, fingerprint)).fetchone():
                return
            doc_row = conn.execute("SELECT id FROM spector_company WHERE document_key=?", (document_key,)).fetchone() if document_key else None
            domain_row = conn.execute("SELECT id FROM spector_company WHERE website_domain=?", (domain,)).fetchone() if domain else None
            if doc_row and domain_row and doc_row["id"] != domain_row["id"]:
                company_id, decision = None, "conflict"
            elif doc_row or domain_row:
                company_id, decision = (doc_row or domain_row)["id"], "linked"
            elif document_key or domain:
                company_id, decision = make_id("spc"), "created"
                now = utc_now().isoformat()
                conn.execute("""INSERT INTO spector_company
                    (id,legal_name,document_number,document_key,website,website_domain,city,state,country,source_status,created_at,updated_at)
                    VALUES (?,?,?,?,?,?,?,?,?,'observed',?,?)""",
                    (company_id, name, item.document_number, document_key, website, domain,
                     item.city, item.state, item.country, now, now))
                snapshot = self.repository._get_in_conn(conn, Company, company_id)
                conn.execute("INSERT INTO spector_record_history (entity_type,entity_id,action,snapshot_json,changed_at) VALUES (?,?,?,?,?)",
                             ("Company", company_id, "created", snapshot.model_dump_json(), now))
            else:
                company_id, decision = None, "candidate"
            if company_id:
                conn.execute("INSERT OR IGNORE INTO spector_campaign_company (campaign_id,company_id,discovered_at) VALUES (?,?,?)",
                             (run["campaign_id"], company_id, utc_now().isoformat()))
            conn.execute("""INSERT INTO spector_discovery_hit
                (id,run_id,query_id,source_name,source_url,company_id,company_name,website,city,state,country,public_contact_name,quality,fingerprint,decision,discovered_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (make_id("sph"), run_id, query_id, source_name, source_url, company_id, name, website,
                 item.city, item.state, item.country, item.public_contact_name, item.quality, fingerprint,
                 decision, utc_now().isoformat()))
            conn.execute("UPDATE spector_discovery_run SET candidate_count=candidate_count+1,updated_at=? WHERE id=?",
                         (utc_now().isoformat(), run_id))
            self._hit_extras[(run_id, fingerprint)] = {
                "address": item.address,
                "phone": item.phone,
                "maps_url": item.maps_url,
                "maps_category": item.maps_category,
                "maps_rating": item.maps_rating,
                "maps_reviews_count": item.maps_reviews_count,
                "document_number": item.document_number,
                "email": item.email,
                "social_profiles": dict(item.social_profiles),
                "snippet": item.snippet,
            }
