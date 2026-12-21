"""EVT-01 trigger registry, deterministic matching, conditions, and dispatch."""

from __future__ import annotations

import hashlib
import re
import threading
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from backend.contracts.event_triggers import (
    ConditionResult,
    EventActivation,
    EventTrigger,
    TriggerType,
)
from backend.contracts.events import Event
from backend.contracts.common import make_id, utc_now
from backend.infrastructure.persistence.repositories.event_triggers import SQLiteEventTriggerRepository


def normalize_phrase(text: str) -> str:
    folded = unicodedata.normalize("NFD", text.casefold())
    unaccented = "".join(char for char in folded if unicodedata.category(char) != "Mn")
    return " ".join(re.sub(r"[^\w\s]", " ", unaccented, flags=re.UNICODE).split())


class EventTriggerService:
    def __init__(self, context: Any, repository: SQLiteEventTriggerRepository, background_runtime: Any) -> None:
        self.context = context
        self.repository = repository
        self.background_runtime = background_runtime
        self.tracer = None
        self._lock = threading.RLock()
        self._subscribed = False
        self._last_schedule_check = 0.0
        self._session = {"active": True, "locked_at": None, "locked_duration_seconds": None}
        self.linux_adapter = None
        background_runtime.register_tick_handler(self._schedule_tick)

    @property
    def session_state(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._session)

    def create(self, data: dict[str, Any]) -> EventTrigger:
        trigger = EventTrigger.model_validate(data)
        with self._lock:
            self._assert_unique_phrases(trigger)
            if self.repository.get(trigger.id) is not None:
                raise ValueError(f"Trigger '{trigger.id}' already exists")
            saved = self.repository.save(trigger)
            self._record_registry_change("event.trigger_created", saved)
            self._sync_linux_adapter()
            return saved

    def update(self, trigger_id: str, updates: dict[str, Any]) -> EventTrigger | None:
        with self._lock:
            current = self.repository.get(trigger_id)
            if current is None:
                return None
            data = current.model_dump(mode="json")
            data.update({key: value for key, value in updates.items() if key not in {"id", "created_at"}})
            data["updated_at"] = utc_now().isoformat()
            updated = EventTrigger.model_validate(data)
            self._assert_unique_phrases(updated, excluding=trigger_id)
            saved = self.repository.save(updated)
            event_type = "event.trigger_enabled" if saved.enabled and not current.enabled else "event.trigger_disabled" if current.enabled and not saved.enabled else "event.trigger_updated"
            self._record_registry_change(event_type, saved)
            self._sync_linux_adapter()
            return saved

    def set_enabled(self, trigger_id: str, enabled: bool) -> EventTrigger | None:
        return self.update(trigger_id, {"enabled": enabled})

    def delete(self, trigger_id: str) -> bool:
        with self._lock:
            trigger = self.repository.get(trigger_id)
            deleted = self.repository.delete(trigger_id)
            if deleted and trigger is not None:
                self._record_registry_change("event.trigger_deleted", trigger)
                self._sync_linux_adapter()
            return deleted

    def list(self) -> list[EventTrigger]:
        return self.repository.list()

    def get(self, trigger_id: str) -> EventTrigger | None:
        return self.repository.get(trigger_id)

    def _assert_unique_phrases(self, candidate: EventTrigger, *, excluding: str | None = None) -> None:
        if candidate.type not in {TriggerType.VOICE, TriggerType.TEXT}:
            return
        own = {normalize_phrase(p) for p in candidate.parameters.get("phrases", candidate.parameters.get("aliases", []))}
        for other in self.repository.list():
            if other.id == excluding or other.type != candidate.type:
                continue
            aliases = other.parameters.get("phrases", other.parameters.get("aliases", []))
            if own.intersection(normalize_phrase(p) for p in aliases):
                raise ValueError(f"Phrase conflicts with trigger '{other.id}'")

    def match_phrase(self, text: str, *, source: str | None = None) -> EventTrigger | None:
        allowed_types = ({TriggerType.VOICE} if source == "voice" else
                         {TriggerType.TEXT} if source == "text" else
                         {TriggerType.VOICE, TriggerType.TEXT})
        phrase = normalize_phrase(text)
        if not phrase:
            return None
        for trigger in self.repository.list():
            if not trigger.enabled or trigger.type not in allowed_types:
                continue
            aliases = trigger.parameters.get("phrases", trigger.parameters.get("aliases", []))
            if phrase in {normalize_phrase(alias) for alias in aliases}:
                return trigger
        return None

    def activate_phrase(self, text: str, *, source: str, context: dict[str, Any] | None = None) -> dict[str, Any] | None:
        trigger = self.match_phrase(text, source=source)
        if trigger is None:
            return None
        return self.activate(trigger, source=source, context={"phrase": normalize_phrase(text), **(context or {})})

    def activate_manual(self, trigger_id: str, *, context: dict[str, Any] | None = None) -> dict[str, Any]:
        trigger = self.repository.get(trigger_id)
        if trigger is None:
            raise KeyError(trigger_id)
        if trigger.type != TriggerType.MANUAL:
            raise ValueError("Only manual triggers can be activated through the manual endpoint")
        return self.activate(trigger, source="manual", context=context or {})

    def activate(self, trigger: EventTrigger, *, source: str, context: dict[str, Any] | None = None) -> dict[str, Any]:
        started = time.perf_counter()
        now = utc_now()
        ctx = dict(context or {})
        with self._lock:
            try:
                trace_id, owned_trace = self._start_trace(trigger, source, ctx)
            except Exception as exc:
                trace_id, owned_trace = self._trace_id(ctx), False
                self._log("event.trigger_trace_error", trigger_id=trigger.id, source=source, error=str(exc))
            checks: dict[str, bool] = {"enabled": trigger.enabled}
            if source in {"voice", "text"}:
                session_active = True
            else:
                session_active = bool(ctx.get("session_active", self._session["active"]))
            checks["session_active"] = session_active or not trigger.conditions.require_active_session
            dnd_active = self._do_not_disturb()
            checks["do_not_disturb"] = not (trigger.conditions.respect_do_not_disturb and dnd_active)
            if trigger.conditions.minimum_locked_seconds and trigger.type == TriggerType.SYSTEM:
                locked_for = ctx.get("locked_duration_seconds", self._session.get("locked_duration_seconds"))
                checks["minimum_locked_seconds"] = locked_for is not None and float(locked_for) >= trigger.conditions.minimum_locked_seconds
            else:
                checks["minimum_locked_seconds"] = True
            if trigger.conditions.suppress_if_fullscreen:
                checks["fullscreen"] = not self._fullscreen()
            else:
                checks["fullscreen"] = True
            last = self.repository.last_activation(trigger.id)
            checks["cooldown"] = (
                last is None or trigger.conditions.cooldown_seconds == 0
                or (now - last).total_seconds() >= trigger.conditions.cooldown_seconds
            )
            dedup_key = self._dedup_key(trigger, source, ctx, now)
            dedup_window = trigger.conditions.deduplication_seconds
            if trigger.type == TriggerType.SCHEDULE:
                dedup_window = max(dedup_window, 86_400)
            checks["deduplication"] = (
                dedup_window == 0
                or not self.repository.deduplicated(trigger.id, dedup_key, now - timedelta(seconds=dedup_window))
            )
            passed = all(checks.values())
            reason = "authorized" if passed else ",".join(name for name, ok in checks.items() if not ok)
            result = ConditionResult(passed=passed, checks=checks, reason=reason)
            if not passed:
                self._record_suppression(trigger, source, ctx, result, now, trace_id)
                self._log("event.trigger_suppressed", trigger_id=trigger.id, source=source, reason=reason, trace_id=trace_id, latency_ms=round((time.perf_counter() - started) * 1000, 2))
                if owned_trace:
                    self.tracer.finish_trace(
                        trace_id,
                        status="blocked",
                        verification_status="not_applicable",
                        output_summary=f"Trigger suppressed: {reason}",
                    )
                return {"accepted": False, "trigger_id": trigger.id, "reason": reason, "conditions": result.model_dump(mode="json")}

            activation = EventActivation(
                trace_id=trace_id,
                event_id=trigger.event_id,
                trigger_id=trigger.id,
                source=source,
                context=ctx,
                conditions=result,
            )
            activation_event = Event(
                event_type="event.trigger_activated",
                source="event_triggers.dispatcher",
                payload={"activation": activation.model_dump(mode="json")},
                correlation_id=trace_id,
                idempotency_key=activation.activation_id,
            )
            reserved, reserve_reason = self.repository.reserve_activation(
                trigger.id,
                dedup_key,
                now,
                cooldown_seconds=trigger.conditions.cooldown_seconds,
                deduplication_seconds=dedup_window,
                event=activation_event,
            )
            if not reserved:
                if reserve_reason in {"cooldown", "deduplication"}:
                    checks[reserve_reason] = False
                    result = ConditionResult(passed=False, checks=checks, reason=reserve_reason)
                    self._record_suppression(trigger, source, ctx, result, now, trace_id)
                    self._log("event.trigger_suppressed", trigger_id=trigger.id, source=source, reason=reserve_reason, trace_id=trace_id)
                    return {"accepted": False, "trigger_id": trigger.id, "reason": reserve_reason, "conditions": result.model_dump(mode="json")}
                if reserve_reason == "duplicate_activation":
                    return {"accepted": False, "activation": activation.model_dump(mode="json"), "dispatch": {"delivered": 0, "errors": [], "duplicate": True}}
                return {"accepted": False, "trigger_id": trigger.id, "reason": reserve_reason}
            try:
                emitted = self.context.event_bus.publish(activation_event)
                if not emitted.errors:
                    self.repository.mark_activation_published(activation.activation_id, utc_now())
            except Exception as exc:
                if "owned_trace" in locals() and owned_trace:
                    self.tracer.finish_trace(trace_id, status="failed", error=str(exc), verification_status="failed")
                self._log("event.trigger_emit_error", trigger_id=trigger.id, event_id=trigger.event_id, source=source, trace_id=trace_id, error=str(exc))
                return {"accepted": False, "trigger_id": trigger.id, "reason": "dispatch_error", "trace_id": trace_id}
            elapsed = round((time.perf_counter() - started) * 1000, 2)
            self._log("event.trigger_emitted", trigger_id=trigger.id, event_id=trigger.event_id, source=source, activation_id=activation.activation_id, trace_id=trace_id, latency_ms=elapsed, delivered=emitted.delivered, errors=emitted.errors)
            if owned_trace:
                self.tracer.finish_trace(
                    trace_id,
                    status="completed",
                    verification_status="not_applicable",
                    output_summary="Activation emitted; event execution not started",
                )
            return {"accepted": not emitted.duplicate, "activation": activation.model_dump(mode="json"), "dispatch": {"delivered": emitted.delivered, "errors": emitted.errors, "duplicate": emitted.duplicate}}

    def start(self) -> None:
        if not self._subscribed:
            self.context.event_bus.subscribe("*", self._on_event, subscriber_name="event_triggers")
            self._subscribed = True
        self.flush_pending_activations()
        self._sync_linux_adapter()

    def flush_pending_activations(self) -> None:
        for event in self.repository.pending_activations():
            try:
                emitted = self.context.event_bus.publish(event)
                if not emitted.errors:
                    self.repository.mark_activation_published(str(event.idempotency_key), utc_now())
            except Exception as exc:
                self._log("event.trigger_outbox_error", activation_id=event.idempotency_key, error=str(exc))

    def stop(self) -> None:
        adapter = getattr(self, "linux_adapter", None)
        if adapter is not None:
            adapter.stop()
            self.linux_adapter = None

    def _sync_linux_adapter(self) -> None:
        required = self._subscribed and any(
            t.enabled and (
                t.type == TriggerType.SYSTEM
                or (t.type in {TriggerType.MANUAL, TriggerType.SCHEDULE, TriggerType.INTERNAL} and t.conditions.require_active_session)
            )
            for t in self.repository.list()
        )
        if required and self.linux_adapter is None:
            from .linux_adapter import LinuxSessionAdapter

            adapter = LinuxSessionAdapter(self.on_linux_signal, logger=self.context.logger)
            if adapter.start():
                self.linux_adapter = adapter
                with self._lock:
                    self._session.update(adapter.state)
            else:
                with self._lock:
                    self._session["active"] = False
        elif not required and self.linux_adapter is not None:
            self.linux_adapter.stop()
            self.linux_adapter = None

    def _on_event(self, event: Event) -> None:
        if event.event_type.startswith("event.trigger_") or event.source == "event_runner":
            return
        matching = [
            trigger for trigger in self.repository.list()
            if trigger.enabled and trigger.type == TriggerType.INTERNAL and trigger.parameters.get("event_type") == event.event_type
        ]
        if matching:
            self._log("event.trigger_signal_received", signal=event.event_type, event_id=event.id, correlation_id=event.correlation_id, matched_triggers=[trigger.id for trigger in matching])
        for trigger in matching:
            self.activate(trigger, source=f"internal.{event.event_type}", context={"event_id": event.id, "session_id": event.session_id, "correlation_id": event.correlation_id})

    def on_linux_signal(self, signal: str, context: dict[str, Any]) -> None:
        with self._lock:
            self._session.update({
                "active": bool(context.get("session_active", self._session["active"])),
                "locked_at": context.get("locked_at"),
                "locked_duration_seconds": context.get("locked_duration_seconds"),
            })
        self._log("event.trigger_signal_received", signal=signal, context=context)
        self.context.event_bus.publish(
            Event(
                event_type=signal,
                source="system.linux_dbus",
                payload=context,
                persistent=True,
            )
        )

    def _schedule_tick(self) -> None:
        now_mono = time.monotonic()
        if now_mono - self._last_schedule_check < 1:
            return
        self._last_schedule_check = now_mono
        for trigger in self.repository.list():
            if not trigger.enabled or trigger.type != TriggerType.SCHEDULE:
                continue
            try:
                schedule = trigger.parameters["schedule"]
                zone = ZoneInfo(schedule.get("timezone") or self.context.config_manager.get().system.timezone)
                local_now = datetime.now(zone)
                hour, minute = (int(v) for v in schedule["time"].split(":"))
                days = schedule.get("days", list(range(7)))
                if local_now.weekday() not in days or (local_now.hour, local_now.minute) != (hour, minute):
                    continue
                slot = f"{trigger.id}:{local_now.date().isoformat()}:{hour:02d}:{minute:02d}"
                self.activate(trigger, source="schedule.tick", context={"scheduled_at": local_now.isoformat(), "dedup_key": slot, "session_active": self._session["active"]})
            except Exception as exc:
                self._log("event.trigger_schedule_error", trigger_id=trigger.id, error=str(exc))

    def _dedup_key(self, trigger: EventTrigger, source: str, context: dict[str, Any], now: datetime) -> str:
        supplied = context.get("dedup_key") or context.get("phrase") or context.get("event_id") or ""
        window = trigger.conditions.deduplication_seconds
        if not window:
            supplied = make_id("run")
        raw = f"{trigger.id}|{source}|{supplied}"
        return hashlib.sha256(raw.encode()).hexdigest()

    def _do_not_disturb(self) -> bool:
        try:
            from backend.user_prefs import load_user_preferences

            return bool(load_user_preferences().get("doNotDisturb", False))
        except Exception:
            return False

    @staticmethod
    def _fullscreen() -> bool:
        try:
            from backend.desktop import active_windows

            return any(window.get("fullscreen") for window in active_windows())
        except Exception:
            return False

    def _record_suppression(self, trigger: EventTrigger, source: str, context: dict[str, Any], conditions: ConditionResult, now: datetime, trace_id: str) -> None:
        self.context.event_bus.publish(
            Event(
                event_type="event.trigger_suppressed",
                source="event_triggers.dispatcher",
                payload={"trigger_id": trigger.id, "event_id": trigger.event_id, "source": source, "context": context, "conditions": conditions.model_dump(mode="json"), "at": now.isoformat(), "trace_id": trace_id},
                correlation_id=trace_id,
                persistent=True,
            )
        )

    def _record_registry_change(self, event_type: str, trigger: EventTrigger) -> None:
        self.context.event_bus.publish(
            Event(
                event_type=event_type,
                source="event_triggers.api",
                payload={"trigger_id": trigger.id, "event_id": trigger.event_id, "type": trigger.type.value, "enabled": trigger.enabled},
                persistent=True,
            )
        )

    @staticmethod
    def _trace_id(context: dict[str, Any]) -> str:
        try:
            from backend.observability.tracing import current_trace_context

            return current_trace_context().trace_id or str(context.get("correlation_id") or make_id("trace"))
        except Exception:
            return str(context.get("correlation_id") or make_id("trace"))

    def _start_trace(self, trigger: EventTrigger, source: str, context: dict[str, Any]) -> tuple[str, bool]:
        trace_id = self._trace_id(context)
        try:
            from backend.observability.tracing import current_trace_context

            if current_trace_context().trace_id:
                return trace_id, False
        except Exception:
            pass
        if self.tracer is None:
            return trace_id, False
        trace_id = self.tracer.start_trace(
            channel="events",
            origin=source,
            title=f"{trigger.name}: {source}"[:140],
            input_summary=source,
            metadata={
                "flow_type": "direct_operation",
                "trigger_id": trigger.id,
                "event_id": trigger.event_id,
                "parent_correlation_id": context.get("correlation_id"),
            },
        )
        return trace_id, True

    def _log(self, name: str, **data: Any) -> None:
        logger = getattr(self.context, "logger", None)
        if logger is not None:
            logger.info(name, name.replace(".", " "), data=data)
