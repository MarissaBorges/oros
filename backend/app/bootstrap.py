"""Dependency-injection bootstrap wiring for O.R.O.S. Foundation and Runtime."""

from __future__ import annotations

import json
import os
import threading
import time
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
from backend.knowledge_core import KnowledgeCore
from backend.personality import PersonalityEngine
from backend.contracts.evidence import Evidence, EvidenceType
from backend.contracts.policies import PermissionLevel
from backend.core.application_context import ApplicationContext
from backend.core.event_bus import EventBus
from backend.core.model_router import DefaultModelRouter
from backend.spector.agents import SpectorAgents
from backend.spector.analytics import SpectorAnalytics
from backend.spector.approvals import OutreachApprovalService
from backend.spector.security import SpectorSecurityService
from backend.spector.campaigns import CampaignManager
from backend.spector.channels import OutreachDispatcher, SimulatedChannelAdapter, WhatsAppWebBotAdapter
from backend.spector.conversations import ConversationManager
from backend.spector.handoff import HandoffService
from backend.spector.policies import OutreachPolicyGuard
from backend.spector.discovery import DiscoveryEngine, WebSearchConnector
from backend.spector.enrichment import GoogleMapsWebConnector, MapsBusinessConnector
from backend.spector.dossier import OpportunityDossierService
from backend.spector.research import ResearchEngine, WebExtractResearchConnector
from backend.spector.problem_detection import ProblemDetectionEngine
from backend.spector.qualification import QualificationEngine
from backend.spector.strategy import SalesStrategyEngine
from backend.spector.inference import SpectorInference
from backend.spector.repository import SpectorRepository
from backend.infrastructure.models.consumption import ConsumptionManager
from backend.core.orchestrator import CoreOrchestrator
from backend.core.planning_engine import BasicPlanningEngine
from backend.core.policy_manager import PolicyManager
from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.models import (
    InferenceManager,
    InferenceRuntime,
    LlamaCppModelProvider,
    LocalModelProvider,
    ModelLifecycle,
    OpenAIModelProvider,
    create_model_provider,
)
from backend.intelligence.credentials.manager import CredentialManager, MasterKeyError
from backend.intelligence.gateway.litellm_client import LiteLLMAdapter
from backend.intelligence.orchestrator.circuit_breaker import CircuitBreaker
from backend.intelligence.orchestrator.health import HealthMonitor
from backend.intelligence.orchestrator.quotas import QuotaManager
from backend.intelligence.providers.adapter import ExecutionAdapter
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.infrastructure.persistence.repositories import (
    SQLiteEvolutionChangeSetRepository,
    SQLiteKnowledgeRepository,
    create_sqlite_repositories,
)
from backend.infrastructure.persistence.repositories.event_triggers import SQLiteEventTriggerRepository
from backend.events.trigger_service import EventTriggerService
from backend.events.event_runner import EventRunner
from backend.observability import EvidenceAuditor, ExecutionTracer, MetricsCollector
from backend.observability.logging.structured_logger import StructuredLogger
from backend.security.execution_gateway import ActionOutcome, ExecutionGateway, RegisteredAction
from backend.speech import SpeechPipeline
from backend.speech.realtime import VoiceRuntimeManager
from backend.tools.web import register_web_tools
from backend.runtime.background import (
    BackgroundExecutionRuntime,
    CancellationManager,
    JobQueue,
    ProgressReporter,
    ResourceManager,
    ResourceSnapshot,
    TaskCancelledError,
    TaskExecutionContext,
    TaskSupervisor,
    default_linux_probe,
)
from backend.runtime.background.task_approval_lifecycle import (
    DesktopActionArgs,
    SentinelMaintenanceArgs,
    VaultOperationArgs,
    record_task_outcome_to_origin,
)
from backend.runtime.conversation import (
    ConversationalRuntime,
    DirectResponder,
    NotificationManager,
    ResponseHandler,
)
from backend.tools.antigravity import (
    AntigravityAdapter,
    AntigravityTaskRequest,
    register_antigravity_tools,
)
from backend.tools.terminal import (
    CommandExecutor,
    TerminalSpecialist,
    register_terminal_tools,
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


def _sleep_cancellable(exec_ctx: TaskExecutionContext, seconds: float) -> None:
    if seconds <= 0:
        return
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        exec_ctx.wait_if_paused()
        exec_ctx.check_cancelled()
        time.sleep(min(0.02, max(0.0, deadline - time.monotonic())))


def _build_knowledge_research_handler(
    research_mode: ResearchMode,
    vault_manager: VaultManager,
) -> Callable[[TaskExecutionContext], dict[str, Any]]:
    def _knowledge_research(exec_ctx: TaskExecutionContext) -> dict[str, Any]:
        args = dict(exec_ctx.task.metadata.get("handler_args") or {})
        raw_queries = [str(q).strip() for q in (args.get("queries") or ()) if str(q).strip()]
        if not raw_queries:
            raise ValueError("knowledge_research requires at least one query")

        session_id = args.get("session_id")
        if not session_id or research_mode.get_session(str(session_id)) is None:
            session = research_mode.start_session(
                str(args.get("topic") or raw_queries[0]),
                session_id=str(session_id) if session_id else None,
                objective=args.get("objective"),
            )
            session_id = session["id"]
        else:
            session_id = str(session_id)

        recovered = research_mode.resume_session(session_id)
        already_done = set(recovered.researched_queries)
        use_web = bool(args.get("use_web", True))
        max_web_results = int(args.get("max_web_results", 3))
        step_delay_seconds = float(args.get("step_delay_seconds", 0.0))

        total = len(raw_queries)
        executed_now: list[str] = []
        source_refs: list[str] = []

        for idx, query in enumerate(raw_queries, start=1):
            exec_ctx.wait_if_paused()
            exec_ctx.check_cancelled()
            if query in already_done:
                continue

            _sleep_cancellable(exec_ctx, step_delay_seconds)
            exec_ctx.wait_if_paused()
            exec_ctx.check_cancelled()

            step = research_mode.research(
                session_id,
                query,
                use_web=use_web,
                max_web_results=max_web_results,
                task_id=exec_ctx.task.id,
                persist_checkpoint=True,
            )
            executed_now.append(query)
            source_refs.extend(step.cited_sources)
            chk_seq = (
                int(step.checkpoint_created["sequence"])
                if step.checkpoint_created
                else 0
            )
            exec_ctx.report_progress(
                f"Pesquisa concluída ({idx}/{total}): {query}",
                percent=round((idx / total) * 85.0, 1),
                checkpoint={
                    "session_id": session_id,
                    "completed_queries": idx,
                    "total_queries": total,
                    "last_query": query,
                    "checkpoint_sequence": chk_seq,
                },
            )

        exec_ctx.wait_if_paused()
        exec_ctx.check_cancelled()
        synthesis = research_mode.synthesize(session_id)
        vault_edit_id: str | None = None
        save_path = args.get("save_to_vault_path")
        if save_path:
            saved_note = research_mode.save_synthesis_to_vault(
                synthesis, str(save_path), overwrite=True
            )
            vault_edit_id = saved_note.edit_id
        if args.get("update_vault_index"):
            vault_manager.update_index()

        integrity = research_mode.verify_session_integrity(session_id)
        final_state = research_mode.resume_session(session_id)
        outcome_payload = {
            "session_id": session_id,
            "executed_queries": executed_now,
            "total_researched_queries": len(final_state.researched_queries),
            "source_refs": list(dict.fromkeys([*source_refs, *synthesis.sources_used])),
            "integrity_valid": integrity.valid,
            "manifest_sha256": integrity.manifest_sha256,
            "vault_edit_id": vault_edit_id,
        }
        exec_ctx.add_evidence(
            Evidence(
                task_id=exec_ctx.task.id,
                evidence_type=EvidenceType.SYSTEM_OBSERVATION,
                source="knowledge_research",
                observed_result=json.dumps(outcome_payload, ensure_ascii=False),
                metadata={
                    "session_id": session_id,
                    "manifest_sha256": integrity.manifest_sha256,
                },
            )
        )
        return outcome_payload

    return _knowledge_research


def _build_terminal_command_handler(
    terminal_specialist: TerminalSpecialist,
    command_executor: CommandExecutor,
) -> Callable[[TaskExecutionContext], dict[str, Any]]:
    def _terminal_command(exec_ctx: TaskExecutionContext) -> dict[str, Any]:
        args = dict(exec_ctx.task.metadata.get("handler_args") or {})
        command = str(args.get("command") or "").strip()
        if not command:
            raise ValueError("terminal_command requires a non-empty command")
        cmd_args = [str(item) for item in (args.get("args") or ())]
        working_dir = args.get("working_dir")
        timeout_seconds = float(args.get("timeout_seconds", 30.0))
        max_output_bytes = int(args.get("max_output_bytes", 65536))
        approval_id = args.get("approval_id")

        exec_ctx.check_cancelled()
        exec_ctx.report_progress(
            f"Executando comando controlado: {command}",
            percent=15.0,
            checkpoint={"step": "dispatch", "command": command, "args": cmd_args},
        )
        with command_executor.bind_cancellation_token(exec_ctx.token):
            report = terminal_specialist.run(
                command,
                cmd_args,
                working_dir=working_dir,
                timeout_seconds=timeout_seconds,
                max_output_bytes=max_output_bytes,
                task_id=exec_ctx.task.id,
                approval_id=approval_id,
            )

        if report.status == "cancelled" or exec_ctx.token.is_cancelled:
            raise TaskCancelledError(report.error or f"Command '{command}' cancelled")

        summary_payload = {
            "ok": report.ok,
            "status": report.status,
            "command": report.command,
            "args": list(report.args),
            "working_dir": report.working_dir,
            "exit_code": report.exit_code,
            "stdout": report.stdout,
            "stderr": report.stderr,
            "stdout_truncated": report.stdout_truncated,
            "stderr_truncated": report.stderr_truncated,
            "duration_ms": report.duration_ms,
            "action_ref": report.action_ref,
            "evidence_id": report.evidence_id,
            "approval_id": report.approval_id,
            "diagnosis": report.diagnosis,
        }
        if not report.ok:
            raise RuntimeError(report.diagnosis)

        exec_ctx.add_evidence(
            Evidence(
                task_id=exec_ctx.task.id,
                action_ref=report.action_ref,
                evidence_type=EvidenceType.TOOL_OUTPUT,
                source="terminal_command",
                observed_result=json.dumps(summary_payload, ensure_ascii=False),
                metadata={
                    "tool_name": report.tool_name,
                    "permission": report.permission,
                    "gateway_evidence_id": report.evidence_id,
                },
            )
        )
        return summary_payload

    return _terminal_command


def _build_antigravity_task_handler(
    antigravity_adapter: AntigravityAdapter,
) -> Callable[[TaskExecutionContext], dict[str, Any]]:
    def _antigravity_task(exec_ctx: TaskExecutionContext) -> dict[str, Any]:
        args = dict(exec_ctx.task.metadata.get("handler_args") or {})
        raw_req = args.get("request")
        if not isinstance(raw_req, dict):
            raise ValueError("antigravity_task requires a structured 'request' dictionary")
        req = AntigravityTaskRequest.model_validate(raw_req)
        approval_id = args.get("approval_id")

        exec_ctx.check_cancelled()
        exec_ctx.report_progress(
            f"Executando Antigravity CLI ({req.mode})",
            percent=15.0,
            checkpoint={
                "step": "dispatch",
                "mode": req.mode,
                "project_dir": req.project_dir,
                "session_id": req.session_id,
            },
        )
        with antigravity_adapter.bind_cancellation_token(exec_ctx.token):
            report = antigravity_adapter.run_task(
                req,
                task_id=exec_ctx.task.id,
                approval_id=approval_id,
            )

        if report.status == "cancelled" or exec_ctx.token.is_cancelled:
            raise TaskCancelledError(report.error or "Antigravity task cancelled")

        summary_payload = {
            "ok": report.ok,
            "status": report.status,
            "session_id": report.session_id,
            "conversation_id": report.conversation_id,
            "project_dir": report.project_dir,
            "mode": report.mode,
            "exit_code": report.exit_code,
            "result_text": report.result_text,
            "stderr": report.stderr,
            "duration_ms": report.duration_ms,
            "log_path": report.log_path,
            "action_ref": report.action_ref,
            "evidence_id": report.evidence_id,
            "approval_id": report.approval_id,
            "requires_approval": report.requires_approval,
        }
        if not report.ok:
            exec_ctx.app_context.execution_logs.record(
                component="antigravity_task", action="execution_result", status=report.status,
                task_id=exec_ctx.task.id, correlation_id=exec_ctx.task.correlation_id,
                details={"error": report.error, "stderr": report.stderr[-4000:],
                         "exit_code": report.exit_code, "log_path": report.log_path,
                         "approval_id": report.approval_id},
            )
            raise RuntimeError(report.error or report.stderr[-1000:] or f"Antigravity CLI failed with status={report.status}")

        exec_ctx.add_evidence(
            Evidence(
                task_id=exec_ctx.task.id,
                action_ref=report.action_ref,
                evidence_type=EvidenceType.TOOL_OUTPUT,
                source="antigravity_task",
                observed_result=json.dumps(summary_payload, ensure_ascii=False),
                metadata={
                    "session_id": report.session_id,
                    "conversation_id": report.conversation_id,
                    "gateway_evidence_id": report.evidence_id,
                },
            )
        )
        return summary_payload

    return _antigravity_task


def _register_lifecycle_actions_and_handlers(
    *,
    config_manager: ConfigManager,
    execution_gateway: ExecutionGateway,
    background_runtime: BackgroundExecutionRuntime,
) -> None:
    """Register strictly typed Gateway actions and background handlers for approved operations."""
    import re
    import shutil
    from backend.desktop import find_window, focus_window, open_url
    from backend.live_terminal import can_launch_floating_terminal, run_in_floating_terminal
    from backend.sentinel import _fix_command_for_error, diagnose_pacman_errors
    from backend.vault import Vault
    from backend.warroom import start_war_room

    _vault_schema = {
        "type": "object",
        "properties": {
            "op": {"type": "string", "enum": ["write", "append", "delete"]},
            "path": {"type": "string", "minLength": 1, "maxLength": 500},
            "content": {"type": "string"},
        },
        "required": ["op", "path"],
        "additionalProperties": False,
    }
    _desktop_schema = {
        "type": "object",
        "properties": {
            "op": {"type": "string", "enum": ["open_url", "focus_window", "war_room"]},
            "url": {"type": "string"},
            "focus_window": {"type": "string"},
            "match": {"type": "string"},
            "war_room_project": {"type": "string"},
        },
        "required": ["op"],
        "additionalProperties": False,
    }
    _sentinel_schema = {
        "type": "object",
        "properties": {
            "op": {"type": "string", "enum": ["system_update", "restart_service", "paccache", "fix_update"]},
            "unit": {"type": "string"},
            "code": {"type": "string"},
        },
        "required": ["op"],
        "additionalProperties": False,
    }

    def _vault_exec(args: dict[str, Any]) -> ActionOutcome:
        spec = VaultOperationArgs.model_validate(args)
        vault_root = config_manager.get().knowledge.vault_path
        if spec.op == "delete":
            from backend.knowledge_core.api import get_vault_service

            res = get_vault_service().trash_note(spec.path)
            return ActionOutcome(success=bool(res.get("ok", True)), observed_result=json.dumps(res, ensure_ascii=False), goal_met=bool(res.get("ok", True)))
        vault = Vault(vault_root)
        res = vault.write(spec.path, spec.content, mode="append" if spec.op == "append" else "write")
        return ActionOutcome(success=True, observed_result=json.dumps(res, ensure_ascii=False), goal_met=True)

    def _desktop_exec(args: dict[str, Any]) -> ActionOutcome:
        spec = DesktopActionArgs.model_validate(args)
        if spec.op == "war_room":
            allowed = config_manager.get().permissions.allowed_project_dirs
            target = Path(spec.war_room_project).expanduser().resolve(strict=True)
            if not any(target == Path(r).expanduser().resolve() or target.is_relative_to(Path(r).expanduser().resolve()) for r in allowed):
                raise ValueError("war_room_project outside allowed_project_dirs")
            res = start_war_room(str(target))
        elif spec.op == "focus_window":
            win = find_window(spec.focus_window or spec.match)
            if not win:
                return ActionOutcome(success=False, observed_result=json.dumps({"ok": False, "error": "Janela não encontrada"}), goal_met=False)
            res = focus_window(win["address"])
        else:
            if spec.match:
                win = find_window(spec.match)
                if win:
                    focus_window(win["address"])
            res = open_url(spec.url)
        ok = bool(res.get("ok"))
        return ActionOutcome(success=ok, observed_result=json.dumps(res, ensure_ascii=False), goal_met=ok)

    def _sentinel_exec(args: dict[str, Any]) -> ActionOutcome:
        spec = SentinelMaintenanceArgs.model_validate(args)
        if spec.op == "restart_service":
            unit = spec.unit.strip()
            if not unit or not re.fullmatch(r"[A-Za-z0-9@._-]+\.service", unit) or unit.startswith("oros-"):
                raise ValueError("Invalid or protected systemd unit")
            import subprocess
            proc = subprocess.run(["systemctl", "--user", "restart", unit], capture_output=True, text=True, timeout=15)
            payload = {"ok": proc.returncode == 0, "unit": unit, "stdout": proc.stdout[-1000:], "stderr": proc.stderr[-1000:]}
            return ActionOutcome(success=proc.returncode == 0, observed_result=json.dumps(payload, ensure_ascii=False), goal_met=proc.returncode == 0)

        if not can_launch_floating_terminal():
            payload = {"ok": False, "requires_terminal": True, "error": "Sessão Hyprland indisponível para terminal flutuante."}
            return ActionOutcome(success=False, observed_result=json.dumps(payload, ensure_ascii=False), goal_met=False)

        if spec.op == "system_update":
            pacman_bin = shutil.which("pacman") or ""
            if not pacman_bin:
                raise RuntimeError("pacman não encontrado")
            cmd = ["sudo", pacman_bin, "-Syu"]
            title = "OROS · Atualização do Sistema (pacman)"
        elif spec.op == "paccache":
            paccache_bin = shutil.which("paccache") or ""
            if not paccache_bin:
                raise RuntimeError("paccache não encontrado")
            cmd = ["sudo", paccache_bin, "-rk2"]
            title = "OROS · Limpeza de Cache (paccache)"
        else:
            cmd = _fix_command_for_error(spec.code) or []
            if not cmd:
                raise ValueError(f"Unknown fix_update code: {spec.code}")
            title = f"OROS · Correção ({spec.code})"

        term_res = run_in_floating_terminal(cmd, title=title, cwd="/home/borges", timeout=900)
        ok = bool(term_res.get("ok"))
        summary = {"ok": ok, "output": str(term_res.get("output") or "")[-2000:], "error": term_res.get("error")}
        if not ok and spec.op == "system_update":
            summary["diagnosis"] = diagnose_pacman_errors(str(term_res.get("output") or ""))
        return ActionOutcome(success=ok, observed_result=json.dumps(summary, ensure_ascii=False), goal_met=ok)

    for act_name, dom, perm, schema, fn in (
        ("vault_write_note", "vault", PermissionLevel.P2, _vault_schema, _vault_exec),
        ("vault_delete_note", "files_delete", PermissionLevel.P3, _vault_schema, _vault_exec),
        ("desktop_execute", "desktop", PermissionLevel.P2, _desktop_schema, _desktop_exec),
        ("sentinel_execute", "packages", PermissionLevel.P3, _sentinel_schema, _sentinel_exec),
    ):
        if not execution_gateway.has_action(act_name):
            execution_gateway.register(
                RegisteredAction(
                    name=act_name,
                    domain=dom,
                    permission=perm,
                    parameter_types={},
                    parameter_schema=schema,
                    handler=fn,
                )
            )

    def _run_gateway_handler(action_picker, source_name: str):
        def _handler(exec_ctx: TaskExecutionContext) -> dict[str, Any]:
            raw = dict(exec_ctx.task.metadata.get("handler_args") or {})
            approval_id = raw.pop("approval_id", None)
            exec_ctx.check_cancelled()
            gw_action, gw_args = action_picker(raw)
            gw_res = execution_gateway.execute(
                gw_action,
                gw_args,
                task_id=exec_ctx.task.id,
                approval_id=approval_id,
            )
            if gw_res.status not in {"completed", "partially_completed"}:
                raise RuntimeError(gw_res.reason or f"{source_name} failed ({gw_res.status})")
            parsed = {}
            if gw_res.observed_result:
                try:
                    parsed = json.loads(gw_res.observed_result)
                except json.JSONDecodeError:
                    parsed = {"output": gw_res.observed_result}
            payload = {"ok": True, "action_ref": gw_res.action_ref, "evidence_id": gw_res.evidence_id, **parsed}
            exec_ctx.add_evidence(
                Evidence(
                    task_id=exec_ctx.task.id,
                    action_ref=gw_res.action_ref,
                    evidence_type=EvidenceType.TOOL_OUTPUT,
                    source=source_name,
                    observed_result=json.dumps(payload, ensure_ascii=False),
                )
            )
            return payload
        return _handler

    background_runtime.register_handler(
        "vault_operation",
        _run_gateway_handler(
            lambda raw: (
                "vault_delete_note" if VaultOperationArgs.model_validate(raw).op == "delete" else "vault_write_note",
                VaultOperationArgs.model_validate(raw).model_dump(),
            ),
            "vault_operation",
        ),
    )
    background_runtime.register_handler(
        "desktop_action",
        _run_gateway_handler(
            lambda raw: ("desktop_execute", DesktopActionArgs.model_validate(raw).model_dump()),
            "desktop_action",
        ),
    )
    background_runtime.register_handler(
        "sentinel_maintenance",
        _run_gateway_handler(
            lambda raw: ("sentinel_execute", SentinelMaintenanceArgs.model_validate(raw).model_dump()),
            "sentinel_maintenance",
        ),
    )


def _resolve_session_dir(resolved_db: Path, explicit: Path | str | None, default_name: str) -> Path:
    if explicit is not None:
        return Path(explicit)
    base = resolved_db.parent.parent if resolved_db.parent.name == "database" else resolved_db.parent
    return base / default_name


def create_application(
    *,
    db_path: Path | None = None,
    knowledge_core_dsn: str | None = None,
    config_override_path: Path | None = None,
    legacy_json_path: Path | None = DEFAULT_LEGACY_JSON,
    log_dir: Path | None = None,
    auto_start: bool = True,
    resource_probe: Callable[[], ResourceSnapshot] = default_linux_probe,
    recover_on_start: bool | None = None,
    direct_responder: DirectResponder | None = None,
    research_sessions_dir: Path | str | None = None,
    web_search_fn: Callable[[str, int], list[dict[str, Any]]] | None = None,
    web_extract_fn: Callable[[str, int], dict[str, Any]] | None = None,
    antigravity_binary: str | None = None,
    antigravity_sessions_dir: Path | str | None = None,
) -> OrosApplication:
    """Assemble and optionally start an isolated OrosApplication instance."""
    resolved_db = Path(db_path) if db_path is not None else DEFAULT_DB_PATH
    resolved_logs = Path(log_dir) if log_dir is not None else DEFAULT_LOG_DIR
    resolved_research_dir = _resolve_session_dir(resolved_db, research_sessions_dir, "research_session")
    resolved_agy_dir = _resolve_session_dir(resolved_db, antigravity_sessions_dir, "antigravity_sessions")

    db = SQLiteDatabase(resolved_db)
    # Use the main SQLite database for Knowledge Core by default (tables are in the same file)
    core_dsn = knowledge_core_dsn if knowledge_core_dsn is not None else os.getenv("OROS_KNOWLEDGE_DATABASE_URL", "")
    if not core_dsn:
        core_dsn = f"sqlite:///{resolved_db}"
    knowledge_core = KnowledgeCore(core_dsn)
    knowledge_core.migrate()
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
    # Orchestrator (subordinado ao router): health, circuit breaker e quotas.
    # Não altera a seleção existente se os módulos não forem configurados.
    _orchestrator_health = HealthMonitor()
    _orchestrator_breaker = CircuitBreaker()
    _orchestrator_quotas = QuotaManager(ConsumptionManager(config_manager, db))
    model_router._health_monitor = _orchestrator_health
    model_router._circuit_breaker = _orchestrator_breaker
    model_router._quota_manager = _orchestrator_quotas
    try:
        from backend.infrastructure.persistence.migrations.v019_credentials import MIGRATION_V019
        from backend.infrastructure.persistence.migrations.v021_added_providers import MIGRATION_V021
        from backend.infrastructure.persistence.migrations.v022_provider_instances import MIGRATION_V022
        with db.transaction() as conn:
            MIGRATION_V019.apply(conn)
            MIGRATION_V021.apply(conn)
            MIGRATION_V022.apply(conn)
        credential_manager = CredentialManager(db)
    except MasterKeyError:
        credential_manager = None
    litellm_provider = LiteLLMAdapter(
        timeout_seconds=config_manager.get().voice.llm.timeout_seconds,
        credentials=credential_manager,
        api_key_env=config_manager.get().voice.llm.api_key_env,
    )
    local_model_provider = create_model_provider(config_manager)
    provider_pool = {
        "openai": litellm_provider,
        "local": local_model_provider
        if isinstance(local_model_provider, LocalModelProvider)
        else LocalModelProvider(config_manager),
        "llama_cpp": local_model_provider
        if isinstance(local_model_provider, LlamaCppModelProvider)
        else LlamaCppModelProvider(config_manager),
    }
    inference_manager = InferenceManager(
        idle_seconds=config_manager.get().resources.model_idle_unload_seconds
    )
    inference_runtime = InferenceRuntime(
        local_model_provider, model_router, providers=provider_pool,
        inference_manager=inference_manager,
        consumption_manager=ConsumptionManager(config_manager, db),
    )
    execution_adapter = ExecutionAdapter()
    execution_adapter.register_for_model(litellm_provider, "default")
    inference_runtime.execution_adapter = execution_adapter
    prompt_registry = PromptRegistry(repos.prompts)
    evidence_tracker = EvidenceTracker(repos.evidences, repos.execution_logs)
    approval_manager = ApprovalManager(db)
    execution_gateway = ExecutionGateway(
        PermissionManager(policy_manager), approval_manager, evidence_tracker, repos.execution_logs,
    )
    tool_registry = ToolRegistry(policy_manager, gateway=execution_gateway)
    from backend.integrations.weather import register_weather_tool
    register_weather_tool(tool_registry, db)
    from backend.integrations.google_flows import register_gmail_send
    if credential_manager is not None:
        register_gmail_send(execution_gateway, credential_manager)
        from backend.integrations.google_flows import register_gmail_writes
        register_gmail_writes(execution_gateway, credential_manager)
        from backend.integrations.google_flows import register_workspace_tools
        register_workspace_tools(tool_registry, execution_gateway, credential_manager)
    from backend.integrations.music_mpris import register_music_controls
    register_music_controls(execution_gateway)
    def _gateway_get_current_time(_args: dict[str, Any]) -> dict[str, Any]:
        from backend.orchestrator import GetCurrentTimeTool

        res = GetCurrentTimeTool().execute()
        if not res.success:
            raise RuntimeError(res.content)
        data = json.loads(res.content)
        if isinstance(data, dict) and "now" not in data and "iso" in data:
            data["now"] = data["iso"]
        return data

    tool_registry.register(ToolDefinition(
        name="get_current_time", description="Read the current local date and time",
        parameters={"type": "object", "properties": {}, "additionalProperties": False},
        domain="diagnostics",
        permission=PermissionLevel.P0,
        specialist="diagnostics",
        handler=_gateway_get_current_time,
    ))
    register_web_tools(
        tool_registry,
        config_manager=config_manager,
        search_fn=web_search_fn,
        extract_fn=web_extract_fn,
        allow_in_strict_offline=False,
    )
    cancellation_manager = CancellationManager()
    command_executor = CommandExecutor(
        config_manager,
        cancellation_manager=cancellation_manager,
    )
    register_terminal_tools(tool_registry, command_executor)
    terminal_specialist = TerminalSpecialist(
        config_manager,
        command_executor,
        tool_registry=tool_registry,
        execution_gateway=execution_gateway,
        evidences=repos.evidences,
    )
    antigravity_adapter = AntigravityAdapter(
        config_manager,
        binary_path=antigravity_binary,
        sessions_dir=resolved_agy_dir,
        tool_registry=tool_registry,
        execution_gateway=execution_gateway,
        evidences=repos.evidences,
        cancellation_manager=cancellation_manager,
    )
    register_antigravity_tools(tool_registry, antigravity_adapter)
    speech_pipeline = SpeechPipeline(
        config_manager,
        inference_runtime=inference_runtime,
    )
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
        credentials=credential_manager,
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
        tool_registry=tool_registry,
        execution_gateway=execution_gateway,
        evidences=repos.evidences,
        research_sessions_dir=resolved_research_dir,
    )

    orchestrator = CoreOrchestrator(context)
    notification_manager = NotificationManager()
    resource_manager = ResourceManager(config_manager, probe=resource_probe)
    inference_manager.add_state_listener(resource_manager.set_inference_active)
    execution_gateway.register(RegisteredAction(
        name="read_system_diagnostics", domain="diagnostics", permission=PermissionLevel.P0,
        parameter_types={},
        handler=lambda _: ActionOutcome(
            success=True, observed_result=json.dumps(resource_manager.status()["snapshot"], ensure_ascii=False),
            goal_met=True,
        ),
    ))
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
    event_trigger_service = EventTriggerService(
        context, SQLiteEventTriggerRepository(db), background_runtime
    )
    event_runner = EventRunner(context, db, background_runtime, tool_registry=tool_registry)
    background_runtime.register_handler(
        "system_diagnostics",
        _build_system_diagnostics_handler(resource_manager),
    )
    background_runtime.register_handler(
        "knowledge_research",
        _build_knowledge_research_handler(research_mode, vault_manager),
    )
    background_runtime.register_handler(
        "terminal_command",
        _build_terminal_command_handler(terminal_specialist, command_executor),
    )
    background_runtime.register_handler(
        "antigravity_task",
        _build_antigravity_task_handler(antigravity_adapter),
    )
    _register_lifecycle_actions_and_handlers(
        config_manager=config_manager,
        execution_gateway=execution_gateway,
        background_runtime=background_runtime,
    )
    spector_inference = SpectorInference(config_manager, inference_runtime)
    spector_agents = SpectorAgents(
        config_manager, spector_inference,
        tool_registry, event_bus, repos.execution_logs,
    )
    spector_agents.register_capabilities("discovery", ["web_search"])
    spector_agents.register_capabilities("research", ["web_search", "web_extract"])
    spector_agents.attach_background(background_runtime)
    spector_repository = SpectorRepository(db)
    spector_discovery = DiscoveryEngine(
        spector_repository,
        config=config_manager,
        connectors=[
            MapsBusinessConnector(config=config_manager),
            GoogleMapsWebConnector(tool_registry),
            WebSearchConnector(tool_registry),
        ],
    )
    spector_research = ResearchEngine(spector_repository, config=config_manager,
                                      connectors=[WebExtractResearchConnector(tool_registry)])
    spector_problem_detection = ProblemDetectionEngine(spector_repository, config=config_manager)
    spector_qualification = QualificationEngine(
        spector_repository, spector_problem_detection, config=config_manager
    )
    spector_strategy = SalesStrategyEngine(
        spector_repository, spector_qualification, config=config_manager, inference=spector_inference
    )
    spector_campaigns = CampaignManager(
        spector_repository, config=config_manager, events=event_bus
    )
    spector_approvals = OutreachApprovalService(
        spector_repository,
        config=config_manager,
        approval_manager=approval_manager,
        campaigns=spector_campaigns,
    )
    spector_policies = OutreachPolicyGuard(spector_repository, config=config_manager)
    whatsapp_bot_url = os.getenv("SPECTOR_WHATSAPP_BOT_URL", "").strip()
    whatsapp_adapter: Any = SimulatedChannelAdapter("whatsapp")
    if whatsapp_bot_url:
        try:
            whatsapp_adapter = WhatsAppWebBotAdapter(whatsapp_bot_url)
        except ValueError as exc:
            logger.warning("spector.whatsapp_bot_invalid", {"error": str(exc)})
    spector_channels = OutreachDispatcher(
        spector_repository,
        spector_approvals,
        config=config_manager,
        campaigns=spector_campaigns,
        policy_guard=spector_policies,
        adapters=[whatsapp_adapter],
    )
    spector_conversations = ConversationManager(
        spector_repository,
        spector_channels,
        config=config_manager,
        campaigns=spector_campaigns,
        policy_guard=spector_policies,
        inference=spector_inference,
    )
    spector_channels.conversation_manager = spector_conversations
    spector_handoff = HandoffService(
        spector_repository,
        spector_conversations,
        spector_channels,
        config=config_manager,
        campaigns=spector_campaigns,
        events=event_bus,
    )
    spector_conversations.handoff_service = spector_handoff
    spector_analytics = SpectorAnalytics(spector_repository, config=config_manager)
    spector_security = SpectorSecurityService(
        spector_repository,
        config=config_manager,
        policies=spector_policies,
    )
    spector_dossier = OpportunityDossierService(
        spector_repository,
        spector_campaigns,
        spector_problem_detection,
        spector_qualification,
        spector_strategy,
        config=config_manager,
        approvals=spector_approvals,
    )
    research_mode.attach_background_runtime(background_runtime)
    terminal_specialist.attach_background_runtime(background_runtime)
    antigravity_adapter.attach_background_runtime(background_runtime)

    metrics = MetricsCollector(
        tasks=repos.tasks,
        evidences=repos.evidences,
        events=repos.events,
        execution_logs=repos.execution_logs,
        knowledge_store=knowledge_store,
        resource_probe=resource_probe,
    )
    metrics.attach_event_bus(event_bus)
    inference_runtime.metrics_collector = metrics
    speech_pipeline.metrics_collector = metrics
    conversational_runtime = ConversationalRuntime(
        context,
        background_runtime=background_runtime,
        notification_manager=notification_manager,
        response_handler=ResponseHandler(),
        direct_responder=direct_responder,
        focus_guardian=focus_guardian,
        metrics_collector=metrics,
        event_trigger_service=event_trigger_service,
    )
    voice_runtime = VoiceRuntimeManager(
        config_manager,
        conversational_runtime,
        inference_runtime,
        event_bus=event_bus,
        metrics_collector=metrics,
        logger=logger.with_context(component="voice_runtime"),
        whisper_engine=speech_pipeline.engine,
    )
    model_lifecycle = ModelLifecycle(
        inference_runtime,
        speech_pipeline=speech_pipeline,
        voice_runtime=voice_runtime,
        config_manager=config_manager,
        event_bus=event_bus,
        logger=logger.with_context(component="model_lifecycle"),
    )
    def _current_exec_config() -> dict[str, Any]:
        c = config_manager.get()
        return {
            "execution_mode": getattr(getattr(c, "intelligence", None), "execution_mode", None),
            "routing_strategy": getattr(getattr(c, "routing", None), "strategy", None),
            "offline_mode": getattr(c, "offline_mode", None),
            "default_profile": getattr(c, "default_profile", None),
        }

    tracer = ExecutionTracer(
        log_dir=resolved_logs,
        db=db,
        event_bus=event_bus,
        logger=logger.with_context(component="tracer"),
        execution_config=_current_exec_config(),
        config_provider=_current_exec_config,
    )
    event_trigger_service.tracer = tracer
    from backend.observability.tracing import register_active_tracer

    register_active_tracer(tracer)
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
        model_lifecycle=model_lifecycle,
        spector_agents=spector_agents,
        spector_repository=spector_repository,
        spector_discovery=spector_discovery,
        spector_research=spector_research,
        spector_problem_detection=spector_problem_detection,
        spector_qualification=spector_qualification,
        spector_strategy=spector_strategy,
        spector_campaigns=spector_campaigns,
        spector_dossier=spector_dossier,
        spector_approvals=spector_approvals,
        spector_channels=spector_channels,
        spector_conversations=spector_conversations,
        spector_handoff=spector_handoff,
        spector_policies=spector_policies,
        spector_analytics=spector_analytics,
        spector_security=spector_security,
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
        knowledge_core=knowledge_core,
        vault_manager=vault_manager,
        knowledge_retriever=knowledge_retriever,
        knowledge_context_manager=knowledge_context_manager,
        research_mode=research_mode,
        tool_registry=tool_registry,
        command_executor=command_executor,
        terminal_specialist=terminal_specialist,
        antigravity_adapter=antigravity_adapter,
        speech_pipeline=speech_pipeline,
        voice_runtime=voice_runtime,
        tracer=tracer,
        metrics=metrics,
        evidence_auditor=evidence_auditor,
        event_trigger_service=event_trigger_service,
        event_runner=event_runner,
        recover_on_start=recover_on_start,
    )
    event_runner.app = app

    def _on_task_finished(ev: Any) -> None:
        if ev.task_id:
            t = context.tasks.get(ev.task_id)
            if t is not None:
                record_task_outcome_to_origin(app, t)

    event_bus.subscribe("task.completed", _on_task_finished)
    event_bus.subscribe("task.failed", _on_task_finished)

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
    from backend.observability.tracing import register_active_tracer

    register_active_tracer(None)
    with _APP_LOCK:
        if _APP_SINGLETON is not None:
            _APP_SINGLETON.stop()
            if _APP_SINGLETON.local_model_provider is not None and hasattr(
                _APP_SINGLETON.local_model_provider, "close"
            ):
                _APP_SINGLETON.local_model_provider.close()
            _APP_SINGLETON = None
