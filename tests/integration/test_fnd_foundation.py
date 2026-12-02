"""Integration tests for Foundation boot, persistence across restart, policy & decoupling (FND-01..06)."""

from __future__ import annotations

import ast
import os
from pathlib import Path

import django
import pytest
from django.test import Client

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")
django.setup()

import backend.app.bootstrap as bootstrap_mod  # noqa: E402
from backend.app import LifecycleState, create_application, reset_application  # noqa: E402
from backend.contracts import (  # noqa: E402
    Evidence,
    EvidenceType,
    EvolutionCategory,
    EvolutionProposal,
    FocusObjective,
    FocusStep,
    ModelMessage,
    ModelProfile,
    ModelRequest,
    PermissionLevel,
    Task,
    TaskState,
)


def test_foundation_boot_lifecycle_and_django_health(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reset_application()
    monkeypatch.setattr(bootstrap_mod, "DEFAULT_DB_PATH", tmp_path / "oros.sqlite3")
    monkeypatch.setattr(bootstrap_mod, "DEFAULT_LOG_DIR", tmp_path / "logs")

    try:
        response = Client().get("/api/foundation/health")
        assert response.status_code == 200
        payload = response.json()
        assert payload["ok"] is True
        assert payload["state"] == LifecycleState.RUNNING.value
        assert payload["db_ok"] is True
        assert 1 in payload["migrations"]
    finally:
        reset_application()


def test_foundation_persistence_survives_application_restart(tmp_path: Path) -> None:
    db_path = tmp_path / "oros.sqlite3"
    log_dir = tmp_path / "logs"

    app1 = create_application(db_path=db_path, log_dir=log_dir, auto_start=True)
    assert app1.state == LifecycleState.RUNNING

    # 1. Conversation session & message
    session = app1.context.conversations.create_session("Sessão de Diagnóstico")
    app1.context.conversations.add_message(
        session["id"], "user", "Verifique o armazenamento."
    )

    # 2. Task lifecycle + mandatory evidence enforcement
    task = app1.context.planning_engine.build_task(
        "Diagnosticar SSD local",
        origin="user",
        priority=1,
        session_id=session["id"],
        correlation_id="corr_diag_1",
    )
    app1.orchestrator.create_task(task)
    app1.orchestrator.transition_task(task.id, TaskState.RUNNING, reason="worker started")

    with pytest.raises(ValueError, match="Evidence"):
        app1.orchestrator.transition_task(task.id, TaskState.COMPLETED, reason="premature")

    ev = Evidence(
        task_id=task.id,
        evidence_type=EvidenceType.TOOL_OUTPUT,
        source="sentinel",
        observed_result="NVMe SMART status PASSED",
    )
    app1.orchestrator.record_evidence(ev)
    completed = app1.orchestrator.transition_task(
        task.id,
        TaskState.COMPLETED,
        reason="verified",
        result={"smart": "PASSED"},
    )
    assert completed.state == TaskState.COMPLETED

    # 3. Config override, prompt version, focus objective, evolution proposal
    app1.context.config_manager.update(
        {"execution": {"max_concurrent_tasks": 8}},
        persist=True,
        updated_by="test_user",
    )
    app1.context.prompts.save_version(
        prompt_name="core.honesty",
        version="1.0.0",
        content="Nunca alegar execução sem evidência.",
        origin="foundation_seed",
        active=True,
    )
    focus = FocusObjective(
        description="Finalizar Fase 1.1",
        priority=1,
        steps=[FocusStep(title="Testes FND", completed=True)],
        next_action="Iniciar Fase 1.2",
        progress=100.0,
    )
    app1.context.focus.save(focus)

    evo = EvolutionProposal(
        category=EvolutionCategory.PREFERENCE,
        feedback_summary="Respostas curtas",
        hypothesis="Ajustar comunicação concisa",
        target_components=["personality.communication"],
        justification="Preferência registrada",
    )
    app1.context.evolution.save(evo)

    # 4. Policy enforcement & model router
    deny_self = app1.orchestrator.authorize_action(
        "shell", PermissionLevel.P1, "ls", model_self_grant_requested=True
    )
    assert deny_self.allowed is False and deny_self.blocked is True

    deny_p3 = app1.orchestrator.authorize_action(
        "packages", PermissionLevel.P3, "pacman -Syu", explicit_approval=False
    )
    assert deny_p3.allowed is False and deny_p3.requires_approval is True

    allow_p3 = app1.orchestrator.authorize_action(
        "packages", PermissionLevel.P3, "pacman -Syu", explicit_approval=True
    )
    assert allow_p3.allowed is True

    profile = app1.context.model_router.select_profile(
        ModelRequest(
            messages=[ModelMessage(role="user", content="Pesquisar arquitetura")],
            metadata={"task_kind": "research"},
        )
    )
    assert profile == ModelProfile.KNOWLEDGE

    app1.stop()
    assert app1.state == LifecycleState.STOPPED

    # Restart completely fresh application against the same SQLite DB
    app2 = create_application(db_path=db_path, log_dir=log_dir, auto_start=True)
    try:
        reloaded_session = app2.context.conversations.get_session(session["id"])
        assert reloaded_session is not None
        assert len(app2.context.conversations.get_messages(session["id"])) == 1

        reloaded_task = app2.context.tasks.get(task.id)
        assert reloaded_task is not None
        assert reloaded_task.state == TaskState.COMPLETED
        assert len(reloaded_task.evidences) == 1
        assert [h["to_state"] for h in app2.context.tasks.state_history(task.id)] == [
            "created",
            "running",
            "completed",
        ]

        assert app2.context.config_manager.get().execution.max_concurrent_tasks == 8
        active_prompt = app2.context.prompts.get_active("core.honesty")
        assert active_prompt is not None and active_prompt["version"] == "1.0.0"
        assert app2.context.focus.get(focus.id) is not None
        assert app2.context.evolution.get(evo.id) is not None
        assert len(app2.context.event_bus.replay(task_id=task.id)) >= 2
        assert len(app2.context.execution_logs.list_by_task(task.id)) >= 3
        assert len(app2.context.logger.read_recent(limit=20)) >= 2
    finally:
        app2.stop()


def test_core_layer_has_no_sqlite_or_infrastructure_imports() -> None:
    core_dir = Path(__file__).resolve().parents[2] / "backend" / "core"
    forbidden_prefixes = ("sqlite3", "backend.infrastructure")

    for py_file in sorted(core_dir.glob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith(forbidden_prefixes), (
                        f"Forbidden import '{alias.name}' in {py_file.name}"
                    )
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith(forbidden_prefixes), (
                    f"Forbidden import-from '{node.module}' in {py_file.name}"
                )
