"""Tests for real agy 1.5.17 inspection, independent AntigravityAdapter, and ExecutionGateway (OROS-F26, E2-06, E2-14)."""

from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path

import pytest

from backend.app.bootstrap import create_application
from backend.cognition.tool_use import ToolRegistry
from backend.contracts.evidence import EvidenceType
from backend.contracts.tasks import Task, TaskState
from backend.core.policy_manager import PolicyManager
from backend.tools.antigravity import (
    AntigravityAdapter,
    AntigravityTaskRequest,
    ExternalAgentAdapter,
)

_FAKE_AGY_SCRIPT = """#!{python_exe}
import json
import os
import sys
import time
from pathlib import Path

args = sys.argv[1:]
if "--version" in args:
    print("1.5.17")
    raise SystemExit(0)

if "--help" in args:
    print('''Usage of agy:
  --add-dir                       Add a directory to the workspace (repeatable)
  --agent                         Agent for the current CLI session
  --conversation                  Resume a previous conversation by ID
  --dangerously-skip-permissions  Auto-approve all tool permission requests
  --disable-slash-commands        Disable slash commands
  --effort                        Reasoning effort (low|medium|high|xhigh|max)
  --json-schema                   Optional JSON schema
  --mode                          Set agent mode (accept-edits, auto, plan)
  --model                         Model for current session
  --output-format                 Output format (text, json, stream-json)
  --print                         Run non-interactively
  --print-timeout                 Timeout
  --sandbox                       Run in a sandbox

Available subcommands:
  acp             Start ACP stdio server
  agent           List agents
  models          List models
''')
    raise SystemExit(0)

record_file = os.environ.get("HOME", "")
prompt = args[-1] if args else ""

if "--dangerously-skip-permissions" in args:
    sys.stderr.write("Forbidden flag received\\n")
    raise SystemExit(99)

if prompt.startswith("FAIL:"):
    sys.stderr.write("Simulated agy failure on stderr\\n")
    raise SystemExit(2)

if prompt.startswith("SLEEP:"):
    print(json.dumps({{"result": "sleeping", "conversation_id": "conv_sleep"}}), flush=True)
    time.sleep(15)
    raise SystemExit(0)

if prompt.startswith("NOISY:"):
    sys.stdout.write("X" * 160000)
    sys.stderr.write("Y" * 160000)
    raise SystemExit(0)

if "--mode" in args:
    mode_val = args[args.index("--mode") + 1]
else:
    mode_val = "plan"

if "--add-dir" in args:
    add_dir = args[args.index("--add-dir") + 1]
else:
    add_dir = "."

conv_in = args[args.index("--conversation") + 1] if "--conversation" in args else None
out_conv = conv_in or "conv_stub_001"
if mode_val == "accept-edits":
    (Path(add_dir) / "edited_by_agy.txt").write_text(f"applied:{{prompt}}", encoding="utf-8")

payload = {{
    "result": f"mode={{mode_val}} conv={{out_conv}} prompt={{prompt}}",
    "conversation_id": out_conv,
    "argv": args,
}}
print(json.dumps(payload, ensure_ascii=False))
"""


def _write_stub_agy(directory: Path) -> Path:
    bin_path = directory / "agy_stub"
    bin_path.write_text(_FAKE_AGY_SCRIPT.format(python_exe=sys.executable), encoding="utf-8")
    os.chmod(bin_path, 0o755)
    return bin_path


def _wait_until(predicate, *, timeout: float = 5.0, interval: float = 0.02) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return bool(predicate())


def _make_app(tmp_path: Path, *, binary_path: str | None = None, recover_on_start: bool = False):
    project_dir = tmp_path / "project"
    project_dir.mkdir(parents=True, exist_ok=True)
    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        recover_on_start=recover_on_start,
        research_sessions_dir=tmp_path / "research_session",
        antigravity_binary=binary_path,
        antigravity_sessions_dir=tmp_path / "antigravity_sessions",
    )
    app.context.config_manager.update(
        {
            "permissions": {
                "allowed_project_dirs": [str(project_dir)],
                "allowed_shell_dirs": [str(project_dir)],
            }
        },
        persist=True,
    )
    return app, project_dir


