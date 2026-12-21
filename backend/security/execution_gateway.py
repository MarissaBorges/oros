"""Single policy, approval, execution and evidence path for registered actions."""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass
from typing import Any, Callable

from backend.autonomy.permissions.approval_manager import ApprovalManager
from backend.autonomy.permissions.permission_resolver import PermissionManager
from backend.autonomy.proactivity.evidence_tracker import EvidenceTracker
from backend.contracts.common import make_id
from backend.contracts.policies import PermissionLevel
from backend.contracts.tools import (
    ToolCallRequest,
    ToolCallStatus,
    ToolExecutionResult,
    validate_json_schema,
)
from backend.core.protocols import ExecutionLogStoreProtocol


@dataclass(frozen=True)
class ActionOutcome:
    success: bool
    observed_result: str
    goal_met: bool
    side_effects: tuple[str, ...] = ()
    verification_status: str | None = None
    observed_effect: str | None = None

    @property
    def resolved_verification_status(self) -> str:
        if self.verification_status is not None:
            return self.verification_status
        return "verified" if self.success else "failed"


@dataclass(frozen=True)
class RegisteredAction:
    name: str
    domain: str
    permission: PermissionLevel
    parameter_types: dict[str, type]
    handler: Callable[[dict[str, Any]], ActionOutcome]
    parameter_schema: dict[str, Any] | None = None
    specialist: str = "general"
    description: str = ""
    requires_approval: bool = False


@dataclass(frozen=True)
class GatewayResult:
    status: str
    action_ref: str
    reason: str
    approval_id: str | None = None
    evidence_id: str | None = None
    observed_result: str | None = None
    verification_status: str = "not_applicable"
    observed_effect: str | None = None


