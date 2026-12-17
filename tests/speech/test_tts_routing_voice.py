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


def test_incremental_text_chunker_emits_shorter_first_segment():
    from backend.speech.realtime.text_chunker import IncrementalTextChunker

    chunker = IncrementalTextChunker(min_chunk_chars=28, max_chunk_chars=180, for_piper=False, first_chunk_min_chars=14)
    first = chunker.push("Tudo pronto, Senhor. ")
    assert first == ["Tudo pronto Senhor."]
    # Subsequent segments require full min_chunk_chars=28
    assert chunker.push("Ok. ") == []
    assert chunker.flush() == "Ok."


def test_edge_routing_streams_mp3_to_pcm_incrementally(monkeypatch):
    import subprocess
    from backend import voice_manager as vm_mod
    from backend.voice_manager.config import ActiveVoiceConfig

    class _FakeEdgeManager:
        def __init__(self):
            self.stream_calls = 0
            self.synth_calls = 0

        def stream(self, text, *, snapshot=None):
            del text, snapshot
            self.stream_calls += 1
            yield b"mp3-part-1"
            yield b"mp3-part-2"

        def synthesize(self, text, *, snapshot=None):
            self.synth_calls += 1
            raise AssertionError("synthesize() should not be called for Edge streaming")

        def cancel(self, execution_id):
            return True

    class _FakeCfgMgr:
        def snapshot(self, execution_id):
            cfg = ActiveVoiceConfig(
                provider_id="edge",
                voice_id="en-AU-WilliamMultilingualNeural",
                language="en",
                locale="en-AU",
                speech_rate=1.02,
                pitch=0.0,
                volume=1.0,
                stability_enabled=True,
                audio_profile="default",
                provider_parameters={},
            )
            from backend.voice_manager.config import VoiceConfigSnapshot
            return VoiceConfigSnapshot(execution_id, 1, cfg.model_dump_json())

    pcm_piece = b"\x01\x02" * 960  # 1920 bytes = 40ms @ 24kHz s16le

    class _FakeStdout:
        def __init__(self):
            self._reads = [pcm_piece, pcm_piece, b""]

        def read(self, n):
            del n
            return self._reads.pop(0) if self._reads else b""

        def close(self):
            pass

    class _FakeStdin:
        def write(self, data):
            return len(data)

        def flush(self):
            pass

        def close(self):
            pass

    class _FakeStderr:
        def read(self):
            return b""

        def close(self):
            pass

    class _FakeProc:
        def __init__(self, *a, **kw):
            del a, kw
            self.stdin = _FakeStdin()
            self.stdout = _FakeStdout()
            self.stderr = _FakeStderr()
            self.returncode = 0

        def wait(self, timeout=None):
            del timeout
            return 0

        def poll(self):
            return 0

    fake_mgr = _FakeEdgeManager()
    monkeypatch.setattr(vm_mod, "get_voice_manager", lambda: fake_mgr)
    monkeypatch.setattr(vm_mod, "get_voice_configuration_manager", lambda: _FakeCfgMgr())
    monkeypatch.setattr(subprocess, "Popen", _FakeProc)

    eng = RoutingIncrementalTtsEngine(None)
    req = TtsSegmentRequest(
        segment_id="s_edge",
        turn_id=1,
        generation_id=1,
        sequence=0,
        text="Olá Senhor.",
        voice="en-AU-WilliamMultilingualNeural",
        rate="+2%",
        is_final_segment=True,
    )
    chunks = list(eng.synthesize_segment(req))
    assert fake_mgr.stream_calls == 1
    assert fake_mgr.synth_calls == 0
    assert len(chunks) == 2
    assert chunks[0].is_last_chunk is False
    assert chunks[1].is_last_chunk is True
    assert chunks[0].sample_rate == 24000
