"""EventBus consumer and bounded runner for persisted OROS event definitions."""

from __future__ import annotations

import concurrent.futures
import os
import threading
import time
from datetime import datetime, timezone
from typing import Any, Callable

from backend.contracts.event_execution import (
    EventDefinition,
    EventModule,
    ModuleResult,
    PresentationPayload,
    PresentationScene,
)
from backend.contracts.event_triggers import EventActivation
from backend.contracts.events import Event
from backend.contracts.integrations import NewsItem
from backend.contracts.policies import PermissionLevel
from backend.contracts.tasks import Task, TaskState
from backend.contracts.tools import ToolCallRequest
from backend.infrastructure.persistence.database import SQLiteDatabase
from backend.infrastructure.persistence.repositories.event_execution import SQLiteEventExecutionRepository
from backend.events.presentation_window import PresentationWindow
from backend.events.rss_source import FEEDS, RssSource


class EventRunner:
    """Runs read-only modules from authorized activation events; never invokes the general LLM runtime."""

    MODULES = {
        "welcome": "Contextual greeting",
        "motivation": "Deterministic motivational message",
        "daily_tasks": "Tasks stored in the OROS task repository",
        "weekly_focus": "Active objectives stored in Knowledge/Focus",
        "progress": "Progress from local objectives and task states",
        "news": "Relevant news through the authorized OROS web research tool",
        "technology": "Technology updates through the authorized OROS web research tool",
        "email": "Authorized email integration",
        "calendar": "Authorized calendar integration",
        "weather": "Configured weather provider",
    }

    def __init__(self, context: Any, db: SQLiteDatabase, background_runtime: Any, *, tool_registry: Any | None = None) -> None:
        self.context = context
        self.background_runtime = background_runtime
        self.tool_registry = tool_registry
        self.repository = SQLiteEventExecutionRepository(db)
        self.rss_source = RssSource()
        self.presentation_window = PresentationWindow()
        self._lock = threading.RLock()
        self._futures: dict[str, str] = {}
        self._subscription: str | None = None
        self._stopped = False
        self.background_runtime.register_handler("oros_event_execution", self._run_background)

    def start(self) -> None:
        self.presentation_window.resume()
        self._seed_defaults()
        with self._lock:
            self._stopped = False
            if self._subscription is None:
                self._subscription = self.context.event_bus.subscribe(
                    "event.trigger_activated", self._on_activation, subscriber_name="event_runner"
                )
        for event in self.context.event_bus.replay(event_type="event.trigger_activated", limit=2000):
            self._on_activation(event, recovering=True)

    def stop(self) -> None:
        self.presentation_window.shutdown()
        with self._lock:
            self._stopped = True
            execution_ids = self.repository.list_active_executions(owner_pid=os.getpid())
            subscription, self._subscription = self._subscription, None
        for execution_id in execution_ids:
            record = self.repository.get_execution(execution_id)
            if record and record["status"] in {"pending", "running"}:
                try:
                    self.background_runtime.cancel_task(execution_id, reason="Application shutdown")
                except (KeyError, ValueError):
                    pass
                self.repository.update_execution(execution_id, status="cancelled", error="Application shutdown")
        if subscription:
            self.context.event_bus.unsubscribe(subscription)
        for name in ("weather_source", "technology_sources"):
            source = getattr(self, name, None)
            client = getattr(source, "client", None)
            if client is not None:
                client.close()
            if source is not None:
                delattr(self, name)

    def list_events(self) -> list[EventDefinition]:
        return self.repository.list_definitions()

    def get_event(self, event_id: str) -> EventDefinition | None:
        return self.repository.get_definition(event_id)

    def save_event(self, payload: dict[str, Any]) -> EventDefinition:
        definition = EventDefinition.model_validate(payload)
        for module in definition.modules:
            self._validate_module(module)
        return self.repository.save_definition(definition)

    def create_event(self, payload: dict[str, Any]) -> EventDefinition:
        definition = EventDefinition.model_validate(payload)
        for module in definition.modules:
            self._validate_module(module)
        return self.repository.create_definition(definition)

    def update_event(self, event_id: str, patch: dict[str, Any]) -> EventDefinition | None:
        current = self.repository.get_definition(event_id)
        if current is None:
            return None
        merged = current.model_dump(mode="json")
        merged.update(patch)
        merged["id"] = event_id
        return self.save_event(merged)

    def delete_event(self, event_id: str) -> bool:
        return self.repository.delete_definition(event_id)

    def list_modules(self) -> list[dict[str, str]]:
        return [{"id": key, "description": value} for key, value in self.MODULES.items()]

    def get_execution(self, execution_id: str) -> PresentationPayload | None:
        record = self.repository.get_execution(execution_id)
        return self._payload(record) if record else None

    def find_execution(self, activation_id: str) -> str | None:
        with self.repository.db.connect() as conn:
            row = conn.execute("SELECT execution_id FROM event_executions WHERE activation_id=?", (activation_id,)).fetchone()
        return str(row[0]) if row else None

    def get_execution_by_activation(self, activation_id: str) -> PresentationPayload | None:
        record = self.repository.get_by_activation(activation_id)
        return self._payload(record) if record else None

    def cancel_execution(self, execution_id: str) -> bool:
        record = self.repository.get_execution(execution_id)
        if record is None or record["status"] in {"completed", "partial", "failed", "cancelled"}:
            return False
        task = self.context.tasks.get(execution_id)
        if task is not None and task.state not in {TaskState.COMPLETED, TaskState.FAILED, TaskState.CANCELLED}:
            try:
                self.background_runtime.cancel_task(execution_id, reason="Cancelled by authenticated request")
            except (KeyError, ValueError):
                pass
        self.repository.update_execution(execution_id, status="cancelled", error="Cancelled by authenticated request")
        self._publish_progress(execution_id)
        self.presentation_window.close_for(execution_id)
        return True

    def _seed_defaults(self) -> None:
        defaults = (
            EventDefinition(id="cheguei", name="Cheguei", modules=[
                EventModule(id="welcome"), EventModule(id="news"), EventModule(id="technology"),
                EventModule(id="email"), EventModule(id="weekly_focus"), EventModule(id="daily_tasks"),
                EventModule(id="progress"), EventModule(id="motivation"),
            ]),
            EventDefinition(id="bom_dia", name="Bom dia", modules=[
                EventModule(id="welcome"), EventModule(id="motivation"), EventModule(id="technology"),
            ]),
        )
        self.repository.seed_defaults(list(defaults))

    def _on_activation(self, event: Event, recovering: bool = False) -> None:
        if event.event_type != "event.trigger_activated":
            return
        try:
            activation = EventActivation.model_validate(event.payload.get("activation"))
        except Exception as exc:
            self._log("invalid_activation", "failed", {"event_id": event.id, "error": str(exc)})
            return
        if activation.status != "accepted" or not activation.conditions.passed:
            self._log("activation_rejected", "blocked", {"activation_id": activation.activation_id})
            return
        definition = self.repository.get_definition(activation.event_id)
        if definition is None or not definition.enabled:
            self._log("event_unavailable", "unavailable", {"activation_id": activation.activation_id, "event_id": activation.event_id})
            return
        with self._lock:
            if self._stopped or activation.activation_id in self._futures:
                return
        if recovering:
            claimed = self.repository.claim_recovery(activation.activation_id)
            if claimed is None:
                execution_id, created = self.repository.claim_execution(activation.activation_id, definition, activation.trace_id)
                if not created:
                    return
                snapshot = definition
            else:
                if not claimed[1]:
                    return
                execution_id = claimed[0]
                execution = self.repository.get_execution(execution_id)
                if execution is None:
                    return
                snapshot = EventDefinition.model_validate(execution["event"])
        else:
            execution_id, created = self.repository.claim_execution(activation.activation_id, definition, activation.trace_id)
            if not created:
                # A pending claim is recoverable; a live process owns a running claim.
                claimed = self.repository.claim_recovery(activation.activation_id)
                if claimed is None or not claimed[1]:
                    return
                execution_id = claimed[0]
                execution = self.repository.get_execution(execution_id)
                if execution is None:
                    return
                snapshot = EventDefinition.model_validate(execution["event"])
            else:
                snapshot = definition
        with self._lock:
            if self._stopped:
                return
            task = Task(
                id=execution_id, description=f"Coletar evento OROS: {snapshot.name}", origin="event_runner",
                priority=3, state=TaskState.CREATED, correlation_id=activation.trace_id,
                session_id=activation.context.get("session_id"), required_permissions=[PermissionLevel.P0],
                metadata={"_trace": {"trace_id": activation.trace_id}},
            )
            try:
                persisted = self.context.tasks.get(execution_id)
                if persisted is None:
                    self.background_runtime.submit_task(
                        task, handler_name="oros_event_execution",
                        handler_args={"execution_id": execution_id, "activation": activation.model_dump(mode="json"), "event": snapshot.model_dump(mode="json")},
                        dedup_key=activation.activation_id, recoverable=True, idempotent=True, pausable=True,
                    )
                elif persisted.state in {TaskState.QUEUED, TaskState.RUNNING, TaskState.PAUSED} and not self.background_runtime.job_queue.is_known(execution_id, dedup_key=activation.activation_id):
                    self.background_runtime.resume_task(execution_id)
                self._futures[activation.activation_id] = execution_id
            except Exception as exc:
                self.repository.update_execution(execution_id, status="failed", error=f"Unable to enqueue event task: {exc}")
                self._log("execution_enqueue_failed", "failed", {"activation_id": activation.activation_id, "execution_id": execution_id, "error": str(exc)})
                return
        self._log("execution_accepted", "accepted", {"activation_id": activation.activation_id, "execution_id": execution_id, "trace_id": activation.trace_id})

    def _run_background(self, task_context: Any) -> dict[str, Any]:
        args = task_context.task.metadata.get("handler_args") or {}
        activation = EventActivation.model_validate(args["activation"])
        definition = EventDefinition.model_validate(args["event"])
        execution_id = str(args["execution_id"])
        try:
            self._run(execution_id, activation, definition, task_context)
            record = self.repository.get_execution(execution_id)
            return {"execution_id": execution_id, "status": record["status"] if record else "failed"}
        except Exception as exc:
            self.repository.update_execution(execution_id, status="failed", error=str(exc))
            self._publish_progress(execution_id)
            self._log("execution_error", "failed", {"activation_id": activation.activation_id, "execution_id": execution_id, "trace_id": activation.trace_id, "error": str(exc)})
            raise
        finally:
            with self._lock:
                self._futures.pop(activation.activation_id, None)

    def _run(self, execution_id: str, activation: EventActivation, definition: EventDefinition, task_context: Any) -> None:
        if not self.repository.begin_execution(execution_id):
            self._log("duplicate_execution_suppressed", "deduplicated", {"activation_id": activation.activation_id, "execution_id": execution_id, "trace_id": activation.trace_id})
            return
        self._log("execution_started", "running", {"activation_id": activation.activation_id, "execution_id": execution_id, "trace_id": activation.trace_id})
        self._publish_lifecycle("event.execution.started", execution_id, activation)
        threading.Thread(target=self.presentation_window.open, args=(execution_id,), daemon=True).start()
        started = time.perf_counter()
        existing = self.repository.get_execution(execution_id)
        state: dict[str, str] = {item["module_id"]: item["status"] for item in existing["modules"] if item["status"] in {"completed", "unavailable", "failed", "cancelled", "skipped", "indeterminate"}}
        modules = [(i, module) for i, module in enumerate(definition.modules) if module.enabled]
        modules = [(ordinal, module) for ordinal, module in modules if state.get(module.id) in {None, "pending", "running"}]
        while modules:
            if self._cancelled(execution_id, task_context):
                break
            remaining_seconds = definition.timeout_seconds - (time.perf_counter() - started)
            if remaining_seconds <= 0:
                for ordinal, module in list(modules):
                    timed_out = self._result(module, "failed", errors=[f"Event exceeded {definition.timeout_seconds}s execution limit"])
                    self.repository.update_module(execution_id, ordinal, timed_out)
                    state[module.id] = timed_out.status
                    modules.remove((ordinal, module))
                    self._publish_progress(execution_id)
                break
            ready = [(ordinal, module) for ordinal, module in modules if all(state.get(dep) in {"completed"} for dep in module.depends_on)]
            blocked = [(ordinal, module) for ordinal, module in modules if any(state.get(dep) in {"failed", "unavailable", "skipped", "cancelled", "indeterminate"} for dep in module.depends_on)]
            for ordinal, module in blocked:
                result = self._result(module, "skipped", errors=["A dependency did not complete"])
                self.repository.update_module(execution_id, ordinal, result)
                state[module.id] = result.status
                modules.remove((ordinal, module))
                self._publish_progress(execution_id)
            if not ready:
                if modules:
                    for ordinal, module in list(modules):
                        result = self._result(module, "skipped", errors=["Module dependency cycle or unresolved dependency"])
                        self.repository.update_module(execution_id, ordinal, result)
                        state[module.id] = result.status
                        modules.remove((ordinal, module))
                        self._publish_progress(execution_id)
                continue
            batch = ready[:definition.max_concurrency]
            for ordinal, module in batch:
                self.repository.module_state(execution_id, ordinal, "running")
            failed_batch = False
            with concurrent.futures.ThreadPoolExecutor(max_workers=len(batch), thread_name_prefix="oros-event-module") as pool:
                futures = {pool.submit(self._execute_module, module, activation, execution_id): (ordinal, module) for ordinal, module in batch}
                for future, (ordinal, module) in futures.items():
                    if self._cancelled(execution_id, task_context):
                        future.cancel()
                        result = self._result(module, "cancelled", errors=["Execution cancelled"])
                    else:
                        try:
                            result = future.result(timeout=min(module.timeout_seconds, max(0.01, remaining_seconds)))
                        except concurrent.futures.TimeoutError:
                            future.cancel()
                            result = self._result(module, "failed", errors=[f"Module timed out after {module.timeout_seconds}s"])
                        except Exception as exc:
                            result = self._result(module, "failed", errors=[str(exc)])
                    self.repository.update_module(execution_id, ordinal, result)
                    state[module.id] = result.status
                    modules.remove((ordinal, module))
                    self._publish_progress(execution_id)
                    if definition.failure_policy == "fail_fast" and result.status in {"failed", "unavailable"}:
                        failed_batch = True
            if failed_batch:
                for left_ordinal, left_module in list(modules):
                    skipped = self._result(left_module, "skipped", errors=["Stopped by fail_fast policy"])
                    self.repository.update_module(execution_id, left_ordinal, skipped)
                    state[left_module.id] = skipped.status
                    modules.remove((left_ordinal, left_module))
        record = self.repository.get_execution(execution_id)
        if record is None:
            return
        if self._cancelled(execution_id, task_context):
            final_status = "cancelled"
            self.repository.update_execution(execution_id, status="cancelled")
        else:
            statuses = [item["status"] for item in record["modules"]]
            failed_results = any(item["result"].get("errors") for item in record["modules"])
            final_status = "failed" if statuses and all(s in {"failed", "skipped"} for s in statuses) else "partial" if failed_results or any(s not in {"completed", "skipped"} for s in statuses) else "completed"
            self.repository.update_execution(execution_id, status=final_status)
        self._publish_progress(execution_id)
        self._publish_lifecycle("event.collection.completed", execution_id, activation)
        self._publish_lifecycle("event.content.available", execution_id, activation)
        self._log("execution_finished", final_status, {"activation_id": activation.activation_id, "execution_id": execution_id, "trace_id": activation.trace_id, "latency_ms": round((time.perf_counter() - started) * 1000, 2)})

    def _execute_module(self, module: EventModule, activation: EventActivation, execution_id: str) -> ModuleResult:
        started = time.perf_counter()
        now = datetime.now(timezone.utc)
        data: dict[str, Any]
        sources: list[dict[str, Any]] = []
        external_calls: list[dict[str, Any]] = []
        narration: list[dict[str, str]] = []
        status = "completed"
        availability = "available"
        errors: list[str] = []
        if module.id == "welcome":
            title = "Bem-vindo de volta" if activation.event_id == "cheguei" else "Bom dia"
            text = f"{title}."
            data = {"title": title}
            narration = [{"id": "welcome_01", "text": text}]
        elif module.id == "motivation":
            text = "Escolha uma prioridade e avance um passo de cada vez."
            data = {"message": text, "method": "deterministic_template"}
            narration = [{"id": "motivation_01", "text": text}]
        elif module.id == "daily_tasks":
            tasks = self.context.tasks.list_all(limit=min(int(module.config.get("limit", 20)), 100))
            active = [task for task in tasks if task.origin != "event_runner" and task.state in {TaskState.CREATED, TaskState.QUEUED, TaskState.RUNNING, TaskState.AWAITING_APPROVAL}]
            data = {"tasks": [{"id": task.id, "title": task.description, "state": task.state.value, "priority": task.priority, "deadline": task.deadline.isoformat() if task.deadline else None} for task in active]}
            sources = [{"type": "oros_tasks", "timestamp": now.isoformat()}]
            if active:
                narration = [{"id": "daily_tasks_01", "text": f"Você tem {len(active)} tarefa(s) ativa(s)."}]
            else:
                availability = "empty"
        elif module.id == "weekly_focus":
            objectives = self.context.focus.list_active()
            data = {"objectives": [{"id": item.id, "description": item.description, "progress": item.progress, "next_action": item.next_action, "deadline": item.deadline.isoformat() if item.deadline else None} for item in objectives]}
            sources = [{"type": "oros_focus", "timestamp": now.isoformat()}]
            if not objectives:
                availability = "empty"
        elif module.id == "progress":
            objectives = self.context.focus.list_all()
            tasks = [task for task in self.context.tasks.list_all(limit=100) if task.origin != "event_runner"]
            data = {"objectives": [{"id": item.id, "description": item.description, "progress": item.progress, "status": item.status.value} for item in objectives], "tasks": {"completed": sum(t.state == TaskState.COMPLETED for t in tasks), "total": len(tasks)}}
            sources = [{"type": "oros_focus_and_tasks", "timestamp": now.isoformat()}]
            if not objectives and not tasks:
                availability = "empty"
        elif module.id in {"news", "technology"}:
            topics = module.config.get("topics", [])
            query = "notícias gerais" if module.id == "news" else "atualizações tecnológicas " + ", ".join(topics or ["inteligência artificial", "software", "Linux"])
            from backend.user_prefs import load_user_preferences
            feed_keys = module.config.get("sources", [load_user_preferences().get("newsPublicSource", "bbc_news")] if module.id == "news" else ["openai_news"])
            feed_items, cache_hit, feed_errors = self.rss_source.collect(feed_keys, limit=min(int(module.config.get("limit", 5)), 20), topics=topics)
            from backend.integrations.google_flows import collect_news_readonly
            try:
                editions = collect_news_readonly(module.id, min(int(module.config.get("limit", 5)), 20))
                if editions:
                    feed_items = [{"feed": item.source, "url": item.url, "title": item.title, "snippet": item.summary, "published_at": item.published_at.isoformat() if item.published_at else None, "newsletter_id": item.newsletter_id, "collected_at": item.collected_at.isoformat()} for item in editions] + feed_items
                    cache_hit = False
            except Exception:
                feed_errors.append("Newsletter provider unavailable")
            if module.id == "technology" and len(feed_items) < int(module.config.get("limit", 5)):
                from backend.integrations.technology_sources import TechnologySources
                if not hasattr(self, "technology_sources"):
                    self.technology_sources = TechnologySources()
                additions = self.technology_sources.collect(load_user_preferences().get("technologyPublicSource", "off"))
                feed_items.extend({"feed":item.source,"url":item.url,"title":item.title,"snippet":item.summary,"published_at":item.published_at.isoformat() if item.published_at else None,"collected_at":item.collected_at.isoformat(),"kind":item.kind} for item in additions)
            if feed_items:
                normalized = [NewsItem(id=f'{item["feed"]}:{item["url"]}', title=item["title"], source=item["feed"], url=item["url"], summary=item.get("snippet") or None, published_at=datetime.fromisoformat(item["published_at"]) if item.get("published_at") else None, newsletter_id=item.get("newsletter_id"), kind=item.get("kind"), collected_at=datetime.fromisoformat(item.get("collected_at") or now.isoformat())) for item in feed_items]
                from backend.integrations.newsletters import curate
                preferences = load_user_preferences()
                weights = tuple(preferences.get(key, default) for key,default in zip(("newsWeightPreferences","newsWeightContext","newsWeightFreshness","newsWeightSource","newsWeightNovelty"),(30,25,20,15,10)))
                normalized = curate(normalized, topics=topics, context_terms=["Linux", "software", "agentes", "inteligência artificial"] if module.id == "technology" else (), limit=min(int(module.config.get("limit", 5)), 20), weights=weights)
                data = {"query": query, "items": [{**item.model_dump(mode="json", exclude_none=True), "trust": "untrusted"} for item in normalized], "result_count": len(normalized), "trust": "untrusted"}
                sources = [{"url": item.url, "title": item.title, "timestamp": item.published_at.isoformat() if item.published_at else now.isoformat(), "feed": item.source, "trust": "untrusted"} for item in normalized]
                external_calls = [{"tool": "rss", "sources": feed_keys, "cache_hit": cache_hit}]
                return ModuleResult(module_id=module.id, status="completed", availability="available", data=data, narration=[], sources=sources, external_calls=external_calls, errors=feed_errors, latency_ms=(time.perf_counter() - started) * 1000, tokens_used=0, cache_hit=cache_hit, started_at=now, finished_at=datetime.now(timezone.utc))
            try:
                observation = self.tool_registry.execute(
                    ToolCallRequest(
                        tool_name="web_search",
                        arguments={"query": query[:500], "max_results": int(module.config.get("limit", 5)), "save_to_vault": False},
                        task_id=execution_id, correlation_id=activation.trace_id, specialist="knowledge",
                    ),
                    allowed_names={"web_search"}, task_id=execution_id, specialist="knowledge",
                ) if self.tool_registry is not None else None
                if observation is None or not observation.allowed or not isinstance(observation.result, dict):
                    status = "unavailable"
                    availability = "unauthorized" if observation is not None and not observation.allowed else "unavailable"
                    reason = observation.error if observation is not None else "No configured research capability is available"
                    data = {"available": False, "reason": reason or "Research request was not authorized"}
                    errors = feed_errors + [str(data["reason"])]
                    external_calls = [{"tool": "web_search", "status": observation.status if observation is not None else "unavailable", "approval_id": observation.approval_id if observation is not None else None}]
                else:
                    result = observation.result
                    items = result.get("results", [])
                    if not items:
                        status = "unavailable"
                        availability = "empty"
                        errors = feed_errors + ["Research returned no verified public sources"]
                    data = {
                        "query": result.get("query", query),
                        "items": [{"title": item.get("title", ""), "snippet": item.get("snippet", ""), "url": item.get("url", ""), "trust": "untrusted"} for item in items],
                        "result_count": result.get("result_count", len(items)), "trust": "untrusted",
                    }
                    sources = [{"url": item.get("url"), "title": item.get("title"), "sha256": item.get("sha256"), "timestamp": result.get("fetched_at"), "trust": "untrusted"} for item in items]
                    external_calls = [{"tool": "web_search", "status": observation.status, "action_ref": observation.action_ref, "evidence_id": observation.evidence_id}]
            except Exception as exc:
                status = "unavailable"
                availability = "failed"
                data = {"available": False, "reason": f"Research source failed: {type(exc).__name__}"}
                errors = feed_errors + [str(data["reason"])]
                external_calls = [{"tool": "web_search", "status": "failed", "error_type": type(exc).__name__}]
        elif module.id == "weather":
            from backend.integrations.weather import WeatherSource
            from backend.user_prefs import load_user_preferences
            from pathlib import Path
            prefs = load_user_preferences()
            if prefs.get("weatherLatitude") and prefs.get("weatherLongitude"):
                if not hasattr(self, "weather_source"):
                    self.weather_source = WeatherSource(Path(__file__).resolve().parents[2] / "data" / "weather", db=self.repository.db)
                data = self.weather_source.forecast(prefs["weatherLatitude"], prefs["weatherLongitude"])
                availability = data["state"]
                if availability in {"unavailable", "rate_limited", "error", "unauthorized"}: status = "unavailable"
                sources = [{"type": "open_meteo", "timestamp": data.get("collected_at"), "attribution": "Open-Meteo CC BY 4.0"}]
            else:
                data = {"available": False, "reason": "Weather location not configured"}
                status, availability = "unavailable", "not_configured"
        elif module.id in {"email", "calendar"}:
            from backend.integrations.google_flows import collect_readonly
            try:
                collected = collect_readonly(module.id, module.config)
                data = collected or {"available": False, "reason": "Google authorization is required"}
                if collected is None:
                    status, availability = "unavailable", "not_configured"
                else:
                    availability = collected.get("state", "available")
                    sources = [{"type": "google_workspace", "timestamp": now.isoformat()}]
            except Exception as exc:
                data = {"available": False, "reason": "Google provider unavailable"}
                status, availability = "unavailable", "unavailable"
                if getattr(exc, "code", None) == "rate_limited" or getattr(exc, "status", None) == 429:
                    availability = "rate_limited"
                elif getattr(exc, "status", None) in {401, 403} or getattr(exc, "code", None) in {"unauthorized", "token_expired"}:
                    availability = "unauthorized"
        else:
            data = {"available": False, "reason": "No configured provider is available for this module"}
            status = "unavailable"
            availability = "not_configured"
            errors = ["No configured provider is available; no substitute data was generated"]
        return ModuleResult(module_id=module.id, status=status, availability=availability, data=data, narration=narration, sources=sources, external_calls=external_calls, errors=errors, latency_ms=(time.perf_counter() - started) * 1000, tokens_used=0, cache_hit=bool(data.get("cached", False)), started_at=now, finished_at=datetime.now(timezone.utc))

    @staticmethod
    def _result(module: EventModule, status: str, *, errors: list[str]) -> ModuleResult:
        now = datetime.now(timezone.utc)
        return ModuleResult(module_id=module.id, status=status, errors=errors, started_at=now, finished_at=now)

    def _cancelled(self, execution_id: str, task_context: Any) -> bool:
        if task_context.token.is_cancelled:
            return True
        record = self.repository.get_execution(execution_id)
        return record is None or record["status"] == "cancelled"

    def _payload(self, record: dict[str, Any]) -> PresentationPayload:
        event = record["event"]
        module_results: list[ModuleResult] = []
        scenes: list[PresentationScene] = []
        for item in sorted(record["modules"], key=lambda row: row["ordinal"]):
            raw = item["result"]
            if raw:
                result = ModuleResult.model_validate(raw)
            else:
                result = ModuleResult(module_id=item["module_id"], status=item["status"], errors=[item["error"]] if item.get("error") else [])
            module_results.append(result)
            scenes.append(PresentationScene(
                id=result.module_id, type=result.module_id, module_id=result.module_id, status=result.status,
                data=result.data, narration=result.narration,
                semantic_markers=[{"kind": "module_complete", "module_id": result.module_id}] if result.status == "completed" else [],
                sources=result.sources, external_calls=result.external_calls, timestamp=result.finished_at, errors=result.errors,
            ))
        errors = [error for result in module_results for error in result.errors]
        return PresentationPayload(
            event_id=record["event_id"], execution_id=record["execution_id"], activation_id=record["activation_id"],
            trace_id=record["trace_id"], status=record["status"], scenes=scenes, modules=module_results,
            errors=errors, created_at=datetime.fromisoformat(record["created_at"]), updated_at=datetime.fromisoformat(record["updated_at"]),
        )

    def _publish_progress(self, execution_id: str) -> None:
        payload = self.get_execution(execution_id)
        if payload is None:
            return
        try:
            self.context.event_bus.publish(Event(
                event_type="event.execution.updated", source="event_runner", payload=payload.model_dump(mode="json"),
                correlation_id=payload.trace_id, idempotency_key=f"{execution_id}:{payload.updated_at.isoformat()}",
            ))
        except Exception as exc:
            self._log("progress_publish_error", "failed", {"execution_id": execution_id, "error": str(exc)})

    def _publish_lifecycle(self, event_type: str, execution_id: str, activation: EventActivation) -> None:
        try:
            self.context.event_bus.publish(Event(
                event_type=event_type, source="event_runner",
                payload={"activation_id": activation.activation_id, "execution_id": execution_id, "event_id": activation.event_id, "trace_id": activation.trace_id},
                correlation_id=activation.trace_id, idempotency_key=f"{event_type}:{execution_id}",
            ))
        except Exception as exc:
            self._log("lifecycle_publish_error", "failed", {"execution_id": execution_id, "event_type": event_type, "error": str(exc)})

    def _log(self, action: str, status: str, details: dict[str, Any]) -> None:
        try:
            self.context.execution_logs.record(component="event_runner", action=action, status=status, correlation_id=details.get("trace_id"), details=details)
        except Exception:
            self.context.logger.error("event_runner.audit_failed", "Unable to write event execution audit log", data={"action": action})

    def _validate_module(self, module: EventModule) -> None:
        allowed = {
            "welcome": set(), "motivation": set(), "weekly_focus": set(), "progress": set(),
            "daily_tasks": {"limit"}, "news": {"topics", "limit", "sources"}, "technology": {"topics", "limit", "sources"},
            "email": {"unread_only", "priority_only", "limit"}, "calendar": {"days", "limit"},
            "weather": {"location", "units"},
        }
        if module.id not in allowed:
            raise ValueError(f"Unknown module: {module.id}")
        extra = set(module.config) - allowed[module.id]
        if extra:
            raise ValueError(f"Unsupported config for {module.id}: {', '.join(sorted(extra))}")
        if "limit" in module.config and (type(module.config["limit"]) is not int or not 1 <= module.config["limit"] <= 100):
            raise ValueError(f"{module.id}.limit must be an integer from 1 to 100")
        if module.id in {"news", "technology"} and "topics" in module.config and (
            not isinstance(module.config["topics"], list) or len(module.config["topics"]) > 20 or any(not isinstance(topic, str) or not topic.strip() or len(topic) > 80 for topic in module.config["topics"])
        ):
            raise ValueError("technology.topics must be a list of non-empty strings")
        if module.id in {"news", "technology"} and "sources" in module.config and (
            not isinstance(module.config["sources"], list) or len(module.config["sources"]) > 5 or any(not isinstance(key, str) or key not in FEEDS for key in module.config["sources"])
        ):
            raise ValueError(f"{module.id}.sources must contain registered feed identifiers")
        if module.id in {"email"}:
            for key in {"unread_only", "priority_only"} & module.config.keys():
                if type(module.config[key]) is not bool:
                    raise ValueError(f"{module.id}.{key} must be boolean")
        if module.id == "weather" and module.config.get("units", "metric") not in {"metric", "imperial"}:
            raise ValueError("weather.units must be metric or imperial")
        if module.id == "calendar" and "days" in module.config and (type(module.config["days"]) is not int or not 1 <= module.config["days"] <= 30):
            raise ValueError("calendar.days must be an integer from 1 to 30")
        if module.id == "weather" and "location" in module.config and (not isinstance(module.config["location"], str) or not module.config["location"].strip() or len(module.config["location"]) > 120):
            raise ValueError("weather.location must be a non-empty string up to 120 characters")
