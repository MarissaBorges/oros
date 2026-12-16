"""End-to-end validation suite for OROS-TASK-LIFECYCLE-01 acceptance criteria."""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import django
import httpx
import pytest
from django.test import Client

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")
django.setup()

from backend.app import bootstrap
from backend.app.bootstrap import create_application
from backend.config.schema import GuardCommandRule
from backend.contracts.events import StandardEventType
from backend.contracts.policies import PermissionLevel
from backend.contracts.tasks import TaskState
from backend.contracts.voice import AsrEvent, AsrEventType
from backend.guardian import Guardian
from backend.infrastructure.models import LocalModelProvider
from backend.runtime.background import task_approval_lifecycle as lifecycle
from backend.speech.realtime import VoiceEventDispatcher, VoiceProfileManager, VoiceTurnManager
from backend.tools.terminal.command_executor import CommandExecutionResult, CommandRequest, CommandValidationError

_REPO_ROOT = str(Path(__file__).resolve().parents[2])


def _init_chat_db(path: Path) -> int:
    conn = sqlite3.connect(str(path))
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            project TEXT NOT NULL DEFAULT 'oros',
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id INTEGER NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            payload TEXT NOT NULL DEFAULT '{}',
            created_at REAL NOT NULL
        );
        """
    )
    now = time.time()
    cur = conn.execute(
        "INSERT INTO conversations(title, project, created_at, updated_at) VALUES(?,?,?,?)",
        ("Teste E2E", "oros", now, now),
    )
    cid = int(cur.lastrowid)
    conn.commit()
    conn.close()
    return cid


def _setup_env(tmp_path: Path, monkeypatch, *, start_worker: bool = True):
    import backend.guardian as guardian_mod
    import backend.shell as shell_mod
    import backend.views as views_mod

    db_path = tmp_path / "oros.sqlite3"
    guard_db = tmp_path / "guardian.sqlite3"
    chat_db = tmp_path / "chat-history.sqlite3"
    config_file = tmp_path / "config.json"
    config_file.write_text("{}", encoding="utf-8")

    monkeypatch.setattr(guardian_mod, "AUDIT_DB", guard_db)
    monkeypatch.setattr(shell_mod, "CONFIG_PATH", config_file)
    monkeypatch.setattr(views_mod, "CHAT_DB", chat_db)
    monkeypatch.setattr(lifecycle, "_NOTIFIED_TASK_IDS", set())

    app = create_application(
        db_path=db_path,
        log_dir=tmp_path / "logs",
        legacy_json_path=config_file,
        auto_start=start_worker,
        recover_on_start=False,
    )
    if not start_worker:
        app.migration_runner.apply_pending()
        app.context.config_manager.attach_repository(app.context.configs)
    monkeypatch.setattr(bootstrap, "_APP_SINGLETON", app)
    return app, guard_db, chat_db


def test_e2e_approve_executes_with_evidence_and_returns_to_origin_chat(tmp_path: Path, monkeypatch) -> None:
    app, _, chat_db = _setup_env(tmp_path, monkeypatch, start_worker=True)
    cid = _init_chat_db(chat_db)
    executed_commands: list[str] = []

    def _fake_terminal_exec(req: CommandRequest, **_kw) -> CommandExecutionResult:
        executed_commands.append(f"{req.command} {' '.join(req.args)}".strip())
        return CommandExecutionResult(
            ok=True,
            status="completed",
            command=req.command,
            args=list(req.args),
            working_dir=str(req.working_dir or _REPO_ROOT),
            exit_code=0,
            stdout="working tree clean",
            stderr="",
        )

    monkeypatch.setattr(app.command_executor, "execute", _fake_terminal_exec)
    try:
        # 1. Request P2 operation (like chat / desktop / shell tool) -> Task(AWAITING_APPROVAL) + pending Guardian
        auth = lifecycle.request_task_approval(
            action="run git add README.md",
            resource="git",
            handler_name="terminal_command",
            handler_args={
                "command": "git",
                "args": ["add", "README.md"],
                "working_dir": _REPO_ROOT,
            },
            origin="chat",
            title="Preparar README no git",
            conversation_id=cid,
            app=app,
        )
        assert auth["allowed"] is False
        assert auth["status"] == "pending"
        task_id = auth["task_id"]
        approval_id = auth["id"]

        pending_task = app.context.tasks.get(task_id)
        assert pending_task is not None
        assert pending_task.state == TaskState.AWAITING_APPROVAL

        # Deduplicated repeated request returns the same pending Task & Guardian ID
        dup = lifecycle.request_task_approval(
            action="run git add README.md",
            resource="git",
            handler_name="terminal_command",
            handler_args={"command": "git", "args": ["add", "README.md"], "working_dir": _REPO_ROOT},
            origin="chat",
            title="Preparar README no git",
            conversation_id=cid,
            app=app,
        )
        assert dup["id"] == approval_id
        assert dup["task_id"] == task_id

        # 2. Approve in Tasks UI endpoint (/api/guardian/<id>/approve with execute=True)
        client = Client()
        resp = client.post(
            f"/api/guardian/{approval_id}/approve",
            data=json.dumps({"execute": True, "approved_by": "operator"}),
            content_type="application/json",
        )
        assert resp.status_code == 200, resp.content.decode()
        body = resp.json()
        assert body["ok"] is True
        assert body["enqueued"] is True

        # Wait up to 4s for BackgroundExecutionRuntime to run & emit completion event
        deadline = time.monotonic() + 4.0
        final_task = None
        while time.monotonic() < deadline:
            t = app.context.tasks.get(task_id)
            if t is not None and t.state in {TaskState.COMPLETED, TaskState.FAILED}:
                final_task = t
                break
            time.sleep(0.05)

        assert final_task is not None
        assert final_task.state == TaskState.COMPLETED
        assert executed_commands == ["git add README.md"]
        assert len(final_task.evidences) >= 1

        # 3. Verify result returned to originating conversation without re-running prompt
        time.sleep(0.1)
        conn = sqlite3.connect(str(chat_db))
        msgs = conn.execute(
            "SELECT role, content, payload FROM messages WHERE conversation_id = ?",
            (cid,),
        ).fetchall()
        conn.close()
        assert len(msgs) == 1
        assert msgs[0][0] == "assistant"
        assert task_id in msgs[0][1]
        assert json.loads(msgs[0][2])["origin_task_completion"] is True
    finally:
        app.stop()


def test_e2e_concurrent_approvals_do_not_execute_twice(tmp_path: Path, monkeypatch) -> None:
    app, _, _ = _setup_env(tmp_path, monkeypatch, start_worker=True)
    exec_count = 0
    exec_lock = threading.Lock()

    def _fake_terminal_exec(req: CommandRequest, **_kw) -> CommandExecutionResult:
        nonlocal exec_count
        with exec_lock:
            exec_count += 1
        return CommandExecutionResult(
            ok=True,
            status="completed",
            command=req.command,
            args=list(req.args),
            working_dir=str(req.working_dir or _REPO_ROOT),
            exit_code=0,
            stdout="done",
            stderr="",
        )

    monkeypatch.setattr(app.command_executor, "execute", _fake_terminal_exec)
    try:
        auth = lifecycle.request_task_approval(
            action="run git add README.md",
            resource="git",
            handler_name="terminal_command",
            handler_args={"command": "git", "args": ["add", "README.md"], "working_dir": _REPO_ROOT},
            origin="desktop",
            title="Concurrent git add",
            app=app,
        )
        aid = auth["id"]

        def _hit():
            return lifecycle.approve_and_enqueue_task(aid, execute=True, app=app)

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: _hit(), range(4)))

        ok_codes = [code for _, code in results if code == 200]
        assert len(ok_codes) == 1

        deadline = time.monotonic() + 4.0
        while time.monotonic() < deadline:
            t = app.context.tasks.get(auth["task_id"])
            if t is not None and t.state == TaskState.COMPLETED:
                break
            time.sleep(0.05)

        assert exec_count == 1
    finally:
        app.stop()


def test_e2e_expired_rejected_revoked_and_tampered_args_block_execution(tmp_path: Path, monkeypatch) -> None:
    app, guard_db, _ = _setup_env(tmp_path, monkeypatch, start_worker=False)
    exec_calls = 0

    def _fake_terminal_exec(req: CommandRequest, **_kw) -> CommandExecutionResult:
        nonlocal exec_calls
        exec_calls += 1
        return CommandExecutionResult(
            ok=True,
            status="completed",
            command=req.command,
            args=list(req.args),
            working_dir=str(req.working_dir or _REPO_ROOT),
            exit_code=0,
            stdout="should never run",
            stderr="",
        )

    monkeypatch.setattr(app.command_executor, "execute", _fake_terminal_exec)
    try:
        # 1. Expired approval
        a_exp = lifecycle.request_task_approval(
            action="run git add a.txt",
            resource="git",
            handler_name="terminal_command",
            handler_args={"command": "git", "args": ["add", "a.txt"], "working_dir": _REPO_ROOT},
            origin="terminal",
            app=app,
        )
        conn = sqlite3.connect(str(guard_db))
        conn.execute("UPDATE guardian_audit SET expires_at = ? WHERE id = ?", (time.time() - 60, a_exp["id"]))
        conn.commit()
        conn.close()
        body, status = lifecycle.approve_and_enqueue_task(a_exp["id"], execute=True, app=app)
        assert status >= 400
        assert body["ok"] is False

        # 2. Rejected approval
        a_rej = lifecycle.request_task_approval(
            action="run git add b.txt",
            resource="git",
            handler_name="terminal_command",
            handler_args={"command": "git", "args": ["add", "b.txt"], "working_dir": _REPO_ROOT},
            origin="chat",
            app=app,
        )
        rej_body, rej_code = lifecycle.reject_or_revoke_task_approval(a_rej["id"], action_type="reject", app=app)
        assert rej_code == 200
        assert rej_body["status"] == "rejected"
        assert app.context.tasks.get(a_rej["task_id"]).state == TaskState.CANCELLED
        body2, status2 = lifecycle.approve_and_enqueue_task(a_rej["id"], execute=True, app=app)
        assert status2 >= 400
        assert body2["ok"] is False

        # 3. Revoked approval (approve without execute -> revoke -> attempt consume/execute)
        a_rev = lifecycle.request_task_approval(
            action="run git add c.txt",
            resource="git",
            handler_name="terminal_command",
            handler_args={"command": "git", "args": ["add", "c.txt"], "working_dir": _REPO_ROOT},
            origin="sentinel",
            app=app,
        )
        _, code_pre = lifecycle.approve_and_enqueue_task(a_rev["id"], execute=False, app=app)
        assert code_pre == 200
        rev_body, rev_code = lifecycle.reject_or_revoke_task_approval(a_rev["id"], action_type="revoke", app=app)
        assert rev_code == 200
        assert rev_body["status"] == "revoked"
        assert Guardian().consume_approved(a_rev["id"], "run git add c.txt", "git") is False

        # 4. Tampered arguments invalidate bound authorization
        a_tamper = lifecycle.request_task_approval(
            action="run git add safe.txt",
            resource="git",
            handler_name="terminal_command",
            handler_args={"command": "git", "args": ["add", "safe.txt"], "working_dir": _REPO_ROOT},
            origin="chat",
            app=app,
        )
        task_obj = app.context.tasks.get(a_tamper["task_id"])
        assert task_obj is not None
        tampered_metadata = dict(task_obj.metadata)
        tampered_args = dict(tampered_metadata["handler_args"])
        tampered_args["args"] = ["add", "/etc/shadow"]
        tampered_metadata["handler_args"] = tampered_args
        app.context.tasks.update_metadata(task_obj.id, tampered_metadata)

        body_t, status_t = lifecycle.approve_and_enqueue_task(a_tamper["id"], execute=True, app=app)
        assert status_t == 403
        assert body_t["ok"] is False
        assert exec_calls == 0
    finally:
        app.stop()


def test_e2e_enqueue_failure_rolls_back_and_recovery_reconciles_expired(tmp_path: Path, monkeypatch) -> None:
    app, guard_db, _ = _setup_env(tmp_path, monkeypatch, start_worker=False)
    try:
        # Enqueue failure refunds Guardian + reverts Task back to AWAITING_APPROVAL
        auth = lifecycle.request_task_approval(
            action="run git add d.txt",
            resource="git",
            handler_name="terminal_command",
            handler_args={"command": "git", "args": ["add", "d.txt"], "working_dir": _REPO_ROOT},
            origin="chat",
            app=app,
        )
        monkeypatch.setattr(
            app.background_runtime,
            "enqueue_approved_task",
            lambda _tid, **_kw: (_ for _ in ()).throw(RuntimeError("queue unavailable")),
        )
        body, code = lifecycle.approve_and_enqueue_task(auth["id"], execute=True, app=app)
        assert code == 409
        assert body["ok"] is False
        assert app.context.tasks.get(auth["task_id"]).state == TaskState.AWAITING_APPROVAL
        row = Guardian().get(auth["id"])
        assert row is not None and row["status"] == "approved"

        # Expired row in Guardian reconciles dangling AWAITING_APPROVAL Task to CANCELLED during recovery
        conn = sqlite3.connect(str(guard_db))
        conn.execute("UPDATE guardian_audit SET expires_at = ? WHERE id = ?", (time.time() - 120, auth["id"]))
        conn.commit()
        conn.close()
        reconciled = app.background_runtime.reconcile_pending_approvals()
        assert len(reconciled) >= 1
        assert app.context.tasks.get(auth["task_id"]).state == TaskState.CANCELLED
    finally:
        app.stop()


def test_e2e_trusted_rules_never_bypass_immutable_blocks_or_lower_p0(tmp_path: Path, monkeypatch) -> None:
    app, _, _ = _setup_env(tmp_path, monkeypatch, start_worker=False)
    client = Client()
    try:
        # API rejects trusted rule for interpreter & immutable blocked command
        r_py = client.post(
            "/api/guardian/rules",
            data=json.dumps({"mode": "trusted", "match": "executable", "pattern": "python3"}),
            content_type="application/json",
        )
        assert r_py.status_code == 400

        r_rm = client.post(
            "/api/guardian/rules",
            data=json.dumps({"mode": "trusted", "match": "prefix", "pattern": "rm -rf /"}),
            content_type="application/json",
        )
        assert r_rm.status_code == 400

        # Valid allowlisted trusted rule works WITHOUT lowering intrinsic PermissionLevel P2 -> P0
        r_ok = client.post(
            "/api/guardian/rules",
            data=json.dumps({"mode": "trusted", "match": "prefix", "pattern": "git add"}),
            content_type="application/json",
        )
        assert r_ok.status_code == 201, r_ok.content.decode()
        cls = app.command_executor.classify_and_validate(
            CommandRequest(command="git", args=["add", "README.md"], working_dir=_REPO_ROOT)
        )
        assert cls.permission == PermissionLevel.P2  # intrinsic risk preserved!

        # Even if tampered rule sits in config directly, immutable block still wins
        app.context.config_manager.update(
            {
                "permissions": {
                    "command_rules": [
                        GuardCommandRule(
                            id="tampered-block-bypass",
                            mode="trusted",
                            match="prefix",
                            pattern="rg",
                        ).model_dump()
                    ]
                }
            }
        )
        with pytest.raises((PermissionError, CommandValidationError)):
            app.command_executor.classify_and_validate(
                CommandRequest(command="rg", args=["--pre=cat", "foo", "."], working_dir=_REPO_ROOT)
            )
    finally:
        app.stop()


def test_e2e_voice_turn_manager_option_3a_preserves_fast_path_and_routes_operational(tmp_path: Path, monkeypatch) -> None:
    app, _, _ = _setup_env(tmp_path, monkeypatch, start_worker=False)
    try:
        stream_calls: list[str] = []
        orch_calls: list[tuple[str, str]] = []

        def _fake_ollama(request: httpx.Request) -> httpx.Response:
            stream_calls.append(request.url.path)
            lines = [
                json.dumps({"model": "qwen2.5:3b", "message": {"role": "assistant", "content": "Tudo certo."}, "done": False}),
                json.dumps({"model": "qwen2.5:3b", "message": {"role": "assistant", "content": ""}, "done": True}),
            ]
            return httpx.Response(200, content=("\n".join(lines) + "\n").encode("utf-8"), headers={"Content-Type": "application/x-ndjson"})

        app.inference_runtime.provider = LocalModelProvider(
            app.context.config_manager,
            client=httpx.Client(base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(_fake_ollama)),
        )
        app.inference_runtime.providers["local"] = app.inference_runtime.provider

        def _fake_orchestrator(question, **kwargs):
            orch_calls.append((question, kwargs.get("origin", "")))
            return {
                "answer": "Solicitação registrada para aprovação em Tasks.",
                "pending_approvals": [{"id": "apr_voice_1", "task_id": "tsk_v1", "action": "restart dunst"}],
                "tools_used": [{"name": "run_shell", "ok": False}],
                "model": "orchestrator",
                "latency_ms": 5,
            }

        import backend.orchestrator as orch_mod
        monkeypatch.setattr(orch_mod, "run_orchestrator", _fake_orchestrator)

        dispatcher = VoiceEventDispatcher(app.context.event_bus)
        pm = VoiceProfileManager(app.context.config_manager, dispatcher=dispatcher, has_api_client=False)
        pm.validate_startup(session_id="vs_e2e")
        turns = VoiceTurnManager(app.conversational_runtime, app.inference_runtime, pm, dispatcher=dispatcher)

        approval_events: list = []
        app.context.event_bus.subscribe(
            StandardEventType.VOICE_APPROVAL_REQUIRED.value,
            lambda ev: approval_events.append(ev),
        )

        # 1. Ordinary conversation -> fast stream_infer path (run_orchestrator NOT invoked)
        chat_chunks = list(
            turns.stream_turn_response(
                AsrEvent(event_type=AsrEventType.FINAL, turn_id=1, session_id="vs_e2e", text="Qual o status?", is_final=True)
            )
        )
        assert chat_chunks[-1].accumulated_text == "Tudo certo."
        assert len(stream_calls) == 1
        assert len(orch_calls) == 0

        # 2. Operational voice request -> Option 3A routes to run_orchestrator(..., origin="immersion_voice")
        op_chunks = list(
            turns.stream_turn_response(
                AsrEvent(
                    event_type=AsrEventType.FINAL,
                    turn_id=2,
                    session_id="vs_e2e",
                    text="Reinicie o serviço dunst agora",
                    is_final=True,
                )
            )
        )
        assert op_chunks[-1].provider == "orchestrator"
        assert orch_calls == [("Reinicie o serviço dunst agora", "immersion_voice")]
        assert len(approval_events) == 1

        # 3. Attempting to approve by voice NEVER approves automatically
        deny_chunks = list(
            turns.stream_turn_response(
                AsrEvent(event_type=AsrEventType.FINAL, turn_id=3, session_id="vs_e2e", text="Pode aprovar essa tarefa", is_final=True)
            )
        )
        assert "Não" in deny_chunks[-1].accumulated_text or "Tasks" in deny_chunks[-1].accumulated_text
    finally:
        app.stop()
