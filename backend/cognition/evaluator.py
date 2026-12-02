"""Evidence-aware output evaluation and bounded refinement."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class Evaluation:
    passed: bool
    feedback: str
    missing: tuple[str, ...] = ()


class Evaluator:
    def evaluate(self, answer: str, *, criteria: list[str], tool_errors: list[str] | None = None) -> Evaluation:
        missing = tuple(criterion for criterion in criteria if criterion.casefold() not in answer.casefold())
        errors = tuple(tool_errors or ())
        if not answer.strip():
            return Evaluation(False, "Empty answer", missing)
        if errors:
            return Evaluation(False, "Tool execution failed or was denied", missing)
        if missing:
            return Evaluation(False, "Completion criteria not demonstrated", missing)
        return Evaluation(True, "Criteria found in answer")

    def refine(self, draft: str, *, criteria: list[str], revise: Callable[[str, Evaluation], str], max_rounds: int = 2) -> tuple[str, Evaluation]:
        if max_rounds < 0 or max_rounds > 5:
            raise ValueError("Invalid refinement budget")
        answer = draft
        for _ in range(max_rounds + 1):
            result = self.evaluate(answer, criteria=criteria)
            if result.passed:
                return answer, result
            if _ < max_rounds:
                answer = revise(answer, result)
        return answer, result
