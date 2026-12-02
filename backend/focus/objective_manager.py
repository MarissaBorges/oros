"""Explicit objective lifecycle, backed by the local repository."""

from datetime import datetime

from backend.contracts.common import utc_now
from backend.contracts.focus import FocusObjective, FocusStatus, FocusStep
from backend.infrastructure.persistence.repositories.focus import SQLiteFocusObjectiveRepository


class ObjectiveManager:
    def __init__(self, repository: SQLiteFocusObjectiveRepository) -> None:
        self.repository = repository

    def create(self, description: str, *, deadline: datetime | None = None,
               priority: int = 3, steps: list[str] | None = None, next_action: str = "") -> FocusObjective:
        objective = FocusObjective(
            description=description, deadline=deadline, priority=priority,
            steps=[FocusStep(title=title) for title in (steps or [])], next_action=next_action,
        )
        return self.repository.save(objective)

    def get(self, objective_id: str) -> FocusObjective | None:
        return self.repository.get(objective_id)

    def active(self) -> list[FocusObjective]:
        return self.repository.list_active()

    def require(self, objective_id: str) -> FocusObjective:
        objective = self.get(objective_id)
        if objective is None:
            raise KeyError(objective_id)
        return objective

    def set_status(self, objective_id: str, status: FocusStatus, *, reason: str = "") -> FocusObjective:
        objective = self.require(objective_id)
        if status in {FocusStatus.ABANDONED, FocusStatus.DEFERRED} and not reason.strip():
            raise ValueError("A reason is required to abandon or defer an objective")
        now = utc_now()
        history = [*objective.history, {"at": now.isoformat(), "action": "status", "value": status.value, "reason": reason}]
        updated = objective.model_copy(update={"status": status, "history": history, "updated_at": now})
        return self.repository.save(updated)

    def add_blocker(self, objective_id: str, blocker: str) -> FocusObjective:
        if not blocker.strip():
            raise ValueError("Blocker is required")
        objective = self.require(objective_id)
        return self.repository.save(objective.model_copy(update={
            "blockers": [*objective.blockers, blocker.strip()], "updated_at": utc_now(),
        }))
