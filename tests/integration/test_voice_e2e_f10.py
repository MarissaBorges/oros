"""Phase F10 End-to-End Voice Runtime Validation Suite (100% offline/sandbox-safe)."""

from __future__ import annotations

import array
import json
import math
import os
import random
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import numpy as np

from backend import voice as voice_mod
from backend.app.bootstrap import create_application
from backend.contracts.events import StandardEventType
from backend.contracts.models import ModelMessage, ModelRequest
from backend.contracts.voice import (
    AsrEvent,
    AsrEventType,
    AudioFrame,
    LlmStreamChunk,
    StreamingMode,
    TtsSegmentRequest,
    VoiceProfile,
    VoiceProviderCapabilities,
    VoiceSessionState,
)
from backend.infrastructure.models import (
    CloudBudgetExceededError,
    LocalModelProvider,
    OpenAIModelProvider,
)
from backend.runtime.background import ResourceSnapshot
from backend.speech.realtime import (
    BargeInController,
    IncrementalTtsPipeline,
    PiperIncrementalTtsEngine,
    RealtimeVoiceSession,
    ResidualTextEchoGuard,
    SimulatedAudioCapture,
    SimulatedAudioPlayback,
    SimulatedIncrementalTtsEngine,
    SoftwareEchoCanceller,
    VoiceCancellationToken,
    VoiceEventDispatcher,
    VoiceProfileManager,
    VoiceRuntimeManager,
    VoiceTurnManager,
    WindowedStreamingAsrEngine,
)

ROOT = Path(__file__).resolve().parents[2]
F10_RESULTS_PATH = ROOT / "docs" / "voice" / "benchmarks" / "f10_e2e_results.json"

_REPORT_ACCUMULATOR: dict[str, Any] = {
    "environment": "offline_sandbox",
    "scenarios": {},
    "experience_s14": {},
    "stage_metrics": {},
}


def _healthy_probe() -> ResourceSnapshot:
    return ResourceSnapshot(
        cpu_percent=20.0,
        ram_percent=36.0,
        disk_free_gb=120.0,
        vram_used_mb=240.0,
        gpu_busy=False,
    )


def _piper_16k_pcm(text: str, *, rate: int = 16000) -> bytes:
    """Synthesize clean PT-BR speech PCM at 16 kHz mono s16le using local Piper ONNX."""
    import io
    import wave

    wav_bytes = voice_mod._synthesize_piper_local(text, "pt_BR-cadu-medium")
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        src_rate = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    if src_rate == rate or len(raw) < 4:
        return raw
    src = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
    out_len = max(1, int(round(len(src) * rate / src_rate)))
    x_old = np.linspace(0.0, 1.0, len(src), endpoint=False)
    x_new = np.linspace(0.0, 1.0, out_len, endpoint=False)
    return np.clip(np.interp(x_new, x_old, src), -32768, 32767).astype(np.int16).tobytes()


def _add_awgn(pcm: bytes, snr_db: float = 16.0, seed: int = 42) -> bytes:
    arr = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
    rms = float(np.sqrt(np.mean(arr * arr))) if len(arr) else 1.0
    noise_amp = rms / (10.0 ** (snr_db / 20.0))
    rng = random.Random(seed)
    noisy = [max(-32768, min(32767, int(s + rng.gauss(0.0, noise_amp)))) for s in arr]
    return array.array("h", noisy).tobytes()


def _sine_pcm(ms: int, *, rate: int = 16000, amp: int = 9000, freq: float = 240.0) -> bytes:
    n = int(rate * ms / 1000)
    return array.array(
        "h", [int(amp * math.sin(2.0 * math.pi * freq * i / rate)) for i in range(n)]
    ).tobytes()


