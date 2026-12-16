"""Tests for unified command policy, dangerous flag enforcement, and Guard rules."""

from __future__ import annotations

import os
import time
from pathlib import Path

import django
import pytest

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")
django.setup()

from backend.app.bootstrap import create_application
from backend.config.schema import GuardCommandRule
from backend.contracts.policies import PermissionLevel
from backend.guardian import Guardian
from backend.shell import validate_command
from backend.tools.terminal.command_executor import CommandRequest, CommandValidationError


@pytest.mark.parametrize(
    "command",
    [
        "rg --pre cat foo.txt",
        "rg --pre=/bin/sh foo.txt",
        "rg --pre-glob=*.py foo",
        "wc --files0-from=/etc/passwd",
        "tail --pid=1 -f foo.txt",
        "git -ccore.sshCommand=id status",
    ],
)
def test_dangerous_read_and_git_flags_blocked_everywhere(tmp_path: Path, command: str) -> None:
    assert validate_command(command, working_dir=str(tmp_path)) is not None

    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        recover_on_start=False,
    )
    try:
        app.context.config_manager.update(
            {"permissions": {"allowed_shell_dirs": [str(tmp_path)]}}
        )
        parts = command.split()
        with pytest.raises(CommandValidationError):
            app.command_executor.classify_and_validate(
                CommandRequest(command=parts[0], args=parts[1:], working_dir=str(tmp_path))
            )
    finally:
        app.stop()


@pytest.mark.parametrize(
    ("cmd", "args"),
    [
        ("pytest", ["-q"]),
        ("python3", ["-m", "pytest", "-q"]),
        ("python3", ["script.py"]),
        ("uv", ["pip", "list"]),
    ],
)
def test_interpreters_and_test_runners_never_auto_p0(tmp_path: Path, cmd: str, args: list[str]) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "script.py").write_text("print('ok')\n", encoding="utf-8")
    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        recover_on_start=False,
    )
    try:
        app.context.config_manager.update(
            {"permissions": {"allowed_shell_dirs": [str(ws)]}}
        )
        classification = app.command_executor.classify_and_validate(
            CommandRequest(command=cmd, args=args, working_dir=str(ws))
        )
        assert classification.permission >= PermissionLevel.P2

        rep = app.terminal_specialist.run(cmd, args, working_dir=str(ws), task_id="tsk_interp")
        assert rep.ok is False
        assert rep.status == "awaiting_approval"
        assert rep.requires_approval is True
    finally:
        app.stop()


@pytest.mark.parametrize(
    ("pattern", "match"),
    [
        ("curl https://example.com", "prefix"),
        ("bash", "executable"),
        ("sudo ls", "prefix"),
        ("rm -rf /tmp/x", "prefix"),
        ("python3", "executable"),
        ("pytest", "executable"),
        ("python3 -c 'print(1)'", "prefix"),
        ("rg --pre /bin/sh foo", "prefix"),
        ("echo hi; whoami", "prefix"),
    ],
)
def test_unsafe_or_non_allowlisted_trusted_rules_rejected(pattern: str, match: str) -> None:
    with pytest.raises(ValueError):
        GuardCommandRule(mode="trusted", pattern=pattern, match=match)


def test_trusted_rule_keeps_intrinsic_permission_and_blocked_wins(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "ok.py").write_text("print('trusted-ok')\n", encoding="utf-8")
    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        recover_on_start=False,
    )
    try:
        app.context.config_manager.update(
            {
                "permissions": {
                    "allowed_shell_dirs": [str(ws)],
                    "command_rules": [
                        {
                            "id": "rule_trust_ok",
                            "mode": "trusted",
                            "pattern": "python3 ok.py",
                            "match": "exact",
                            "allowed_dirs": [str(ws)],
                        },
                        {
                            "id": "rule_block_mv",
                            "mode": "blocked",
                            "pattern": "mv",
                            "match": "executable",
                        },
                        {
                            "id": "rule_req_ls",
                            "mode": "require_approval",
                            "pattern": "ls",
                            "match": "executable",
                        },
                    ],
                }
            }
        )
        cls_ok = app.command_executor.classify_and_validate(
            CommandRequest(command="python3", args=["ok.py"], working_dir=str(ws))
        )
        # Intrinsic risk remains P2 even when trusted rule allows execution.
        assert cls_ok.permission == PermissionLevel.P2

        rep_ok = app.terminal_specialist.run("python3", ["ok.py"], working_dir=str(ws), task_id="tsk_tr")
        assert rep_ok.ok is True
        assert rep_ok.permission == "P2"
        assert "trusted-ok" in rep_ok.stdout

        # Blocked rule beats everything
        rep_blk = app.terminal_specialist.run("mv", ["ok.py", "b.py"], working_dir=str(ws), task_id="tsk_blk")
        assert rep_blk.ok is False
        assert rep_blk.status == "blocked"

        # require_approval overrides P0 default
        rep_req = app.terminal_specialist.run("ls", [], working_dir=str(ws), task_id="tsk_req")
        assert rep_req.ok is False
        assert rep_req.status == "awaiting_approval"
    finally:
        app.stop()


def test_guardian_pending_expires_stale_rows(tmp_path: Path) -> None:
    g = Guardian(tmp_path / "guardian.sqlite3")
    pend = g.authorize("write vault note", "00 Entrada/Test.md")
    assert len(g.pending()) == 1
    conn = g._connection()
    conn.execute("UPDATE guardian_audit SET expires_at = ? WHERE id = ?", (time.time() - 5, pend["id"]))
    conn.commit()
    conn.close()
    assert g.pending() == []
    assert g.get(pend["id"])["status"] == "expired"
