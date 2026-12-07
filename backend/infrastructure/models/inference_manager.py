"""Priority admission and idle lifecycle for local model inference."""

from __future__ import annotations

import threading
import time
from contextlib import contextmanager
from typing import Callable, Iterator


PRIORITIES = {
    "conversation": 0,
    "whisper": 0,
    "voice_asr": 0,
    "voice_llm": 0,
    "voice_tts": 0,
    "research": 1,
    "diagnostics": 1,
    "specialist": 1,
    "indexing": 2,
    "background": 2,
}


class InferenceManager:
    """Serialize model operations and admit waiting work by priority with same-thread re-entrancy."""

    def __init__(
        self,
        *,
        idle_seconds: float = 300.0,
        starvation_age_seconds: float = 2.0,
        clock: Callable[[], float] = time.monotonic,
        on_state_change: Callable[[bool], None] | None = None,
    ) -> None:
        self.idle_seconds = float(idle_seconds)
        self.starvation_age_seconds = max(0.1, float(starvation_age_seconds))
        self._clock = clock
        self._condition = threading.Condition()
        self._busy = False
        self._owner_thread: int | None = None
        self._recursion_depth = 0
        self._active_kind: str | None = None
        # Each waiter entry: [base_priority, sequence, enqueued_at]
        self._waiters: list[tuple[int, int, float]] = []
        self._sequence = 0
        self._last_used = clock()
        self._acquisitions = 0
        self._timeouts = 0
        self._cancellations = 0
        self._max_waiters = 0
        self._listeners: list[Callable[[bool], None]] = []
        if on_state_change is not None:
            self._listeners.append(on_state_change)

    def _effective_key(self, waiter: tuple[int, int, float], now: float) -> tuple[int, int]:
        base_prio, seq, enqueued_at = waiter
        aged_steps = int(max(0.0, now - enqueued_at) // self.starvation_age_seconds)
        return (max(0, base_prio - aged_steps), seq)

    def _next_waiter(self) -> tuple[int, int, float]:
        now = self._clock()
        return min(self._waiters, key=lambda w: self._effective_key(w, now))

    def add_state_listener(self, callback: Callable[[bool], None]) -> None:
        """Register a callback invoked outside the condition lock on busy state transitions."""
        with self._condition:
            if callback not in self._listeners:
                self._listeners.append(callback)

    def holds_lease(self) -> bool:
        """Return True if the calling thread currently holds an active inference lease."""
        tid = threading.get_ident()
        with self._condition:
            return self._busy and self._owner_thread == tid

    def _notify_listeners(self, active: bool) -> None:
        with self._condition:
            listeners = list(self._listeners)
        for callback in listeners:
            callback(active)

    @contextmanager
    def lease(
        self,
        kind: str = "conversation",
        *,
        timeout: float | None = None,
        cancel_event: threading.Event | None = None,
    ) -> Iterator[None]:
        """Acquire a priority-ordered exclusive lease (re-entrant on the owning thread)."""
        priority = PRIORITIES.get(kind, 1)
        tid = threading.get_ident()
        acquired_fresh = False
        with self._condition:
            if cancel_event is not None and cancel_event.is_set():
                self._cancellations += 1
                raise InterruptedError(f"Inference lease cancelled before wait ({kind})")
            if self._busy and self._owner_thread == tid:
                self._recursion_depth += 1
            else:
                self._sequence += 1
                ticket = (priority, self._sequence, self._clock())
                self._waiters.append(ticket)
                if len(self._waiters) > self._max_waiters:
                    self._max_waiters = len(self._waiters)
                deadline = None if timeout is None else self._clock() + max(0.0, float(timeout))
                try:
                    while self._busy or ticket != self._next_waiter():
                        if cancel_event is not None and cancel_event.is_set():
                            self._cancellations += 1
                            raise InterruptedError(f"Inference lease cancelled while waiting ({kind})")
                        wait_slice: float | None = None
                        if deadline is not None:
                            remaining = deadline - self._clock()
                            if remaining <= 0:
                                self._timeouts += 1
                                raise TimeoutError(
                                    f"Timed out waiting for inference lease ({kind})"
                                )
                            wait_slice = remaining
                        if cancel_event is not None:
                            wait_slice = 0.02 if wait_slice is None else min(wait_slice, 0.02)
                        self._condition.wait(timeout=wait_slice)
                    self._waiters.remove(ticket)
                    self._busy = True
                    self._owner_thread = tid
                    self._recursion_depth = 1
                    self._active_kind = kind
                    self._acquisitions += 1
                    acquired_fresh = True
                except BaseException:
                    if ticket in self._waiters:
                        self._waiters.remove(ticket)
                    self._condition.notify_all()
                    raise
        try:
            if acquired_fresh:
                self._notify_listeners(True)
            yield
        finally:
            notify_inactive = False
            with self._condition:
                self._recursion_depth = max(0, self._recursion_depth - 1)
                if self._recursion_depth == 0:
                    self._last_used = self._clock()
                    self._busy = False
                    self._owner_thread = None
                    self._active_kind = None
                    self._condition.notify_all()
                    notify_inactive = True
            if notify_inactive:
                self._notify_listeners(False)

    def unload_if_idle(self, unload: Callable[[], bool]) -> bool:
        """Unload only when no operation or waiter can race with the model."""
        tid = threading.get_ident()
        with self._condition:
            if self._busy or self._waiters or self._clock() - self._last_used < self.idle_seconds:
                return False
            self._busy = True
            self._owner_thread = tid
            self._recursion_depth = 1
            self._active_kind = "unload"
        try:
            return unload()
        finally:
            with self._condition:
                self._last_used = self._clock()
                self._recursion_depth = 0
                self._busy = False
                self._owner_thread = None
                self._active_kind = None
                self._condition.notify_all()

    def status(self) -> dict[str, object]:
        """Return a thread-safe snapshot of admission and idle state."""
        with self._condition:
            return {
                "busy": self._busy,
                "waiting": len(self._waiters),
                "idle_seconds": max(0.0, self._clock() - self._last_used),
                "active_kind": self._active_kind,
                "recursion_depth": self._recursion_depth,
                "acquisitions": self._acquisitions,
                "timeouts": self._timeouts,
                "cancellations": self._cancellations,
                "max_waiters": self._max_waiters,
            }
