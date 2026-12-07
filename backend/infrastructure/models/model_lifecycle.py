"""Idle lifecycle monitor for local LLM and Whisper speech models (OROS-F28)."""

from __future__ import annotations

import threading
import time
from typing import Any, Callable

from backend.config.config_manager import ConfigManager
from backend.contracts.common import utc_now
from backend.contracts.events import Event
from backend.core.event_bus import EventBus
from .inference_runtime import InferenceRuntime


class ModelLifecycle:
    """Periodically unloads idle local LLM and Whisper models without racing active work."""

    def __init__(
        self,
        inference_runtime: InferenceRuntime,
        *,
        speech_pipeline: Any | None = None,
        voice_runtime: Any | None = None,
        config_manager: ConfigManager | None = None,
        event_bus: EventBus | None = None,
        logger: Any | None = None,
        idle_seconds: float | None = None,
        poll_interval_seconds: float | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._inference_runtime = inference_runtime
        self._speech_pipeline = speech_pipeline
        self._voice_runtime = voice_runtime
        self._config_manager = config_manager
        self._event_bus = event_bus
        self._logger = logger
        self._idle_override = idle_seconds
        self._poll_override = poll_interval_seconds
        self._clock = clock
        self._lock = threading.RLock()
        self._running = False
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._unload_count = 0
        self._last_unload_at: str | None = None

    def _effective_idle_seconds(self) -> float:
        if self._idle_override is not None:
            return float(self._idle_override)
        if self._config_manager is not None:
            return float(self._config_manager.get().resources.model_idle_unload_seconds)
        return float(self._inference_runtime.inference_manager.idle_seconds)

    def _effective_poll_interval(self) -> float:
        if self._poll_override is not None:
            return max(0.01, float(self._poll_override))
        if self._config_manager is not None:
            return max(0.05, float(self._config_manager.get().resources.lifecycle_poll_interval_seconds))
        return 15.0

    def check_idle_once(self) -> dict[str, bool]:
        """Run one idle check pass across InferenceRuntime, SpeechPipeline, and VoiceRuntime."""
        has_voice = self._voice_runtime is not None
        if (
            has_voice
            and hasattr(self._voice_runtime, "is_session_active")
            and self._voice_runtime.is_session_active()
        ):
            return {"llm_unloaded": False, "whisper_unloaded": False, "voice_unloaded": False}
        idle_secs = self._effective_idle_seconds()
        self._inference_runtime.inference_manager.idle_seconds = idle_secs
        llm_unloaded = bool(self._inference_runtime.unload_if_idle())
        whisper_unloaded = False
        if self._speech_pipeline is not None and hasattr(self._speech_pipeline, "unload_if_idle"):
            whisper_unloaded = bool(self._speech_pipeline.unload_if_idle(idle_secs))
        voice_unloaded = False
        if has_voice and hasattr(self._voice_runtime, "unload_if_idle"):
            voice_unloaded = bool(self._voice_runtime.unload_if_idle(idle_secs))

        if llm_unloaded or whisper_unloaded or voice_unloaded:
            with self._lock:
                self._unload_count += int(llm_unloaded) + int(whisper_unloaded) + int(voice_unloaded)
                self._last_unload_at = utc_now().isoformat()
            payload: dict[str, Any] = {
                "llm_unloaded": llm_unloaded,
                "whisper_unloaded": whisper_unloaded,
                "idle_seconds": idle_secs,
            }
            if has_voice:
                payload["voice_unloaded"] = voice_unloaded
            if self._logger is not None:
                self._logger.info(
                    "model.idle_unloaded",
                    "Idle model(s) unloaded cleanly",
                    data=payload,
                )
            if self._event_bus is not None:
                self._event_bus.publish(
                    Event(
                        event_type="model.unloaded",
                        source="infrastructure.model_lifecycle",
                        payload=payload,
                    )
                )
        result = {"llm_unloaded": llm_unloaded, "whisper_unloaded": whisper_unloaded}
        if has_voice:
            result["voice_unloaded"] = voice_unloaded
        return result

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            if self._stop_event.wait(timeout=self._effective_poll_interval()):
                break
            try:
                self.check_idle_once()
            except Exception as exc:
                if self._logger is not None:
                    self._logger.error(
                        "model.lifecycle_error",
                        f"Model lifecycle loop error: {exc}",
                    )

    def start(self) -> "ModelLifecycle":
        """Start the background idle-unload monitor thread."""
        with self._lock:
            if self._running:
                return self
            self._stop_event.clear()
            self._running = True
            self._thread = threading.Thread(
                target=self._loop,
                name="oros-model-lifecycle",
                daemon=True,
            )
            self._thread.start()
            return self

    def stop(self, timeout: float = 2.0) -> None:
        """Stop the background idle-unload monitor thread cleanly."""
        with self._lock:
            if not self._running:
                return
            self._running = False
            self._stop_event.set()
            thread = self._thread
            self._thread = None
        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout)

    def status(self) -> dict[str, Any]:
        """Return current lifecycle state, resident model info, and inference manager status."""
        active_model, active_provider = self._inference_runtime.active_state()
        with self._lock:
            return {
                "running": self._running,
                "idle_seconds": self._effective_idle_seconds(),
                "poll_interval_seconds": self._effective_poll_interval(),
                "unload_count": self._unload_count,
                "last_unload_at": self._last_unload_at,
                "active_model": active_model,
                "active_provider": active_provider,
                "inference_manager": self._inference_runtime.inference_manager.status(),
            }
