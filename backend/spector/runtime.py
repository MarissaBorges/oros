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
from backend.spector.business.evidence import filter_persistable_attributes
from backend.spector.business.opportunity import OpportunityEngine
from backend.spector.business.schemas import FieldAttribute, FieldStatus
from backend.spector.business.scoring import LeadScoringEngine
from backend.spector.digital.deep_scan import DeepScanner
from backend.spector.digital.quick_scan import QuickScanner
from backend.spector.infrastructure.telemetry import SpectorTelemetry
from backend.spector.providers.cnpj_local import CNPJIntelligenceService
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
    "opportunity.updated",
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


class SearchSession:
    """Thread-safe progressive search state and SSE stream generator."""

    def __init__(self, session_id: str, query: str) -> None:
        self.session_id = session_id
        self.query = query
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
                "status": self.status,
                "created_at": self.created_at,
                "updated_at": self.updated_at,
                "provider_status": dict(self.provider_status),
                "provider_errors": dict(self.provider_errors),
                "metrics": dict(self.metrics),
                "dossiers": ordered,
                "events_count": len(self.events),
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
        auto_enrich: bool = True,
        auto_quick_scan: bool = True,
        offered_service_tags: list[str] | None = None,
        run_async: bool = True,
    ) -> SearchSession:
        session = SearchSession(make_id("spb"), query)
        with self._sessions_lock:
            self._sessions[session.session_id] = session

        def _execute() -> None:
            terminal_emitted = False
            try:
                session.emit("search.started", {"query": query})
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
                        qsnap = self.quota_manager.snapshot()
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
        auto_quick_scan: bool,
        offered_service_tags: list[str] | None,
    ) -> tuple[str, dict[str, Any], Any]:
        if session.cancel_event.is_set():
            raise InterruptedError("cancelled")

        attrs: dict[str, FieldAttribute] = dict(entity.field_attributes)
        with self._http_sem:
            web_res = self.web_enricher.enrich_entity(entity, existing_attributes=attrs)
        attrs = dict(web_res.field_attributes)

        cand = entity.members[0].model_copy(
            update={
                "name": entity.canonical_name,
                "website": attrs.get("website", FieldAttribute(field="website")).value or entity.members[0].website,
                "address": attrs.get("address", FieldAttribute(field="address")).value or entity.members[0].address,
                "city": attrs.get("city", FieldAttribute(field="city")).value or entity.members[0].city,
                "state": attrs.get("state", FieldAttribute(field="state")).value or entity.members[0].state,
                "cnpj": attrs.get("cnpj", FieldAttribute(field="cnpj")).value or entity.members[0].cnpj,
            }
        )
        cnpj_res = self.cnpj_service.discover_and_verify(cand, existing_attributes=attrs)
        attrs = dict(cnpj_res.field_attributes)

        verified_site = (
            attrs["website"].value
            if attrs.get("website") and attrs["website"].status in (FieldStatus.VERIFIED, FieldStatus.UNVERIFIED)
            else None
        )
        session.emit(
            "business.updated",
            {
                "entity_id": entity.entity_id,
                "website": verified_site,
                "website_status": attrs.get("website", FieldAttribute(field="website")).status.value,
                "cnpj": attrs.get("cnpj", FieldAttribute(field="cnpj")).value,
            },
        )
        if attrs.get("website") and attrs["website"].status == FieldStatus.VERIFIED:
            session.emit(
                "evidence.verified",
                {
                    "entity_id": entity.entity_id,
                    "field": "website",
                    "value": verified_site,
                    "confidence": attrs["website"].confidence,
                },
            )

        quick_rep = None
        if auto_quick_scan and verified_site and not session.cancel_event.is_set():
            session.emit("analysis.started", {"entity_id": entity.entity_id, "url": verified_site, "mode": "quick_scan"})
            scan_t0 = time.monotonic()
            with self._http_sem:
                quick_rep = self.quick_scanner.scan(verified_site)
            self.telemetry.record_duration(
                "spector.website_scan.duration",
                (time.monotonic() - scan_t0) * 1000.0,
                tags={"mode": "quick_scan"},
                trace_id=session.session_id,
                stage="quick_scan",
            )
            session.emit(
                "analysis.completed",
                {
                    "entity_id": entity.entity_id,
                    "url": verified_site,
                    "status": quick_rep.status,
                    "seo_score": quick_rep.seo_score,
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
            }
        )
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
