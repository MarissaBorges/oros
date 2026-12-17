"""Tests for F06 full-duplex RealtimeVoiceSession, NLMS AEC, residual guard, and barge-in."""

from __future__ import annotations

import array
import math
import threading
import time
from collections.abc import Iterator
from pathlib import Path

from backend.app.bootstrap import create_application
from backend.contracts.events import StandardEventType
from backend.contracts.models import ModelRequest
from backend.contracts.voice import (
    AsrEvent,
    AsrEventType,
    AudioFrame,
    LlmStreamChunk,
    StreamingMode,
    VoiceProviderCapabilities,
    VoiceSessionState,
)
from backend.speech.realtime import (
    BargeInController,
    IncrementalTtsPipeline,
    RealtimeVoiceSession,
    ResidualTextEchoGuard,
    SimulatedAudioCapture,
    SimulatedAudioPlayback,
    SimulatedIncrementalTtsEngine,
    SoftwareEchoCanceller,
    VoiceCancellationToken,
    VoiceEventDispatcher,
    VoiceProfileManager,
    VoiceTurnManager,
    probe_system_aec,
)


def _sine_pcm(ms: int, *, rate: int = 16000, amp: int = 8000, freq: float = 300.0) -> bytes:
    n = int(rate * ms / 1000)
    return array.array(
        "h", [int(amp * math.sin(2.0 * math.pi * freq * i / rate)) for i in range(n)]
    ).tobytes()


class _ScriptedStreamingAsr:
    def __init__(self, script_fn) -> None:
        self._script_fn = script_fn
        self._turn_id = 0
        self._session_id = "s"
        self._frames = 0
        self._tok: VoiceCancellationToken | None = None

    def capabilities(self) -> VoiceProviderCapabilities:
        return VoiceProviderCapabilities(
            component="asr",
            engine_name="scripted-asr",
            streaming_mode=StreamingMode.WINDOWED_INCREMENTAL,
        )

    def start_turn(
        self,
        *,
        session_id: str,
        turn_id: int,
        language: str = "auto",
        cancel_token: VoiceCancellationToken | None = None,
    ) -> None:
        del language
        self._session_id = session_id
        self._turn_id = turn_id
        self._frames = 0
        self._tok = cancel_token

    def push_frame(self, frame: AudioFrame) -> list[AsrEvent]:
        self._frames += 1
        if self._frames == 3:
            return [
                AsrEvent(
                    event_type=AsrEventType.PARTIAL,
                    turn_id=self._turn_id,
                    session_id=self._session_id,
                    text=self._script_fn(self._turn_id, partial=True),
                    is_final=False,
                    timestamp_ms=frame.timestamp_ms,
                )
            ]
        return []

    def end_turn(self, *, reason: str = "speech_ended") -> list[AsrEvent]:
        if self._tok is not None and self._tok.is_cancelled:
            return []
        text = self._script_fn(self._turn_id, partial=False)
        return [
            AsrEvent(
                event_type=AsrEventType.FINAL,
                turn_id=self._turn_id,
                session_id=self._session_id,
                text=text,
                is_final=True,
                confidence=0.95,
            ),
            AsrEvent(
                event_type=AsrEventType.SPEECH_ENDED,
                turn_id=self._turn_id,
                session_id=self._session_id,
                text=text,
                is_final=True,
                metadata={"reason": reason},
            ),
        ]

    def cancel(self, reason: str = "cancelled") -> None:
        if self._tok is not None:
            self._tok.cancel(reason)

    def unload(self) -> bool:
        return True


