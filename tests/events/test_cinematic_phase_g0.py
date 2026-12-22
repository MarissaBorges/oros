"""Focused tests for OROS Events Cinematic Phase G0 (Shell, individual run security, prototypes untouched)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from django.test import RequestFactory

from backend import views
from backend.app.bootstrap import create_application


def test_g0_event_module_run_validation_and_no_blackout(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.user_prefs.USER_PREFS_FILE", tmp_path / "user.json")
    app = create_application(db_path=tmp_path / "g0.sqlite3", log_dir=tmp_path / "logs", legacy_json_path=None, auto_start=True, recover_on_start=False)
    try:
        monkeypatch.setattr("backend.app.bootstrap.get_application", lambda: app)
        opened = []
        app.event_runner.presentation_window.open = lambda *a, **kw: opened.append(True)

        # Unknown module rejected
        req_bad = RequestFactory().post("/api/events/modules/unknown_mod/run", data=json.dumps({}), content_type="application/json")
        assert views.event_module_run(req_bad, "unknown_mod").status_code == 400

        # Arbitrary project_repos override rejected
        req_repo = RequestFactory().post("/api/events/modules/progress/run", data=json.dumps({"config": {"project_repos": {"x": "/etc"}}}), content_type="application/json")
        assert views.event_module_run(req_repo, "progress").status_code == 400

        # Valid individual module execution succeeds without opening PresentationWindow
        req_ok = RequestFactory().post("/api/events/modules/welcome/run", data=json.dumps({}), content_type="application/json")
        resp = views.event_module_run(req_ok, "welcome")
        assert resp.status_code == 200
        body = json.loads(resp.content)
        assert body["ok"] is True
        assert body["presentation"]["schema_version"] == 1
        assert len(body["presentation"]["scenes"]) == 1
        assert opened == []
    finally:
        app.stop()


def test_g0_prototypes_remain_unmodified():
    # If reference prototypes are present locally, verify none were modified.
    proc = subprocess.run(["git", "diff", "--name-only", "OROS_DESIGN_SPEC/"], capture_output=True, text=True, check=False)
    assert proc.returncode == 0
    assert proc.stdout.strip() == ""
    spec_dir = Path("OROS_DESIGN_SPEC")
    if spec_dir.is_dir():
        assert (spec_dir / "OROS_Welcome_Horizon.html").is_file()
        assert (spec_dir / "OROS_Cortex_Living_Mind_V11.html").is_file()
