"""Bounded in-memory consistency records for synthesis executions."""

from __future__ import annotations

import hashlib
import threading
from collections import deque
from dataclasses import dataclass
from time import time

from .config import ActiveVoiceConfig, VoiceConfigSnapshot


@dataclass(frozen=True, slots=True)
class SynthesisRecord:
    execution_id: str
    timestamp: float
    voice_id: str
    provider_id: str
    language: str
    locale: str
    speech_rate: float
    pitch: float
    volume: float
    ssml: bool
    config_hash: str
    config_json: str
    audio_hash: str | None
    latency_ms: float
    status: str
    error: str | None = None
    audio: bytes | None = None


class VoiceConsistencyMonitor:
    def __init__(self, *, max_records: int = 500, preserve_audio: bool = False) -> None:
        self._records: deque[SynthesisRecord] = deque(maxlen=max_records)
        self._lock = threading.RLock()
        self.preserve_audio = preserve_audio

    def record(
        self, snapshot: VoiceConfigSnapshot, *, ssml: bool, audio: bytes | None,
        latency_ms: float, status: str, error: str | None = None,
    ) -> SynthesisRecord:
        cfg = snapshot.config
        entry = SynthesisRecord(
            execution_id=snapshot.execution_id, timestamp=time(),
            voice_id=cfg.voice_id, provider_id=cfg.provider_id,
            language=cfg.language, locale=cfg.locale,
            speech_rate=cfg.speech_rate, pitch=cfg.pitch, volume=cfg.volume,
            ssml=ssml,
            config_hash=hashlib.sha256(snapshot._config_json.encode()).hexdigest(),
            config_json=snapshot._config_json,
            audio_hash=hashlib.sha256(audio).hexdigest() if audio is not None else None,
            latency_ms=latency_ms, status=status, error=error,
            audio=bytes(audio) if self.preserve_audio and audio is not None else None,
        )
        with self._lock:
            self._records.append(entry)
        return entry

    def records(self) -> tuple[SynthesisRecord, ...]:
        with self._lock:
            return tuple(self._records)

    def divergences(self, expected: ActiveVoiceConfig) -> tuple[SynthesisRecord, ...]:
        return tuple(
            r for r in self.records()
            if (r.voice_id, r.provider_id, r.language, r.locale, r.speech_rate, r.pitch, r.volume)
            != (expected.voice_id, expected.provider_id, expected.language, expected.locale,
                expected.speech_rate, expected.pitch, expected.volume)
        )

    def report(self) -> dict[str, int | float]:
        entries = self.records()
        return {
            "executions": len(entries), "succeeded": sum(r.status == "ok" for r in entries),
            "failed": sum(r.status == "error" for r in entries),
            "average_latency_ms": round(sum(r.latency_ms for r in entries) / len(entries), 2) if entries else 0.0,
        }
