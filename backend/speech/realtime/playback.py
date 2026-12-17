"""Continuous low-latency audio playback with immediate flush and AEC speaker reference."""

from __future__ import annotations

import shutil
import subprocess
import threading
import time
from collections import deque
from typing import Any, Callable

import numpy as np

from backend.contracts.voice import AudioDeviceInfo, QueueDropPolicy, TtsAudioChunk
from backend.speech.audio_features import measure_pcm_s16le

from .capture import list_audio_devices
from .protocols import BoundedEventQueue


def build_playback_command(
    *,
    sample_rate: int = 22050,
    channels: int = 1,
    device_id: str | None = None,
) -> list[str]:
    """Select persistent raw PCM playback command (PipeWire/Pulse/ALSA)."""
    dev = (device_id or "").strip()
    use_dev = bool(dev and dev.lower() != "default")

    pw_play = shutil.which("pw-play")
    if pw_play and (not use_dev or not dev.startswith("hw:")):
        cmd = [
            pw_play,
            "--raw",
            f"--rate={sample_rate}",
            f"--channels={channels}",
            "--format=s16",
        ]
        if use_dev:
            cmd.extend(["--target", dev])
        cmd.append("-")
        return cmd

    paplay = shutil.which("paplay")
    if paplay and (not use_dev or not dev.startswith("hw:")):
        cmd = [
            paplay,
            "--raw",
            f"--rate={sample_rate}",
            f"--channels={channels}",
            "--format=s16le",
        ]
        if use_dev:
            cmd.extend(["-d", dev])
        return cmd

    aplay = shutil.which("aplay")
    if aplay:
        cmd = [
            aplay,
            "-q",
            "-t",
            "raw",
            "-f",
            "S16_LE",
            "-r",
            str(sample_rate),
            "-c",
            str(channels),
        ]
        if use_dev:
            cmd.extend(["-D", dev])
        cmd.append("-")
        return cmd

    raise RuntimeError("No PipeWire, PulseAudio, or ALSA playback binary found (pw-play/paplay/aplay)")


def _resample_pcm_s16le(pcm: bytes, src_rate: int, dst_rate: int) -> bytes:
    if not pcm or src_rate == dst_rate or len(pcm) < 4:
        return pcm
    src = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
    out_len = max(1, int(round(len(src) * dst_rate / src_rate)))
    x_old = np.linspace(0.0, 1.0, len(src), endpoint=False)
    x_new = np.linspace(0.0, 1.0, out_len, endpoint=False)
    return np.clip(np.interp(x_new, x_old, src), -32768, 32767).astype(np.int16).tobytes()


class _ReferenceAudioRing:
    """Thread-safe circular buffer of recently played speaker PCM (16kHz mono s16le) for AEC."""

    def __init__(self, *, target_rate: int = 16000, max_seconds: float = 2.0) -> None:
        self.target_rate = int(target_rate)
        self._max_samples = int(self.target_rate * max_seconds)
        self._lock = threading.Lock()
        self._samples: deque[int] = deque(maxlen=self._max_samples)

    def push(self, pcm_s16le: bytes, sample_rate: int) -> None:
        if not pcm_s16le:
            return
        resampled = _resample_pcm_s16le(pcm_s16le, sample_rate, self.target_rate)
        arr = np.frombuffer(resampled, dtype=np.int16)
        with self._lock:
            self._samples.extend(arr.tolist())

    def pop_reference(self, num_samples: int, sample_rate: int = 16000) -> bytes:
        if num_samples <= 0:
            return b""
        want = num_samples if sample_rate == self.target_rate else max(1, int(round(num_samples * self.target_rate / sample_rate)))
        with self._lock:
            if not self._samples:
                return b"\x00\x00" * num_samples
            take = min(want, len(self._samples))
            out = [self._samples.popleft() for _ in range(take)]
        if take < want:
            out.extend([0] * (want - take))
        raw = np.asarray(out, dtype=np.int16).tobytes()
        return _resample_pcm_s16le(raw, self.target_rate, sample_rate)

    def clear(self) -> None:
        with self._lock:
            self._samples.clear()


