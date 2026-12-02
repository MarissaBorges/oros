"""Cross-tool honesty & EvidenceAuditor validation (OROS-F25/F26, E2-15)."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

from backend.app.bootstrap import create_application
from backend.contracts.tasks import TaskState
from backend.tools.antigravity import AntigravityTaskRequest


def _wait_terminal(app, task_id: str, *, timeout: float = 5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        task = app.context.tasks.get(task_id)
        if task is not None and task.state in {
            TaskState.COMPLETED,
            TaskState.FAILED,
            TaskState.CANCELLED,
        }:
            return task
        time.sleep(0.02)
    return app.context.tasks.get(task_id)


def test_failed_or_unapproved_tool_tasks_never_report_completed_and_pass_evidence_audit(
    tmp_path: Path,
):
    ws = tmp_path / "workspace"
    ws.mkdir(parents=True, exist_ok=True)
    stub_agy = tmp_path / "agy_fail_stub"
    stub_agy.write_text(
        f"#!{sys.executable}\n"
        "import sys\n"
        "if '--version' in sys.argv:\n"
        "    print('1.5.17'); raise SystemExit(0)\n"
        "if '--help' in sys.argv:\n"
        "    print('  --mode (plan, accept-edits, auto)\\n  --output-format (json, text)\\n"
        "  --print\\n  --sandbox\\n  --conversation\\n  --add-dir'); raise SystemExit(0)\n"
        "sys.stderr.write('simulated agy error\\n')\n"
        "raise SystemExit(3)\n",
        encoding="utf-8",
    )
    os.chmod(stub_agy, 0o755)

    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        recover_on_start=False,
        antigravity_binary=str(stub_agy),
        antigravity_sessions_dir=tmp_path / "agy_sessions",
    )
    try:
        app.context.config_manager.update(
            {
                "permissions": {
                    "allowed_project_dirs": [str(ws)],
                    "allowed_shell_dirs": [str(ws)],
                }
            }
        )

        # 1. Background failing terminal command must end FAILED, never COMPLETED
        t_term_fail = app.terminal_specialist.submit_background_command(
            "cat", ["missing.txt"], working_dir=str(ws)
        )
        done_fail = _wait_terminal(app, t_term_fail.id)
        assert done_fail is not None and done_fail.state == TaskState.FAILED

        # 2. Background unapproved P2 antigravity execution must NOT report COMPLETED
        t_agy_unapproved = app.antigravity_adapter.submit_background_task(
            AntigravityTaskRequest(prompt="Edit file", project_dir=str(ws), mode="accept-edits")
        )
        done_unapproved = _wait_terminal(app, t_agy_unapproved.id)
        assert done_unapproved is not None and done_unapproved.state == TaskState.FAILED

        # 3. Background failing antigravity execution must end FAILED with stderr captured in Evidence
        rep_fail = app.antigravity_adapter.run_task(
            AntigravityTaskRequest(prompt="Fail plan", project_dir=str(ws), mode="plan"),
            task_id="tsk_honest_agy",
        )
        assert rep_fail.ok is False and rep_fail.status == "failed"
        assert rep_fail.evidence_id is not None

        # 4. Authorized P0 command succeeds and is corroborated by Evidence
        t_term_ok = app.terminal_specialist.submit_background_command("pwd", working_dir=str(ws))
        done_ok = _wait_terminal(app, t_term_ok.id)
        assert done_ok is not None and done_ok.state == TaskState.COMPLETED
        assert len(done_ok.evidences) >= 1

        audit = app.evidence_auditor.audit()
        assert audit.ok is True
        assert audit.unverified_completed_task_ids == ()
        assert audit.false_completion_rate == 0.0
    finally:
        app.stop()
