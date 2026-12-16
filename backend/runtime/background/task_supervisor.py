"""Thread-safe task supervisor managing transitions, checkpoints, failure preservation, and recovery (AUT-04/07/08)."""

from __future__ import annotations

import threading
from typing import Any

from backend.contracts.events import Event, StandardEventType
from backend.contracts.evidence import Evidence, EvidenceType
from backend.contracts.tasks import Task, TaskState
from backend.core.application_context import ApplicationContext
from backend.core.orchestrator import CoreOrchestrator

from .cancellation_manager import CancellationManager, TaskCancelledError
from .progress_reporter import ProgressReporter


class TaskSupervisor:
    """Serializes task lifecycle updates, preserves checkpoints, and prevents cancel/complete races."""

    def __init__(
        self,
        context: ApplicationContext,
        orchestrator: CoreOrchestrator,
        cancellation_manager: CancellationManager,
        progress_reporter: ProgressReporter,
    ) -> None:
        self.context = context
        self.orchestrator = orchestrator
        self.cancellation_manager = cancellation_manager
        self.progress_reporter = progress_reporter
        self._locks_guard = threading.Lock()
        self._task_locks: dict[str, threading.RLock] = {}

    def _lock_for(self, task_id: str) -> threading.RLock:
        with self._locks_guard:
            lock = self._task_locks.get(task_id)
            if lock is None:
                lock = threading.RLock()
                self._task_locks[task_id] = lock
            return lock

    def mark_queued(
        self,
        task_id: str,
        *,
        reason: str = "queued",
        expected_from_state: TaskState | None = None,
    ) -> Task:
        with self._lock_for(task_id):
            task = self.context.tasks.get(task_id)
            if task is None:
                raise KeyError(f"Task '{task_id}' not found")
            if task.state == TaskState.QUEUED and expected_from_state is None:
                return task
            return self.orchestrator.transition_task(
                task_id,
                TaskState.QUEUED,
                reason=reason,
                expected_from_state=expected_from_state,
            )

    def mark_running(self, task_id: str) -> Task:
        with self._lock_for(task_id):
            task = self.context.tasks.get(task_id)
            if task is None:
                raise KeyError(f"Task '{task_id}' not found")
            token = self.cancellation_manager.get_token(task_id)
            if task.state == TaskState.CANCELLED or (token and token.is_cancelled):
                raise TaskCancelledError(f"Task '{task_id}' cancelled before execution")

            attempts = int(task.metadata.get("attempts", 0)) + 1
            self.context.tasks.update_metadata(task_id, {"attempts": attempts})
            updated = self.orchestrator.transition_task(
                task_id, TaskState.RUNNING, reason=f"worker_attempt_{attempts}"
            )
            self.progress_reporter.report(
                task_id,
                "started",
                f"Tarefa iniciada: {updated.description}",
                session_id=updated.session_id,
                correlation_id=updated.correlation_id,
                percent=0.0,
                payload={"attempt": attempts},
            )
            return updated

    def record_checkpoint(
        self,
        task_id: str,
        checkpoint: dict[str, Any],
        *,
        message: str = "",
        percent: float | None = None,
    ) -> Task:
        with self._lock_for(task_id):
            updated = self.context.tasks.update_metadata(
                task_id, {"checkpoint": dict(checkpoint)}
            )
        self.progress_reporter.report(
            task_id,
            "progress",
            message or "Checkpoint salvo.",
            session_id=updated.session_id,
            correlation_id=updated.correlation_id,
            percent=percent,
            payload={"checkpoint": dict(checkpoint)},
        )
        return updated

    def complete_task(
        self,
        task_id: str,
        *,
        result: dict[str, Any],
        default_evidence: Evidence | None = None,
    ) -> Task | None:
        with self._lock_for(task_id):
            task = self.context.tasks.get(task_id)
            if task is None:
                raise KeyError(f"Task '{task_id}' not found")
            token = self.cancellation_manager.get_token(task_id)
            if task.state == TaskState.CANCELLED or (token and token.is_cancelled):
                self.context.logger.info(
                    "task.complete_ignored_cancelled",
                    f"Ignored late completion for cancelled task {task_id}",
                    task_id=task_id,
                    correlation_id=task.correlation_id,
                )
                return None

            if (
                len(task.evidences) == 0
                and default_evidence is not None
                and not task.metadata.get("require_explicit_evidence")
            ):
                self.orchestrator.record_evidence(default_evidence)

            try:
                updated = self.orchestrator.transition_task(
                    task_id,
                    TaskState.COMPLETED,
                    reason="completed",
                    result=result,
                )
            except ValueError as exc:
                self.fail_task(
                    task_id,
                    f"Completion rejected without valid evidence: {exc}",
                )
                return None

            self.progress_reporter.report(
                task_id,
                "completed",
                f"Tarefa concluída: {updated.description}",
                session_id=updated.session_id,
                correlation_id=updated.correlation_id,
                percent=100.0,
                payload={"result": result},
            )
            return updated

    def fail_task(
        self,
        task_id: str,
        error: str,
        *,
        details: dict[str, Any] | None = None,
    ) -> Task | None:
        with self._lock_for(task_id):
            task = self.context.tasks.get(task_id)
            if task is None:
                raise KeyError(f"Task '{task_id}' not found")
            if task.state == TaskState.CANCELLED:
                return None

            self.orchestrator.record_evidence(
                Evidence(
                    task_id=task_id,
                    evidence_type=EvidenceType.LOG,
                    source="task_supervisor",
                    observed_result=f"Task failed: {error}",
                    metadata=dict(details or {}),
                )
            )
            updated = self.orchestrator.transition_task(
                task_id,
                TaskState.FAILED,
                reason=error,
                result={"error": error, **(details or {})},
            )
            self.progress_reporter.report(
                task_id,
                "failed",
                f"Tarefa falhou: {error}",
                session_id=updated.session_id,
                correlation_id=updated.correlation_id,
                payload={"error": error},
            )
            return updated

    def cancel_task(
        self,
        task_id: str,
        *,
        reason: str = "Cancelled by user",
    ) -> Task:
        with self._lock_for(task_id):
            task = self.context.tasks.get(task_id)
            if task is None:
                raise KeyError(f"Task '{task_id}' not found")
            if task.state in (TaskState.COMPLETED, TaskState.FAILED, TaskState.CANCELLED):
                return task

            self.cancellation_manager.cancel(task_id, reason)
            self.orchestrator.record_evidence(
                Evidence(
                    task_id=task_id,
                    evidence_type=EvidenceType.SYSTEM_OBSERVATION,
                    source="task_supervisor",
                    observed_result=f"Task cancelled: {reason}",
                )
            )
            updated = self.orchestrator.transition_task(
                task_id,
                TaskState.CANCELLED,
                reason=reason,
            )
            self.progress_reporter.report(
                task_id,
                "cancelled",
                f"Tarefa cancelada: {reason}",
                session_id=updated.session_id,
                correlation_id=updated.correlation_id,
            )
            return updated

    def pause_task(
        self,
        task_id: str,
        *,
        reason: str = "Paused by user",
    ) -> Task:
        with self._lock_for(task_id):
            task = self.context.tasks.get(task_id)
            if task is None:
                raise KeyError(f"Task '{task_id}' not found")
            if not task.metadata.get("pausable", True):
                raise ValueError("Task does not support pausing")
            if task.state not in (
                TaskState.CREATED,
                TaskState.QUEUED,
                TaskState.RUNNING,
            ):
                raise ValueError(
                    f"Cannot pause task '{task_id}' in state '{task.state.value}'"
                )

            self.cancellation_manager.pause(task_id, reason)
            updated = self.orchestrator.transition_task(
                task_id, TaskState.PAUSED, reason=reason
            )
            self.progress_reporter.report(
                task_id,
                "progress",
                f"Tarefa pausada: {reason}",
                session_id=updated.session_id,
                correlation_id=updated.correlation_id,
            )
            return updated

    def mark_blocked(self, task_id: str, *, reason: str) -> Task:
        with self._lock_for(task_id):
            updated = self.orchestrator.transition_task(
                task_id, TaskState.BLOCKED, reason=reason
            )
            self.progress_reporter.report(
                task_id,
                "blocked",
                f"Tarefa bloqueada: {reason}",
                session_id=updated.session_id,
                correlation_id=updated.correlation_id,
                payload={"reason": reason},
            )
            return updated

    def inspect_recoverable_tasks(self) -> list[tuple[Task, str]]:
        """Classify persisted non-terminal tasks after a process restart (AUT-08)."""
        results: list[tuple[Task, str]] = []
        for task in self.context.tasks.list_recoverable():
            with self._lock_for(task.id):
                fresh = self.context.tasks.get(task.id)
                if fresh is None:
                    continue
                if fresh.metadata.get("recoverable", True) is False:
                    if fresh.state == TaskState.RUNNING:
                        self.fail_task(
                            fresh.id,
                            "Interrupted non-recoverable task cannot auto-resume",
                        )
                    continue

                if (
                    fresh.state == TaskState.RUNNING
                    and fresh.metadata.get("idempotent", True) is False
                ):
                    updated = self.orchestrator.transition_task(
                        fresh.id,
                        TaskState.AWAITING_APPROVAL,
                        reason="Interrupted non-idempotent task requires explicit resume",
                    )
                    self.progress_reporter.report(
                        updated.id,
                        "approval_required",
                        f"Tarefa não-idempotente interrompida aguardando aprovação para retomar: {updated.description}",
                        session_id=updated.session_id,
                        correlation_id=updated.correlation_id,
                    )
                    results.append((updated, "requires_approval"))
                elif fresh.state in (
                    TaskState.PAUSED,
                    TaskState.AWAITING_APPROVAL,
                    TaskState.BLOCKED,
                ):
                    results.append((fresh, "manual_resume"))
                else:
                    recovery_count = int(fresh.metadata.get("recovery_count", 0)) + 1
                    updated = self.context.tasks.update_metadata(
                        fresh.id,
                        {"recovered": True, "recovery_count": recovery_count},
                    )
                    self.context.event_bus.publish(
                        Event(
                            event_type=StandardEventType.TASK_RECOVERED,
                            source="task_supervisor",
                            task_id=updated.id,
                            session_id=updated.session_id,
                            correlation_id=updated.correlation_id or updated.id,
                            payload={
                                "previous_state": updated.state.value,
                                "recovery_count": recovery_count,
                            },
                        )
                    )
                    results.append((updated, "auto_requeue"))
        return results

    def get_task_details(self, task_id: str) -> dict[str, Any] | None:
        task = self.context.tasks.get(task_id)
        if task is None:
            return None
        return {
            "task": task,
            "state_history": self.context.tasks.state_history(task_id),
            "evidences": task.evidences,
            "execution_logs": self.context.execution_logs.list_by_task(task_id),
            "progress": self.progress_reporter.get_progress(task_id),
        }
