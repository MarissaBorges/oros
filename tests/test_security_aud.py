"""AUD-01/02/03 regression tests: approval, origin, and shell bypasses."""

import json
import os
from pathlib import Path

import django
import pytest
from django.test import Client, RequestFactory

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")
django.setup()

from backend.guardian import Guardian
from backend.remote_access import RemoteAccessMiddleware
from backend.shell import run_command, validate_command


@pytest.fixture()
def guardian(tmp_path, monkeypatch) -> Guardian:
    db = tmp_path / "guardian.sqlite3"
    monkeypatch.setattr("backend.views.Guardian", lambda: Guardian(db))
    monkeypatch.setattr("backend.vault_bridge.Guardian", lambda: Guardian(db))
    return Guardian(db)


@pytest.fixture()
def workdir(tmp_path, monkeypatch) -> Path:
    allowed = tmp_path / "proj"
    allowed.mkdir()
    # shell.load_config reads config/oros.json (fixed allowlist); point it at
    # a tmp config so tests can prove execution inside an allowed dir.
    cfg = tmp_path / "oros.json"
    cfg.write_text(json.dumps({
        "vault": str(allowed),
        "allowed_shell_dirs": [str(tmp_path)],
        "blocked_shell_patterns": ["rm -rf /", "mkfs.", "dd if=", ":(){", "shutdown", "reboot", "poweroff"],
    }))
    import backend.shell as shell_mod
    monkeypatch.setattr(shell_mod, "CONFIG_PATH", cfg)
    return allowed


def _client(host="testserver"):
    c = Client()
    c.defaults["HTTP_HOST"] = host
    return c


# --- AUD-01: client can never approve its own action -----------------------

def test_terminal_approved_flag_is_ignored(tmp_path, guardian, workdir):
    marker = workdir / "pwned.txt"
    res = _client().post(
        "/api/terminal/run",
        data=json.dumps({"command": f"touch {marker}", "working_dir": str(workdir), "approved": True}),
        content_type="application/json",
    )
    assert res.status_code == 202
    assert res.json()["requires_approval"] is True
    assert not marker.exists()


def test_terminal_approval_id_for_other_action_is_rejected(tmp_path, guardian, workdir):
    pending = guardian.authorize("run touch /tmp/other", str(workdir))
    guardian.approve(pending["id"])
    res = _client().post(
        "/api/terminal/run",
        data=json.dumps({
            "command": f"touch {workdir}/pwned.txt",
            "working_dir": str(workdir),
            "approval_id": pending["id"],
        }),
        content_type="application/json",
    )
    assert res.status_code == 202
    assert not (workdir / "pwned.txt").exists()


def test_terminal_approval_is_single_use(tmp_path, guardian, workdir):
    cmd = f"touch {workdir}/pwned.txt"
    pending = guardian.authorize(f"run {cmd}", str(workdir))
    guardian.approve(pending["id"])
    payload = json.dumps({"command": cmd, "working_dir": str(workdir), "approval_id": pending["id"]})
    first = _client().post("/api/terminal/run", data=payload, content_type="application/json")
    assert first.status_code == 200, first.content
    assert (workdir / "pwned.txt").exists()
    second = _client().post("/api/terminal/run", data=payload, content_type="application/json")
    assert second.status_code == 202


def test_guardian_create_endpoint_cannot_self_approve(tmp_path, guardian):
    res = _client().post(
        "/api/guardian",
        data=json.dumps({"action": "run rm -rf /home/borges/dev/oros", "resource": "/home/borges/dev", "approved": True}),
        content_type="application/json",
    )
    assert res.status_code == 200
    body = res.json()
    assert body["allowed"] is False
    assert body["status"] == "pending"


def test_vault_delete_approved_query_param_is_ignored(tmp_path, guardian, monkeypatch):
    vault = tmp_path / "vault"
    (vault / "00 Entrada").mkdir(parents=True)
    (vault / "00 Entrada" / "Nota.md").write_text("# x\n")
    monkeypatch.setenv("OROS_VAULT_PATH", str(vault))
    res = _client().delete("/api/vault/note?path=00%20Entrada/Nota.md&approved=1")
    assert res.status_code == 202
    assert (vault / "00 Entrada" / "Nota.md").exists()


# --- AUD-02: loopback still requires same origin ---------------------------

def test_loopback_cross_origin_post_is_403():
    factory = RequestFactory()
    seen = []
    mw = RemoteAccessMiddleware(lambda req: seen.append(req) or _ok())
    req = factory.post(
        "/api/terminal/run",
        data='{"command":"whoami"}',
        content_type="text/plain",
        HTTP_HOST="127.0.0.1:8000",
        HTTP_ORIGIN="https://evil.example",
        REMOTE_ADDR="127.0.0.1",
    )
    res = mw(req)
    assert res.status_code == 403
    assert seen == []


def test_loopback_same_origin_and_no_origin_pass():
    factory = RequestFactory()
    mw = RemoteAccessMiddleware(lambda req: _ok())
    for extra in ({"HTTP_ORIGIN": "http://127.0.0.1:8000"}, {}):
        req = factory.post(
            "/api/status",
            data="{}",
            content_type="application/json",
            HTTP_HOST="127.0.0.1:8000",
            REMOTE_ADDR="127.0.0.1",
            **extra,
        )
        assert mw(req).status_code == 200


def test_loopback_cross_origin_via_client_is_403(guardian):
    res = _client().post(
        "/api/terminal/run",
        data=json.dumps({"command": "whoami"}),
        content_type="text/plain",
        HTTP_ORIGIN="https://evil.example",
    )
    assert res.status_code == 403


def _ok():
    from django.http import JsonResponse
    return JsonResponse({"ok": True})


# --- AUD-03: spelling bypasses never execute -------------------------------

BLOCKED = [
    "rm${IFS}-rf /home/borges/dev/oros",
    "find /home/borges/dev -delete",
    "find . -exec rm {} +",
    "shred /home/borges/dev/oros/README.md",
    "dd if=/dev/zero of=/tmp/x",
    "shutdown now",
    "mkfs.ext4 /dev/sda1",
    "git push origin main",
    "sudo rm -rf /tmp/x",
    "echo hi;touch /tmp/pwned-aud03",
    "echo hi && touch /tmp/pwned-aud03",
    "echo hi | touch /tmp/pwned-aud03",
]


@pytest.mark.parametrize("command", BLOCKED)
def test_shell_blocklist_bypasses(command):
    assert validate_command(command) is not None, command


@pytest.mark.parametrize("command", BLOCKED)
def test_run_command_never_executes_blocked(workdir, command):
    result = run_command(command, str(workdir), timeout=5)
    assert result["ok"] is False


def test_shell_chaining_is_refused_by_run_command(workdir):
    marker = workdir / "pwned.txt"
    result = run_command(f"echo hi;touch {marker}", str(workdir), timeout=5)
    assert result["ok"] is False
    assert not marker.exists()
    result = run_command("bash -lc 'touch " + str(marker) + "'", str(workdir), timeout=5)
    assert result["ok"] is False
    assert not marker.exists()


def test_guardian_classify_catches_bypass_spellings():
    g = Guardian.__new__(Guardian)
    for action in (
        "run find /x -delete",
        "run shred /x",
        "run trash-put /x",
        "run rm${IFS}-rf /x",
    ):
        assert g.classify(action) == 2, action


def test_read_only_command_still_runs(workdir):
    (workdir / "hello.txt").write_text("oi\n")
    result = run_command("cat hello.txt", str(workdir), timeout=10)
    assert result["ok"] is True, result
    assert "oi" in result["stdout"]