class ContinuousAudioPlayback:
    """Persistent non-blocking speaker playback implementing AudioPlaybackProtocol."""

    def __init__(
        self,
        *,
        queue_maxsize: int = 64,
        popen_factory: Callable[..., Any] | None = None,
    ) -> None:
        self._queue = BoundedEventQueue[TtsAudioChunk](
            maxsize=queue_maxsize,
            drop_policy=QueueDropPolicy.BLOCK_TIMEOUT,
            name="audio_playback",
        )
        self._popen_factory = popen_factory or subprocess.Popen
        self._lock = threading.RLock()
        self._running = False
        self._playing = False
        self._stop_event = threading.Event()
        self._device_id: str | None = None
        self._sample_rate = 22050
        self._generation_id = 0
        self._proc: Any = None
        self._thread: threading.Thread | None = None
        self._ref_ring = _ReferenceAudioRing(target_rate=16000)
        self._last_error: str | None = None
        self.timeline_callback: Callable[[int, int, str], None] | None = None
        self.level_callback: Callable[[float, float], None] | None = None

    @property
    def is_playing(self) -> bool:
        with self._lock:
            return self._playing or self._queue.qsize() > 0

    @property
    def current_generation_id(self) -> int:
        with self._lock:
            return self._generation_id

    def queue_stats(self) -> dict[str, Any]:
        return self._queue.stats()

    def list_devices(self) -> list[AudioDeviceInfo]:
        return list_audio_devices()

    def start(self, *, device_id: str | None = None, sample_rate: int = 22050) -> None:
        with self._lock:
            if self._running:
                return
            self._device_id = device_id
            self._sample_rate = int(sample_rate)
            self._stop_event.clear()
            self._queue.reopen()
            self._queue.clear()
            self._running = True
            self._thread = threading.Thread(
                target=self._writer_loop,
                name="oros-audio-playback",
                daemon=True,
            )
            self._thread.start()

    def _ensure_proc(self, sample_rate: int, channels: int) -> Any:
        with self._lock:
            if self._proc is not None and self._proc.poll() is None and self._sample_rate == sample_rate:
                return self._proc
            self._kill_proc_locked()
            self._sample_rate = sample_rate
            cmd = build_playback_command(
                sample_rate=sample_rate,
                channels=channels,
                device_id=self._device_id,
            )
            self._proc = self._popen_factory(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return self._proc

    def _kill_proc_locked(self) -> None:
        proc = self._proc
        self._proc = None
        if proc is not None:
            try:
                if proc.stdin is not None:
                    proc.stdin.close()
            except Exception:
                pass
            try:
                proc.terminate()
                proc.wait(timeout=0.5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass

    def enqueue_chunk(self, chunk: TtsAudioChunk) -> bool:
        with self._lock:
            if not self._running:
                return False
            if chunk.generation_id != self._generation_id:
                return False
        return self._queue.put(chunk, timeout=0.5)

    def cancel_and_flush(self, new_generation_id: int) -> int:
        with self._lock:
            was_playing = self._playing
            self._generation_id = int(new_generation_id)
            self._playing = False
            dropped = self._queue.clear()
            self._ref_ring.clear()
            if was_playing or dropped > 0:
                self._kill_proc_locked()
            return dropped

    def get_reference_frame(self, num_samples: int, sample_rate: int = 16000) -> bytes:
        return self._ref_ring.pop_reference(num_samples, sample_rate=sample_rate)

    def _writer_loop(self) -> None:
        while not self._stop_event.is_set():
            chunk = self._queue.get(timeout=0.05)
            if chunk is None:
                with self._lock:
                    self._playing = False
                continue
            with self._lock:
                if chunk.generation_id != self._generation_id:
                    continue
                self._playing = True
            try:
                if chunk.pcm_s16le:
                    proc = self._ensure_proc(chunk.sample_rate, chunk.channels)
                    if proc.stdin is not None:
                        proc.stdin.write(chunk.pcm_s16le)
                        proc.stdin.flush()
                        if chunk.sequence == 0 and chunk.chunk_index == 0 and self.timeline_callback is not None:
                            self.timeline_callback(chunk.turn_id, chunk.generation_id, "playback_first_write")
                    self._ref_ring.push(chunk.pcm_s16le, chunk.sample_rate)
                    if self.level_callback is not None:
                        samples = np.frombuffer(chunk.pcm_s16le, dtype=np.int16).astype(np.float32) / 32768.0
                        level, pitch_hz = measure_pcm_s16le(chunk.pcm_s16le, chunk.sample_rate)
                        try:
                            self.level_callback(level, pitch_hz)
                        except Exception:
                            pass  # Visual feedback must not interrupt playback.
            except Exception as exc:
                with self._lock:
                    self._last_error = str(exc)
                    self._kill_proc_locked()
            finally:
                if chunk.is_last_chunk and chunk.is_final_segment and self._queue.qsize() == 0:
                    with self._lock:
                        self._playing = False

    def stop(self) -> None:
        with self._lock:
            self._stop_event.set()
            self._running = False
            self._playing = False
            self._queue.clear()
            self._queue.close()
            self._ref_ring.clear()
            self._kill_proc_locked()
            thread = self._thread
            self._thread = None
        if thread is not None and thread.is_alive():
            thread.join(timeout=1.5)


class SimulatedAudioPlayback:
    """Deterministic in-memory AudioPlaybackProtocol recording played chunks and AEC reference."""

    def __init__(self, *, queue_maxsize: int = 128, simulate_play_delay_s: float = 0.0) -> None:
        self._queue_maxsize = queue_maxsize
        self._simulate_play_delay_s = max(0.0, float(simulate_play_delay_s))
        self._lock = threading.RLock()
        self._running = False
        self._playing = False
        self._generation_id = 0
        self._played_chunks: list[TtsAudioChunk] = []
        self._flushed_count = 0
        self._ref_ring = _ReferenceAudioRing(target_rate=16000)
        self.timeline_callback: Callable[[int, int, str], None] | None = None

    @property
    def is_playing(self) -> bool:
        with self._lock:
            return self._playing

    @property
    def played_chunks(self) -> list[TtsAudioChunk]:
        with self._lock:
            return list(self._played_chunks)

    @property
    def flushed_count(self) -> int:
        with self._lock:
            return self._flushed_count

    def list_devices(self) -> list[AudioDeviceInfo]:
        return [
            AudioDeviceInfo(
                device_id="sim:speaker",
                name="Simulated Speaker (22.05kHz PCM)",
                direction="output",
                backend="simulated",
                is_default=True,
                supports_aec=True,
            )
        ]

    def start(self, *, device_id: str | None = None, sample_rate: int = 22050) -> None:
        del device_id, sample_rate
        with self._lock:
            self._running = True

    def enqueue_chunk(self, chunk: TtsAudioChunk) -> bool:
        with self._lock:
            if not self._running or chunk.generation_id != self._generation_id:
                return False
            self._playing = True
        if self._simulate_play_delay_s > 0:
            time.sleep(self._simulate_play_delay_s)
        with self._lock:
            if not self._running or chunk.generation_id != self._generation_id:
                return False
            self._played_chunks.append(chunk)
            if chunk.sequence == 0 and chunk.chunk_index == 0 and self.timeline_callback is not None:
                self.timeline_callback(chunk.turn_id, chunk.generation_id, "playback_first_write")
            if chunk.pcm_s16le:
                self._ref_ring.push(chunk.pcm_s16le, chunk.sample_rate)
            if chunk.is_last_chunk and chunk.is_final_segment:
                self._playing = False
            return True

    def cancel_and_flush(self, new_generation_id: int) -> int:
        with self._lock:
            self._generation_id = int(new_generation_id)
            self._playing = False
            self._flushed_count += 1
            self._ref_ring.clear()
            return 1

    def get_reference_frame(self, num_samples: int, sample_rate: int = 16000) -> bytes:
        return self._ref_ring.pop_reference(num_samples, sample_rate=sample_rate)

    def stop(self) -> None:
        with self._lock:
            self._running = False
            self._playing = False
            self._ref_ring.clear()
