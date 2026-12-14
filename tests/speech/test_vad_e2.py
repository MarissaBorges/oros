"""Tests for deterministic PCM VAD and Silero VAD integration (OROS-F27, E2-10)."""

from __future__ import annotations

import array
import io
import math
import random
import wave
from pathlib import Path

from backend import voice as voice_mod
from backend.config.config_manager import ConfigManager
from backend.speech import SpeechPipeline, VoiceActivityDetector


def _make_wav(samples: list[int], *, sample_rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        arr = array.array("h", samples)
        wf.writeframes(arr.tobytes())
    return buf.getvalue()


def _silence_samples(ms: int, *, sample_rate: int = 16000) -> list[int]:
    return [0] * int(sample_rate * ms / 1000)


def _tone_samples(ms: int, *, amplitude: float = 0.25, freq: float = 220.0, sample_rate: int = 16000) -> list[int]:
    count = int(sample_rate * ms / 1000)
    scale = int(32767 * amplitude)
    return [int(scale * math.sin(2.0 * math.pi * freq * i / sample_rate)) for i in range(count)]


def test_vad_rejects_pure_silence_and_low_ambient_noise():
    cfg = ConfigManager(legacy_json_path=None)
    cfg.load()
    vad = VoiceActivityDetector(cfg)

    silent_wav = _make_wav(_silence_samples(1200))
    res_silent = vad.analyze_wav_bytes(silent_wav)
    assert res_silent.pcm_analyzed is True
    assert res_silent.has_speech is False
    assert res_silent.segments == []
    assert res_silent.rejected_reason is not None

    # Low ambient hiss (RMS ~0.002 < vad_rms_threshold=0.008) must also be rejected
    rng = random.Random(42)
    low_noise = [rng.randint(-90, 90) for _ in range(16000)]
    res_noise = vad.analyze_wav_bytes(_make_wav(low_noise))
    assert res_noise.pcm_analyzed is True
    assert res_noise.has_speech is False
    assert res_noise.segments == []


def test_vad_detects_continuous_speech_and_pauses_accurately():
    cfg = ConfigManager(legacy_json_path=None)
    cfg.load()
    vad = VoiceActivityDetector(cfg, min_silence_ms=300, speech_pad_ms=60, min_speech_ms=140)

    # 300ms silence -> 500ms speech -> 800ms pause -> 500ms speech -> 300ms silence
    pcm = (
        _silence_samples(300)
        + _tone_samples(500, amplitude=0.28, freq=180.0)
        + _silence_samples(800)
        + _tone_samples(500, amplitude=0.25, freq=260.0)
        + _silence_samples(300)
    )
    res = vad.analyze_wav_bytes(_make_wav(pcm))
    assert res.has_speech is True
    assert len(res.segments) == 2
    assert 200 <= res.segments[0].start_ms <= 300
    assert 800 <= res.segments[0].end_ms <= 900
    assert 1500 <= res.segments[1].start_ms <= 1650
    assert 2100 <= res.segments[1].end_ms <= 2200
    assert res.speech_ratio > 0.3

    silero = vad.silero_parameters()
    assert silero["threshold"] == 0.25
    assert silero["min_silence_duration_ms"] == 300
    assert silero["speech_pad_ms"] == 60


def test_vad_detects_real_piper_ptbr_speech_and_skips_whisper_on_silence():
    wav_bytes = voice_mod._synthesize_piper_local(
        voice_mod.clean_for_speech("OROS, verifique os módulos NOMOS e SPECTOR.", for_piper=True),
        "pt_BR-cadu-medium",
    )
    assert wav_bytes

    cfg = ConfigManager(legacy_json_path=None)
    cfg.load()
    called = False

    def _never_called(*_a, **_kw):
        nonlocal called
        called = True
        raise AssertionError("Whisper model should not load for pure silence")

    pipeline = SpeechPipeline(cfg)
    pipeline.engine._model_factory = _never_called  # type: ignore[attr-defined]

    # Real Piper WAV has valid speech segments
    vad_real = pipeline.vad.analyze_wav_bytes(wav_bytes)
    assert vad_real.pcm_analyzed is True
    assert vad_real.has_speech is True
    assert vad_real.speech_duration_ms >= 500

    # Pure silence stops at VAD without invoking Faster-Whisper
    silent_res = pipeline.transcribe(_make_wav(_silence_samples(1000)))
    assert silent_res.ok is True
    assert silent_res.empty is True
    assert silent_res.text == ""
    assert called is False
