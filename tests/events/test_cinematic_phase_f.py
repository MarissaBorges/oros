"""Focused tests for OROS Events Cinematic Phase F (Music & Cortex) and F5 residuals."""

from __future__ import annotations

import json
import math
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import numpy as np
import pytest

from backend.app.bootstrap import create_application
from backend.contracts.tasks import Task, TaskState
from backend.events.project_intelligence import compose_motivation
from backend.integrations.music_mpris import (
    MprisMediaBridge,
    MusicStreamSession,
    compute_spectrum_frame,
    register_music_controls,
)
from backend.observability.cortex_projection import (
    CortexProjectionService,
    classify_region,
    normalize_operational_state,
)


def _proc(stdout: str = "", returncode: int = 0):
    return SimpleNamespace(stdout=stdout, returncode=returncode)


def test_music_mpris_none_multiple_incomplete_and_disconnect():
    # No players available
    bridge_empty = MprisMediaBridge(runner=lambda cmd: _proc("", 1))
    assert bridge_empty.snapshot()["state"] == "empty"

    # Multiple players: deterministic selection prefers Playing over Paused, or explicit selection
    def multi_runner(cmd):
        if cmd == ["playerctl", "-l"]:
            return _proc("vlc\nspotify\n")
        if cmd == ["playerctl", "-p", "vlc", "status"]:
            return _proc("Paused\n")
        if cmd == ["playerctl", "-p", "spotify", "status"]:
            return _proc("Playing\n")
        if cmd[:3] == ["playerctl", "-p", "spotify"] and "metadata" in cmd:
            return _proc("trk1\tSong A\tArtist A\t\t\t\t12000000\tPlaying\n")
        if cmd[:3] == ["playerctl", "-p", "vlc"] and "metadata" in cmd:
            return _proc("trk2\tSong B\t\t\t\t\t\tPaused\n")
        return _proc("", 1)

    bridge = MprisMediaBridge(runner=multi_runner)
    snap = bridge.snapshot()
    assert snap["available"] is True
    assert snap["selected_player"] == "spotify"
    assert snap["track"]["title"] == "Song A" and snap["track"]["album"] is None

    # Explicit selection overrides Playing preference
    snap_vlc = bridge.snapshot(selected_player="vlc")
    assert snap_vlc["selected_player"] == "vlc" and snap_vlc["track"]["playback_status"] == "Paused"

    # Disconnected player during metadata fetch -> unavailable
    bridge_dc = MprisMediaBridge(runner=lambda cmd: _proc("spotify\n", 0) if cmd == ["playerctl", "-l"] else _proc("", 1))
    assert bridge_dc.snapshot()["state"] == "unavailable"


def test_music_controls_capabilities_and_gateway(tmp_path):
    app = create_application(db_path=tmp_path / "music_ctrl.sqlite", log_dir=tmp_path / "logs", legacy_json_path=None, auto_start=True, recover_on_start=False)
    try:
        gateway = app.execution_gateway
        calls = []
        def runner(cmd):
            calls.append(cmd)
            if "get-property" in cmd:
                return _proc("b true\nb true\nb false\nb true\nb false\n")
            return _proc("ok\n", 0)

        bridge = MprisMediaBridge(runner=runner)
        gateway._actions.pop("music_control", None)
        register_music_controls(gateway, bridge)

        res_ok = gateway.execute("music_control", {"player_id": "spotify", "action": "pause", "payload": "{}"}, task_id="t1")
        assert res_ok.status == "completed"

        # Unsupported next -> PermissionError caught by gateway as failed
        res_denied = gateway.execute("music_control", {"player_id": "spotify", "action": "next", "payload": "{}"}, task_id="t2")
        assert res_denied.status == "failed"
    finally:
        app.stop()


def test_music_fft_6_bands_silence_clipping_and_stream_lifecycle():
    sr = 48000
    t = np.arange(4096, dtype=np.float32) / sr
    # 1000 Hz sine falls in mid band (500-2000 Hz)
    sine = 0.5 * np.sin(2.0 * math.pi * 1000.0 * t)
    frame = compute_spectrum_frame(sine, sample_rate=sr, fft_size=4096)
    assert set(frame["bands"]) == {"sub_bass", "bass", "low_mid", "mid", "high_mid", "presence"}
    assert frame["bands"]["mid"] == 1.0
    assert frame["clipping"] is False and frame["beat_estimate"]["estimated"] is True

    # Silence
    silent = compute_spectrum_frame(np.zeros(4096, dtype=np.float32), sample_rate=sr)
    assert silent["rms"] == 0.0 and silent["peak"] == 0.0 and silent["clipping"] is False

    # Clipping
    clipped = compute_spectrum_frame(np.ones(4096, dtype=np.float32), sample_rate=sr)
    assert clipped["clipping"] is True

    # Stream lifecycle: no mic, no silent fallback, slow consumer drop-oldest, unsubscribe releases
    session = MusicStreamSession(pw_cli_runner=lambda cmd: _proc("", 1))
    assert session.push_pcm_samples(sine) is None  # no subscribers -> inactive

    q = session.subscribe("sub-1", player_id="spotify")
    assert session.is_active is True
    assert session._isolation_state == "pipewire_unavailable"
    for idx in range(6):
        session.push_pcm_samples(sine, now=10.0 + idx * 0.1)
    assert len(q) == 4  # bounded maxlen=4 dropped oldest 2 frames

    session.unsubscribe("sub-1")
    assert session.is_active is False


