"""Tests for F09 realtime voice REST endpoints, SSE event stream, and frontend UI controls."""

from __future__ import annotations

import base64
import json
import os
import threading
import time
from pathlib import Path

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")

import django

django.setup()

import numpy as np
from django.test import Client

from backend.app import bootstrap as bootstrap_mod
from backend.app.bootstrap import create_application, reset_application
from backend.contracts.events import StandardEventType
from backend.contracts.voice import (
    AsrEvent,
    AsrEventType,
    AudioFrame,
    AudioDeviceInfo,
    StreamingMode,
    VoiceProfile,
    VoiceProviderCapabilities,
)
from backend.runtime.background import ResourceSnapshot
from backend.speech.realtime import (
    SimulatedAudioCapture,
    SimulatedAudioPlayback,
    SimulatedIncrementalTtsEngine,
    VoiceRuntimeManager,
)

ROOT = Path(__file__).resolve().parents[2]


class _StubStreamingAsr:
    def capabilities(self) -> VoiceProviderCapabilities:
        return VoiceProviderCapabilities(
            provider_name="stub_asr",
            streaming_mode=StreamingMode.WINDOWED_INCREMENTAL,
            supports_partial=True,
            supports_cancel=True,
            languages=["pt", "en"],
        )

    def start_turn(self, *, session_id: str, turn_id: int, language: str = "auto", cancel_token=None) -> None:
        self._session_id = session_id
        self._turn_id = turn_id
        self._language = language
        self._frames = 0

    def push_frame(self, frame) -> list[AsrEvent]:
        self._frames += 1
        if self._frames == 1:
            return [
                AsrEvent(
                    event_type=AsrEventType.PARTIAL,
                    session_id=self._session_id,
                    turn_id=self._turn_id,
                    text="olá",
                    language="pt",
                    is_final=False,
                )
            ]
        return []

    def end_turn(self, *, reason: str = "speech_ended") -> list[AsrEvent]:
        return [
            AsrEvent(
                event_type=AsrEventType.FINAL,
                session_id=self._session_id,
                turn_id=self._turn_id,
                text="olá sistema",
                language="pt",
                is_final=True,
            )
        ]

    def cancel(self, reason: str = "cancelled") -> None:
        return None

    def unload(self) -> bool:
        return True


def _make_speech_b64(amplitude: int = 8000, samples: int = 320) -> str:
    t = np.arange(samples, dtype=np.float32) / 16000.0
    pcm = (amplitude * np.sin(2.0 * np.pi * 220.0 * t)).astype(np.int16).tobytes()
    return base64.b64encode(pcm).decode("ascii")


def _install_test_app(tmp_path: Path):
    reset_application()
    app = create_application(
        db_path=tmp_path / "f09_test.db",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        auto_start=True,
        recover_on_start=False,
        resource_probe=lambda: ResourceSnapshot(
            cpu_percent=12.0,
            ram_percent=35.0,
            disk_free_gb=100.0,
            vram_used_mb=200.0,
            gpu_busy=False,
        ),
    )
    app.context.config_manager.update({"voice": {"profile": "local"}})
    vr = VoiceRuntimeManager(
        app.context.config_manager,
        app.conversational_runtime,
        app.inference_runtime,
        event_bus=app.context.event_bus,
        metrics_collector=app.metrics,
        logger=app.context.logger,
        asr_factory=_StubStreamingAsr,
        tts_factory=SimulatedIncrementalTtsEngine,
        capture_factory=SimulatedAudioCapture,
        playback_factory=SimulatedAudioPlayback,
    )
    vr.list_devices = lambda: [
        AudioDeviceInfo(device_id="default", name="Mic Simulado", direction="input", is_default=True),
        AudioDeviceInfo(device_id="spk0", name="Speaker Simulado", direction="output", is_default=True),
    ]
    app.voice_runtime = vr
    app.model_lifecycle._voice_runtime = vr  # type: ignore[attr-defined]
    with bootstrap_mod._APP_LOCK:
        bootstrap_mod._APP_SINGLETON = app
    return app


