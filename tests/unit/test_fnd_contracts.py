"""Unit tests for the Pydantic v2 Contract Layer (FND-04)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from backend.contracts import (
    AutonomyLevel,
    Event,
    Evidence,
    EvidenceType,
    EvolutionCategory,
    EvolutionProposal,
    EvolutionStatus,
    ExecutionPolicy,
    FocusObjective,
    FocusStatus,
    FocusStep,
    InitiativeProposal,
    ModelMessage,
    ModelProfile,
    ModelRequest,
    ModelResponse,
    ModelUsage,
    PermissionLevel,
    StandardEventType,
    Task,
    TaskState,
)


def test_all_eleven_task_states_exist() -> None:
    expected = {
        "created",
        "queued",
        "planning",
        "awaiting_approval",
        "running",
        "paused",
        "completed",
        "partially_completed",
        "failed",
        "blocked",
        "cancelled",
    }
    assert {state.value for state in TaskState} == expected


def test_task_completed_requires_supporting_evidence() -> None:
    with pytest.raises(ValidationError, match="Evidence"):
        Task(
            description="Atualizar sistema",
            origin="user",
            state=TaskState.COMPLETED,
        )

    task = Task(description="Verificar disco", origin="user")
    with pytest.raises(ValidationError, match="Evidence"):
        task.state = TaskState.COMPLETED

    evidence = Evidence(
        task_id=task.id,
        evidence_type=EvidenceType.TOOL_OUTPUT,
        source="sentinel",
        observed_result="df -h OK",
    )
    completed = Task(
        id=task.id,
        description=task.description,
        origin=task.origin,
        state=TaskState.COMPLETED,
        evidences=[evidence],
    )
    assert completed.state == TaskState.COMPLETED
    assert len(completed.evidences) == 1


def test_contracts_forbid_unknown_extra_fields() -> None:
    with pytest.raises(ValidationError):
        Task(description="Teste", origin="user", unexpected_field="nope")  # type: ignore[call-arg]

    with pytest.raises(ValidationError):
        Event(event_type="task.created", source="core", rogue=123)  # type: ignore[call-arg]


def test_execution_policy_prevents_self_grant_and_sensitive_auto() -> None:
    with pytest.raises(ValidationError):
        ExecutionPolicy(domain="shell", allow_model_self_grant=True)  # type: ignore[arg-type]

    with pytest.raises(ValidationError):
        ExecutionPolicy(domain="shell", max_auto_permission=PermissionLevel.P3)

    with pytest.raises(ValidationError):
        ExecutionPolicy(domain="shell", max_auto_permission=PermissionLevel.P4)

    policy = ExecutionPolicy(
        domain="notes",
        autonomy_level=AutonomyLevel.AUTONOMOUS,
        max_auto_permission=PermissionLevel.P2,
    )
    assert policy.allow_model_self_grant is False
    assert PermissionLevel.P0 < PermissionLevel.P2 < PermissionLevel.P4


def test_evidence_event_and_model_contract_validation() -> None:
    with pytest.raises(ValidationError):
        Evidence(
            evidence_type=EvidenceType.LOG,
            source="runner",
            observed_result="done",
        )

    with pytest.raises(ValidationError):
        Evidence(
            task_id="tsk_1",
            evidence_type=EvidenceType.LOG,
            source="runner",
            observed_result="done",
            reliability=1.5,
        )

    with pytest.raises(ValidationError):
        Event(event_type="invalid_single_segment", source="core")

    with pytest.raises(ValidationError):
        ModelRequest(messages=[])

    req = ModelRequest(
        messages=[ModelMessage(role="user", content="Olá")],
        profile=ModelProfile.KNOWLEDGE,
    )
    resp = ModelResponse(
        request_id=req.request_id,
        provider="local",
        model_name="qwen2.5:3b",
        profile=req.profile,
        content="Pronto, Senhor.",
        usage=ModelUsage(prompt_tokens=10, completion_tokens=5, total_tokens=15, latency_ms=12.4),
    )
    assert resp.request_id == req.request_id


def test_initiative_focus_and_evolution_contracts_roundtrip() -> None:
    ev = Evidence(
        action_ref="smartctl",
        evidence_type=EvidenceType.SYSTEM_OBSERVATION,
        source="sentinel",
        observed_result="SMART media errors detected",
    )
    init = InitiativeProposal(
        discovery="Possível degradação do SSD",
        evidences=[ev],
        relevance=0.95,
        potential_impact="Risco de perda de dados",
        priority="critical",
        recommended_action="Executar backup e diagnóstico estendido",
        required_permission=PermissionLevel.P0,
        justification="Erro SMART crítico observado",
    )
    assert InitiativeProposal.model_validate_json(init.model_dump_json()) == init

    focus = FocusObjective(
        description="Concluir Etapa 1",
        priority=1,
        status=FocusStatus.ACTIVE,
        steps=[FocusStep(title="Fase 1.1", completed=True)],
        next_action="Iniciar Fase 1.2",
        progress=15.0,
    )
    assert FocusObjective.model_validate_json(focus.model_dump_json()) == focus

    evo = EvolutionProposal(
        category=EvolutionCategory.BEHAVIORAL,
        feedback_summary="Respostas mais diretas",
        hypothesis="Reduzir introdução em prompts de comunicação",
        target_components=["personality.communication"],
        target_files=["backend/prompts/personality/communication.md"],
        status=EvolutionStatus.PROPOSED,
        justification="Feedback explícito do usuário",
    )
    assert EvolutionProposal.model_validate_json(evo.model_dump_json()) == evo

    evt = Event(event_type=StandardEventType.EVOLUTION_PROPOSED, source="evolution")
    assert evt.event_type == "evolution.proposed"
