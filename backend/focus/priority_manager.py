"""Priority changes require an explicit user justification."""

from backend.contracts.common import utc_now
from backend.contracts.focus import FocusObjective

from .objective_manager import ObjectiveManager


class PriorityManager:
    def __init__(self, objectives: ObjectiveManager) -> None:
        self.objectives = objectives

    def change(self, objective_id: str, priority: int, *, justification: str) -> FocusObjective:
        if not justification.strip():
            raise ValueError("Priority changes require a justification")
        if not 1 <= priority <= 5:
            raise ValueError("Priority must be between 1 and 5")
        objective = self.objectives.require(objective_id)
        now = utc_now()
        updated = objective.model_copy(update={
            "priority": priority,
            "change_justifications": [*objective.change_justifications, justification.strip()],
            "history": [*objective.history, {"at": now.isoformat(), "action": "priority_changed", "from": objective.priority, "to": priority, "reason": justification.strip()}],
            "updated_at": now,
        })
        return self.objectives.repository.save(updated)