def test_real_installed_agy_cli_capabilities_inspection(tmp_path: Path):
    if shutil.which("agy") is None:
        pytest.skip("agy CLI binary not installed in environment")
    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        recover_on_start=False,
    )
    try:
        caps = app.antigravity_adapter.inspect_capabilities(force=True)
        assert caps.available is True
        assert caps.version == "1.5.17"
        assert caps.supports_print is True
        assert caps.supports_sandbox is True
        assert caps.supports_conversation_resume is True
        assert caps.supports_json_schema is True
        assert caps.supports_acp is True
        assert set(caps.supported_modes) >= {"plan", "accept-edits", "auto"}
        assert "json" in caps.supported_output_formats
        assert "stream-json" in caps.supported_output_formats
        assert "acp" in caps.discovered_subcommands
        assert "models" in caps.discovered_subcommands
    finally:
        app.stop()


def test_antigravity_inspect_and_plan_route_through_gateway_with_session_resume(tmp_path: Path):
    stub_bin = _write_stub_agy(tmp_path)
    db_path = tmp_path / "oros.sqlite3"
    log_dir = tmp_path / "logs"
    agy_sessions = tmp_path / "antigravity_sessions"
    project_dir = tmp_path / "project"
    project_dir.mkdir(parents=True, exist_ok=True)

    app = create_application(
        db_path=db_path,
        log_dir=log_dir,
        legacy_json_path=None,
        recover_on_start=False,
        antigravity_binary=str(stub_bin),
        antigravity_sessions_dir=agy_sessions,
    )
    try:
        app.context.config_manager.update(
            {
                "permissions": {
                    "allowed_project_dirs": [str(project_dir)],
                    "allowed_shell_dirs": [str(project_dir)],
                }
            },
            persist=True,
        )
        # Verify structural Protocol compliance for adapter substitutability
        adapter: ExternalAgentAdapter = app.antigravity_adapter
        assert adapter.inspect_capabilities().version == "1.5.17"

        inspect_obs = app.tool_registry.execute(
            {"function": {"name": "antigravity_inspect", "arguments": {"force": True}}},
            allowed_names={"antigravity_inspect"},
            task_id="tsk_agy_inspect",
            specialist="antigravity",
        )
        assert inspect_obs.status == "completed"
        assert inspect_obs.evidence_id is not None

        res1 = app.antigravity_adapter.run_task(
            AntigravityTaskRequest(
                prompt="Analise o módulo de rotas",
                project_dir=str(project_dir),
                mode="plan",
                sandbox=True,
            ),
            task_id="tsk_agy_plan_1",
        )
        assert res1.ok is True
        assert res1.status == "completed"
        assert res1.conversation_id == "conv_stub_001"
        assert res1.session_id is not None
        assert res1.action_ref is not None
        assert res1.evidence_id is not None
        assert "--sandbox" in res1.command_preview
        assert "--dangerously-skip-permissions" not in res1.command_preview
        assert res1.log_path is not None and Path(res1.log_path).is_file()

        ev = app.context.evidences.get(res1.evidence_id)
        assert ev is not None and ev.evidence_type == EvidenceType.TOOL_OUTPUT

        # Turn 2 resumes the same conversation_id via --conversation
        res2 = app.antigravity_adapter.run_task(
            AntigravityTaskRequest(
                prompt="Detalhe os riscos",
                project_dir=str(project_dir),
                mode="plan",
                session_id=res1.session_id,
                conversation_id=res1.conversation_id,
            ),
            task_id="tsk_agy_plan_2",
        )
        assert res2.ok is True
        assert res2.conversation_id == "conv_stub_001"
        assert res2.raw_json is not None
        assert "--conversation" in res2.raw_json["argv"]
        assert "conv_stub_001" in res2.raw_json["argv"]
    finally:
        app.stop()

    # Restarted app reloads persisted Antigravity sessions
    restarted = create_application(
        db_path=db_path,
        log_dir=log_dir,
        legacy_json_path=None,
        recover_on_start=False,
        antigravity_binary=str(stub_bin),
        antigravity_sessions_dir=agy_sessions,
    )
    try:
        loaded = restarted.antigravity_adapter.get_session(res1.session_id)
        assert loaded is not None
        assert loaded.conversation_id == "conv_stub_001"
        assert loaded.turns == 2
        assert loaded.evidence_id == res2.evidence_id
    finally:
        restarted.stop()


