from __future__ import annotations

import pytest

from backend.contracts.voice import TtsAudioChunk, TtsEventType, TtsSegmentRequest
from backend.speech.realtime.tts_engine import RoutingIncrementalTtsEngine


def _req(voice: str) -> TtsSegmentRequest:
    return TtsSegmentRequest(segment_id="s", turn_id=1, generation_id=1, sequence=0, text="olá", voice=voice, rate="+0%")


def _chunk() -> TtsAudioChunk:
    return TtsAudioChunk(
        event_type=TtsEventType.AUDIO_CHUNK, segment_id="s", turn_id=1, generation_id=1, sequence=0,
        chunk_index=0, pcm_s16le=b"\x00\x00", sample_rate=16000, channels=1, duration_ms=1.0,
        synthesis_ms=0.0, is_last_chunk=True, is_final_segment=True,
    )


class _Fake:
    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail

    def synthesize_segment(self, request, *, cancel_token=None):
        self.calls.append(request.voice)
        if self.fail:
            raise RuntimeError("boom")
        yield _chunk()


def test_edge_voice_routes_to_edge():
    piper, edge = _Fake(), _Fake()
    eng = RoutingIncrementalTtsEngine(None, piper=piper, edge=edge)
    assert len(list(eng.synthesize_segment(_req("en-AU-WilliamMultilingualNeural")))) == 1
    assert edge.calls == ["en-AU-WilliamMultilingualNeural"] and not piper.calls


def test_piper_prefix_routes_to_piper_and_edge_failure_keeps_identity():
    piper, edge = _Fake(), _Fake(fail=True)
    eng = RoutingIncrementalTtsEngine(None, piper=piper, edge=edge)
    list(eng.synthesize_segment(_req("piper:pt_BR-cadu-medium")))
    assert piper.calls == ["piper:pt_BR-cadu-medium"] and not edge.calls
    with pytest.raises(RuntimeError, match="boom"):
        list(eng.synthesize_segment(_req("en-AU-WilliamMultilingualNeural")))
    assert piper.calls == ["piper:pt_BR-cadu-medium"]