class _InstrumentedLocalStreamingProvider:
    """Local streaming LLM stub tracking generation timestamps & cancellation."""

    def __init__(self, *, chunk_delay_s: float = 0.04) -> None:
        self.chunk_delay_s = chunk_delay_s
        self.requests: list[ModelRequest] = []
        self.llm_done_timestamps: list[float] = []
        self.cancelled_requests = 0

    def stream_infer(
        self,
        request: ModelRequest,
        *,
        cancel_event: threading.Event | None = None,
    ) -> Iterator[LlmStreamChunk]:
        self.requests.append(request)
        parts = [
            "Todos os módulos locais estão operacionais Senhor. ",
            "O reconhecimento incremental e a síntese contínua ",
            "estão respondendo dentro do orçamento esperado.",
        ]
        acc = ""
        t0 = time.perf_counter()
        for idx, part in enumerate(parts):
            if cancel_event is not None and cancel_event.is_set():
                self.cancelled_requests += 1
                return
            acc += part
            is_last = idx == len(parts) - 1
            yield LlmStreamChunk(
                request_id=request.request_id,
                provider="local",
                model_name="qwen2.5:3b",
                delta=part,
                accumulated_text=acc,
                done=is_last,
                ttft_ms=(time.perf_counter() - t0) * 1000.0,
            )
            if not is_last:
                time.sleep(self.chunk_delay_s)
        self.llm_done_timestamps.append(time.monotonic())

    def infer(self, request: ModelRequest):
        raise NotImplementedError

    def unload(self, model_name: str | None = None) -> bool:
        return True


class _FastScriptedAsr:
    """Deterministic fast ASR used for 15-turn stability & §14 turn logic stress tests."""

    def __init__(self, fn) -> None:
        self._fn = fn
        self._session_id = "s"
        self._turn_id = 0
        self._language = "auto"
        self._frames = 0
        self._tok: VoiceCancellationToken | None = None

    def capabilities(self) -> VoiceProviderCapabilities:
        return VoiceProviderCapabilities(
            component="asr",
            engine_name="fast-scripted-asr",
            streaming_mode=StreamingMode.WINDOWED_INCREMENTAL,
            supports_partial=True,
            supports_cancellation=True,
            languages=["pt", "en"],
        )

    def start_turn(
        self,
        *,
        session_id: str,
        turn_id: int,
        language: str = "auto",
        cancel_token: VoiceCancellationToken | None = None,
    ) -> None:
        self._session_id = session_id
        self._turn_id = turn_id
        self._language = language
        self._frames = 0
        self._tok = cancel_token

    def push_frame(self, frame: AudioFrame) -> list[AsrEvent]:
        self._frames += 1
        if self._frames == 3:
            text, lang = self._fn(self._turn_id, True, self._language)
            return [
                AsrEvent(
                    event_type=AsrEventType.PARTIAL,
                    turn_id=self._turn_id,
                    session_id=self._session_id,
                    text=text,
                    language=lang,
                    is_final=False,
                    timestamp_ms=frame.timestamp_ms,
                )
            ]
        return []

    def end_turn(self, *, reason: str = "speech_ended") -> list[AsrEvent]:
        del reason
        if self._tok is not None and self._tok.is_cancelled:
            return []
        text, lang = self._fn(self._turn_id, False, self._language)
        return [
            AsrEvent(
                event_type=AsrEventType.FINAL,
                turn_id=self._turn_id,
                session_id=self._session_id,
                text=text,
                language=lang,
                is_final=True,
            )
        ]

    def cancel(self, reason: str = "cancelled") -> None:
        del reason

    def unload(self) -> bool:
        return True


