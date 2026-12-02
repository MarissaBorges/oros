"""Integration tests for Dual Runtime: fast ack, non-blocking chat, concurrency, cancellation, failures, recovery, and limits (AUT-01..04, AUT-07..09)."""

from __future__ import annotations

import os
import threading
import time
from pathlib import Path

import django
import pytest
from django.test import Client

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")
django.setup()

import backend.app.bootstrap as bootstrap_mod  # noqa: E402
from backend.app import create_application, reset_application  # noqa: E402
from backend.contracts import Evidence, EvidenceType, Task, TaskState  # noqa: E402
from backend.runtime.background import ResourceSnapshot, TaskExecutionContext  # noqa: E402


def _healthy_probe() -> ResourceSnapshot:
    return ResourceSnapshot(
        cpu_percent=15.0,
        ram_percent=30.0,
        disk_free_gb=100.0,
        vram_used_mb=200.0,
        gpu_busy=False,
    )


def test_aut01_aut02_immediate_ack_and_non_blocking_conversation(
    tmp_path: Path,
) -> None:
    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        auto_start=False,
        resource_probe=_healthy_probe,
    )
    started_evt = threading.Event()
    release_evt = threading.Event()

    def slow_diagnostics(ctx: TaskExecutionContext) -> dict:
        started_evt.set()
        release_evt.wait(timeout=5.0)
        ctx.check_cancelled()
        ctx.report_discovery(
            "Encontrados 36 pacotes pendentes e anomalia SMART no SSD.",
            evidence=Evidence(
                task_id=ctx.task.id,
                evidence_type=EvidenceType.SYSTEM_OBSERVATION,
                source="diag_probe",
                observed_result="36 updates, SMART warning",
            ),
        )
        return {"pending_packages": 36, "ssd_warning": True}

    app.background_runtime.register_handler("system_diagnostics", slow_diagnostics)
    app.start()
    try:
        turn1 = app.conversational_runtime.handle_message(
            "Verifique a saúde do meu sistema."
        )
        assert turn1.intent == "background_task"
        assert turn1.task_id is not None
        assert "segundo plano" in turn1.reply.lower()
        assert started_evt.wait(timeout=2.0)

        # Background task has NOT finished yet, but conversation stays responsive!
        task_while_running = app.context.tasks.get(turn1.task_id)
        assert task_while_running is not None
        assert task_while_running.state in (TaskState.QUEUED, TaskState.RUNNING)

        turn2 = app.conversational_runtime.handle_message(
            "Qual o status do nosso foco atual?",
            session_id=turn1.session_id,
        )
        assert turn2.intent == "direct"
        assert turn2.session_id == turn1.session_id
        assert turn2.active_tasks_count >= 1

        release_evt.set()
        finished = app.background_runtime.wait_for_task(turn1.task_id, timeout=3.0)
        assert finished is not None
        assert finished.state == TaskState.COMPLETED
        assert finished.result == {"pending_packages": 36, "ssd_warning": True}

        notifs = app.conversational_runtime.consume_notifications(
            session_id=turn1.session_id
        )
        kinds = [n["kind"] for n in notifs]
        assert "discovery" in kinds
        assert "completed" in kinds
    finally:
        release_evt.set()
        app.stop()


def test_aut03_concurrent_execution_and_dependency_ordering(tmp_path: Path) -> None:
    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        auto_start=False,
        resource_probe=_healthy_probe,
    )
    app.context.config_manager.update({"execution": {"max_concurrent_tasks": 3}})
    barrier = threading.Barrier(2, timeout=3.0)
    exec_order: list[str] = []
    order_lock = threading.Lock()

    def parallel_handler(ctx: TaskExecutionContext) -> dict:
        barrier.wait()
        with order_lock:
            exec_order.append(ctx.task.description)
        return {"ok": True}

    def dependent_handler(ctx: TaskExecutionContext) -> dict:
        with order_lock:
            exec_order.append(ctx.task.description)
        return {"after": True}

    app.background_runtime.register_handler("parallel", parallel_handler)
    app.background_runtime.register_handler("dependent", dependent_handler)
    app.start()
    try:
        t1, _ = app.background_runtime.submit_task(
            Task(description="job_1", origin="test"),
            handler_name="parallel",
        )
        t2, _ = app.background_runtime.submit_task(
            Task(description="job_2", origin="test"),
            handler_name="parallel",
        )
        t3, _ = app.background_runtime.submit_task(
            Task(
                description="job_after",
                origin="test",
                dependencies=[t1.id, t2.id],
            ),
            handler_name="dependent",
        )

        assert app.background_runtime.wait_for_task(t1.id, timeout=4.0).state == TaskState.COMPLETED  # type: ignore[union-attr]
        assert app.background_runtime.wait_for_task(t2.id, timeout=4.0).state == TaskState.COMPLETED  # type: ignore[union-attr]
        assert app.background_runtime.wait_for_task(t3.id, timeout=4.0).state == TaskState.COMPLETED  # type: ignore[union-attr]
        assert exec_order[-1] == "job_after"
    finally:
        app.stop()


