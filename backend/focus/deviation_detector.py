"""Lightweight relevance signal for advisory focus checks."""

import re

from backend.contracts.focus import FocusObjective

_WORDS = re.compile(r"[\wÀ-ÿ]{4,}", re.UNICODE)
_STOP = {"para", "como", "sobre", "essa", "esse", "este", "esta", "fazer", "preciso", "quero"}


def _terms(text: str) -> set[str]:
    return {word for word in _WORDS.findall(text.casefold()) if word not in _STOP}


def is_deviation(activity: str, objective: FocusObjective) -> bool:
    """Only flag a plausible mismatch; absence of a match is not proof of distraction."""
    activity_terms = _terms(activity)
    goal_terms = _terms(" ".join([objective.description, objective.next_action, *(s.title for s in objective.steps)]))
    return len(activity_terms) >= 2 and bool(goal_terms) and not bool(activity_terms & goal_terms)
