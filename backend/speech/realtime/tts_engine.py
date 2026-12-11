"""Incremental TTS engines (local Piper ONNX chunked synthesis and deterministic simulator)."""

from __future__ import annotations

import array
import math
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

from backend.config.config_manager import ConfigManager
from backend.contracts.voice import (
    StreamingMode,
    TtsAudioChunk,
    TtsEventType,
    TtsSegmentRequest,
    VoiceProviderCapabilities,
)

from .protocols import VoiceCancellationToken

ROOT = Path(__file__).resolve().parent.parent.parent.parent
DEFAULT_VOICES_DIR = ROOT / "data" / "voices"


def _rate_to_length_scale(rate: str) -> float:
    import re

    m = re.match(r"^\s*([+-]?\d+)\s*%\s*$", rate or "")
    if not m:
        return 0.96
    pct = max(-35, min(50, int(m.group(1))))
    return round(1.0 / (1.0 + pct / 100.0), 3)


class PiperIncrementalTtsEngine:
    """Local offline IncrementalTtsProtocol backed by Piper ONNX models."""

    def __init__(
        self,
        config_manager: ConfigManager,
        *,
        voices_dir: Path | None = None,
        chunk_ms: int = 40,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._config = config_manager
        self._voices_dir = voices_dir or DEFAULT_VOICES_DIR
        self._chunk_ms = max(20, int(chunk_ms))
        self._clock = clock
        self._lock = threading.RLock()
        self._models: dict[str, Any] = {}
        self._last_used: float | None = None

    def capabilities(self) -> VoiceProviderCapabilities:
        return VoiceProviderCapabilities(
            component="tts",
            engine_name="piper-onnx",
            streaming_mode=StreamingMode.WINDOWED_INCREMENTAL,
            is_local=True,
            supports_cancellation=True,
            languages=["pt"],
            requires_gpu=False,
            estimated_vram_mb=0,
            estimated_ram_mb=170,
        )

    def _resolve_onnx_path(self, voice_name: str) -> tuple[str, Path]:
        stem = (voice_name or self._config.get().voice.tts.voice or "pt_BR-cadu-medium").strip()
        if stem.startswith("piper:"):
            stem = stem.split(":", 1)[1].strip()
        candidate = self._voices_dir / f"{stem}.onnx"
        if candidate.is_file():
            return stem, candidate
        installed = sorted(self._voices_dir.glob("*.onnx")) if self._voices_dir.is_dir() else []
        if not installed:
            raise FileNotFoundError(f"No local Piper ONNX model found in {self._voices_dir}")
        return installed[0].stem, installed[0]

    def _get_voice(self, voice_name: str) -> tuple[str, Any]:
        from piper import PiperVoice

        stem, onnx_path = self._resolve_onnx_path(voice_name)
        with self._lock:
            model = self._models.get(stem)
            if model is None:
                model = PiperVoice.load(str(onnx_path))
                self._models[stem] = model
            self._last_used = self._clock()
            return stem, model

    def synthesize_segment(
        self,
        request: TtsSegmentRequest,
        *,
        cancel_token: VoiceCancellationToken | None = None,
    ) -> Iterator[TtsAudioChunk]:
        if cancel_token is not None and cancel_token.is_cancelled:
            return
        from piper import SynthesisConfig

        _, voice = self._get_voice(request.voice or self._config.get().voice.tts.voice)
        syn_cfg = SynthesisConfig(
            length_scale=_rate_to_length_scale(request.rate or self._config.get().voice.tts.rate),
            noise_scale=0.667,
            noise_w_scale=0.8,
        )

        started = time.perf_counter()
        raw_chunks: list[tuple[bytes, int, int]] = []
        for piper_chunk in voice.synthesize(request.text, syn_config=syn_cfg):
            if cancel_token is not None and cancel_token.is_cancelled:
                return
            pcm = bytes(piper_chunk.audio_int16_bytes)
            if pcm:
                raw_chunks.append((pcm, int(piper_chunk.sample_rate), int(piper_chunk.sample_channels)))

        with self._lock:
            self._last_used = self._clock()

        if not raw_chunks or (cancel_token is not None and cancel_token.is_cancelled):
            return

        synth_ms = round((time.perf_counter() - started) * 1000.0, 2)
        chunk_idx = 0
        total_parts = sum(
            max(1, (len(pcm) + max(2, (sr * self._chunk_ms // 1000) * ch * 2) - 1) // max(2, (sr * self._chunk_ms // 1000) * ch * 2))
            for pcm, sr, ch in raw_chunks
        )

        for pcm, sr, ch in raw_chunks:
            step_bytes = max(2, (sr * self._chunk_ms // 1000) * ch * 2)
            for offset in range(0, len(pcm), step_bytes):
                if cancel_token is not None and cancel_token.is_cancelled:
                    return
                sub = pcm[offset : offset + step_bytes]
                dur_ms = round((len(sub) / (sr * ch * 2)) * 1000.0, 2)
                is_last = (chunk_idx == total_parts - 1)
                yield TtsAudioChunk(
                    event_type=TtsEventType.AUDIO_CHUNK,
                    segment_id=request.segment_id,
                    turn_id=request.turn_id,
                    generation_id=request.generation_id,
                    sequence=request.sequence,
                    chunk_index=chunk_idx,
                    pcm_s16le=sub,
                    sample_rate=sr,
                    channels=ch,
                    duration_ms=dur_ms,
                    synthesis_ms=synth_ms if chunk_idx == 0 else 0.0,
                    is_last_chunk=is_last,
                    is_final_segment=request.is_final_segment,
                )
                chunk_idx += 1

    def unload(self) -> bool:
        with self._lock:
            if not self._models:
                return False
            self._models.clear()
            self._last_used = None
            return True

    def unload_if_idle(self, idle_seconds: float) -> bool:
        with self._lock:
            if not self._models or self._last_used is None:
                return False
            if self._clock() - self._last_used < idle_seconds:
                return False
            self._models.clear()
            self._last_used = None
            return True


class EdgeIncrementalTtsEngine:
    """Edge neural voices (the voice configured in the UI) decoded to PCM via ffmpeg."""

    SAMPLE_RATE = 24000

    def __init__(self, *, chunk_ms: int = 40, default_voice: str = "", default_rate: str = "+0%") -> None:
        self._chunk_ms = max(20, int(chunk_ms))
        self._default_voice = default_voice
        self._default_rate = default_rate

    def capabilities(self) -> VoiceProviderCapabilities:
        return VoiceProviderCapabilities(
            component="tts",
            engine_name="edge-tts",
            streaming_mode=StreamingMode.WINDOWED_INCREMENTAL,
            is_local=False,
            supports_cancellation=True,
            languages=["pt", "en"],
            requires_gpu=False,
            estimated_vram_mb=0,
            estimated_ram_mb=40,
        )

    @staticmethod
    def _decode_mp3(mp3: bytes, sample_rate: int) -> bytes:
        import subprocess

        proc = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", "pipe:0", "-f", "s16le", "-ar", str(sample_rate), "-ac", "1", "pipe:1"],
            input=mp3, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False, timeout=20,
        )
        if proc.returncode != 0 or not proc.stdout:
            raise RuntimeError(f"ffmpeg decode failed: {proc.stderr[-200:]!r}")
        return proc.stdout

    def synthesize_segment(
        self,
        request: TtsSegmentRequest,
        *,
        cancel_token: VoiceCancellationToken | None = None,
    ) -> Iterator[TtsAudioChunk]:
        if cancel_token is not None and cancel_token.is_cancelled:
            return
        from backend.voice import _run_edge_tts_sync, clean_for_speech

        text = clean_for_speech(request.text)
        if not text:
            return
        started = time.perf_counter()
        mp3 = _run_edge_tts_sync(text, request.voice or self._default_voice, request.rate or self._default_rate)
        if cancel_token is not None and cancel_token.is_cancelled:
            return
        pcm = self._decode_mp3(mp3, self.SAMPLE_RATE)
        synth_ms = round((time.perf_counter() - started) * 1000.0, 2)
        step = max(2, (self.SAMPLE_RATE * self._chunk_ms // 1000) * 2)
        total = max(1, (len(pcm) + step - 1) // step)
        for idx, offset in enumerate(range(0, len(pcm), step)):
            if cancel_token is not None and cancel_token.is_cancelled:
                return
            sub = pcm[offset : offset + step]
            yield TtsAudioChunk(
                event_type=TtsEventType.AUDIO_CHUNK,
                segment_id=request.segment_id,
                turn_id=request.turn_id,
                generation_id=request.generation_id,
                sequence=request.sequence,
                chunk_index=idx,
                pcm_s16le=sub,
                sample_rate=self.SAMPLE_RATE,
                channels=1,
                duration_ms=round(len(sub) / (self.SAMPLE_RATE * 2) * 1000.0, 2),
                synthesis_ms=synth_ms if idx == 0 else 0.0,
                is_last_chunk=idx == total - 1,
                is_final_segment=request.is_final_segment,
            )

    def unload(self) -> bool:
        return False

    def unload_if_idle(self, idle_seconds: float) -> bool:
        return False


class RoutingIncrementalTtsEngine:
    """Routes `piper:` voices to Piper and every other voice to Edge, falling back to Piper on failure."""

    def __init__(self, config_manager: ConfigManager, *, piper: Any = None, edge: Any = None) -> None:
        self._piper = piper or PiperIncrementalTtsEngine(config_manager)
        self._edge = edge or EdgeIncrementalTtsEngine()

    def capabilities(self) -> VoiceProviderCapabilities:
        return self._edge.capabilities()

    def synthesize_segment(
        self,
        request: TtsSegmentRequest,
        *,
        cancel_token: VoiceCancellationToken | None = None,
    ) -> Iterator[TtsAudioChunk]:
        voice = (request.voice or "").strip()
        if not voice or voice.startswith("piper:") or voice.startswith("elevenlabs:"):
            yield from self._piper.synthesize_segment(request, cancel_token=cancel_token)
            return
        emitted = False
        try:
            for chunk in self._edge.synthesize_segment(request, cancel_token=cancel_token):
                emitted = True
                yield chunk
        except Exception:
            if emitted:
                raise
            yield from self._piper.synthesize_segment(
                request.model_copy(update={"voice": "", "rate": ""}), cancel_token=cancel_token
            )

    def unload(self) -> bool:
        return bool(self._piper.unload())

    def unload_if_idle(self, idle_seconds: float) -> bool:
        return bool(self._piper.unload_if_idle(idle_seconds))


class SimulatedIncrementalTtsEngine:
    """Deterministic IncrementalTtsProtocol generator for CI tests and offline simulation."""

    def __init__(
        self,
        *,
        sample_rate: int = 16000,
        chunks_per_segment: int = 3,
        chunk_ms: int = 40,
        delay_per_chunk_s: float = 0.0,
        fail_on_text: str | None = None,
    ) -> None:
        self.sample_rate = int(sample_rate)
        self.chunks_per_segment = max(1, int(chunks_per_segment))
        self.chunk_ms = max(10, int(chunk_ms))
        self.delay_per_chunk_s = max(0.0, float(delay_per_chunk_s))
        self.fail_on_text = fail_on_text

    def capabilities(self) -> VoiceProviderCapabilities:
        return VoiceProviderCapabilities(
            component="tts",
            engine_name="simulated-tts",
            streaming_mode=StreamingMode.NATIVE_STREAMING,
            is_local=True,
            supports_cancellation=True,
            languages=["pt", "en"],
        )

    def synthesize_segment(
        self,
        request: TtsSegmentRequest,
        *,
        cancel_token: VoiceCancellationToken | None = None,
    ) -> Iterator[TtsAudioChunk]:
        if self.fail_on_text and self.fail_on_text in request.text:
            raise RuntimeError(f"Simulated TTS failure for: {request.text}")
        n_samples = max(1, (self.sample_rate * self.chunk_ms) // 1000)
        freq = 280.0 + (request.sequence % 4) * 35.0
        pcm = array.array(
            "h",
            [int(5000 * math.sin(2.0 * math.pi * freq * i / self.sample_rate)) for i in range(n_samples)],
        ).tobytes()
        for idx in range(self.chunks_per_segment):
            if cancel_token is not None and cancel_token.is_cancelled:
                return
            if self.delay_per_chunk_s > 0:
                time.sleep(self.delay_per_chunk_s)
                if cancel_token is not None and cancel_token.is_cancelled:
                    return
            yield TtsAudioChunk(
                event_type=TtsEventType.AUDIO_CHUNK,
                segment_id=request.segment_id,
                turn_id=request.turn_id,
                generation_id=request.generation_id,
                sequence=request.sequence,
                chunk_index=idx,
                pcm_s16le=pcm,
                sample_rate=self.sample_rate,
                channels=1,
                duration_ms=float(self.chunk_ms),
                synthesis_ms=round(self.delay_per_chunk_s * 1000.0, 2),
                is_last_chunk=(idx == self.chunks_per_segment - 1),
                is_final_segment=request.is_final_segment,
            )

    def unload(self) -> bool:
        return True
