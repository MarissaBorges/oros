"""SPECTOR-BI-11 runtime orchestrator with bounded concurrency, resilience, and SSE streaming."""

from __future__ import annotations

import json
import resource
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Callable, Iterator

from pydantic import Field

from backend.contracts.common import BaseContract, make_id, utc_now
from backend.runtime.conversation.notification_manager import (
    NotificationManager,
    RuntimeNotification,
)
from backend.spector.billing.google_places.quota_manager import QuotaManager
from backend.spector.business.discovery import (
    MultiSourceDiscoveryOrchestrator,
)
from backend.spector.business.enrichment_engine import WebEnrichmentEngine
from backend.spector.business.entity_resolution import ResolvedEntity
from backend.spector.business.evidence import filter_persistable_attributes, is_source_persistable
from backend.spector.business.opportunity import OpportunityEngine
from backend.spector.business.opportunity_intelligence import QualifiedOpportunityEngine
from backend.spector.business.pricing_engine import CommercialPricingConfig, PricingEngine
from backend.spector.business.research_controller import ResearchController
from backend.spector.business.schemas import FieldAttribute, FieldStatus
from backend.spector.business.scoring import LeadScoringEngine
from backend.spector.digital.deep_scan import DeepScanner
from backend.spector.digital.quick_scan import QuickScanner
from backend.spector.infrastructure.telemetry import SpectorTelemetry
from backend.spector.providers.cnpj_local import CNPJIntelligenceService
from backend.spector.repository import SpectorRepository
from backend.spector.security import redact_secrets

TERMINAL_EVENTS = frozenset({"search.completed", "search.failed", "search.cancelled"})

ALL_SSE_EVENTS: tuple[str, ...] = (
    "search.started",
    "discovery.started",
    "business.discovered",
    "business.merged",
    "enrichment.started",
    "business.updated",
    "evidence.verified",
    "analysis.started",
    "analysis.completed",
    "intelligence.updated",
    "opportunity.updated",
    "pricing.updated",
    "provider.unavailable",
    "search.completed",
    "search.failed",
    "search.cancelled",
)


class RuntimeConcurrencyConfig(BaseContract):
    """Initial machine-calibrated concurrency caps for SPECTOR runtime stages."""

    discovery_providers: int = Field(default=4, ge=1, le=16)
    business_enrichment: int = Field(default=6, ge=1, le=24)
    http_requests: int = Field(default=10, ge=1, le=40)
    playwright_browsers: int = Field(default=1, ge=1, le=4)
    lighthouse_audits: int = Field(default=1, ge=1, le=4)
    llm_analyses: int = Field(default=1, ge=1, le=4)


class ProviderCircuitBreaker:
    """Short-circuit repeatedly failing providers until cooldown elapses."""

    def __init__(self, *, failure_threshold: int = 3, cooldown_seconds: float = 30.0) -> None:
        self.failure_threshold = failure_threshold
        self.cooldown_seconds = cooldown_seconds
        self._lock = threading.Lock()
        self._failures: dict[str, int] = {}
        self._opened_until: dict[str, float] = {}

    def allow(self, provider: str) -> bool:
        with self._lock:
            until = self._opened_until.get(provider, 0.0)
            if until > time.monotonic():
                return False
            return True

    def record_success(self, provider: str) -> None:
        with self._lock:
            self._failures[provider] = 0
            self._opened_until.pop(provider, None)

    def record_failure(self, provider: str) -> None:
        with self._lock:
            count = self._failures.get(provider, 0) + 1
            self._failures[provider] = count
            if count >= self.failure_threshold:
                self._opened_until[provider] = time.monotonic() + self.cooldown_seconds


def retry_with_backoff(
    fn: Callable[[], Any],
    *,
    retries: int = 2,
    base_delay: float = 0.05,
    cancel_event: threading.Event | None = None,
) -> Any:
    """Retry transient failures with exponential backoff honoring cancellation."""
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        if cancel_event and cancel_event.is_set():
            raise InterruptedError("cancelled")
        try:
            return fn()
        except Exception as exc:
            last_exc = exc
            if attempt < retries:
                time.sleep(base_delay * (2**attempt))
    assert last_exc is not None
    raise last_exc


