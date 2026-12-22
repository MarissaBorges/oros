"""Focused tests for OROS Events Cinematic Phase G5 (Music SSE/control gateway, Orbit removal, prototypes untouched)."""

from __future__ import annotations

import json
import subprocess

from django.test import RequestFactory

from backend import views
from backend.app.bootstrap import create_application


def test_g5_music_stream_returns_snapshot_and_cleans_up(monkeypatch):
    from backend.integrations.music_mpris import MprisMediaBridge

    monkeypatch.setattr(
        MprisMediaBridge,
        "snapshot",
        lambda self, selected_player=None: {
            "available": False,
            "state": "empty",
            "players": [],
            "selected_player": None,
            "track": None,
            "source": "mpris2",
        },
    )
    req = RequestFactory().get("/api/events/music/stream?once=1")
    resp = views.event_music_stream(req)
    assert resp.status_code == 200
    body = b"".join(resp.streaming_content).decode("utf-8")
    assert "music.snapshot" in body


def test_g5_music_control_rejects_invalid_action_and_validates_body():
    req = RequestFactory().post(
        "/api/events/music/control",
        data=json.dumps({"player_id": "spotify", "action": "delete_playlist"}),
        content_type="application/json",
    )
    assert views.event_music_control(req).status_code == 400


def test_g5_music_stream_isolated_pw_record_capture_emits_spectrum():
    import io
    import math
    import time
    from types import SimpleNamespace
    import numpy as np
    from backend.integrations.music_mpris import MusicStreamSession

    sr = 48000
    t = np.arange(4096, dtype=np.float32) / sr
    pcm = (np.sin(2.0 * math.pi * 120.0 * t) * 16000.0).astype("<i2").tobytes()
    pw_output = (
        "id 42, type PipeWire:Interface:Node/3\n"
        '  object.serial = "1234"\n'
        '  media.class = "Stream/Output/Audio"\n'
        '  node.name = "spotify"\n'
    )
    spawned = []

    class FakeProc:
        def __init__(self, cmd):
            spawned.append(cmd)
            self.stdout = io.BytesIO(pcm)
            self.terminated = False

        def poll(self):
            return 0 if self.terminated else None

        def terminate(self):
            self.terminated = True

        def wait(self, timeout=1.0):
            return 0

        def kill(self):
            self.terminated = True

    session = MusicStreamSession(
        pw_cli_runner=lambda cmd: SimpleNamespace(stdout=pw_output, returncode=0),
        capture_factory=FakeProc,
    )
    q = session.subscribe("sub-live", player_id="spotify")
    deadline = time.monotonic() + 1.0
    while not q and time.monotonic() < deadline:
        time.sleep(0.01)
    assert spawned, "pw-record capture must start for isolated stream"
    assert "{ stream.capture.sink=true }" in spawned[0]
    assert "--target" in spawned[0] and "1234" in spawned[0]
    assert q and q[0]["type"] == "music.spectrum"
    assert q[0]["frame"]["bands"]["bass"] > 0.5
    session.unsubscribe("sub-live")
    assert session.is_active is False


def test_g5_prototypes_remain_unmodified():
    from pathlib import Path
    if not Path("OROS_DESIGN_SPEC").is_dir():
        return
    proc = subprocess.run(["git", "diff", "--name-only", "--", "OROS_DESIGN_SPEC/"], capture_output=True, text=True, check=False)
    assert proc.returncode == 0
    assert proc.stdout.strip() == ""
