"""Decoupled, idempotent, persistent typed EventBus (Section 3.4)."""

from __future__ import annotations

import inspect
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable

from backend.contracts.events import Event

from .protocols import EventStoreProtocol, LoggerProtocol


@dataclass(frozen=True)
class EventDispatchResult:
    """Outcome summary returned after publishing a typed Event."""

    event_id: str
    event_type: str
    persisted: bool
    duplicate: bool
    delivered: int
    errors: list[dict[str, str]] = field(default_factory=list)


@dataclass(frozen=True)
class _Subscription:
    subscription_id: str
    pattern: str
    handler: Callable[[Event], Any]
    subscriber_name: str


def _pattern_matches(pattern: str, event_type: str) -> bool:
    if pattern == "*" or pattern == event_type:
        return True
    if pattern.endswith(".*"):
        prefix = pattern[:-1]
        return event_type.startswith(prefix)
    return False


class EventBus:
    """Thread-safe event bus supporting wildcards, fault isolation, idempotency, and replay."""

    def __init__(
        self,
        event_repository: EventStoreProtocol | None = None,
        logger: LoggerProtocol | None = None,
    ) -> None:
        self._event_repository = event_repository
        self._logger = logger
        self._lock = threading.RLock()
        self._subscriptions: list[_Subscription] = []
        self._seen_idempotency_keys: set[str] = set()

    def attach_repository(self, event_repository: EventStoreProtocol) -> None:
        with self._lock:
            self._event_repository = event_repository

    def subscribe(
        self,
        pattern: str,
        handler: Callable[[Event], Any],
        *,
        subscriber_name: str = "",
    ) -> str:
        if not pattern or not callable(handler):
            raise ValueError("Subscription requires a pattern and callable handler")
        sub_id = f"sub_{uuid.uuid4().hex[:12]}"
        name = subscriber_name or getattr(handler, "__name__", sub_id)
        with self._lock:
            self._subscriptions.append(
                _Subscription(
                    subscription_id=sub_id,
                    pattern=pattern.strip(),
                    handler=handler,
                    subscriber_name=name,
                )
            )
        return sub_id

    def unsubscribe(self, subscription_id: str) -> bool:
        with self._lock:
            before = len(self._subscriptions)
            self._subscriptions = [
                sub for sub in self._subscriptions if sub.subscription_id != subscription_id
            ]
            return len(self._subscriptions) < before

    def _prepare_dispatch(
        self, event: Event
    ) -> tuple[Event, bool, bool, list[_Subscription]]:
        validated = Event.model_validate(event)
        persisted = False

        with self._lock:
            repo = self._event_repository
            if validated.idempotency_key:
                if validated.idempotency_key in self._seen_idempotency_keys:
                    return validated, False, True, []
                if repo is not None and validated.persistent:
                    stored, created = repo.append(validated)
                    if not created:
                        self._seen_idempotency_keys.add(validated.idempotency_key)
                        return stored, False, True, []
                    persisted = True
                    validated = stored
                self._seen_idempotency_keys.add(validated.idempotency_key)
            elif repo is not None and validated.persistent:
                stored, _ = repo.append(validated)
                persisted = True
                validated = stored

            targets = [
                sub for sub in self._subscriptions if _pattern_matches(sub.pattern, validated.event_type)
            ]

        return validated, persisted, False, targets

    def publish(self, event: Event) -> EventDispatchResult:
        validated, persisted, duplicate, targets = self._prepare_dispatch(event)
        if duplicate:
            return EventDispatchResult(
                event_id=validated.id,
                event_type=validated.event_type,
                persisted=False,
                duplicate=True,
                delivered=0,
                errors=[],
            )

        delivered = 0
        errors: list[dict[str, str]] = []
        for sub in targets:
            try:
                outcome = sub.handler(validated)
                if inspect.isawaitable(outcome):
                    raise RuntimeError(
                        "Async event handler invoked via synchronous publish(); use publish_async()"
                    )
                delivered += 1
            except Exception as exc:
                errors.append({"subscriber": sub.subscriber_name, "error": str(exc)})
                if self._logger is not None:
                    self._logger.error(
                        "event_bus.handler_error",
                        f"Subscriber '{sub.subscriber_name}' failed for '{validated.event_type}': {exc}",
                        correlation_id=validated.correlation_id,
                        task_id=validated.task_id,
                        session_id=validated.session_id,
                    )

        return EventDispatchResult(
            event_id=validated.id,
            event_type=validated.event_type,
            persisted=persisted,
            duplicate=False,
            delivered=delivered,
            errors=errors,
        )

    async def publish_async(self, event: Event) -> EventDispatchResult:
        validated, persisted, duplicate, targets = self._prepare_dispatch(event)
        if duplicate:
            return EventDispatchResult(
                event_id=validated.id,
                event_type=validated.event_type,
                persisted=False,
                duplicate=True,
                delivered=0,
                errors=[],
            )

        delivered = 0
        errors: list[dict[str, str]] = []
        for sub in targets:
            try:
                outcome = sub.handler(validated)
                if inspect.isawaitable(outcome):
                    await outcome
                delivered += 1
            except Exception as exc:
                errors.append({"subscriber": sub.subscriber_name, "error": str(exc)})
                if self._logger is not None:
                    self._logger.error(
                        "event_bus.handler_error",
                        f"Async subscriber '{sub.subscriber_name}' failed for '{validated.event_type}': {exc}",
                        correlation_id=validated.correlation_id,
                        task_id=validated.task_id,
                        session_id=validated.session_id,
                    )

        return EventDispatchResult(
            event_id=validated.id,
            event_type=validated.event_type,
            persisted=persisted,
            duplicate=False,
            delivered=delivered,
            errors=errors,
        )

    def replay(
        self,
        *,
        event_type: str | None = None,
        task_id: str | None = None,
        correlation_id: str | None = None,
        since: datetime | None = None,
        limit: int = 200,
    ) -> list[Event]:
        with self._lock:
            repo = self._event_repository
        if repo is None:
            return []
        return repo.list_events(
            event_type=event_type,
            task_id=task_id,
            correlation_id=correlation_id,
            since=since,
            limit=limit,
        )
