"""Focused tests for OROS Events Cinematic Phase G2 (newsletter confirmation & prototypes untouched)."""

from __future__ import annotations

import json
import subprocess
from datetime import datetime, timezone

from django.test import RequestFactory

from backend import views
from backend.app.bootstrap import create_application
from backend.contracts.event_execution import EventModule, ModuleResult
from backend.contracts.event_triggers import EventActivation
from backend.integrations.newsletters import NewsletterPresentationStore


def test_g2_newsletter_confirm_validates_execution_item_and_is_idempotent(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.user_prefs.USER_PREFS_FILE", tmp_path / "user.json")
    app = create_application(db_path=tmp_path / "g2.sqlite3", log_dir=tmp_path / "logs", legacy_json_path=None, auto_start=True, recover_on_start=False)
    try:
        monkeypatch.setattr("backend.app.bootstrap.get_application", lambda: app)
        runner = app.event_runner
        defn = runner.get_event("cheguei")
        exec_id, _ = runner.repository.claim_execution("act-g2", defn, "tr-g2")
        runner.repository.begin_execution(exec_id)
        now = datetime.now(timezone.utc)
        res = ModuleResult(
            module_id="news",
            status="completed",
            availability="available",
            data={"items": [{"id": "n-1", "message_id": "msg-real-1", "source": "The News", "title": "Edicao Real"}]},
            started_at=now,
            finished_at=now,
        )
        runner.repository.update_module(exec_id, 1, res)
        runner.repository.update_execution(exec_id, status="completed")

        # Arbitrary message_id not in execution -> 403
        req_forged = RequestFactory().post(
            "/api/events/newsletters/confirm",
            data=json.dumps({"execution_id": exec_id, "message_id": "msg-forged"}),
            content_type="application/json",
        )
        assert views.event_newsletter_confirm(req_forged).status_code == 403

        # Valid item confirmation -> 200, idempotent
        req_ok = RequestFactory().post(
            "/api/events/newsletters/confirm",
            data=json.dumps({"execution_id": exec_id, "message_id": "msg-real-1"}),
            content_type="application/json",
        )
        assert views.event_newsletter_confirm(req_ok).status_code == 200
        assert views.event_newsletter_confirm(req_ok).status_code == 200
        store = NewsletterPresentationStore(runner.repository.db)
        assert "msg-real-1" in store.presented_ids()
        assert store.get_state("msg-real-1")["state"] == "presented"
    finally:
        app.stop()


def test_g2_prototypes_remain_unmodified():
    from pathlib import Path
    if not Path("OROS_DESIGN_SPEC").is_dir():
        return
    proc = subprocess.run(["git", "diff", "--name-only", "--", "OROS_DESIGN_SPEC/"], capture_output=True, text=True, check=False)
    assert proc.returncode == 0
    assert proc.stdout.strip() == ""
