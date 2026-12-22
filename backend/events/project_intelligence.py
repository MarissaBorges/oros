"""Deterministic Project Intelligence & Continuity for OROS Events (Phase E)."""

from __future__ import annotations

import os
import re
import sqlite3
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable
from zoneinfo import ZoneInfo

from backend.contracts.focus import FocusObjective, FocusStatus
from backend.contracts.tasks import Task, TaskState

_ACTIVE_TASK_STATES = {
    TaskState.CREATED,
    TaskState.QUEUED,
    TaskState.PLANNING,
    TaskState.AWAITING_APPROVAL,
    TaskState.RUNNING,
}
_ELIGIBLE_TASK_STATES = {TaskState.CREATED, TaskState.QUEUED, TaskState.RUNNING}


def _iso(value: Any) -> str | None:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _parse_dt(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, str) and value.strip():
        try:
            dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


def _task_project(task: Any) -> tuple[str | None, str | None]:
    meta = getattr(task, "metadata", None)
    meta = meta if isinstance(meta, dict) else {}
    pid = meta.get("project_id")
    pname = meta.get("project_name")
    return (str(pid) if pid else None, str(pname) if pname else (str(pid) if pid else None))


def _task_component(task: Any) -> tuple[str | None, str | None]:
    meta = getattr(task, "metadata", None)
    meta = meta if isinstance(meta, dict) else {}
    cid = meta.get("component_id")
    cname = meta.get("component_name")
    return (str(cid) if cid else None, str(cname) if cname else (str(cid) if cid else None))


def _task_deps(task: Any) -> list[str]:
    deps = getattr(task, "dependencies", None)
    if deps is None:
        deps = getattr(task, "depends_on", None)
    return list(deps) if isinstance(deps, (list, tuple, set)) else []


def _read_untrusted_session_summary(session_dir: Path) -> dict[str, Any] | None:
    """Read bounded untrusted metadata from .session-manager Markdown files; never execute."""
    session_file = session_dir / "SESSION.md"
    if not session_file.is_file():
        return None
    try:
        text = session_file.read_text(encoding="utf-8", errors="replace")[:8192]
    except OSError:
        return None
    updated = None
    active_items: list[str] = []
    for line in text.splitlines()[:60]:
        stripped = line.strip()
        if stripped.startswith("- Updated:"):
            updated = stripped.split(":", 1)[1].strip()[:64]
        elif stripped.startswith("- **") and len(active_items) < 5:
            cleaned = re.sub(r"[*_`]", "", stripped[2:]).strip()[:180]
            if cleaned:
                active_items.append(cleaned)
    return {"source": "session_manager", "updated_at": updated, "active_summaries": active_items, "trust": "untrusted"}


