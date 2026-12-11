"""Behavioral checks for per-turn voice timing and cancellation isolation."""

from backend.speech.realtime.turn_timeline import VoiceTurnTimeline


def test_timeline_correlates_stages_and_excludes_cancelled_turns() -> None:
    ticks = iter(range(0, 30_000_000, 1_000_000))
    timeline = VoiceTurnTimeline(clock_ns=lambda: next(ticks))

    timeline.mark("session-a", 1, 1, "speech_started")
    timeline.mark("session-a", 1, 1, "speech_last_frame")
    timeline.replace_mark("session-a", 1, 1, "speech_last_frame")
    timeline.mark("session-a", 1, 1, "vad_endpoint")
    timeline.mark("session-a", 1, 1, "asr_final")
    timeline.mark("session-a", 1, 2, "llm_stream_start")
    timeline.mark("session-a", 1, 2, "llm_first_text")
    timeline.mark("session-a", 1, 2, "tts_first_segment_submitted")
    timeline.mark("session-a", 1, 2, "tts_first_pcm_ready")
    timeline.mark("session-a", 1, 2, "playback_first_write")
    timeline.finish("session-a", 1, 2, "completed")

    timeline.mark("session-a", 2, 3, "speech_started")
    timeline.mark("session-a", 2, 3, "speech_last_frame")
    timeline.finish("session-a", 2, 4, "cancelled")
    timeline.mark("session-a", 2, 3, "playback_first_write")

    snap = timeline.snapshot()
    assert snap["playback_marker"] == "pcm_write_not_audible"
    assert snap["turns"][0]["intervals_ms"]["endpoint_ms"] == 1.0
    assert snap["turns"][0]["intervals_ms"]["speech_to_playback_write_ms"] == 7.0
    assert snap["turns"][1]["outcome"] == "cancelled"
    assert "playback_first_write" not in snap["turns"][1]["stage_offsets_ms"]
    assert snap["summary"]["speech_to_playback_write_ms"] == {"count": 1, "p50": 7.0, "p95": 7.0}
