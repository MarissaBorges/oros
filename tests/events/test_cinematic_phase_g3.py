"""Focused tests for OROS Events Cinematic Phase G3 (newsletter granularity, Relay reconciliation, Calendar/Email safety)."""

from __future__ import annotations

import json
import subprocess
from datetime import datetime, timezone

from django.test import RequestFactory

from backend import views
from backend.app.bootstrap import create_application
from backend.contracts.event_execution import ModuleResult
from backend.integrations.newsletters import NewsletterPresentationStore, reconcile_relay_messages


def test_g3_multi_item_newsletter_partial_presentation_keeps_relay_available(tmp_path, monkeypatch):
    prefs_path = tmp_path / "user.json"
    prefs_path.write_text(json.dumps({"googleAccount": "user@example.com", "excludePresentedNewslettersFromRelay": True}), encoding="utf-8")
    monkeypatch.setattr("backend.user_prefs.USER_PREFS_FILE", prefs_path)
    app = create_application(db_path=tmp_path / "g3.sqlite3", log_dir=tmp_path / "logs", legacy_json_path=None, auto_start=True, recover_on_start=False)
    try:
        monkeypatch.setattr("backend.app.bootstrap.get_application", lambda: app)
        runner = app.event_runner
        defn = runner.get_event("cheguei")
        exec_id, _ = runner.repository.claim_execution("act-g3", defn, "tr-g3")
        runner.repository.begin_execution(exec_id)
        now = datetime.now(timezone.utc)
        res = ModuleResult(
            module_id="news",
            status="completed",
            availability="available",
            data={
                "items": [
                    {"id": "item-1", "message_id": "msg-multi", "source": "The News", "title": "Item 1"},
                    {"id": "item-2", "message_id": "msg-multi", "source": "The News", "title": "Item 2"},
                ]
            },
            started_at=now,
            finished_at=now,
        )
        runner.repository.update_module(exec_id, 1, res)
        runner.repository.update_execution(exec_id, status="completed")

        # Confirm only item-1 -> message MUST NOT be marked fully presented
        req1 = RequestFactory().post(
            "/api/events/newsletters/confirm",
            data=json.dumps({"execution_id": exec_id, "message_id": "msg-multi", "item_id": "item-1", "evidence": "tts_ended"}),
            content_type="application/json",
        )
        resp1 = views.event_newsletter_confirm(req1)
        assert resp1.status_code == 200
        body1 = json.loads(resp1.content)
        assert body1["message_fully_presented"] is False

        store = NewsletterPresentationStore(runner.repository.db)
        msgs = [{"id": "msg-multi", "subject": "Digest"}]
        newsletters = [
            {"id": "item-1", "message_id": "msg-multi", "sender": "news@example.com"},
            {"id": "item-2", "message_id": "msg-multi", "sender": "news@example.com"},
        ]
        prefs = {"excludePresentedNewslettersFromRelay": True, "newsletterRules": []}
        assert len(reconcile_relay_messages(msgs, newsletters, prefs, store=store, execution_id=exec_id, user_id="user@example.com")) == 1

        # Confirm item-2 -> now fully presented, idempotent, excluded from Relay
        req2 = RequestFactory().post(
            "/api/events/newsletters/confirm",
            data=json.dumps({"execution_id": exec_id, "message_id": "msg-multi", "item_id": "item-2", "evidence": "tts_ended"}),
            content_type="application/json",
        )
        resp2 = views.event_newsletter_confirm(req2)
        assert resp2.status_code == 200
        assert json.loads(resp2.content)["message_fully_presented"] is True
        # Duplicate confirmation remains 200 and idempotent
        assert views.event_newsletter_confirm(req2).status_code == 200
        # Different user still sees the message (user isolation on granular check)
        assert store.is_message_fully_presented("msg-multi", ("item-1", "item-2"), execution_id=exec_id, user_id="other@example.com") is False
        assert reconcile_relay_messages(msgs, newsletters, prefs, store=store, execution_id=exec_id, user_id="user@example.com") == []

        # Forged item_id not in execution -> 403
        req_forged = RequestFactory().post(
            "/api/events/newsletters/confirm",
            data=json.dumps({"execution_id": exec_id, "message_id": "msg-multi", "item_id": "item-forged"}),
            content_type="application/json",
        )
        assert views.event_newsletter_confirm(req_forged).status_code == 403
    finally:
        app.stop()


def test_g3_legacy_newsletter_record_remains_compatible(tmp_path):
    from backend.infrastructure.persistence.database import SQLiteDatabase

    db = SQLiteDatabase(tmp_path / "legacy.sqlite3")
    store = NewsletterPresentationStore(db)
    store.record_state("msg-legacy", "presented", source="Legacy", subject="Old edition")
    assert "msg-legacy" in store.presented_ids()
    assert store.is_message_fully_presented("msg-legacy") is True


def test_g3_interrupted_does_not_overwrite_presented_state(tmp_path):
    from backend.infrastructure.persistence.database import SQLiteDatabase

    db = SQLiteDatabase(tmp_path / "idem.sqlite3")
    store = NewsletterPresentationStore(db)
    store.record_item_state("m1", "presented", item_id="i1", execution_id="e1", user_id="u1", evidence="tts_ended")
    store.record_item_state("m1", "interrupted", item_id="i1", execution_id="e1", user_id="u1", evidence="interrupted")
    states = store.get_item_states("m1", execution_id="e1", user_id="u1")
    assert states["i1"]["state"] == "presented"


def test_g3_prototypes_remain_unmodified():
    from pathlib import Path
    if not Path("OROS_DESIGN_SPEC").is_dir():
        return
    proc = subprocess.run(["git", "diff", "--name-only", "--", "OROS_DESIGN_SPEC/"], capture_output=True, text=True, check=False)
    assert proc.returncode == 0
    assert proc.stdout.strip() == ""
