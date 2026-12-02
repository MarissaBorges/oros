"""Filter and rank additional findings without replacing the original task."""

from __future__ import annotations

from dataclasses import dataclass

from backend.contracts.evidence import Evidence
from backend.contracts.policies import PermissionLevel


@dataclass(frozen=True)
class DiscoveryCandidate:
    description: str
    evidence: Evidence
    potential_impact: str
    recommended_action: str
    permission: PermissionLevel
    relevance: float
    severity: str = "medium"


class DiscoveryAnalyzer:
    def analyze(self, original_goal: str, candidates: list[DiscoveryCandidate], *, task_id: str | None = None) -> list[DiscoveryCandidate]:
        if not original_goal.strip():
            raise ValueError("Original goal is required")
        selected: list[DiscoveryCandidate] = []
        seen: set[str] = set()
        for item in candidates:
            if not all((item.description.strip(), item.potential_impact.strip(), item.recommended_action.strip())):
                continue
            if not item.evidence.verified_by_system or item.evidence.reliability < 0.7:
                continue
            if task_id and item.evidence.task_id != task_id:
                continue
            if not 0.5 <= item.relevance <= 1:
                continue
            key = item.description.casefold()
            if key in seen:
                continue
            seen.add(key)
            selected.append(item)
        return sorted(selected, key=lambda item: (item.severity == "critical", item.relevance), reverse=True)
