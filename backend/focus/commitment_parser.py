"""Conservative recognition of explicit time-bound commitments."""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from backend.personality.affective_expression import InteractionContext, classify_context

_COMMITMENT = re.compile(
    r"^\s*(?:preciso|quero|vou)\s+(?:terminar|concluir|finalizar)\s+"
    r"(?P<description>.{4,200}?)\s+(?:esta semana|até\s+(?P<date>\d{1,2}/\d{1,2}/\d{4}))\s*[.!?]?\s*$",
    re.IGNORECASE,
)
_PERSONAL_SENSITIVE = re.compile(
    r"\b(?:saúde|saude|médic[oa]|medic[oa]|terapia|tratamento|diagnóstico|diagnostico|hospital|psiquiatra)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Commitment:
    description: str
    deadline: datetime
    sensitive: bool


def parse_commitment(message: str, *, now: datetime) -> Commitment | None:
    """Recognize narrow phrasing; uncertain text is left to the ordinary conversation."""
    if now.tzinfo is None:
        raise ValueError("A timezone-aware current time is required")
    match = _COMMITMENT.fullmatch(message)
    if match is None:
        return None
    description = match.group("description").strip()
    if match.group("date"):
        try:
            day, month, year = map(int, match.group("date").split("/"))
            deadline = datetime(year, month, day, 23, 59, 59, tzinfo=now.tzinfo)
        except ValueError:
            return None
    else:
        end_of_week = now.date() + timedelta(days=6 - now.weekday())
        deadline = datetime.combine(end_of_week, datetime.max.time().replace(microsecond=0), tzinfo=now.tzinfo)
    sensitive = bool(_PERSONAL_SENSITIVE.search(message)) or classify_context(message) == InteractionContext.SENSITIVE
    return Commitment(description, deadline, sensitive)
