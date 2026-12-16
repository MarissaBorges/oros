"""Application Core orchestrator coordinating tasks, evidence, policies, and events."""

from __future__ import annotations

from typing import Any

from backend.contracts.events import Event, StandardEventType
from backend.contracts.evidence import Evidence
from backend.contracts.policies import PermissionLevel
from backend.contracts.tasks import Task, TaskState

from .application_context import ApplicationContext
from .policy_manager import PolicyDecision

_STATE_TO_EVENT: dict[TaskState, StandardEventType] = {
    TaskState.RUNNING: StandardEventType.TASK_STARTED,
    TaskState.PAUSED: StandardEventType.TASK_PAUSED,
    TaskState.BLOCKED: StandardEventType.TASK_BLOCKED,
    TaskState.COMPLETED: StandardEventType.TASK_COMPLETED,
    TaskState.FAILED: StandardEventType.TASK_FAILED,
    TaskState.CANCELLED: StandardEventType.TASK_CANCELLED,
}


class CoreOrchestrator:
    """Coordinates Core operational workflows using injected ports and contracts."""

    def __init__(self, context: ApplicationContext) -> None:
        self.context = context

    def create_task(self, task: Task) -> Task:
        saved = self.context.tasks.save(task)
        self.context.execution_logs.record(
            component="core.orchestrator",
            action="create_task",
            status=saved.state.value,
            task_id=saved.id,
            correlation_id=saved.correlation_id,
            details={"origin": saved.origin, "priority": saved.priority},
        )
        self.context.logger.info(
            "task.created",
            f"Task {saved.id} created",
            task_id=saved.id,
            correlation_id=saved.correlation_id,
            session_id=saved.session_id,
        )
        self.context.event_bus.publish(
            Event(
                event_type=StandardEventType.TASK_CREATED,
                source="core.orchestrator",
                task_id=saved.id,
                session_id=saved.session_id,
                correlation_id=saved.correlation_id or saved.id,
                payload={"state": saved.state.value, "origin": saved.origin},
            )
        )
        return saved

    def record_evidence(self, evidence: Evidence) -> Evidence:
        stored = self.context.evidences.add(evidence)
        self.context.execution_logs.record(
            component="core.orchestrator",
            action="record_evidence",
            status="recorded",
            task_id=stored.task_id,
            details={"evidence_id": stored.id, "type": stored.evidence_type.value},
        )
        return stored

    def transition_task(
        self,
        task_id: str,
        new_state: TaskState,
        *,
        reason: str = "",
        result: dict[str, Any] | None = None,
        expected_from_state: TaskState | None = None,
    ) -> Task:
        updated = self.context.tasks.transition_state(
            task_id,
            new_state,
            reason=reason,
            result=result,
            expected_from_state=expected_from_state,
        )
        event_type = _STATE_TO_EVENT.get(new_state, StandardEventType.TASK_PROGRESS)
        self.context.execution_logs.record(
            component="core.orchestrator",
            action="transition_task",
            status=updated.state.value,
            task_id=updated.id,
            correlation_id=updated.correlation_id,
            details={"reason": reason},
        )
        self.context.event_bus.publish(
            Event(
                event_type=event_type,
                source="core.orchestrator",
                task_id=updated.id,
                session_id=updated.session_id,
                correlation_id=updated.correlation_id or updated.id,
                payload={"state": updated.state.value, "reason": reason},
            )
        )
        return updated

    def authorize_action(
        self,
        domain: str,
        level: PermissionLevel,
        action: str,
        *,
        explicit_approval: bool = False,
        model_self_grant_requested: bool = False,
    ) -> PolicyDecision:
        decision = self.context.policy_manager.evaluate(
            domain,
            level,
            action,
            explicit_approval=explicit_approval,
            model_self_grant_requested=model_self_grant_requested,
        )
        self.context.execution_logs.record(
            component="core.policy_manager",
            action=action,
            status="allowed" if decision.allowed else "denied",
            details={
                "domain": domain,
                "level": level.value,
                "requires_approval": decision.requires_approval,
                "blocked": decision.blocked,
                "reason": decision.reason,
            },
        )
        return decision
