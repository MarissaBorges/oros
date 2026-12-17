"""Provider adapters that never substitute a different voice implicitly."""

from __future__ import annotations

import io
import asyncio
import math
import queue
import socket
import struct
import threading
import time
import wave
from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass

from .config import ActiveVoiceConfig
from .registry import VoiceCapabilities, VoiceEntry, VoiceRegistry


class VoiceUnavailableError(RuntimeError):
    """The selected voice cannot synthesize the requested utterance."""


@dataclass(frozen=True, slots=True)
class SynthesizedAudio:
    data: bytes
    mime_type: str
    voice_id: str
    provider_id: str


class TtsProviderAdapter(ABC):
    provider_id: str

    @abstractmethod
    def get_capabilities(self, voice: VoiceEntry) -> VoiceCapabilities: ...

    def validate_config(self, config: ActiveVoiceConfig, registry: VoiceRegistry) -> VoiceEntry:
        if config.provider_id != self.provider_id:
            raise ValueError(f"Expected {self.provider_id}, got {config.provider_id}")
        voice = registry.validate(config)
        caps = self.get_capabilities(voice)
        if config.pitch != 0 and not caps.pitch:
            raise ValueError(f"Pitch is unsupported by {self.provider_id}")
        if config.volume != 1 and not caps.volume:
            raise ValueError(f"Volume is unsupported by {self.provider_id}")
        if config.speech_rate != 1 and not caps.rate:
            raise ValueError(f"Speech rate is unsupported by {self.provider_id}")
        if self.provider_id == "piper" and not 0.65 <= config.speech_rate <= 1.5:
            raise ValueError("Piper speech rate must be between 0.65 and 1.5")
        return voice

    @abstractmethod
    def synthesize(self, text: str, config: ActiveVoiceConfig, *, execution_id: str = "") -> SynthesizedAudio: ...

    def stream(self, text: str, config: ActiveVoiceConfig, *, execution_id: str = "") -> Iterator[bytes]:
        """Full audio as one item for providers without native streaming."""
        yield self.synthesize(text, config, execution_id=execution_id).data

    def cancel(self, execution_id: str) -> bool:
        return False


class EdgeTtsAdapter(TtsProviderAdapter):
    provider_id = "edge"

    def __init__(self) -> None:
        self._active: dict[str, threading.Event] = {}
        self._lock = threading.Lock()

    def get_capabilities(self, voice: VoiceEntry) -> VoiceCapabilities:
        return voice.capabilities

    def synthesize(self, text: str, config: ActiveVoiceConfig, *, execution_id: str = "") -> SynthesizedAudio:
        from backend.voice import _run_edge_tts_sync

        try:
            audio = _run_edge_tts_sync(text, config.voice_id, config.rate_percent)
        except Exception as exc:
            raise VoiceUnavailableError(f"Edge voice unavailable: {config.voice_id}") from exc
        return SynthesizedAudio(audio, "audio/mpeg", config.voice_id, self.provider_id)

    def stream(self, text: str, config: ActiveVoiceConfig, *, execution_id: str = "") -> Iterator[bytes]:
        import aiohttp
        import edge_tts

        chunks: queue.Queue[bytes | Exception | None] = queue.Queue(maxsize=32)
        cancelled = threading.Event()
        if execution_id:
            with self._lock:
                self._active[execution_id] = cancelled

        def put(item: bytes | Exception | None) -> None:
            while not cancelled.is_set():
                try:
                    chunks.put(item, timeout=0.2)
                    return
                except queue.Full:
                    continue

        async def produce() -> None:
            try:
                last_error: Exception | None = None
                for attempt in range(3):
                    if cancelled.is_set():
                        break
                    connector = aiohttp.TCPConnector(family=socket.AF_INET, ttl_dns_cache=600)
                    emitted = False
                    try:
                        communicator = edge_tts.Communicate(
                            text=text, voice=config.voice_id, rate=config.rate_percent,
                            connector=connector, connect_timeout=8, receive_timeout=15,
                        )
                        async for part in communicator.stream():
                            if cancelled.is_set():
                                break
                            if part.get("type") == "audio":
                                emitted = True
                                put(part["data"])
                        if emitted or cancelled.is_set():
                            return
                        last_error = RuntimeError("Edge returned no audio")
                    except Exception as exc:
                        last_error = exc
                        if emitted:
                            break
                    finally:
                        if not connector.closed:
                            await connector.close()
                    if attempt < 2:
                        await asyncio.sleep((0.3, 0.8)[attempt])
                if not cancelled.is_set():
                    reason = type(last_error).__name__ if last_error is not None else "unknown error"
                    put(VoiceUnavailableError(f"Edge voice unavailable: {config.voice_id} ({reason})"))
            finally:
                put(None)

        from backend.voice import _get_tts_loop

        loop = _get_tts_loop()
        future = asyncio.run_coroutine_threadsafe(produce(), loop)
        try:
            last_chunk_at = time.monotonic()
            while True:
                try:
                    item = chunks.get(timeout=0.2)
                except queue.Empty:
                    if cancelled.is_set():
                        return
                    if time.monotonic() - last_chunk_at > 25:
                        raise VoiceUnavailableError(f"Edge stream timed out: {config.voice_id}")
                    continue
                if item is None:
                    break
                if isinstance(item, Exception):
                    raise item
                last_chunk_at = time.monotonic()
                yield item
        finally:
            cancelled.set()
            if not future.done():
                loop.call_soon_threadsafe(future.cancel)
            if execution_id:
                with self._lock:
                    self._active.pop(execution_id, None)

    def cancel(self, execution_id: str) -> bool:
        with self._lock:
            active = self._active.get(execution_id)
        if active is None:
            return False
        active.set()
        return True


