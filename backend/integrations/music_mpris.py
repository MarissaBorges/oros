"""MPRIS2 Media Bridge, ExecutionGateway playback controls, and PipeWire 6-band FFT analysis."""

from __future__ import annotations

import collections
import json
import shutil
import subprocess
import threading
import time
from datetime import datetime, timezone
from typing import Any, Callable

import numpy as np

from backend.contracts.policies import PermissionLevel
from backend.security.execution_gateway import ActionOutcome, RegisteredAction

SPECTRUM_BANDS = (
    ("sub_bass", 20.0, 60.0),
    ("bass", 60.0, 250.0),
    ("low_mid", 250.0, 500.0),
    ("mid", 500.0, 2000.0),
    ("high_mid", 2000.0, 4000.0),
    ("presence", 4000.0, 20000.0),
)


def compute_spectrum_frame(
    samples: Any,
    *,
    sample_rate: int = 48000,
    fft_size: int = 4096,
    prev_bass_energy: float = 0.0,
) -> dict[str, Any]:
    """Compute bounded 6-band normalized FFT spectrum, RMS, peak, clipping, and beat estimate."""
    arr = np.asarray(samples, dtype=np.float32).reshape(-1)
    if arr.size == 0:
        return {
            "bands": {name: 0.0 for name, _, _ in SPECTRUM_BANDS},
            "rms": 0.0,
            "peak": 0.0,
            "clipping": False,
            "beat_estimate": {"detected": False, "strength": 0.0, "estimated": True},
            "sample_rate": sample_rate,
            "fft_size": fft_size,
        }

    peak = float(np.max(np.abs(arr)))
    rms = float(np.sqrt(np.mean(np.square(arr))))
    clipping = peak >= 0.99

    if rms < 1e-4:
        return {
            "bands": {name: 0.0 for name, _, _ in SPECTRUM_BANDS},
            "rms": 0.0,
            "peak": round(min(1.0, peak), 4),
            "clipping": False,
            "beat_estimate": {"detected": False, "strength": 0.0, "estimated": True},
            "sample_rate": sample_rate,
            "fft_size": fft_size,
        }

    window_len = min(int(fft_size), arr.size)
    segment = arr[-window_len:]
    if window_len < fft_size:
        padded = np.zeros(fft_size, dtype=np.float32)
        padded[:window_len] = segment * np.hanning(window_len)
    else:
        padded = segment * np.hanning(fft_size)

    spectrum = np.abs(np.fft.rfft(padded))
    freqs = np.fft.rfftfreq(fft_size, d=1.0 / max(1, int(sample_rate)))

    raw_bands: dict[str, float] = {}
    for name, low, high in SPECTRUM_BANDS:
        mask = (freqs >= low) & (freqs < high)
        raw_bands[name] = float(np.mean(spectrum[mask])) if np.any(mask) else 0.0

    max_band = max(raw_bands.values(), default=0.0)
    norm_bands = {
        name: round(min(1.0, val / max_band), 4) if max_band > 1e-6 else 0.0
        for name, val in raw_bands.items()
    }
    bass_energy = (norm_bands["sub_bass"] + norm_bands["bass"]) / 2.0
    beat_detected = bass_energy > 0.45 and (bass_energy - prev_bass_energy) > 0.18
    return {
        "bands": norm_bands,
        "rms": round(min(1.0, rms), 4),
        "peak": round(min(1.0, peak), 4),
        "clipping": clipping,
        "beat_estimate": {
            "detected": bool(beat_detected),
            "strength": round(bass_energy, 4),
            "estimated": True,
        },
        "sample_rate": sample_rate,
        "fft_size": fft_size,
    }


def _default_cmd_runner(cmd: list[str], timeout: float = 2.0) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, shell=False, capture_output=True, text=True, timeout=timeout, check=False)


