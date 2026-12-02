"""Turn explicit feedback into a reviewable style proposal, without persisting it."""

from dataclasses import dataclass


@dataclass(frozen=True)
class StyleProposal:
    patch: dict[str, object]
    source_feedback: str


def propose_style_change(feedback: str) -> StyleProposal | None:
    normalized = feedback.casefold().strip()
    mapping: tuple[tuple[tuple[str, ...], dict[str, object]], ...] = (
        (("mais direto", "mais objetiva", "mais objetivo"), {"current_tone": "direct"}),
        (("mais humor", "mais piadas"), {"humor_level": 0.7}),
        (("menos humor", "sem piadas"), {"humor_level": 0.0}),
        (("mais técnico", "mais tecnica", "mais técnica"), {"current_tone": "technical"}),
        (("mais formal",), {"formality_level": 0.8}),
    )
    for cues, patch in mapping:
        if any(cue in normalized for cue in cues):
            return StyleProposal(patch={"personality": patch}, source_feedback=feedback)
    return None