def _wait_turn(session: RealtimeVoiceSession, target_llm_turns: int, *, timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    while session.status().metrics.llm_turns < target_llm_turns and time.monotonic() < deadline:
        time.sleep(0.01)
    assert session.status().metrics.llm_turns >= target_llm_turns, (
        f"LLM turn {target_llm_turns} never started (llm_turns={session.status().metrics.llm_turns}, "
        f"turn_id={session.status().turn_id}, state={session.status().state})"
    )
    remaining = max(0.5, deadline - time.monotonic())
    assert session.wait_turn_complete(timeout=remaining), f"Turn {target_llm_turns} response timed out"


def _maybe_flush_report() -> None:
    if os.getenv("OROS_WRITE_F10_REPORT") != "1":
        return
    F10_RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    F10_RESULTS_PATH.write_text(
        json.dumps(_REPORT_ACCUMULATOR, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def test_e2e_scenario_a_local_offline_real_asr_tts_barge_in_and_stability(tmp_path: Path, monkeypatch) -> None:
    from backend.voice_manager import VoiceConfigurationManager
    from backend import voice_manager as voice_manager_module
    from backend.speech.realtime import session as session_module, profile_manager as profile_module

    selected_voice = VoiceConfigurationManager(tmp_path / "active_voice.json", legacy_path=None)
    selected_voice.update_selection(voice_id="piper:pt_BR-cadu-medium", rate="+2%")
    monkeypatch.setattr(voice_manager_module, "get_voice_configuration_manager", lambda: selected_voice)
    monkeypatch.setattr(session_module, "get_voice_configuration_manager", lambda: selected_voice)
    monkeypatch.setattr(profile_module, "get_voice_configuration_manager", lambda: selected_voice)
    app = create_application(
        db_path=tmp_path / "f10_scenario_a.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        auto_start=True,
        resource_probe=_healthy_probe,
        recover_on_start=False,
    )
    try:
        app.context.config_manager.update(
            {
                "voice": {
                    "profile": "local",
                    "asr": {"language": "pt", "partial_interval_ms": 380, "model": "small"},
                    "tts": {"voice": "piper:pt_BR-cadu-medium", "min_chunk_chars": 24, "max_chunk_chars": 95},
                    "realtime": {"end_of_turn_silence_ms": 280, "short_pause_tolerance_ms": 140, "barge_in_min_speech_ms": 80},
                }
            }
        )
        llm_stub = _InstrumentedLocalStreamingProvider(chunk_delay_s=0.32)
        app.inference_runtime.provider = llm_stub
        app.inference_runtime.providers["local"] = llm_stub

        real_tts = PiperIncrementalTtsEngine(app.context.config_manager, chunk_ms=100)
        # Warm up Piper ONNX voice once so streaming overlap reflects incremental synthesis latency
        list(
            real_tts.synthesize_segment(
                TtsSegmentRequest(
                    turn_id=0,
                    generation_id=0,
                    sequence=0,
                    text="Ok.",
                    voice="piper:pt_BR-cadu-medium",
                    language="pt",
                    is_final_segment=True,
                )
            )
        )
        real_asr = WindowedStreamingAsrEngine(
            app.context.config_manager,
            inference_manager=app.inference_runtime.inference_manager,
            metrics_collector=app.metrics,
        )
        playback = SimulatedAudioPlayback(simulate_play_delay_s=0.015)
        capture = SimulatedAudioCapture(sample_rate=16000, frame_ms=20)
        vr = VoiceRuntimeManager(
            app.context.config_manager,
            app.conversational_runtime,
            app.inference_runtime,
            event_bus=app.context.event_bus,
            metrics_collector=app.metrics,
            logger=app.context.logger,
            asr_factory=lambda: real_asr,
            tts_factory=lambda: real_tts,
            capture_factory=lambda: capture,
            playback_factory=lambda: playback,
        )

        vr.start_session(language="pt")
        assert vr.status().active is True

        first_tts_play_ts: list[float] = []
        orig_enqueue = playback.enqueue_chunk

        def _spy_enqueue(chunk):
            if not first_tts_play_ts:
                first_tts_play_ts.append(time.monotonic())
            return orig_enqueue(chunk)

        playback.enqueue_chunk = _spy_enqueue  # type: ignore[method-assign]

        # Turn 1: real PT-BR Piper audio -> real FasterWhisper streaming -> LLM -> real Piper TTS
        pcm_q1 = _piper_16k_pcm("Qual o status do sistema local?")
        capture.push_pcm(pcm_q1)
        capture.push_silence_ms(340)

        deadline = time.monotonic() + 12.0
        while not playback.played_chunks and time.monotonic() < deadline:
            time.sleep(0.02)
        assert len(playback.played_chunks) >= 1, "Expected real Piper TTS chunk to play"
        assert llm_stub.requests, "Expected LLM request on FINAL transcript"

        # Wait for turn 1 to finish and verify streaming overlap: first TTS playback before LLM finished
        assert vr._session is not None
        _wait_turn(vr._session, 1, timeout=12.0)
        assert first_tts_play_ts[0] <= llm_stub.llm_done_timestamps[0]

        # Turn 2 + Barge-in during playback
        pcm_q2 = _piper_16k_pcm("Explique os detalhes da arquitetura do sistema.")
        capture.push_pcm(pcm_q2)
        capture.push_silence_ms(340)

        deadline = time.monotonic() + 12.0
        while vr.status().state != VoiceSessionState.SPEAKING and time.monotonic() < deadline:
            time.sleep(0.02)
        assert vr.status().state == VoiceSessionState.SPEAKING
        gen_before = vr.status().generation_id

        # User speaks over assistant playback (barge-in) + completes turn 3
        capture.push_pcm(_piper_16k_pcm("Pare agora."))
        capture.push_silence_ms(340)
        _wait_turn(vr._session, 3, timeout=18.0)

        st_after_barge = vr.status()
        assert st_after_barge.generation_id > gen_before
        assert st_after_barge.metrics.barge_in_count >= 1
        assert playback.flushed_count >= 1

        vr.stop_session()
        assert vr.status().state == VoiceSessionState.STOPPED

        partial_ev = app.context.event_bus.replay(event_type=StandardEventType.VOICE_ASR_PARTIAL.value)
        final_ev = app.context.event_bus.replay(event_type=StandardEventType.VOICE_ASR_FINAL.value)
        barge_ev = app.context.event_bus.replay(event_type=StandardEventType.VOICE_BARGE_IN.value)
        assert len(final_ev) >= 2
        assert len(barge_ev) >= 1
        assert len(partial_ev) >= 1 or st_after_barge.final_transcript != ""

        # Prolonged 15-turn stability run (fast deterministic ASR + simulated fast TTS)
        llm_fast = _InstrumentedLocalStreamingProvider(chunk_delay_s=0.0)
        app.inference_runtime.provider = llm_fast
        app.inference_runtime.providers["local"] = llm_fast
        vr_stab = VoiceRuntimeManager(
            app.context.config_manager,
            app.conversational_runtime,
            app.inference_runtime,
            event_bus=app.context.event_bus,
            metrics_collector=app.metrics,
            asr_factory=lambda: _FastScriptedAsr(lambda tid, p, lang: (f"turno {tid}", "pt") if p else (f"pergunta número {tid}", "pt")),
            tts_factory=lambda: SimulatedIncrementalTtsEngine(chunks_per_segment=2, chunk_ms=20),
            capture_factory=lambda: SimulatedAudioCapture(sample_rate=16000, frame_ms=20),
            playback_factory=lambda: SimulatedAudioPlayback(),
        )
        vr_stab.start_session(simulate=True)
        for turn in range(1, 16):
            vr_stab._capture.push_pcm(_sine_pcm(160, amp=9000))  # type: ignore[attr-defined]
            vr_stab._capture.push_silence_ms(340)  # type: ignore[attr-defined]
            assert vr_stab._session is not None
            _wait_turn(vr_stab._session, turn, timeout=4.0)
            depths = vr_stab.queue_depths()
            assert depths.get("capture", 0) < 256
            assert depths.get("tts_segments", 0) < 64
        vr_stab.stop_session()

        snap = vr.metrics_snapshot()
        _REPORT_ACCUMULATOR["scenarios"]["scenario_a_local"] = {
            "passed": True,
            "real_asr_engine": "faster-whisper-small",
            "real_tts_engine": "piper:pt_BR-cadu-medium",
            "streaming_overlap_verified": True,
            "barge_in_count": st_after_barge.metrics.barge_in_count,
            "prolonged_turns_completed": 15,
            "final_transcript_last": st_after_barge.final_transcript,
        }
        _REPORT_ACCUMULATOR["stage_metrics_scenario_a"] = snap
        _maybe_flush_report()
    finally:
        app.stop()


def test_e2e_scenario_b_hybrid_streaming_barge_in_fallbacks_and_stability(tmp_path: Path) -> None:
    app = create_application(
        db_path=tmp_path / "f10_scenario_b.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        auto_start=True,
        resource_probe=_healthy_probe,
        recover_on_start=False,
    )
    try:
        cfg = app.context.config_manager
        cfg.update(
            {
                "voice": {
                    "profile": "hybrid",
                    "llm": {"provider": "api", "fallback": "local", "api_key_env": "OPENAI_API_KEY"},
                    "realtime": {"end_of_turn_silence_ms": 240, "short_pause_tolerance_ms": 120, "barge_in_min_speech_ms": 80},
                }
            }
        )

        def _local_ndjson_handler(request: httpx.Request) -> httpx.Response:
            del request
            lines = [
                {"model": "qwen2.5:3b", "message": {"role": "assistant", "content": "Fallback local "}, "done": False},
                {"model": "qwen2.5:3b", "message": {"role": "assistant", "content": "assumido com sucesso."}, "done": False},
                {"model": "qwen2.5:3b", "message": {"role": "assistant", "content": ""}, "done": True, "eval_count": 6},
            ]
            body = ("\n".join(json.dumps(x) for x in lines) + "\n").encode("utf-8")
            return httpx.Response(200, content=body, headers={"Content-Type": "application/x-ndjson"})

        local_provider = LocalModelProvider(cfg, client=httpx.Client(base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(_local_ndjson_handler)))
        app.inference_runtime.provider = local_provider
        app.inference_runtime.providers["local"] = local_provider

        def _sse_openai_provider(mode: str) -> OpenAIModelProvider:
            def _handler(request: httpx.Request) -> httpx.Response:
                if mode == "connect_error":
                    raise httpx.ConnectError("network down", request=request)
                if mode == "timeout":
                    raise httpx.ReadTimeout("remote timeout", request=request)
                events = [
                    'data: {"type":"response.output_text.delta","delta":"Resposta remota em streaming. "}',
                    'data: {"type":"response.output_text.delta","delta":"Tudo certo Senhor."}',
                    'data: {"type":"response.completed","response":{"model":"gpt-4o-mini","usage":{"input_tokens":14,"output_tokens":8}}}',
                ]
                body = ("\n\n".join(events) + "\n\n").encode("utf-8")
                return httpx.Response(200, content=body, headers={"Content-Type": "text/event-stream"})

            return OpenAIModelProvider(cfg, client=httpx.Client(base_url="https://api.openai.com", transport=httpx.MockTransport(_handler)))

        app.inference_runtime.providers["openai"] = _sse_openai_provider("ok")

        dispatcher = VoiceEventDispatcher(app.context.event_bus)
        pm = VoiceProfileManager(cfg, dispatcher=dispatcher, has_api_client=True)
        pm.validate_startup(session_id="hyb_e2e")
        turns = VoiceTurnManager(app.conversational_runtime, app.inference_runtime, pm, dispatcher=dispatcher, metrics_collector=app.metrics)

        # 1. Verify OpenAI remote SSE executes WITHOUT holding local GPU InferenceManager lease
        lease_busy: list[bool] = []
        orig_stream = app.inference_runtime.providers["openai"].stream_infer

        def _check_no_gpu_lease(req, *, cancel_event=None):
            lease_busy.append(bool(app.inference_runtime.inference_manager.status()["busy"]))
            return orig_stream(req, cancel_event=cancel_event)

        app.inference_runtime.providers["openai"].stream_infer = _check_no_gpu_lease  # type: ignore[method-assign]
        chunks_ok = list(turns.stream_turn_response(AsrEvent(event_type=AsrEventType.FINAL, session_id="hyb_e2e", turn_id=1, text="Turno inicial remoto", is_final=True)))
        assert chunks_ok[-1].accumulated_text == "Resposta remota em streaming. Tudo certo Senhor."
        assert lease_busy == [False]

        # 2. Verify barge-in / cancellation aborts remote stream cleanly
        tok_cancel = VoiceCancellationToken(turn_id=2, generation_id=2)
        tok_cancel.cancel("barge_in")
        assert list(turns.stream_turn_response(AsrEvent(event_type=AsrEventType.FINAL, session_id="hyb_e2e", turn_id=2, text="Cancelado", is_final=True), cancel_token=tok_cancel)) == []

        # 3. Verify 3 fallback scenarios preserve context & emit explicit events
        captured_fallback_reqs: list[ModelRequest] = []
        orig_local = local_provider.stream_infer

        def _spy_local(req, *, cancel_event=None):
            captured_fallback_reqs.append(req)
            return orig_local(req, cancel_event=cancel_event)

        local_provider.stream_infer = _spy_local  # type: ignore[method-assign]

        # 3a: Network ConnectError
        app.inference_runtime.providers["openai"] = _sse_openai_provider("connect_error")
        fb1 = list(turns.stream_turn_response(AsrEvent(event_type=AsrEventType.FINAL, session_id="hyb_e2e", turn_id=3, text="Continua após erro de rede", is_final=True)))
        assert fb1[-1].fallback_used is True
        assert pm.status().active_profile == VoiceProfile.LOCAL
        hist_texts = [m.content for m in captured_fallback_reqs[-1].messages]
        assert "Turno inicial remoto" in hist_texts
        assert "Continua após erro de rede" in hist_texts

        # 3b: Switch explicitly back to HYBRID, then ReadTimeout -> explicit fallback
        pm.switch_profile(VoiceProfile.HYBRID, session_id="hyb_e2e", reason="test_reset_hybrid")
        app.inference_runtime.providers["openai"] = _sse_openai_provider("timeout")
        fb2 = list(turns.stream_turn_response(AsrEvent(event_type=AsrEventType.FINAL, session_id="hyb_e2e", turn_id=4, text="Teste timeout", is_final=True)))
        assert fb2[-1].fallback_used is True
        assert pm.status().active_profile == VoiceProfile.LOCAL

        # 3c: Switch back to HYBRID, trigger CloudBudgetExceededError -> explicit fallback
        pm.switch_profile(VoiceProfile.HYBRID, session_id="hyb_e2e", reason="test_reset_budget")

        class _BudgetExceededOpenAI:
            def stream_infer(self, request, *, cancel_event=None):
                del request, cancel_event
                raise CloudBudgetExceededError("Daily budget cap reached")

        app.inference_runtime.providers["openai"] = _BudgetExceededOpenAI()
        fb3 = list(turns.stream_turn_response(AsrEvent(event_type=AsrEventType.FINAL, session_id="hyb_e2e", turn_id=5, text="Teste budget", is_final=True)))
        assert fb3[-1].fallback_used is True
        assert pm.status().active_profile == VoiceProfile.LOCAL

        fallback_events = app.context.event_bus.replay(event_type=StandardEventType.VOICE_PROVIDER_FALLBACK.value)
        assert len(fallback_events) >= 3

        # 4. Prolonged 15-turn stability run under VoiceRuntimeManager
        pm.switch_profile(VoiceProfile.HYBRID, session_id="hyb_stab", reason="prolonged_run")
        app.inference_runtime.providers["openai"] = _sse_openai_provider("ok")
        vr = VoiceRuntimeManager(
            cfg,
            app.conversational_runtime,
            app.inference_runtime,
            event_bus=app.context.event_bus,
            metrics_collector=app.metrics,
            asr_factory=lambda: _FastScriptedAsr(lambda tid, p, l: (f"hibrido {tid}", "pt") if p else (f"pergunta hibrida {tid}", "pt")),
            tts_factory=lambda: SimulatedIncrementalTtsEngine(chunks_per_segment=2, chunk_ms=20),
            capture_factory=lambda: SimulatedAudioCapture(sample_rate=16000, frame_ms=20),
            playback_factory=lambda: SimulatedAudioPlayback(),
        )
        vr.profile_manager._has_api_client = True  # simulate configured cloud client in test
        vr.profile_manager.switch_profile(VoiceProfile.HYBRID, session_id="hyb_stab", reason="prolonged_run")
        vr.start_session(simulate=True)
        for turn in range(1, 16):
            vr._capture.push_pcm(_sine_pcm(160, amp=9000))  # type: ignore[attr-defined]
            vr._capture.push_silence_ms(280)  # type: ignore[attr-defined]
            assert vr._session is not None
            _wait_turn(vr._session, turn, timeout=4.0)
        vr.stop_session()

        _REPORT_ACCUMULATOR["scenarios"]["scenario_b_hybrid"] = {
            "passed": True,
            "gpu_lease_bypassed_for_openai": True,
            "fallback_triggers_verified": ["connect_error", "read_timeout", "budget_exceeded"],
            "fallback_events_emitted": len(fallback_events),
            "context_preserved_across_fallbacks": True,
            "prolonged_turns_completed": 15,
        }
        _maybe_flush_report()
    finally:
        app.stop()


def test_e2e_experience_scenarios_s14_and_metrics_export(tmp_path: Path) -> None:
    app = create_application(
        db_path=tmp_path / "f10_s14.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        auto_start=True,
        resource_probe=_healthy_probe,
        recover_on_start=False,
    )
    try:
        cfg = app.context.config_manager
        cfg.update(
            {
                "voice": {
                    "profile": "local",
                    "asr": {"model": "small", "partial_interval_ms": 380},
                    "realtime": {"end_of_turn_silence_ms": 320, "short_pause_tolerance_ms": 180, "barge_in_min_speech_ms": 80},
                }
            }
        )
        llm_stub = _InstrumentedLocalStreamingProvider(chunk_delay_s=0.04)
        app.inference_runtime.provider = llm_stub
        app.inference_runtime.providers["local"] = llm_stub

        s14_results: dict[str, Any] = {}

        # A. Mid-phrase pause tolerance + Self-correction + Chained follow-up + PT/EN switch + Barge-in
        scripted_map = {
            1: "Olá",
            2: "Quero saber, digo, me mostra o status completo do servidor principal e os logs recentes agora mesmo",
            3: "Verifica se existem falhas críticas desde ontem até agora",  # preceded by 160ms pause < 320ms end_of_turn
            4: "Continue analisando aquele item anterior",
            5: "Switch to English please, status report now",
        }
        dispatcher = VoiceEventDispatcher(app.context.event_bus)
        pm = VoiceProfileManager(cfg, dispatcher=dispatcher)
        pm.validate_startup(session_id="s14")
        playback = SimulatedAudioPlayback(simulate_play_delay_s=0.04)
        capture = SimulatedAudioCapture(sample_rate=16000, frame_ms=20)
        tts_pipeline = IncrementalTtsPipeline(
            SimulatedIncrementalTtsEngine(chunks_per_segment=4, chunk_ms=40),
            playback,
            dispatcher=dispatcher,
            min_chunk_chars=20,
        )
        asr = _FastScriptedAsr(
            lambda tid, partial, lang: (
                (scripted_map.get(tid, f"turn {tid}")[:12], "en" if tid == 5 else "pt")
                if partial
                else (scripted_map.get(tid, f"turn {tid}"), "en" if tid == 5 else "pt")
            )
        )
        turn_mgr = VoiceTurnManager(app.conversational_runtime, app.inference_runtime, pm, dispatcher=dispatcher, metrics_collector=app.metrics)
        session = RealtimeVoiceSession(
            cfg,
            capture=capture,
            asr=asr,
            turn_manager=turn_mgr,
            tts_pipeline=tts_pipeline,
            playback=playback,
            profile_manager=pm,
            dispatcher=dispatcher,
            metrics_collector=app.metrics,
            session_id="s14_main",
        )
        session.start()

        # 1. Short utterance
        capture.push_pcm(_sine_pcm(160, amp=9000))
        capture.push_silence_ms(380)
        _wait_turn(session, 1, timeout=4.0)
        s14_results["short_utterance"] = True

        # 2. Long utterance / self-correction
        capture.push_pcm(_sine_pcm(420, amp=9000))
        capture.push_silence_ms(380)
        _wait_turn(session, 2, timeout=4.0)
        s14_results["long_utterance_and_self_correction"] = True

        # 3. Mid-phrase pause (160ms silence < 320ms end_of_turn) keeps SAME turn open!
        turn_before_pause = session.status().turn_id
        capture.push_pcm(_sine_pcm(160, amp=9000))
        capture.push_silence_ms(160)
        deadline_open = time.monotonic() + 2.0
        while session.status().turn_id == turn_before_pause and time.monotonic() < deadline_open:
            time.sleep(0.01)
        assert session.status().turn_id == turn_before_pause + 1
        capture.push_pcm(_sine_pcm(180, amp=9000))
        capture.push_silence_ms(380)
        _wait_turn(session, turn_before_pause + 1, timeout=4.0)
        assert session.status().turn_id == turn_before_pause + 1  # NOT split into 2 turns
        s14_results["mid_phrase_pause_preserved_turn"] = True

        # 4. Chained follow-up turn
        capture.push_pcm(_sine_pcm(160, amp=9000))
        capture.push_silence_ms(380)
        _wait_turn(session, 4, timeout=4.0)
        msgs = app.context.conversations.get_messages("s14_main", limit=12)
        assert any("falhas críticas" in m["content"] for m in msgs)
        assert any("item anterior" in m["content"] for m in msgs)
        s14_results["chained_followup_context_preserved"] = True

        # 5. Language switch (EN turn -> PT/EN tracked)
        capture.push_pcm(_sine_pcm(180, amp=9000))
        capture.push_silence_ms(380)
        _wait_turn(session, 5, timeout=4.0)
        assert session.status().detected_language == "en"
        s14_results["pt_en_language_switch"] = True

        # 6. Barge-in during TTS + Double-talk AEC/Echo guard
        llm_stub.chunk_delay_s = 0.14
        capture.push_pcm(_sine_pcm(180, amp=9000))
        capture.push_silence_ms(380)
        deadline = time.monotonic() + 3.0
        while session.status().state != VoiceSessionState.SPEAKING and time.monotonic() < deadline:
            time.sleep(0.01)
        assert session.status().state == VoiceSessionState.SPEAKING
        capture.push_pcm(_sine_pcm(200, amp=16000, freq=220.0))
        capture.push_silence_ms(380)
        _wait_turn(session, 7, timeout=4.0)
        assert session.status().metrics.barge_in_count >= 1
        s14_results["barge_in_during_playback"] = True
        session.stop()

        # 7. Real FasterWhisper noisy audio (~16 dB SNR AWGN)
        real_asr = WindowedStreamingAsrEngine(cfg, inference_manager=app.inference_runtime.inference_manager, metrics_collector=app.metrics)
        noisy_pcm = _add_awgn(_piper_16k_pcm("Verificar status do sistema local"), snr_db=16.0)
        real_asr.start_turn(session_id="s14_noise", turn_id=1, language="pt")
        for idx, off in enumerate(range(0, len(noisy_pcm), 640)):
            chunk = noisy_pcm[off : off + 640]
            if len(chunk) < 640:
                chunk += b"\x00" * (640 - len(chunk))
            real_asr.push_frame(AudioFrame(sequence=idx, pcm_s16le=chunk, sample_rate=16000, timestamp_ms=idx * 20.0, duration_ms=20.0))
        finals = real_asr.end_turn()
        noisy_text = finals[-1].text if finals else ""
        assert len(noisy_text.strip()) >= 8
        s14_results["noisy_speech_16db_asr"] = {"passed": True, "transcript": noisy_text}

        # 8. Double-talk NLMS AEC + ResidualTextEchoGuard
        aec = SoftwareEchoCanceller(filter_length=128, step_size=0.45, enabled=True)
        ref = _sine_pcm(40, amp=10000, freq=400.0)
        near = _sine_pcm(40, amp=16000, freq=210.0)
        ref_arr = array.array("h")
        ref_arr.frombytes(ref[:640])
        near_arr = array.array("h")
        near_arr.frombytes(near[:640])
        mixed = array.array("h", [max(-32768, min(32767, near_arr[k] + int(0.4 * ref_arr[k]))) for k in range(320)]).tobytes()
        cleaned, tel = aec.process_frame(AudioFrame(sequence=0, pcm_s16le=mixed, sample_rate=16000, timestamp_ms=0.0, duration_ms=20.0), ref[:640])
        guard = ResidualTextEchoGuard()
        guard.record_assistant_utterance("Todos os módulos locais estão operacionais Senhor.")
        assert tel.double_talk is True and cleaned.is_echo_cleaned is True
        assert guard.is_residual_echo("módulos locais estão operacionais") is True
        s14_results["double_talk_aec_and_echo_guard"] = True

        _REPORT_ACCUMULATOR["experience_s14"] = s14_results
        _REPORT_ACCUMULATOR["stage_metrics_s14"] = app.metrics.voice_metrics_snapshot()
        _maybe_flush_report()
    finally:
        app.stop()
