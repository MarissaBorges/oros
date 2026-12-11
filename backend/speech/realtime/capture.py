"""Continuous non-blocking audio capture (PipeWire/Pulse/ALSA) and deterministic simulator."""

from __future__ import annotations

import io
import re
import shutil
import subprocess
import threading
import time
import wave
from typing import Any, Callable

from backend.contracts.voice import AudioDeviceInfo, AudioFrame, QueueDropPolicy

from .protocols import BoundedEventQueue


def _parse_alsa_devices(output: str, direction: str) -> list[AudioDeviceInfo]:
    devices: list[AudioDeviceInfo] = []
    pattern = re.compile(r"^card\s+(\d+):\s+([^\s\[]+)\s+\[([^\]]+)\],\s+device\s+(\d+):\s+([^\[]+)\[([^\]]+)\]")
    for line in output.splitlines():
        m = pattern.match(line.strip())
        if not m:
            continue
        card_idx, _card_id, card_name, dev_idx, dev_name, dev_desc = m.groups()
        devices.append(
            AudioDeviceInfo(
                device_id=f"hw:{card_idx},{dev_idx}",
                name=f"{card_name}: {dev_name.strip()} ({dev_desc.strip()})",
                direction=direction,  # type: ignore[arg-type]
                backend="alsa",
                is_default=(len(devices) == 0),
                supports_aec=False,
            )
        )
    return devices


def list_audio_devices() -> list[AudioDeviceInfo]:
    """Enumerate available input and output audio devices without failing offline/sandboxed."""
    devices: list[AudioDeviceInfo] = []

    pactl = shutil.which("pactl")
    if pactl:
        for subcmd, direction in (("sources", "input"), ("sinks", "output")):
            try:
                proc = subprocess.run(
                    [pactl, "list", "short", subcmd],
                    capture_output=True,
                    text=True,
                    timeout=1.5,
                )
                if proc.returncode == 0:
                    for idx, line in enumerate(proc.stdout.splitlines()):
                        cols = line.split("\t")
                        if len(cols) >= 2:
                            name = cols[1].strip()
                            if direction == "input" and name.endswith(".monitor"):
                                continue
                            devices.append(
                                AudioDeviceInfo(
                                    device_id=name,
                                    name=name,
                                    direction=direction,  # type: ignore[arg-type]
                                    backend="pipewire",
                                    is_default=(idx == 0),
                                    supports_aec=("echo" in name.lower()),
                                )
                            )
            except (OSError, subprocess.TimeoutExpired):
                pass

    if not any(d.direction == "input" for d in devices) and shutil.which("arecord"):
        try:
            proc = subprocess.run(["arecord", "-l"], capture_output=True, text=True, timeout=1.5)
            if proc.returncode == 0:
                devices.extend(_parse_alsa_devices(proc.stdout, "input"))
        except (OSError, subprocess.TimeoutExpired):
            pass

    if not any(d.direction == "output" for d in devices) and shutil.which("aplay"):
        try:
            proc = subprocess.run(["aplay", "-l"], capture_output=True, text=True, timeout=1.5)
            if proc.returncode == 0:
                devices.extend(_parse_alsa_devices(proc.stdout, "output"))
        except (OSError, subprocess.TimeoutExpired):
            pass

    return devices


