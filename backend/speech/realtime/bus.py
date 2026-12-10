"""Bounded event dispatcher bridging realtime voice events with EventBus and SSE subscribers."""

from __future__ import annotations

import threading
import uuid
from typing import Any

from backend.contracts.events import Event, StandardEventType
from backend.contracts.voice import QueueDropPolicy
from backend.core.event_bus import EventBus

from .protocols import BoundedEventQueue

_HIGH_FREQUENCY_EVENTS = frozenset(
    {
        StandardEventType.VOICE_ASR_PARTIAL.value,
        StandardEventType.VOICE_AUDIO_LEVEL.value,
        StandardEventType.VOICE_LLM_CHUNK.value,
        StandardEventType.VOICE_TTS_CHUNK.value,
    }
)


class VoiceEventDispatcher:
    """Publish voice events to Core EventBus and bounded non-blocking subscriber queues."""

    def __init__(
        self,
        event_bus: EventBus | None = None,
        *,
        subscriber_queue_size: int = 128,
    ) -> None:
        self._event_bus = event_bus
        self._subscriber_queue_size = max(8, int(subscriber_queue_size))
        self._lock = threading.RLock()
        self._subscribers: dict[str, BoundedEventQueue[dict[str, Any]]] = {}

    def subscribe(self, *, maxsize: int | None = None) -> tuple[str, BoundedEventQueue[dict[str, Any]]]:
        sub_id = f"vsub_{uuid.uuid4().hex[:10]}"
        queue = BoundedEventQueue[dict[str, Any]](
            maxsize=maxsize or self._subscriber_queue_size,
            drop_policy=QueueDropPolicy.DROP_OLDEST,
            name=f"voice_sse_{sub_id}",
        )
        with self._lock:
            self._subscribers[sub_id] = queue
        return sub_id, queue

    def unsubscribe(self, sub_id: str) -> bool:
        with self._lock:
            queue = self._subscribers.pop(sub_id, None)
        if queue is not None:
            queue.close()
            return True
        return False

    def publish(
        self,
        event_type: StandardEventType | str,
        *,
        session_id: str,
        payload: dict[str, Any] | None = None,
        source: str = "speech.realtime",
        persistent: bool | None = None,
    ) -> Event:
        ev_type = event_type.value if isinstance(event_type, StandardEventType) else str(event_type)
        is_persistent = (
            (ev_type not in _HIGH_FREQUENCY_EVENTS) if persistent is None else bool(persistent)
        )
        event = Event(
            event_type=ev_type,
            source=source,
            session_id=session_id,
            payload=dict(payload or {}),
            persistent=is_persistent,
        )
        if self._event_bus is not None:
            self._event_bus.publish(event)

        wire = {
            "id": event.id,
            "event_type": event.event_type,
            "session_id": event.session_id,
            "payload": event.payload,
            "timestamp": event.timestamp.isoformat(),
        }
        with self._lock:
            queues = list(self._subscribers.values())
        for queue in queues:
            queue.put(wire)
        return event

    def subscriber_count(self) -> int:
        with self._lock:
            return len(self._subscribers)
