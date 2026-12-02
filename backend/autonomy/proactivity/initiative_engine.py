"""Turn grounded discoveries into proposals; never execute them implicitly."""

from __future__ import annotations

from dataclasses import dataclass

from backend.contracts.events import Event, StandardEventType
from backend.contracts.initiative import InitiativeProposal
from backend.contracts.policies import PermissionLevel
from backend.core.event_bus import EventBus
from backend.core.protocols import EvidenceStoreProtocol, TaskStoreProtocol

from .discovery_analyzer import DiscoveryAnalyzer, DiscoveryCandidate


@dataclass(frozen=True)
class InitiativeBatch:
    original_goal: str
    proposals: tuple[InitiativeProposal, ...]
    original_task_continues: bool = True


class InitiativeEngine:
    def __init__(self, analyzer: DiscoveryAnalyzer | None = None) -> None:
        self._analyzer = analyzer or DiscoveryAnalyzer()

    def propose(self, original_goal: str, candidates: list[DiscoveryCandidate], *, task_id: str | None = None) -> InitiativeBatch:
        proposals: list[InitiativeProposal] = []
        for item in self._analyzer.analyze(original_goal, candidates, task_id=task_id):
            priority = item.severity if item.severity in {"low", "medium", "high", "critical"} else "medium"
            proposals.append(InitiativeProposal(
                discovery=item.description, evidences=[item.evidence], relevance=item.relevance,
                potential_impact=item.potential_impact, priority=priority,
                recommended_action=item.recommended_action, required_permission=item.permission,
                justification=f"Observed by {item.evidence.source}: {item.evidence.observed_result[:500]}",
                source_task_id=task_id,
            ))
        return InitiativeBatch(original_goal, tuple(proposals))

    def observe_completed_tasks(self, bus: EventBus, tasks: TaskStoreProtocol,
                                evidences: EvidenceStoreProtocol) -> str:
        """Publish grounded proposals after completion, without starting new work."""
        def on_completed(event: Event) -> None:
            if not event.task_id:
                return
            task = tasks.get(event.task_id)
            if task is None:
                return
            candidates: list[DiscoveryCandidate] = []
            for evidence in evidences.list_by_task(task.id):
                meta = evidence.metadata
                try:
                    candidate = DiscoveryCandidate(
                        description=str(meta["discovery"]), evidence=evidence,
                        potential_impact=str(meta["potential_impact"]),
                        recommended_action=str(meta["recommended_action"]),
                        permission=PermissionLevel(meta["permission"]),
                        relevance=float(meta["relevance"]),
                        severity=str(meta.get("severity", "medium")),
                    )
                except (KeyError, ValueError, TypeError):
                    continue
                candidates.append(candidate)
            batch = self.propose(task.description, candidates, task_id=task.id)
            for proposal in batch.proposals:
                bus.publish(Event(
                    event_type=StandardEventType.INITIATIVE_DETECTED,
                    source="autonomy.initiative_engine", task_id=task.id,
                    session_id=task.session_id,
                    correlation_id=task.correlation_id or task.id,
                    idempotency_key=f"initiative:{task.id}:{proposal.evidences[0].id}",
                    payload={"proposal": proposal.model_dump(mode="json"),
                             "original_goal": batch.original_goal,
                             "original_task_continues": True},
                ))

        return bus.subscribe(StandardEventType.TASK_COMPLETED.value, on_completed,
                             subscriber_name="initiative_engine")
