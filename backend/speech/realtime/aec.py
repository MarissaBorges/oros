"""Acoustic Echo Cancellation (NLMS adaptive filter + PipeWire probe + residual text guard)."""

from __future__ import annotations

import re
import shutil
import subprocess
import time
from collections import deque
from dataclasses import dataclass
from typing import Any

import numpy as np

from backend.contracts.voice import AudioFrame


def probe_system_aec() -> dict[str, Any]:
    """Check whether OS/PipeWire echo-cancel module is active without failing offline."""
    pactl = shutil.which("pactl")
    if not pactl:
        return {"backend": "software_nlms", "os_aec_available": False, "detail": "pactl unavailable"}
    try:
        proc = subprocess.run(
            [pactl, "list", "short", "modules"],
            capture_output=True,
            text=True,
            timeout=1.5,
        )
        if proc.returncode == 0:
            has_aec = "echo-cancel" in proc.stdout.lower()
            return {
                "backend": "pipewire_aec" if has_aec else "software_nlms",
                "os_aec_available": has_aec,
                "detail": "module-echo-cancel detected" if has_aec else "no OS echo-cancel module; using software NLMS",
            }
        return {"backend": "software_nlms", "os_aec_available": False, "detail": "pipewire daemon unreachable"}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"backend": "software_nlms", "os_aec_available": False, "detail": str(exc)}


@dataclass(frozen=True)
class AecTelemetry:
    mic_rms: float
    ref_rms: float
    cleaned_rms: float
    erle_db: float
    double_talk: bool