class MprisMediaBridge:
    """Read-only MPRIS2 metadata bridge via playerctl/busctl with deterministic selection."""

    def __init__(self, *, runner: Callable[[list[str]], Any] | None = None) -> None:
        self._run = runner or _default_cmd_runner

    def list_players(self) -> list[dict[str, Any]]:
        try:
            proc = self._run(["playerctl", "-l"])
        except Exception:
            return []
        if getattr(proc, "returncode", 1) != 0:
            return []
        players: list[dict[str, Any]] = []
        for raw in sorted({line.strip() for line in (proc.stdout or "").splitlines() if line.strip()}):
            status = self._player_status(raw)
            players.append({"player_id": raw, "playback_status": status})
        return players

    def _player_status(self, player_id: str) -> str:
        try:
            proc = self._run(["playerctl", "-p", player_id, "status"])
        except Exception:
            return "Unknown"
        if getattr(proc, "returncode", 1) != 0:
            return "Unknown"
        val = (proc.stdout or "").strip()
        return val if val in {"Playing", "Paused", "Stopped"} else "Unknown"

    def select_player(self, players: list[dict[str, Any]], *, selected_player: str | None = None) -> str | None:
        if not players:
            return None
        ids = {p["player_id"] for p in players}
        if selected_player and selected_player in ids:
            return selected_player
        for target_state in ("Playing", "Paused"):
            matches = sorted(p["player_id"] for p in players if p.get("playback_status") == target_state)
            if matches:
                return matches[0]
        return sorted(ids)[0]

    def snapshot(self, *, selected_player: str | None = None) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        players = self.list_players()
        if not players:
            return {
                "available": False,
                "state": "empty",
                "players": [],
                "selected_player": None,
                "track": None,
                "source": "mpris2",
                "updated_at": now,
            }
        chosen = self.select_player(players, selected_player=selected_player)
        if not chosen:
            return {
                "available": False,
                "state": "empty",
                "players": players,
                "selected_player": None,
                "track": None,
                "source": "mpris2",
                "updated_at": now,
            }
        fmt = "{{mpris:trackid}}\t{{title}}\t{{artist}}\t{{album}}\t{{mpris:artUrl}}\t{{mpris:length}}\t{{position}}\t{{status}}"
        try:
            proc = self._run(["playerctl", "-p", chosen, "metadata", "--format", fmt])
        except Exception:
            return {
                "available": False,
                "state": "unavailable",
                "players": players,
                "selected_player": chosen,
                "track": None,
                "source": "mpris2",
                "updated_at": now,
            }
        if getattr(proc, "returncode", 1) != 0:
            return {
                "available": False,
                "state": "unavailable",
                "players": players,
                "selected_player": chosen,
                "track": None,
                "source": "mpris2",
                "updated_at": now,
            }
        parts = (proc.stdout or "").rstrip("\r\n").split("\t")
        while len(parts) < 8:
            parts.append("")
        track_id, title, artist, album, art_url, length_raw, pos_raw, status = parts[:8]
        duration_us = int(length_raw) if length_raw.isdigit() else None
        position_us = int(pos_raw) if pos_raw.isdigit() else None
        caps = self._capabilities(chosen)
        return {
            "available": True,
            "state": "available",
            "players": players,
            "selected_player": chosen,
            "track": {
                "player_id": chosen,
                "track_id": track_id or None,
                "title": title or None,
                "artist": artist or None,
                "album": album or None,
                "art_url": art_url or None,
                "duration_us": duration_us,
                "position_us": position_us,
                "playback_status": status if status in {"Playing", "Paused", "Stopped"} else "Unknown",
            },
            "capabilities": caps,
            "source": "mpris2",
            "updated_at": now,
        }

    def _capabilities(self, player_id: str) -> dict[str, bool]:
        service = f"org.mpris.MediaPlayer2.{player_id.split('.', 1)[0]}"
        defaults = {
            "can_play": True,
            "can_pause": True,
            "can_go_next": True,
            "can_go_previous": True,
            "can_seek": True,
        }
        try:
            proc = self._run([
                "busctl", "--user", "get-property", service, "/org/mpris/MediaPlayer2",
                "org.mpris.MediaPlayer2.Player", "CanPlay", "CanPause", "CanGoNext", "CanGoPrevious", "CanSeek",
            ])
        except Exception:
            return defaults
        if getattr(proc, "returncode", 1) != 0:
            return defaults
        lines = [line.strip() for line in (proc.stdout or "").splitlines() if line.strip()]
        keys = ("can_play", "can_pause", "can_go_next", "can_go_previous", "can_seek")
        if len(lines) == 5:
            return {k: line.endswith("true") for k, line in zip(keys, lines)}
        return defaults

    def control(self, player_id: str, action: str, *, position_us: int | None = None) -> dict[str, Any]:
        allowed = {"play", "pause", "play_pause", "next", "previous", "seek"}
        if action not in allowed:
            raise ValueError(f"Unsupported music action: {action}")
        caps = self._capabilities(player_id)
        cap_map = {
            "play": "can_play",
            "pause": "can_pause",
            "play_pause": "can_play",
            "next": "can_go_next",
            "previous": "can_go_previous",
            "seek": "can_seek",
        }
        if not caps.get(cap_map[action], False):
            raise PermissionError(f"Player {player_id} does not support {action}")
        if action == "seek":
            if position_us is None or int(position_us) < 0:
                raise ValueError("Seek requires non-negative position_us")
            cmd = ["playerctl", "-p", player_id, "position", str(round(int(position_us) / 1_000_000, 3))]
        else:
            cmd_name = "play-pause" if action == "play_pause" else action
            cmd = ["playerctl", "-p", player_id, cmd_name]
        proc = self._run(cmd)
        if getattr(proc, "returncode", 1) != 0:
            raise RuntimeError(f"MPRIS control failed: {action}")
        return {"ok": True, "player_id": player_id, "action": action}


