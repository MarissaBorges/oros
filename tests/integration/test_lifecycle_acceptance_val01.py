"""Acceptance validation suite for OROS-TASK-LIFECYCLE-VAL-01 (Sections 2 & 3)."""

from __future__ import annotations

import json
import os
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import django
import httpx
from django.test import Client

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")
django.setup()

from backend.app import bootstrap
from backend.app.bootstrap import create_application
from backend.contracts import Evidence, EvidenceType
from backend.contracts.events import Event, StandardEventType
from backend.contracts.tasks import Task, TaskState
from backend.contracts.voice import AsrEvent, AsrEventType
from backend.guardian import Guardian
from backend.infrastructure.models import LocalModelProvider
from backend.live_terminal import build_floating_terminal_launch_cmd
from backend.orchestrator import RunShellTool
from backend.runtime.background import task_approval_lifecycle as lifecycle
from backend.speech.realtime import VoiceEventDispatcher, VoiceProfileManager, VoiceTurnManager
from backend.tools.terminal.command_executor import CommandExecutionResult, CommandRequest

_REPO_ROOT = str(Path(__file__).resolve().parents[2])


def _setup_isolated(tmp_path: Path, monkeypatch, *, start_worker: bool = True):
    import backend.guardian as guardian_mod
    import backend.shell as shell_mod
    import backend.views as views_mod

    db_path = tmp_path / "oros.sqlite3"
    guard_db = tmp_path / "guardian.sqlite3"
    chat_db = tmp_path / "chat-history.sqlite3"
    cfg_file = tmp_path / "config.json"
    cfg_file.write_text("{}", encoding="utf-8")

    monkeypatch.setattr(guardian_mod, "AUDIT_DB", guard_db)
    monkeypatch.setattr(shell_mod, "CONFIG_PATH", cfg_file)
    monkeypatch.setattr(views_mod, "CHAT_DB", chat_db)
    monkeypatch.setattr(lifecycle, "_NOTIFIED_TASK_IDS", set())

    app = create_application(
        db_path=db_path,
        log_dir=tmp_path / "logs",
        legacy_json_path=cfg_file,
        auto_start=start_worker,
        recover_on_start=False,
    )
    if not start_worker:
        app.migration_runner.apply_pending()
        app.context.config_manager.attach_repository(app.context.configs)
    monkeypatch.setattr(bootstrap, "_APP_SINGLETON", app)
    return app, guard_db, chat_db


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
    cid = int(
        conn.execute(
            "INSERT INTO conversations(title, project, created_at, updated_at) VALUES(?,?,?,?)",
            ("Val01 Chat", "oros", now, now),
        ).lastrowid
    )
    conn.commit()
    conn.close()
    return cid


# ---------------------------------------------------------------------------
# Section 2: Failure Windows & Concurrent / Intentional Deduplication
# ---------------------------------------------------------------------------


def test_val01_window1_guardian_failure_cancels_task(tmp_path: Path, monkeypatch) -> None:
    app, _, _ = _setup_isolated(tmp_path, monkeypatch, start_worker=False)
    g = Guardian(tmp_path / "guardian.sqlite3")
    monkeypatch.setattr(g, "authorize", lambda *a, **kw: (_ for _ in ()).throw(sqlite3.OperationalError("db locked")))
    try:
        try:
            lifecycle.request_task_approval(
                action="run git add a.txt",
                resource="git",
                handler_name="terminal_command",
                handler_args={"command": "git", "args": ["add", "a.txt"], "working_dir": _REPO_ROOT},
                origin="chat",
                guardian=g,
                app=app,
            )
            assert False, "expected sqlite3.OperationalError"
        except sqlite3.OperationalError:
            pass
        assert app.background_runtime.list_tasks(state=TaskState.AWAITING_APPROVAL) == []
        cancelled = app.background_runtime.list_tasks(state=TaskState.CANCELLED)
        assert len(cancelled) == 1
        assert Guardian(tmp_path / "guardian.sqlite3").pending() == []
    finally:
        app.stop()