def test_voice_realtime_endpoints_lifecycle_and_frame(tmp_path: Path) -> None:
    app = _install_test_app(tmp_path)
    try:
        client = Client()

        # 1. Status & devices before session starts
        r_status = client.get("/api/voice/realtime/status")
        assert r_status.status_code == 200
        d_status = r_status.json()
        assert d_status["ok"] is True
        assert d_status["status"]["active"] is False
        assert len(d_status["metrics"]) >= 15
        assert d_status["metrics"]["turn_timeline"]["playback_marker"] == "pcm_write_not_audible"
        for key in ("capture_ms", "vad_ms", "asr_partial_ms", "asr_final_ms", "llm_ttft_ms", "tts_first_audio_ms", "barge_in_ms"):
            assert key in d_status["metrics"]

        r_dev = client.get("/api/voice/realtime/devices")
        assert r_dev.status_code == 200
        assert len(r_dev.json()["devices"]) == 2

        # 2. Start continuous simulated session
        r_start = client.post(
            "/api/voice/realtime/session/start",
            data=json.dumps({"simulate": True, "language": "pt", "profile": "local"}),
            content_type="application/json",
        )
        assert r_start.status_code == 200
        assert r_start.json()["status"]["active"] is True
        assert r_start.json()["status"]["state"] == "listening"

        # 3. Feed valid frame and invalid base64 frame
        r_bad = client.post(
            "/api/voice/realtime/frame",
            data=json.dumps({"pcm_base64": "!!!not-base64!!!"}),
            content_type="application/json",
        )
        assert r_bad.status_code == 400

        r_frame = client.post(
            "/api/voice/realtime/frame",
            data=json.dumps(
                {
                    "sequence": 0,
                    "pcm_base64": _make_speech_b64(),
                    "sample_rate": 16000,
                    "channels": 1,
                    "timestamp_ms": 20.0,
                    "duration_ms": 20.0,
                }
            ),
            content_type="application/json",
        )
        assert r_frame.status_code == 200
        assert r_frame.json()["ok"] is True

        # 4. Pause, resume, interrupt, stop
        assert client.post("/api/voice/realtime/session/pause", data="{}", content_type="application/json").json()["status"]["paused"] is True
        assert client.post("/api/voice/realtime/session/resume", data="{}", content_type="application/json").json()["status"]["paused"] is False
        assert client.post(
            "/api/voice/realtime/session/interrupt",
            data=json.dumps({"reason": "ui_test"}),
            content_type="application/json",
        ).json()["status"]["state"] == "listening"
        assert client.post("/api/voice/realtime/session/stop", data="{}", content_type="application/json").json()["status"]["active"] is False

        # 5. Profile GET + invalid POST returns 400 cleanly
        assert client.get("/api/voice/realtime/profile").json()["profile"]["active_profile"] == "local"
        r_invalid_prof = client.post(
            "/api/voice/realtime/profile",
            data=json.dumps({"profile": "cloud_magic"}),
            content_type="application/json",
        )
        assert r_invalid_prof.status_code == 400
    finally:
        if app.voice_runtime.is_session_active():
            app.voice_runtime.stop_session()
        reset_application()


