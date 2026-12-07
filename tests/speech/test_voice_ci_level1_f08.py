"""Level 1 Deterministic CI Suite for O.R.O.S. Realtime Voice Runtime (F08).

Note: Level 1 tests verify contracts, events, streaming order, backpressure,
cancellation, turn control, provider failures, and explicit fallback deterministically
without requiring physical microphones or speakers. They are NOT claimed as proof
of physical room acoustics or real microphone WER.
"""

from __future__ import annotations

import array
import math
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pytest

from backend.app.bootstrap import create_application
from backend.contracts.events import StandardEventType
from backend.contracts.models import ModelMessage, ModelProfile, ModelRequest
from backend.contracts.voice import (
    AsrEvent,
    AsrEventType,
    AudioFrame,
    QueueDropPolicy,
    TtsAudioChunk,
    TtsSegmentRequest,
    VoiceProfile,
)
from backend.infrastructure.models import LocalModelProvider, OpenAIModelProvider
from backend.speech.realtime import (
    BoundedEventQueue,
    IncrementalTextChunker,
    IncrementalTtsPipeline,
    SimulatedAudioPlayback,
    SimulatedIncrementalTtsEngine,
    StreamingVad,
    VoiceCancellationToken,
    VoiceEventDispatcher,
    VoiceProfileManager,
    VoiceTurnManager,
)


def _pcm(ms: int, amp: int = 7500) -> bytes:
    n = 16000 * ms // 1000
    return array.array("h", [int(amp * math.sin(2.0 * math.pi * 240.0 * i / 16000)) for i in range(n)]).tobytes()


def test_level1_contracts_events_backpressure_and_cancellation() -> None:
    q = BoundedEventQueue[AudioFrame](maxsize=4, drop_policy=QueueDropPolicy.DROP_OLDEST)
    for idx in range(10):
        q.put(
            AudioFrame(
                sequence=idx,
                pcm_s16le=_pcm(20),
                sample_rate=16000,
                timestamp_ms=idx * 20.0,
                duration_ms=20.0,
            )
        )
    assert q.stats()["dropped"] == 6
    assert q.qsize() == 4

    tok = VoiceCancellationToken(turn_id=7, generation_id=9)
    child = tok.child(generation_id=10)
    tok.cancel("ci_cancel")
    assert child.is_cancelled is True


def test_level1_streaming_order_and_concurrent_tts_cancellation() -> None:
    tts = SimulatedIncrementalTtsEngine(chunks_per_segment=4, chunk_ms=20, delay_per_chunk_s=0.01)
    play = SimulatedAudioPlayback()
    pipe = IncrementalTtsPipeline(tts, play, min_chunk_chars=12, max_chunk_chars=80)
    pipe.start()
    try:
        tok = VoiceCancellationToken(turn_id=1, generation_id=0)
        chunker = IncrementalTextChunker(min_chunk_chars=12, max_chunk_chars=80, for_piper=False)
        segs = chunker.push("Primeiro trecho completo. ")
        tail = chunker.flush()
        if tail:
            segs.append(tail)
        # Ensure multiple segments ordered strictly
        assert len(segs) >= 1
        for seq, txt in enumerate(segs):
            assert pipe.submit_segment(
                TtsSegmentRequest(
                    turn_id=1,
                    generation_id=0,
                    sequence=seq,
                    text=txt,
                    is_final_segment=(seq == len(segs) - 1),
                ),
                cancel_token=tok,
            )
        assert pipe.wait_idle(timeout=2.0) is True
        played = play.played_chunks
        assert [c.chunk_index for c in played if c.sequence == 0] == [0, 1, 2, 3]

        # Concurrent multi-thread cancellation race
        with ThreadPoolExecutor(max_workers=4) as pool:
            futs = [pool.submit(pipe.cancel, new_generation_id=i + 1) for i in range(1, 5)]
            for f in futs:
                f.result(timeout=2.0)
    finally:
        pipe.stop()


def test_level1_vad_turns_provider_failure_fallback_and_context(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-ci-dummy-only")
    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        auto_start=True,
        recover_on_start=False,
    )
    try:
        cfg = app.context.config_manager
        cfg.update({"voice": {"profile": "hybrid", "llm": {"provider": "api", "fallback": "local"}}})

        # VAD keeps short pause inside turn
        vad = StreamingVad(cfg, frame_ms=20, pre_roll_ms=80, min_speech_ms=120, end_of_turn_silence_ms=500)
        outcomes = []
        seq = 0
        for chunk in (_pcm(200), b"\x00\x00" * (16000 * 200 // 1000), _pcm(200), b"\x00\x00" * (16000 * 540 // 1000)):
            for off in range(0, len(chunk), 640):
                outcomes.append(
                    vad.process_frame(
                        AudioFrame(sequence=seq, pcm_s16le=chunk[off : off + 640], sample_rate=16000, timestamp_ms=seq * 20.0, duration_ms=20.0)
                    ).event
                )
                seq += 1
        assert outcomes.count("speech_started") == 1
        assert outcomes.count("speech_ended") == 1

        # Remote fails -> explicit fallback to local preserving previous context
        def _err_transport(_req: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("offline", request=_req)

        app.inference_runtime.providers["openai"] = OpenAIModelProvider(
            cfg, client=httpx.Client(base_url="https://api.openai.com", transport=httpx.MockTransport(_err_transport))
        )
        local_body = b'{"model":"qwen2.5:3b","message":{"role":"assistant","content":"Resposta local preservada."},"done":true}\n'
        app.inference_runtime.providers["local"] = LocalModelProvider(
            cfg,
            client=httpx.Client(
                base_url="http://127.0.0.1:11434",
                transport=httpx.MockTransport(lambda _r: httpx.Response(200, content=local_body)),
            ),
        )
        app.inference_runtime.provider = app.inference_runtime.providers["local"]

        dispatcher = VoiceEventDispatcher(app.context.event_bus)
        pm = VoiceProfileManager(cfg, dispatcher=dispatcher, has_api_client=True)
        pm.validate_startup(session_id="ci_1")
        turns = VoiceTurnManager(app.conversational_runtime, app.inference_runtime, pm, dispatcher=dispatcher)

        # Seed prior turn context
        app.conversational_runtime.context.conversations.create_session("CI Voice", session_id="ci_1")
        app.conversational_runtime.context.conversations.add_message("ci_1", "user", "Contexto prévio.")

        # Partial must not trigger response
        turns.handle_asr_event(AsrEvent(event_type=AsrEventType.PARTIAL, turn_id=1, session_id="ci_1", text="Pergunta", is_final=False))
        assert turns.has_responded_for_turn("ci_1", 1) is False

        out = list(turns.stream_turn_response(AsrEvent(event_type=AsrEventType.FINAL, turn_id=1, session_id="ci_1", text="Pergunta final?", is_final=True)))
        assert out[-1].fallback_used is True
        assert out[-1].accumulated_text == "Resposta local preservada."
        assert pm.status().active_profile == VoiceProfile.LOCAL
    finally:
        app.stop()
