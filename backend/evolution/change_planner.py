"""Create a persisted proposal without applying or authorizing a change."""

from backend.config.config_manager import ConfigManager
from backend.contracts.evolution import EvolutionProposal
from backend.infrastructure.persistence.repositories.evolution import SQLiteEvolutionProposalRepository

from .behavior_analyzer import BehaviorAnalyzer
from .component_mapper import ComponentMapper, TargetKind, is_critical_path
from .feedback_interpreter import FeedbackInterpreter


class ChangePlanner:
    def __init__(self, repository: SQLiteEvolutionProposalRepository, config: ConfigManager,
                 interpreter: FeedbackInterpreter | None = None,
                 analyzer: BehaviorAnalyzer | None = None,
                 mapper: ComponentMapper | None = None) -> None:
        self.repository = repository
        self.config = config
        self.interpreter = interpreter or FeedbackInterpreter()
        self.analyzer = analyzer or BehaviorAnalyzer()
        self.mapper = mapper or ComponentMapper()

    def plan(self, feedback: str) -> EvolutionProposal:
        interpretation = self.interpreter.interpret(feedback)
        analysis = self.analyzer.analyze(interpretation)
        target = self.mapper.map(interpretation)
        evolution = self.config.get().evolution
        if not evolution.enabled:
            raise PermissionError("Self-evolution is disabled")
        if target.kind == TargetKind.PROMPT and evolution.prompt_changes == "disabled":
            raise PermissionError("Prompt evolution is disabled")
        if target.kind == TargetKind.CONFIG and evolution.personality_changes == "disabled":
            raise PermissionError("Personality evolution is disabled")
        approval = (
            target.requires_approval or is_critical_path(target.path)
            or target.kind == TargetKind.FILE
            or (target.kind == TargetKind.PROMPT and evolution.prompt_changes != "configurable")
            or (target.kind == TargetKind.CONFIG and evolution.personality_changes != "configurable")
        )
        proposal = EvolutionProposal(
            category=interpretation.category,
            feedback_summary=interpretation.summary,
            hypothesis=analysis.hypothesis,
            target_components=[target.component],
            target_files=[target.path],
            requires_approval=approval,
            justification=f"Sinal explícito: {interpretation.matched_cue}. {analysis.validation_goal}",
        )
        return self.repository.save(proposal)