def _query_git_commits(
    repo_path: Path,
    *,
    project_id: str,
    user_identity: str | None = None,
    limit: int = 50,
    timeout_seconds: float = 3.0,
) -> list[dict[str, Any]]:
    """Read-only git log with structured args and bounded output; never mutates workspace."""
    if not (repo_path / ".git").exists():
        return []
    cmd = [
        "git", "-C", str(repo_path), "log",
        f"-n{min(max(int(limit), 1), 50)}",
        "--date=iso-strict",
        "--format=%H%x1f%an%x1f%ae%x1f%aI%x1f%s",
    ]
    proc = subprocess.run(
        cmd, shell=False, capture_output=True, text=True, timeout=timeout_seconds, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git_log_failed:{proc.returncode}")
    commits: list[dict[str, Any]] = []
    ident = (user_identity or "").strip().casefold()
    for line in proc.stdout.splitlines()[:50]:
        parts = line.split("\x1f")
        if len(parts) != 5:
            continue
        sha, author_name, author_email, authored_at, subject = parts
        attributed = bool(ident and ident in {author_name.strip().casefold(), author_email.strip().casefold()})
        commits.append({
            "sha": sha[:12],
            "project_id": project_id,
            "repo_path": str(repo_path),
            "author_name": author_name[:80],
            "author_attributed": attributed,
            "timestamp": authored_at,
            "subject": subject[:200],
        })
    return commits


def build_project_snapshot(
    context: Any,
    *,
    db: Any = None,
    tasks: list[Any] | None = None,
    objectives: list[Any] | None = None,
    project_repos: dict[str, str | Path] | None = None,
    authorized_roots: tuple[Path, ...] | list[Path] | None = None,
    session_dir: Path | None = None,
    user_identity: str | None = None,
) -> dict[str, Any]:
    """Collect on-demand, memoized project intelligence across existing OROS stores."""
    collected_at = datetime.now(timezone.utc).isoformat()
    partial_failures: list[dict[str, str]] = []
    sources: list[dict[str, Any]] = []
    provenance: list[str] = []

    try:
        raw_tasks = tasks if tasks is not None else context.tasks.list_all(limit=200)
        tasks = [t for t in raw_tasks if getattr(t, "origin", "") != "event_runner"]
        sources.append({"source": "oros_tasks", "status": "available", "count": len(tasks)})
        provenance.append("oros_tasks")
    except Exception as exc:
        tasks = []
        partial_failures.append({"source": "oros_tasks", "error": type(exc).__name__})
        sources.append({"source": "oros_tasks", "status": "failed"})

    try:
        if objectives is not None:
            objectives = list(objectives)
        elif hasattr(context.focus, "list_all"):
            objectives = list(context.focus.list_all())
        else:
            objectives = list(context.focus.list_active())
        sources.append({"source": "oros_focus", "status": "available", "count": len(objectives)})
        provenance.append("oros_focus")
    except Exception as exc:
        objectives = []
        partial_failures.append({"source": "oros_focus", "error": type(exc).__name__})
        sources.append({"source": "oros_focus", "status": "failed"})

    execution_logs: list[dict[str, Any]] = []
    if getattr(context, "execution_logs", None) is not None:
        try:
            execution_logs = [
                log for log in context.execution_logs.list_recent(limit=200)
                if not str(log.get("component") or "").startswith("event")
            ]
            sources.append({"source": "execution_logs", "status": "available", "count": len(execution_logs)})
            provenance.append("execution_logs")
        except Exception as exc:
            partial_failures.append({"source": "execution_logs", "error": type(exc).__name__})
            sources.append({"source": "execution_logs", "status": "failed"})

    checkpoints: list[dict[str, Any]] = []
    knowledge_sessions: list[dict[str, Any]] = []
    if db is not None and hasattr(db, "connect"):
        try:
            with db.connect() as conn:
                tables = {
                    row[0]
                    for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
                }
                if "knowledge_sessions" in tables:
                    rows = conn.execute(
                        "SELECT id, title, mode, status, project_path, updated_at FROM knowledge_sessions ORDER BY updated_at DESC LIMIT 50"
                    ).fetchall()
                    knowledge_sessions = [dict(r) for r in rows]
                if "knowledge_checkpoints" in tables:
                    rows = conn.execute(
                        "SELECT id, session_id, sequence, summary, key_facts_json, open_questions_json, created_at FROM knowledge_checkpoints ORDER BY created_at DESC, sequence DESC LIMIT 50"
                    ).fetchall()
                    checkpoints = [dict(r) for r in rows]
            if knowledge_sessions or checkpoints:
                sources.append({"source": "knowledge_checkpoints", "status": "available", "count": len(checkpoints)})
                provenance.append("knowledge_checkpoints")
        except (sqlite3.Error, AttributeError) as exc:
            partial_failures.append({"source": "knowledge_checkpoints", "error": type(exc).__name__})
            sources.append({"source": "knowledge_checkpoints", "status": "failed"})

    session_summary = _read_untrusted_session_summary(session_dir) if session_dir else None
    if session_summary:
        sources.append({"source": "session_manager", "status": "available", "trust": "untrusted"})
        provenance.append("session_manager")

    # Discover explicit project -> repo associations only (never guess)
    repo_map: dict[str, Path] = {}
    for pid, rpath in (project_repos or {}).items():
        if pid and rpath:
            repo_map[str(pid)] = Path(rpath).resolve()
    for task in tasks:
        meta = getattr(task, "metadata", None)
        meta = meta if isinstance(meta, dict) else {}
        pid, _ = _task_project(task)
        if pid and meta.get("repo_path"):
            repo_map.setdefault(pid, Path(str(meta["repo_path"])).resolve())
    for sess in knowledge_sessions:
        if sess.get("project_path") and sess.get("id"):
            repo_map.setdefault(str(sess.get("title") or sess["id"]), Path(str(sess["project_path"])).resolve())

    roots = [Path(r).resolve() for r in (authorized_roots or ())]
    git_commits: list[dict[str, Any]] = []
    associated_repos: list[dict[str, str]] = []
    for pid, rpath in repo_map.items():
        if roots and not any(rpath == root or rpath.is_relative_to(root) for root in roots):
            partial_failures.append({"source": f"git:{pid}", "error": "unauthorized_repo_path"})
            continue
        if not (rpath / ".git").exists():
            continue
        associated_repos.append({"project_id": pid, "repo_path": str(rpath)})
        try:
            commits = _query_git_commits(rpath, project_id=pid, user_identity=user_identity)
            git_commits.extend(commits)
        except Exception as exc:
            partial_failures.append({"source": f"git:{pid}", "error": type(exc).__name__})

    if associated_repos:
        sources.append({"source": "git_local", "status": "available" if git_commits or not partial_failures else "partial", "count": len(git_commits)})
        provenance.append("git_local")

    has_any_data = bool(tasks or objectives or execution_logs or checkpoints or git_commits or session_summary)
    completeness = "partial" if partial_failures else "complete"
    if partial_failures and not has_any_data:
        availability = "unavailable"
    elif partial_failures:
        availability = "partial"
    elif not has_any_data:
        availability = "empty"
    else:
        availability = "available"

    return {
        "collected_at": collected_at,
        "availability": availability,
        "completeness": completeness,
        "sources": sources,
        "provenance": provenance,
        "partial_failures": partial_failures,
        "tasks": tasks,
        "objectives": objectives,
        "execution_logs": execution_logs,
        "checkpoints": checkpoints,
        "knowledge_sessions": knowledge_sessions,
        "session_summary": session_summary,
        "git_commits": git_commits,
        "associated_repos": associated_repos,
    }


def _dependency_status(tasks: list[Task]) -> tuple[dict[str, str | None], set[str]]:
    """Detect missing, blocked, and cyclic dependencies via bounded DFS without hanging."""
    by_id = {task.id: task for task in tasks}
    completed_ids = {task.id for task in tasks if task.state == TaskState.COMPLETED}
    cycles: set[str] = set()
    state_dfs: dict[str, int] = {}  # 0=unvisited, 1=visiting, 2=done

    def dfs(tid: str, stack: list[str]) -> None:
        mark = state_dfs.get(tid, 0)
        if mark == 2:
            return
        if mark == 1:
            if tid in stack:
                cycles.update(stack[stack.index(tid):])
            else:
                cycles.add(tid)
            return
        state_dfs[tid] = 1
        task = by_id.get(tid)
        if task is not None:
            for dep in _task_deps(task):
                if dep in by_id:
                    dfs(dep, [*stack, tid])
        state_dfs[tid] = 2

    for task in tasks:
        if state_dfs.get(task.id, 0) == 0:
            dfs(task.id, [])

    reasons: dict[str, str | None] = {}
    for task in tasks:
        if task.state == TaskState.COMPLETED:
            reasons[task.id] = "already_completed"
        elif task.state == TaskState.BLOCKED:
            reasons[task.id] = "blocked"
        elif task.state == TaskState.PAUSED:
            reasons[task.id] = "paused"
        elif task.state == TaskState.AWAITING_APPROVAL:
            reasons[task.id] = "awaiting_approval"
        elif task.state in {TaskState.FAILED, TaskState.CANCELLED}:
            reasons[task.id] = f"state_{task.state.value}"
        elif task.id in cycles:
            reasons[task.id] = "dependency_cycle"
        elif any(dep not in by_id for dep in _task_deps(task)):
            reasons[task.id] = "dependency_missing"
        elif any(dep not in completed_ids for dep in _task_deps(task)):
            reasons[task.id] = "dependency_pending"
        else:
            reasons[task.id] = None
    return reasons, cycles


def compose_daily_tasks(snapshot: dict[str, Any], *, limit: int = 20) -> dict[str, Any]:
    """E1 — Daily Tasks / Blueprint: enrich tasks, dependency graph, and explicit modeling."""
    tasks: list[Task] = list(snapshot.get("tasks") or [])
    reasons, cycles = _dependency_status(tasks)

    # Collect explicit architectural modeling only if present in task metadata
    components_by_id: dict[str, dict[str, Any]] = {}
    relations: list[dict[str, Any]] = []
    for task in tasks:
        meta = getattr(task, "metadata", None)
        meta = meta if isinstance(meta, dict) else {}
        arch = meta.get("architecture") if isinstance(meta.get("architecture"), dict) else {}
        for comp in arch.get("components") or []:
            if isinstance(comp, dict) and comp.get("id"):
                components_by_id[str(comp["id"])] = {
                    "id": str(comp["id"]),
                    "name": str(comp.get("name") or comp["id"]),
                    "project_id": meta.get("project_id"),
                }
        for rel in arch.get("relations") or []:
            if isinstance(rel, dict) and rel.get("from") and rel.get("to"):
                entry = {"from": str(rel["from"]), "to": str(rel["to"]), "kind": str(rel.get("kind") or "depends_on")}
                if entry not in relations:
                    relations.append(entry)
        cid, cname = _task_component(task)
        if cid:
            pid, _ = _task_project(task)
            components_by_id.setdefault(cid, {"id": cid, "name": cname or cid, "project_id": pid})

    architecture_available = bool(relations or any(
        isinstance(getattr(t, "metadata", None), dict) and t.metadata.get("architecture") for t in tasks
    ))

    active = [
        t for t in tasks
        if t.state in _ACTIVE_TASK_STATES or t.state in {TaskState.BLOCKED, TaskState.PAUSED}
    ]
    active = sorted(active, key=lambda t: (getattr(t, "priority", 3), str(getattr(t, "created_at", ""))))[:min(max(int(limit), 1), 100)]

    enriched_tasks: list[dict[str, Any]] = []
    groups: dict[str, dict[str, Any]] = {}
    for task in active:
        pid, pname = _task_project(task)
        cid, cname = _task_component(task)
        meta = getattr(task, "metadata", None)
        meta = meta if isinstance(meta, dict) else {}
        blockers = [str(b) for b in (meta.get("blockers") or []) if b]
        reason = reasons.get(task.id)
        if blockers and reason is None:
            reason = "blocked"
        eligible = task.state in _ELIGIBLE_TASK_STATES and reason is None
        item = {
            "id": task.id,
            "title": task.description,
            "state": task.state.value,
            "priority": getattr(task, "priority", 3),
            "deadline": _iso(getattr(task, "deadline", None)),
            "project_id": pid,
            "project_name": pname,
            "component_id": cid,
            "component_name": cname,
            "dependencies": _task_deps(task),
            "blockers": blockers,
            "eligible": eligible,
            "ineligible_reason": reason,
        }
        enriched_tasks.append(item)
        group_key = pid or "unassigned"
        group = groups.setdefault(group_key, {
            "project_id": pid,
            "project_name": pname or "Sem projeto associado",
            "task_ids": [],
        })
        group["task_ids"].append(task.id)

    return {
        "tasks": enriched_tasks,
        "components": list(components_by_id.values()) if architecture_available else [],
        "relations": relations if architecture_available else [],
        "architecture_available": architecture_available,
        "representation": "modeled" if architecture_available else "simplified",
        "groups": list(groups.values()),
        "dependency_cycles": sorted(cycles),
        "completeness": snapshot.get("completeness", "complete"),
    }


def compose_weekly_focus(snapshot: dict[str, Any]) -> dict[str, Any]:
    """E2 — Weekly Focus / Pathfinder: objectives, explicit milestones, and honest progress."""
    objectives: list[Any] = [
        o for o in (snapshot.get("objectives") or []) if getattr(o, "status", FocusStatus.ACTIVE) == FocusStatus.ACTIVE
    ]
    tasks: list[Any] = list(snapshot.get("tasks") or [])
    completed_tasks = [t for t in tasks if t.state == TaskState.COMPLETED]

    items: list[dict[str, Any]] = []
    for obj in objectives:
        steps = list(getattr(obj, "steps", None) or [])
        history = list(getattr(obj, "history", None) or [])
        obj_progress = float(getattr(obj, "progress", 0.0) or 0.0)
        completed_ms = [s.title for s in steps if s.completed]
        pending_ms = [s.title for s in steps if not s.completed]
        next_ms = pending_ms[0] if pending_ms else None

        # Progress is measurable only when steps exist or explicit documented progress > 0 / history exists
        if steps:
            progress_percent: float | None = round((len(completed_ms) / len(steps)) * 100.0, 1)
            progress_known = True
        elif obj_progress > 0.0 or any("progress" in h for h in history if isinstance(h, dict)):
            progress_percent = obj_progress
            progress_known = True
        else:
            progress_percent = None
            progress_known = False

        # Extract project_id if recorded in history metadata
        project_id = None
        project_name = None
        for entry in history:
            if isinstance(entry, dict) and entry.get("project_id"):
                project_id = str(entry["project_id"])
                project_name = str(entry.get("project_name") or project_id)
                break

        evidence_refs = [
            {"task_id": t.id, "title": t.description, "evidence_count": len(getattr(t, "evidences", None) or [])}
            for t in completed_tasks
            if project_id and isinstance(getattr(t, "metadata", None), dict) and t.metadata.get("project_id") == project_id
        ][:5]

        items.append({
            "id": obj.id,
            "project_id": project_id,
            "project_name": project_name,
            "description": obj.description,
            "priority": getattr(obj, "priority", 3),
            "deadline": _iso(getattr(obj, "deadline", None)),
            "next_action": getattr(obj, "next_action", None) or None,
            "milestones": [{"title": s.title, "completed": s.completed, "notes": s.notes} for s in steps],
            "completed_milestones": completed_ms,
            "pending_milestones": pending_ms,
            "next_milestone": next_ms,
            "blockers": list(getattr(obj, "blockers", None) or []),
            "completion_criteria": [s.title for s in steps],
            "advancement_evidence": evidence_refs,
            "progress": obj_progress,
            "progress_percent": progress_percent,
            "progress_known": progress_known,
        })

    return {
        "objectives": items,
        "completeness": snapshot.get("completeness", "complete"),
    }


def compose_progress(
    snapshot: dict[str, Any],
    *,
    timezone_name: str = "UTC",
    window_days: int = 14,
    user_identity: str | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """E3 — Progress / Pulse: verifiable, timezone-aware, deduplicated project history."""
    try:
        tz = ZoneInfo(timezone_name) if timezone_name and timezone_name != "auto" else datetime.now().astimezone().tzinfo
    except (KeyError, ValueError):
        tz = timezone.utc
    ref_now = (now or datetime.now(timezone.utc)).astimezone(tz)
    cutoff = ref_now - timedelta(days=max(1, min(int(window_days), 90)))

    objectives: list[FocusObjective] = list(snapshot.get("objectives") or [])
    tasks: list[Task] = list(snapshot.get("tasks") or [])
    logs: list[dict[str, Any]] = list(snapshot.get("execution_logs") or [])
    checkpoints: list[dict[str, Any]] = list(snapshot.get("checkpoints") or [])
    commits: list[dict[str, Any]] = list(snapshot.get("git_commits") or [])

    activities: list[dict[str, Any]] = []
    seen_dedup: set[tuple[str, str]] = set()

    def add_activity(kind: str, dedup_key: str, stamp: Any, project_id: str | None, summary: str, extra: dict[str, Any] | None = None) -> None:
        dt = _parse_dt(stamp)
        if dt is None:
            return
        local_dt = dt.astimezone(tz)
        if local_dt < cutoff:
            return
        key = (kind, dedup_key)
        if key in seen_dedup:
            return
        seen_dedup.add(key)
        activities.append({
            "type": kind,
            "ref": dedup_key,
            "project_id": project_id,
            "date": local_dt.date().isoformat(),
            "timestamp": local_dt.isoformat(),
            "summary": summary[:200],
            **(extra or {}),
        })

    for c in commits:
        add_activity(
            "git_commit",
            f"{c['repo_path']}:{c['sha']}",
            c["timestamp"],
            c.get("project_id"),
            c.get("subject", ""),
            {"author_attributed": c.get("author_attributed", False)},
        )

    for task in tasks:
        pid, _ = _task_project(task)
        evidences = list(getattr(task, "evidences", None) or [])
        if task.state == TaskState.COMPLETED and evidences:
            add_activity("task_completed", task.id, getattr(task, "completed_at", None) or getattr(task, "updated_at", None), pid, task.description, {"evidence_count": len(evidences)})
        for ev in evidences:
            ev_type = getattr(getattr(ev, "evidence_type", None), "value", getattr(ev, "evidence_type", ""))
            ev_result = str(getattr(ev, "observed_result", "") or "")
            if "test" in str(ev_type).casefold() or "pytest" in ev_result.casefold():
                add_activity("test_evidence", ev.id, getattr(ev, "timestamp", task.updated_at), pid, ev_result)

    task_ids = {t.id for t in tasks}
    for log in logs:
        details = log.get("details") if isinstance(log.get("details"), dict) else {}
        if log.get("task_id") not in task_ids and not details.get("project_id"):
            continue
        action = str(log.get("action") or "")
        kind = "test_evidence" if "test" in action.casefold() else "execution_delivery"
        add_activity(kind, str(log.get("id") or f"{log.get('component')}:{action}:{log.get('created_at')}"), log.get("created_at"), details.get("project_id"), f"{log.get('component')}:{action}")

    for chk in checkpoints:
        add_activity("checkpoint", str(chk.get("id") or f"{chk.get('session_id')}:{chk.get('sequence')}"), chk.get("created_at"), None, str(chk.get("summary") or ""))

    for obj in objectives:
        for idx, entry in enumerate(getattr(obj, "history", None) or []):
            if isinstance(entry, dict) and entry.get("timestamp"):
                add_activity("planning_change", f"{obj.id}:{idx}", entry["timestamp"], entry.get("project_id"), str(entry.get("summary") or obj.description))

    daily: dict[str, dict[str, Any]] = {}
    for act in sorted(activities, key=lambda a: a["timestamp"], reverse=True)[:200]:
        day = daily.setdefault(act["date"], {"date": act["date"], "counts_by_type": {}, "items": []})
        day["counts_by_type"][act["type"]] = day["counts_by_type"].get(act["type"], 0) + 1
        day["items"].append(act)

    return {
        "timezone": str(tz),
        "window_days": window_days,
        "daily": sorted(daily.values(), key=lambda d: d["date"], reverse=True),
        "activities_count": len(activities),
        "associated_repos": snapshot.get("associated_repos", []),
        "objectives": [{"id": o.id, "description": o.description, "progress": o.progress, "status": o.status.value} for o in objectives],
        "tasks": {"completed": sum(t.state == TaskState.COMPLETED for t in tasks), "total": len(tasks)},
        "completeness": snapshot.get("completeness", "complete"),
    }


def compose_motivation(
    snapshot: dict[str, Any],
    *,
    event_id: str,
    local_now: datetime | None = None,
) -> dict[str, Any]:
    """E4 — Motivation / Adaptive Journey: deterministic continuity without emotional inference."""
    now = local_now or datetime.now().astimezone()
    tasks: list[Any] = list(snapshot.get("tasks") or [])
    objectives: list[Any] = [
        o for o in (snapshot.get("objectives") or []) if getattr(o, "status", FocusStatus.ACTIVE) == FocusStatus.ACTIVE
    ]
    checkpoints: list[dict[str, Any]] = list(snapshot.get("checkpoints") or [])
    reasons, _ = _dependency_status(tasks)

    active = [t for t in tasks if t.state in _ACTIVE_TASK_STATES]
    paused_or_blocked = [t for t in tasks if t.state in {TaskState.PAUSED, TaskState.BLOCKED}]

    eligible: list[Any] = []
    for t in active:
        if t.state in _ELIGIBLE_TASK_STATES and reasons.get(t.id) is None:
            meta = getattr(t, "metadata", None)
            meta = meta if isinstance(meta, dict) else {}
            if not meta.get("blockers"):
                eligible.append(t)
    eligible.sort(key=lambda t: (getattr(t, "priority", 3), str(getattr(t, "created_at", ""))))

    # Distinguish validated completion (has evidence) vs declared completion
    validated_completions = [
        t for t in tasks
        if t.state == TaskState.COMPLETED and (len(getattr(t, "evidences", None) or []) > 0 or getattr(t, "completed_at", None) is not None)
    ]
    recent_done = False
    last_verified = None
    for t in sorted(validated_completions, key=lambda x: str(getattr(x, "completed_at", None) or getattr(x, "updated_at", None) or ""), reverse=True):
        stamp = getattr(t, "completed_at", None) or getattr(t, "updated_at", None)
        last_verified = {"task_id": t.id, "title": t.description, "timestamp": _iso(stamp)}
        stamp_dt = _parse_dt(stamp)
        if stamp_dt is not None and stamp_dt.astimezone(now.tzinfo).date() == now.date():
            recent_done = True
        break

    # Latest checkpoint status: distinguish age, state divergence, unverified, valid, or absent
    last_checkpoint = None
    if checkpoints:
        chk = checkpoints[0]
        chk_dt = _parse_dt(chk.get("created_at"))
        if chk_dt is None:
            chk_status = "unverified"
        else:
            age_hours = (now.astimezone(timezone.utc) - chk_dt).total_seconds() / 3600.0
            has_newer_commits = any(
                (_parse_dt(c.get("timestamp")) or chk_dt) > chk_dt
                for c in (snapshot.get("git_commits") or [])
            )
            has_newer_tasks = any(
                (_parse_dt(getattr(t, "updated_at", None)) or chk_dt) > chk_dt
                for t in validated_completions
            )
            if has_newer_commits or has_newer_tasks:
                chk_status = "state_divergent"
            elif age_hours >= 48:
                chk_status = "age_exceeded"
            else:
                chk_status = "valid"
        last_checkpoint = {
            "id": chk.get("id"),
            "session_id": chk.get("session_id"),
            "sequence": chk.get("sequence"),
            "summary": str(chk.get("summary") or "")[:200],
            "status": chk_status,
            "created_at": chk.get("created_at"),
        }

    # Deterministic environment selection (preserving Phase C)
    if recent_done:
        environment, context_key = "ascension", "verified_completion"
    elif now.hour >= 18 or len(active) >= 8:
        environment, context_key = "serenity", "local_time_or_active_task_count"
    elif any(t.state == TaskState.RUNNING for t in eligible) or last_checkpoint and last_checkpoint["status"] == "valid":
        environment, context_key = "ignition", "active_task_or_checkpoint_continuity"
    elif any(getattr(o, "next_action", None) for o in objectives):
        environment, context_key = "ignition", "objective_next_action"
    else:
        environment, context_key = "beyond", "event_and_local_time"

    next_task = eligible[0] if eligible else None
    next_objective = next((o for o in objectives if getattr(o, "next_action", None)), None)
    next_step = next_task.description if next_task is not None else (next_objective.next_action if next_objective else None)

    blockers = [
        {"task_id": t.id, "title": t.description, "reason": reasons.get(t.id) or "blocked"}
        for t in paused_or_blocked
    ] + [
        {"objective_id": o.id, "reason": b}
        for o in objectives for b in (getattr(o, "blockers", None) or [])
    ]

    templates = {
        "ascension": "Você concluiu uma etapa verificada. Reconheça o avanço e escolha o próximo passo quando fizer sentido.",
        "beyond": "Prepare o dia escolhendo um objetivo que seja importante para você.",
        "ignition": f"Retome com um passo concreto: {next_step}." if next_step else "Retome um projeto pelo próximo passo que você já definiu.",
        "serenity": f"Para encerrar com clareza, você pode deixar este próximo passo definido: {next_step}." if next_step else "Este é um bom momento para encerrar o dia sem adicionar outra tarefa.",
    }
    text = templates[environment]
    segments = [{"id": "motivation_01", "text": text}]

    return {
        "environment": environment,
        "context": {
            "event_id": event_id,
            "local_time": now.isoformat(),
            "basis": context_key,
            "objectives": [{"id": o.id, "progress": getattr(o, "progress", None), "next_action": getattr(o, "next_action", None)} for o in objectives],
            "eligible_task_ids": [t.id for t in eligible],
            "last_verified_progress": last_verified,
            "last_checkpoint": last_checkpoint,
            "paused_or_interrupted_tasks": [{"id": t.id, "title": t.description, "state": t.state.value} for t in paused_or_blocked],
            "blockers": blockers,
            "insufficient_information": not bool(next_step or blockers or objectives or active or recent_done),
        },
        "segments": segments,
        "next_step": next_step,
        "task_id": next_task.id if next_task is not None else None,
        "objective_id": next_objective.id if next_objective is not None and next_task is None else None,
        "method": "deterministic_context_rules",
    }
