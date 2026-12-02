"""Ephemeral expression selection; no claims of human feelings."""

from enum import Enum


class InteractionContext(str, Enum):
    ROUTINE = "routine"
    INFORMAL = "informal"
    SENSITIVE = "sensitive"
    SECURITY = "security"
    CRITICAL = "critical"


def classify_context(message: str) -> InteractionContext:
    """Use conservative cues only for response style; never persist this classification."""
    normalized = message.casefold()
    if any(term in normalized for term in ("vazamento", "invasão", "senha exposta", "security breach")):
        return InteractionContext.SECURITY
    if any(term in normalized for term in ("erro crítico", "falha crítica", "perda de dados", "produção caiu")):
        return InteractionContext.CRITICAL
    if any(term in normalized for term in ("luto", "depressão", "ansiedade", "doença", "morreu")):
        return InteractionContext.SENSITIVE
    if any(term in normalized for term in ("piada", "brincadeira", "haha", "rsrs")):
        return InteractionContext.INFORMAL
    return InteractionContext.ROUTINE