def test_aut04_safe_cancellation_queued_and_running(tmp_path: Path) -> None:
    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        auto_start=False,
        resource_probe=_healthy_probe,
    )
    app.context.config_manager.update({"execution": {"max_concurrent_tasks": 1}})
    running_started = threading.Event()
    allow_exit = threading.Event()
    cleanup_called = threading.Event()

    def cancellable_job(ctx: TaskExecutionContext) -> dict:
        ctx.token.register_cleanup(cleanup_called.set)
        running_started.set()
        allow_exit.wait(timeout=4.0)
        ctx.check_cancelled()
        return {"should_not_commit": True}

    app.background_runtime.register_handler("cancellable", cancellable_job)
    app.start()
    try:
        t_running, _ = app.background_runtime.submit_task(
            Task(description="running_job", origin="test"),
            handler_name="cancellable",
        )
        t_queued, _ = app.background_runtime.submit_task(
            Task(description="queued_job", origin="test"),
            handler_name="cancellable",
        )
        assert running_started.wait(timeout=2.0)

        cancelled_queued = app.background_runtime.cancel_task(
            t_queued.id, reason="Não é mais necessária"
        )
        assert cancelled_queued.state == TaskState.CANCELLED

        cancelled_running = app.background_runtime.cancel_task(
            t_running.id, reason="Cancelada pelo usuário"
        )
        assert cancelled_running.state == TaskState.CANCELLED
        assert cleanup_called.wait(timeout=1.0)

        allow_exit.set()
        time.sleep(0.08)

        final_running = app.context.tasks.get(t_running.id)
        assert final_running is not None
        assert final_running.state == TaskState.CANCELLED
        assert app.background_runtime.resource_manager.active_count() == 0

        cancel_events = app.context.event_bus.replay(
            event_type="task.cancelled", task_id=t_running.id
        )
        assert len(cancel_events) == 1
    finally:
        allow_exit.set()
        app.stop()


def test_aut07_failure_preserves_state_evidence_and_releases_resources(
    tmp_path: Path,
) -> None:
    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        auto_start=False,
        resource_probe=_healthy_probe,
    )

    def failing_job(_ctx: TaskExecutionContext) -> dict:
        raise RuntimeError("disk probe timeout")

    app.background_runtime.register_handler("failing", failing_job)
    app.start()
    try:
        task, _ = app.background_runtime.submit_task(
            Task(description="probe_fail", origin="test"),
            handler_name="failing",
        )
        failed = app.background_runtime.wait_for_task(task.id, timeout=3.0)
        assert failed is not None
        assert failed.state == TaskState.FAILED
        assert failed.result is not None
        assert "disk probe timeout" in failed.result["error"]
        assert len(failed.evidences) >= 1
        assert app.background_runtime.resource_manager.active_count() == 0
        assert len(app.context.event_bus.replay(event_type="task.failed", task_id=task.id)) == 1
    finally:
        app.stop()


