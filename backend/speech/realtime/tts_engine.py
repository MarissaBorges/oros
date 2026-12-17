"""Incremental TTS engines (local Piper ONNX chunked synthesis and deterministic simulator)."""

from __future__ import annotations

import array
import io
import math
import threading
import time
import wave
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
        from backend.voice_manager import get_voice_configuration_manager

        stem = (voice_name or get_voice_configuration_manager().get().voice_id).strip()
        if stem.startswith("piper:"):
            stem = stem.split(":", 1)[1].strip()
        candidate = self._voices_dir / f"{stem}.onnx"
        if candidate.is_file():
            return stem, candidate
        raise FileNotFoundError(f"Selected Piper model not found: {stem}")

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

        from backend.voice_manager import get_voice_configuration_manager

        active = get_voice_configuration_manager().get()
        _, voice = self._get_voice(request.voice or active.voice_id)
        syn_cfg = SynthesisConfig(
            length_scale=_rate_to_length_scale(request.rate or active.rate_percent),
            noise_scale=0.667,
            noise_w_scale=0.8,
        )

        started = time.perf_counter()
        def pcm_parts():
            for piper_chunk in voice.synthesize(request.text, syn_config=syn_cfg):
                if cancel_token is not None and cancel_token.is_cancelled:
                    return
                pcm = bytes(piper_chunk.audio_int16_bytes)
                sr, ch = int(piper_chunk.sample_rate), int(piper_chunk.sample_channels)
                step_bytes = max(2, (sr * self._chunk_ms // 1000) * ch * 2)
                for offset in range(0, len(pcm), step_bytes):
                    yield pcm[offset : offset + step_bytes], sr, ch

        parts = iter(pcm_parts())
        pending = next(parts, None)
        chunk_idx = 0
        while pending is not None:
            if cancel_token is not None and cancel_token.is_cancelled:
                return
            following = next(parts, None)
            sub, sr, ch = pending
            synth_ms = round((time.perf_counter() - started) * 1000.0, 2) if chunk_idx == 0 else 0.0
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
                    duration_ms=round((len(sub) / (sr * ch * 2)) * 1000.0, 2),
                    synthesis_ms=synth_ms,
                    is_last_chunk=following is None,
                    is_final_segment=request.is_final_segment,
                )
            chunk_idx += 1
            pending = following
        with self._lock:
            self._last_used = self._clock()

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

    @staticmethod
    def _stream_mp3_to_pcm(
        mp3_chunks: Iterator[bytes],
        sample_rate: int,
        *,
        step_bytes: int,
        cancel_token: VoiceCancellationToken | None = None,
        on_cancel: Callable[[], None] | None = None,
    ) -> Iterator[bytes]:
        import subprocess

        proc = subprocess.Popen(
            ["ffmpeg", "-v", "error", "-f", "mp3", "-i", "pipe:0", "-f", "s16le", "-ar", str(sample_rate), "-ac", "1", "pipe:1"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        stream_errors: list[BaseException] = []

        def _feed() -> None:
            try:
                assert proc.stdin is not None
                for chunk in mp3_chunks:
                    if cancel_token is not None and cancel_token.is_cancelled:
                        break
                    if not chunk:
                        continue
                    proc.stdin.write(chunk)
                    proc.stdin.flush()
            except BaseException as exc:
                if cancel_token is None or not cancel_token.is_cancelled:
                    stream_errors.append(exc)
            finally:
                try:
                    if proc.stdin is not None:
                        proc.stdin.close()
                except OSError:
                    pass

        feeder = threading.Thread(target=_feed, name="oros-ffmpeg-mp3-feed", daemon=True)
        feeder.start()
        emitted_any = False
        try:
            assert proc.stdout is not None
            while True:
                if cancel_token is not None and cancel_token.is_cancelled:
                    if on_cancel is not None:
                        on_cancel()
                    return
                pcm = proc.stdout.read(step_bytes)
                if not pcm:
                    break
                emitted_any = True
                yield pcm
            rc = proc.wait(timeout=5)
            feeder.join(timeout=1.0)
            if stream_errors and not emitted_any:
                raise stream_errors[0]
            if rc != 0 and not emitted_any:
                err_out = proc.stderr.read() if proc.stderr is not None else b""
                raise RuntimeError(f"ffmpeg stream decode failed: {err_out[-200:]!r}")
        finally:
            if cancel_token is not None and cancel_token.is_cancelled and on_cancel is not None:
                try:
                    on_cancel()
                except Exception:
                    pass
            for pipe in (proc.stdout, proc.stderr):
                if pipe is not None:
                    try:
                        pipe.close()
                    except OSError:
                        pass
            if proc.poll() is None:
                try:
                    proc.terminate()
                    proc.wait(timeout=0.5)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass
            feeder.join(timeout=0.5)

    def _synthesize_mp3(self, text: str, request: TtsSegmentRequest) -> bytes:
        from backend.voice import _run_edge_tts_sync

        return _run_edge_tts_sync(text, request.voice or self._default_voice,
                                  request.rate or self._default_rate)

    def synthesize_segment(
        self,
        request: TtsSegmentRequest,
        *,
        cancel_token: VoiceCancellationToken | None = None,
    ) -> Iterator[TtsAudioChunk]:
        if cancel_token is not None and cancel_token.is_cancelled:
            return
        from backend.voice import clean_for_speech

        text = clean_for_speech(request.text)
        if not text:
            return
        started = time.perf_counter()
        mp3 = self._synthesize_mp3(text, request)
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


class ElevenLabsIncrementalTtsEngine(EdgeIncrementalTtsEngine):
    """Decode complete ElevenLabs MP3 to cancellable PCM chunks."""

    def _synthesize_mp3(self, text: str, request: TtsSegmentRequest) -> bytes:
        from backend.voice import _synthesize_elevenlabs

        if request.rate not in ("", "+0%", "0%"):
            raise ValueError("Speech rate is unsupported by ElevenLabs realtime synthesis")
        return _synthesize_elevenlabs(text, request.voice.removeprefix("elevenlabs:"))


class RoutingIncrementalTtsEngine:
    """Routes explicit voices without substituting another vocal identity."""

    def __init__(self, config_manager: ConfigManager, *, piper: Any = None, edge: Any = None, eleven: Any = None) -> None:
        self._injected = any(engine is not None for engine in (piper, edge, eleven))
        self._piper = piper or PiperIncrementalTtsEngine(config_manager)
        self._edge = edge or EdgeIncrementalTtsEngine()
        self._eleven = eleven or ElevenLabsIncrementalTtsEngine()

    def capabilities(self) -> VoiceProviderCapabilities:
        return self._edge.capabilities()

    def synthesize_segment(
        self,
        request: TtsSegmentRequest,
        *,
        cancel_token: VoiceCancellationToken | None = None,
    ) -> Iterator[TtsAudioChunk]:
        if not self._injected:
            from backend.voice_manager.config import VoiceConfigSnapshot
            from backend.voice_manager import get_voice_configuration_manager

            snapshot = (VoiceConfigSnapshot("realtime", 0, request.voice_config_json)
                        if request.voice_config_json else get_voice_configuration_manager().snapshot("realtime"))
            selected = snapshot.config
            if request.voice and request.voice != selected.voice_id:
                raise ValueError("TTS segment voice differs from its configuration snapshot")
            if request.rate and request.rate != selected.rate_percent:
                raise ValueError("TTS segment rate differs from its configuration snapshot")
            if selected.provider_id == "piper":
                yield from self._piper.synthesize_segment(request, cancel_token=cancel_token)
            else:
                yield from self._synthesize_via_manager(request, cancel_token=cancel_token)
            return
        from backend.voice_manager import get_voice_configuration_manager

        selected = get_voice_configuration_manager().get()
        voice = (request.voice or selected.voice_id).strip()
        if not request.voice:
            request = request.model_copy(update={"voice": voice, "rate": selected.rate_percent,
                                                 "language": selected.language})
        if voice.startswith("piper:"):
            yield from self._piper.synthesize_segment(request, cancel_token=cancel_token)
            return
        if voice.startswith("elevenlabs:"):
            yield from self._eleven.synthesize_segment(request, cancel_token=cancel_token)
            return
        yield from self._edge.synthesize_segment(request, cancel_token=cancel_token)

    def _synthesize_via_manager(
        self, request: TtsSegmentRequest, *, cancel_token: VoiceCancellationToken | None = None,
    ) -> Iterator[TtsAudioChunk]:
        from backend.voice_manager import get_voice_configuration_manager, get_voice_manager
        from backend.voice_manager.config import VoiceConfigSnapshot

        if cancel_token is not None and cancel_token.is_cancelled:
            return
        execution_id = f"rt:{request.turn_id}:{request.generation_id}:{request.segment_id}"
        snapshot = (
            VoiceConfigSnapshot(execution_id, 0, request.voice_config_json)
            if request.voice_config_json else get_voice_configuration_manager().snapshot(execution_id)
        )
        selected = snapshot.config
        if request.voice and request.voice != selected.voice_id:
            raise ValueError("TTS segment voice differs from its configuration snapshot")
        if request.rate and request.rate != selected.rate_percent:
            raise ValueError("TTS segment rate differs from its configuration snapshot")
        started = time.perf_counter()
        manager = get_voice_manager()
        if selected.provider_id == "edge":
            sample_rate, channels = EdgeIncrementalTtsEngine.SAMPLE_RATE, 1
            step = max(2, (sample_rate * 40 // 1000) * channels * 2)
            pcm_iter = EdgeIncrementalTtsEngine._stream_mp3_to_pcm(
                manager.stream(request.text, snapshot=snapshot),
                sample_rate,
                step_bytes=step,
                cancel_token=cancel_token,
                on_cancel=lambda: manager.cancel(execution_id),
            )
            pending = next(pcm_iter, None)
            index = 0
            while pending is not None:
                if cancel_token is not None and cancel_token.is_cancelled:
                    return
                following = next(pcm_iter, None)
                synth_ms = round((time.perf_counter() - started) * 1000, 2) if index == 0 else 0.0
                yield TtsAudioChunk(
                    event_type=TtsEventType.AUDIO_CHUNK,
                    segment_id=request.segment_id, turn_id=request.turn_id,
                    generation_id=request.generation_id, sequence=request.sequence,
                    chunk_index=index, pcm_s16le=pending, sample_rate=sample_rate,
                    channels=channels, duration_ms=len(pending) / (sample_rate * channels * 2) * 1000,
                    synthesis_ms=synth_ms,
                    is_last_chunk=(following is None),
                    is_final_segment=request.is_final_segment,
                )
                index += 1
                pending = following
            return

        result = manager.synthesize(request.text, snapshot=snapshot)
        if result.mime_type == "audio/wav":
            with wave.open(io.BytesIO(result.audio), "rb") as reader:
                if reader.getsampwidth() != 2:
                    raise ValueError("Realtime playback requires 16-bit PCM")
                sample_rate, channels = reader.getframerate(), reader.getnchannels()
                pcm = reader.readframes(reader.getnframes())
        elif result.mime_type == "audio/mpeg":
            sample_rate, channels = EdgeIncrementalTtsEngine.SAMPLE_RATE, 1
            pcm = EdgeIncrementalTtsEngine._decode_mp3(result.audio, sample_rate)
        else:
            raise ValueError(f"Unsupported realtime audio format: {result.mime_type}")
        step = max(2, (sample_rate * 40 // 1000) * channels * 2)
        total = (len(pcm) + step - 1) // step
        synth_ms = round((time.perf_counter() - started) * 1000, 2)
        for index, offset in enumerate(range(0, len(pcm), step)):
            if cancel_token is not None and cancel_token.is_cancelled:
                return
            chunk = pcm[offset:offset + step]
            yield TtsAudioChunk(
                event_type=TtsEventType.AUDIO_CHUNK,
                segment_id=request.segment_id, turn_id=request.turn_id,
                generation_id=request.generation_id, sequence=request.sequence,
                chunk_index=index, pcm_s16le=chunk, sample_rate=sample_rate,
                channels=channels, duration_ms=len(chunk) / (sample_rate * channels * 2) * 1000,
                synthesis_ms=synth_ms if index == 0 else 0.0,
                is_last_chunk=index == total - 1,
                is_final_segment=request.is_final_segment,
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
