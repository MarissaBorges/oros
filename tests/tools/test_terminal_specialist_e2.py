"""Comprehensive tests for TerminalSpecialist, CommandExecutor, and ExecutionGateway integration (OROS-F25, E2-05, E2-14)."""

from __future__ import annotations

import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from backend.app.bootstrap import create_application
from backend.cognition.context_engine import ContextEngine
from backend.cognition.engine import CognitiveEngine
from backend.cognition.tool_use import ToolRegistry
from backend.contracts.evidence import EvidenceType
from backend.contracts.models import ModelProfile, ModelRequest, ModelResponse
from backend.contracts.policies import PermissionLevel
from backend.contracts.tasks import Task, TaskState
from backend.core.policy_manager import PolicyManager
from backend.tools.terminal import CommandExecutor, CommandRequest, TerminalSpecialist


def _wait_until(predicate, *, timeout: float = 5.0, interval: float = 0.02) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return bool(predicate())


class _ToolCallRuntime:
    def __init__(self, responses: list[ModelResponse]) -> None:
        self._responses = list(responses)
        self.requests: list[ModelRequest] = []

    def infer(self, request: ModelRequest):
        self.requests.append(request.model_copy(deep=True))
        return self._responses.pop(0), None


def _make_app(tmp_path: Path, *, recover_on_start: bool = False):
    workspace = tmp_path / "workspace"
    workspace.mkdir(parents=True, exist_ok=True)
    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        recover_on_start=recover_on_start,
        research_sessions_dir=tmp_path / "research_session",
    )
    app.context.config_manager.update(
        {
            "permissions": {
                "allowed_shell_dirs": [str(workspace)],
                "allowed_project_dirs": [str(workspace)],
            }
        }
    )
    return app, workspace


def test_authorized_p0_and_p1_commands_execute_through_gateway_with_evidence(tmp_path: Path):
    app, ws = _make_app(tmp_path)
    try:
        (ws / "hello.txt").write_text("OROS terminal check\nline two\n", encoding="utf-8")

        r_pwd = app.terminal_specialist.run("pwd", working_dir=str(ws))
        assert r_pwd.ok is True
        assert r_pwd.status == "completed"
        assert r_pwd.permission == "P0"
        assert r_pwd.tool_name == "terminal_read"
        assert str(ws.resolve()) in r_pwd.stdout
        assert r_pwd.evidence_id is not None and r_pwd.action_ref is not None

        r_cat = app.terminal_specialist.run("cat", ["hello.txt"], working_dir=str(ws))
        assert r_cat.ok is True
        assert "OROS terminal check" in r_cat.stdout

        r_py = app.terminal_specialist.run("python3", ["--version"], working_dir=str(ws))
        assert r_py.ok is True
        assert "Python 3." in (r_py.stdout + r_py.stderr)

        r_mkdir = app.terminal_specialist.run("mkdir", ["sub"], working_dir=str(ws))
        assert r_mkdir.ok is True
        assert r_mkdir.permission == "P1"
        assert r_mkdir.tool_name == "terminal_workspace"
        assert (ws / "sub").is_dir()

        r_touch = app.terminal_specialist.run("touch", ["sub/item.txt"], working_dir=str(ws))
        assert r_touch.ok is True and (ws / "sub/item.txt").is_file()

        r_cp = app.terminal_specialist.run("cp", ["hello.txt", "sub/copied.txt"], working_dir=str(ws))
        assert r_cp.ok is True
        assert (ws / "sub/copied.txt").read_text(encoding="utf-8") == "OROS terminal check\nline two\n"

        ev = app.context.evidences.get(r_cp.evidence_id)
        assert ev is not None
        assert ev.evidence_type == EvidenceType.TOOL_OUTPUT
        parsed = json.loads(ev.observed_result)
        assert parsed["exit_code"] == 0
        assert parsed["working_dir"] == str(ws.resolve())
    finally:
        app.stop()