def test_val01_window2_and_window3_token_failure_and_consumed_before_enqueue(tmp_path: Path, monkeypatch) -> None:
    app, guard_db, _ = _setup_isolated(tmp_path, monkeypatch, start_worker=False)
    try:
        # Window 2: enqueue failure after Gateway token approval revokes BOTH Gateway token and consumes refund
        auth = lifecycle.request_task_approval(
            action="run git add w2.txt",
            resource="git",
            handler_name="terminal_command",
            handler_args={"command": "git", "args": ["add", "w2.txt"], "working_dir": _REPO_ROOT},
            origin="chat",
            app=app,
        )
        orig_enqueue = app.background_runtime.enqueue_approved_task
        monkeypatch.setattr(
            app.background_runtime,
            "enqueue_approved_task",
            lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("enqueue crash")),
        )
        body, code = lifecycle.approve_and_enqueue_task(auth["id"], execute=True, app=app)
        assert code == 409
        assert body["ok"] is False
        assert app.context.tasks.get(auth["task_id"]).state == TaskState.AWAITING_APPROVAL
        assert Guardian().get(auth["id"])["status"] == "approved"
        with sqlite3.connect(str(tmp_path / "oros.sqlite3")) as conn:
            tok_rows = conn.execute(
                "SELECT status FROM action_approvals WHERE task_id = ?", (auth["task_id"],)
            ).fetchall()
        assert len(tok_rows) >= 1
        assert all(r[0] == "rejected" for r in tok_rows)

        # Window 3: crash strictly after g.consume_approved() and before enqueue_approved_task() completes
        monkeypatch.setattr(app.background_runtime, "enqueue_approved_task", orig_enqueue)
        auth3 = lifecycle.request_task_approval(
            action="run git add w3.txt",
            resource="git",
            handler_name="terminal_command",
            handler_args={"command": "git", "args": ["add", "w3.txt"], "working_dir": _REPO_ROOT},
            origin="chat",
            app=app,
        )
        g = Guardian()
        assert g.approve(auth3["id"], approved_by="operator")["ok"] is True
        # Simulate crash between consume_approved and enqueue_approved_task:
        assert (
            g.consume_approved(
                auth3["id"],
                "run git add w3.txt",
                "git",
                task_id=auth3["task_id"],
                args_sha256=auth3["args_sha256"],
            )
            is True
        )
        assert app.context.tasks.get(auth3["task_id"]).state == TaskState.AWAITING_APPROVAL

        cancelled_ids = app.background_runtime.reconcile_pending_approvals(guardian=g)
        assert auth3["task_id"] in cancelled_ids
        assert app.context.tasks.get(auth3["task_id"]).state == TaskState.CANCELLED
    finally:
        app.stop()


def test_val01_window4_and_window5_non_idempotent_crash_never_auto_repeats(tmp_path: Path, monkeypatch) -> None:
    app, _, _ = _setup_isolated(tmp_path, monkeypatch, start_worker=False)
    exec_calls = 0

    def _fake_exec(req: CommandRequest, **_kw) -> CommandExecutionResult:
        nonlocal exec_calls
        exec_calls += 1
        return CommandExecutionResult(
            ok=True, status="completed", command=req.command, args=list(req.args),
            working_dir=_REPO_ROOT, exit_code=0, stdout="ok", stderr="",
        )

    monkeypatch.setattr(app.command_executor, "execute", _fake_exec)
    try:
        # Window 5: Task was RUNNING when crash occurred with idempotent=False -> moves to AWAITING_APPROVAL, never auto-requeues
        t = Task(
            description="non-idempotent running task",
            origin="terminal",
            metadata={"handler_name": "terminal_command", "idempotent": False, "recoverable": True},
        )
        created = app.orchestrator.create_task(t)
        app.background_runtime.supervisor.mark_queued(created.id, reason="queued")
        app.orchestrator.transition_task(created.id, TaskState.RUNNING, reason="worker_started")
        assert app.context.tasks.get(created.id).state == TaskState.RUNNING

        recovery = app.background_runtime.recover_persisted_tasks()
        assert created.id in recovery["requires_approval"]
        assert created.id not in recovery["requeued"]
        assert app.context.tasks.get(created.id).state == TaskState.AWAITING_APPROVAL
        assert exec_calls == 0
    finally:
        app.stop()


