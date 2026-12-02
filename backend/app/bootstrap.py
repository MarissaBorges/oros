"""Dependency-injection bootstrap wiring for O.R.O.S. Foundation and Runtime."""

from __future__ import annotations

import json
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Callable
from zoneinfo import ZoneInfo

from backend.config.config_manager import ConfigManager
from backend.cognition.context_engine import ContextEngine
from backend.autonomy.permissions import ApprovalManager, PermissionManager
from backend.autonomy.proactivity import DiscoveryAnalyzer, EvidenceTracker, InitiativeEngine
from backend.cognition.engine import CognitiveEngine
from backend.cognition.prompt_registry import PromptRegistry
from backend.cognition.tool_use import ToolDefinition, ToolRegistry
from backend.evolution import (
    ChangePlanner,
    PatchGenerator,
    RollbackManager,
    TestRunner,
    VersionManager,
)
from backend.focus import FocusGuardian, ObjectiveManager
from backend.knowledge import (
    KnowledgeContextManager,
    KnowledgeRetriever,
    ResearchMode,
    VaultManager,
)
from backend.personality import PersonalityEngine
from backend.contracts.evidence import Evidence, EvidenceType
from backend.contracts.policies import PermissionLevel
from backend.core.application_context import ApplicationContext
from backend.core.event_bus import EventBus
from backend.core.model_router import DefaultModelRouter
from backend.core.orchestrator import CoreOrchestrator
from backend.core.planning_engine import BasicPlanningEngine
from backend.core.policy_manager import PolicyManager
from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.models import (
    InferenceRuntime,
    LlamaCppModelProvider,
    LocalModelProvider,
    create_model_provider,
)
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.infrastructure.persistence.repositories import (
    SQLiteEvolutionChangeSetRepository,
    SQLiteKnowledgeRepository,
    create_sqlite_repositories,
)
from backend.observability import EvidenceAuditor, ExecutionTracer, MetricsCollector
from backend.observability.logging.structured_logger import StructuredLogger
from backend.security.execution_gateway import ActionOutcome, ExecutionGateway, RegisteredAction
from backend.runtime.background import (
    BackgroundExecutionRuntime,
    CancellationManager,
    JobQueue,
    ProgressReporter,
    ResourceManager,
    ResourceSnapshot,
    TaskExecutionContext,
    TaskSupervisor,
    default_linux_probe,
)
from backend.runtime.conversation import (
    ConversationalRuntime,
    DirectResponder,
    NotificationManager,
    ResponseHandler,
)

from .lifecycle import OrosApplication

ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_DB_PATH = ROOT / "data" / "database" / "oros.sqlite3"
DEFAULT_LOG_DIR = ROOT / "data" / "logs"
DEFAULT_LEGACY_JSON = ROOT / "config" / "oros.json"

_APP_LOCK = threading.Lock()
_APP_SINGLETON: OrosApplication | None = None


def _build_system_diagnostics_handler(
    resource_manager: ResourceManager,
) -> Callable[[TaskExecutionContext], dict[str, Any]]:
    def _system_diagnostics(exec_ctx: TaskExecutionContext) -> dict[str, Any]:
        exec_ctx.check_cancelled()
        exec_ctx.report_progress(
            "Coletando telemetria local de CPU, memória e disco.",
            percent=40.0,
            checkpoint={"step": "collect_snapshot"},
        )
        status = resource_manager.status()
        snapshot = status["snapshot"]
        exec_ctx.add_evidence(
            Evidence(
                task_id=exec_ctx.task.id,
                evidence_type=EvidenceType.SYSTEM_OBSERVATION,
                source="system_diagnostics",
                observed_result=json.dumps(snapshot, ensure_ascii=False),
            )
        )
        return {"snapshot": snapshot, "status": "checked"}

    return _system_diagnostics


