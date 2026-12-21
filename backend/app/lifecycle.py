"""Application lifecycle management (start, stop, health check)."""

from __future__ import annotations

import threading
from enum import Enum
from typing import Any

from backend.contracts.events import Event, StandardEventType
from backend.cognition.engine import CognitiveEngine
from backend.cognition.prompt_registry import PromptRegistry
from backend.cognition.tool_use import ToolRegistry
from backend.evolution import (
    ChangePlanner,
    PatchGenerator,
    RollbackManager,
    VersionManager,
)
from backend.focus import FocusGuardian, ObjectiveManager
from backend.knowledge import (
    KnowledgeContextManager,
    KnowledgeRetriever,
    ResearchMode,
    VaultManager,
)
from backend.knowledge_core import KnowledgeCore
from backend.knowledge_core.vault_index import VaultIndex
from backend.knowledge_core.vault_monitor import VaultMonitor
from backend.personality import PersonalityEngine
from backend.autonomy.permissions import ApprovalManager
from backend.autonomy.proactivity.evidence_tracker import EvidenceTracker
from backend.autonomy.proactivity.initiative_engine import InitiativeEngine
from backend.core.application_context import ApplicationContext
from backend.core.orchestrator import CoreOrchestrator
from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.repositories.evolution_changes import (
    SQLiteEvolutionChangeSetRepository,
)
from backend.infrastructure.persistence.repositories.knowledge import (
    SQLiteKnowledgeRepository,
)
from backend.infrastructure.models.inference_runtime import InferenceRuntime
from backend.infrastructure.models.model_lifecycle import ModelLifecycle
from backend.infrastructure.models.provider import ModelProvider
from backend.observability import EvidenceAuditor, ExecutionTracer, MetricsCollector
from backend.runtime.background.task_scheduler import BackgroundExecutionRuntime
from backend.runtime.conversation.conversation_manager import ConversationalRuntime
from backend.runtime.conversation.notification_manager import NotificationManager
from backend.security.execution_gateway import ExecutionGateway
from backend.speech import SpeechPipeline
from backend.tools.antigravity import AntigravityAdapter
from backend.tools.terminal import CommandExecutor, TerminalSpecialist


class LifecycleState(str, Enum):
    CREATED = "created"
    RUNNING = "running"
    STOPPED = "stopped"


