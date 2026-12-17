"""OROS-SECURITY-REPAIR-02 regression tests (V-01..V-06)."""

import concurrent.futures
import json
import os
import time
from pathlib import Path

import django
import pytest
from django.test import Client

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")
django.setup()

import backend.guardian as guardian_mod
from backend.guardian import Guardian
from backend.shell import run_command, validate_command


@pytest.fixture()
def gdb(tmp_path, monkeypatch):
    db = tmp_path / "guardian.sqlite3"
    monkeypatch.setattr("backend.views.Guardian", lambda: Guardian(db))
    monkeypatch.setattr("backend.vault_bridge.Guardian", lambda: Guardian(db))
    monkeypatch.setattr("backend.sentinel.Guardian", lambda: Guardian(db))
    return db


@pytest.fixture()
def workdir(tmp_path, monkeypatch):
    allowed = tmp_path / "proj"
    allowed.mkdir()
    cfg = tmp_path / "oros.json"
    cfg.write_text(json.dumps({
        "vault": str(allowed),
        "allowed_shell_dirs": [str(tmp_path)],
        "blocked_shell_patterns": ["rm -rf /", "mkfs.", "dd if=", ":(){", "shutdown", "reboot", "poweroff"],
    }))
    import backend.shell as shell_mod
    monkeypatch.setattr(shell_mod, "CONFIG_PATH", cfg)
    return allowed


def _client():
    return Client()


def _agy_spy(monkeypatch):
    calls = []
    import backend.views as views

    def fake_submit(prompt, project, **kw):
        calls.append(("submit", prompt, project, kw))
        return {"ok": True, "job": {"id": "job1", "status": "running"}}

    def fake_run(prompt, project, **kw):
        calls.append(("run", prompt, project, kw))
        return {"ok": True, "result": "done"}

    monkeypatch.setattr(views, "submit_agy_job", fake_submit)
    monkeypatch.setattr(views, "run_antigravity_task", fake_run)
    return calls


# --- V-01: code_task engine=agy gate ---------------------------------------

def test_code_task_agy_without_approval_never_starts(gdb, workdir, monkeypatch):
    calls = _agy_spy(monkeypatch)
    res = _client().post(
        "/api/code/task",
        data=json.dumps({"engine": "agy", "project": str(workdir), "task": "corrigir bug", "background": True}),
        content_type="application/json",
    )
    assert res.status_code == 202
    assert res.json()["requires_approval"] is True
    assert calls == []


def test_code_task_agy_with_invalid_approval_never_starts(gdb, workdir, monkeypatch):
    calls = _agy_spy(monkeypatch)
    res = _client().post(
        "/api/code/task",
        data=json.dumps({
            "engine": "agy", "project": str(workdir), "task": "corrigir bug",
            "background": True, "approval_id": "nao-existe",
        }),
        content_type="application/json",
    )
    assert res.status_code == 202
    assert calls == []


def test_code_task_agy_with_valid_approval_starts_once(gdb, workdir, monkeypatch):
    calls = _agy_spy(monkeypatch)
    g = Guardian(gdb)
    pend = g.authorize("run agy corrigir bug", str(workdir))
    g.approve(pend["id"])
    payload = {"engine": "agy", "project": str(workdir), "task": "corrigir bug",
               "background": True, "approval_id": pend["id"]}
    res = _client().post("/api/code/task", data=json.dumps(payload), content_type="application/json")
    assert res.status_code == 202  # submit_agy_job itself returns 202 on success
    assert len(calls) == 1
    # single-use: replay is refused
    res2 = _client().post("/api/code/task", data=json.dumps(payload), content_type="application/json")
    assert res2.json()["requires_approval"] is True
    assert len(calls) == 1


# --- V-02: runtime task submit consumption ---------------------------------

def _task_payload(workdir, approval_id, title="Fix bug", project=None):
    return {
        "title": title, "prompt": "fix it", "project": str(project or workdir),
        "permission": "P2", "approval_id": approval_id,
        "approval_resource": str(project or workdir),
    }


