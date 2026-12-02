"""Cooperative task cancellation and pause/resume coordination (AUT-04)."""

from __future__ import annotations

import threading
import time
from typing import Callable


class TaskCancelledError(Exception):
    """Raised inside a cooperative worker when a task is cancelled."""


class CancellationToken:
    """Thread-safe cancellation/pause token with cleanup hook execution."""

    def __init__(self, task_id: str) -> None:
        self.task_id = task_id
        self._cancelled = threading.Event()
        self._paused = threading.Event()
        self._reason = ""
        self._cleanup_hooks: list[Callable[[], None]] = []
        self._lock = threading.RLock()

    @property
    def is_cancelled(self) -> bool:
        return self._cancelled.is_set()

    @property
    def is_paused(self) -> bool:
        return self._paused.is_set()

    @property
    def reason(self) -> str:
        with self._lock:
            return self._reason

    def register_cleanup(self, fn: Callable[[], None]) -> None:
        with self._lock:
            if self._cancelled.is_set():
                # Execute immediately if already cancelled.
                hooks = [fn]
            else:
                self._cleanup_hooks.append(fn)
                return
        for hook in hooks:
            try:
                hook()
            except Exception:
                pass

    def cancel(self, reason: str = "") -> None:
        with self._lock:
            already = self._cancelled.is_set()
            if reason:
                self._reason = reason
            self._cancelled.set()
            self._paused.clear()
            hooks = list(self._cleanup_hooks) if not already else []
            self._cleanup_hooks.clear()
        for hook in hooks:
            try:
                hook()
            except Exception:
                pass

    def pause(self, reason: str = "") -> None:
        with self._lock:
            if self._cancelled.is_set():
                return
            if reason:
                self._reason = reason
            self._paused.set()

    def resume(self) -> None:
        with self._lock:
            self._paused.clear()

    def check_cancelled(self) -> None:
        if self._cancelled.is_set():
            raise TaskCancelledError(self.reason or f"Task '{self.task_id}' cancelled")

    def wait_if_paused(self, poll_interval: float = 0.02) -> bool:
        was_paused = False
        while self._paused.is_set() and not self._cancelled.is_set():
            was_paused = True
            time.sleep(poll_interval)
        self.check_cancelled()
        return was_paused


class CancellationManager:
    """Registry of active CancellationTokens keyed by task ID."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._tokens: dict[str, CancellationToken] = {}

    def create_token(self, task_id: str) -> CancellationToken:
        with self._lock:
            token = CancellationToken(task_id)
            self._tokens[task_id] = token
            return token

    def get_token(self, task_id: str) -> CancellationToken | None:
        with self._lock:
            return self._tokens.get(task_id)

    def cancel(self, task_id: str, reason: str = "") -> bool:
        with self._lock:
            token = self._tokens.get(task_id)
        if token is None:
            return False
        token.cancel(reason)
        return True

    def pause(self, task_id: str, reason: str = "") -> bool:
        with self._lock:
            token = self._tokens.get(task_id)
        if token is None:
            return False
        token.pause(reason)
        return True

    def resume(self, task_id: str) -> bool:
        with self._lock:
            token = self._tokens.get(task_id)
        if token is None:
            return False
        token.resume()
        return True

    def clear(self, task_id: str) -> None:
        with self._lock:
            self._tokens.pop(task_id, None)