def _rss_mb() -> float:
    try:
        kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return round(kb / 1024.0, 2)
    except Exception:
        return 0.0


def _sanitize_pain_report_dict(pain: dict[str, Any]) -> dict[str, Any]:
    pain_copy = dict(pain)
    if isinstance(pain.get("reports"), list):
        pain_copy["reports"] = [
            r
            for r in pain["reports"]
            if isinstance(r, dict) and is_source_persistable(str(r.get("source") or ""))
        ]
    if isinstance(pain.get("clusters"), list):
        cleaned_clusters: list[Any] = []
        for cluster in pain["clusters"]:
            if not isinstance(cluster, dict):
                cleaned_clusters.append(cluster)
                continue
            sources = cluster.get("sources") if isinstance(cluster.get("sources"), dict) else {}
            has_non_persistable = any(not is_source_persistable(str(src)) for src in sources)
            if has_non_persistable:
                c_copy = dict(cluster)
                c_copy["sample_excerpts"] = []
                cleaned_clusters.append(c_copy)
            else:
                cleaned_clusters.append(cluster)
        pain_copy["clusters"] = cleaned_clusters
    return pain_copy


def sanitize_dossier_for_client(dossier: dict[str, Any]) -> dict[str, Any]:
    """Strip non-persistable raw review text (e.g. google_places) before exposing dossier to UI/API."""
    rec = dict(dossier)
    pain = rec.get("pain_intelligence")
    if isinstance(pain, dict):
        rec["pain_intelligence"] = _sanitize_pain_report_dict(pain)
    intel = rec.get("intelligence")
    if isinstance(intel, dict) and isinstance(intel.get("customer"), dict):
        cust = dict(intel["customer"])
        cpain = cust.get("pain_report")
        if isinstance(cpain, dict):
            cust["pain_report"] = _sanitize_pain_report_dict(cpain)
        intel_copy = dict(intel)
        intel_copy["customer"] = cust
        rec["intelligence"] = intel_copy
    return rec