class _SlowStreamingProvider:
    def __init__(self) -> None:
        self.calls: list[int] = []

    def capabilities(self, model_name: str = "qwen2.5:3b"):
        from backend.contracts.models import ModelCapabilities

        return ModelCapabilities(provider="local", model_name=model_name)

    def stream_infer(
        self, request: ModelRequest, *, cancel_event: threading.Event | None = None
    ) -> Iterator[LlmStreamChunk]:
        turn_id = int(request.metadata.get("turn_id") or len(self.calls) + 1)
        self.calls.append(turn_id)
        if turn_id == 1:
            parts = [
                "Iniciando resposta longa para testar interrupção natural. ",
                "Segunda frase que nunca deveria tocar após o usuário interromper. ",
                "Terceira frase que também deve ser cancelada imediatamente.",
            ]
            acc = ""
            for idx, part in enumerate(parts):
                if cancel_event is not None and cancel_event.is_set():
                    return
                acc += part
                yield LlmStreamChunk(
                    request_id=request.request_id,
                    provider="local",
                    model_name="qwen2.5:3b",
                    delta=part,
                    accumulated_text=acc,
                    done=(idx == len(parts) - 1),
                    ttft_ms=10.0,
                )
                time.sleep(0.14)
        else:
            msg = "Entendido Senhor, cancelamento aplicado."
            yield LlmStreamChunk(
                request_id=request.request_id,
                provider="local",
                model_name="qwen2.5:3b",
                delta=msg,
                accumulated_text=msg,
                done=True,
                ttft_ms=8.0,
            )

    def infer(self, request: ModelRequest):
        raise NotImplementedError

    def unload(self, model_name: str | None = None) -> bool:
        return True


def test_nlms_aec_suppresses_echo_and_preserves_double_talk() -> None:
    aec = SoftwareEchoCanceller(filter_length=128, step_size=0.45, enabled=True)
    probe = probe_system_aec()
    assert probe["backend"] in ("software_nlms", "pipewire_aec")

    # Converge NLMS on synthetic 400Hz speaker echo (0.5x reference, 2-sample delay)
    ref_full = _sine_pcm(400, amp=12000, freq=400.0)
    ref_arr = array.array("h")
    ref_arr.frombytes(ref_full)
    echo_arr = array.array("h", [0, 0] + [int(0.5 * s) for s in ref_arr[:-2]])

    frame_samples = 320
    last_tel = None
    for i in range(0, len(ref_arr) - frame_samples, frame_samples):
        ref_slice = array.array("h", ref_arr[i : i + frame_samples]).tobytes()
        mic_slice = array.array("h", echo_arr[i : i + frame_samples]).tobytes()
        _, last_tel = aec.process_frame(
            AudioFrame(
                sequence=i,
                pcm_s16le=mic_slice,
                sample_rate=16000,
                timestamp_ms=float(i),
                duration_ms=20.0,
            ),
            ref_slice,
        )
    assert last_tel is not None
    assert last_tel.erle_db >= 6.0
    assert last_tel.cleaned_rms < last_tel.mic_rms * 0.5

    # Double-talk: strong near-end speech survives without getting erased
    near_pcm = _sine_pcm(20, amp=18000, freq=210.0)
    near_arr = array.array("h")
    near_arr.frombytes(near_pcm)
    mixed = array.array("h", [max(-32768, min(32767, near_arr[k] + echo_arr[k])) for k in range(frame_samples)]).tobytes()
    cleaned_dt, tel_dt = aec.process_frame(
        AudioFrame(sequence=99, pcm_s16le=mixed, sample_rate=16000, timestamp_ms=999.0, duration_ms=20.0),
        array.array("h", ref_arr[:frame_samples]).tobytes(),
    )
    assert tel_dt.double_talk is True
    assert tel_dt.cleaned_rms > 0.25
    assert cleaned_dt.is_echo_cleaned is True

    # Residual text guard rejects assistant self-transcription but allows user speech
    guard = ResidualTextEchoGuard()
    guard.record_assistant_utterance("Todos os serviços locais estão operando normalmente Senhor.")
    assert guard.is_residual_echo("serviços locais operando normalmente") is True
    assert guard.is_residual_echo("qual a temperatura da CPU agora") is False


