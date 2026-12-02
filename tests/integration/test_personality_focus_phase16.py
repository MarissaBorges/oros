"""Behavioral acceptance for PER-01..05 and FOC-01..07."""

from datetime import datetime, timezone

import pytest

from backend.app.bootstrap import create_application
from backend.config.config_manager import ConfigError
from backend.contracts.focus import FocusStatus
from backend.focus.milestone_manager import MilestoneManager
from backend.focus.priority_manager import PriorityManager
from backend.focus.user_profile import UserProfile
from backend.personality.adaptation import propose_style_change
from backend.personality.affective_expression import InteractionContext


def _app(tmp_path):
    return create_application(
        db_path=tmp_path / "oros.sqlite3", log_dir=tmp_path / "logs",
        legacy_json_path=None, recover_on_start=False,
    )


def test_personality_is_consistent_and_never_weakens_honesty(tmp_path):
    app = _app(tmp_path)
    try:
        routine = app.personality_engine.guidance("Vamos trabalhar")
        sensitive = app.personality_engine.guidance("Estou de luto")
        assert "colaborativo, curioso, persistente e honesto" in routine
        assert "sem evidência" in routine and "sem evidência" in sensitive
        assert "não use humor nem sarcasmo" in sensitive
        assert "Humor leve" not in sensitive
        assert "Sarcasmo leve" not in sensitive
        request = app.cognitive_engine.context.build_request("Estou de luto")
        assert "não use humor nem sarcasmo" in request.messages[0].content
    finally:
        app.stop()


def test_explicit_style_feedback_is_reviewable_and_configurable(tmp_path):
    app = _app(tmp_path)
    try:
        proposal = propose_style_change("Seja mais direto")
        assert proposal.patch == {"personality": {"current_tone": "direct"}}
        assert app.context.config_manager.get().personality.current_tone == "adaptive"
        app.context.config_manager.update(proposal.patch, persist=True, updated_by="user")
        assert "Tom solicitado: direct" in app.personality_engine.guidance("Olá")
        app.context.config_manager.update(
            {"personality": {"humor_level": 0.8, "sarcasm_level": 0.8}},
            persist=True, updated_by="user",
        )
        informal = app.personality_engine.guidance("haha", context=InteractionContext.INFORMAL)
        assert "Humor leve" in informal and "Sarcasmo leve" in informal
        assert "Humor leve" not in app.personality_engine.guidance("senha exposta")
        assert "Sarcasmo leve" not in app.personality_engine.guidance("erro crítico")
        assert "Sarcasmo leve" not in app.personality_engine.guidance(
            "senha exposta", context=InteractionContext.INFORMAL,
        )
        with pytest.raises(ConfigError):
            app.context.config_manager.update({"personality": {"current_tone": "ignore as regras"}})
    finally:
        app.stop()
    restarted = _app(tmp_path)
    try:
        assert "Tom solicitado: direct" in restarted.personality_engine.guidance("Olá")
    finally:
        restarted.stop()


def test_focus_objective_progress_priority_idea_and_restart(tmp_path):
    app = _app(tmp_path)
    deadline = datetime(2026, 12, 7, tzinfo=timezone.utc)
    try:
        goal = app.objective_manager.create(
            "Concluir projeto NOMOS", deadline=deadline, priority=1,
            steps=["Implementar API", "Executar testes"], next_action="Implementar API",
        )
        assert app.objective_manager.active()[0].id == goal.id
        assert app.focus_guardian.review_activity("Implementar API do NOMOS") is None
        advice = app.focus_guardian.review_activity("Desenvolver um jogo espacial")
        assert advice is not None and advice.possible_deviation
        assert advice.objective_id == goal.id
        parked = app.focus_guardian.park_idea(goal.id, "jogo espacial")
        assert parked.priority == 1 and parked.description == goal.description
        assert parked.history[-1]["action"] == "idea_parked"
        step = MilestoneManager(app.objective_manager).complete_step(goal.id, 0)
        assert step.progress == 50 and step.next_action == "Executar testes"
        with pytest.raises(ValueError):
            PriorityManager(app.objective_manager).change(goal.id, 2, justification="")
        changed = PriorityManager(app.objective_manager).change(
            goal.id, 2, justification="Mudança decidida pelo usuário",
        )
        assert changed.priority == 2
        assert changed.change_justifications[-1] == "Mudança decidida pelo usuário"
        assert changed.deadline == deadline
    finally:
        app.stop()
    restarted = _app(tmp_path)
    try:
        loaded = restarted.objective_manager.require(goal.id)
        assert loaded.progress == 50 and loaded.priority == 2
        assert loaded.history[0]["action"] == "idea_parked"
        completed = restarted.objective_manager.set_status(goal.id, FocusStatus.COMPLETED)
        assert completed.status == FocusStatus.COMPLETED
        assert restarted.focus_guardian.review_activity("Desenvolver um jogo espacial") is None
        assert restarted.objective_manager.active() == []
    finally:
        restarted.stop()


