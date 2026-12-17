"""Unified persistent Task + Guardian approval + ExecutionGateway lifecycle."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Literal

from pydantic import Field

from backend.contracts.common import BaseContract
from backend.contracts.policies import PermissionLevel
from backend.contracts.tasks import Task, TaskState
from backend.guardian import Guardian, canonical_args_digest
from backend.observability.tracing import (
    get_active_tracer,
    get_trace_carrier,
    restore_trace_context,
)


class VaultOperationArgs(BaseContract):
    op: Literal["write", "append", "delete"]
    path: str = Field(min_length=1, max_length=500)
    content: str = ""


class DesktopActionArgs(BaseContract):
    op: Literal["open_url", "focus_window", "war_room"]
    url: str = ""
    focus_window: str = ""
    match: str = ""
    war_room_project: str = ""


class SentinelMaintenanceArgs(BaseContract):
    op: Literal["system_update", "restart_service", "paccache", "fix_update"]
    unit: str = ""
    code: str = ""


_NOTIFIED_LOCK = threading.Lock()
_NOTIFIED_TASK_IDS: set[str] = set()
_REQUEST_LOCK = threading.Lock()


def _resolve_app(app: Any | None = None) -> Any:
    if app is not None:
        return app
    from backend.app.bootstrap import get_application

    return get_application()


def _resolve_gateway_binding(
    app: Any,
    task: Task,
    handler_name: str,
    handler_args: dict[str, Any],
) -> tuple[str, str, PermissionLevel, dict[str, Any], dict[str, Any]] | None:
    """Return (gw_action_name, domain, intrinsic_level, gw_args, updated_handler_args) or None if P0."""
    if handler_name == "antigravity_task":
        from backend.tools.antigravity.adapter import AntigravityTaskRequest

        raw_req = dict(handler_args.get("request") or {})
        req = AntigravityTaskRequest.model_validate(raw_req)
        level = PermissionLevel.P2 if req.mode != "plan" else PermissionLevel.P1
        action_name = "antigravity_execute" if req.mode != "plan" else "antigravity_plan"
        domain = "shell" if req.mode != "plan" else "terminal_workspace"
        return action_name, domain, level, req.model_dump(exclude_none=True), dict(handler_args)

    if handler_name == "terminal_command":
        from backend.tools.terminal.command_executor import CommandRequest

        req = CommandRequest(
            command=str(handler_args.get("command") or ""),
            args=[str(a) for a in (handler_args.get("args") or ())],
            working_dir=handler_args.get("working_dir"),
            timeout_seconds=float(handler_args.get("timeout_seconds", 30.0)),
            max_output_bytes=int(handler_args.get("max_output_bytes", 65536)),
        )
        cls = app.command_executor.classify_and_validate(req)
        gw_args = {
            "command": req.command,
            "args": list(req.args),
            "working_dir": str(cls.resolved_working_dir),
            "timeout_seconds": float(req.timeout_seconds),
            "max_output_bytes": int(req.max_output_bytes),
        }
        updated_args = {**handler_args, **gw_args}
        return cls.tool_name, cls.domain, cls.permission, gw_args, updated_args

    if handler_name == "vault_operation":
        args = VaultOperationArgs.model_validate(handler_args)
        if args.op == "delete":
            return "vault_delete_note", "files_delete", PermissionLevel.P3, args.model_dump(), args.model_dump()
        return "vault_write_note", "vault", PermissionLevel.P2, args.model_dump(), args.model_dump()

    if handler_name == "desktop_action":
        args = DesktopActionArgs.model_validate(handler_args)
        return "desktop_execute", "desktop", PermissionLevel.P2, args.model_dump(), args.model_dump()

    if handler_name == "sentinel_maintenance":
        args = SentinelMaintenanceArgs.model_validate(handler_args)
        return "sentinel_execute", "packages", PermissionLevel.P3, args.model_dump(), args.model_dump()

    return None


def request_task_approval(
    *,
    action: str,
    resource: str,
    handler_name: str,
    handler_args: dict[str, Any],
    origin: str,
    title: str = "",
    conversation_id: int | None = None,
    session_id: str | None = None,
    priority: int = 3,
    require_approval: bool = False,
    guardian: Guardian | None = None,
    app: Any | None = None,
) -> dict[str, Any]:
    """Classify an operation; if approval is needed, persist Task(AWAITING_APPROVAL) + bound Guardian record."""
    g = guardian or Guardian()
    outcome = g.classify_detailed(action, resource)
    if outcome.decision == "blocked":
        return {
            "id": None,
            "task_id": None,
            "risk_level": outcome.risk_level,
            "permission": outcome.permission.value,
            "status": "blocked",
            "allowed": False,
            "blocked": True,
            "reason": outcome.reason,
        }

    normalized_args, args_sha256 = canonical_args_digest(handler_name, handler_args, resource)
    dedup_key = f"{handler_name}:{args_sha256}"

    if outcome.decision in {"allowed_default", "allowed_by_rule"} and not require_approval:
        auth = g.authorize(
            action,
            resource,
            tool_name=handler_name,
            handler_args=normalized_args,
            origin=origin,
            conversation_id=conversation_id,
        )
        return {**auth, "task_id": None}

    application = _resolve_app(app)
    runtime = application.background_runtime

    # Serialize pending check+create across concurrent & cross-channel callers.
    with _REQUEST_LOCK:
        now = time.time()
        for existing in runtime.list_tasks(state=TaskState.AWAITING_APPROVAL):
            if existing.metadata.get("dedup_key") != dedup_key:
                continue
            gid = str(existing.metadata.get("guardian_id") or "").strip()
            row = g.get(gid) if gid else None
            if row and row["status"] == "pending" and (row.get("expires_at") is None or float(row["expires_at"]) > now):
                return {
                    "id": row["id"],
                    "task_id": existing.id,
                    "risk_level": row["risk_level"],
                    "permission": outcome.permission.value,
                    "status": "pending",
                    "allowed": False,
                    "blocked": False,
                    "reason": row.get("reason") or outcome.reason,
                    "expires_at": row.get("expires_at"),
                    "origin": existing.origin or origin,
                    "tool_name": handler_name,
                    "handler_args": normalized_args,
                    "deduplicated": True,
                }

        trace_carrier = get_trace_carrier()
        task = Task(
            description=title or action,
            origin=origin,
            priority=priority,
            required_permissions=[outcome.permission],
            required_resources={"exclusive_keys": ["tasks-module-serial"], "cpu_slots": 1},
            session_id=session_id,
            metadata={
                "title": title or action,
                "project": resource or "oros",
                "origin": origin,
                "conversation_id": conversation_id,
                "handler_permission": outcome.permission.value,
                "args_sha256": args_sha256,
                **({"_trace": trace_carrier} if trace_carrier else {}),
            },
        )
        created_task, _ = runtime.create_awaiting_approval_task(
            task,
            handler_name=handler_name,
            handler_args=normalized_args,
            dedup_key=dedup_key,
            recoverable=True,
            idempotent=False,
            pausable=True,
        )
        try:
            auth = g.authorize(
                action,
                resource,
                reason=f"{origin}:{outcome.permission.value}",
                require_approval=True,
                task_id=created_task.id,
                tool_name=handler_name,
                handler_args=normalized_args,
                origin=origin,
                conversation_id=conversation_id,
            )
        except Exception:
            try:
                runtime.cancel_task(created_task.id, reason="guardian_record_failed")
            except Exception:
                pass
            raise

        application.context.tasks.update_metadata(
            created_task.id,
            {"guardian_id": auth["id"], "expires_at": auth.get("expires_at")},
        )
        tracer = get_active_tracer()
        if tracer is not None and trace_carrier.get("trace_id"):
            tracer.update_trace(
                trace_carrier["trace_id"],
                status="awaiting_approval",
                task_id=created_task.id,
                approval_id=auth["id"],
            )
        return {**auth, "task_id": created_task.id}


def approve_and_enqueue_task(
    record_id: str,
    *,
    approved_by: str = "operator",
    execute: bool = True,
    guardian: Guardian | None = None,
    app: Any | None = None,
) -> tuple[dict[str, Any], int]:
    """Approve a pending Guardian record and, when bound to a Task, dispatch it safely."""
    g = guardian or Guardian()
    g.expire_stale()
    row = g.get(record_id)
    if row is None:
        return {"ok": False, "error": "Aprovação não encontrada"}, 404
    if row["status"] != "pending":
        return {"ok": False, "error": f"Aprovação não está pendente (status={row['status']})"}, 409

    outcome = g.classify_detailed(row["action"], row["resource"])
    if outcome.decision == "blocked":
        g.reject(record_id)
        if row.get("task_id"):
            try:
                _resolve_app(app).background_runtime.cancel_task(row["task_id"], reason=outcome.reason)
            except Exception:
                pass
        return {"ok": False, "error": outcome.reason}, 403

    task_id = str(row.get("task_id") or "").strip()
    if not execute or not task_id:
        res = g.approve(record_id, approved_by=approved_by)
        return {**res, "task_id": task_id or None}, 200 if res["ok"] else 409

    application = _resolve_app(app)
    task = application.context.tasks.get(task_id)
    if task is None:
        return {"ok": False, "error": f"Tarefa vinculada '{task_id}' não encontrada"}, 404
    if task.state != TaskState.AWAITING_APPROVAL:
        return {"ok": False, "error": f"Tarefa '{task_id}' está em estado '{task.state.value}'"}, 409
    if task.metadata.get("guardian_id") and task.metadata.get("guardian_id") != record_id:
        return {"ok": False, "error": "Vínculo Guardian da tarefa não confere"}, 403

    handler_name = str(task.metadata.get("handler_name") or "").strip()
    handler_args = dict(task.metadata.get("handler_args") or {})
    if not handler_name or not application.background_runtime.has_handler(handler_name):
        return {"ok": False, "error": f"Handler '{handler_name}' inválido ou não registrado"}, 400

    _, current_digest = canonical_args_digest(handler_name, handler_args, row["resource"])
    if row.get("args_sha256") and row["args_sha256"] != current_digest:
        return {"ok": False, "error": "Argumentos da tarefa divergem da autorização original"}, 403

    try:
        binding = _resolve_gateway_binding(application, task, handler_name, handler_args)
    except Exception as exc:
        return {"ok": False, "error": f"Validação pré-execução falhou: {exc}"}, 400

    res = g.approve(record_id, approved_by=approved_by)
    if not res.get("ok"):
        return res, 409

    gateway_approval_id: str | None = None
    updated_args = dict(handler_args)
    if binding is not None:
        gw_action, gw_domain, gw_level, gw_args, updated_args = binding
        if gw_level > PermissionLevel.P1 or outcome.decision == "requires_approval":
            gateway_approval_id = application.approval_manager.request(
                gw_action, gw_domain, gw_level, gw_args, task.id
            )
            actor = approved_by.strip() or "operator"
            if actor.casefold() in {"model", "llm", "assistant"}:
                actor = "operator"
            if not application.approval_manager.approve(gateway_approval_id, approved_by=actor):
                return {"ok": False, "error": "Não foi possível vincular aprovação ao ExecutionGateway"}, 409
            updated_args["approval_id"] = gateway_approval_id

    consumed = g.consume_approved(
        record_id,
        row["action"],
        row["resource"],
        task_id=task.id,
        args_sha256=row.get("args_sha256") or None,
    )
    if not consumed:
        if gateway_approval_id:
            application.approval_manager.revoke(gateway_approval_id)
        return {"ok": False, "error": "Aprovação expirou, foi revogada ou já foi consumida"}, 409

    try:
        queued, enqueued = application.background_runtime.enqueue_approved_task(
            task.id,
            handler_args=updated_args,
            reason="guardian_approved",
        )
    except Exception as exc:
        g.refund_consumed(record_id, row["action"], row["resource"])
        if gateway_approval_id:
            application.approval_manager.revoke(gateway_approval_id)
        try:
            application.background_runtime.revert_to_awaiting_approval(task.id, reason=f"enqueue_error:{exc}")
        except Exception:
            pass
        return {"ok": False, "error": f"Falha ao enfileirar tarefa: {exc}"}, 409

    if not enqueued:
        g.refund_consumed(record_id, row["action"], row["resource"])
        if gateway_approval_id:
            application.approval_manager.revoke(gateway_approval_id)
        try:
            application.background_runtime.revert_to_awaiting_approval(task.id, reason="enqueue_rejected")
        except Exception:
            pass
        return {"ok": False, "error": "Fila não aceitou a tarefa"}, 409

    tracer = get_active_tracer()
    trace_carrier = dict(task.metadata.get("_trace") or {})
    with restore_trace_context(trace_carrier):
        if tracer is not None and trace_carrier.get("trace_id"):
            with tracer.span(
                "guardian.approved",
                component="runtime.task_approval_lifecycle",
                task_id=task.id,
                approval_id=record_id,
                attributes={
                    "approved_by": approved_by,
                    "gateway_approval_id": gateway_approval_id,
                    "handler_name": handler_name,
                },
            ):
                pass
            tracer.update_trace(
                trace_carrier["trace_id"],
                status="running",
                task_id=task.id,
                approval_id=record_id,
            )

    return {
        "ok": True,
        "id": record_id,
        "status": "consumed",
        "approved_by": approved_by,
        "enqueued": enqueued,
        "task": queued.model_dump(mode="json"),
    }, 200


def reject_or_revoke_task_approval(
    record_id: str,
    *,
    action_type: Literal["reject", "revoke"],
    revoked_by: str = "operator",
    guardian: Guardian | None = None,
    app: Any | None = None,
) -> tuple[dict[str, Any], int]:
    g = guardian or Guardian()
    row = g.get(record_id)
    res = g.reject(record_id) if action_type == "reject" else g.revoke(record_id, revoked_by=revoked_by)
    if not res.get("ok"):
        return res, 404
    task_id = str((row or {}).get("task_id") or "").strip()
    if task_id:
        try:
            application = _resolve_app(app)
            task = application.context.tasks.get(task_id)
            if task is not None and task.state == TaskState.AWAITING_APPROVAL:
                application.background_runtime.cancel_task(
                    task_id,
                    reason=f"guardian_{action_type}ed",
                )
            if task is not None:
                tracer = get_active_tracer()
                trace_carrier = dict(task.metadata.get("_trace") or {})
                if tracer is not None and trace_carrier.get("trace_id"):
                    with restore_trace_context(trace_carrier):
                        with tracer.span(
                            f"guardian.{action_type}ed",
                            component="runtime.task_approval_lifecycle",
                            task_id=task_id,
                            approval_id=record_id,
                            attributes={"revoked_by": revoked_by},
                        ) as sp:
                            sp["status"] = "cancelled"
                    tracer.finish_trace(
                        trace_carrier["trace_id"],
                        status="cancelled",
                        output_summary=f"Aprovação {record_id} {action_type}ada por {revoked_by}",
                    )
        except Exception:
            pass
    return res, 200


def _summarize_task_outcome(task: Task) -> str:
    title = str(task.metadata.get("title") or task.description or task.id)
    if task.state == TaskState.COMPLETED:
        res = task.result or {}
        detail = (
            res.get("summary")
            or res.get("result_text")
            or res.get("stdout")
            or res.get("diagnosis")
            or res.get("output")
            or ""
        )
        detail = " ".join(str(detail).split())[:320]
        return (
            f"Tarefa '{title}' concluída ({task.id}): {detail}"
            if detail
            else f"Tarefa '{title}' concluída com evidência ({task.id})."
        )
    if task.state == TaskState.FAILED:
        err = (task.result or {}).get("error") or "falha desconhecida"
        return f"Tarefa '{title}' falhou ({task.id}): {str(err)[:280]}"
    return f"Tarefa '{title}' atualizada ({task.id}): {task.state.value}."


def record_task_outcome_to_origin(app: Any, task: Task) -> None:
    """Deliver completed/failed Task result back to its originating Chat/Voice conversation once."""
    if task.state not in {TaskState.COMPLETED, TaskState.FAILED}:
        return
    with _NOTIFIED_LOCK:
        if task.id in _NOTIFIED_TASK_IDS:
            return
        _NOTIFIED_TASK_IDS.add(task.id)

    summary = _summarize_task_outcome(task)
    trace_carrier = dict(task.metadata.get("_trace") or {})
    trace_id = trace_carrier.get("trace_id")
    tracer = get_active_tracer()
    cid = task.metadata.get("conversation_id")
    if cid:
        try:
            from backend.views import _chat_db

            conn = _chat_db()
            try:
                marker = f'"task_id": "{task.id}"'
                exists = conn.execute(
                    "SELECT 1 FROM messages WHERE conversation_id=? AND payload LIKE ? LIMIT 1",
                    (int(cid), f"%{marker}%"),
                ).fetchone()
                if not exists:
                    now = time.time()
                    payload = json.dumps(
                        {
                            "task_id": task.id,
                            "state": task.state.value,
                            "evidences": len(task.evidences),
                            "origin_task_completion": True,
                            **({"trace_id": trace_id} if trace_id else {}),
                        },
                        ensure_ascii=False,
                    )
                    conn.execute(
                        "INSERT INTO messages(conversation_id,role,content,payload,created_at) VALUES(?,?,?,?,?)",
                        (int(cid), "assistant", summary, payload, now),
                    )
                    conn.execute("UPDATE conversations SET updated_at=? WHERE id=?", (now, int(cid)))
                    conn.commit()
            finally:
                conn.close()
        except (sqlite3.Error, ValueError, TypeError):
            pass

    deliver_to_session = bool(
        task.metadata.get("guardian_id")
        or task.metadata.get("handler_name")
        or task.origin in {"chat", "immersion", "immersion_voice", "remote_voice", "wake_daemon", "dashboard"}
    )
    if task.session_id and deliver_to_session:
        try:
            msgs = app.context.conversations.get_messages(task.session_id, limit=20)
            if not any((m.get("metadata") or {}).get("task_id") == task.id and (m.get("metadata") or {}).get("origin_task_completion") for m in msgs):
                app.context.conversations.add_message(
                    task.session_id,
                    "assistant",
                    summary,
                    metadata={
                        "task_id": task.id,
                        "origin_task_completion": True,
                        **({"trace_id": trace_id} if trace_id else {}),
                    },
                )
        except Exception:
            pass

    if tracer is not None and trace_id:
        with restore_trace_context(trace_carrier):
            with tracer.span(
                "task.outcome_delivered",
                component="runtime.task_approval_lifecycle",
                task_id=task.id,
                attributes={"state": task.state.value, "summary": summary, "conversation_id": cid},
            ):
                pass
        final_status = "completed" if task.state == TaskState.COMPLETED else "failed"
        verif_status = "verified" if task.state == TaskState.COMPLETED and task.evidences else (
            "failed" if task.state == TaskState.FAILED else "unverified"
        )
        tracer.finish_trace(
            trace_id,
            status=final_status,
            verification_status=verif_status,
            output_summary=summary,
        )