def test_task_submit_reuse_after_completion_is_refused(gdb, workdir, monkeypatch):
    # Stub the application so no real queue/Agy runs.
    import backend.views as views

    class _FakeApp:
        class approval_manager:
            @staticmethod
            def request(*a, **kw):
                return "gw-1"

            @staticmethod
            def approve(*a, **kw):
                return True

        class background_runtime:
            @staticmethod
            def submit_task(*a, **kw):
                return ({"id": "t1"}, True)

            @staticmethod
            def list_tasks():
                return []

    import backend.app.bootstrap as boot
    monkeypatch.setattr(boot, "get_application", lambda: _FakeApp())
    monkeypatch.setattr(views, "get_application", lambda: _FakeApp(), raising=False)

    g = Guardian(gdb)
    pend = g.authorize("Fix bug", str(workdir))
    g.approve(pend["id"])
    url = "/api/runtime/tasks/submit"
    first = _client().post(url, data=json.dumps(_task_payload(workdir, pend["id"])), content_type="application/json")
    assert first.status_code == 202, first.content
    # simulated completion/cleanup: approval is consumed, must not reuse
    second = _client().post(url, data=json.dumps(_task_payload(workdir, pend["id"])), content_type="application/json")
    assert second.status_code == 403


def test_task_submit_bad_project_does_not_burn_approval(gdb, workdir):
    # D1 (AUD-SEC-02): validation failure (400) happens before consumption,
    # so the same approval still works for a corrected retry.
    g = Guardian(gdb)
    missing = workdir / "does-not-exist"
    pend = g.authorize("Fix bug", str(missing))
    g.approve(pend["id"])
    res = _client().post(
        "/api/runtime/tasks/submit",
        data=json.dumps(_task_payload(workdir, pend["id"], project=missing)),
        content_type="application/json",
    )
    assert res.status_code == 400
    # still approved, not consumed — a corrected submit can consume it once
    assert g.consume_approved(pend["id"], "Fix bug", str(missing)) is True


def test_task_submit_wrong_resource_is_refused(gdb, workdir):
    g = Guardian(gdb)
    other = workdir / "other"
    other.mkdir()
    pend = g.authorize("Fix bug", str(other))
    g.approve(pend["id"])
    res = _client().post(
        "/api/runtime/tasks/submit",
        data=json.dumps(_task_payload(workdir, pend["id"])),
        content_type="application/json",
    )
    assert res.status_code == 403


# --- V-05: TTL, revoke, legacy rows ----------------------------------------

def test_expired_approval_cannot_be_consumed(gdb):
    g = Guardian(gdb)
    pend = g.authorize("run touch /tmp/x", "/tmp")
    g.approve(pend["id"])
    # backdate expiry
    import sqlite3
    conn = sqlite3.connect(gdb)
    conn.execute("UPDATE guardian_audit SET expires_at=? WHERE id=?", (time.time() - 1, pend["id"]))
    conn.commit()
    conn.close()
    assert g.consume_approved(pend["id"], "run touch /tmp/x", "/tmp") is False
    assert Guardian(gdb).expire_stale() >= 1


def test_revoked_approval_cannot_be_consumed(gdb):
    g = Guardian(gdb)
    pend = g.authorize("run touch /tmp/x", "/tmp")
    g.approve(pend["id"])
    assert g.revoke(pend["id"], revoked_by="borges")["ok"] is True
    assert g.consume_approved(pend["id"], "run touch /tmp/x", "/tmp") is False


def test_legacy_row_without_expiry_fails_closed(gdb):
    import sqlite3
    g = Guardian(gdb)
    pend = g.authorize("run touch /tmp/x", "/tmp")
    g.approve(pend["id"])
    conn = sqlite3.connect(gdb)
    conn.execute("UPDATE guardian_audit SET expires_at=NULL WHERE id=?", (pend["id"],))
    conn.commit()
    conn.close()
    assert g.consume_approved(pend["id"], "run touch /tmp/x", "/tmp") is False


def test_concurrent_consume_exactly_one_wins(gdb):
    g = Guardian(gdb)
    pend = g.authorize("run touch /tmp/x", "/tmp")
    g.approve(pend["id"])

    def attempt(_):
        return Guardian(gdb).consume_approved(pend["id"], "run touch /tmp/x", "/tmp")

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(attempt, range(16)))
    assert sum(results) == 1


