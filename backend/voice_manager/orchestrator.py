"""Single synthesis entry point with per-execution voice snapshots."""

from __future__ import annotations

import time
import threading
import uuid
from collections.abc import Iterator
from dataclasses import dataclass

from .adapters import (
    EdgeTtsAdapter, ElevenLabsTtsAdapter, PiperTtsAdapter, SimulatedTtsAdapter,
    SynthesizedAudio, TtsProviderAdapter, VoiceUnavailableError,
)
from .config import VoiceConfigSnapshot, VoiceConfigurationManager, get_voice_configuration_manager
from .controller import LanguagePronunciationController
from .monitor import VoiceConsistencyMonitor
from .registry import VoiceRegistry


@dataclass(frozen=True, slots=True)
class SynthesisResult:
    audio: bytes
    mime_type: str
    voice_id: str
    provider_id: str
    snapshot: VoiceConfigSnapshot


class VoiceManager:
    def __init__(
        self, *, config: VoiceConfigurationManager | None = None,
        registry: VoiceRegistry | None = None,
        controller: LanguagePronunciationController | None = None,
        monitor: VoiceConsistencyMonitor | None = None,
        adapters: dict[str, TtsProviderAdapter] | None = None,
    ) -> None:
        self.config = config or get_voice_configuration_manager()
        self.registry = registry or VoiceRegistry()
        self.controller = controller or LanguagePronunciationController()
        self.monitor = monitor or VoiceConsistencyMonitor()
        self.adapters = adapters or {
            "edge": EdgeTtsAdapter(), "piper": PiperTtsAdapter(),
            "elevenlabs": ElevenLabsTtsAdapter(), "simulated": SimulatedTtsAdapter(),
        }

    def _prepare(self, text: str, snapshot: VoiceConfigSnapshot):
        selection = snapshot.config
        adapter = self.adapters.get(selection.provider_id)
        if adapter is None:
            raise VoiceUnavailableError(f"Provider unavailable: {selection.provider_id}")
        try:
            voice = adapter.validate_config(selection, self.registry)
        except ValueError as exc:
            raise VoiceUnavailableError(str(exc)) from exc
        prepared = self.controller.prepare(text, selection, voice)
        return adapter, prepared

    def synthesize(
        self, text: str, *, execution_id: str | None = None,
        snapshot: VoiceConfigSnapshot | None = None,
    ) -> SynthesisResult:
        execution_id = snapshot.execution_id if snapshot is not None else (execution_id or uuid.uuid4().hex)
        snapshot = snapshot or self.config.snapshot(execution_id)
        started = time.perf_counter()
        ssml = False
        try:
            adapter, prepared = self._prepare(text, snapshot)
            ssml = prepared.uses_ssml
            generated: SynthesizedAudio = adapter.synthesize(
                prepared.text, snapshot.config, execution_id=execution_id,
            )
            if generated.voice_id != snapshot.config.voice_id or generated.provider_id != snapshot.config.provider_id:
                raise VoiceUnavailableError("Provider returned a different voice")
            self.monitor.record(snapshot, ssml=ssml, audio=generated.data,
                                latency_ms=(time.perf_counter() - started) * 1000, status="ok")
            return SynthesisResult(generated.data, generated.mime_type,
                                   generated.voice_id, generated.provider_id, snapshot)
        except Exception as exc:
            self.monitor.record(snapshot, ssml=ssml, audio=None,
                                latency_ms=(time.perf_counter() - started) * 1000,
                                status="error", error=str(exc))
            raise

    def stream(
        self, text: str, *, execution_id: str | None = None,
        snapshot: VoiceConfigSnapshot | None = None,
    ) -> Iterator[bytes]:
        """Stream when supported, otherwise yield the complete encoded audio."""
        execution_id = snapshot.execution_id if snapshot is not None else (execution_id or uuid.uuid4().hex)
        snapshot = snapshot or self.config.snapshot(execution_id)
        return self._stream_snapshot(text, snapshot)

    def _stream_snapshot(self, text: str, snapshot: VoiceConfigSnapshot) -> Iterator[bytes]:
        started = time.perf_counter()
        ssml = False
        collected = bytearray()
        status = "cancelled"
        error = None
        try:
            adapter, prepared = self._prepare(text, snapshot)
            ssml = prepared.uses_ssml
            for chunk in adapter.stream(prepared.text, snapshot.config,
                                        execution_id=snapshot.execution_id):
                collected.extend(chunk)
                yield chunk
            status = "ok"
        except Exception as exc:
            status = "error"
            error = str(exc)
            raise
        finally:
            self.monitor.record(snapshot, ssml=ssml, audio=bytes(collected) if collected else None,
                                latency_ms=(time.perf_counter() - started) * 1000,
                                status=status, error=error)

    def cancel(self, execution_id: str) -> bool:
        return any(adapter.cancel(execution_id) for adapter in self.adapters.values())


_manager: VoiceManager | None = None
_manager_lock = threading.Lock()


def get_voice_manager() -> VoiceManager:
    global _manager
    if _manager is None:
        with _manager_lock:
            if _manager is None:
                _manager = VoiceManager()
    return _manager