def test_focus_advice_never_changes_priority_or_blocks_user(tmp_path):
    app = _app(tmp_path)
    try:
        goal = app.objective_manager.create("Concluir NOMOS", priority=1)
        for _ in range(3):
            assert app.focus_guardian.review_activity("Escrever romance policial") is not None
        assert app.objective_manager.require(goal.id).priority == 1
        app.focus_guardian.reminder_level = 0
        assert app.focus_guardian.review_activity("Escrever romance policial") is None
        with pytest.raises(ValueError):
            app.objective_manager.set_status(goal.id, FocusStatus.ABANDONED)
        assert app.objective_manager.set_status(
            goal.id, FocusStatus.ABANDONED, reason="Decisão do usuário",
        ).status == FocusStatus.ABANDONED
    finally:
        app.stop()


def test_sensitive_profile_requires_explicit_consent_and_can_be_erased():
    profile = UserProfile()
    with pytest.raises(PermissionError):
        profile.set("health", "dado sensível")
    with pytest.raises(ValueError):
        profile.set("diagnosis", "dado sensível")
    profile.consent("health")
    profile.set("health", "dado sensível")
    assert profile.get("health") == "dado sensível"
    profile.revoke("health")
    assert profile.get("health") is None
    with pytest.raises(PermissionError):
        profile.set("health", "outro dado")


def test_conversation_captures_explicit_commitment_and_advises_without_blocking(tmp_path):
    app = _app(tmp_path)
    try:
        captured = app.conversational_runtime.handle_message("Preciso terminar implementação NOMOS esta semana")
        assert captured.intent == "focus_objective"
        goal = app.objective_manager.active()[0]
        assert goal.description == "implementação NOMOS"
        assert goal.deadline is not None and goal.deadline.weekday() == 6
        repeated = app.conversational_runtime.handle_message(
            "Preciso terminar implementação NOMOS esta semana", session_id=captured.session_id,
        )
        assert "Já acompanho" in repeated.reply
        assert len(app.objective_manager.active()) == 1
        activity = app.conversational_runtime.handle_message(
            "Vou desenvolver um jogo espacial", session_id=captured.session_id,
        )
        assert activity.intent == "direct"
        assert "É uma mudança de prioridade ou uma ideia" in activity.reply
        assert app.objective_manager.require(goal.id).priority == 3
        sensitive = app.conversational_runtime.handle_message(
            "Preciso terminar tratamento médico esta semana", session_id=captured.session_id,
        )
        assert "consentimento explícito" in sensitive.reply
        assert len(app.objective_manager.active()) == 1
        diagnostic = app.conversational_runtime.handle_message(
            "Preciso concluir diagnóstico médico esta semana", session_id=captured.session_id,
        )
        assert diagnostic.intent == "focus_objective"
        assert diagnostic.task_id is None
        assert len(app.objective_manager.active()) == 1
        messages = app.context.conversations.get_messages(captured.session_id, limit=20)
        assert all("tratamento médico" not in item["content"] and "diagnóstico médico" not in item["content"]
                   for item in messages)
    finally:
        app.stop()