def test_p2_and_p3_commands_require_explicit_approval_before_execution(tmp_path: Path):
    app, ws = _make_app(tmp_path)
    try:
        src = ws / "draft.txt"
        dst = ws / "final.txt"
        src.write_text("conteudo mutavel\n", encoding="utf-8")

        # P2 (mv) must pause for approval without modifying filesystem
        mv_pending = app.terminal_specialist.run(
            "mv", ["draft.txt", "final.txt"], working_dir=str(ws), task_id="tsk_mv_p2"
        )
        assert mv_pending.ok is False
        assert mv_pending.status == "awaiting_approval"
        assert mv_pending.requires_approval is True
        assert mv_pending.approval_id is not None
        assert src.is_file() and not dst.exists()

        app.approval_manager.approve(mv_pending.approval_id, approved_by="operator")
        mv_done = app.terminal_specialist.run(
            "mv",
            ["draft.txt", "final.txt"],
            working_dir=str(ws),
            task_id="tsk_mv_p2",
            approval_id=mv_pending.approval_id,
        )
        assert mv_done.ok is True
        assert mv_done.status == "completed"
        assert mv_done.evidence_id is not None
        assert not src.exists() and dst.is_file()

        # P3 (rm) must pause for approval before deleting
        rm_pending = app.terminal_specialist.run(
            "rm", ["final.txt"], working_dir=str(ws), task_id="tsk_rm_p3"
        )
        assert rm_pending.ok is False
        assert rm_pending.status == "awaiting_approval"
        assert rm_pending.requires_approval is True
        assert rm_pending.approval_id is not None
        assert dst.is_file()

        app.approval_manager.approve(rm_pending.approval_id, approved_by="operator")
        rm_done = app.terminal_specialist.run(
            "rm",
            ["final.txt"],
            working_dir=str(ws),
            task_id="tsk_rm_p3",
            approval_id=rm_pending.approval_id,
        )
        assert rm_done.ok is True
        assert rm_done.status == "completed"
        assert not dst.exists()
    finally:
        app.stop()


@pytest.mark.parametrize(
    ("command", "args"),
    [
        ("bash", ["-c", "echo pwned"]),
        ("sh", ["-c", "id"]),
        ("sudo", ["ls"]),
        ("shutdown", ["-h", "now"]),
        ("dd", ["if=/dev/zero", "of=/tmp/x"]),
        ("mkfs.ext4", ["/dev/sda1"]),
        ("curl", ["https://example.org"]),
        ("find", [".", "-exec", "id", ";"]),
        ("git", ["-c", "core.sshCommand=id", "status"]),
        ("echo", ["a; rm -rf /"]),
        ("cat", ["$(whoami)"]),
        ("python3", ["-m", "http.server", "9999"]),
    ],
)
def test_dangerous_commands_and_shell_injection_are_blocked(
    tmp_path: Path, command: str, args: list[str]
):
    app, ws = _make_app(tmp_path)
    try:
        report = app.terminal_specialist.run(
            command, args, working_dir=str(ws), task_id="tsk_block"
        )
        assert report.ok is False
        assert report.status == "blocked"
        assert report.allowed is False
        assert report.requires_approval is False
        assert report.action_ref is not None
        assert any(
            row["status"] == "blocked"
            for row in app.context.execution_logs.list_by_task("tsk_block")
        )
    finally:
        app.stop()


def test_directory_and_symlink_escapes_are_blocked(tmp_path: Path):
    app, ws = _make_app(tmp_path)
    try:
        outside_dir = tmp_path / "outside"
        outside_dir.mkdir()
        outside_file = outside_dir / "secret.txt"
        outside_file.write_text("TOP SECRET", encoding="utf-8")

        # 1. working_dir outside allowed_shell_dirs
        r1 = app.terminal_specialist.run("pwd", working_dir=str(outside_dir))
        assert r1.ok is False and r1.status == "blocked"

        # 2. Absolute outside file path
        r2 = app.terminal_specialist.run("cat", [str(outside_file)], working_dir=str(ws))
        assert r2.ok is False and r2.status == "blocked"

        # 3. Relative path traversal
        r3 = app.terminal_specialist.run("cat", ["../outside/secret.txt"], working_dir=str(ws))
        assert r3.ok is False and r3.status == "blocked"

        # 4. Symlink inside allowed workspace pointing outside allowed_shell_dirs
        evil_link = ws / "leak_link.txt"
        os.symlink(outside_file, evil_link)
        r4 = app.terminal_specialist.run("cat", ["leak_link.txt"], working_dir=str(ws))
        assert r4.ok is False and r4.status == "blocked"
        assert "allowed_shell_dirs" in (r4.error or "")
    finally:
        app.stop()


def test_privilege_escalation_via_lower_tier_tool_is_rejected(tmp_path: Path):
    app, ws = _make_app(tmp_path)
    try:
        target = ws / "keep.txt"
        target.write_text("important", encoding="utf-8")

        # Attempt to pass rm (P3) to terminal_read (P0) or terminal_workspace (P1)
        obs_p0 = app.tool_registry.execute(
            {
                "function": {
                    "name": "terminal_read",
                    "arguments": {"command": "rm", "args": ["keep.txt"], "working_dir": str(ws)},
                }
            },
            allowed_names={"terminal_read"},
            task_id="tsk_esc_p0",
            specialist="terminal",
        )
        assert obs_p0.status == "failed"
        assert target.is_file()

        # Verify CommandExecutor directly enforces max_allowed_permission even outside Gateway
        res_p1 = app.command_executor.execute(
            CommandRequest(command="mv", args=["keep.txt", "moved.txt"], working_dir=str(ws)),
            max_allowed_permission=PermissionLevel.P1,
        )
        assert res_p1.ok is False
        assert res_p1.status == "blocked"
        assert target.is_file()
    finally:
        app.stop()


