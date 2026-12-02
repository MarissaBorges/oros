"""State testable hypotheses without claiming an unobserved root cause."""

from dataclasses import dataclass

from backend.contracts.evolution import EvolutionCategory

from .feedback_interpreter import FeedbackInterpretation


@dataclass(frozen=True)
class BehaviorAnalysis:
    hypothesis: str
    baseline: str
    validation_goal: str


class BehaviorAnalyzer:
    _GOALS = {
        EvolutionCategory.PREFERENCE: "A resposta deve refletir a preferência explicitamente informada.",
        EvolutionCategory.BEHAVIORAL: "O comportamento alvo deve melhorar sem perder precisão e segurança.",
        EvolutionCategory.FACTUAL_CORRECTION: "A correção deve ser verificável por fonte ou teste confiável.",
        EvolutionCategory.NEW_CAPABILITY: "A capacidade deve funcionar em teste e respeitar permissões.",
        EvolutionCategory.ARCHITECTURAL: "O comportamento existente deve permanecer válido após a mudança estrutural.",
    }

    def analyze(self, interpretation: FeedbackInterpretation) -> BehaviorAnalysis:
        category = interpretation.category
        return BehaviorAnalysis(
            hypothesis=f"Feedback {category.value} sugere um ajuste; a causa ainda precisa ser verificada.",
            baseline="Versão ativa anterior à proposta; comparar saída e testes antes de ativar.",
            validation_goal=self._GOALS[category],
        )