class ExecutionGateway:
    def __init__(
        self,
        permissions: PermissionManager,
        approvals: ApprovalManager,
        evidence: EvidenceTracker,
        logs: ExecutionLogStoreProtocol,
    ) -> None:
        self.permissions = permissions
        self.approvals = approvals
        self.evidence = evidence
        self.logs = logs
        self._lock = threading.RLock()
        self._actions: dict[str, RegisteredAction] = {}

    def register(self, action: RegisteredAction) -> None:
        if not action.name.isidentifier() or not action.domain:
            raise ValueError("Invalid registered action")
        if any(
            not key.isidentifier() or value not in (str, int, float, bool)
            for key, value in action.parameter_types.items()
        ):
            raise ValueError("Action arguments must use simple JSON-compatible types")
        with self._lock:
            if action.name in self._actions:
                raise ValueError("Invalid or duplicate registered action")
            self._actions[action.name] = action

    def has_action(self, name: str) -> bool:
        with self._lock:
            return name in self._actions

    def list_actions(self, *, specialist: str | None = None) -> list[RegisteredAction]:
        with self._lock:
            actions = list(self._actions.values())
        if specialist is not None:
            return [item for item in actions if item.specialist == specialist]
        return actions

    @staticmethod
    def _validate_args(action: RegisteredAction, args: dict[str, Any]) -> None:
        if not isinstance(args, dict):
            raise ValueError("Action arguments must be a dictionary")
        if action.parameter_schema is not None:
            errors = validate_json_schema(
                args, action.parameter_schema, reject_additional_by_default=True
            )
            if errors:
                raise ValueError("; ".join(errors))
            return
        if set(args) != set(action.parameter_types):
            raise ValueError("Action arguments do not match registration")
        for key, expected in action.parameter_types.items():
            if not isinstance(args[key], expected) or (
                expected is int and isinstance(args[key], bool)
            ):
                raise ValueError(f"Invalid argument: {key}")

    def execute(
        self,
        name: str,
        args: dict[str, Any],
        *,
        task_id: str,
        approval_id: str | None = None,
        call_id: str | None = None,
        specialist: str | None = None,
    ) -> GatewayResult:
        if not task_id.strip():
            raise ValueError("Task ID is required for audited execution")
        from contextlib import nullcontext
        from backend.observability.tracing import get_active_tracer

        tracer = get_active_tracer()
        span_cm = (
            tracer.span(
                f"gateway.{name}",
                component="security.execution_gateway",
                task_id=task_id,
                approval_id=approval_id,
                tool_call_id=call_id,
                attributes={"action": name, "arguments": dict(args), "specialist": specialist},
            )
            if tracer is not None
            else nullcontext(None)
        )
        with span_cm as gw_span:
            res = self._execute_impl(
                name,
                args,
                task_id=task_id,
                approval_id=approval_id,
                call_id=call_id,
                specialist=specialist,
            )
            if isinstance(gw_span, dict):
                gw_span["approval_id"] = res.approval_id
                gw_span["status"] = (
                    "error" if res.status in ("failed", "blocked")
                    else ("awaiting_approval" if res.status == "awaiting_approval" else "ok")
                )
                gw_span["attributes"].update({
                    "action_ref": res.action_ref,
                    "status": res.status,
                    "reason": res.reason,
                    "evidence_id": res.evidence_id,
                    "approval_id": res.approval_id,
                    "verification_status": res.verification_status,
                    "observed_effect": res.observed_effect,
                    "observed_result": res.observed_result,
                })
            return res

    def _execute_impl(
        self,
        name: str,
        args: dict[str, Any],
        *,
        task_id: str,
        approval_id: str | None = None,
        call_id: str | None = None,
        specialist: str | None = None,
    ) -> GatewayResult:
        action_ref = make_id("act")
        extra_log: dict[str, Any] = {}
        if call_id:
            extra_log["call_id"] = call_id
        if specialist:
            extra_log["specialist"] = specialist

        with self._lock:
            action = self._actions.get(name)
        if action is None:
            self.logs.record(
                component="security.execution_gateway",
                action=str(name),
                status="blocked",
                task_id=task_id,
                details={"action_ref": action_ref, "reason": "unregistered", **extra_log},
            )
            return GatewayResult("blocked", action_ref, "Action is not registered")

        try:
            self._validate_args(action, args)
        except ValueError as exc:
            self.logs.record(
                component="security.execution_gateway",
                action=name,
                status="blocked",
                task_id=task_id,
                details={
                    "action_ref": action_ref,
                    "reason": "invalid arguments",
                    "validation_error": str(exc),
                    **extra_log,
                },
            )
            return GatewayResult("blocked", action_ref, "Invalid action arguments")

        level = self.permissions.classify(action.domain, action.permission)
        # Include arguments in policy evaluation so blocked patterns cannot hide in inputs.
        description = f"{name} {json.dumps(args, sort_keys=True, ensure_ascii=False)}"
        decision = self.permissions.evaluate(action.domain, level, description)
        if not decision.allowed or action.requires_approval:
            if decision.blocked:
                self.logs.record(
                    component="security.execution_gateway",
                    action=name,
                    status="blocked",
                    task_id=task_id,
                    details={"action_ref": action_ref, "reason": decision.reason, **extra_log},
                )
                return GatewayResult("blocked", action_ref, decision.reason)
            if approval_id and self.approvals.consume(
                approval_id, name, action.domain, level, args, task_id
            ):
                decision = self.permissions.evaluate(
                    action.domain, level, description, approved=True
                )
                if not decision.allowed:
                    return GatewayResult("blocked", action_ref, decision.reason)
            else:
                pending_id = self.approvals.request(name, action.domain, level, args, task_id)
                self.logs.record(
                    component="security.execution_gateway",
                    action=name,
                    status="awaiting_approval",
                    task_id=task_id,
                    details={"action_ref": action_ref, "approval_id": pending_id, **extra_log},
                )
                return GatewayResult(
                    "awaiting_approval", action_ref, decision.reason, approval_id=pending_id
                )

        try:
            outcome = action.handler(dict(args))
            if not isinstance(outcome, ActionOutcome) or not outcome.observed_result.strip():
                raise ValueError("Action did not return a verifiable outcome")
        except Exception as exc:
            self.logs.record(
                component="security.execution_gateway",
                action=name,
                status="failed",
                task_id=task_id,
                details={
                    "action_ref": action_ref,
                    "return_received": False,
                    "error_type": type(exc).__name__,
                    **extra_log,
                },
            )
            return GatewayResult(
                "failed", action_ref, f"Execution failed ({type(exc).__name__}: {exc})"
            )

        verif_status = outcome.resolved_verification_status
        self.logs.record(
            component="security.execution_gateway",
            action=name,
            status="executed" if outcome.success else "failed",
            task_id=task_id,
            details={
                "action_ref": action_ref,
                "return_received": True,
                "success": outcome.success,
                "goal_met": outcome.goal_met,
                "verification_status": verif_status,
                **({"observed_effect": outcome.observed_effect} if outcome.observed_effect else {}),
                "side_effects": list(outcome.side_effects),
                **extra_log,
            },
        )
        evidence = self.evidence.record_observation(
            task_id=task_id,
            action_ref=action_ref,
            source=name,
            output=outcome.observed_result,
            success=outcome.success,
            goal_met=outcome.goal_met,
            side_effects=outcome.side_effects,
            verification_status=verif_status,
            observed_effect=outcome.observed_effect,
        )
        assessment = self.evidence.assess(task_id=task_id, action_ref=action_ref)
        return GatewayResult(
            assessment.status,
            action_ref,
            assessment.reason,
            evidence_id=evidence.id,
            observed_result=outcome.observed_result,
            verification_status=verif_status,
            observed_effect=outcome.observed_effect,
        )

    def record_rejected_call(
        self,
        *,
        call_id: str,
        tool_name: str,
        task_id: str,
        reason: str,
        specialist: str | None = None,
    ) -> ToolExecutionResult:
        """Audit a tool request blocked prior to action execution."""
        action_ref = make_id("act")
        resolved_task = task_id.strip() or make_id("tooltask")
        self.logs.record(
            component="security.execution_gateway",
            action=tool_name or "invalid_tool_call",
            status="blocked",
            task_id=resolved_task,
            details={
                "action_ref": action_ref,
                "call_id": call_id,
                "reason": reason,
                **({"specialist": specialist} if specialist else {}),
            },
        )
        return ToolExecutionResult(
            call_id=call_id,
            tool_name=tool_name if tool_name.isidentifier() else "invalid_tool_call",
            status=ToolCallStatus.BLOCKED,
            allowed=False,
            specialist=specialist,
            action_ref=action_ref,
            error=reason,
        )

    def execute_tool_request(self, request: ToolCallRequest) -> ToolExecutionResult:
        """Execute a strict ToolCallRequest through policy, approval, audit, and evidence."""
        resolved_task = (request.task_id or "").strip() or make_id("tooltask")
        gw_result = self.execute(
            request.tool_name,
            dict(request.arguments),
            task_id=resolved_task,
            approval_id=request.approval_id,
            call_id=request.call_id,
            specialist=request.specialist,
        )
        status_map = {
            "completed": ToolCallStatus.COMPLETED,
            "partially_completed": ToolCallStatus.PARTIALLY_COMPLETED,
            "unverified": ToolCallStatus.UNVERIFIED,
            "awaiting_approval": ToolCallStatus.AWAITING_APPROVAL,
            "blocked": ToolCallStatus.BLOCKED,
            "failed": ToolCallStatus.FAILED,
        }
        status = status_map.get(gw_result.status, ToolCallStatus.FAILED)
        allowed = status in (
            ToolCallStatus.COMPLETED,
            ToolCallStatus.PARTIALLY_COMPLETED,
            ToolCallStatus.UNVERIFIED,
        )
        decoded_result: Any = gw_result.observed_result
        if gw_result.observed_result is not None:
            try:
                decoded_result = json.loads(gw_result.observed_result)
            except (json.JSONDecodeError, TypeError):
                decoded_result = gw_result.observed_result
        return ToolExecutionResult(
            call_id=request.call_id,
            tool_name=request.tool_name,
            status=status,
            allowed=allowed,
            specialist=request.specialist,
            action_ref=gw_result.action_ref,
            approval_id=gw_result.approval_id,
            evidence_id=gw_result.evidence_id,
            result=decoded_result if allowed else None,
            observed_result=gw_result.observed_result,
            verification_status=gw_result.verification_status,
            observed_effect=gw_result.observed_effect,
            error=None if allowed else gw_result.reason,
        )
