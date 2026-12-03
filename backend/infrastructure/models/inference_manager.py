"""Priority admission and idle lifecycle for local model inference."""

from __future__ import annotations

import threading
import time
from contextlib import contextmanager
from typing import Callable, Iterator


PRIORITIES = {"conversation": 0, "whisper": 0, "research": 1, "diagnostics": 1, "indexing": 2}


class InferenceManager:
    """Serialize model operations and admit waiting work by priority."""

    def __init__(self, *, idle_seconds: float = 300.0, clock: Callable[[], float] = time.monotonic) -> None:
        self.idle_seconds = idle_seconds
        self._clock = clock
        self._condition = threading.Condition()
        self._busy = False
        self._waiters: list[tuple[int, int]] = []
        self._sequence = 0
        self._last_used = clock()

    @contextmanager
    def lease(self, kind: str = "conversation") -> Iterator[None]:
        priority = PRIORITIES.get(kind, 1)
        with self._condition:
            self._sequence += 1
            ticket = (priority, self._sequence)
            self._waiters.append(ticket)
            try:
                while self._busy or ticket != min(self._waiters):
                    self._condition.wait()
                self._waiters.remove(ticket)
                self._busy = True
            except BaseException:
                if ticket in self._waiters:
                    self._waiters.remove(ticket)
                self._condition.notify_all()
                raise
        try:
            yield
        finally:
            with self._condition:
                self._last_used = self._clock()
                self._busy = False
                self._condition.notify_all()

    def unload_if_idle(self, unload: Callable[[], bool]) -> bool:
        """Unload only when no operation or waiter can race with the model."""
        with self._condition:
            if self._busy or self._waiters or self._clock() - self._last_used < self.idle_seconds:
                return False
            self._busy = True
        try:
            return unload()
        finally:
            with self._condition:
                self._last_used = self._clock()
                self._busy = False
                self._condition.notify_all()

    def status(self) -> dict[str, object]:
        with self._condition:
            return {"busy": self._busy, "waiting": len(self._waiters), "idle_seconds": max(0.0, self._clock() - self._last_used)}
