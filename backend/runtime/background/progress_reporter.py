"""Adaptive progress reporting with anti-spam suppression and event/notification emission (Section 9.6)."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Any

from backend.config.config_manager import ConfigManager
from backend.contracts.events import Event, StandardEventType
from backend.core.event_bus import EventBus
from backend.core.protocols import LoggerProtocol
from backend.runtime.conversation.notification_manager import (
    NotificationManager,
    RuntimeNotification,
)

_HIGH_SIGNAL_KINDS = frozenset(
    {
        "started",
        "discovery",
        "strategy_change",
        "approval_required",
        "failed",
        "blocked",
        "completed",
        "cancelled",
    }
)


@dataclass
class _LastProgressRecord:
    message: str
    percent: float | None
    monotonic_ts: float


class ProgressReporter:
    """Communicates task start, discoveries, failures, and adaptive progress updates."""

    def __init__(
        self,
        config_manager: ConfigManager,
        event_bus: EventBus,
        notification_manager: NotificationManager,
        logger: LoggerProtocol | None = None,
        *,
        min_interval_seconds: float = 0.5,
        min_percent_delta: float = 10.0,
    ) -> None:
        self._config_manager = config_manager
        self._event_bus = event_bus
        self._notification_manager = notification_manager
        self._logger = logger
        self._min_interval_seconds = max(0.0, min_interval_seconds)
        self._min_percent_delta = max(0.0, min_percent_delta)
        self._lock = threading.RLock()
        self._last_progress: dict[str, _LastProgressRecord] = {}
        self._latest_state: dict[str, dict[str, Any]] = {}

    def report(
        self,
        task_id: str,
        kind: str,
        message: str,
        *,
        session_id: str | None = None,
        correlation_id: str | None = None,
        percent: float | None = None,
        payload: dict[str, Any] | None = None,
    ) -> bool:
        cfg = self._config_manager.get()
        norm_kind = kind.strip().lower()
        clean_msg = message.strip()
        extra_payload = dict(payload or {})

        with self._lock:
            self._latest_state[task_id] = {
                "kind": norm_kind,
                "message": clean_msg,
                "percent": percent,
                "payload": extra_payload,
            }

            if norm_kind == "discovery" and not cfg.communication.notify_on_discovery:
                return False
            if norm_kind == "failed" and not cfg.communication.notify_on_failure:
                return False
            if norm_kind == "completed" and not cfg.communication.notify_on_completion:
                return False

            if norm_kind == "progress" and cfg.communication.suppress_redundant_updates:
                if cfg.communication.progress_updates == "minimal":
                    return False
                now = time.monotonic()
                prev = self._last_progress.get(task_id)
                if prev is not None:
                    if prev.message == clean_msg and prev.percent == percent:
                        return False
                    if cfg.communication.progress_updates == "adaptive":
                        elapsed = now - prev.monotonic_ts
                        if percent is not None and prev.percent is not None:
                            pct_delta = abs(percent - prev.percent)
                        else:
                            pct_delta = 0.0
                        if (
                            elapsed < self._min_interval_seconds
                            and pct_delta < self._min_percent_delta
                        ):
                            return False
                self._last_progress[task_id] = _LastProgressRecord(
                    message=clean_msg,
                    percent=percent,
                    monotonic_ts=now,
                )

        self._notification_manager.emit(
            RuntimeNotification(
                kind=norm_kind,
                task_id=task_id,
                session_id=session_id,
                message=clean_msg,
                percent=percent,
                payload=extra_payload,
            )
        )

        if self._logger is not None:
            self._logger.info(
                f"runtime.{norm_kind}",
                clean_msg,
                task_id=task_id,
                session_id=session_id,
                correlation_id=correlation_id,
                data={"percent": percent, **extra_payload},
            )

        if norm_kind == "discovery":
            self._event_bus.publish(
                Event(
                    event_type=StandardEventType.INITIATIVE_DETECTED,
                    source="runtime.progress_reporter",
                    task_id=task_id,
                    session_id=session_id,
                    correlation_id=correlation_id or task_id,
                    payload={"message": clean_msg, **extra_payload},
                )
            )
        elif norm_kind in ("progress", "started", "strategy_change", "approval_required"):
            self._event_bus.publish(
                Event(
                    event_type=StandardEventType.TASK_PROGRESS,
                    source="runtime.progress_reporter",
                    task_id=task_id,
                    session_id=session_id,
                    correlation_id=correlation_id or task_id,
                    payload={
                        "kind": norm_kind,
                        "message": clean_msg,
                        "percent": percent,
                        **extra_payload,
                    },
                )
            )

        return True

    def get_progress(self, task_id: str) -> dict[str, Any] | None:
        with self._lock:
            state = self._latest_state.get(task_id)
            return dict(state) if state is not None else None
