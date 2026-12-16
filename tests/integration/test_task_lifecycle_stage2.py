"""Etapa 2 verification: persistent pre-approval Task lifecycle, binding, dedup, and recovery."""

from __future__ import annotations

import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import django
import pytest

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")
django.setup()

from backend.app.bootstrap import create_application
from backend.contracts.tasks import Task, TaskState
from backend.guardian import Guardian, canonical_args_digest


def test_task_persisted_before_approval_dedup_and_single_winner_transition(tmp_path: Path) -> None:
    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        recover_on_start=False,
    )
    g = Guardian(tmp_path / "guardian.sqlite3")
    try:
        args, digest = canonical_args_digest("terminal_command", {"command": "mv", "args": ["a.txt", "b.txt"]}, str(tmp_path))
        task_in = Task(
            description="mv a.txt b.txt",
            origin="chat",
            metadata={"args_sha256": digest},
        )
        t1, created1 = app.background_runtime.create_awaiting_approval_task(
            task_in,
            handler_name="terminal_command",
            handler_args=args,
            dedup_key=f"chat:terminal_command:{digest}",
        )
        assert created1 is True
        assert t1.state == TaskState.AWAITING_APPROVAL

        # Duplicate request with same dedup_key reuses the existing AWAITING_APPROVAL task
        t2, created2 = app.background_runtime.create_awaiting_approval_task(
            Task(description="mv a.txt b.txt", origin="chat"),
            handler_name="terminal_command",
            handler_args=args,
            dedup_key=f"chat:terminal_command:{digest}",
        )
        assert created2 is False
        assert t2.id == t1.id

        # Guardian binding rejects mismatched task_id or tampered args digest
        auth = g.authorize(
            "run mv a.txt b.txt",
            str(tmp_path),
            task_id=t1.id,
            tool_name="terminal_command",
            handler_args=args,
            origin="chat",
        )
        assert auth["status"] == "pending"
        assert g.approve(auth["id"])["ok"] is True

        _, bad_digest = canonical_args_digest("terminal_command", {"command": "mv", "args": ["a.txt", "EVIL.txt"]}, str(tmp_path))
        assert g.consume_approved(auth["id"], "run mv a.txt b.txt", str(tmp_path), task_id=t1.id, args_sha256=bad_digest) is False
        assert g.consume_approved(auth["id"], "run mv a.txt b.txt", str(tmp_path), task_id="tsk_other", args_sha256=digest) is False
        assert g.consume_approved(auth["id"], "run mv a.txt b.txt", str(tmp_path), task_id=t1.id, args_sha256=digest) is True

        # Concurrent conditional transition AWAITING_APPROVAL -> QUEUED has exactly one winner
        def _try_transition(_idx: int) -> bool:
            try:
                app.context.tasks.transition_state(
                    t1.id,
                    TaskState.QUEUED,
                    reason="approved",
                    expected_from_state=TaskState.AWAITING_APPROVAL,
                )
                return True
            except ValueError:
                return False

        with ThreadPoolExecutor(max_workers=4) as pool:
            outcomes = list(pool.map(_try_transition, range(4)))
        assert sum(1 for x in outcomes if x) == 1
    finally:
        app.stop()


def test_reconcile_cancels_expired_awaiting_approval_tasks(tmp_path: Path) -> None:
    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        recover_on_start=False,
    )
    g = Guardian(tmp_path / "guardian.sqlite3")
    try:
        auth = g.authorize("run mv a b", str(tmp_path), tool_name="terminal_command", handler_args={"command": "mv"})
        t, _ = app.background_runtime.create_awaiting_approval_task(
            Task(
                description="mv a b",
                origin="terminal",
                metadata={"guardian_id": auth["id"], "expires_at": auth["expires_at"]},
            ),
            handler_name="terminal_command",
            handler_args={"command": "mv", "args": ["a", "b"], "working_dir": str(tmp_path)},
        )
        g.link_task(auth["id"], t.id)

        # Force expiry in Guardian
        conn = g._connection()
        conn.execute("UPDATE guardian_audit SET expires_at = ? WHERE id = ?", (time.time() - 10, auth["id"]))
        conn.commit()
        conn.close()

        cancelled = app.background_runtime.reconcile_pending_approvals(guardian=g)
        assert cancelled == [t.id]
        refreshed = app.context.tasks.get(t.id)
        assert refreshed is not None
        assert refreshed.state == TaskState.CANCELLED
    finally:
        app.stop()
