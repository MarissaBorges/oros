"""Focused tests for OROS Events Cinematic Phase E (Project Intelligence & Continuity)."""

from __future__ import annotations

import os
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from backend.app.bootstrap import create_application
from backend.contracts.event_execution import EventModule
from backend.contracts.event_triggers import EventActivation
from backend.contracts.evidence import Evidence, EvidenceType
from backend.contracts.focus import FocusObjective, FocusStatus, FocusStep
from backend.contracts.tasks import Task, TaskState
from backend.events.project_intelligence import (
    build_project_snapshot,
    compose_daily_tasks,
    compose_motivation,
    compose_progress,
    compose_weekly_focus,
)
from backend.infrastructure.persistence.database import SQLiteDatabase
from backend.integrations.newsletters import NewsletterPresentationStore, route_newsletter


def _evidence(task_id: str, summary: str = "pytest ok") -> Evidence:
    return Evidence(task_id=task_id, evidence_type=EvidenceType.TEST_RESULT, source="pytest", observed_result=summary)


def test_e1_daily_tasks_architecture_and_dependency_graph():
    now = datetime.now(timezone.utc)
    done = Task(
        id="t-done", description="Setup DB", origin="user", state=TaskState.COMPLETED,
        evidences=[_evidence("t-done")], created_at=now - timedelta(hours=2), updated_at=now - timedelta(hours=1),
    )
    ready = Task(
        id="t-ready", description="Build API", origin="user", priority=1, dependencies=["t-done"],
        metadata={"project_id": "oros", "project_name": "OROS", "component_id": "api", "component_name": "API"},
    )
    pending = Task(
        id="t-pending", description="Deploy API", origin="user", dependencies=["t-ready"],
        metadata={"project_id": "oros"},
    )
    missing = Task(
        id="t-missing", description="Orphan dep", origin="user", dependencies=["non-existent"],
    )
    cyc_a = Task(id="t-ca", description="Cycle A", origin="user", dependencies=["t-cb"])
    cyc_b = Task(id="t-cb", description="Cycle B", origin="user", dependencies=["t-ca"])

    # Without explicit architecture modeling -> simplified grouping, unassigned preserved
    snap_simple = {"tasks": [done, ready, pending, missing, cyc_a, cyc_b], "completeness": "complete"}
    res_simple = compose_daily_tasks(snap_simple)
    assert res_simple["architecture_available"] is False
    assert res_simple["representation"] == "simplified"
    by_id = {t["id"]: t for t in res_simple["tasks"]}
    assert by_id["t-ready"]["eligible"] is True and by_id["t-ready"]["component_id"] == "api"
    assert by_id["t-pending"]["ineligible_reason"] == "dependency_pending"
    assert by_id["t-missing"]["ineligible_reason"] == "dependency_missing"
    assert by_id["t-ca"]["ineligible_reason"] == "dependency_cycle"
    assert by_id["t-cb"]["ineligible_reason"] == "dependency_cycle"
    assert any(g["project_id"] is None and "t-missing" in g["task_ids"] for g in res_simple["groups"])

    # With explicit architecture modeling -> modeled components & relations
    modeled_task = Task(
        id="t-arch", description="Wire UI", origin="user",
        metadata={
            "project_id": "oros",
            "architecture": {
                "components": [{"id": "ui", "name": "Frontend UI"}, {"id": "api", "name": "API"}],
                "relations": [{"from": "ui", "to": "api", "kind": "calls"}],
            },
        },
    )
    res_modeled = compose_daily_tasks({"tasks": [ready, modeled_task], "completeness": "complete"})
    assert res_modeled["architecture_available"] is True
    assert res_modeled["representation"] == "modeled"
    assert len(res_modeled["relations"]) == 1


