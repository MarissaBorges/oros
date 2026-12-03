"""Deterministic PCM energy + ZCR Voice Activity Detection and Silero VAD config (E2-10)."""

from __future__ import annotations

import array
import io
import math
import wave
from typing import Any

from backend.config.config_manager import ConfigManager
from backend.speech.contracts import VadResult, VadSegment


class VoiceActivityDetector:
    """Analyze WAV/PCM frames for speech energy and provide Silero VAD parameters."""

    def __init__(
        self,
        config_manager: ConfigManager | None = None,
        *,
        rms_threshold: float | None = None,
        threshold: float | None = None,
        min_silence_ms: int | None = None,
        speech_pad_ms: int | None = None,
        min_speech_ms: int | None = None,
    ) -> None:
        self._config = config_manager
        self._rms_override = rms_threshold
        self._threshold_override = threshold
        self._min_silence_override = min_silence_ms
        self._speech_pad_override = speech_pad_ms
        self._min_speech_override = min_speech_ms

    def _resolved_settings(self) -> tuple[float, float, int, int, int, bool]:
        if self._config is not None:
            sc = self._config.get().speech
            return (
                self._rms_override if self._rms_override is not None else float(sc.vad_rms_threshold),
                self._threshold_override if self._threshold_override is not None else float(sc.vad_threshold),
                self._min_silence_override if self._min_silence_override is not None else int(sc.vad_min_silence_ms),
                self._speech_pad_override if self._speech_pad_override is not None else int(sc.vad_speech_pad_ms),
                self._min_speech_override if self._min_speech_override is not None else int(sc.vad_min_speech_ms),
                bool(sc.vad_enabled),
            )
        return (
            self._rms_override if self._rms_override is not None else 0.008,
            self._threshold_override if self._threshold_override is not None else 0.25,
            self._min_silence_override if self._min_silence_override is not None else 550,
            self._speech_pad_override if self._speech_pad_override is not None else 320,
            self._min_speech_override if self._min_speech_override is not None else 180,
            True,
        )

    def silero_parameters(self) -> dict[str, float | int]:
        """Return calibrated Silero VAD parameters passed directly to Faster-Whisper."""
        _, threshold, min_silence_ms, speech_pad_ms, min_speech_ms, _ = self._resolved_settings()
        return {
            "threshold": threshold,
            "min_silence_duration_ms": min_silence_ms,
            "speech_pad_ms": speech_pad_ms,
            "min_speech_duration_ms": min_speech_ms,
        }

    @staticmethod
    def _decode_pcm_mono(wav_bytes: bytes) -> tuple[int, list[float]] | None:
        try:
            with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
                channels = wf.getnchannels()
                sampwidth = wf.getsampwidth()
                rate = wf.getframerate()
                frames = wf.readframes(wf.getnframes())
        except (wave.Error, EOFError, OSError):
            return None

        if rate <= 0 or channels <= 0 or sampwidth not in {1, 2} or not frames:
            return None

        if sampwidth == 2:
            samples = array.array("h")
            samples.frombytes(frames[: len(frames) - (len(frames) % 2)])
            scale = 32768.0
            raw_vals = samples
        else:
            raw_bytes = array.array("B", frames)
            scale = 128.0
            raw_vals = [b - 128 for b in raw_bytes]  # type: ignore[assignment]

        if channels == 1:
            mono = [float(s) / scale for s in raw_vals]
        else:
            usable = len(raw_vals) - (len(raw_vals) % channels)
            mono = [
                sum(float(raw_vals[i + c]) for c in range(channels)) / (channels * scale)
                for i in range(0, usable, channels)
            ]
        return rate, mono

    def analyze_wav_bytes(self, audio_bytes: bytes) -> VadResult:
        """Analyze PCM WAV frames using RMS energy + ZCR; passes non-WAV streams to Silero VAD."""
        rms_threshold, _, min_silence_ms, speech_pad_ms, min_speech_ms, enabled = (
            self._resolved_settings()
        )
        silero_params = self.silero_parameters()
        if not audio_bytes or len(audio_bytes) < 44:
            return VadResult(
                has_speech=False,
                pcm_analyzed=False,
                vad_parameters=silero_params,
                rejected_reason="Buffer vazio ou insuficiente para fala",
            )

        decoded = self._decode_pcm_mono(audio_bytes)
        if decoded is None:
            return VadResult(
                has_speech=True,
                pcm_analyzed=False,
                vad_parameters=silero_params,
            )

        rate, mono = decoded
        total_samples = len(mono)
        duration_ms = int((total_samples / rate) * 1000)
        if not enabled:
            return VadResult(
                has_speech=True,
                pcm_analyzed=True,
                sample_rate=rate,
                duration_ms=duration_ms,
                speech_duration_ms=duration_ms,
                speech_ratio=1.0 if duration_ms else 0.0,
                vad_parameters=silero_params,
            )

        frame_ms = 20
        frame_len = max(1, int(rate * frame_ms / 1000))
        frame_stats: list[tuple[int, int, float, float, float, bool]] = []
        total_sq = 0.0

        for start_idx in range(0, total_samples, frame_len):
            chunk = mono[start_idx : start_idx + frame_len]
            if not chunk:
                continue
            sq = sum(x * x for x in chunk)
            total_sq += sq
            rms = math.sqrt(sq / len(chunk))
            peak = max(abs(x) for x in chunk)
            crossings = sum(
                1
                for i in range(1, len(chunk))
                if (chunk[i - 1] >= 0.0) != (chunk[i] >= 0.0)
            )
            zcr = crossings / max(1, len(chunk) - 1)
            active = rms >= rms_threshold and zcr <= 0.65
            start_ms = int((start_idx / rate) * 1000)
            end_ms = int(((start_idx + len(chunk)) / rate) * 1000)
            frame_stats.append((start_ms, end_ms, rms, peak, zcr, active))

        overall_rms = math.sqrt(total_sq / max(1, total_samples))
        max_gap_frames = max(1, min_silence_ms // frame_ms)

        raw_spans: list[tuple[int, int]] = []
        idx = 0
        while idx < len(frame_stats):
            if not frame_stats[idx][5]:
                idx += 1
                continue
            seg_start = idx
            last_active = idx
            gap = 0
            idx += 1
            while idx < len(frame_stats):
                if frame_stats[idx][5]:
                    last_active = idx
                    gap = 0
                else:
                    gap += 1
                    if gap > max_gap_frames:
                        break
                idx += 1
            raw_spans.append((seg_start, last_active))

        segments: list[VadSegment] = []
        for s_idx, e_idx in raw_spans:
            seg_start_ms = frame_stats[s_idx][0]
            seg_end_ms = frame_stats[e_idx][1]
            if (seg_end_ms - seg_start_ms) < min_speech_ms:
                continue
            padded_start = max(0, seg_start_ms - speech_pad_ms)
            padded_end = min(duration_ms, seg_end_ms + speech_pad_ms)
            slice_frames = frame_stats[s_idx : e_idx + 1]
            seg_rms = round(
                sum(f[2] for f in slice_frames) / max(1, len(slice_frames)), 5
            )
            seg_peak = round(max(f[3] for f in slice_frames), 5)
            seg_zcr = round(
                sum(f[4] for f in slice_frames) / max(1, len(slice_frames)), 4
            )
            if segments and padded_start <= segments[-1].end_ms:
                prev = segments[-1]
                segments[-1] = VadSegment(
                    start_ms=prev.start_ms,
                    end_ms=max(prev.end_ms, padded_end),
                    rms_energy=round((prev.rms_energy + seg_rms) / 2.0, 5),
                    peak_energy=max(prev.peak_energy, seg_peak),
                    zcr=round((prev.zcr + seg_zcr) / 2.0, 4),
                )
            else:
                segments.append(
                    VadSegment(
                        start_ms=padded_start,
                        end_ms=padded_end,
                        rms_energy=seg_rms,
                        peak_energy=seg_peak,
                        zcr=seg_zcr,
                    )
                )

        speech_ms = sum(max(0, s.end_ms - s.start_ms) for s in segments)
        ratio = round(speech_ms / duration_ms, 4) if duration_ms > 0 else 0.0
        has_speech = bool(segments)
        rejected_reason = (
            None
            if has_speech
            else f"Nenhuma fala acima do limiar VAD (rms={overall_rms:.5f} < {rms_threshold})"
        )
        return VadResult(
            has_speech=has_speech,
            pcm_analyzed=True,
            sample_rate=rate,
            duration_ms=duration_ms,
            speech_duration_ms=speech_ms,
            speech_ratio=min(1.0, ratio),
            rms_energy=round(overall_rms, 5),
            segments=segments,
            vad_parameters=silero_params,
            rejected_reason=rejected_reason,
        )