def test_full_duplex_barge_in_cancels_playback_and_preserves_context(tmp_path: Path) -> None:
    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        auto_start=True,
        recover_on_start=False,
    )
    try:
        cfg = app.context.config_manager
        cfg.update({"voice": {"realtime": {"end_of_turn_silence_ms": 240, "short_pause_tolerance_ms": 100, "barge_in_min_speech_ms": 80}}})
        slow_provider = _SlowStreamingProvider()
        app.inference_runtime.provider = slow_provider
        app.inference_runtime.providers["local"] = slow_provider

        dispatcher = VoiceEventDispatcher(app.context.event_bus)
        pm = VoiceProfileManager(cfg, dispatcher=dispatcher)
        pm.validate_startup(session_id="fd_1")

        capture = SimulatedAudioCapture(sample_rate=16000, frame_ms=20)
        playback = SimulatedAudioPlayback(simulate_play_delay_s=0.05)
        tts_engine = SimulatedIncrementalTtsEngine(chunks_per_segment=4, chunk_ms=40, delay_per_chunk_s=0.02)
        tts_pipeline = IncrementalTtsPipeline(tts_engine, playback, dispatcher=dispatcher, min_chunk_chars=18)
        asr = _ScriptedStreamingAsr(
            lambda tid, partial: ("Qual o" if partial else "Qual o diagnóstico completo?")
            if tid == 1
            else ("Pare" if partial else "Pare e responda curto.")
        )
        turn_mgr = VoiceTurnManager(app.conversational_runtime, app.inference_runtime, pm, dispatcher=dispatcher)
        barge_in = BargeInController(cfg, min_speech_ms=80, rms_threshold=0.02, frame_ms=20)

        session = RealtimeVoiceSession(
            cfg,
            capture=capture,
            asr=asr,
            turn_manager=turn_mgr,
            tts_pipeline=tts_pipeline,
            playback=playback,
            profile_manager=pm,
            dispatcher=dispatcher,
            barge_in=barge_in,
            session_id="fd_1",
        )
        session.start()

        # Turn 1: user speaks (>= min_speech_ms=180), then stops -> triggers slow LLM + playback
        capture.push_pcm(_sine_pcm(240, amp=9000))
        capture.push_silence_ms(300)

        # Wait until session enters SPEAKING and playback starts while mic capture stays active
        deadline = time.monotonic() + 3.0
        while session.status().state != VoiceSessionState.SPEAKING and time.monotonic() < deadline:
            time.sleep(0.01)
        assert session.status().state == VoiceSessionState.SPEAKING
        assert capture.is_running is True  # Full duplex: mic remains active during playback!

        # User interrupts while OROS is still speaking/streaming turn 1!
        gen_before = session.status().generation_id
        capture.push_pcm(_sine_pcm(240, amp=16000, freq=220.0))
        capture.push_silence_ms(300)

        assert session.wait_turn_complete(timeout=4.0) is True
        # Wait briefly for interrupting turn 2 to complete
        time.sleep(0.2)
        assert session.wait_turn_complete(timeout=4.0) is True

        st = session.status()
        assert st.generation_id > gen_before
        assert st.metrics.barge_in_count >= 1
        assert playback.flushed_count >= 1
        assert any(c.turn_id == 2 for c in playback.played_chunks)

        # No turn-1 chunks played AFTER turn-2 chunks began
        turn2_first_idx = next(i for i, c in enumerate(playback.played_chunks) if c.turn_id == 2)
        assert all(c.turn_id != 1 for c in playback.played_chunks[turn2_first_idx:])

        # Barge-in event published & turn 1 + turn 2 context preserved in SQLite
        barge_events = app.context.event_bus.replay(event_type=StandardEventType.VOICE_BARGE_IN.value)
        assert len(barge_events) >= 1
        msgs = app.context.conversations.get_messages("fd_1", limit=10)
        contents = [m["content"] for m in msgs]
        assert "Qual o diagnóstico completo?" in contents
        assert "Pare e responda curto." in contents

        session.stop()
        assert session.status().state == VoiceSessionState.STOPPED
    finally:
        app.stop()