def test_antigravity_mutating_modes_require_explicit_approval(tmp_path: Path):
    stub_bin = _write_stub_agy(tmp_path)
    app, project_dir = _make_app(tmp_path, binary_path=str(stub_bin))
    try:
        req = AntigravityTaskRequest(
            prompt="Crie arquivo de refatoração",
            project_dir=str(project_dir),
            mode="accept-edits",
            sandbox=True,
        )
        pending = app.antigravity_adapter.run_task(req, task_id="tsk_agy_edit")
        assert pending.ok is False
        assert pending.status == "awaiting_approval"
        assert pending.requires_approval is True
        assert pending.approval_id is not None
        assert not (project_dir / "edited_by_agy.txt").exists()

        app.approval_manager.approve(pending.approval_id, approved_by="operator")
        done = app.antigravity_adapter.run_task(
            req, task_id="tsk_agy_edit", approval_id=pending.approval_id
        )
        assert done.ok is True
        assert done.status == "completed"
        assert done.evidence_id is not None
        assert (project_dir / "edited_by_agy.txt").read_text(encoding="utf-8") == (
            "applied:Crie arquivo de refatoração"
        )
    finally:
        app.stop()


def test_antigravity_blocks_directory_escape_symlink_escalation_and_missing_gateway(tmp_path: Path):
    stub_bin = _write_stub_agy(tmp_path)
    app, project_dir = _make_app(tmp_path, binary_path=str(stub_bin))
    try:
        outside = tmp_path / "outside_repo"
        outside.mkdir()
        link_escape = project_dir / "symlink_outside"
        os.symlink(outside, link_escape)

        # 1. project_dir outside allowed dirs
        r_out = app.antigravity_adapter.run_task(
            AntigravityTaskRequest(prompt="Check", project_dir=str(outside), mode="plan"),
            task_id="tsk_agy_out",
        )
        assert r_out.ok is False and r_out.status == "blocked"
        assert r_out.action_ref is not None

        # 2. symlink escape inside project_dir
        r_sym = app.antigravity_adapter.run_task(
            AntigravityTaskRequest(prompt="Check", project_dir=str(link_escape), mode="plan"),
            task_id="tsk_agy_sym",
        )
        assert r_sym.ok is False and r_sym.status == "blocked"

        # 3. extra_dirs outside allowed dirs
        r_extra = app.antigravity_adapter.run_task(
            AntigravityTaskRequest(
                prompt="Check",
                project_dir=str(project_dir),
                extra_dirs=[str(outside)],
                mode="plan",
            ),
            task_id="tsk_agy_extra",
        )
        assert r_extra.ok is False and r_extra.status == "blocked"

        # 4. mode escalation through lower-tier antigravity_plan tool
        esc_obs = app.tool_registry.execute(
            {
                "function": {
                    "name": "antigravity_plan",
                    "arguments": {
                        "prompt": "Try edits",
                        "project_dir": str(project_dir),
                        "mode": "accept-edits",
                    },
                }
            },
            allowed_names={"antigravity_plan"},
            task_id="tsk_agy_esc",
            specialist="antigravity",
        )
        assert esc_obs.status == "failed"
        assert not (project_dir / "edited_by_agy.txt").exists()

        # 5. Missing binary fails safely without crash
        no_bin = AntigravityAdapter(
            app.context.config_manager,
            binary_path=str(tmp_path / "missing_agy"),
            tool_registry=app.tool_registry,
            execution_gateway=app.execution_gateway,
        )
        assert no_bin.inspect_capabilities().available is False
        r_missing = no_bin.run_task(
            AntigravityTaskRequest(prompt="Check", project_dir=str(project_dir), mode="plan")
        )
        assert r_missing.ok is False and r_missing.status == "blocked"

        # 6. Adapter without ExecutionGateway cannot run tasks directly
        raw_reg = ToolRegistry(PolicyManager(app.context.config_manager))
        ungated = AntigravityAdapter(
            app.context.config_manager,
            binary_path=str(stub_bin),
            tool_registry=raw_reg,
        )
        with pytest.raises(RuntimeError, match="ExecutionGateway"):
            ungated.run_task(
                AntigravityTaskRequest(prompt="Check", project_dir=str(project_dir), mode="plan")
            )
    finally:
        app.stop()


