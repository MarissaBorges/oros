"""AUT-05, AUT-06 and AUT-10 with persistent approvals and adversarial cases."""

from __future__ import annotations

from pathlib import Path

import pytest

from backend.app.bootstrap import create_application
from backend.autonomy.permissions import ApprovalManager, PermissionManager
from backend.autonomy.proactivity import (
    DiscoveryCandidate, EvidenceTracker, InitiativeEngine,
)
from backend.config.config_manager import ConfigManager
from backend.contracts.evidence import Evidence, EvidenceType
from backend.contracts.policies import PermissionLevel
from backend.contracts.tasks import Task, TaskState
from backend.core.policy_manager import PolicyManager
from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS, MIGRATION_V001
from backend.infrastructure.persistence.repositories.evidence import SQLiteEvidenceRepository
from backend.infrastructure.persistence.repositories.execution_logs import SQLiteExecutionLogRepository
from backend.security.execution_gateway import ActionOutcome, ExecutionGateway, RegisteredAction


def _services(tmp_path: Path):
    db = SQLiteDatabase(tmp_path / "oros.sqlite3")
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    config = ConfigManager(legacy_json_path=None)
    config.load()
    logs = SQLiteExecutionLogRepository(db)
    tracker = EvidenceTracker(SQLiteEvidenceRepository(db), logs)
    approvals = ApprovalManager(db)
    gateway = ExecutionGateway(PermissionManager(PolicyManager(config)), approvals, tracker, logs)
    return db, gateway, approvals, tracker, logs


def test_approval_migration_upgrades_existing_foundation_database(tmp_path: Path):
    db = SQLiteDatabase(tmp_path / "existing.sqlite3")
    assert MigrationRunner(db, [MIGRATION_V001]).apply_pending() == [1]
    applied = MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    assert 2 in applied
    assert MigrationRunner(db, ALL_MIGRATIONS).apply_pending() == []


def test_aut05_discovery_preserves_original_goal_and_requires_verified_evidence():
    evidence = Evidence(
        task_id="task1", evidence_type=EvidenceType.SYSTEM_OBSERVATION,
        source="disk_probe", observed_result="SMART reports media errors", reliability=0.95,
    )
    valid = DiscoveryCandidate(
        description="SSD may be degraded", evidence=evidence,
        potential_impact="Potential data loss", recommended_action="Inspect and back up SSD",
        permission=PermissionLevel.P3, relevance=0.95, severity="critical",
    )
    unsupported = DiscoveryCandidate(
        description="Claim without trusted source",
        evidence=evidence.model_copy(update={"verified_by_system": False}),
        potential_impact="Unknown", recommended_action="Do something",
        permission=PermissionLevel.P0, relevance=0.8,
    )
    batch = InitiativeEngine().propose("Check CPU and memory", [valid, unsupported], task_id="task1")
    assert batch.original_goal == "Check CPU and memory"
    assert batch.original_task_continues is True
    assert len(batch.proposals) == 1
    assert batch.proposals[0].evidences[0].id == evidence.id
    assert batch.proposals[0].required_permission == PermissionLevel.P3
    assert batch.proposals[0].source_task_id == "task1"


def test_aut10_approval_is_persistent_bound_to_action_and_single_use(tmp_path: Path):
    db, gateway, approvals, tracker, logs = _services(tmp_path)
    called: list[str] = []
    gateway.register(RegisteredAction(
        name="install_package", domain="packages", permission=PermissionLevel.P0,
        parameter_types={"package": str},
        handler=lambda args: called.append(args["package"]) or ActionOutcome(True, "Installed pkg", True),
    ))
    pending = gateway.execute("install_package", {"package": "pkg"}, task_id="task1")
    assert pending.status == "awaiting_approval" and pending.approval_id
    assert called == [] and len(approvals.pending()) == 1
    assert approvals.pending()[0]["task_id"] == "task1"
    assert approvals.pending()[0]["arguments"] == {"package": "pkg"}
    with pytest.raises(ValueError):
        approvals.approve(pending.approval_id, approved_by="model")
    assert ApprovalManager(db).approve(pending.approval_id, approved_by="local_user") is True
    mismatch = gateway.execute("install_package", {"package": "other"}, task_id="task1", approval_id=pending.approval_id)
    assert mismatch.status == "awaiting_approval" and called == []
    other_task = gateway.execute("install_package", {"package": "pkg"}, task_id="task2", approval_id=pending.approval_id)
    assert other_task.status == "awaiting_approval" and called == []
    result = gateway.execute("install_package", {"package": "pkg"}, task_id="task1", approval_id=pending.approval_id)
    assert result.status == "completed" and called == ["pkg"]
    assert result.evidence_id and tracker.assess(task_id="task1", action_ref=result.action_ref).status == "completed"
    replay = gateway.execute("install_package", {"package": "pkg"}, task_id="task1", approval_id=pending.approval_id)
    assert replay.status == "awaiting_approval" and called == ["pkg"]
    assert any(log["status"] == "executed" for log in logs.list_by_task("task1"))


