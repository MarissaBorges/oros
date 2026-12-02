"""Step progress and next action management."""

from backend.contracts.common import utc_now
from backend.contracts.focus import FocusObjective, FocusStatus, FocusStep

from .objective_manager import ObjectiveManager


class MilestoneManager:
    def __init__(self, objectives: ObjectiveManager) -> None:
        self.objectives = objectives

    def complete_step(self, objective_id: str, index: int) -> FocusObjective:
        objective = self.objectives.require(objective_id)
        if objective.status != FocusStatus.ACTIVE:
            raise ValueError("Only active objectives can advance")
        if not 0 <= index < len(objective.steps):
            raise IndexError(index)
        steps = [step.model_copy(deep=True) for step in objective.steps]
        steps[index] = FocusStep(title=steps[index].title, completed=True, notes=steps[index].notes)
        progress = 100 * sum(step.completed for step in steps) / len(steps)
        remaining = next((step.title for step in steps if not step.completed), "")
        now = utc_now()
        updated = objective.model_copy(update={
            "steps": steps, "progress": progress, "next_action": remaining,
            "history": [*objective.history, {"at": now.isoformat(), "action": "step_completed", "index": index}],
            "updated_at": now,
        })
        return self.objectives.repository.save(updated)
