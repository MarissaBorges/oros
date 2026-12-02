"""Conservative, deterministic interpretation of explicit user feedback."""

from dataclasses import dataclass

from backend.contracts.evolution import EvolutionCategory


@dataclass(frozen=True)
class FeedbackInterpretation:
    category: EvolutionCategory
    summary: str
    matched_cue: str


class FeedbackInterpreter:
    _CUES: tuple[tuple[EvolutionCategory, tuple[str, ...]], ...] = (
        (EvolutionCategory.ARCHITECTURAL, ("arquitetura", "núcleo", "nucleo", "mecanismo de memória", "mecanismo de memoria", "execution gateway", "política de segurança", "politica de seguranca")),
        (EvolutionCategory.NEW_CAPABILITY, ("nova capacidade", "nova funcionalidade", "quero que você acompanhe", "quero que voce acompanhe", "adicione suporte", "implemente suporte")),
        (EvolutionCategory.FACTUAL_CORRECTION, ("informação está errada", "informacao esta errada", "isso está errado", "isso esta errado", "dado incorreto", "fato incorreto")),
        (EvolutionCategory.PREFERENCE, ("prefiro", "seja mais", "seja menos", "respostas curtas", "respostas longas")),
        (EvolutionCategory.BEHAVIORAL, ("engessado", "engessada", "comportamento", "repetitivo", "repetitiva", "muito robótico", "muito robotico")),
    )

    def interpret(self, feedback: str) -> FeedbackInterpretation:
        clean = feedback.strip()
        if not clean:
            raise ValueError("Feedback is required")
        if len(clean) > 2000:
            raise ValueError("Feedback is too long")
        folded = clean.casefold()
        for category, cues in self._CUES:
            if matched := next((cue for cue in cues if cue in folded), None):
                return FeedbackInterpretation(category, clean, matched)
        raise ValueError("Feedback category is ambiguous; request clarification")