def test_antigravity_handles_cli_failure_timeout_and_output_truncation(tmp_path: Path):
    stub_bin = _write_stub_agy(tmp_path)
    app, project_dir = _make_app(tmp_path, binary_path=str(stub_bin))
    try:
        failed = app.antigravity_adapter.run_task(
            AntigravityTaskRequest(prompt="FAIL:simulate", project_dir=str(project_dir), mode="plan"),
            task_id="tsk_agy_fail",
        )
        assert failed.ok is False
        assert failed.status == "failed"
        assert failed.exit_code == 2
        assert "Simulated agy failure" in failed.stderr
        assert failed.evidence_id is not None

        t0 = time.monotonic()
        timed = app.antigravity_adapter.run_task(
            AntigravityTaskRequest(
                prompt="SLEEP:long",
                project_dir=str(project_dir),
                mode="plan",
                timeout_seconds=0.3,
            ),
            task_id="tsk_agy_timeout",
        )
        assert (time.monotonic() - t0) < 2.5
        assert timed.ok is False
        assert timed.status == "timed_out"
        assert timed.evidence_id is not None

        noisy = app.antigravity_adapter.run_task(
            AntigravityTaskRequest(
                prompt="NOISY:output",
                project_dir=str(project_dir),
                mode="plan",
                max_output_bytes=4096,
            ),
            task_id="tsk_agy_noisy",
        )
        assert noisy.ok is True
        assert noisy.stdout_truncated is True
        assert noisy.stderr_truncated is True
        assert len(noisy.stdout.encode("utf-8")) <= 4096
        assert len(noisy.stderr.encode("utf-8")) <= 4096
    finally:
        app.stop()


def test_antigravity_background_cancellation_and_restart_recovery(tmp_path: Path):
    stub_bin = _write_stub_agy(tmp_path)
    db_path = tmp_path / "oros.sqlite3"
    log_dir = tmp_path / "logs"
    agy_sessions = tmp_path / "antigravity_sessions"
    project_dir = tmp_path / "project"
    project_dir.mkdir(parents=True, exist_ok=True)

    app = create_application(
        db_path=db_path,
        log_dir=log_dir,
        legacy_json_path=None,
        recover_on_start=False,
        antigravity_binary=str(stub_bin),
        antigravity_sessions_dir=agy_sessions,
    )
    try:
        app.context.config_manager.update(
            {
                "permissions": {
                    "allowed_project_dirs": [str(project_dir)],
                    "allowed_shell_dirs": [str(project_dir)],
                }
            },
            persist=True,
        )
        bg_task = app.antigravity_adapter.submit_background_task(
            AntigravityTaskRequest(
                prompt="SLEEP:background",
                project_dir=str(project_dir),
                mode="plan",
                timeout_seconds=20.0,
            ),
            conversation_session_id="conv_agy_bg",
        )
        turn = app.conversational_runtime.handle_message(
            "Oi OROS, o Antigravity em background trava a conversa?",
            session_id="conv_agy_bg",
        )
        assert turn.ack_latency_ms < 200.0
        assert turn.intent == "direct"

        assert _wait_until(
            lambda: (
                (t := app.context.tasks.get(bg_task.id)) is not None
                and t.state == TaskState.RUNNING
            ),
            timeout=4.0,
        )
        t_cancel = time.monotonic()
        app.background_runtime.cancel_task(bg_task.id, reason="Cancelamento do teste F26")
        assert _wait_until(
            lambda: (
                (t := app.context.tasks.get(bg_task.id)) is not None
                and t.state == TaskState.CANCELLED
            ),
            timeout=3.0,
        )
        assert (time.monotonic() - t_cancel) < 2.5

        # Queue a persisted recoverable antigravity_task for recovery after restart
        queued_task = Task(
            description="Recovered Antigravity plan",
            origin="test",
            state=TaskState.QUEUED,
            metadata={
                "handler_name": "antigravity_task",
                "recoverable": True,
                "idempotent": True,
                "pausable": True,
                "handler_args": {
                    "request": AntigravityTaskRequest(
                        prompt="Planejar tarefa recuperada",
                        project_dir=str(project_dir),
                        mode="plan",
                    ).model_dump(exclude_none=True),
                },
            },
        )
        app.context.tasks.save(queued_task)
    finally:
        app.stop()

    restarted = create_application(
        db_path=db_path,
        log_dir=log_dir,
        legacy_json_path=None,
        recover_on_start=True,
        antigravity_binary=str(stub_bin),
        antigravity_sessions_dir=agy_sessions,
    )
    try:
        assert _wait_until(
            lambda: (
                (t := restarted.context.tasks.get(queued_task.id)) is not None
                and t.state == TaskState.COMPLETED
            ),
            timeout=5.0,
        )
        recovered = restarted.context.tasks.get(queued_task.id)
        assert recovered is not None
        assert len(recovered.evidences) >= 1
        assert recovered.result is not None
        assert recovered.result["conversation_id"] == "conv_stub_001"
    finally:
        restarted.stop()
