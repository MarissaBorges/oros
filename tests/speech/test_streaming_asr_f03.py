"""Tests for F03 continuous capture, streaming VAD, incremental text merging, and streaming ASR."""

from __future__ import annotations

import array
import io
import math
import wave
from dataclasses import dataclass
from typing import Any

from backend import voice as voice_mod
from backend.config.config_manager import ConfigManager
from backend.contracts.voice import AsrEventType, AudioFrame, StreamingMode
from backend.speech.asr.whisper import FasterWhisperEngine
from backend.speech.realtime import (
    ContinuousAudioCapture,
    IncrementalTextMerger,
    SimulatedAudioCapture,
    StreamingVad,
    VoiceCancellationToken,
    WindowedStreamingAsrEngine,
    list_audio_devices,
)


def _tone_pcm(ms: int, *, rate: int = 16000, amp: int = 7000, freq: float = 240.0) -> bytes:
    n = int(rate * ms / 1000)
    samples = [int(amp * math.sin(2.0 * math.pi * freq * i / rate)) for i in range(n)]
    return array.array("h", samples).tobytes()


def _make_wav(pcm: bytes, *, rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(pcm)
    return buf.getvalue()


class _FakePipeProc:
    def __init__(self, payload: bytes) -> None:
        self.stdout = io.BytesIO(payload)
        self.terminated = False

    def terminate(self) -> None:
        self.terminated = True

    def wait(self, timeout: float | None = None) -> int:
        del timeout
        return 0

    def kill(self) -> None:
        self.terminated = True


@dataclass
class _FakeSeg:
    text: str
    start: float = 0.0
    end: float = 0.8
    avg_logprob: float = -0.2
    no_speech_prob: float = 0.04
    compression_ratio: float = 1.1


@dataclass
class _FakeInfo:
    language: str = "pt"
    language_probability: float = 0.99
    duration: float = 1.0


class _FakeWhisper:
    def __init__(self, script_fn) -> None:
        self._script_fn = script_fn
        self.calls: list[dict[str, Any]] = []

    def transcribe(self, stream, **kwargs):
        self.calls.append(kwargs)
        segs, info = self._script_fn(stream.read(), kwargs)
        return iter(segs), info


def test_continuous_capture_framing_backpressure_and_device_listing() -> None:
    # 10 frames of 20ms @ 16kHz = 10 * 640 bytes = 6400 bytes, queue maxsize=4 => drops oldest
    payload = _tone_pcm(200)
    cap = ContinuousAudioCapture(
        sample_rate=16000,
        frame_ms=20,
        queue_maxsize=4,
        popen_factory=lambda *_a, **_kw: _FakePipeProc(payload),
    )
    cap.start()
    frames = []
    # Give reader thread a moment to push all frames
    while True:
        f = cap.read_frame(timeout=0.05)
        if f is None:
            break
        frames.append(f)
    cap.stop()
    assert cap.is_running is False
    assert len(frames) >= 4
    assert len(frames) + cap.dropped_frames == 10

    devices = list_audio_devices()
    assert isinstance(devices, list)


def test_streaming_vad_preroll_short_pause_and_end_of_turn() -> None:
    cfg = ConfigManager(legacy_json_path=None)
    cfg.load()
    cfg.update({"voice": {"realtime": {"end_of_turn_silence_ms": 600, "short_pause_tolerance_ms": 280}}})
    vad = StreamingVad(cfg, frame_ms=20, pre_roll_ms=120, min_speech_ms=140)

    sim = SimulatedAudioCapture(sample_rate=16000, frame_ms=20)
    sim.start()
    sim.push_silence_ms(200)
    sim.push_pcm(_tone_pcm(360))
    sim.push_silence_ms(260)  # Short mid-phrase pause (< 600ms) -> must NOT end turn
    sim.push_pcm(_tone_pcm(360))
    sim.push_silence_ms(660)  # Long pause (>= 600ms) -> ends turn
    sim.stop()

    events = []
    pre_roll_len = 0
    while True:
        frame = sim.read_frame(timeout=0.01)
        if frame is None:
            break
        out = vad.process_frame(frame)
        events.append(out.event)
        if out.event == "speech_started":
            pre_roll_len = len(out.pre_roll_frames)

    assert events.count("speech_started") == 1
    assert events.count("speech_ended") == 1
    assert pre_roll_len >= 2
    assert events.index("speech_started") < events.index("speech_ended")


def test_incremental_text_merger_avoids_window_duplication() -> None:
    merger = IncrementalTextMerger()
    first = "OROS verifique os projetos NOMOS e SPECTOR"
    merger.commit_window(first, keep_tail_words=2)
    assert merger.committed_text == "OROS verifique os projetos NOMOS"

    second = "e SPECTOR no terminal agora"
    preview = merger.merge_preview(second)
    assert preview == "OROS verifique os projetos NOMOS e SPECTOR no terminal agora"

    final = merger.commit_window(second, keep_tail_words=0)
    assert final == "OROS verifique os projetos NOMOS e SPECTOR no terminal agora"


def test_windowed_streaming_asr_partial_final_language_and_cancellation() -> None:
    cfg = ConfigManager(legacy_json_path=None)
    cfg.load()
    cfg.update({"voice": {"asr": {"partial_interval_ms": 240, "window_overlap_ms": 200, "max_window_seconds": 2.0}}})

    call_idx = 0

    def _script(_audio, kwargs):
        nonlocal call_idx
        call_idx += 1
        lang = kwargs.get("language")
        if lang == "en":
            return ([_FakeSeg(text="System status check completed")], _FakeInfo(language="en", language_probability=0.97))
        if call_idx == 1:
            return ([_FakeSeg(text="OROS abra")], _FakeInfo(language="pt", language_probability=0.98))
        return ([_FakeSeg(text="OROS abra o terminal do NOMOS")], _FakeInfo(language="pt", language_probability=0.99))

    fake_model = _FakeWhisper(_script)
    engine = FasterWhisperEngine(cfg, model_factory=lambda *_: fake_model)
    asr = WindowedStreamingAsrEngine(cfg, engine=engine)
    assert asr.capabilities().streaming_mode == StreamingMode.WINDOWED_INCREMENTAL

    token = VoiceCancellationToken(turn_id=1, generation_id=1)
    asr.start_turn(session_id="s_f03", turn_id=1, language="auto", cancel_token=token)
    assert fake_model.calls == []

    partials = []
    for seq in range(18):  # 360 ms total -> triggers partial around 260ms
        ev_list = asr.push_frame(
            AudioFrame(
                sequence=seq,
                pcm_s16le=_tone_pcm(20),
                sample_rate=16000,
                timestamp_ms=seq * 20.0,
                duration_ms=20.0,
            )
        )
        partials.extend(ev_list)

    assert any(e.event_type == AsrEventType.PARTIAL and not e.is_final for e in partials)
    assert fake_model.calls[0]["language"] is None  # auto detection

    finals = asr.end_turn()
    final_ev = next(e for e in finals if e.event_type == AsrEventType.FINAL)
    assert final_ev.is_final is True
    assert "NOMOS" in final_ev.text
    assert final_ev.language == "pt"

    # Manual language override ("en") and cancellation guard
    cancel_tok = VoiceCancellationToken(turn_id=2, generation_id=2)
    asr.start_turn(session_id="s_f03", turn_id=2, language="en", cancel_token=cancel_tok)
    for seq in range(15):
        asr.push_frame(
            AudioFrame(
                sequence=seq,
                pcm_s16le=_tone_pcm(20),
                sample_rate=16000,
                timestamp_ms=seq * 20.0,
                duration_ms=20.0,
            )
        )
    assert fake_model.calls[-1]["language"] == "en"
    cancel_tok.cancel("barge_in")
    assert asr.end_turn() == []


def test_real_piper_to_faster_whisper_windowed_streaming(monkeypatch) -> None:
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    wav_bytes = voice_mod._synthesize_piper_local(
        voice_mod.clean_for_speech("Olá OROS, liste os projetos agora.", for_piper=True),
        "pt_BR-cadu-medium",
    )
    assert wav_bytes

    cfg = ConfigManager(legacy_json_path=None)
    cfg.load()
    cfg.update({"speech": {"default_model": "base"}, "voice": {"asr": {"partial_interval_ms": 480}}})

    sim = SimulatedAudioCapture(sample_rate=16000, frame_ms=20)
    sim.start()
    sim.push_wav_bytes(wav_bytes)
    sim.stop()

    asr = WindowedStreamingAsrEngine(cfg)
    asr.start_turn(session_id="real_pipe", turn_id=1, language="pt")
    partials = []
    while True:
        frame = sim.read_frame(timeout=0.01)
        if frame is None:
            break
        partials.extend(asr.push_frame(frame))

    finals = asr.end_turn()
    asr.unload()
    final_ev = next(e for e in finals if e.event_type == AsrEventType.FINAL)
    assert final_ev.is_final is True
    assert len(final_ev.text) > 0
    assert any(e.event_type == AsrEventType.PARTIAL for e in partials)