def test_llm_cannot_execute_directly_and_gateway_is_mandatory(tmp_path: Path):
    app, ws = _make_app(tmp_path)
    try:
        raw_registry = ToolRegistry(PolicyManager(app.context.config_manager))
        standalone = TerminalSpecialist(
            app.context.config_manager,
            CommandExecutor(app.context.config_manager),
            tool_registry=raw_registry,
        )
        with pytest.raises(RuntimeError, match="ExecutionGateway"):
            standalone.run("pwd", working_dir=str(ws))

        # CognitiveEngine with ModelProfile.SPECIALIST routes terminal_read through ExecutionGateway
        missing_target = "does_not_exist.txt"
        rt = _ToolCallRuntime(
            [
                ModelResponse(
                    request_id="r1",
                    provider="stub",
                    model_name="qwen3:4b-instruct",
                    profile=ModelProfile.SPECIALIST,
                    content="",
                    tool_calls=[
                        {
                            "id": "call_term_1",
                            "function": {
                                "name": "terminal_read",
                                "arguments": json.dumps(
                                    {
                                        "command": "cat",
                                        "args": [missing_target],
                                        "working_dir": str(ws),
                                    }
                                ),
                            },
                        }
                    ],
                ),
                ModelResponse(
                    request_id="r2",
                    provider="stub",
                    model_name="qwen3:4b-instruct",
                    profile=ModelProfile.SPECIALIST,
                    content="O arquivo solicitado não foi encontrado (exit_code != 0).",
                ),
            ]
        )
        cog = CognitiveEngine(
            rt,
            ContextEngine(app.prompt_registry.current),
            app.tool_registry,
        )
        ans = cog.answer(
            "Leia does_not_exist.txt",
            profile=ModelProfile.SPECIALIST,
            enabled_tools=["terminal_read"],
            task_id="tsk_cog_fail",
            specialist="terminal",
        )
        assert len(ans.observations) == 1
        obs = ans.observations[0]
        assert obs.action_ref is not None
        assert obs.evidence_id is not None
        assert obs.status == "failed"

        # Honest failure report via TerminalSpecialist
        fail_rep = app.terminal_specialist.run(
            "cat", [missing_target], working_dir=str(ws), task_id="tsk_spec_fail"
        )
        assert fail_rep.ok is False
        assert fail_rep.status == "failed"
        assert fail_rep.exit_code != 0
        assert fail_rep.evidence_id is not None
        assert "falhou" in fail_rep.diagnosis.lower()
    finally:
        app.stop()


def test_timeout_terminates_process_group_cleanly(tmp_path: Path):
    app, ws = _make_app(tmp_path)
    try:
        sleeper = ws / "slow_task.py"
        sleeper.write_text(
            "import time\nprint('started', flush=True)\ntime.sleep(15)\nprint('never')\n",
            encoding="utf-8",
        )
        t0 = time.monotonic()
        pending_rep = app.terminal_specialist.run(
            "python3",
            ["slow_task.py"],
            working_dir=str(ws),
            timeout_seconds=0.3,
            task_id="tsk_timeout",
        )
        assert pending_rep.status == "awaiting_approval" and pending_rep.approval_id
        app.approval_manager.approve(pending_rep.approval_id, approved_by="operator")
        rep = app.terminal_specialist.run(
            "python3",
            ["slow_task.py"],
            working_dir=str(ws),
            timeout_seconds=0.3,
            task_id="tsk_timeout",
            approval_id=pending_rep.approval_id,
        )
        elapsed = time.monotonic() - t0
        assert elapsed < 2.5
        assert rep.ok is False
        assert rep.status == "timed_out"
        assert "started" in rep.stdout
        assert rep.evidence_id is not None
        assert "excedeu o limite de tempo" in rep.diagnosis.lower()
    finally:
        app.stop()


def test_output_limits_truncate_stdout_and_stderr_safely(tmp_path: Path):
    app, ws = _make_app(tmp_path)
    try:
        noisy = ws / "noisy.py"
        noisy.write_text(
            "import sys\n"
            "sys.stdout.write('A' * 120000)\n"
            "sys.stderr.write('B' * 120000)\n",
            encoding="utf-8",
        )
        pending_rep = app.terminal_specialist.run(
            "python3",
            ["noisy.py"],
            working_dir=str(ws),
            max_output_bytes=4096,
            task_id="tsk_output_cap",
        )
        assert pending_rep.status == "awaiting_approval" and pending_rep.approval_id
        app.approval_manager.approve(pending_rep.approval_id, approved_by="operator")
        rep = app.terminal_specialist.run(
            "python3",
            ["noisy.py"],
            working_dir=str(ws),
            max_output_bytes=4096,
            task_id="tsk_output_cap",
            approval_id=pending_rep.approval_id,
        )
        assert rep.ok is True
        assert rep.status == "completed"
        assert rep.stdout_truncated is True
        assert rep.stderr_truncated is True
        assert len(rep.stdout.encode("utf-8")) <= 4096
        assert len(rep.stderr.encode("utf-8")) <= 4096
        assert any("truncada" in rec.lower() for rec in rep.recommendations)
    finally:
        app.stop()