class PiperTtsAdapter(TtsProviderAdapter):
    provider_id = "piper"

    def __init__(self) -> None:
        self._models: dict[str, object] = {}
        self._lock = threading.RLock()

    def get_capabilities(self, voice: VoiceEntry) -> VoiceCapabilities:
        return voice.capabilities

    def synthesize(self, text: str, config: ActiveVoiceConfig, *, execution_id: str = "") -> SynthesizedAudio:
        from piper import PiperVoice, SynthesisConfig

        from .config import ROOT

        stem = config.voice_id.removeprefix("piper:")
        voices_dir = ROOT / "data" / "voices"
        model = voices_dir / f"{stem}.onnx"
        if not model.is_file() or model.resolve().parent != voices_dir.resolve():
            raise VoiceUnavailableError(f"Piper voice unavailable: {config.voice_id}")
        try:
            output = io.BytesIO()
            with self._lock:
                voice = self._models.get(stem)
                if voice is None:
                    voice = PiperVoice.load(str(model))
                    self._models[stem] = voice
                with wave.open(output, "wb") as writer:
                    voice.synthesize_wav(
                        text, writer,
                        syn_config=SynthesisConfig(length_scale=round(1 / config.speech_rate, 3)),
                    )
            audio = output.getvalue()
        except Exception as exc:
            raise VoiceUnavailableError(f"Piper voice unavailable: {config.voice_id}") from exc
        return SynthesizedAudio(audio, "audio/wav", config.voice_id, self.provider_id)


class ElevenLabsTtsAdapter(TtsProviderAdapter):
    provider_id = "elevenlabs"

    def get_capabilities(self, voice: VoiceEntry) -> VoiceCapabilities:
        return voice.capabilities

    def synthesize(self, text: str, config: ActiveVoiceConfig, *, execution_id: str = "") -> SynthesizedAudio:
        from backend.voice import _synthesize_elevenlabs

        try:
            audio = _synthesize_elevenlabs(text, config.voice_id.removeprefix("elevenlabs:"))
        except Exception as exc:
            raise VoiceUnavailableError(f"ElevenLabs voice unavailable: {config.voice_id}") from exc
        return SynthesizedAudio(audio, "audio/mpeg", config.voice_id, self.provider_id)


class SimulatedTtsAdapter(TtsProviderAdapter):
    provider_id = "simulated"

    def __init__(self) -> None:
        self._active: dict[str, threading.Event] = {}
        self._lock = threading.Lock()

    def get_capabilities(self, voice: VoiceEntry) -> VoiceCapabilities:
        return voice.capabilities

    def synthesize(self, text: str, config: ActiveVoiceConfig, *, execution_id: str = "") -> SynthesizedAudio:
        sample_rate = 16000
        frames = bytearray()
        for index in range(max(160, len(text) * 160)):
            sample = int(2500 * math.sin(2 * math.pi * 280 * index / sample_rate))
            frames.extend(struct.pack("<h", sample))
        output = io.BytesIO()
        with wave.open(output, "wb") as writer:
            writer.setnchannels(1)
            writer.setsampwidth(2)
            writer.setframerate(sample_rate)
            writer.writeframes(frames)
        return SynthesizedAudio(output.getvalue(), "audio/wav", config.voice_id, self.provider_id)

    def stream(self, text: str, config: ActiveVoiceConfig, *, execution_id: str = "") -> Iterator[bytes]:
        audio = self.synthesize(text, config, execution_id=execution_id).data
        cancelled = threading.Event()
        if execution_id:
            with self._lock:
                self._active[execution_id] = cancelled
        try:
            for offset in range(0, len(audio), 1024):
                if cancelled.is_set():
                    return
                yield audio[offset:offset + 1024]
        finally:
            if execution_id:
                with self._lock:
                    self._active.pop(execution_id, None)

    def cancel(self, execution_id: str) -> bool:
        with self._lock:
            active = self._active.get(execution_id)
        if active is None:
            return False
        active.set()
        return True
