"""Map feedback only to known components; classify critical targets by path."""

from dataclasses import dataclass
from enum import Enum

from backend.contracts.evolution import EvolutionCategory

from .feedback_interpreter import FeedbackInterpretation


class TargetKind(str, Enum):
    PROMPT = "prompt"
    CONFIG = "config"
    FILE = "file"


@dataclass(frozen=True)
class ComponentTarget:
    component: str
    path: str
    kind: TargetKind
    requires_approval: bool


class ComponentMapper:
    _MAP = {
        EvolutionCategory.PREFERENCE: ComponentTarget("personality", "backend/config/defaults/default.yaml", TargetKind.CONFIG, False),
        EvolutionCategory.BEHAVIORAL: ComponentTarget("cognition", "backend/prompts/modes/general.md", TargetKind.PROMPT, False),
        EvolutionCategory.FACTUAL_CORRECTION: ComponentTarget("cognition", "backend/prompts/core/honesty.md", TargetKind.PROMPT, True),
        EvolutionCategory.NEW_CAPABILITY: ComponentTarget("runtime", "backend/runtime/conversation/conversation_manager.py", TargetKind.FILE, True),
        EvolutionCategory.ARCHITECTURAL: ComponentTarget("core", "backend/core/orchestrator.py", TargetKind.FILE, True),
    }

    def map(self, interpretation: FeedbackInterpretation) -> ComponentTarget:
        folded = interpretation.summary.casefold()
        if any(term in folded for term in ("execution gateway", "política de segurança", "politica de seguranca")):
            return ComponentTarget("security", "backend/security/execution_gateway.py", TargetKind.FILE, True)
        return self._MAP[interpretation.category]


def is_critical_path(path: str) -> bool:
    return path.startswith(("backend/core/", "backend/security/", "backend/prompts/core/", "backend/autonomy/permissions/"))
