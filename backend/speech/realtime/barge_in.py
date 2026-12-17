"""Barge-in detector distinguishing near-end user interruption from speaker output."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from backend.config.config_manager import ConfigManager
from backend.contracts.voice import AudioFrame, VoiceSessionState

from .aec import AecTelemetry
from .streaming_vad import StreamingVad


@dataclass(frozen=True)
class BargeInDecision:
    triggered: bool
    pre_roll_frames: tuple[AudioFrame, ...] = field(default_factory=tuple)
    speech_ms: int = 0
    rms_energy: float = 0.0


class BargeInController:
    """Detect sustained user speech during playback/thinking to trigger immediate barge-in."""

    def __init__(
        self,
        config_manager: ConfigManager | None = None,
        *,
        min_speech_ms: int | None = None,
        rms_threshold: float | None = None,
        frame_ms: int = 20,
    ) -> None:
        self._config = config_manager
        self._min_speech_override = min_speech_ms
        self._rms_override = rms_threshold
        self._frame_ms = max(10, int(frame_ms))
        self._pre_roll: deque[AudioFrame] = deque(maxlen=max(4, 240 // self._frame_ms))
        self._voiced_ms = 0

    def _thresholds(self) -> tuple[bool, int, float]:
        if self._config is not None:
            cfg = self._config.get()
            enabled = bool(cfg.voice.realtime.barge_in)
            min_ms = (
                self._min_speech_override
                if self._min_speech_override is not None
                else int(cfg.voice.realtime.barge_in_min_speech_ms)
            )
            rms = (
                self._rms_override
                if self._rms_override is not None
                else max(0.015, float(cfg.speech.vad_rms_threshold) * 1.8)
            )
            return enabled, min_ms, rms
        return (
            True,
            self._min_speech_override if self._min_speech_override is not None else 140,
            self._rms_override if self._rms_override is not None else 0.015,
        )

    def reset(self) -> None:
        self._pre_roll.clear()
        self._voiced_ms = 0

    def evaluate_frame(
        self,
        cleaned_frame: AudioFrame,
        aec_telemetry: AecTelemetry | None = None,
        *,
        noise_floor: float = 0.0,
        state: VoiceSessionState | None = None,
    ) -> BargeInDecision:
        """Inspect an echo-cleaned frame during THINKING/SPEAKING."""
        enabled, min_ms, rms_thresh = self._thresholds()
        if not enabled:
            return BargeInDecision(triggered=False)

        rms, zcr = StreamingVad.frame_features(cleaned_frame)
        self._pre_roll.append(cleaned_frame)
        frame_dur = max(1, int(round(cleaned_frame.duration_ms)))

        # Adapt threshold to the measured room noise floor so ambient noise never self-cancels a turn.
        base_thresh = max(rms_thresh, float(noise_floor) * 2.8)
        min_ms_eff = min_ms
        ref_active = aec_telemetry is not None and aec_telemetry.ref_rms > 0.005

        if state == VoiceSessionState.THINKING:
            # Before audio even begins playing, require stronger sustained speech to cancel LLM thinking.
            min_ms_eff = max(min_ms, 260)
            effective_thresh = max(base_thresh, rms_thresh * 1.35)
        else:
            # When speaker reference is active, require either strong residual or double-talk
            effective_thresh = base_thresh * (
                1.2 if (ref_active and not (aec_telemetry and aec_telemetry.double_talk)) else 1.0
            )

        if rms >= effective_thresh and zcr <= 0.65:
            self._voiced_ms += frame_dur
            if self._voiced_ms >= min_ms_eff:
                frames = tuple(self._pre_roll)
                speech_ms = self._voiced_ms
                self.reset()
                return BargeInDecision(
                    triggered=True,
                    pre_roll_frames=frames,
                    speech_ms=speech_ms,
                    rms_energy=round(rms, 6),
                )
        else:
            self._voiced_ms = max(0, self._voiced_ms - frame_dur)

        return BargeInDecision(triggered=False, speech_ms=self._voiced_ms, rms_energy=round(rms, 6))