def test_barge_in_adapts_to_noise_floor_during_thinking() -> None:
    barge_in = BargeInController(min_speech_ms=140, rms_threshold=0.015, frame_ms=20)
    # 0.025 RMS ambient noise (amp ~ 1160 -> rms ~ 0.025) must NOT trigger THINKING barge-in when noise_floor=0.02
    noise_pcm = _sine_pcm(20, amp=1160, freq=180.0)
    for i in range(15):  # 300ms
        dec = barge_in.evaluate_frame(
            AudioFrame(sequence=i, pcm_s16le=noise_pcm, sample_rate=16000, timestamp_ms=float(i * 20), duration_ms=20.0),
            noise_floor=0.02,
            state=VoiceSessionState.THINKING,
        )
        assert dec.triggered is False

    # Clear strong user speech (amp=12000 -> rms ~ 0.26) sustained >= 260ms MUST trigger barge-in
    speech_pcm = _sine_pcm(20, amp=12000, freq=260.0)
    triggered = False
    for i in range(20):
        dec = barge_in.evaluate_frame(
            AudioFrame(sequence=100 + i, pcm_s16le=speech_pcm, sample_rate=16000, timestamp_ms=float(i * 20), duration_ms=20.0),
            noise_floor=0.02,
            state=VoiceSessionState.THINKING,
        )
        if dec.triggered:
            triggered = True
            break
    assert triggered is True


def test_realtime_session_publishes_voice_error_and_marks_recovery(tmp_path: Path) -> None:
    class _FailingProvider:
        def capabilities(self, model_name: str = "qwen2.5:3b"):
            from backend.contracts.models import ModelCapabilities

            return ModelCapabilities(provider="local", model_name=model_name)

        def stream_infer(self, request: ModelRequest, *, cancel_event: threading.Event | None = None):
            raise RuntimeError("falha simulada de provedor")
            yield  # pragma: no cover

        def infer(self, request: ModelRequest):
            raise NotImplementedError

        def unload(self, model_name: str | None = None) -> bool:
            return True

    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        auto_start=True,
        recover_on_start=False,
    )
    try:
        cfg = app.context.config_manager
        cfg.update({"voice": {"profile": "local", "realtime": {"end_of_turn_silence_ms": 200, "short_pause_tolerance_ms": 100}}})
        failing = _FailingProvider()
        app.inference_runtime.provider = failing
        app.inference_runtime.providers["local"] = failing

        dispatcher = VoiceEventDispatcher(app.context.event_bus)
        pm = VoiceProfileManager(cfg, dispatcher=dispatcher)
        pm.validate_startup(session_id="err_1")
        capture = SimulatedAudioCapture(sample_rate=16000, frame_ms=20)
        playback = SimulatedAudioPlayback()
        tts_engine = SimulatedIncrementalTtsEngine()
        tts_pipeline = IncrementalTtsPipeline(tts_engine, playback, dispatcher=dispatcher)
        asr = _ScriptedStreamingAsr(lambda _tid, partial: "teste" if partial else "Teste erro.")
        turn_mgr = VoiceTurnManager(app.conversational_runtime, app.inference_runtime, pm, dispatcher=dispatcher)

        session = RealtimeVoiceSession(
            cfg,
            capture=capture,
            asr=asr,
            turn_manager=turn_mgr,
            tts_pipeline=tts_pipeline,
            playback=playback,
            profile_manager=pm,
            dispatcher=dispatcher,
            session_id="err_1",
        )
        session.start()
        capture.push_pcm(_sine_pcm(240, amp=9000))
        capture.push_silence_ms(260)
        deadline = time.monotonic() + 3.0
        while session.status().metrics.llm_turns < 1 and time.monotonic() < deadline:
            time.sleep(0.01)
        assert session.wait_turn_complete(timeout=4.0) is True
        st = session.status()
        assert st.last_error is not None and "falha simulada" in st.last_error
        err_events = app.context.event_bus.replay(event_type=StandardEventType.VOICE_ERROR.value)
        assert len(err_events) >= 1
        state_events = app.context.event_bus.replay(event_type=StandardEventType.VOICE_STATE_CHANGED.value)
        reasons = [e.payload.get("reason") for e in state_events]
        assert "recovered_from_error" in reasons
        assert "turn_completed" not in reasons
        session.stop()
    finally:
        app.stop()
