"""Presentation permissions for humor and sarcasm."""

from backend.config.schema import PersonalityConfig

from .affective_expression import InteractionContext


def humor_allowed(config: PersonalityConfig, context: InteractionContext) -> bool:
    return context == InteractionContext.INFORMAL and config.humor_level >= 0.5


def sarcasm_allowed(config: PersonalityConfig, context: InteractionContext) -> bool:
    return context == InteractionContext.INFORMAL and config.sarcasm_level >= 0.5
