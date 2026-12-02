"""Single policy, approval, execution and evidence path for registered actions."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Callable

from backend.autonomy.permissions.approval_manager import ApprovalManager
from backend.autonomy.permissions.permission_resolver import PermissionManager
from backend.autonomy.proactivity.evidence_tracker import EvidenceTracker
from backend.contracts.common import make_id
from backend.contracts.policies import PermissionLevel
from backend.core.protocols import ExecutionLogStoreProtocol


@dataclass(frozen=True)
class ActionOutcome:
    success: bool
    observed_result: str
    goal_met: bool
    side_effects: tuple[str, ...] = ()


@dataclass(frozen=True)
class RegisteredAction:
    name: str
    domain: str
    permission: PermissionLevel
    parameter_types: dict[str, type]
    handler: Callable[[dict[str, Any]], ActionOutcome]


@dataclass(frozen=True)
class GatewayResult:
    status: str
    action_ref: str
    reason: str
    approval_id: str | None = None
    evidence_id: str | None = None
    observed_result: str | None = None


class ExecutionGateway:
    def __init__(self, permissions: PermissionManager, approvals: ApprovalManager,
                 evidence: EvidenceTracker, logs: ExecutionLogStoreProtocol) -> None:
        self.permissions = permissions
        self.approvals = approvals
        self.evidence = evidence
        self.logs = logs
        self._actions: dict[str, RegisteredAction] = {}

    def register(self, action: RegisteredAction) -> None:
        if not action.name.isidentifier() or not action.domain or action.name in self._actions:
            raise ValueError("Invalid or duplicate registered action")
        if any(not key.isidentifier() or value not in (str, int, float, bool)
               for key, value in action.parameter_types.items()):
            raise ValueError("Action arguments must use simple JSON-compatible types")
        self._actions[action.name] = action

    @staticmethod
    def _validate_args(action: RegisteredAction, args: dict[str, Any]) -> None:
        if not isinstance(args, dict) or set(args) != set(action.parameter_types):
            raise ValueError("Action arguments do not match registration")
        for key, expected in action.parameter_types.items():
            if not isinstance(args[key], expected) or (expected is int and isinstance(args[key], bool)):
                raise ValueError(f"Invalid argument: {key}")

    def execute(self, name: str, args: dict[str, Any], *, task_id: str,
                approval_id: str | None = None) -> GatewayResult:
        if not task_id.strip():
            raise ValueError("Task ID is required for audited execution")
        action_ref = make_id("act")
        action = self._actions.get(name)
        if action is None:
            self.logs.record(component="security.execution_gateway", action=str(name), status="blocked",
                             task_id=task_id, details={"action_ref": action_ref, "reason": "unregistered"})
            return GatewayResult("blocked", action_ref, "Action is not registered")
        try:
            self._validate_args(action, args)
        except ValueError:
            self.logs.record(component="security.execution_gateway", action=name, status="blocked",
                             task_id=task_id, details={"action_ref": action_ref, "reason": "invalid arguments"})
            return GatewayResult("blocked", action_ref, "Invalid action arguments")
        level = self.permissions.classify(action.domain, action.permission)
        # Include arguments in policy evaluation so blocked patterns cannot hide in inputs.
        description = f"{name} {json.dumps(args, sort_keys=True, ensure_ascii=False)}"
        decision = self.permissions.evaluate(action.domain, level, description)
        if not decision.allowed:
            if decision.blocked:
                self.logs.record(component="security.execution_gateway", action=name, status="blocked",
                                 task_id=task_id, details={"action_ref": action_ref, "reason": decision.reason})
                return GatewayResult("blocked", action_ref, decision.reason)
            if approval_id and self.approvals.consume(approval_id, name, action.domain, level, args, task_id):
                decision = self.permissions.evaluate(action.domain, level, description, approved=True)
                if not decision.allowed:
                    return GatewayResult("blocked", action_ref, decision.reason)
            else:
                pending_id = self.approvals.request(name, action.domain, level, args, task_id)
                self.logs.record(component="security.execution_gateway", action=name, status="awaiting_approval",
                                 task_id=task_id, details={"action_ref": action_ref, "approval_id": pending_id})
                return GatewayResult("awaiting_approval", action_ref, decision.reason, approval_id=pending_id)
        try:
            outcome = action.handler(dict(args))
            if not isinstance(outcome, ActionOutcome) or not outcome.observed_result.strip():
                raise ValueError("Action did not return a verifiable outcome")
        except Exception as exc:
            self.logs.record(component="security.execution_gateway", action=name, status="failed",
                             task_id=task_id, details={"action_ref": action_ref, "return_received": False,
                                                        "error_type": type(exc).__name__})
            return GatewayResult("failed", action_ref, "Execution failed without a verifiable result")
        self.logs.record(component="security.execution_gateway", action=name,
                         status="executed" if outcome.success else "failed", task_id=task_id,
                         details={"action_ref": action_ref, "return_received": True,
                                  "success": outcome.success, "goal_met": outcome.goal_met,
                                  "side_effects": list(outcome.side_effects)})
        evidence = self.evidence.record_observation(
            task_id=task_id, action_ref=action_ref, source=name, output=outcome.observed_result,
            success=outcome.success, goal_met=outcome.goal_met, side_effects=outcome.side_effects,
        )
        assessment = self.evidence.assess(task_id=task_id, action_ref=action_ref)
        return GatewayResult(assessment.status, action_ref, assessment.reason,
                             evidence_id=evidence.id, observed_result=outcome.observed_result)