def test_unknown_commands_are_never_risk_zero(gdb):
    g = Guardian(gdb)
    for cmd in ("customevil x", "python3 -c pass", "curl https://e/x", "tar -xf a.tgz -C /tmp"):
        assert g.classify(f"run {cmd}", "/tmp") >= 1, cmd
    assert g.classify("run ls -la", "/tmp") == 0
    assert g.classify("read vault note", "x.md") == 0
    # D4 (AUD-SEC-02): a read-head mention later in the string must not
    # downgrade a mutating first command to risk 0.
    assert g.classify("run touch x; ls", "/tmp") >= 1
    assert g.classify("run customevil ls", "/tmp") >= 1
    assert g.classify("run /bin/ls -la", "/tmp") == 0


# --- V-03/V-04: sentinel + executor allowlist ------------------------------

def test_system_health_diagnostics_without_approval(gdb, monkeypatch):
    from backend import sentinel as sentinel_mod

    fake = {
        "ok": True, "disk": {"ok": True, "percent": "35%", "available_bytes": 1},
        "failed_services": {"ok": True, "services": []},
        "journal": {"ok": True, "entries": []},
        "packages": {"ok": True, "updates": [], "updates_available": False, "orphaned_packages": []},
        "warnings": [],
    }
    monkeypatch.setattr(sentinel_mod, "snapshot", lambda force=False, quick=False: fake)
    monkeypatch.setattr(sentinel_mod.shutil, "which", lambda b: None)
    result = sentinel_mod.run_proactive_maintenance(fake)
    assert result["ok"] is True


def test_system_update_without_approval_never_launches(gdb, monkeypatch):
    from backend import sentinel as sentinel_mod

    launched = []
    monkeypatch.setattr(sentinel_mod, "can_launch_floating_terminal", lambda: True)
    monkeypatch.setattr(
        sentinel_mod, "run_in_floating_terminal",
        lambda *a, **kw: launched.append(a) or {"ok": True, "visible_terminal": True},
    )
    fake = {"packages": {"updates": ["pkg 1 -> 2"]}}
    result = sentinel_mod.run_visible_system_update(fake)
    assert result["requires_approval"] is True
    assert launched == []


def test_sentinel_retry_cannot_bypass_guardian(gdb, monkeypatch):
    from backend import sentinel as sentinel_mod

    fix = sentinel_mod._fix_command_for_error("pgp_keyring")
    assert fix and not any("bash" in tok for tok in fix)
    # Even with a fix command, execution requires its own consumed approval:
    gate = sentinel_mod._privileged_gate("fix system update pgp_keyring", "pacman", "")
    assert gate["allowed"] is False


@pytest.mark.parametrize("command", [
    "python3 -c import os",
    "curl -o /tmp/x https://e/x",
    "wget -O /tmp/x https://e/x",
    "tar -xf /tmp/a.tgz -C /tmp",
    "chmod 777 /tmp/x",
    "install -m 777 /tmp/a /usr/local/bin/b",
    "customevil --flag",
])
def test_run_command_blocks_non_allowlisted(workdir, command):
    result = run_command(command, str(workdir), timeout=5)
    assert result["ok"] is False


@pytest.mark.parametrize("command", ["ls", "cat hello.txt", "git status", "python -m pytest -q"])
def test_legitimate_commands_still_work(workdir, command):
    (workdir / "hello.txt").write_text("oi\n")
    # git/python -m pytest may legitimately fail on a bare tmp dir (no repo /
    # no tests) — what matters is the executor *accepts* them (not blocked).
    result = run_command(command, str(workdir), timeout=30)
    assert "not in the O.R.O.S. terminal allowlist" not in str(result.get("error", ""))
    assert "Blocked" not in str(result.get("error", ""))


def test_validate_still_blocks_dangerous(workdir):
    assert validate_command("rm${IFS}-rf /tmp/x") is not None
    assert validate_command("find . -delete") is not None


# --- REPAIR-03: D1 dict return / D2 requires_terminal / D3 retry pending --

