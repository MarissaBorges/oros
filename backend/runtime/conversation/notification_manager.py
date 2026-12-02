"""Thread-safe runtime notification delivery store for conversational surfacing."""

from __future__ import annotations

import threading
from collections import deque
from dataclasses import asdict, dataclass, field
from typing import Any, Callable

from backend.contracts.common import make_id, utc_now


@dataclass(frozen=True)
class RuntimeNotification:
    """Structured notification emitted by background execution."""

    kind: str
    task_id: str
    message: str
    session_id: str | None = None
    percent: float | None = None
    payload: dict[str, Any] = field(default_factory=dict)
    id: str = field(default_factory=lambda: make_id("ntf"))
    created_at: str = field(default_factory=lambda: utc_now().isoformat())

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class NotificationManager:
    """Bounded thread-safe buffer and subscriber dispatcher for runtime notifications."""

    def __init__(self, *, max_items: int = 500) -> None:
        self._lock = threading.RLock()
        self._items: deque[RuntimeNotification] = deque(maxlen=max(10, max_items))
        self._subscribers: list[Callable[[RuntimeNotification], None]] = []

    def subscribe(self, callback: Callable[[RuntimeNotification], None]) -> None:
        with self._lock:
            self._subscribers.append(callback)

    def emit(self, notification: RuntimeNotification) -> None:
        with self._lock:
            self._items.append(notification)
            callbacks = list(self._subscribers)
        for cb in callbacks:
            try:
                cb(notification)
            except Exception:
                pass

    def list_notifications(
        self,
        *,
        session_id: str | None = None,
        task_id: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        bounded = max(1, min(int(limit), 500))
        with self._lock:
            items = list(self._items)
        filtered = [
            item
            for item in items
            if (session_id is None or item.session_id == session_id)
            and (task_id is None or item.task_id == task_id)
        ]
        return [item.to_dict() for item in filtered[-bounded:]]

    def consume(
        self,
        *,
        session_id: str | None = None,
        task_id: str | None = None,
    ) -> list[dict[str, Any]]:
        with self._lock:
            kept: deque[RuntimeNotification] = deque(maxlen=self._items.maxlen)
            consumed: list[dict[str, Any]] = []
            for item in self._items:
                matches_session = session_id is None or item.session_id == session_id
                matches_task = task_id is None or item.task_id == task_id
                if matches_session and matches_task:
                    consumed.append(item.to_dict())
                else:
                    kept.append(item)
            self._items = kept
            return consumed