def test_background_terminal_cancellation_kills_subprocess_without_blocking_conversation(
    tmp_path: Path,
):
    app, ws = _make_app(tmp_path)
    try:
        long_script = ws / "long_job.py"
        long_script.write_text(
            "import time\nfor i in range(100):\n    time.sleep(0.1)\n",
            encoding="utf-8",
        )
        app.context.config_manager.update(
            {
                "permissions": {
                    "command_rules": [
                        {
                            "mode": "trusted",
                            "pattern": "python3 long_job.py",
                            "match": "exact",
                            "allowed_dirs": [str(ws)],
                        }
                    ]
                }
            }
        )
        task = app.terminal_specialist.submit_background_command(
            "python3",
            ["long_job.py"],
            working_dir=str(ws),
            timeout_seconds=20.0,
            conversation_session_id="conv_term_bg",
        )

        turn = app.conversational_runtime.handle_message(
            "Oi OROS, o comando em background bloqueia nossa conversa?",
            session_id="conv_term_bg",
        )
        assert turn.ack_latency_ms < 200.0
        assert turn.intent == "direct"

        assert _wait_until(
            lambda: (
                (t := app.context.tasks.get(task.id)) is not None
                and t.state == TaskState.RUNNING
            ),
            timeout=4.0,
        )

        t_cancel = time.monotonic()
        app.background_runtime.cancel_task(task.id, reason="Cancelamento solicitado no teste")
        assert _wait_until(
            lambda: (
                (t := app.context.tasks.get(task.id)) is not None
                and t.state == TaskState.CANCELLED
            ),
            timeout=3.0,
        )
        assert (time.monotonic() - t_cancel) < 2.5
    finally:
        app.stop()


def test_concurrent_commands_and_restart_recovery(tmp_path: Path):
    workspace = tmp_path / "workspace"
    workspace.mkdir(parents=True, exist_ok=True)
    db_path = tmp_path / "oros.sqlite3"
    log_dir = tmp_path / "logs"

    app = create_application(
        db_path=db_path,
        log_dir=log_dir,
        legacy_json_path=None,
        recover_on_start=False,
    )
    try:
        app.context.config_manager.update(
            {
                "permissions": {
                    "allowed_shell_dirs": [str(workspace)],
                    "allowed_project_dirs": [str(workspace)],
                }
            },
            persist=True,
        )
        for i in range(6):
            (workspace / f"item_{i}.txt").write_text(f"payload-{i}\n", encoding="utf-8")

        def _run_one(idx: int):
            return app.terminal_specialist.run(
                "cat",
                [f"item_{idx}.txt"],
                working_dir=str(workspace),
                task_id=f"tsk_conc_{idx}",
            )

        with ThreadPoolExecutor(max_workers=6) as pool:
            reports = list(pool.map(_run_one, range(6)))

        assert all(r.ok and r.status == "completed" for r in reports)
        assert len({r.action_ref for r in reports}) == 6
        assert len({r.evidence_id for r in reports}) == 6
        for idx, rep in enumerate(reports):
            assert f"payload-{idx}" in rep.stdout

        # Persist a recoverable terminal_command task in QUEUED state without running it yet
        marker = workspace / "recovered_ok.txt"
        pending_task = Task(
            description="Recovered terminal task",
            origin="test",
            state=TaskState.QUEUED,
            metadata={
                "handler_name": "terminal_command",
                "recoverable": True,
                "idempotent": True,
                "pausable": True,
                "handler_args": {
                    "command": "touch",
                    "args": [str(marker)],
                    "working_dir": str(workspace),
                    "timeout_seconds": 10.0,
                    "max_output_bytes": 4096,
                },
            },
        )
        app.context.tasks.save(pending_task)
    finally:
        app.stop()

    restarted = create_application(
        db_path=db_path,
        log_dir=log_dir,
        legacy_json_path=None,
        recover_on_start=True,
    )
    try:
        assert _wait_until(
            lambda: (
                (t := restarted.context.tasks.get(pending_task.id)) is not None
                and t.state == TaskState.COMPLETED
            ),
            timeout=5.0,
        )
        assert marker.is_file()
        done_task = restarted.context.tasks.get(pending_task.id)
        assert done_task is not None
        assert len(done_task.evidences) >= 1
    finally:
        restarted.stop()
