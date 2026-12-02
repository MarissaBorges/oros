"""EVO-01/02: explicit feedback becomes a durable, risk-classified proposal."""

import pytest

from backend.app.bootstrap import create_application
from backend.contracts.evolution import EvolutionCategory, EvolutionStatus
from backend.evolution import ChangePlanner, FeedbackInterpreter


def _app(tmp_path):
    return create_application(
        db_path=tmp_path / "oros.sqlite3", log_dir=tmp_path / "logs",
        legacy_json_path=None, recover_on_start=False,
    )


@pytest.mark.parametrize(("text", "category", "target", "approval"), [
    ("Prefiro respostas curtas.", EvolutionCategory.PREFERENCE, "backend/config/defaults/default.yaml", False),
    ("Você está muito engessado.", EvolutionCategory.BEHAVIORAL, "backend/prompts/modes/general.md", False),
    ("Essa informação está errada.", EvolutionCategory.FACTUAL_CORRECTION, "backend/prompts/core/honesty.md", True),
    ("Quero que você acompanhe meus projetos.", EvolutionCategory.NEW_CAPABILITY, "backend/runtime/conversation/conversation_manager.py", True),
    ("Quero mudar o mecanismo de memória.", EvolutionCategory.ARCHITECTURAL, "backend/core/orchestrator.py", True),
    ("Melhore o Execution Gateway.", EvolutionCategory.ARCHITECTURAL, "backend/security/execution_gateway.py", True),
])
def test_classifies_maps_and_persists_feedback(tmp_path, text, category, target, approval):
    app = _app(tmp_path)
    try:
        proposal = ChangePlanner(app.context.evolution, app.context.config_manager).plan(text)
        assert proposal.category == category
        assert proposal.target_files == [target]
        assert proposal.requires_approval is approval
        assert proposal.status == EvolutionStatus.PROPOSED
        assert proposal.justification and "precisa ser verificada" in proposal.hypothesis
    finally:
        app.stop()
    restarted = _app(tmp_path)
    try:
        assert restarted.context.evolution.get(proposal.id) == proposal
    finally:
        restarted.stop()


def test_ambiguous_feedback_and_disabled_evolution_do_not_create_proposals(tmp_path):
    app = _app(tmp_path)
    try:
        planner = ChangePlanner(app.context.evolution, app.context.config_manager)
        with pytest.raises(ValueError):
            planner.plan("Olá")
        app.context.config_manager.update({"evolution": {"enabled": False}})
        with pytest.raises(PermissionError):
            planner.plan("Prefiro respostas curtas")
        assert app.context.evolution.list_all() == []
    finally:
        app.stop()