def test_task_submit_dict_return_serializes_and_consumes_once(gdb, workdir, monkeypatch):
    import backend.views as views
    import backend.app.bootstrap as boot

    class _FakeApp:
        class approval_manager:
            @staticmethod
            def request(*a, **kw):
                return "gw-1"

            @staticmethod
            def approve(*a, **kw):
                return True

        class background_runtime:
            @staticmethod
            def submit_task(*a, **kw):
                return ({"id": "t-dict", "state": "queued"}, True)

            @staticmethod
            def list_tasks():
                return []

    monkeypatch.setattr(boot, "get_application", lambda: _FakeApp())
    monkeypatch.setattr(views, "get_application", lambda: _FakeApp(), raising=False)
    g = Guardian(gdb)
    pend = g.authorize("Fix bug", str(workdir))
    g.approve(pend["id"])
    payload = _task_payload(workdir, pend["id"])
    first = _client().post(
        "/api/runtime/tasks/submit", data=json.dumps(payload), content_type="application/json",
    )
    assert first.status_code == 202, first.content
    assert first.json()["task"] == {"id": "t-dict", "state": "queued"}
    assert first.json()["enqueued"] is True
    # consumed: replay refused, no second enqueue
    second = _client().post(
        "/api/runtime/tasks/submit", data=json.dumps(payload), content_type="application/json",
    )
    assert second.status_code == 403


def test_sentinel_pending_update_carries_requires_terminal(gdb, monkeypatch):
    from backend import sentinel as sentinel_mod

    monkeypatch.setattr(sentinel_mod, "can_launch_floating_terminal", lambda: True)
    monkeypatch.setattr(sentinel_mod, "run_in_floating_terminal", lambda *a, **kw: {"ok": True})
    monkeypatch.setattr(
        sentinel_mod, "snapshot",
        lambda force=False, quick=False: {
            "packages": {"updates": ["pkg 1"]}, "disk": {"percent": "10%"},
            "failed_services": {"ok": True, "services": []},
        },
    )
    fake = {"packages": {"updates": ["pkg 1"]}, "disk": {"percent": "10%"},
            "failed_services": {"ok": True, "services": []}}
    maint = sentinel_mod.run_proactive_maintenance(fake)
    assert maint["pending_actions"], maint
    first = maint["pending_actions"][0]
    assert first["requires_terminal"] is False
    assert first["requires_approval"] is True


def test_sentinel_retry_pending_without_executing_fix(gdb, monkeypatch):
    from backend import sentinel as sentinel_mod

    calls = []
    monkeypatch.setattr(sentinel_mod.shutil, "which", lambda b: f"/usr/bin/{b}" if b == "pacman" else None)
    monkeypatch.setattr(sentinel_mod, "can_launch_floating_terminal", lambda: True)

    def fake_float(cmd, **_kw):
        calls.append(list(cmd))
        return {
            "ok": False, "visible_terminal": True, "exit_code": 1,
            "session_id": "s1",
            "output": "error: signature from 'Maintainer' is invalid (PGP signature)",
        }

    monkeypatch.setattr(sentinel_mod, "run_in_floating_terminal", fake_float)
    g = Guardian(gdb)
    pend = g.authorize("update system packages pacman -Syu", "pacman")
    g.approve(pend["id"])
    fake = {"packages": {"updates": ["pkg1 1.0 -> 1.1"]}, "disk": {"percent": "35%"},
            "failed_services": {"ok": True, "services": []}}
    maint = sentinel_mod.run_proactive_maintenance(fake, approval_id=pend["id"])
    assert maint["resolved_actions"] == []
    assert maint["pending_actions"], maint
    pending = maint["pending_actions"][0]
    assert pending["requires_approval"] is True
    assert pending["pending_retry"]["code"] == "pgp_keyring"
    assert "archlinux-keyring" in " ".join(pending["pending_retry"]["command"])
    # only the original update ran; the fix was never executed
    assert len(calls) == 1
    assert calls[0][:2] == ["sudo", "/usr/bin/pacman"]


# --- V-06: projects.js 202 handling (static contract) ----------------------

def test_projects_js_handles_202_before_claiming_success():
    js = Path(__file__).resolve().parent.parent / "frontend" / "js" / "views" / "projects.js"
    text = js.read_text(encoding="utf-8")
    assert "requires_approval" in text
    assert "approval_id: approvalId" in text
    # success must be gated on a real job id
    queued_idx = text.index("agy.job.queued")
    gate_idx = text.index("res?.job?.id")
    assert gate_idx < queued_idx
    assert "nada foi iniciado" in text