def test_e2_weekly_focus_milestones_and_unknown_vs_zero_progress():
    obj_with_steps = FocusObjective(
        id="foc-1", description="Phase E", priority=1,
        steps=[FocusStep(title="Audit", completed=True), FocusStep(title="Tests", completed=False)],
        next_action="Write tests",
        history=[{"project_id": "oros", "project_name": "OROS"}],
    )
    obj_zero_steps = FocusObjective(
        id="foc-2", description="Zero progress", priority=2,
        steps=[FocusStep(title="Start", completed=False)],
    )
    obj_unknown = FocusObjective(
        id="foc-3", description="No milestones", priority=3, progress=0.0,
    )
    res = compose_weekly_focus({
        "objectives": [obj_with_steps, obj_zero_steps, obj_unknown],
        "tasks": [Task(id="t1", description="Done", origin="user", state=TaskState.COMPLETED, evidences=[_evidence("t1")], metadata={"project_id": "oros"})],
        "completeness": "complete",
    })
    by_id = {o["id"]: o for o in res["objectives"]}
    assert by_id["foc-1"]["progress_known"] is True and by_id["foc-1"]["progress_percent"] == 50.0
    assert by_id["foc-1"]["next_milestone"] == "Tests"
    assert len(by_id["foc-1"]["advancement_evidence"]) == 1
    assert by_id["foc-2"]["progress_known"] is True and by_id["foc-2"]["progress_percent"] == 0.0
    assert by_id["foc-3"]["progress_known"] is False and by_id["foc-3"]["progress_percent"] is None


def test_e3_progress_git_repo_timezone_and_deduplication(tmp_path):
    repo = tmp_path / "demo_repo"
    repo.mkdir()
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "Ada Lovelace", "GIT_AUTHOR_EMAIL": "ada@example.org",
        "GIT_COMMITTER_NAME": "Ada Lovelace", "GIT_COMMITTER_EMAIL": "ada@example.org",
    }
    subprocess.run(["git", "init", str(repo)], check=True, capture_output=True)
    (repo / "README.md").write_text("hi\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "README.md"], check=True, capture_output=True)
    # 2026-12-22T01:30:00Z is 2026-12-21T22:30:00-03:00 in America/Sao_Paulo
    commit_env = {**env, "GIT_AUTHOR_DATE": "2026-12-22T01:30:00Z", "GIT_COMMITTER_DATE": "2026-12-22T01:30:00Z"}
    subprocess.run(["git", "-C", str(repo), "commit", "-m", "feat: initial"], env=commit_env, check=True, capture_output=True)

    ctx = SimpleNamespace(
        tasks=SimpleNamespace(list_all=lambda limit=200: [
            Task(id="t1", description="Done", origin="user", state=TaskState.COMPLETED, evidences=[_evidence("t1")], metadata={"project_id": "demo", "repo_path": str(repo)}),
        ]),
        focus=SimpleNamespace(list_all=lambda: []),
        execution_logs=SimpleNamespace(list_recent=lambda limit=200: [
            {"id": "x1", "component": "runner", "action": "test_run", "status": "ok", "details": {"project_id": "demo"}, "created_at": "2026-12-22T10:00:00Z"},
            {"id": "x1", "component": "runner", "action": "test_run", "status": "ok", "details": {"project_id": "demo"}, "created_at": "2026-12-22T10:00:00Z"},
        ]),
    )
    snap = build_project_snapshot(ctx, authorized_roots=[tmp_path], user_identity="ada@example.org")
    assert len(snap["git_commits"]) == 1
    assert snap["git_commits"][0]["author_attributed"] is True

    now_ref = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)
    prog_sp = compose_progress(snap, timezone_name="America/Sao_Paulo", now=now_ref)
    commit_items = [item for day in prog_sp["daily"] for item in day["items"] if item["type"] == "git_commit"]
    assert commit_items[0]["date"] == "2026-12-21"
    test_items = [item for day in prog_sp["daily"] for item in day["items"] if item["type"] == "test_evidence"]
    # x1 log deduplicated + t1 evidence preserved
    assert len([i for i in test_items if i["ref"] == "x1"]) == 1


