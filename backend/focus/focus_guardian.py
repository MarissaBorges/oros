"""Advisory follow-up; all user decisions remain executable."""

from dataclasses import dataclass

from backend.contracts.common import utc_now
from backend.contracts.focus import FocusObjective

from .deviation_detector import is_deviation
from .objective_manager import ObjectiveManager


@dataclass(frozen=True)
class FocusAdvice:
    objective_id: str
    message: str
    possible_deviation: bool


class FocusGuardian:
    def __init__(self, objectives: ObjectiveManager, *, reminder_level: float = 0.5) -> None:
        if not 0 <= reminder_level <= 1:
            raise ValueError("Reminder level must be between 0 and 1")
        self.objectives = objectives
        self.reminder_level = reminder_level

    def review_activity(self, activity: str) -> FocusAdvice | None:
        if self.reminder_level == 0 or not activity.strip():
            return None
        active = self.objectives.active()
        if not active:
            return None
        objective = active[0]
        if not is_deviation(activity, objective):
            return None
        return FocusAdvice(
            objective_id=objective.id, possible_deviation=True,
            message=f"A atividade pode não estar relacionada a '{objective.description}'. É uma mudança de prioridade ou uma ideia para depois?",
        )

    def park_idea(self, objective_id: str, idea: str) -> FocusObjective:
        if not idea.strip():
            raise ValueError("Idea is required")
        objective = self.objectives.require(objective_id)
        now = utc_now()
        updated = objective.model_copy(update={
            "history": [*objective.history, {"at": now.isoformat(), "action": "idea_parked", "idea": idea.strip()}],
            "updated_at": now,
        })
        return self.objectives.repository.save(updated)