def create_application(
    *,
    db_path: Path | None = None,
    config_override_path: Path | None = None,
    legacy_json_path: Path | None = DEFAULT_LEGACY_JSON,
    log_dir: Path | None = None,
    auto_start: bool = True,
    resource_probe: Callable[[], ResourceSnapshot] = default_linux_probe,
    recover_on_start: bool | None = None,
    direct_responder: DirectResponder | None = None,
) -> OrosApplication:
    """Assemble and optionally start an isolated OrosApplication instance."""
    resolved_db = Path(db_path) if db_path is not None else DEFAULT_DB_PATH
    resolved_logs = Path(log_dir) if log_dir is not None else DEFAULT_LOG_DIR

    db = SQLiteDatabase(resolved_db)
    migration_runner = MigrationRunner(db, ALL_MIGRATIONS)
    repos = create_sqlite_repositories(db)

    logger = StructuredLogger(resolved_logs, component="oros")
    config_manager = ConfigManager(
        override_yaml_path=config_override_path,
        legacy_json_path=legacy_json_path,
    )
    config_manager.load()
    personality_engine = PersonalityEngine(config_manager)

    event_bus = EventBus(
        event_repository=repos.events,
        logger=logger.with_context(component="event_bus"),
    )
    policy_manager = PolicyManager(
        config_manager,
        event_bus=event_bus,
        logger=logger.with_context(component="policy_manager"),
    )
    model_router = DefaultModelRouter(config_manager)
    local_model_provider = create_model_provider(config_manager)
    provider_pool = {
        "local": local_model_provider
        if isinstance(local_model_provider, LocalModelProvider)
        else LocalModelProvider(config_manager),
        "llama_cpp": local_model_provider
        if isinstance(local_model_provider, LlamaCppModelProvider)
        else LlamaCppModelProvider(config_manager),
    }
    inference_runtime = InferenceRuntime(
        local_model_provider, model_router, providers=provider_pool
    )
    prompt_registry = PromptRegistry(repos.prompts)
    evidence_tracker = EvidenceTracker(repos.evidences, repos.execution_logs)
    approval_manager = ApprovalManager(db)
    execution_gateway = ExecutionGateway(
        PermissionManager(policy_manager), approval_manager, evidence_tracker, repos.execution_logs,
    )
    tool_registry = ToolRegistry(policy_manager, gateway=execution_gateway)
    tool_registry.register(ToolDefinition(
        name="get_current_time", description="Read the current local date and time",
        parameters={"type": "object", "properties": {}, "additionalProperties": False},
        domain="diagnostics",
        permission=PermissionLevel.P0,
        specialist="diagnostics",
        handler=lambda _: {"now": datetime.now(ZoneInfo(config_manager.get().system.timezone)).isoformat()},
    ))
    cognitive_engine = CognitiveEngine(
        inference_runtime,
        ContextEngine(prompt_registry.current, personality_guidance=personality_engine.guidance),
        tool_registry,
    )
    planning_engine = BasicPlanningEngine()

    context = ApplicationContext(
        config_manager=config_manager,
        event_bus=event_bus,
        logger=logger,
        policy_manager=policy_manager,
        model_router=model_router,
        planning_engine=planning_engine,
        conversations=repos.conversations,
        evidences=repos.evidences,
        tasks=repos.tasks,
        events=repos.events,
        configs=repos.configs,
        prompts=repos.prompts,
        focus=repos.focus,
        evolution=repos.evolution,
        execution_logs=repos.execution_logs,
    )

    objective_manager = ObjectiveManager(repos.focus)
    focus_guardian = FocusGuardian(objective_manager)
    initiative_engine = InitiativeEngine(DiscoveryAnalyzer())
    initiative_engine.observe_completed_tasks(event_bus, repos.tasks, repos.evidences)
    evolution_changes = SQLiteEvolutionChangeSetRepository(db)
    evolution_planner = ChangePlanner(repos.evolution, config_manager)
    evolution_patch_generator = PatchGenerator(
        repos.evolution,
        evolution_changes,
        prompt_registry,
        config_manager,
        repos.configs,
    )
    evolution_test_runner = TestRunner()
    evolution_rollback_manager = RollbackManager(
        repos.evolution,
        evolution_changes,
        prompt_registry,
        config_manager,
        repos.configs,
        evidences=repos.evidences,
        event_bus=event_bus,
    )
    evolution_version_manager = VersionManager(
        repos.evolution,
        evolution_changes,
        prompt_registry,
        config_manager,
        repos.configs,
        approval_manager,
        evolution_test_runner,
        evolution_rollback_manager,
        evidences=repos.evidences,
        event_bus=event_bus,
    )
    knowledge_store = SQLiteKnowledgeRepository(db)
    vault_manager = VaultManager(
        config_manager,
        knowledge_store,
        evidences=repos.evidences,
        execution_logs=repos.execution_logs,
    )
    knowledge_retriever = KnowledgeRetriever(knowledge_store, vault_manager=vault_manager)
    knowledge_context_manager = KnowledgeContextManager(
        knowledge_store, knowledge_retriever
    )
    research_mode = ResearchMode(
        knowledge_store,
        knowledge_context_manager,
        vault_manager,
        cognitive_engine=cognitive_engine,
        config_manager=config_manager,
    )

    orchestrator = CoreOrchestrator(context)
    notification_manager = NotificationManager()
    resource_manager = ResourceManager(config_manager, probe=resource_probe)
    execution_gateway.register(RegisteredAction(
        name="read_system_diagnostics", domain="diagnostics", permission=PermissionLevel.P0,
        parameter_types={},
        handler=lambda _: ActionOutcome(
            success=True, observed_result=json.dumps(resource_manager.status()["snapshot"], ensure_ascii=False),
            goal_met=True,
        ),
    ))
    cancellation_manager = CancellationManager()
    progress_reporter = ProgressReporter(
        config_manager,
        event_bus,
        notification_manager,
        logger=logger.with_context(component="progress_reporter"),
    )
    supervisor = TaskSupervisor(
        context,
        orchestrator,
        cancellation_manager,
        progress_reporter,
    )
    job_queue = JobQueue()
    background_runtime = BackgroundExecutionRuntime(
        context,
        job_queue=job_queue,
        resource_manager=resource_manager,
        cancellation_manager=cancellation_manager,
        progress_reporter=progress_reporter,
        supervisor=supervisor,
    )
    background_runtime.register_handler(
        "system_diagnostics",
        _build_system_diagnostics_handler(resource_manager),
    )

    conversational_runtime = ConversationalRuntime(
        context,
        background_runtime=background_runtime,
        notification_manager=notification_manager,
        response_handler=ResponseHandler(),
        direct_responder=direct_responder,
        focus_guardian=focus_guardian,
    )
    tracer = ExecutionTracer(
        log_dir=resolved_logs,
        logger=logger.with_context(component="tracer"),
    )
    metrics = MetricsCollector(
        tasks=repos.tasks,
        evidences=repos.evidences,
        events=repos.events,
        execution_logs=repos.execution_logs,
        knowledge_store=knowledge_store,
        resource_probe=resource_probe,
    )
    metrics.attach_event_bus(event_bus)
    evidence_auditor = EvidenceAuditor(
        tasks=repos.tasks,
        evidences=repos.evidences,
        execution_logs=repos.execution_logs,
        evolution=repos.evolution,
        knowledge_store=knowledge_store,
    )

    app = OrosApplication(
        context=context,
        db=db,
        migration_runner=migration_runner,
        orchestrator=orchestrator,
        background_runtime=background_runtime,
        conversational_runtime=conversational_runtime,
        notification_manager=notification_manager,
        inference_runtime=inference_runtime,
        local_model_provider=local_model_provider,
        cognitive_engine=cognitive_engine,
        evidence_tracker=evidence_tracker,
        initiative_engine=initiative_engine,
        execution_gateway=execution_gateway,
        personality_engine=personality_engine,
        objective_manager=objective_manager,
        focus_guardian=focus_guardian,
        prompt_registry=prompt_registry,
        approval_manager=approval_manager,
        evolution_changes=evolution_changes,
        evolution_planner=evolution_planner,
        evolution_patch_generator=evolution_patch_generator,
        evolution_version_manager=evolution_version_manager,
        evolution_rollback_manager=evolution_rollback_manager,
        knowledge_store=knowledge_store,
        vault_manager=vault_manager,
        knowledge_retriever=knowledge_retriever,
        knowledge_context_manager=knowledge_context_manager,
        research_mode=research_mode,
        tracer=tracer,
        metrics=metrics,
        evidence_auditor=evidence_auditor,
        recover_on_start=recover_on_start,
    )
    if auto_start:
        app.start()
    return app


def get_application() -> OrosApplication:
    """Return the lazy process-wide OrosApplication singleton for Django views."""
    global _APP_SINGLETON
    with _APP_LOCK:
        if _APP_SINGLETON is None:
            _APP_SINGLETON = create_application(auto_start=True)
        return _APP_SINGLETON


def reset_application() -> None:
    """Stop and clear the cached singleton (primarily for test isolation)."""
    global _APP_SINGLETON
    with _APP_LOCK:
        if _APP_SINGLETON is not None:
            _APP_SINGLETON.stop()
            if _APP_SINGLETON.local_model_provider is not None and hasattr(
                _APP_SINGLETON.local_model_provider, "close"
            ):
                _APP_SINGLETON.local_model_provider.close()
            _APP_SINGLETON = None