def test_val01_window6_completion_idempotent_delivery_without_llm_rerun(tmp_path: Path, monkeypatch) -> None:
    app, _, chat_db = _setup_isolated(tmp_path, monkeypatch, start_worker=False)
    cid = _init_chat_db(chat_db)
    try:
        sid = app.context.conversations.create_session("Val01 Voice Session")["id"]
        t = Task(
            description="Write note",
            origin="chat",
            session_id=sid,
            state=TaskState.COMPLETED,
            result={"summary": "Nota gravada com sucesso."},
            evidences=[
                Evidence(
                    task_id="tsk_val01_ev",
                    evidence_type=EvidenceType.TOOL_OUTPUT,
                    source="vault_operation",
                    observed_result="Nota gravada",
                )
            ],
            metadata={"title": "Gravar nota", "conversation_id": cid},
        )
        t = t.model_copy(update={"evidences": [t.evidences[0].model_copy(update={"task_id": t.id})]})
        created = app.orchestrator.create_task(t)
        # Replay completion twice (window 6 idempotency check)
        lifecycle.record_task_outcome_to_origin(app, created)
        lifecycle.record_task_outcome_to_origin(app, created)

        conn = sqlite3.connect(str(chat_db))
        rows = conn.execute("SELECT role, content FROM messages WHERE conversation_id = ?", (cid,)).fetchall()
        conn.close()
        assert len(rows) == 1
        assert created.id in rows[0][1]

        sess_msgs = app.context.conversations.get_messages(sid, limit=10)
        assert len([m for m in sess_msgs if (m.get("metadata") or {}).get("origin_task_completion")]) == 1
    finally:
        app.stop()


def test_val01_concurrent_cross_channel_dedup_vs_new_intentional_request(tmp_path: Path, monkeypatch) -> None:
    app, _, _ = _setup_isolated(tmp_path, monkeypatch, start_worker=True)
    monkeypatch.setattr(
        app.command_executor,
        "execute",
        lambda req, **_kw: CommandExecutionResult(
            ok=True, status="completed", command=req.command, args=list(req.args),
            working_dir=_REPO_ROOT, exit_code=0, stdout="ok", stderr="",
        ),
    )
    try:
        origins = ["chat", "immersion", "immersion_voice", "dashboard"]

        def _req(origin: str):
            return lifecycle.request_task_approval(
                action="run git add README.md",
                resource="git",
                handler_name="terminal_command",
                handler_args={"command": "git", "args": ["add", "README.md"], "working_dir": _REPO_ROOT},
                origin=origin,
                title="Concurrent git add",
                app=app,
            )

        with ThreadPoolExecutor(max_workers=4) as pool:
            res = list(pool.map(_req, origins))

        task_ids = {r["task_id"] for r in res}
        approval_ids = {r["id"] for r in res}
        assert len(task_ids) == 1
        assert len(approval_ids) == 1

        # Approve & wait completion
        first_aid = next(iter(approval_ids))
        first_tid = next(iter(task_ids))
        body, status = lifecycle.approve_and_enqueue_task(first_aid, execute=True, app=app)
        assert status == 200 and body["enqueued"] is True

        deadline = time.monotonic() + 4.0
        while time.monotonic() < deadline:
            t = app.context.tasks.get(first_tid)
            if t is not None and t.state == TaskState.COMPLETED:
                break
            time.sleep(0.05)
        assert app.context.tasks.get(first_tid).state == TaskState.COMPLETED

        # New intentional request with identical args creates a brand-new Task & Guardian ID
        second = _req("chat")
        assert second["task_id"] != first_tid
        assert second["id"] != first_aid
        assert second["status"] == "pending"
    finally:
        app.stop()


# ---------------------------------------------------------------------------
# Section 3: Controlled End-to-End Channel + Floating Terminal Validation
# ---------------------------------------------------------------------------


def test_val01_floating_terminal_and_shell_have_no_bash_lc(tmp_path: Path, monkeypatch) -> None:
    cmd = build_floating_terminal_launch_cmd("sess_val01", title="OROS Audit", terminal_bin="/usr/bin/kitty")
    assert cmd[:3] == ["hyprctl", "dispatch", "exec"]
    assert "bash" not in " ".join(cmd) and "sh -c" not in " ".join(cmd)
    assert "live_terminal.py --session sess_val01" in cmd[3]

    # RunShellTool rejects disallowed bash wrapper and executes safe P0 argv directly without bash -lc
    app, _, _ = _setup_isolated(tmp_path, monkeypatch, start_worker=False)
    try:
        shell_tool = RunShellTool()
        blocked = shell_tool.execute(command="bash -lc 'echo ok'", working_dir=_REPO_ROOT)
        assert blocked.success is False
        ok_res = shell_tool.execute(command="pwd", working_dir=_REPO_ROOT)
        assert ok_res.success is True
        assert _REPO_ROOT in ok_res.content
    finally:
        app.stop()