def build_capture_command(
    *,
    sample_rate: int = 16000,
    channels: int = 1,
    device_id: str | None = None,
) -> list[str]:
    """Select the lowest-overhead PipeWire/Pulse/ALSA raw PCM capture command."""
    dev = (device_id or "").strip()
    use_dev = bool(dev and dev.lower() != "default")

    pw_record = shutil.which("pw-record")
    if pw_record and (not use_dev or not dev.startswith("hw:")):
        cmd = [
            pw_record,
            "--raw",
            f"--rate={sample_rate}",
            f"--channels={channels}",
            "--format=s16",
        ]
        if use_dev:
            cmd.extend(["--target", dev])
        cmd.append("-")
        return cmd

    parecord = shutil.which("parecord")
    if parecord and (not use_dev or not dev.startswith("hw:")):
        cmd = [
            parecord,
            f"--rate={sample_rate}",
            f"--channels={channels}",
            "--format=s16le",
            "--raw",
        ]
        if use_dev:
            cmd.extend(["-d", dev])
        return cmd

    arecord = shutil.which("arecord")
    if arecord:
        cmd = [
            arecord,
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

    raise RuntimeError("No PipeWire, PulseAudio, or ALSA capture binary found (pw-record/parecord/arecord)")


class ContinuousAudioCapture:
    """Background continuous PCM frame reader implementing AudioCaptureProtocol."""

    def __init__(
        self,
        *,
        sample_rate: int = 16000,
        channels: int = 1,
        frame_ms: int = 20,
        queue_maxsize: int = 150,
        popen_factory: Callable[..., Any] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.sample_rate = int(sample_rate)
        self.channels = int(channels)
        self.frame_ms = int(frame_ms)
        self._frame_samples = max(1, (self.sample_rate * self.frame_ms) // 1000)
        self._frame_bytes = self._frame_samples * self.channels * 2
        self._queue = BoundedEventQueue[AudioFrame](
            maxsize=queue_maxsize,
            drop_policy=QueueDropPolicy.DROP_OLDEST,
            name="audio_capture",
        )
        self._popen_factory = popen_factory or subprocess.Popen
        self._clock = clock
        self._lock = threading.RLock()
        self._running = False
        self._stop_event = threading.Event()
        self._proc: Any = None
        self._thread: threading.Thread | None = None
        self._device_id: str | None = None
        self._seq = 0
        self._started_at = 0.0
        self._last_error: str | None = None

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._running

    @property
    def dropped_frames(self) -> int:
        return int(self._queue.stats()["dropped"])

    @property
    def last_error(self) -> str | None:
        with self._lock:
            return self._last_error

    def queue_stats(self) -> dict[str, Any]:
        return self._queue.stats()

    def list_devices(self) -> list[AudioDeviceInfo]:
        return list_audio_devices()

    def start(self, *, device_id: str | None = None) -> None:
        with self._lock:
            if self._running:
                return
            self._device_id = device_id
            self._stop_event.clear()
            self._queue.reopen()
            self._queue.clear()
            self._seq = 0
            self._last_error = None
            cmd = build_capture_command(
                sample_rate=self.sample_rate,
                channels=self.channels,
                device_id=device_id,
            )
            self._proc = self._popen_factory(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                bufsize=self._frame_bytes * 4,
            )
            self._started_at = self._clock()
            self._running = True
            self._thread = threading.Thread(
                target=self._reader_loop,
                name="oros-audio-capture",
                daemon=True,
            )
            self._thread.start()

    def _read_exact(self, stream: Any, size: int) -> bytes:
        buf = bytearray()
        while len(buf) < size and not self._stop_event.is_set():
            chunk = stream.read(size - len(buf))
            if not chunk:
                break
            buf.extend(chunk)
        return bytes(buf)

    def _reader_loop(self) -> None:
        assert self._proc is not None and self._proc.stdout is not None
        stdout = self._proc.stdout
        try:
            while not self._stop_event.is_set():
                raw = self._read_exact(stdout, self._frame_bytes)
                if len(raw) < self._frame_bytes:
                    if not self._stop_event.is_set():
                        with self._lock:
                            self._last_error = "Audio capture stream ended unexpectedly"
                    break
                ts_ms = max(0.0, (self._clock() - self._started_at) * 1000.0)
                frame = AudioFrame(
                    sequence=self._seq,
                    pcm_s16le=raw,
                    sample_rate=self.sample_rate,
                    channels=self.channels,
                    timestamp_ms=round(ts_ms, 3),
                    captured_at_ns=time.perf_counter_ns(),
                    duration_ms=float(self.frame_ms),
                    device_id=self._device_id,
                )
                self._seq += 1
                self._queue.put(frame)
        except Exception as exc:
            with self._lock:
                self._last_error = str(exc)
        finally:
            with self._lock:
                self._running = False
            self._queue.close()

    def read_frame(self, *, timeout: float = 0.1) -> AudioFrame | None:
        return self._queue.get(timeout=timeout)

    def stop(self) -> None:
        with self._lock:
            self._stop_event.set()
            self._running = False
            proc = self._proc
            thread = self._thread
            self._proc = None
            self._thread = None
        if proc is not None:
            try:
                proc.terminate()
                proc.wait(timeout=1.5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        self._queue.close()
        if thread is not None and thread.is_alive():
            thread.join(timeout=1.5)


class SimulatedAudioCapture:
    """Deterministic in-memory PCM/WAV frame producer implementing AudioCaptureProtocol."""

    def __init__(
        self,
        *,
        sample_rate: int = 16000,
        channels: int = 1,
        frame_ms: int = 20,
        queue_maxsize: int = 512,
        realtime_pacing: bool = False,
    ) -> None:
        self.sample_rate = int(sample_rate)
        self.channels = int(channels)
        self.frame_ms = int(frame_ms)
        self._frame_bytes = max(2, ((self.sample_rate * self.frame_ms) // 1000) * self.channels * 2)
        self._queue = BoundedEventQueue[AudioFrame](
            maxsize=queue_maxsize,
            drop_policy=QueueDropPolicy.DROP_OLDEST,
            name="sim_audio_capture",
        )
        self._realtime_pacing = realtime_pacing
        self._lock = threading.RLock()
        self._running = False
        self._device_id: str | None = "sim:mic"
        self._seq = 0
        self._ts_ms = 0.0

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._running

    @property
    def dropped_frames(self) -> int:
        return int(self._queue.stats()["dropped"])

    def queue_stats(self) -> dict[str, Any]:
        return self._queue.stats()

    def list_devices(self) -> list[AudioDeviceInfo]:
        return [
            AudioDeviceInfo(
                device_id="sim:mic",
                name="Simulated Microphone (16kHz PCM)",
                direction="input",
                backend="simulated",
                is_default=True,
                supports_aec=True,
            )
        ]

    def start(self, *, device_id: str | None = None) -> None:
        with self._lock:
            self._device_id = device_id or "sim:mic"
            self._queue.reopen()
            self._running = True

    def push_pcm(self, pcm_s16le: bytes, *, source_rate: int | None = None) -> int:
        """Split raw s16le PCM bytes into AudioFrames (resampling linearly if needed)."""
        rate = source_rate or self.sample_rate
        raw = pcm_s16le
        if rate != self.sample_rate and len(raw) >= 4:
            import numpy as np

            src = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
            out_len = max(1, int(round(len(src) * self.sample_rate / rate)))
            x_old = np.linspace(0.0, 1.0, len(src), endpoint=False)
            x_new = np.linspace(0.0, 1.0, out_len, endpoint=False)
            raw = np.clip(np.interp(x_new, x_old, src), -32768, 32767).astype(np.int16).tobytes()

        count = 0
        for offset in range(0, len(raw), self._frame_bytes):
            chunk = raw[offset : offset + self._frame_bytes]
            if len(chunk) < self._frame_bytes:
                chunk = chunk + b"\x00" * (self._frame_bytes - len(chunk))
            with self._lock:
                if not self._running:
                    break
                frame = AudioFrame(
                    sequence=self._seq,
                    pcm_s16le=chunk,
                    sample_rate=self.sample_rate,
                    channels=self.channels,
                    timestamp_ms=round(self._ts_ms, 3),
                    duration_ms=float(self.frame_ms),
                    device_id=self._device_id,
                )
                self._seq += 1
                self._ts_ms += float(self.frame_ms)
            self._queue.put(frame)
            count += 1
            if self._realtime_pacing:
                time.sleep(self.frame_ms / 1000.0)
        return count

    def push_wav_bytes(self, wav_bytes: bytes) -> int:
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            rate = wf.getframerate()
            channels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            frames = wf.readframes(wf.getnframes())
        if sampwidth != 2:
            raise ValueError("SimulatedAudioCapture expects 16-bit PCM WAV")
        if channels > 1:
            import numpy as np

            arr = np.frombuffer(frames, dtype=np.int16).reshape(-1, channels)
            frames = arr.mean(axis=1).astype(np.int16).tobytes()
        return self.push_pcm(frames, source_rate=rate)

    def push_silence_ms(self, duration_ms: int) -> int:
        num_samples = int(self.sample_rate * max(0, duration_ms) / 1000)
        return self.push_pcm(b"\x00\x00" * num_samples, source_rate=self.sample_rate)

    def read_frame(self, *, timeout: float = 0.1) -> AudioFrame | None:
        return self._queue.get(timeout=timeout)

    def stop(self) -> None:
        with self._lock:
            self._running = False
        self._queue.close()