def test_realtime_turn_timeline_reaches_playback_proxy(tmp_path: Path, monkeypatch) -> None:
    original_end = _StubStreamingAsr.end_turn

    def _confirmed_end(self, *, reason: str = "speech_ended"):
        return [ev.model_copy(update={"requires_confirmation": True}) for ev in original_end(self, reason=reason)]

    monkeypatch.setattr(_StubStreamingAsr, "end_turn", _confirmed_end)
    app = _install_test_app(tmp_path)
    try:
        app.context.config_manager.update({"voice": {"realtime": {"end_of_turn_silence_ms": 200,
                                                                     "short_pause_tolerance_ms": 100}}})
        vr = app.voice_runtime
        vr.start_session(simulate=True)
        pcm = base64.b64decode(_make_speech_b64())
        silence = bytes(len(pcm))
        for idx in range(12):
            vr.feed_frame(AudioFrame(sequence=idx, pcm_s16le=pcm, timestamp_ms=idx * 20,
                                     duration_ms=20))
        for idx in range(12, 24):
            vr.feed_frame(AudioFrame(sequence=idx, pcm_s16le=silence, timestamp_ms=idx * 20,
                                     duration_ms=20))
        assert vr._session is not None
        assert vr._session.wait_turn_complete(timeout=3.0)
        deadline = time.monotonic() + 2.0
        while vr.metrics_snapshot()["turn_timeline"]["summary"]["speech_to_playback_write_ms"]["count"] == 0 and time.monotonic() < deadline:
            time.sleep(0.01)
        timeline = vr.metrics_snapshot()["turn_timeline"]
        assert timeline["summary"]["speech_to_playback_write_ms"]["count"] == 1, timeline
        row = timeline["turns"][0]
        assert row["outcome"] == "completed"
        assert row["intervals_ms"]["endpoint_ms"] >= 0
        assert row["stage_offsets_ms"]["playback_first_write"] >= row["stage_offsets_ms"]["tts_first_pcm_ready"]
    finally:
        if app.voice_runtime.is_session_active():
            app.voice_runtime.stop_session()
        reset_application()


def test_voice_realtime_sse_snapshot_and_live_event(tmp_path: Path) -> None:
    app = _install_test_app(tmp_path)
    try:
        client = Client()

        # Snapshot mode (?once=1)
        r_once = client.get("/api/voice/realtime/events?once=1")
        assert r_once.status_code == 200
        assert "text/event-stream" in r_once["Content-Type"]
        body_once = b"".join(r_once.streaming_content).decode("utf-8")
        assert "voice.snapshot" in body_once
        assert app.voice_runtime.dispatcher.subscriber_count() == 0

        # Live published event (?max_events=1&heartbeat_s=0.4)
        def _publish_later() -> None:
            time.sleep(0.05)
            app.voice_runtime.dispatcher.publish(
                StandardEventType.VOICE_ASR_PARTIAL,
                session_id="sse_test",
                payload={"turn_id": 1, "text": "olá parcial"},
            )

        t = threading.Thread(target=_publish_later, daemon=True)
        t.start()
        r_live = client.get("/api/voice/realtime/events?max_events=1&heartbeat_s=0.5")
        chunks = b"".join(r_live.streaming_content).decode("utf-8")
        t.join(timeout=1.0)
        assert "voice.asr_partial" in chunks
        assert "olá parcial" in chunks
        assert app.voice_runtime.dispatcher.subscriber_count() == 0
    finally:
        reset_application()


def test_frontend_contains_realtime_voice_hud_and_sse_wiring() -> None:
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    js = (ROOT / "frontend" / "js" / "realtime-voice.js").read_text(encoding="utf-8")
    css = (ROOT / "frontend" / "css" / "shell.css").read_text(encoding="utf-8")

    for dom_id in (
        'id="rt-voice-hud"',
        'id="rt-voice-state-pill"',
        'id="rt-voice-mic-badge"',
        'id="rt-voice-profile-btn"',
        'id="rt-voice-fallback-badge"',
        'id="rt-voice-start-btn"',
        'id="rt-voice-pause-btn"',
        'id="rt-voice-interrupt-btn"',
        'id="rt-voice-caption-bar"',
        'id="voice-profile-select"',
        'id="voice-language-select"',
        'id="voice-input-device"',
        'id="voice-output-device"',
    ):
        assert dom_id in html, f"Missing {dom_id} in frontend/index.html"

    for js_token in (
        "/api/voice/realtime/status",
        "/api/voice/realtime/devices",
        "/api/voice/realtime/events",
        "/api/voice/realtime/session/start",
        "/api/voice/realtime/session/interrupt",
        "/api/voice/realtime/profile",
        "voice.asr_partial",
        "voice.asr_final",
        "voice.state_changed",
        "voice.provider_fallback",
        'd.direction === "input"',
        'd.direction === "output"',
    ):
        assert js_token in js, f"Missing {js_token} in frontend/js/realtime-voice.js"

    assert ".rt-voice-hud" in css
    assert ".rt-voice-state-pill" in css