class OrosApplication:
    """Manages O.R.O.S. startup, migrations, dual-runtime wiring, and graceful shutdown."""

    def __init__(
        self,
        context: ApplicationContext,
        db: SQLiteDatabase,
        migration_runner: MigrationRunner,
        *,
        orchestrator: CoreOrchestrator,
        background_runtime: BackgroundExecutionRuntime,
        conversational_runtime: ConversationalRuntime,
        notification_manager: NotificationManager,
        inference_runtime: InferenceRuntime | None = None,
        model_lifecycle: ModelLifecycle | None = None,
        spector_agents: Any | None = None,
        spector_repository: Any | None = None,
        spector_discovery: Any | None = None,
        spector_research: Any | None = None,
        spector_problem_detection: Any | None = None,
        spector_qualification: Any | None = None,
        spector_strategy: Any | None = None,
        spector_campaigns: Any | None = None,
        spector_dossier: Any | None = None,
        spector_approvals: Any | None = None,
        spector_channels: Any | None = None,
        spector_conversations: Any | None = None,
        spector_handoff: Any | None = None,
        spector_policies: Any | None = None,
        spector_analytics: Any | None = None,
        spector_security: Any | None = None,
        local_model_provider: ModelProvider | None = None,
        cognitive_engine: CognitiveEngine | None = None,
        evidence_tracker: EvidenceTracker | None = None,
        initiative_engine: InitiativeEngine | None = None,
        execution_gateway: ExecutionGateway | None = None,
        personality_engine: PersonalityEngine | None = None,
        objective_manager: ObjectiveManager | None = None,
        focus_guardian: FocusGuardian | None = None,
        prompt_registry: PromptRegistry | None = None,
        approval_manager: ApprovalManager | None = None,
        evolution_changes: SQLiteEvolutionChangeSetRepository | None = None,
        evolution_planner: ChangePlanner | None = None,
        evolution_patch_generator: PatchGenerator | None = None,
        evolution_version_manager: VersionManager | None = None,
        evolution_rollback_manager: RollbackManager | None = None,
        knowledge_store: SQLiteKnowledgeRepository | None = None,
        knowledge_core: KnowledgeCore | None = None,
        vault_manager: VaultManager | None = None,
        knowledge_retriever: KnowledgeRetriever | None = None,
        knowledge_context_manager: KnowledgeContextManager | None = None,
        research_mode: ResearchMode | None = None,
        tool_registry: ToolRegistry | None = None,
        command_executor: CommandExecutor | None = None,
        terminal_specialist: TerminalSpecialist | None = None,
        antigravity_adapter: AntigravityAdapter | None = None,
        speech_pipeline: SpeechPipeline | None = None,
        voice_runtime: Any | None = None,
        tracer: ExecutionTracer | None = None,
        metrics: MetricsCollector | None = None,
        evidence_auditor: EvidenceAuditor | None = None,
        event_trigger_service: Any | None = None,
        event_runner: Any | None = None,
        recover_on_start: bool | None = None,
    ) -> None:
        self.context = context
        self.db = db
        self.migration_runner = migration_runner
        self.orchestrator = orchestrator
        self.background_runtime = background_runtime
        self.conversational_runtime = conversational_runtime
        self.notification_manager = notification_manager
        self.inference_runtime = inference_runtime
        self.model_lifecycle = model_lifecycle
        self.spector_agents = spector_agents
        self.spector_repository = spector_repository
        self.spector_discovery = spector_discovery
        self.spector_research = spector_research
        self.spector_problem_detection = spector_problem_detection
        self.spector_qualification = spector_qualification
        self.spector_strategy = spector_strategy
        self.spector_campaigns = spector_campaigns
        self.spector_dossier = spector_dossier
        self.spector_approvals = spector_approvals
        self.spector_channels = spector_channels
        self.spector_conversations = spector_conversations
        self.spector_handoff = spector_handoff
        self.spector_policies = spector_policies
        self.spector_analytics = spector_analytics
        self.spector_security = spector_security
        self.local_model_provider = local_model_provider
        self.cognitive_engine = cognitive_engine
        self.evidence_tracker = evidence_tracker
        self.initiative_engine = initiative_engine
        self.execution_gateway = execution_gateway
        self.personality_engine = personality_engine
        self.objective_manager = objective_manager
        self.focus_guardian = focus_guardian
        self.prompt_registry = prompt_registry
        self.approval_manager = approval_manager
        self.evolution_changes = evolution_changes
        self.evolution_planner = evolution_planner
        self.evolution_patch_generator = evolution_patch_generator
        self.evolution_version_manager = evolution_version_manager
        self.evolution_rollback_manager = evolution_rollback_manager
        self.knowledge_store = knowledge_store
        self.knowledge_core = knowledge_core
        self.vault_monitor: VaultMonitor | None = None
        self.vault_manager = vault_manager
        self.knowledge_retriever = knowledge_retriever
        self.knowledge_context_manager = knowledge_context_manager
        self.research_mode = research_mode
        self.tool_registry = tool_registry
        self.command_executor = command_executor
        self.terminal_specialist = terminal_specialist
        self.antigravity_adapter = antigravity_adapter
        self.speech_pipeline = speech_pipeline
        self.voice_runtime = voice_runtime
        self.tracer = tracer
        self.metrics = metrics
        self.evidence_auditor = evidence_auditor
        self.event_trigger_service = event_trigger_service
        self.event_runner = event_runner
        self._recover_on_start = recover_on_start
        self.state = LifecycleState.CREATED
        self._lock = threading.Lock()

    def start(self) -> "OrosApplication":
        with self._lock:
            if self.state == LifecycleState.RUNNING:
                return self
            applied = self.migration_runner.apply_pending()
            self.context.config_manager.attach_repository(self.context.configs)
            self.context.config_manager.attach_event_bus(self.context.event_bus)
            if self.context.configs.list_overrides():
                self.context.config_manager.load()
            if self.voice_runtime is not None and hasattr(self.voice_runtime, "profile_manager"):
                self.voice_runtime.profile_manager.sync_from_config()
            cfg = self.context.config_manager.get()
            should_recover = (
                cfg.execution.persistent_jobs
                if self._recover_on_start is None
                else self._recover_on_start
            )
            self.background_runtime.start(recover=should_recover)
            if self.event_runner is not None:
                self.event_runner.start()
            if self.event_trigger_service is not None:
                self.event_trigger_service.start()
            if self.knowledge_core is not None:
                try:
                    self.vault_monitor = VaultMonitor(VaultIndex(self.knowledge_core))
                    self.vault_monitor.start()
                except Exception as exc:
                    self.vault_monitor = None
                    self.context.logger.error("vault.monitor_unavailable", str(exc))
            if self.model_lifecycle is not None:
                self.model_lifecycle.start()
            if self.tracer is not None:
                self.tracer.mark_interrupted_traces()
            self.state = LifecycleState.RUNNING
            self.context.logger.info(
                "system.started",
                "O.R.O.S. application started",
                data={"applied_migrations": applied},
            )
            self.context.event_bus.publish(
                Event(
                    event_type=StandardEventType.SYSTEM_STARTED,
                    source="app.lifecycle",
                    payload={"applied_migrations": applied},
                )
            )
            return self

    def stop(self) -> "OrosApplication":
        with self._lock:
            if self.state == LifecycleState.STOPPED:
                return self
            if self.state == LifecycleState.RUNNING:
                if self.vault_monitor is not None:
                    self.vault_monitor.stop()
                    self.vault_monitor = None
                if self.voice_runtime is not None and hasattr(self.voice_runtime, "stop_session"):
                    self.voice_runtime.stop_session()
                if self.model_lifecycle is not None:
                    self.model_lifecycle.stop()
                if self.event_trigger_service is not None:
                    self.event_trigger_service.stop()
                if self.event_runner is not None:
                    self.event_runner.stop()
                self.background_runtime.stop()
                self.context.event_bus.publish(
                    Event(
                        event_type=StandardEventType.SYSTEM_STOPPED,
                        source="app.lifecycle",
                        payload={},
                    )
                )
                self.context.logger.info(
                    "system.stopped",
                    "O.R.O.S. application stopped",
                )
            self.state = LifecycleState.STOPPED
            return self

    def health_check(self) -> dict[str, Any]:
        cfg = self.context.config_manager.get()
        return {
            "state": self.state.value,
            "db_ok": self.db.ping(),
            "migrations": self.migration_runner.applied_versions(),
            "operation_mode": cfg.system.operation_mode,
            "offline_mode": cfg.system.offline_mode,
            "default_profile": cfg.routing.default_profile.value,
            "runtime": self.background_runtime.status(),
            "inference": self.model_lifecycle.status() if self.model_lifecycle is not None else None,
            "observability": {
                "spans": self.tracer.summary()["total_spans"] if self.tracer is not None else 0,
                "metrics_ready": self.metrics is not None,
            },
        }

    def __enter__(self) -> "OrosApplication":
        return self.start()

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.stop()