class SoftwareEchoCanceller:
    """Pure-NumPy NLMS adaptive echo canceller with double-talk protection."""

    def __init__(
        self,
        *,
        filter_length: int = 256,
        step_size: float = 0.25,
        enabled: bool = True,
    ) -> None:
        self.filter_length = max(32, int(filter_length))
        self.step_size = max(0.01, min(1.0, float(step_size)))
        self.enabled = bool(enabled)
        self._weights = np.zeros(self.filter_length, dtype=np.float32)
        self._ref_hist = np.zeros(self.filter_length, dtype=np.float32)
        self._hp_prev_x = 0.0
        self._hp_prev_y = 0.0

    def reset(self) -> None:
        self._weights.fill(0.0)
        self._ref_hist.fill(0.0)
        self._hp_prev_x = 0.0
        self._hp_prev_y = 0.0

    def _highpass(self, x: np.ndarray) -> np.ndarray:
        """Simple DC/sub-80Hz rumble removal filter."""
        if x.size == 0:
            return x
        y = np.empty_like(x)
        prev_x = self._hp_prev_x
        prev_y = self._hp_prev_y
        alpha = 0.96
        for i in range(x.size):
            cur = float(x[i])
            out = alpha * (prev_y + cur - prev_x)
            y[i] = out
            prev_x = cur
            prev_y = out
        self._hp_prev_x = prev_x
        self._hp_prev_y = prev_y
        return y

    def process_frame(
        self,
        mic_frame: AudioFrame,
        reference_pcm: bytes | None,
    ) -> tuple[AudioFrame, AecTelemetry]:
        """Cancel linear speaker echo using the aligned playback reference frame."""
        mic = np.frombuffer(mic_frame.pcm_s16le, dtype=np.int16).astype(np.float32) / 32768.0
        mic_hp = self._highpass(mic)
        mic_rms = float(np.sqrt(np.mean(mic_hp * mic_hp))) if mic_hp.size else 0.0

        if not self.enabled or not reference_pcm or len(reference_pcm) < 4:
            cleaned_pcm = np.clip(mic_hp * 32768.0, -32768, 32767).astype(np.int16).tobytes()
            return (
                mic_frame.model_copy(update={"pcm_s16le": cleaned_pcm, "is_echo_cleaned": True, "rms_energy": round(mic_rms, 6)}),
                AecTelemetry(mic_rms=mic_rms, ref_rms=0.0, cleaned_rms=mic_rms, erle_db=0.0, double_talk=False),
            )

        ref = np.frombuffer(reference_pcm, dtype=np.int16).astype(np.float32) / 32768.0
        if ref.size < mic_hp.size:
            ref = np.pad(ref, (0, mic_hp.size - ref.size))
        elif ref.size > mic_hp.size:
            ref = ref[: mic_hp.size]

        ref_rms = float(np.sqrt(np.mean(ref * ref))) if ref.size else 0.0
        if ref_rms < 1e-4:
            cleaned_pcm = np.clip(mic_hp * 32768.0, -32768, 32767).astype(np.int16).tobytes()
            return (
                mic_frame.model_copy(update={"pcm_s16le": cleaned_pcm, "is_echo_cleaned": True, "rms_energy": round(mic_rms, 6)}),
                AecTelemetry(mic_rms=mic_rms, ref_rms=ref_rms, cleaned_rms=mic_rms, erle_db=0.0, double_talk=False),
            )

        # Double-talk guard: freeze adaptation when near-end energy exceeds speaker reference
        double_talk = mic_rms > max(0.025, ref_rms * 1.15)
        n = mic_hp.size
        err = np.empty(n, dtype=np.float32)
        w = self._weights
        hist = self._ref_hist
        mu = self.step_size
        eps = 1e-4

        for i in range(n):
            hist[1:] = hist[:-1]
            hist[0] = ref[i]
            echo_est = float(np.dot(w, hist))
            e_i = float(mic_hp[i]) - echo_est
            err[i] = e_i
            if not double_talk:
                norm = float(np.dot(hist, hist)) + eps
                w += (mu * e_i / norm) * hist

        cleaned_rms = float(np.sqrt(np.mean(err * err))) if err.size else 0.0
        erle_db = 0.0
        if cleaned_rms > 1e-7 and mic_rms > 1e-7:
            erle_db = round(float(20.0 * np.log10(mic_rms / cleaned_rms)), 2)

        cleaned_pcm = np.clip(err * 32768.0, -32768, 32767).astype(np.int16).tobytes()
        return (
            mic_frame.model_copy(update={"pcm_s16le": cleaned_pcm, "is_echo_cleaned": True, "rms_energy": round(cleaned_rms, 6)}),
            AecTelemetry(
                mic_rms=round(mic_rms, 6),
                ref_rms=round(ref_rms, 6),
                cleaned_rms=round(cleaned_rms, 6),
                erle_db=erle_db,
                double_talk=double_talk,
            ),
        )


class ResidualTextEchoGuard:
    """Reject residual self-transcribed assistant speech when hardware AEC is imperfect."""

    def __init__(self, *, window_seconds: float = 10.0, overlap_threshold: float = 0.7) -> None:
        self.window_seconds = float(window_seconds)
        self.overlap_threshold = float(overlap_threshold)
        self._recent: deque[tuple[float, str]] = deque(maxlen=16)

    def record_assistant_utterance(self, text: str) -> None:
        clean = (text or "").strip()
        if clean:
            self._recent.append((time.monotonic(), clean))

    def is_residual_echo(self, heard_text: str) -> bool:
        now = time.monotonic()
        heard_tokens = {
            tok for tok in re.findall(r"[0-9a-zA-ZÀ-ÿ]+", (heard_text or "").casefold()) if len(tok) >= 3
        }
        if len(heard_tokens) < 3:
            return False

        recent_tokens: set[str] = set()
        for ts, txt in self._recent:
            if now - ts <= self.window_seconds:
                recent_tokens.update(
                    tok for tok in re.findall(r"[0-9a-zA-ZÀ-ÿ]+", txt.casefold()) if len(tok) >= 3
                )
        if not recent_tokens:
            return False
        overlap = sum(1 for tok in heard_tokens if tok in recent_tokens)
        return (overlap / len(heard_tokens)) >= self.overlap_threshold