def test_cortex_projection_regions_states_privacy_and_incremental():
    now = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)
    assert classify_region("orchestrator") == "cognitive"
    assert classify_region("execution_gateway") == "executive"
    assert classify_region("event_runner") == "autonomous"
    assert classify_region("knowledge_mode") == "memory"
    assert classify_region("research_runtime") == "exploratory"
    assert classify_region("tasks") == "project"
    assert classify_region("guardian") == "guardian"
    assert classify_region("asr") == "sensory"
    assert classify_region("event_bus") == "neural_stem"
    assert classify_region("unrecognized_xyz") == "unknown"

    assert normalize_operational_state("delegating") == "delegating"
    assert normalize_operational_state("awaiting_approval") == "awaiting_intervention"

    # Empty snapshot
    empty_ctx = SimpleNamespace(tasks=SimpleNamespace(list_all=lambda limit=60: []), execution_logs=SimpleNamespace(list_recent=lambda limit=80: []))
    cortex_empty = CortexProjectionService(empty_ctx)
    assert cortex_empty.snapshot(now=now)["availability"] == "empty"

    # Unavailable source
    bad_ctx = SimpleNamespace(tasks=SimpleNamespace(list_all=lambda limit=60: (_ for _ in ()).throw(RuntimeError("db_err"))), execution_logs=None)
    assert CortexProjectionService(bad_ctx).snapshot(now=now)["availability"] == "unavailable"

    # Stale, user isolation, secret sanitization, max_operations limit
    tasks = [
        Task(id="t1", description="Use Bearer ya29.secret_token_value_12345", origin="coder", state=TaskState.RUNNING, updated_at=now - timedelta(minutes=10), metadata={"user_id": "u1"}),
        Task(id="t2", description="Other user task", origin="coder", state=TaskState.COMPLETED, evidences=[], metadata={"user_id": "u2"}) if False else SimpleNamespace(id="t2", description="Other user task", origin="coder", state=TaskState.QUEUED, updated_at=now, metadata={"user_id": "u2"}, correlation_id=None),
    ]
    ctx = SimpleNamespace(tasks=SimpleNamespace(list_all=lambda limit=60: tasks), execution_logs=SimpleNamespace(list_recent=lambda limit=80: []))
    svc = CortexProjectionService(ctx, max_operations=5, stale_after_seconds=60.0)
    snap = svc.snapshot(user_id="u1", now=now)
    assert len(snap["operations"]) == 1
    op = snap["operations"][0]
    assert op["state"] == "stale"
    assert "ya29.secret" not in op["title"] and "[REDACTED]" in op["title"]

    # Incremental duplicate, out-of-order, and resync_required on revision mismatch
    ev1 = {"id": "ev-1", "event_type": "event.started", "source": "event_runner", "timestamp": "2026-12-22T12:00:01Z", "payload": {"status": "running"}}
    u1 = svc.apply_incremental_event(ev1, expected_revision=snap["revision"])
    assert u1["resync_required"] is False and u1["ignored"] is False
    assert svc.apply_incremental_event(ev1)["ignored"] is True  # duplicate
    ev_old = {"id": "ev-0", "event_type": "event.old", "source": "event_runner", "timestamp": "2026-12-22T11:59:00Z", "payload": {}}
    assert svc.apply_incremental_event(ev_old)["ignored"] is True  # out of order
    assert svc.apply_incremental_event(ev1, expected_revision=999)["resync_required"] is True


def test_f5_checkpoint_state_divergent_and_run_single_module(tmp_path, monkeypatch):
    now = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)
    chk = {"id": "c1", "session_id": "s1", "sequence": 1, "summary": "Checkpoint", "created_at": (now - timedelta(hours=2)).isoformat()}
    # Subsequent commit after checkpoint -> state_divergent
    res = compose_motivation({"tasks": [], "objectives": [], "checkpoints": [chk], "git_commits": [{"timestamp": (now - timedelta(hours=1)).isoformat()}]}, event_id="cheguei", local_now=now)
    assert res["context"]["last_checkpoint"]["status"] == "state_divergent"

    # Unverified checkpoint when timestamp missing
    res_unv = compose_motivation({"tasks": [], "objectives": [], "checkpoints": [{"id": "c2", "summary": "No ts"}]}, event_id="cheguei", local_now=now)
    assert res_unv["context"]["last_checkpoint"]["status"] == "unverified"

    # Single module execution without PresentationWindow
    monkeypatch.setattr("backend.user_prefs.USER_PREFS_FILE", tmp_path / "user.json")
    app = create_application(db_path=tmp_path / "single.sqlite3", log_dir=tmp_path / "logs", legacy_json_path=None, auto_start=True, recover_on_start=False)
    try:
        app.event_runner.music_bridge = MprisMediaBridge(runner=lambda cmd: _proc("", 1))
        opened = []
        app.event_runner.presentation_window.open = lambda *a, **kw: opened.append(True)
        payload = app.event_runner.run_single_module("music")
        assert payload.event_id == "module:music" and len(payload.scenes) == 1
        assert payload.scenes[0].availability == "empty"
        assert opened == []  # never triggers presentation_window / monitor blackout
        cortex_payload = app.event_runner.run_single_module("cortex")
        assert cortex_payload.event_id == "module:cortex" and cortex_payload.scenes[0].data["read_only"] is True
    finally:
        app.stop()