def register_music_controls(gateway: Any, bridge: MprisMediaBridge | None = None) -> None:
    """Register MPRIS playback controls on ExecutionGateway."""
    media = bridge or MprisMediaBridge()

    def handler(args: dict[str, Any]) -> ActionOutcome:
        payload = json.loads(args.get("payload") or "{}")
        if not isinstance(payload, dict):
            raise ValueError("Invalid music control payload")
        pos = payload.get("position_us")
        result = media.control(args["player_id"], args["action"], position_us=pos)
        return ActionOutcome(True, json.dumps(result), True)

    gateway.register(
        RegisteredAction(
            name="music_control",
            domain="media",
            permission=PermissionLevel.P1,
            parameter_types={"player_id": str, "action": str, "payload": str},
            handler=handler,
            specialist="media",
        )
    )


class MusicStreamSession:
    """Demand-driven, bounded PipeWire audio spectrum & MPRIS metadata session."""

    def __init__(
        self,
        *,
        bridge: MprisMediaBridge | None = None,
        allow_global_monitor: bool = False,
        max_buffer_frames: int = 4,
        max_spectrum_hz: float = 30.0,
        max_position_hz: float = 1.0,
        pw_cli_runner: Callable[[list[str]], Any] | None = None,
        enable_capture: bool = True,
        capture_factory: Callable[[list[str]], Any] | None = None,
    ) -> None:
        self.bridge = bridge or MprisMediaBridge()
        self.allow_global_monitor = allow_global_monitor
        self.max_spectrum_hz = max(1.0, min(float(max_spectrum_hz), 30.0))
        self.max_position_hz = max(0.2, min(float(max_position_hz), 1.0))
        self._pw_cli = pw_cli_runner or _default_cmd_runner
        self._enable_capture = bool(enable_capture)
        self._capture_factory = capture_factory
        self._lock = threading.RLock()
        self._subscribers: dict[str, collections.deque[dict[str, Any]]] = {}
        self._proc: Any | None = None
        self._capture_thread: threading.Thread | None = None
        self._active = False
        self._isolation_state = "idle"
        self._isolated = False
        self._prev_bass = 0.0
        self._last_spectrum_ts = 0.0
        self._last_position_ts = 0.0
        self._seq = 0

    @property
    def is_active(self) -> bool:
        with self._lock:
            return self._active

    @property
    def isolation_status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "isolated": self._isolated,
                "reason": self._isolation_state,
                "capturing": self._proc is not None,
            }

    def resolve_pipewire_target(self, player_id: str | None) -> dict[str, Any]:
        """Resolve PipeWire playback stream node ID/serial for player; never falls back to mic."""
        if not player_id:
            return {"isolated": False, "reason": "no_player_selected", "node_id": None, "serial": None}
        try:
            proc = self._pw_cli(["pw-cli", "list-objects", "Node"])
        except Exception:
            return {"isolated": False, "reason": "pipewire_unavailable", "node_id": None, "serial": None}
        if getattr(proc, "returncode", 1) != 0:
            return {"isolated": False, "reason": "pipewire_unavailable", "node_id": None, "serial": None}
        needle = player_id.split(".", 1)[0].casefold()
        current_id: str | None = None
        current_serial: str | None = None
        is_playback = False
        matches_player = False
        for line in (proc.stdout or "").splitlines():
            stripped = line.strip()
            if stripped.startswith("id ") and ", type PipeWire:Interface:Node" in stripped:
                if current_id and is_playback and matches_player:
                    return {"isolated": True, "reason": "isolated_stream", "node_id": current_id, "serial": current_serial}
                current_id = stripped.split()[1].rstrip(",")
                current_serial = None
                is_playback = False
                matches_player = False
            elif stripped.startswith("object.serial"):
                parts = stripped.split("=", 1)
                if len(parts) == 2:
                    current_serial = parts[1].strip().strip('"')
            elif "media.class" in stripped and "Stream/Output/Audio" in stripped:
                is_playback = True
            elif needle in stripped.casefold():
                matches_player = True
        if current_id and is_playback and matches_player:
            return {"isolated": True, "reason": "isolated_stream", "node_id": current_id, "serial": current_serial}
        return {"isolated": False, "reason": "isolation_unavailable", "node_id": None, "serial": None}

    def _start_isolated_capture(self, target: dict[str, Any]) -> None:
        """Spawn isolated pw-record capture targeting only the selected playback stream."""
        if not self._enable_capture or not target.get("isolated"):
            return
        node_target = str(target.get("serial") or target.get("node_id") or "").strip()
        if not node_target:
            return
        pw_record = "pw-record" if self._capture_factory else shutil.which("pw-record")
        if not pw_record:
            self._isolation_state = "pw_record_unavailable"
            return
        sample_rate = 48000
        fft_size = 4096
        hop_samples = 1600  # 33ms @ 48 kHz -> ~30 Hz updates
        hop_bytes = hop_samples * 2  # s16le mono
        cmd = [
            pw_record,
            "--raw",
            "--format=s16",
            f"--rate={sample_rate}",
            "--channels=1",
            "--latency=30ms",
            "-P",
            "{ stream.capture.sink=true }",
            "--target",
            node_target,
            "-",
        ]
        try:
            proc = (
                self._capture_factory(cmd)
                if self._capture_factory
                else subprocess.Popen(cmd, shell=False, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            )
        except Exception:
            self._isolation_state = "capture_failed"
            return
        self._proc = proc

        def _reader() -> None:
            ring = np.zeros(fft_size, dtype=np.float32)
            stdout = getattr(proc, "stdout", None)
            if stdout is None:
                return
            try:
                while self.is_active:
                    chunk = stdout.read(hop_bytes)
                    if not chunk:
                        break
                    # Keep even byte boundary for s16 decoding.
                    usable = len(chunk) - (len(chunk) % 2)
                    if usable <= 0:
                        continue
                    samples = np.frombuffer(chunk[:usable], dtype="<i2").astype(np.float32) / 32768.0
                    if samples.size >= fft_size:
                        ring = samples[-fft_size:].copy()
                    else:
                        ring = np.roll(ring, -samples.size)
                        ring[-samples.size:] = samples
                    self.push_pcm_samples(ring, sample_rate=sample_rate)
            except Exception:
                with self._lock:
                    if self._active:
                        self._isolation_state = "capture_failed"
            finally:
                with self._lock:
                    if self._proc is proc:
                        rc = getattr(proc, "poll", lambda: 0)()
                        if self._active and rc not in (None, 0):
                            self._isolation_state = "capture_failed"
                        self._proc = None

        thread = threading.Thread(target=_reader, name="music-pw-capture", daemon=True)
        self._capture_thread = thread
        thread.start()

    def subscribe(self, subscriber_id: str, *, player_id: str | None = None) -> collections.deque[dict[str, Any]]:
        with self._lock:
            q: collections.deque[dict[str, Any]] = collections.deque(maxlen=4)
            self._subscribers[subscriber_id] = q
            if not self._active:
                target = self.resolve_pipewire_target(player_id)
                self._isolated = bool(target["isolated"])
                self._isolation_state = target["reason"] if target["isolated"] or not self.allow_global_monitor else "explicit_global_monitor"
                self._active = True
                if target["isolated"]:
                    self._start_isolated_capture(target)
            return q

    def unsubscribe(self, subscriber_id: str) -> None:
        with self._lock:
            self._subscribers.pop(subscriber_id, None)
            if not self._subscribers:
                self.stop()

    def push_pcm_samples(self, samples: Any, *, sample_rate: int = 48000, now: float | None = None) -> dict[str, Any] | None:
        """Process bounded PCM chunk into 6-band spectrum; drops oldest on slow consumers."""
        ts = now if now is not None else time.monotonic()
        with self._lock:
            if not self._active or not self._subscribers:
                return None
            if (ts - self._last_spectrum_ts) < (1.0 / self.max_spectrum_hz):
                return None
            self._last_spectrum_ts = ts
            frame = compute_spectrum_frame(samples, sample_rate=sample_rate, prev_bass_energy=self._prev_bass)
            self._prev_bass = frame["beat_estimate"]["strength"]
            self._seq += 1
            event = {
                "type": "music.spectrum",
                "seq": self._seq,
                "isolation": self._isolation_state,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "frame": frame,
            }
            for q in self._subscribers.values():
                q.append(event)
            return event

    def poll_metadata(self, *, selected_player: str | None = None, now: float | None = None) -> dict[str, Any] | None:
        ts = now if now is not None else time.monotonic()
        with self._lock:
            if (ts - self._last_position_ts) < (1.0 / self.max_position_hz):
                return None
            self._last_position_ts = ts
        snap = self.bridge.snapshot(selected_player=selected_player)
        with self._lock:
            self._seq += 1
            event = {"type": "music.metadata", "seq": self._seq, **snap}
            for q in self._subscribers.values():
                q.append(event)
            return event

    def stop(self) -> None:
        with self._lock:
            self._active = False
            self._isolated = False
            self._isolation_state = "idle"
            self._subscribers.clear()
            proc = self._proc
            self._proc = None
            thread = self._capture_thread
            self._capture_thread = None
        if proc is not None:
            try:
                proc.terminate()
                proc.wait(timeout=1.0)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=0.5)
