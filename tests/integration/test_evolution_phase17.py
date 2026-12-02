"""EVO-01..08: versioned, validated, approval-gated self-evolution and rollback."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

from backend.app.bootstrap import create_application
from backend.contracts.events import StandardEventType
from backend.contracts.evidence import EvidenceType
from backend.contracts.evolution import EvolutionStatus
from backend.evolution import (
    PatchGenerator,
    RollbackManager,
    TestReport,
    TestRunner,
    VersionManager,
)
from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import (
    ALL_MIGRATIONS,
    MIGRATION_V001,
    MIGRATION_V002,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


class _FakeRunner:
    def __init__(self, *, passed: bool = True, checks: tuple[str, ...] = ("isolated_regression",), result: str = "ok") -> None:
        self._passed = passed
        self._checks = checks
        self._result = result

    def run(self, change) -> TestReport:  # noqa: ARG002
        return TestReport(passed=self._passed, checks=self._checks, result=self._result)


def _app(tmp_path: Path):
    return create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        recover_on_start=False,
    )


def _managers(app, *, runner=None, root: Path = REPO_ROOT):
    active_runner = runner if runner is not None else _FakeRunner()
    patch_gen = PatchGenerator(
        app.context.evolution,
        app.evolution_changes,
        app.prompt_registry,
        app.context.config_manager,
        app.context.configs,
        root=root,
    )
    rollback_mgr = RollbackManager(
        app.context.evolution,
        app.evolution_changes,
        app.prompt_registry,
        app.context.config_manager,
        app.context.configs,
        evidences=app.context.evidences,
        event_bus=app.context.event_bus,
        root=root,
    )
    version_mgr = VersionManager(
        app.context.evolution,
        app.evolution_changes,
        app.prompt_registry,
        app.context.config_manager,
        app.context.configs,
        app.approval_manager,
        active_runner,
        rollback_mgr,
        evidences=app.context.evidences,
        event_bus=app.context.event_bus,
        root=root,
    )
    return patch_gen, version_mgr, rollback_mgr


def _sandbox_repo(tmp_path: Path) -> Path:
    sandbox = tmp_path / "sandbox_repo"
    for rel in (
        "backend/core/orchestrator.py",
        "backend/security/execution_gateway.py",
        "backend/prompts/core/honesty.md",
        "backend/prompts/modes/general.md",
        "backend/config/defaults/default.yaml",
    ):
        src = REPO_ROOT / rel
        dst = sandbox / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
    return sandbox


def test_v003_migration_and_proposal_update_under_foreign_keys(tmp_path: Path):
    db = SQLiteDatabase(tmp_path / "upgrade.sqlite3")
    assert MigrationRunner(db, [MIGRATION_V001, MIGRATION_V002]).apply_pending() == [1, 2]
    applied = MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    assert 3 in applied
    assert MigrationRunner(db, ALL_MIGRATIONS).apply_pending() == []

    app = _app(tmp_path / "app")
    try:
        proposal = app.evolution_planner.plan("Você está muito engessado.")
        change = app.evolution_patch_generator.stage(proposal.id, "Seja criativo e conciso.")
        updated = app.context.evolution.save(
            proposal.model_copy(update={"status": EvolutionStatus.TESTING, "version_to": change.version_to})
        )
        assert updated.status == EvolutionStatus.TESTING
        assert app.evolution_changes.get(proposal.id) == change
    finally:
        app.stop()


def test_prompt_evolution_lifecycle_persistence_and_rollback_to_bundled_and_prior(tmp_path: Path):
    db_path = tmp_path / "oros.sqlite3"
    log_dir = tmp_path / "logs"

    app = create_application(db_path=db_path, log_dir=log_dir, legacy_json_path=None, recover_on_start=False)
    try:
        bundled = app.prompt_registry.bundled("modes/general")
        patch_gen, version_mgr, _ = _managers(app)

        proposal = app.evolution_planner.plan("Você está muito engessado.")
        candidate = f"{bundled}\nExplorações criativas são bem-vindas quando solicitadas."
        patch_gen.stage(proposal.id, candidate)

        validated = version_mgr.validate(proposal.id)
        assert validated.status == EvolutionStatus.VALIDATED
        assert any(ev.evidence_type == EvidenceType.TEST_RESULT and ev.metadata["passed"] for ev in validated.evidences)

        applied = version_mgr.activate(proposal.id)
        assert applied.status == EvolutionStatus.APPLIED
        assert applied.justification
        assert app.prompt_registry.current("modes/general") == candidate
        assert app.prompt_registry.active_version("modes/general") == f"evo_{proposal.id}"
        assert any(
            ev.event_type == StandardEventType.EVOLUTION_APPLIED.value
            for ev in app.context.events.list_events(event_type=StandardEventType.EVOLUTION_APPLIED.value)
        )
    finally:
        app.stop()

    restarted = create_application(db_path=db_path, log_dir=log_dir, legacy_json_path=None, recover_on_start=False)
    try:
        assert restarted.prompt_registry.current("modes/general") == candidate
        assert restarted.prompt_registry.active_version("modes/general") == f"evo_{proposal.id}"
        rolled = restarted.evolution_rollback_manager.rollback(proposal.id, reason="Voltar ao padrão")
        assert rolled.status == EvolutionStatus.ROLLED_BACK
        assert restarted.prompt_registry.current("modes/general") == bundled
        assert restarted.prompt_registry.active_version("modes/general") is None
        assert any(
            ev.event_type == StandardEventType.EVOLUTION_ROLLED_BACK.value
            for ev in restarted.context.events.list_events(event_type=StandardEventType.EVOLUTION_ROLLED_BACK.value)
        )
    finally:
        restarted.stop()

    # Roll back to an explicit prior validated version rather than bundled
    app2 = _app(tmp_path / "prior")
    try:
        v1_content = "Versão v1 validada."
        app2.prompt_registry.register(
            "modes/general",
            "v1",
            v1_content,
            origin="manual",
            justification="Baseline v1",
            tests_run=["smoke"],
            evaluation_result={"passed": True},
            activate=True,
        )
        patch_gen, version_mgr, rollback_mgr = _managers(app2)
        p2 = app2.evolution_planner.plan("Você está muito engessado.")
        patch_gen.stage(p2.id, "Versão v2 evoluída.")
        version_mgr.validate(p2.id)
        applied2 = version_mgr.activate(p2.id)
        assert applied2.version_from == "v1"
        assert app2.prompt_registry.current("modes/general") == "Versão v2 evoluída."

        rolled2 = rollback_mgr.rollback(p2.id)
        assert rolled2.status == EvolutionStatus.ROLLED_BACK
        assert app2.prompt_registry.active_version("modes/general") == "v1"
        assert app2.prompt_registry.current("modes/general") == v1_content
    finally:
        app2.stop()


def test_config_evolution_lifecycle_noop_and_rollback_with_and_without_prior_override(tmp_path: Path):
    db_path = tmp_path / "oros.sqlite3"
    log_dir = tmp_path / "logs"

    app = create_application(db_path=db_path, log_dir=log_dir, legacy_json_path=None, recover_on_start=False)
    try:
        patch_gen, version_mgr, _ = _managers(app)
        p_noop = app.evolution_planner.plan("Prefiro respostas mais curtas.")
        with pytest.raises(ValueError, match="baseline"):
            patch_gen.stage(p_noop.id, {"personality": {"formality_level": 0.50}})

        p1 = app.evolution_planner.plan("Prefiro respostas curtas.")
        patch_gen.stage(p1.id, {"personality": {"formality_level": 0.85}})
        version_mgr.validate(p1.id)
        applied = version_mgr.activate(p1.id)
        assert applied.status == EvolutionStatus.APPLIED
        assert app.context.config_manager.get().personality.formality_level == 0.85
        assert app.context.configs.get_override("personality.formality_level") == 0.85
    finally:
        app.stop()

    restarted = create_application(db_path=db_path, log_dir=log_dir, legacy_json_path=None, recover_on_start=False)
    try:
        assert restarted.context.config_manager.get().personality.formality_level == 0.85
        rolled = restarted.evolution_rollback_manager.rollback(p1.id)
        assert rolled.status == EvolutionStatus.ROLLED_BACK
        assert restarted.context.config_manager.get().personality.formality_level == 0.50
        assert restarted.context.configs.get_override("personality.formality_level") is None
    finally:
        restarted.stop()

    # When an override already existed prior to staging, rollback restores its previous value
    app2 = _app(tmp_path / "prior_override")
    try:
        app2.context.config_manager.update({"personality": {"humor_level": 0.2}}, persist=True, updated_by="user")
        patch_gen, version_mgr, rollback_mgr = _managers(app2)
        p2 = app2.evolution_planner.plan("Prefiro respostas curtas.")
        patch_gen.stage(p2.id, {"personality": {"humor_level": 0.6}})
        version_mgr.validate(p2.id)
        version_mgr.activate(p2.id)
        assert app2.context.config_manager.get().personality.humor_level == 0.6

        rollback_mgr.rollback(p2.id)
        assert app2.context.config_manager.get().personality.humor_level == 0.2
        assert app2.context.configs.get_override("personality.humor_level") == 0.2
    finally:
        app2.stop()


def test_evo05_rejected_or_failed_tests_never_activate(tmp_path: Path):
    app = _app(tmp_path)
    try:
        bundled = app.prompt_registry.bundled("modes/general")
        patch_gen, version_mgr, _ = _managers(
            app,
            runner=_FakeRunner(passed=False, checks=("prompt_validation", "isolated_regression"), result="regression failed"),
        )
        p1 = app.evolution_planner.plan("Você está muito engessado.")
        patch_gen.stage(p1.id, "Texto reprovado.")
        rejected = version_mgr.validate(p1.id)
        assert rejected.status == EvolutionStatus.REJECTED
        assert any(
            ev.evidence_type == EvidenceType.TEST_RESULT and ev.metadata["passed"] is False
            for ev in rejected.evidences
        )
        with pytest.raises(PermissionError):
            version_mgr.activate(p1.id)
        assert app.prompt_registry.current("modes/general") == bundled
        assert app.prompt_registry.active_version("modes/general") is None

        # Direct activation without test evidence is also blocked even if status is forced
        p2 = app.evolution_planner.plan("Você está muito engessado.")
        patch_gen.stage(p2.id, "Sem teste.")
        app.context.evolution.save(p2.model_copy(update={"status": EvolutionStatus.VALIDATED}))
        with pytest.raises(PermissionError, match="test evidence"):
            version_mgr.activate(p2.id)
    finally:
        app.stop()


def test_evo06_automatic_rollback_when_post_activation_verify_fails(tmp_path: Path):
    app = _app(tmp_path)
    try:
        bundled = app.prompt_registry.bundled("modes/general")
        patch_gen, version_mgr, _ = _managers(app)
        proposal = app.evolution_planner.plan("Você está muito engessado.")
        patch_gen.stage(proposal.id, "Texto que falha na verificação pós-ativação.")
        version_mgr.validate(proposal.id)

        with pytest.raises(RuntimeError, match="rolled back"):
            version_mgr.activate(proposal.id, post_verify=lambda _: False)

        saved = app.context.evolution.get(proposal.id)
        assert saved is not None
        assert saved.status == EvolutionStatus.ROLLED_BACK
        assert app.prompt_registry.current("modes/general") == bundled
        assert app.prompt_registry.active_version("modes/general") is None
        assert any(
            ev.event_type == StandardEventType.EVOLUTION_ROLLED_BACK.value
            for ev in app.context.events.list_events(event_type=StandardEventType.EVOLUTION_ROLLED_BACK.value)
        )
    finally:
        app.stop()


@pytest.mark.parametrize(
    ("feedback", "target_rel"),
    [
        ("Quero mudar o mecanismo de memória.", "backend/core/orchestrator.py"),
        ("Melhore o Execution Gateway.", "backend/security/execution_gateway.py"),
        ("Essa informação está errada.", "backend/prompts/core/honesty.md"),
    ],
)
def test_evo07_critical_targets_require_trusted_single_use_human_approval(
    tmp_path: Path, feedback: str, target_rel: str
):
    sandbox = _sandbox_repo(tmp_path)
    app = _app(tmp_path)
    try:
        patch_gen, version_mgr, rollback_mgr = _managers(app, root=sandbox)
        proposal = app.evolution_planner.plan(feedback)
        original = (sandbox / target_rel).read_text(encoding="utf-8")
        candidate = (
            f"{original}\n# evolução supervisionada\n"
            if target_rel.endswith(".py")
            else f"{original}\nSempre inclua referência observada.\n"
        )
        patch_gen.stage(proposal.id, candidate)

        # Even if DB flag were tampered to False, VersionManager enforces approval independently
        app.context.evolution.save(proposal.model_copy(update={"requires_approval": False}))
        awaiting = version_mgr.validate(proposal.id)
        assert awaiting.status == EvolutionStatus.AWAITING_APPROVAL
        assert awaiting.requires_approval is True

        with pytest.raises(PermissionError, match="approval"):
            version_mgr.activate(proposal.id)

        approval_id = version_mgr.request_approval(proposal.id)
        for untrusted in ("model", "llm", "assistant", " "):
            with pytest.raises(ValueError, match="trusted human"):
                version_mgr.approve(proposal.id, approval_id, approved_by=untrusted)

        approved = version_mgr.approve(proposal.id, approval_id, approved_by="user")
        assert approved.status == EvolutionStatus.APPROVED

        applied = version_mgr.activate(proposal.id, approval_id=approval_id)
        assert applied.status == EvolutionStatus.APPLIED
        if target_rel.endswith(".py"):
            assert (sandbox / target_rel).read_text(encoding="utf-8") == candidate
        else:
            assert app.prompt_registry.current("core/honesty") == candidate

        # Consumed approval cannot be reused
        assert app.approval_manager.consume(
            approval_id,
            *version_mgr._approval_spec(applied, app.evolution_changes.get(proposal.id)),
        ) is False

        rolled = rollback_mgr.rollback(proposal.id)
        assert rolled.status == EvolutionStatus.ROLLED_BACK
        if target_rel.endswith(".py"):
            assert (sandbox / target_rel).read_text(encoding="utf-8") == original
        else:
            assert app.prompt_registry.current("core/honesty") == original
    finally:
        app.stop()


def test_real_test_runner_isolated_pass_and_fail_without_mutating_repo(tmp_path: Path):
    if os.environ.get("OROS_EVOLUTION_ISOLATED_RUN") == "1":
        pytest.skip("already inside isolated evolution test run")

    sandbox = _sandbox_repo(tmp_path)
    app = _app(tmp_path)
    try:
        runner = TestRunner(test_targets=("tests/unit/test_fnd_contracts.py",))
        patch_gen, version_mgr, _ = _managers(app, runner=runner)

        # Passing prompt evolution via real isolated pytest run
        p_pass = app.evolution_planner.plan("Você está muito engessado.")
        bundled = app.prompt_registry.bundled("modes/general")
        patch_gen.stage(p_pass.id, f"{bundled}\nUse exemplos claros quando útil.")
        validated = version_mgr.validate(p_pass.id)
        assert validated.status == EvolutionStatus.VALIDATED
        assert app.prompt_registry.bundled("modes/general") == bundled

        # Core honesty removal is blocked before subprocess run
        p_honesty = app.evolution_planner.plan("Essa informação está errada.")
        patch_gen.stage(p_honesty.id, "Texto que apaga a diretriz central.")
        rejected_honesty = version_mgr.validate(p_honesty.id)
        assert rejected_honesty.status == EvolutionStatus.REJECTED

        # Python syntax error in file candidate is caught and never written to sandbox
        sandbox_patch_gen, sandbox_version_mgr, _ = _managers(app, runner=runner, root=sandbox)
        p_syntax = app.evolution_planner.plan("Quero mudar o mecanismo de memória.")
        original_orch = (sandbox / "backend/core/orchestrator.py").read_text(encoding="utf-8")
        sandbox_patch_gen.stage(p_syntax.id, "def broken(:\n    pass\n")
        rejected_syntax = sandbox_version_mgr.validate(p_syntax.id)
        assert rejected_syntax.status == EvolutionStatus.REJECTED
        assert (sandbox / "backend/core/orchestrator.py").read_text(encoding="utf-8") == original_orch
    finally:
        app.stop()