def test_aut08_recovery_after_restart_and_pause_resume(tmp_path: Path) -> None:
    db_path = tmp_path / "oros.sqlite3"
    log_dir = tmp_path / "logs"

    # Seed persisted interrupted tasks before restart (simulating crash mid-flight)
    app1 = create_application(
        db_path=db_path,
        log_dir=log_dir,
        auto_start=True,
        resource_probe=_healthy_probe,
        recover_on_start=False,
    )
    idem_task = app1.orchestrator.create_task(
        Task(
            description="Pesquisa idempotente interrompida",
            origin="user",
            state=TaskState.RUNNING,
            metadata={
                "handler_name": "resumable_job",
                "idempotent": True,
                "recoverable": True,
                "checkpoint": {"step": 2},
            },
        )
    )
    non_idem_task = app1.orchestrator.create_task(
        Task(
            description="Envio não-idempotente interrompido",
            origin="user",
            state=TaskState.RUNNING,
            metadata={
                "handler_name": "resumable_job",
                "idempotent": False,
                "recoverable": True,
            },
        )
    )
    app1.stop()

    seen_checkpoints: list[dict] = []
    app2 = create_application(
        db_path=db_path,
        log_dir=log_dir,
        auto_start=False,
        resource_probe=_healthy_probe,
        recover_on_start=True,
    )

    def resumable_job(ctx: TaskExecutionContext) -> dict:
        seen_checkpoints.append(dict(ctx.checkpoint))
        return {"resumed_from": ctx.checkpoint}

    app2.background_runtime.register_handler("resumable_job", resumable_job)
    app2.start()
    try:
        # Idempotent task auto-recovered & ran with saved checkpoint
        recovered_done = app2.background_runtime.wait_for_task(
            idem_task.id, timeout=3.0
        )
        assert recovered_done is not None
        assert recovered_done.state == TaskState.COMPLETED
        assert recovered_done.result == {"resumed_from": {"step": 2}}
        assert seen_checkpoints == [{"step": 2}]

        # Non-idempotent task moved safely to AWAITING_APPROVAL instead of re-executing automatically
        gated = app2.context.tasks.get(non_idem_task.id)
        assert gated is not None
        assert gated.state == TaskState.AWAITING_APPROVAL

        # Explicit user resume runs it once
        app2.background_runtime.resume_task(non_idem_task.id)
        gated_done = app2.background_runtime.wait_for_task(
            non_idem_task.id, timeout=3.0
        )
        assert gated_done is not None
        assert gated_done.state == TaskState.COMPLETED

        # Pause & resume live worker test
        pause_started = threading.Event()
        pause_entered = threading.Event()
        pause_done = threading.Event()

        def pausable_job(ctx: TaskExecutionContext) -> dict:
            pause_started.set()
            deadline = time.monotonic() + 2.0
            while not ctx.token.is_paused and time.monotonic() < deadline:
                ctx.check_cancelled()
                time.sleep(0.005)
            pause_entered.set()
            was_paused = ctx.wait_if_paused(poll_interval=0.01)
            pause_done.set()
            return {"paused_and_resumed": was_paused}

        app2.background_runtime.register_handler("pausable_job", pausable_job)
        p_task, _ = app2.background_runtime.submit_task(
            Task(description="pausable", origin="test"),
            handler_name="pausable_job",
        )
        assert pause_started.wait(timeout=2.0)
        paused = app2.background_runtime.pause_task(p_task.id, reason="Pausa rápida")
        assert paused.state == TaskState.PAUSED
        assert pause_entered.wait(timeout=2.0)
        resumed = app2.background_runtime.resume_task(p_task.id)
        assert resumed.state == TaskState.RUNNING
        assert pause_done.wait(timeout=2.0)
        p_done = app2.background_runtime.wait_for_task(p_task.id, timeout=3.0)
        assert p_done is not None
        assert p_done.state == TaskState.COMPLETED
        assert p_done.result == {"paused_and_resumed": True}
    finally:
        app2.stop()


def test_aut09_execution_respects_configured_concurrency_and_resource_limits(
    tmp_path: Path,
) -> None:
    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        auto_start=False,
        resource_probe=_healthy_probe,
    )
    app.context.config_manager.update({"execution": {"max_concurrent_tasks": 1}})
    active_counter = 0
    max_observed = 0
    counter_lock = threading.Lock()

    def serialized_job(_ctx: TaskExecutionContext) -> dict:
        nonlocal active_counter, max_observed
        with counter_lock:
            active_counter += 1
            max_observed = max(max_observed, active_counter)
        time.sleep(0.05)
        with counter_lock:
            active_counter -= 1
        return {"ok": True}

    app.background_runtime.register_handler("serialized", serialized_job)
    app.start()
    try:
        t1, _ = app.background_runtime.submit_task(
            Task(description="s1", origin="test"), handler_name="serialized"
        )
        t2, _ = app.background_runtime.submit_task(
            Task(description="s2", origin="test"), handler_name="serialized"
        )
        assert app.background_runtime.wait_for_task(t1.id, timeout=3.0).state == TaskState.COMPLETED  # type: ignore[union-attr]
        assert app.background_runtime.wait_for_task(t2.id, timeout=3.0).state == TaskState.COMPLETED  # type: ignore[union-attr]
        assert max_observed == 1
    finally:
        app.stop()


def test_django_runtime_endpoints(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reset_application()
    monkeypatch.setattr(bootstrap_mod, "DEFAULT_DB_PATH", tmp_path / "oros.sqlite3")
    monkeypatch.setattr(bootstrap_mod, "DEFAULT_LOG_DIR", tmp_path / "logs")

    try:
        client = Client()
        resp = client.post(
            "/api/runtime/message",
            data={"message": "Verifique a saúde do meu sistema."},
            content_type="application/json",
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is True
        assert body["intent"] == "background_task"
        task_id = body["task_id"]
        assert task_id

        app = bootstrap_mod.get_application()
        finished = app.background_runtime.wait_for_task(task_id, timeout=3.0)
        assert finished is not None
        assert finished.state == TaskState.COMPLETED

        list_resp = client.get("/api/runtime/tasks")
        assert list_resp.status_code == 200
        assert any(t["id"] == task_id for t in list_resp.json()["tasks"])

        detail_resp = client.get(f"/api/runtime/tasks/{task_id}")
        assert detail_resp.status_code == 200
        assert detail_resp.json()["task"]["state"] == "completed"

        notif_resp = client.get("/api/runtime/notifications")
        assert notif_resp.status_code == 200
        assert notif_resp.json()["ok"] is True
    finally:
        reset_application()
