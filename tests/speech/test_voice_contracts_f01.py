"""Unit, cancellation, backpressure, profile, and concurrency tests for F01 voice contracts."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from backend.config.config_manager import ConfigError, ConfigManager
from backend.contracts import (
    AsrEvent,
    AsrEventType,
    AsrSegment,
    AudioFrame,
    LlmStreamChunk,
    QueueDropPolicy,
    StandardEventType,
    StreamingMode,
    TtsAudioChunk,
    TtsSegmentRequest,
    VoiceProfile,
    VoiceSessionState,
)
from backend.core.event_bus import EventBus
from backend.speech.realtime import (
    BoundedEventQueue,
    VoiceCancellationToken,
    VoiceEventDispatcher,
    VoiceProfileError,
    VoiceProfileManager,
)


def test_voice_contracts_and_partial_vs_final_distinction() -> None:
    frame = AudioFrame(
        sequence=1,
        pcm_s16le=b"\x00\x01" * 320,
        sample_rate=16000,
        channels=1,
        timestamp_ms=20.0,
        duration_ms=20.0,
    )
    assert len(frame.pcm_s16le) == 640

    partial = AsrEvent(
        event_type=AsrEventType.PARTIAL,
        turn_id=3,
        session_id="vsess_1",
        text="OROS abra",
        is_final=False,
        language="pt",
        confidence=0.72,
        segments=[AsrSegment(start_s=0.0, end_s=0.6, text="OROS abra", is_final=False)],
    )
    final = AsrEvent(
        event_type=AsrEventType.FINAL,
        turn_id=3,
        session_id="vsess_1",
        text="OROS, abra o terminal.",
        is_final=True,
        language="pt",
        confidence=0.92,
        segments=[AsrSegment(start_s=0.0, end_s=1.4, text="OROS, abra o terminal.", is_final=True)],
    )
    assert partial.is_final is False
    assert final.is_final is True
    assert partial.event_type != final.event_type

    # Streaming LLM chunks MUST preserve leading/trailing whitespace tokens
    chunk = LlmStreamChunk(
        request_id="req_1",
        provider="local",
        model_name="qwen2.5:3b",
        delta=" mundo",
        accumulated_text="Olá mundo",
    )
    assert chunk.delta == " mundo"

    seg_req = TtsSegmentRequest(
        turn_id=3, generation_id=2, sequence=0, text="Olá Senhor."
    )
    tts_chunk = TtsAudioChunk(
        segment_id=seg_req.segment_id,
        turn_id=3,
        generation_id=2,
        sequence=0,
        chunk_index=0,
        pcm_s16le=b"\x01\x00" * 512,
        duration_ms=23.2,
    )
    assert tts_chunk.generation_id == 2
    assert StreamingMode.WINDOWED_INCREMENTAL.value == "windowed_incremental"
    assert VoiceSessionState.INTERRUPTED.value == "interrupted"


def test_voice_config_validation_rejects_secrets_and_invalid_profiles() -> None:
    cfg = ConfigManager(legacy_json_path=None)
    loaded = cfg.load()
    assert loaded.voice.profile == "local"
    assert loaded.voice.asr.provider == "local"
    assert loaded.voice.tts.provider == "local"
    assert loaded.voice.realtime.allow_silent_profile_switch is False

    # Reject literal API key anywhere in voice config
    with pytest.raises(ConfigError):
        cfg.update({"voice": {"llm": {"api_key_env": "sk-secret1234567890"}}})
    with pytest.raises(ConfigError):
        cfg.update({"voice": {"llm": {"api_model": "sk-proj-secret1234567890"}}})

    # Reject inconsistent profile <-> llm.provider
    with pytest.raises(ConfigError):
        cfg.update({"voice": {"profile": "local", "llm": {"provider": "api"}}})
    with pytest.raises(ConfigError):
        cfg.update({"voice": {"profile": "hybrid", "llm": {"provider": "local"}}})

    # Reject short_pause_tolerance_ms >= end_of_turn_silence_ms
    with pytest.raises(ConfigError):
        cfg.update(
            {"voice": {"realtime": {"short_pause_tolerance_ms": 800, "end_of_turn_silence_ms": 650}}}
        )

    # Valid hybrid update works
    hybrid = cfg.update({"voice": {"profile": "hybrid", "llm": {"provider": "api"}}})
    assert hybrid.voice.profile == "hybrid"
    assert hybrid.voice.llm.provider == "api"


def test_cancellation_token_hierarchy_and_callbacks() -> None:
    root = VoiceCancellationToken(turn_id=1, generation_id=1)
    child = root.child(generation_id=2)
    fired: list[str] = []

    root.register_callback(lambda: fired.append("root"))
    child.register_callback(lambda: fired.append("child"))

    assert root.cancel("barge_in") is True
    assert root.cancel("duplicate") is False
    assert root.is_cancelled is True
    assert child.is_cancelled is True
    assert root.reason == "barge_in"
    assert set(fired) == {"root", "child"}

    # Callback registered after cancellation fires immediately
    late_child = root.child()
    assert late_child.is_cancelled is True
    late_child.register_callback(lambda: fired.append("late"))
    assert "late" in fired


def test_bounded_queue_backpressure_and_concurrency() -> None:
    q_oldest = BoundedEventQueue[int](maxsize=3, drop_policy=QueueDropPolicy.DROP_OLDEST)
    for i in range(5):
        assert q_oldest.put(i) is True
    assert [q_oldest.get(timeout=0.01) for _ in range(3)] == [2, 3, 4]
    assert q_oldest.stats()["dropped"] == 2

    q_newest = BoundedEventQueue[int](maxsize=2, drop_policy=QueueDropPolicy.DROP_NEWEST)
    assert q_newest.put(10) is True
    assert q_newest.put(20) is True
    assert q_newest.put(30) is False
    assert q_newest.stats()["dropped"] == 1
    assert q_newest.clear() == 2

    # Concurrent multi-producer / consumer stress test
    q_conc = BoundedEventQueue[int](maxsize=32, drop_policy=QueueDropPolicy.DROP_OLDEST)
    consumed: list[int] = []
    stop = threading.Event()

    def _consumer() -> None:
        while not stop.is_set() or q_conc.qsize() > 0:
            item = q_conc.get(timeout=0.02)
            if item is not None:
                consumed.append(item)

    consumer_t = threading.Thread(target=_consumer, daemon=True)
    consumer_t.start()
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda n: q_conc.put(n), range(400)))
    stop.set()
    consumer_t.join(timeout=2.0)
    stats = q_conc.stats()
    assert len(consumed) + int(stats["dropped"]) == 400


def test_profile_manager_startup_explicit_fallback_and_dispatcher(monkeypatch) -> None:
    cfg = ConfigManager(legacy_json_path=None)
    cfg.load()
    bus = EventBus()
    dispatcher = VoiceEventDispatcher(event_bus=bus, subscriber_queue_size=4)

    events_seen: list[str] = []
    bus.subscribe("voice.*", lambda ev: events_seen.append(ev.event_type))
    sub_id, sub_q = dispatcher.subscribe()

    # 1. Local startup succeeds without API key
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    pm = VoiceProfileManager(cfg, dispatcher=dispatcher)
    st_local = pm.validate_startup(session_id="s1")
    assert st_local.active_profile == VoiceProfile.LOCAL
    assert st_local.fallback_active is False

    # 2. Hybrid without API key & fallback=local explicitly transitions (never silent)
    cfg.update({"voice": {"profile": "hybrid", "llm": {"provider": "api", "fallback": "local"}}})
    st_fb = pm.validate_startup(session_id="s1")
    assert st_fb.configured_profile == VoiceProfile.HYBRID
    assert st_fb.active_profile == VoiceProfile.LOCAL
    assert st_fb.fallback_active is True
    assert StandardEventType.VOICE_PROVIDER_FALLBACK.value in events_seen
    assert StandardEventType.VOICE_PROFILE_CHANGED.value in events_seen

    # 3. Hybrid without API key & fallback=none raises VoiceProfileError
    cfg.update({"voice": {"profile": "hybrid", "llm": {"provider": "api", "fallback": "none"}}})
    with pytest.raises(VoiceProfileError):
        pm.validate_startup(session_id="s1")

    # 4. With API key, hybrid stays active and can switch explicitly
    monkeypatch.setenv("OPENAI_API_KEY", "dummy-env-key-for-test-only")
    cfg.update({"voice": {"profile": "hybrid", "llm": {"provider": "api", "fallback": "local"}}})
    st_hyb = pm.validate_startup(session_id="s1")
    assert st_hyb.active_profile == VoiceProfile.HYBRID
    assert st_hyb.api_key_configured is True

    st_manual = pm.switch_profile(VoiceProfile.LOCAL, session_id="s1", reason="user_toggle")
    assert st_manual.active_profile == VoiceProfile.LOCAL
    assert pm.profile_switches >= 2

    # 5. Ephemeral events are marked non-persistent while subscriber queue receives bounded wire messages
    partial_ev = dispatcher.publish(
        StandardEventType.VOICE_ASR_PARTIAL,
        session_id="s1",
        payload={"text": "olá"},
    )
    assert partial_ev.persistent is False
    assert sub_q.qsize() > 0
    assert dispatcher.unsubscribe(sub_id) is True