def test_e4_motivation_checkpoints_and_no_eligible_task():
    now = datetime(2026, 12, 22, 10, 0, tzinfo=timezone.utc)
    blocked = Task(id="t-blk", description="Blocked work", origin="user", state=TaskState.BLOCKED)
    valid_chk = {"id": "chk-1", "session_id": "s1", "sequence": 1, "summary": "Resume API", "created_at": (now - timedelta(hours=2)).isoformat()}
    res_valid = compose_motivation({"tasks": [blocked], "objectives": [], "checkpoints": [valid_chk]}, event_id="cheguei", local_now=now)
    assert res_valid["environment"] == "ignition"
    assert res_valid["context"]["last_checkpoint"]["status"] == "valid"
    assert res_valid["next_step"] is None
    assert len(res_valid["context"]["blockers"]) == 1

    old_chk = {"id": "chk-2", "session_id": "s1", "sequence": 1, "summary": "Old", "created_at": (now - timedelta(hours=72)).isoformat()}
    res_old = compose_motivation({"tasks": [], "objectives": [], "checkpoints": [old_chk]}, event_id="bom_dia", local_now=now)
    assert res_old["context"]["last_checkpoint"]["status"] == "age_exceeded"
    assert res_old["environment"] == "beyond"


def test_e5_shared_snapshot_partial_failure_and_zero_llm(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.user_prefs.USER_PREFS_FILE", tmp_path / "user.json")
    app = create_application(db_path=tmp_path / "e5.sqlite3", log_dir=tmp_path / "logs", legacy_json_path=None, auto_start=True, recover_on_start=False)
    try:
        calls = {"tasks": 0, "focus": 0}
        orig_tasks = app.context.tasks.list_all
        orig_focus = app.context.focus.list_all
        app.context.tasks.save(Task(id="t-e5", description="Real task", origin="user"))

        def counted_tasks(limit=200):
            calls["tasks"] += 1
            return orig_tasks(limit=limit)

        def counted_focus():
            calls["focus"] += 1
            return orig_focus()

        app.context.tasks.list_all = counted_tasks
        app.context.focus.list_all = counted_focus
        app.context.execution_logs.list_recent = lambda limit=200: (_ for _ in ()).throw(RuntimeError("log_io_error"))

        activation = EventActivation(activation_id="act-e5", event_id="cheguei", trigger_id="trig", source="manual", trace_id="tr-e5", conditions={"passed": True, "checks": {}})
        snapshots = {"lock": __import__("threading").RLock(), "values": {}}
        results = [
            app.event_runner._execute_module_with_snapshots(EventModule(id=mid), activation, "exec-e5", snapshots)
            for mid in ("daily_tasks", "weekly_focus", "progress", "motivation")
        ]
        assert calls["tasks"] == 1 and calls["focus"] == 1
        assert all(r.tokens_used == 0 for r in results)
        assert all(r.data_completeness == "partial" for r in results)
        assert all(r.data_schema_version == 1 for r in results)
    finally:
        app.stop()


def test_e6_newsletter_presentation_persistence_states(tmp_path):
    db = SQLiteDatabase(tmp_path / "nl.sqlite3")
    store = NewsletterPresentationStore(db)
    store.record_state("msg-1", "collected", source="The News", subject="Ed 1")
    store.record_state("msg-1", "selected", source="The News", subject="Ed 1")
    # Selected != presented: still eligible for Relay
    assert "msg-1" not in store.presented_ids()
    prefs = {"newsletterRules": [{"senders": ["news@example.org"], "destinations": ["news", "email"]}], "excludePresentedNewslettersFromRelay": True}
    record = {"id": "msg-1", "message_id": "msg-1", "title": "Ed 1", "source": "The News", "sender": "news@example.org", "url": "https://example.org/1"}
    routed_before = route_newsletter(record, prefs, presented_message_ids=store.presented_ids())
    assert routed_before is not None and "email" in routed_before.destinations

    # Explicit confirmation marks presented -> excluded from Relay
    store.record_state("msg-1", "presented")
    assert "msg-1" in store.presented_ids()
    routed_after = route_newsletter(record, prefs, presented_message_ids=store.presented_ids())
    assert routed_after is not None and "email" not in routed_after.destinations

    # Interrupted state tracked distinctly
    store.record_state("msg-2", "interrupted")
    assert store.get_state("msg-2")["state"] == "interrupted"
