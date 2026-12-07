"""Tests for F05 incremental text chunker, Piper chunked TTS, continuous playback, and ordering."""

from __future__ import annotations

import io
import time

from backend.config.config_manager import ConfigManager
from backend.contracts.events import StandardEventType
from backend.contracts.voice import LlmStreamChunk, TtsSegmentRequest
from backend.core.event_bus import EventBus
from backend.speech.realtime import (
    ContinuousAudioPlayback,
    IncrementalTextChunker,
    IncrementalTtsPipeline,
    PiperIncrementalTtsEngine,
    SimulatedAudioPlayback,
    SimulatedIncrementalTtsEngine,
    VoiceCancellationToken,
    VoiceEventDispatcher,
)


def test_incremental_text_chunker_groups_tokens_linguistically() -> None:
    chunker = IncrementalTextChunker(min_chunk_chars=24, max_chunk_chars=90, for_piper=True)

    # Token-by-token input must NOT emit per token
    assert chunker.push("Olá ") == []
    assert chunker.push("Senhor. ") == []  # 12 chars < 24 -> buffers until meaningful segment
    emitted = chunker.push("O sistema local está saudável agora. Vamos continuar?")
    assert len(emitted) == 1
    assert emitted[0].startswith("Olá Senhor.")
    assert "saudável agora." in emitted[0]

    tail = chunker.flush()
    assert tail == "Vamos continuar?"


def test_first_audio_plays_before_llm_finishes_and_preserves_order() -> None:
    sim_tts = SimulatedIncrementalTtsEngine(chunks_per_segment=3, chunk_ms=20)
    sim_play = SimulatedAudioPlayback()
    pipeline = IncrementalTtsPipeline(sim_tts, sim_play, min_chunk_chars=18, max_chunk_chars=120)
    pipeline.start()
    try:
        first_played_before_llm_end = []
        tokens = [
            "Primeiro bloco completo para síntese imediata. ",
            "Segundo bloco após uma pausa curta no stream.",
        ]

        def _slow_llm_gen():
            for idx, tok in enumerate(tokens):
                if idx == 1:
                    time.sleep(0.12)
                    first_played_before_llm_end.append(len(sim_play.played_chunks) > 0)
                yield LlmStreamChunk(
                    request_id="req_f05",
                    provider="local",
                    model_name="qwen2.5:3b",
                    delta=tok,
                    accumulated_text=tok,
                    done=(idx == len(tokens) - 1),
                )

        submitted = pipeline.speak_llm_stream(
            _slow_llm_gen(),
            session_id="s_f05",
            turn_id=1,
            generation_id=1,
        )
        assert len(submitted) == 2
        assert first_played_before_llm_end == [True]
        assert pipeline.wait_idle(timeout=2.0) is True

        played = sim_play.played_chunks
        assert len(played) == 6
        pairs = [(c.sequence, c.chunk_index) for c in played]
        assert pairs == [(0, 0), (0, 1), (0, 2), (1, 0), (1, 1), (1, 2)]

        # AEC reference ring yields played audio frames
        ref = sim_play.get_reference_frame(320, sample_rate=16000)
        assert len(ref) == 640
    finally:
        pipeline.stop()


def test_tts_immediate_cancellation_and_failure_resilience() -> None:
    bus = EventBus()
    dispatcher = VoiceEventDispatcher(bus)
    errors_seen: list[str] = []
    bus.subscribe(StandardEventType.VOICE_ERROR.value, lambda ev: errors_seen.append(ev.payload["error"]))

    sim_tts = SimulatedIncrementalTtsEngine(chunks_per_segment=5, chunk_ms=20, delay_per_chunk_s=0.03, fail_on_text="FALHA")
    sim_play = SimulatedAudioPlayback()
    pipeline = IncrementalTtsPipeline(sim_tts, sim_play, dispatcher=dispatcher)
    pipeline.start()
    try:
        # 1. Error on segment 0 must not block segment 1
        tok_err = VoiceCancellationToken(turn_id=1, generation_id=0)
        assert pipeline.submit_segment(
            TtsSegmentRequest(turn_id=1, generation_id=0, sequence=0, text="Causar FALHA aqui."),
            cancel_token=tok_err,
        )
        assert pipeline.submit_segment(
            TtsSegmentRequest(turn_id=1, generation_id=0, sequence=1, text="Segmento saudável.", is_final_segment=True),
            cancel_token=tok_err,
        )
        assert pipeline.wait_idle(timeout=2.0) is True
        assert len(errors_seen) == 1
        assert any(c.sequence == 1 for c in sim_play.played_chunks)

        # 2. Immediate cancellation stops active synthesis and drops stale generation
        tok_cancel = VoiceCancellationToken(turn_id=2, generation_id=1)
        pipeline.cancel(new_generation_id=1)
        before_count = len(sim_play.played_chunks)
        pipeline.submit_segment(
            TtsSegmentRequest(turn_id=2, generation_id=1, sequence=0, text="Texto longo cancelado."),
            cancel_token=tok_cancel,
        )
        time.sleep(0.04)
        tok_cancel.cancel("barge_in")
        pipeline.cancel(new_generation_id=2)
        assert pipeline.wait_idle(timeout=1.0) is True
        after_count = len(sim_play.played_chunks)
        assert after_count - before_count < 5
    finally:
        pipeline.stop()


def test_real_piper_incremental_streaming_and_continuous_pipe_mock() -> None:
    cfg = ConfigManager(legacy_json_path=None)
    cfg.load()
    piper = PiperIncrementalTtsEngine(cfg, chunk_ms=40)

    req = TtsSegmentRequest(
        turn_id=1,
        generation_id=1,
        sequence=0,
        text="Diagnóstico concluído Senhor. Tudo operando normalmente.",
        voice="piper:pt_BR-cadu-medium",
        is_final_segment=True,
    )
    chunks = list(piper.synthesize_segment(req))
    assert len(chunks) >= 4
    assert chunks[0].sample_rate == 22050
    assert chunks[-1].is_last_chunk is True
    assert chunks[0].synthesis_ms > 0.0

    # Cooperative mid-synthesis cancellation stops yielding further chunks
    tok = VoiceCancellationToken(turn_id=2, generation_id=2)
    partial = []
    for ch in piper.synthesize_segment(req, cancel_token=tok):
        partial.append(ch)
        tok.cancel("stop")
    assert len(partial) == 1
    assert piper.unload_if_idle(0.0) is True

    # ContinuousAudioPlayback writes to persistent pipe and kills cleanly on flush
    written = bytearray()

    class _FakeStdin:
        def write(self, data: bytes) -> int:
            written.extend(data)
            return len(data)

        def flush(self) -> None:
            pass

        def close(self) -> None:
            pass

    class _FakePlayProc:
        def __init__(self) -> None:
            self.stdin = _FakeStdin()
            self.terminated = False

        def poll(self):
            return None

        def terminate(self) -> None:
            self.terminated = True

        def wait(self, timeout=None) -> int:
            del timeout
            return 0

        def kill(self) -> None:
            self.terminated = True

    play = ContinuousAudioPlayback(popen_factory=lambda *_a, **_kw: _FakePlayProc())
    play.start()
    try:
        play.cancel_and_flush(new_generation_id=1)
        assert play.enqueue_chunk(chunks[0]) is True
        time.sleep(0.05)
        assert len(written) == len(chunks[0].pcm_s16le)
        play.cancel_and_flush(new_generation_id=2)
        assert play.enqueue_chunk(chunks[0]) is False  # stale generation_id=1 rejected
    finally:
        play.stop()
