"""Streaming frame-by-frame Voice Activity Detection with pre-roll and pause tolerance."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Literal

import numpy as np

from backend.config.config_manager import ConfigManager
from backend.contracts.voice import AudioFrame


@dataclass(frozen=True)
class StreamingVadOutcome:
    """Result emitted for each incoming AudioFrame."""

    event: Literal["silence", "speech_started", "speech_frame", "speech_ended"]
    frame: AudioFrame
    rms_energy: float
    zcr: float
    speech_ms: int = 0
    silence_ms: int = 0
    pre_roll_frames: tuple[AudioFrame, ...] = field(default_factory=tuple)


class StreamingVad:
    """Stateful streaming VAD distinguishing short mid-phrase pauses from end-of-turn silence."""

    def __init__(
        self,
        config_manager: ConfigManager | None = None,
        *,
        rms_threshold: float | None = None,
        pre_roll_ms: int | None = None,
        min_speech_ms: int | None = None,
        end_of_turn_silence_ms: int | None = None,
        max_turn_seconds: float | None = None,
        frame_ms: int = 20,
    ) -> None:
        self._config = config_manager
        self._rms_override = rms_threshold
        self._pre_roll_override = pre_roll_ms
        self._min_speech_override = min_speech_ms
        self._eot_silence_override = end_of_turn_silence_ms
        self._max_turn_override = max_turn_seconds
        self._frame_ms = max(10, int(frame_ms))
        self._pre_roll: deque[AudioFrame] = deque(maxlen=self._pre_roll_capacity())
        self._in_speech = False
        self._voiced_streak_ms = 0
        self._speech_ms = 0
        self._silence_ms = 0
        self._noise_floor = 0.004
        self._utterance_rms_samples: list[float] = []

    def _settings(self) -> tuple[float, int, int, int, int]:
        if self._config is not None:
            cfg = self._config.get()
            sc = cfg.speech
            rc = cfg.voice.realtime
            rms = self._rms_override if self._rms_override is not None else float(sc.vad_rms_threshold)
            pre = self._pre_roll_override if self._pre_roll_override is not None else int(sc.vad_speech_pad_ms)
            min_sp = self._min_speech_override if self._min_speech_override is not None else int(sc.vad_min_speech_ms)
            eot = self._eot_silence_override if self._eot_silence_override is not None else int(rc.end_of_turn_silence_ms)
            max_turn = int((self._max_turn_override if self._max_turn_override is not None else rc.max_turn_seconds) * 1000)
            return rms, pre, min_sp, eot, max_turn
        return (
            self._rms_override if self._rms_override is not None else 0.008,
            self._pre_roll_override if self._pre_roll_override is not None else 320,
            self._min_speech_override if self._min_speech_override is not None else 180,
            self._eot_silence_override if self._eot_silence_override is not None else 400,
            int((self._max_turn_override if self._max_turn_override is not None else 20.0) * 1000),
        )

    def _pre_roll_capacity(self) -> int:
        _, pre_ms, _, _, _ = self._settings()
        return max(1, pre_ms // self._frame_ms)

    def reset(self) -> None:
        self._pre_roll = deque(maxlen=self._pre_roll_capacity())
        self._in_speech = False
        self._voiced_streak_ms = 0
        self._speech_ms = 0
        self._silence_ms = 0
        self._utterance_rms_samples.clear()

    def adapt_noise_floor(self, rms: float | None = None) -> None:
        """Raise noise floor estimate from a recent empty max-turn segment."""
        sample = rms
        if sample is None and self._utterance_rms_samples:
            sample = float(np.median(np.asarray(self._utterance_rms_samples, dtype=np.float32)))
        if sample is not None and sample > 0.0:
            self._noise_floor = min(0.20, max(self._noise_floor, float(sample) * 1.05))
        self._utterance_rms_samples.clear()

    @property
    def in_speech(self) -> bool:
        return self._in_speech

    @property
    def noise_floor(self) -> float:
        return round(self._noise_floor, 6)

    @staticmethod
    def frame_features(frame: AudioFrame) -> tuple[float, float]:
        """Compute normalized RMS energy and Zero-Crossing Rate from s16le PCM."""
        if not frame.pcm_s16le:
            return 0.0, 0.0
        arr = np.frombuffer(frame.pcm_s16le, dtype=np.int16).astype(np.float32) / 32768.0
        if arr.size == 0:
            return 0.0, 0.0
        rms = float(np.sqrt(np.mean(arr * arr)))
        if arr.size < 2:
            return rms, 0.0
        crossings = int(np.sum((arr[:-1] >= 0.0) != (arr[1:] >= 0.0)))
        zcr = crossings / float(arr.size - 1)
        return rms, zcr

    def process_frame(self, frame: AudioFrame) -> StreamingVadOutcome:
        """Evaluate one audio frame and return its streaming VAD state transition."""
        rms_thresh, _, min_speech_ms, eot_silence_ms, max_turn_ms = self._settings()
        frame_dur = max(1, int(round(frame.duration_ms)))
        rms, zcr = self.frame_features(frame)

        start_thresh = max(rms_thresh, self._noise_floor * 2.2)
        keep_thresh = max(rms_thresh * 0.72, self._noise_floor * 1.4)
        zcr_ok = zcr <= 0.65

        if not self._in_speech:
            self._pre_roll.append(frame)
            if rms >= start_thresh and zcr_ok:
                self._voiced_streak_ms += frame_dur
                # Require at least 2 active frames (~40ms) to filter isolated clicks
                if self._voiced_streak_ms >= min(60, frame_dur * 2):
                    self._in_speech = True
                    pre = tuple(self._pre_roll)
                    self._pre_roll.clear()
                    self._speech_ms = sum(int(round(f.duration_ms)) for f in pre)
                    self._silence_ms = 0
                    self._voiced_streak_ms = 0
                    self._utterance_rms_samples = [rms]
                    return StreamingVadOutcome(
                        event="speech_started",
                        frame=frame,
                        rms_energy=round(rms, 6),
                        zcr=round(zcr, 4),
                        speech_ms=self._speech_ms,
                        silence_ms=0,
                        pre_roll_frames=pre,
                    )
            else:
                self._voiced_streak_ms = 0
                # Adapt ambient noise floor whenever below speech start threshold
                self._noise_floor = min(0.20, self._noise_floor * 0.94 + rms * 0.06)
            return StreamingVadOutcome(
                event="silence",
                frame=frame,
                rms_energy=round(rms, 6),
                zcr=round(zcr, 4),
            )

        # Active utterance state: short pauses below eot_silence_ms stay inside the turn
        self._speech_ms += frame_dur
        if len(self._utterance_rms_samples) < 400:
            self._utterance_rms_samples.append(rms)
        if rms >= keep_thresh and zcr_ok:
            self._silence_ms = 0
        else:
            self._silence_ms += frame_dur

        if self._silence_ms >= eot_silence_ms or self._speech_ms >= max_turn_ms:
            total_speech = self._speech_ms
            total_silence = self._silence_ms
            self._in_speech = False
            self._speech_ms = 0
            self._silence_ms = 0
            self._voiced_streak_ms = 0
            self._pre_roll.clear()
            if total_speech - total_silence < min_speech_ms and total_speech < max_turn_ms:
                return StreamingVadOutcome(
                    event="silence",
                    frame=frame,
                    rms_energy=round(rms, 6),
                    zcr=round(zcr, 4),
                )
            return StreamingVadOutcome(
                event="speech_ended",
                frame=frame,
                rms_energy=round(rms, 6),
                zcr=round(zcr, 4),
                speech_ms=total_speech,
                silence_ms=total_silence,
            )

        return StreamingVadOutcome(
            event="speech_frame",
            frame=frame,
            rms_energy=round(rms, 6),
            zcr=round(zcr, 4),
            speech_ms=self._speech_ms,
            silence_ms=self._silence_ms,
        )
