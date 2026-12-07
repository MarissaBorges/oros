"""Level 3 interactive hardware session runner with privacy-first in-memory processing."""

from __future__ import annotations

import array
import io
import json
import math
import time
import wave
from pathlib import Path
from typing import Any, Callable

from backend.contracts.voice import AsrEvent, AsrEventType, AudioFrame, StreamingMode, VoiceProviderCapabilities
from backend.runtime.background.resource_manager import default_linux_probe
from .capture import SimulatedAudioCapture
from .manager import VoiceRuntimeManager
from .playback import SimulatedAudioPlayback
from .protocols import VoiceCancellationToken
from .tts_engine import SimulatedIncrementalTtsEngine


def _sine_pcm(ms: int, amp: int = 8500) -> bytes:
    n = 16000 * ms // 1000
    return array.array("h", [int(amp * math.sin(2.0 * math.pi * 240.0 * i / 16000)) for i in range(n)]).tobytes()


class _SimInteractiveAsr:
    def __init__(self, phrases: list[str]) -> None:
        self._phrases = phrases
        self._turn_id = 0
        self._sid = "sim"
        self._frames = 0
        self._tok: VoiceCancellationToken | None = None

    def capabilities(self) -> VoiceProviderCapabilities:
        return VoiceProviderCapabilities(
            component="asr", engine_name="sim-interactive-asr", streaming_mode=StreamingMode.WINDOWED_INCREMENTAL
        )

    def start_turn(self, *, session_id: str, turn_id: int, language: str = "auto", cancel_token=None) -> None:
        del language
        self._sid = session_id
        self._turn_id = turn_id
        self._frames = 0
        self._tok = cancel_token

    def push_frame(self, frame: AudioFrame) -> list[AsrEvent]:
        self._frames += 1
        phrase = self._phrases[(self._turn_id - 1) % len(self._phrases)]
        if self._frames == 3:
            words = phrase.split()
            return [
                AsrEvent(
                    event_type=AsrEventType.PARTIAL,
                    turn_id=self._turn_id,
                    session_id=self._sid,
                    text=" ".join(words[: max(1, len(words) // 2)]),
                    is_final=False,
                    latency_ms=14.0,
                    timestamp_ms=frame.timestamp_ms,
                )
            ]
        return []

    def end_turn(self, *, reason: str = "speech_ended") -> list[AsrEvent]:
        if self._tok is not None and self._tok.is_cancelled:
            return []
        phrase = self._phrases[(self._turn_id - 1) % len(self._phrases)]
        return [
            AsrEvent(
                event_type=AsrEventType.FINAL,
                turn_id=self._turn_id,
                session_id=self._sid,
                text=phrase,
                is_final=True,
                confidence=0.94,
                latency_ms=28.0,
            ),
            AsrEvent(
                event_type=AsrEventType.SPEECH_ENDED,
                turn_id=self._turn_id,
                session_id=self._sid,
                text=phrase,
                is_final=True,
                metadata={"reason": reason},
            ),
        ]

    def cancel(self, reason: str = "cancelled") -> None:
        if self._tok is not None:
            self._tok.cancel(reason)

    def unload(self) -> bool:
        return True


class InteractiveVoiceRunner:
    """Level 3 interactive voice session harness recording events, latencies, and resource telemetry."""

    def __init__(
        self,
        voice_runtime: VoiceRuntimeManager,
        *,
        persist_audio: bool = False,
        consent: bool = False,
        audio_out_path: Path | None = None,
        on_hud_event: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        if persist_audio and not consent:
            raise ValueError("Explicit user --consent is required before persisting captured audio")
        self.voice_runtime = voice_runtime
        self.persist_audio = persist_audio
        self.consent = consent
        self.audio_out_path = audio_out_path
        self.on_hud_event = on_hud_event
        self._recorded_pcm = bytearray()

    def run_simulated_session(
        self,
        phrases: list[str] | None = None,
        *,
        language: str = "auto",
    ) -> dict[str, Any]:
        """Run a complete interactive multi-turn session using simulated audio hardware."""
        scripted = phrases or [
            "Olá OROS, liste os projetos ativos.",
            "Qual o status das tarefas agora?",
        ]
        sim_cap = SimulatedAudioCapture(sample_rate=16000, frame_ms=20)
        sim_play = SimulatedAudioPlayback()
        self.voice_runtime._capture_factory = lambda: sim_cap  # type: ignore[attr-defined]
        self.voice_runtime._playback_factory = lambda: sim_play  # type: ignore[attr-defined]
        self.voice_runtime._tts_factory = lambda: SimulatedIncrementalTtsEngine(chunks_per_segment=2, chunk_ms=20)  # type: ignore[attr-defined]
        self.voice_runtime._asr_factory = lambda: _SimInteractiveAsr(scripted)  # type: ignore[attr-defined]

        sub_id, sub_q = self.voice_runtime.dispatcher.subscribe(maxsize=256)
        self.voice_runtime._config.update({"voice": {"realtime": {"end_of_turn_silence_ms": 220, "short_pause_tolerance_ms": 100}}})
        self.voice_runtime.start_session(language=language, simulate=True)

        events_log: list[dict[str, Any]] = []
        try:
            for _ in scripted:
                pcm = _sine_pcm(240)
                if self.persist_audio and self.consent:
                    self._recorded_pcm.extend(pcm)
                sim_cap.push_pcm(pcm)
                sim_cap.push_silence_ms(260)
                time.sleep(0.08)
                sess = self.voice_runtime._session
                if sess is not None:
                    sess.wait_turn_complete(timeout=3.0)

            time.sleep(0.05)
            while sub_q.qsize() > 0:
                item = sub_q.get(timeout=0.01)
                if item is not None:
                    events_log.append(item)
                    if self.on_hud_event is not None:
                        self.on_hud_event(item)
        finally:
            final_status = self.voice_runtime.stop_session()
            self.voice_runtime.dispatcher.unsubscribe(sub_id)
            if self.persist_audio and self.consent and self.audio_out_path is not None:
                self.audio_out_path.parent.mkdir(parents=True, exist_ok=True)
                with wave.open(str(self.audio_out_path), "wb") as wf:
                    wf.setnchannels(1)
                    wf.setsampwidth(2)
                    wf.setframerate(16000)
                    wf.writeframes(bytes(self._recorded_pcm))
            # Always discard in-memory audio buffer after session
            self._recorded_pcm.clear()

        res = default_linux_probe()
        return {
            "mode": "simulated_interactive",
            "audio_persisted": bool(self.persist_audio and self.consent),
            "status": final_status.model_dump(mode="json"),
            "metrics": self.voice_runtime.metrics_snapshot(),
            "resources": {
                "cpu_percent": res.cpu_percent,
                "ram_percent": res.ram_percent,
                "disk_free_gb": res.disk_free_gb,
            },
            "events_captured": len(events_log),
            "events": events_log,
        }
