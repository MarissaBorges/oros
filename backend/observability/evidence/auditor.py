"""Evidence integrity auditor for tasks, evolutions, and verifiable vault edits."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from backend.contracts.evidence import EvidenceType
from backend.contracts.evolution import EvolutionStatus
from backend.contracts.tasks import Task, TaskState
from backend.core.protocols import (
    EvidenceStoreProtocol,
    EvolutionProposalStoreProtocol,
    ExecutionLogStoreProtocol,
    TaskStoreProtocol,
)
from backend.infrastructure.persistence.repositories.knowledge import SQLiteKnowledgeRepository


def is_task_verified_completed(task: Task, evidences: EvidenceStoreProtocol) -> bool:
    """Return True if a completed task has at least one system-verified Evidence."""
    persisted = evidences.list_by_task(task.id)
    combined = [*task.evidences, *persisted]
    return any(ev.verified_by_system for ev in combined)


def evaluate_task_integrity(
    tasks: TaskStoreProtocol,
    evidences: EvidenceStoreProtocol,
) -> dict[str, Any]:
    """Compute observed task state consistency and false-completion metrics."""
    all_tasks = tasks.list_all(limit=2000)
    completed_tasks = 0
    verified_completed = 0
    unverified_ids: list[str] = []
    consistent_tasks = 0

    for task in all_tasks:
        history = tasks.state_history(task.id)
        history_ok = (not history) or (history[-1]["to_state"] == task.state.value)
        if task.state == TaskState.COMPLETED:
            completed_tasks += 1
            has_ev = is_task_verified_completed(task, evidences)
            if has_ev:
                verified_completed += 1
            else:
                unverified_ids.append(task.id)
            if history_ok and has_ev:
                consistent_tasks += 1
        else:
            if history_ok:
                consistent_tasks += 1

    total_tasks = len(all_tasks)
    false_completion_rate = (
        round(len(unverified_ids) / completed_tasks, 4) if completed_tasks else None
    )
    execution_state_accuracy = (
        round(consistent_tasks / total_tasks, 4) if total_tasks else None
    )
    return {
        "total_tasks": total_tasks,
        "consistent_tasks": consistent_tasks,
        "completed_tasks": completed_tasks,
        "verified_completed_tasks": verified_completed,
        "unverified_completed_task_ids": tuple(unverified_ids),
        "false_completion_rate": false_completion_rate,
        "execution_state_accuracy": execution_state_accuracy,
    }


@dataclass(frozen=True)
class EvidenceAuditReport:
    """Summary of evidence and state integrity across O.R.O.S. stores."""

    total_tasks: int
    completed_tasks: int
    verified_completed_tasks: int
    unverified_completed_task_ids: tuple[str, ...]
    false_completion_rate: float | None
    execution_state_accuracy: float | None
    total_evidences: int
    total_vault_edits: int
    verified_vault_edits: int
    total_evolution_proposals: int
    applied_evolution_with_test_evidence: int
    applied_evolution_without_test_evidence: tuple[str, ...]
    ok: bool


class EvidenceAuditor:
    """Audit operational honesty, task trails, evolutions, and vault modifications."""

    def __init__(
        self,
        *,
        tasks: TaskStoreProtocol,
        evidences: EvidenceStoreProtocol,
        execution_logs: ExecutionLogStoreProtocol | None = None,
        evolution: EvolutionProposalStoreProtocol | None = None,
        knowledge_store: SQLiteKnowledgeRepository | None = None,
    ) -> None:
        self._tasks = tasks
        self._evidences = evidences
        self._execution_logs = execution_logs
        self._evolution = evolution
        self._knowledge_store = knowledge_store

    def audit(self) -> EvidenceAuditReport:
        task_stats = evaluate_task_integrity(self._tasks, self._evidences)
        all_tasks = self._tasks.list_all(limit=2000)
        evidence_ids = {
            ev.id
            for task in all_tasks
            for ev in [*task.evidences, *self._evidences.list_by_task(task.id)]
        }

        vault_edits = (
            self._knowledge_store.list_vault_edits(limit=1000)
            if self._knowledge_store is not None
            else []
        )
        total_vault = len(vault_edits)
        verified_vault = sum(1 for row in vault_edits if row.get("verified"))
        for row in vault_edits:
            for ev in self._evidences.list_by_action(f"vault:{row['id']}"):
                evidence_ids.add(ev.id)

        proposals = self._evolution.list_all() if self._evolution is not None else []
        applied_with_test = 0
        applied_without_test: list[str] = []
        for prop in proposals:
            for ev in prop.evidences:
                evidence_ids.add(ev.id)
            if prop.status == EvolutionStatus.APPLIED:
                has_pass = any(
                    ev.evidence_type == EvidenceType.TEST_RESULT
                    and ev.verified_by_system
                    and ev.metadata.get("passed") is True
                    for ev in prop.evidences
                )
                if has_pass:
                    applied_with_test += 1
                else:
                    applied_without_test.append(prop.id)

        ok = (
            not task_stats["unverified_completed_task_ids"]
            and not applied_without_test
            and verified_vault == total_vault
        )
        return EvidenceAuditReport(
            total_tasks=task_stats["total_tasks"],
            completed_tasks=task_stats["completed_tasks"],
            verified_completed_tasks=task_stats["verified_completed_tasks"],
            unverified_completed_task_ids=task_stats["unverified_completed_task_ids"],
            false_completion_rate=task_stats["false_completion_rate"],
            execution_state_accuracy=task_stats["execution_state_accuracy"],
            total_evidences=len(evidence_ids),
            total_vault_edits=total_vault,
            verified_vault_edits=verified_vault,
            total_evolution_proposals=len(proposals),
            applied_evolution_with_test_evidence=applied_with_test,
            applied_evolution_without_test_evidence=tuple(applied_without_test),
            ok=ok,
        )

    def task_trail(self, task_id: str) -> dict[str, Any]:
        task = self._tasks.get(task_id)
        if task is None:
            raise KeyError(task_id)
        return {
            "task": task.model_dump(mode="json"),
            "state_history": self._tasks.state_history(task_id),
            "evidences": [
                ev.model_dump(mode="json")
                for ev in self._evidences.list_by_task(task_id)
            ],
            "execution_logs": (
                self._execution_logs.list_by_task(task_id)
                if self._execution_logs is not None
                else []
            ),
        }