class SearchSession:
    """Thread-safe progressive search state and SSE stream generator."""

    def __init__(self, session_id: str, query: str, *, objective: str = "") -> None:
        self.session_id = session_id
        self.query = query
        self.objective = objective
        self.status: str = "searching"
        self.created_at = utc_now().isoformat()
        self.updated_at = self.created_at
        self.started_monotonic = time.monotonic()
        self.cancel_event = threading.Event()
        self.done_event = threading.Event()
        self._cond = threading.Condition()
        self.events: list[dict[str, Any]] = []
        self.dossiers: dict[str, dict[str, Any]] = {}
        self.ranked_entity_ids: list[str] = []
        self.provider_status: dict[str, str] = {}
        self.provider_errors: dict[str, str] = {}
        self.metrics: dict[str, Any] = {
            "duration_ms": 0.0,
            "first_result_latency_ms": None,
            "discovered_count": 0,
            "enriched_count": 0,
            "opportunities_count": 0,
            "rss_mb": _rss_mb(),
        }
        self._seq = 0

    def emit(self, event_type: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        clean_payload = {
            k: (redact_secrets(v) if isinstance(v, str) else v)
            for k, v in (payload or {}).items()
        }
        with self._cond:
            self._seq += 1
            now_iso = utc_now().isoformat()
            self.updated_at = now_iso
            ev = {
                "seq": self._seq,
                "session_id": self.session_id,
                "event": event_type,
                "timestamp": now_iso,
                "payload": clean_payload,
            }
            self.events.append(ev)
            if event_type == "search.completed":
                self.status = "completed"
                self.done_event.set()
            elif event_type == "search.failed":
                self.status = "failed"
                self.done_event.set()
            elif event_type == "search.cancelled":
                self.status = "cancelled"
                self.done_event.set()
            self._cond.notify_all()
            return ev

    def mark_first_result_if_unset(self) -> None:
        with self._cond:
            if self.metrics["first_result_latency_ms"] is None:
                self.metrics["first_result_latency_ms"] = round(
                    (time.monotonic() - self.started_monotonic) * 1000.0, 2
                )

    def snapshot(self) -> dict[str, Any]:
        with self._cond:
            ordered = [self.dossiers[eid] for eid in self.ranked_entity_ids if eid in self.dossiers]
            seen = set(self.ranked_entity_ids)
            for eid, item in self.dossiers.items():
                if eid not in seen:
                    ordered.append(item)
            self.metrics["duration_ms"] = round(
                (time.monotonic() - self.started_monotonic) * 1000.0, 2
            )
            self.metrics["rss_mb"] = _rss_mb()
            return {
                "session_id": self.session_id,
                "query": self.query,
                "objective": self.objective,
                "status": self.status,
                "created_at": self.created_at,
                "updated_at": self.updated_at,
                "last_seq": self._seq,
                "provider_status": dict(self.provider_status),
                "provider_errors": dict(self.provider_errors),
                "metrics": dict(self.metrics),
                "dossiers": ordered,
                "events_count": len(self.events),
                "recent_events": [
                    {
                        "seq": ev["seq"],
                        "event": ev["event"],
                        "timestamp": ev["timestamp"],
                        "payload": ev["payload"],
                    }
                    for ev in self.events[-12:]
                ],
            }

    def iter_sse(self, *, after_seq: int = 0, heartbeat_seconds: float = 15.0) -> Iterator[str]:
        cursor = max(0, after_seq)
        while True:
            batch: list[dict[str, Any]] = []
            finished = False
            with self._cond:
                while len(self.events) <= cursor and not self.done_event.is_set():
                    notified = self._cond.wait(timeout=heartbeat_seconds)
                    if not notified and len(self.events) <= cursor and not self.done_event.is_set():
                        break
                if len(self.events) > cursor:
                    batch = list(self.events[cursor:])
                    cursor += len(batch)
                finished = self.done_event.is_set() and cursor >= len(self.events)

            if not batch and not finished:
                yield ": heartbeat\n\n"
                continue

            for ev in batch:
                data = json.dumps(ev, ensure_ascii=False)
                yield f"id: {ev['seq']}\nevent: {ev['event']}\ndata: {data}\n\n"
                if ev["event"] in TERMINAL_EVENTS:
                    return

            if finished:
                return


class SpectorBIRuntime:
    """Unified runtime coordinating discovery, enrichment, digital scans, opportunities, and scoring."""

    def __init__(
        self,
        *,
        discovery_orchestrator: MultiSourceDiscoveryOrchestrator,
        web_enricher: WebEnrichmentEngine | None = None,
        cnpj_service: CNPJIntelligenceService | None = None,
        quick_scanner: QuickScanner | None = None,
        deep_scanner: DeepScanner | None = None,
        opportunity_engine: OpportunityEngine | None = None,
        scoring_engine: LeadScoringEngine | None = None,
        opportunity_intelligence_engine: QualifiedOpportunityEngine | None = None,
        pricing_engine: PricingEngine | None = None,
        pricing_config: CommercialPricingConfig | None = None,
        research_controller: ResearchController | None = None,
        repository: SpectorRepository | None = None,
        concurrency: RuntimeConcurrencyConfig | None = None,
        notification_manager: NotificationManager | None = None,
        quota_manager: QuotaManager | None = None,
        telemetry: SpectorTelemetry | None = None,
    ) -> None:
        self.discovery_orchestrator = discovery_orchestrator
        self.web_enricher = web_enricher or WebEnrichmentEngine()
        self.cnpj_service = cnpj_service or CNPJIntelligenceService()
        self.quick_scanner = quick_scanner or QuickScanner(http_client=self.web_enricher.http_client)
        self.deep_scanner = deep_scanner or DeepScanner(quick_scanner=self.quick_scanner)
        self.opportunity_engine = opportunity_engine or OpportunityEngine()
        self.scoring_engine = scoring_engine or LeadScoringEngine()
        self.opportunity_intelligence_engine = (
            opportunity_intelligence_engine or QualifiedOpportunityEngine()
        )
        self.pricing_engine = pricing_engine or PricingEngine()
        self.pricing_config = pricing_config
        self.research_controller = research_controller or ResearchController(
            web_enricher=self.web_enricher,
            cnpj_service=self.cnpj_service,
            quick_scanner=self.quick_scanner,
            collector=None,
        )
        self.repository = repository
        self.concurrency = concurrency or RuntimeConcurrencyConfig()
        self.notification_manager = notification_manager
        self.quota_manager = quota_manager
        self.telemetry = telemetry or SpectorTelemetry()
        self.circuit_breaker = ProviderCircuitBreaker()
        self._http_sem = threading.Semaphore(self.concurrency.http_requests)
        self._lighthouse_sem = threading.Semaphore(self.concurrency.lighthouse_audits)
        self._sessions_lock = threading.Lock()
        self._sessions: dict[str, SearchSession] = {}

    def get_session(self, session_id: str) -> SearchSession | None:
        with self._sessions_lock:
            return self._sessions.get(session_id)

    def start_search(
        self,
        query: str,
        *,
        default_city: str = "",
        default_state: str = "",
        objective: str = "",
        max_candidates: int = 10,
        auto_enrich: bool = True,
        auto_quick_scan: bool = True,
        offered_service_tags: list[str] | None = None,
        run_async: bool = True,
    ) -> SearchSession:
        bounded_max = max(1, min(50, int(max_candidates or 10)))
        session = SearchSession(make_id("spb"), query, objective=objective)
        with self._sessions_lock:
            self._sessions[session.session_id] = session

        def _execute() -> None:
            terminal_emitted = False
            try:
                session.emit(
                    "search.started",
                    {
                        "query": query,
                        "objective": objective,
                        "max_candidates": bounded_max,
                    },
                )
                if session.cancel_event.is_set():
                    session.emit("search.cancelled", {"reason": "cancelled_before_discovery"})
                    terminal_emitted = True
                    return

                def _on_disc_event(etype: str, payload: dict[str, Any]) -> None:
                    if etype == "business.discovered":
                        session.mark_first_result_if_unset()
                    session.emit(etype, payload)

                disc_t0 = time.monotonic()
                disc = self.discovery_orchestrator.search(
                    query,
                    default_city=default_city,
                    default_state=default_state,
                    page_size=bounded_max,
                    max_candidates=bounded_max,
                    cancel_event=session.cancel_event,
                    on_event=_on_disc_event,
                )
                disc_ms = round((time.monotonic() - disc_t0) * 1000.0, 2)
                session.provider_status = dict(disc.provider_status)
                session.provider_errors = {
                    k: redact_secrets(v) for k, v in disc.provider_errors.items()
                }
                session.metrics["discovered_count"] = len(disc.entities)

                for pname, pstatus in disc.provider_status.items():
                    self.telemetry.increment("spector.providers.requests", 1.0, tags={"provider": pname})
                    self.telemetry.record_duration(
                        "spector.providers.latency",
                        disc_ms,
                        tags={"provider": pname},
                        trace_id=session.session_id,
                        stage="discovery",
                        provider=pname,
                    )
                    if pstatus == "unavailable":
                        self.telemetry.increment("spector.providers.errors", 1.0, tags={"provider": pname})

                if disc.ambiguous_pairs:
                    self.telemetry.increment(
                        "spector.entity_resolution.conflicts",
                        float(len(disc.ambiguous_pairs)),
                    )
                if session.metrics["first_result_latency_ms"] is not None:
                    self.telemetry.record_duration(
                        "spector.discovery.first_result_latency",
                        float(session.metrics["first_result_latency_ms"]),
                        trace_id=session.session_id,
                        stage="discovery.first_result",
                    )

                for entity in disc.entities:
                    session.dossiers[entity.entity_id] = self._build_initial_dossier(entity)
                session.ranked_entity_ids = [e.entity_id for e in disc.entities]

                if session.cancel_event.is_set() or disc.cancelled:
                    session.emit("search.cancelled", {"reason": "cancelled_during_discovery"})
                    terminal_emitted = True
                    return

                if auto_enrich and disc.entities:
                    session.emit("enrichment.started", {"count": len(disc.entities)})
                    self._enrich_and_analyze_entities(
                        session,
                        disc.entities,
                        auto_quick_scan=auto_quick_scan,
                        offered_service_tags=offered_service_tags,
                    )

                if session.cancel_event.is_set():
                    session.emit("search.cancelled", {"reason": "cancelled_during_enrichment"})
                    terminal_emitted = True
                    return

                session.metrics["duration_ms"] = round(
                    (time.monotonic() - session.started_monotonic) * 1000.0, 2
                )
                self.telemetry.record_duration(
                    "spector.search.duration",
                    float(session.metrics["duration_ms"]),
                    trace_id=session.session_id,
                    stage="search.completed",
                )
                self.telemetry.increment("spector.llm.tokens", 0.0)
                self.telemetry.record_gauge("spector.opportunity.false_positives", 0.0)
                self.telemetry.record_gauge("spector.api.estimated_cost", 0.0)
                if self.quota_manager is not None:
                    try:
                        billing_ref = getattr(
                            getattr(getattr(self.research_controller, "places_provider", None), "config", None),
                            "billing_account_ref",
                            "default-zero-cost",
                        )
                        qsnap = self.quota_manager.snapshot(billing_ref)
                        used_units = sum(
                            int(row.get("consumed", 0)) + int(row.get("reserved", 0))
                            for row in qsnap.get("skus", [])
                        )
                        self.telemetry.record_gauge("spector.api.quota_used", float(used_units))
                        self.telemetry.record_gauge(
                            "spector.api.estimated_cost",
                            float(qsnap.get("authorized_budget_brl", 0.0)),
                        )
                    except Exception:
                        pass
                session.emit(
                    "search.completed",
                    {
                        "metrics": dict(session.metrics),
                        "ranked_entity_ids": list(session.ranked_entity_ids),
                    },
                )
                if self.repository is not None:
                    try:
                        self.repository.save_investigation_session(
                            session.session_id,
                            query=query,
                            city=default_city,
                            state=default_state,
                            status=session.status,
                            provider_status=session.provider_status,
                            metrics=session.metrics,
                        )
                    except Exception:
                        pass
                terminal_emitted = True
            except Exception as exc:
                session.emit(
                    "search.failed",
                    {"error": f"{type(exc).__name__}: {str(exc)[:240]}"},
                )
                terminal_emitted = True
            finally:
                if not terminal_emitted:
                    session.emit("search.failed", {"error": "unexpected_termination"})

        if run_async:
            t = threading.Thread(target=_execute, name=f"spector-bi-{session.session_id}", daemon=True)
            t.start()
        else:
            _execute()
        return session

    def _build_initial_dossier(self, entity: ResolvedEntity) -> dict[str, Any]:
        attrs = {k: v.model_dump(mode="json") for k, v in entity.field_attributes.items()}
        web_val = entity.field_attributes.get("website", FieldAttribute(field="website")).value
        phone_val = entity.field_attributes.get("phone", FieldAttribute(field="phone")).value
        addr_val = entity.field_attributes.get("address", FieldAttribute(field="address")).value
        city_val = entity.field_attributes.get("city", FieldAttribute(field="city")).value
        state_val = entity.field_attributes.get("state", FieldAttribute(field="state")).value
        cnpj_val = entity.field_attributes.get("cnpj", FieldAttribute(field="cnpj")).value
        social_val = entity.field_attributes.get("social_profiles", FieldAttribute(field="social_profiles")).value or {}
        return {
            "entity_id": entity.entity_id,
            "company_id": entity.entity_id,
            "company_name": entity.canonical_name,
            "legal_name": entity.canonical_name,
            "aliases": list(entity.aliases),
            "sources": list(entity.sources),
            "website": web_val,
            "phone": phone_val,
            "address": addr_val,
            "city": city_val,
            "state": state_val,
            "document_number": cnpj_val,
            "social_profiles": social_val,
            "field_attributes": attrs,
            "quick_scan": None,
            "deep_scan": None,
            "opportunities": [],
            "primary_opportunity": "MANUAL_REVIEW",
            "blocked_opportunities": [],
            "score": None,
        }

    def _process_one_entity(
        self,
        session: SearchSession,
        entity: ResolvedEntity,
        *,
        peer_entities: list[ResolvedEntity] | None = None,
        auto_quick_scan: bool,
        offered_service_tags: list[str] | None,
    ) -> tuple[str, dict[str, Any], Any]:
        if session.cancel_event.is_set():
            raise InterruptedError("cancelled")

        scan_t0: list[float] = []

        def _on_research_event(event_type: str, payload: dict[str, Any]) -> None:
            if event_type == "analysis.started":
                scan_t0.append(time.monotonic())
            elif event_type == "analysis.completed" and scan_t0:
                self.telemetry.record_duration(
                    "spector.website_scan.duration",
                    (time.monotonic() - scan_t0.pop(0)) * 1000.0,
                    tags={"mode": "quick_scan"},
                    trace_id=session.session_id,
                    stage="quick_scan",
                )
            session.emit(event_type, payload)

        with self._http_sem:
            research = self.research_controller.investigate(
                entity,
                peer_entities=peer_entities,
                session_id=session.session_id,
                auto_quick_scan=auto_quick_scan,
                cancel_event=session.cancel_event,
                on_event=_on_research_event,
            )

        attrs = dict(research.field_attributes)
        quick_rep = research.quick_scan
        verified_site = research.digital.website

        session.emit(
            "intelligence.updated",
            {
                "entity_id": entity.entity_id,
                "digital_maturity_score": research.digital.digital_maturity_score,
                "pains_identified_count": research.customer.pain_report.pains_identified_count,
                "competitors_analyzed": research.competitive.competitors_analyzed,
                "sufficiency_sufficient": research.sufficiency.sufficient,
                "skipped_steps": list(research.sufficiency.skipped_steps),
                "sources_consulted": sum(1 for t in research.investigation_trace if t.status == "consulted"),
                "sources_skipped": sum(1 for t in research.investigation_trace if t.status == "skipped"),
            },
        )

        assessment = self.opportunity_engine.evaluate(
            entity.entity_id,
            attrs,
            quick_scan=quick_rep,
        )
        score_res = self.scoring_engine.score(
            entity.entity_id,
            attrs,
            assessment,
            offered_service_tags=offered_service_tags,
        )
        qualified_report = self.opportunity_intelligence_engine.evaluate(research)
        pricing_report = self.pricing_engine.price_report(
            qualified_report,
            economic=research.economic,
            config=self.pricing_config,
        )
        self.telemetry.record_gauge("spector.enrichment.coverage", float(score_res.information_coverage))
        conflict_fields = sum(1 for a in attrs.values() if a.status == FieldStatus.CONFLICTING)
        if conflict_fields:
            self.telemetry.increment("spector.entity_resolution.conflicts", float(conflict_fields))
        session.emit(
            "opportunity.updated",
            {
                "entity_id": entity.entity_id,
                "primary_opportunity": assessment.primary_opportunity.value,
                "commercial_score": score_res.commercial_score,
                "priority": score_res.priority,
                "opportunity_score": qualified_report.primary_opportunity_score,
                "commercial_readiness": qualified_report.commercial_readiness,
                "pricing_status": pricing_report.status,
                "pricing_confidence": pricing_report.pricing_confidence,
            },
        )
        session.emit(
            "pricing.updated",
            {
                "entity_id": entity.entity_id,
                "status": pricing_report.status,
                "pricing_confidence": pricing_report.pricing_confidence,
                "pending_information": list(pricing_report.pending_information),
            },
        )

        dossier = dict(session.dossiers[entity.entity_id])
        dossier.update(
            {
                "legal_name": attrs.get("legal_name", FieldAttribute(field="legal_name")).value or entity.canonical_name,
                "trade_name": attrs.get("trade_name", FieldAttribute(field="trade_name")).value,
                "website": verified_site,
                "document_number": attrs.get("cnpj", FieldAttribute(field="cnpj")).value,
                "phone": attrs.get("phone", FieldAttribute(field="phone")).value,
                "email": attrs.get("email", FieldAttribute(field="email")).value,
                "address": attrs.get("address", FieldAttribute(field="address")).value or dossier.get("address"),
                "city": attrs.get("city", FieldAttribute(field="city")).value or dossier.get("city"),
                "state": attrs.get("state", FieldAttribute(field="state")).value or dossier.get("state"),
                "social_profiles": attrs.get("social_profiles", FieldAttribute(field="social_profiles")).value or {},
                "registration_status": attrs.get("registration_status", FieldAttribute(field="registration_status")).value,
                "company_size": attrs.get("company_size", FieldAttribute(field="company_size")).value,
                "cnae_main": attrs.get("cnae_main", FieldAttribute(field="cnae_main")).value,
                "field_attributes": {k: v.model_dump(mode="json") for k, v in attrs.items()},
                "quick_scan": quick_rep.model_dump(mode="json") if quick_rep else None,
                "opportunities": [o.model_dump(mode="json") for o in assessment.opportunities],
                "primary_opportunity": assessment.primary_opportunity.value,
                "blocked_opportunities": assessment.blocked_opportunities,
                "score": score_res.model_dump(mode="json"),
                "intelligence": {
                    "digital": research.digital.model_dump(mode="json"),
                    "customer": research.customer.model_dump(mode="json"),
                    "economic": research.economic.model_dump(mode="json"),
                    "competitive": research.competitive.model_dump(mode="json"),
                    "sufficiency": research.sufficiency.model_dump(mode="json"),
                    "gaps_initial": list(research.gaps_initial),
                    "gaps_remaining": list(research.gaps_remaining),
                    "investigation_trace": [t.model_dump(mode="json") for t in research.investigation_trace],
                    "lighthouse_available": research.lighthouse_available,
                },
                "digital_maturity_score": research.digital.digital_maturity_score,
                "pain_intelligence": research.customer.pain_report.model_dump(mode="json"),
                "competitive_benchmark": research.competitive.model_dump(mode="json"),
                "economic_profile": research.economic.model_dump(mode="json"),
                "qualified_opportunities": [o.model_dump(mode="json") for o in qualified_report.opportunities],
                "opportunity_intelligence": qualified_report.model_dump(mode="json"),
                "opportunity_score": qualified_report.primary_opportunity_score,
                "pricing": pricing_report.model_dump(mode="json"),
                "pricing_confidence": pricing_report.pricing_confidence,
                "commercial_readiness": qualified_report.commercial_readiness,
            }
        )

        if self.repository is not None:
            try:
                self.repository.save_pain_intelligence(
                    entity.entity_id,
                    session.session_id,
                    research.customer.pain_report,
                )
                self.repository.save_competitor_benchmark(
                    entity.entity_id,
                    session.session_id,
                    research.competitive,
                )
                self.repository.save_opportunity_dossier(
                    entity.entity_id,
                    session.session_id,
                    qualified_report=qualified_report,
                    pricing_report=pricing_report,
                    digital_maturity_score=research.digital.digital_maturity_score,
                    evidence_count=research.customer.pain_report.unique_reports_count,
                    economic_profile=research.economic.model_dump(mode="json"),
                    pain_summary={
                        "total_reports_analyzed": research.customer.pain_report.total_reports_analyzed,
                        "negative_reports_count": research.customer.pain_report.negative_reports_count,
                        "pains_identified_count": research.customer.pain_report.pains_identified_count,
                        "out_of_portfolio_pains_count": research.customer.pain_report.out_of_portfolio_pains_count,
                    },
                    dossier_snapshot=sanitize_dossier_for_client(dossier),
                )
            except Exception:
                pass
        return entity.entity_id, dossier, score_res

    def _enrich_and_analyze_entities(
        self,
        session: SearchSession,
        entities: list[ResolvedEntity],
        *,
        auto_quick_scan: bool,
        offered_service_tags: list[str] | None,
    ) -> None:
        scores_by_id: dict[str, Any] = {}
        with ThreadPoolExecutor(max_workers=self.concurrency.business_enrichment) as pool:
            futures = {}
            for ent in entities:
                if session.cancel_event.is_set():
                    break
                futures[
                    pool.submit(
                        self._process_one_entity,
                        session,
                        ent,
                        peer_entities=entities,
                        auto_quick_scan=auto_quick_scan,
                        offered_service_tags=offered_service_tags,
                    )
                ] = ent.entity_id

            for future in as_completed(futures):
                if session.cancel_event.is_set():
                    break
                try:
                    eid, dossier, score_res = future.result()
                    session.dossiers[eid] = dossier
                    scores_by_id[eid] = score_res
                    session.metrics["enriched_count"] = len(scores_by_id)
                    session.metrics["opportunities_count"] = sum(
                        1
                        for d in session.dossiers.values()
                        if d.get("primary_opportunity") not in (None, "MANUAL_REVIEW", "NO_OPPORTUNITY")
                    )
                    ranked = self.scoring_engine.rank(list(scores_by_id.values()))
                    ranked_ids = [r.entity_id for r in ranked]
                    for rem_id in session.dossiers:
                        if rem_id not in ranked_ids:
                            ranked_ids.append(rem_id)
                    session.ranked_entity_ids = ranked_ids
                except InterruptedError:
                    break
                except Exception:
                    continue

    def cancel_search(self, session_id: str) -> bool:
        session = self.get_session(session_id)
        if session is None:
            return False
        session.cancel_event.set()
        if not session.done_event.is_set():
            session.emit("search.cancelled", {"reason": "cancelled_by_user"})
        return True

    def run_deep_scan(
        self,
        url: str,
        *,
        entity_id: str,
        field_attributes: dict[str, Any],
        offered_service_tags: list[str] | None = None,
    ) -> dict[str, Any]:
        scan_t0 = time.monotonic()
        with self._lighthouse_sem:
            deep = self.deep_scanner.scan(url)
        self.telemetry.record_duration(
            "spector.website_scan.duration",
            (time.monotonic() - scan_t0) * 1000.0,
            tags={"mode": "deep_scan"},
        )
        parsed_attrs = {
            k: (v if isinstance(v, FieldAttribute) else FieldAttribute.model_validate({"field": k, **v}))
            for k, v in (field_attributes or {}).items()
            if isinstance(v, (dict, FieldAttribute))
        }
        assessment = self.opportunity_engine.evaluate(entity_id, parsed_attrs, deep_scan=deep)
        score = self.scoring_engine.score(
            entity_id,
            parsed_attrs,
            assessment,
            offered_service_tags=offered_service_tags,
        )
        return {
            "deep_scan": deep.model_dump(mode="json"),
            "assessment": assessment.model_dump(mode="json"),
            "score": score.model_dump(mode="json"),
        }

    def export_session_records(self, session_id: str) -> list[dict[str, Any]]:
        """Export session dossiers stripping any non-persistable licensed source fields."""
        session = self.get_session(session_id)
        if session is None:
            return []
        snap = session.snapshot()
        cleaned: list[dict[str, Any]] = []
        for item in snap["dossiers"]:
            filtered_attrs = filter_persistable_attributes(item.get("field_attributes") or {})
            rec = dict(item)
            rec["field_attributes"] = filtered_attrs
            # If website/phone only came from non-persistable source, zero them out on export
            if filtered_attrs.get("website", {}).get("value") is None:
                rec["website"] = None
            if filtered_attrs.get("phone", {}).get("value") is None:
                rec["phone"] = None
            # ToS-safe export: drop raw non-persistable review reports (e.g. google_places)
            rec = sanitize_dossier_for_client(rec)
            cleaned.append(rec)
        return cleaned

    def publish_quota_alerts(self, billing_account_ref: str = "default-zero-cost") -> list[dict[str, Any]]:
        if self.quota_manager is None:
            return []
        snap = self.quota_manager.snapshot(billing_account_ref)
        alerts = list(snap.get("alerts") or [])
        if self.notification_manager is not None:
            for alert in alerts:
                self.notification_manager.emit(
                    RuntimeNotification(
                        kind=f"spector.google_places.{alert['level']}",
                        task_id="google_places_quota",
                        message=f"Google Places {alert['display_name']}: {alert['percent']}% ({alert['action']})",
                        payload=alert,
                    )
                )
            cb = snap.get("circuit_breaker") or {}
            if cb.get("blocked"):
                self.notification_manager.emit(
                    RuntimeNotification(
                        kind="spector.google_places.circuit_breaker",
                        task_id="google_places_quota",
                        message=f"Google Places bloqueado por proteção financeira: {cb.get('reason')}",
                        payload=cb,
                    )
                )
        return alerts