def test_aut10_p4_blocked_patterns_and_unknown_actions_never_execute(tmp_path: Path):
    _, gateway, approvals, _, _ = _services(tmp_path)
    called = []
    gateway.register(RegisteredAction(
        name="critical", domain="security", permission=PermissionLevel.P4,
        parameter_types={}, handler=lambda args: called.append(args) or ActionOutcome(True, "done", True),
    ))
    gateway.register(RegisteredAction(
        name="shell_action", domain="shell", permission=PermissionLevel.P1,
        parameter_types={"command": str}, handler=lambda args: called.append(args) or ActionOutcome(True, "done", True),
    ))
    assert gateway.execute("critical", {}, task_id="task1").status == "blocked"
    assert gateway.execute("shell_action", {"command": "rm -rf /"}, task_id="task1").status == "blocked"
    assert gateway.execute("shell_action", {"command": 42}, task_id="task1").status == "blocked"
    assert gateway.execute("missing", {}, task_id="task1").status == "blocked"
    assert called == [] and approvals.pending() == []


def test_aut06_no_completion_without_return_goal_match_and_log(tmp_path: Path):
    _, gateway, _, tracker, logs = _services(tmp_path)
    with pytest.raises(ValueError, match="actual execution"):
        tracker.record_observation(task_id="task1", action_ref="fabricated", source="model",
                                   output="I completed it", success=True, goal_met=True)
    gateway.register(RegisteredAction(
        name="partial", domain="research", permission=PermissionLevel.P0,
        parameter_types={}, handler=lambda _: ActionOutcome(True, "Found 2 of 3 items", False, ("one missing",)),
    ))
    gateway.register(RegisteredAction(
        name="crash", domain="research", permission=PermissionLevel.P0,
        parameter_types={}, handler=lambda _: (_ for _ in ()).throw(RuntimeError("failed")),
    ))
    gateway.register(RegisteredAction(
        name="reported_failure", domain="research", permission=PermissionLevel.P0,
        parameter_types={}, handler=lambda _: ActionOutcome(False, "Tool returned an error", False),
    ))
    partial = gateway.execute("partial", {}, task_id="task1")
    assert partial.status == "partially_completed" and partial.evidence_id
    failed = gateway.execute("crash", {}, task_id="task1")
    assert failed.status == "failed" and failed.evidence_id is None
    assert tracker.assess(task_id="task1", action_ref=failed.action_ref).status == "unverified"
    reported = gateway.execute("reported_failure", {}, task_id="task1")
    assert reported.status == "failed" and reported.evidence_id
    assert any(entry["status"] == "failed" for entry in logs.list_by_task("task1"))


def test_application_wires_phase15_services(tmp_path: Path):
    app = create_application(db_path=tmp_path / "app.sqlite3", log_dir=tmp_path / "logs",
                             legacy_json_path=None, auto_start=True)
    try:
        assert app.evidence_tracker is not None
        assert app.initiative_engine is not None
        assert app.execution_gateway is not None
        assert 2 in app.health_check()["migrations"]
        result = app.execution_gateway.execute("read_system_diagnostics", {}, task_id="diagnostic-smoke")
        assert result.status == "completed" and result.evidence_id
        task = app.orchestrator.create_task(Task(description="Check system health", origin="user"))
        app.orchestrator.record_evidence(Evidence(
            task_id=task.id, evidence_type=EvidenceType.SYSTEM_OBSERVATION,
            source="disk_probe", observed_result="SMART media errors observed",
            metadata={"discovery": "SSD may be degraded", "potential_impact": "Data loss",
                      "recommended_action": "Inspect SSD", "permission": "P0",
                      "relevance": 0.95, "severity": "critical"},
        ))
        app.orchestrator.transition_task(task.id, TaskState.COMPLETED)
        detected = app.context.events.list_events(event_type="initiative.detected", task_id=task.id)
        assert len(detected) == 1
        assert detected[0].payload["original_goal"] == "Check system health"
        assert detected[0].payload["proposal"]["discovery"] == "SSD may be degraded"
    finally:
        app.stop()
        app.local_model_provider.close()