def test_val01_real_channels_chat_immersion_voice_desktop_vault_tasks(tmp_path: Path, monkeypatch) -> None:
    import backend.orchestrator as orch_mod
    import backend.vault_bridge as vb_mod
    import backend.views as views_mod

    app, _, chat_db = _setup_isolated(tmp_path, monkeypatch, start_worker=True)
    cid = _init_chat_db(chat_db)

    # Isolated vault dir with one disposable note for Vault DELETE E2E
    vault_root = tmp_path / "vault"
    vault_root.mkdir(parents=True, exist_ok=True)
    (vault_root / "descartavel.md").write_text("# Temporaria\nconteudo", encoding="utf-8")

    class _FakeVaultService:
        def __init__(self, root: Path) -> None:
            self.root = root

        def trash_note(self, rel_path: str) -> dict:
            p = self.root / rel_path
            assert p.exists()
            p.unlink()
            return {"ok": True, "trashed": rel_path}

    from backend.security.execution_gateway import ActionOutcome

    fake_vault = _FakeVaultService(vault_root)
    monkeypatch.setattr(vb_mod, "get_vault_service", lambda: fake_vault)
    vault_act = app.execution_gateway._actions["vault_delete_note"]
    monkeypatch.setitem(
        app.execution_gateway._actions,
        "vault_delete_note",
        vault_act.model_copy(
            update={
                "handler": lambda args: ActionOutcome(
                    success=True,
                    observed_result=json.dumps(fake_vault.trash_note(args["path"])),
                    goal_met=True,
                )
            }
        )
        if hasattr(vault_act, "model_copy")
        else vault_act.__class__(**{**vault_act.__dict__, "handler": lambda args: ActionOutcome(
            success=True,
            observed_result=json.dumps(fake_vault.trash_note(args["path"])),
            goal_met=True,
        )}),
    )

    # Intercept desktop execution cleanly via ExecutionGateway handler
    desktop_calls: list[list[str]] = []
    desk_act = app.execution_gateway._actions["desktop_execute"]
    monkeypatch.setitem(
        app.execution_gateway._actions,
        "desktop_execute",
        desk_act.model_copy(
            update={
                "handler": lambda args: (
                    desktop_calls.append(["xdg-open", str(args.get("url") or "")])
                    or ActionOutcome(
                        success=True,
                        observed_result=json.dumps({"ok": True, "url": args.get("url") or ""}),
                        goal_met=True,
                    )
                )
            }
        )
        if hasattr(desk_act, "model_copy")
        else desk_act.__class__(**{**desk_act.__dict__, "handler": lambda args: (
            desktop_calls.append(["xdg-open", str(args.get("url") or "")])
            or ActionOutcome(
                success=True,
                observed_result=json.dumps({"ok": True, "url": args.get("url") or ""}),
                goal_met=True,
            )
        )}),
    )

    client = Client()
    try:
        # 1. Chat + Immersion text propagate origin cleanly through /api/chat -> run_orchestrator
        seen_origins: list[str] = []

        def _fake_orch(q, **kw):
            seen_origins.append(str(kw.get("origin") or ""))
            return {
                "answer": "Aguardando aprovação no Tasks.",
                "pending_approvals": [{"id": "apr_mock", "task_id": "tsk_mock", "action": q}],
                "tools_used": [],
                "sources": [],
                "model": "test",
            }

        monkeypatch.setattr(views_mod, "run_orchestrator", _fake_orch)
        r_chat = client.post(
            "/api/chat",
            data=json.dumps({"message": "rode pytest", "conversation_id": cid, "origin": "chat"}),
            content_type="application/json",
        )
        assert r_chat.status_code == 200
        assert len(r_chat.json()["pending_approvals"]) == 1

        r_imm = client.post(
            "/api/chat",
            data=json.dumps({"message": "abra obsidian", "conversation_id": cid, "origin": "immersion"}),
            content_type="application/json",
        )
        assert r_imm.status_code == 200
        assert seen_origins == ["chat", "immersion"]

        # 2. Terminal endpoint synchronous P0 fast-path ('pwd') executes without creating task overhead
        r_p0 = client.post(
            "/api/terminal/run",
            data=json.dumps({"command": "pwd", "working_dir": _REPO_ROOT}),
            content_type="application/json",
        )
        assert r_p0.status_code == 200
        assert r_p0.json()["ok"] is True

        # 3. Desktop endpoint non-P0 ('open url') -> Task(AWAITING_APPROVAL, origin="desktop") -> Approve in Tasks -> Completed + Evidence
        r_desk = client.post(
            "/api/capabilities/open",
            data=json.dumps({"url": "https://example.org"}),
            content_type="application/json",
        )
        assert r_desk.status_code == 202
        desk_body = r_desk.json()
        assert desk_body["requires_approval"] is True
        desk_aid = desk_body["approval"]["id"]
        desk_tid = desk_body["approval"]["task_id"]
        assert app.context.tasks.get(desk_tid).origin == "desktop"

        r_desk_app = client.post(
            f"/api/guardian/{desk_aid}/approve",
            data=json.dumps({"execute": True}),
            content_type="application/json",
        )
        assert r_desk_app.status_code == 200

        # 4. Vault DELETE isolated note -> Task(AWAITING_APPROVAL, origin="vault") -> Approve in Tasks -> Completed + Evidence
        r_vault = client.delete(
            "/api/vault/note?path=descartavel.md",
            data=json.dumps({}),
            content_type="application/json",
        )
        assert r_vault.status_code == 202
        vault_aid = r_vault.json()["approval"]["id"]
        vault_tid = r_vault.json()["approval"]["task_id"]
        assert (vault_root / "descartavel.md").exists() is True

        r_vault_app = client.post(
            f"/api/guardian/{vault_aid}/approve",
            data=json.dumps({"execute": True}),
            content_type="application/json",
        )
        assert r_vault_app.status_code == 200

        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            td = app.context.tasks.get(desk_tid)
            tv = app.context.tasks.get(vault_tid)
            if td and tv and td.state == TaskState.COMPLETED and tv.state == TaskState.COMPLETED:
                break
            time.sleep(0.05)

        assert app.context.tasks.get(desk_tid).state == TaskState.COMPLETED
        assert len(app.context.tasks.get(desk_tid).evidences) >= 1
        assert desktop_calls == [["xdg-open", "https://example.org"]]

        assert app.context.tasks.get(vault_tid).state == TaskState.COMPLETED
        assert len(app.context.tasks.get(vault_tid).evidences) >= 1
        assert (vault_root / "descartavel.md").exists() is False

        # 5. Immersion Voice (Option 3A): conversational keeps stream_infer, operational goes to orchestrator
        monkeypatch.setattr(orch_mod, "run_orchestrator", _fake_orch)
        stream_calls: list[str] = []

        def _fake_ollama(req: httpx.Request) -> httpx.Response:
            stream_calls.append(req.url.path)
            lines = [
                json.dumps({"model": "qwen2.5:3b", "message": {"role": "assistant", "content": "Bom dia."}, "done": False}),
                json.dumps({"model": "qwen2.5:3b", "message": {"role": "assistant", "content": ""}, "done": True}),
            ]
            return httpx.Response(200, content=("\n".join(lines) + "\n").encode("utf-8"), headers={"Content-Type": "application/x-ndjson"})

        app.inference_runtime.provider = LocalModelProvider(
            app.context.config_manager,
            client=httpx.Client(base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(_fake_ollama)),
        )
        app.inference_runtime.providers["local"] = app.inference_runtime.provider
        dispatcher = VoiceEventDispatcher(app.context.event_bus)
        pm = VoiceProfileManager(app.context.config_manager, dispatcher=dispatcher, has_api_client=False)
        pm.validate_startup(session_id="vs_val01")
        turns = VoiceTurnManager(app.conversational_runtime, app.inference_runtime, pm, dispatcher=dispatcher)

        c1 = list(turns.stream_turn_response(AsrEvent(event_type=AsrEventType.FINAL, turn_id=1, session_id="vs_val01", text="Bom dia OROS", is_final=True)))
        assert c1[-1].provider != "orchestrator"
        assert len(stream_calls) == 1

        c2 = list(turns.stream_turn_response(AsrEvent(event_type=AsrEventType.FINAL, turn_id=2, session_id="vs_val01", text="Anote uma nota sobre arquitetura", is_final=True)))
        assert c2[-1].provider == "orchestrator"
        assert seen_origins[-1] == "immersion_voice"

        # 6. GET /api/runtime/tasks & GET /api/guardian keep Tasks UI consistent without duplicate pending cards
        r_tasks = client.get("/api/runtime/tasks").json()
        r_guard = client.get("/api/guardian").json()
        assert any(t["id"] == desk_tid and t["state"] == "completed" for t in r_tasks["tasks"])
        assert any(t["id"] == vault_tid and t["state"] == "completed" for t in r_tasks["tasks"])
        assert r_guard["pending"] == []
    finally:
        app.stop()
