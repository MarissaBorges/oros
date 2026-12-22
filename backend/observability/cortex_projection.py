"""Read-only Cortex / Living Mind operational awareness projection (Phase F2)."""

from __future__ import annotations

import re
import threading
from datetime import datetime, timedelta, timezone
from typing import Any

REGIONS = (
    "cognitive",
    "executive",
    "autonomous",
    "memory",
    "exploratory",
    "project",
    "guardian",
    "sensory",
    "neural_stem",
)

_COMPONENT_REGION_MAP = {
    "orchestrator": "cognitive",
    "cognitive_engine": "cognitive",
    "inference_runtime": "cognitive",
    "personality_engine": "cognitive",
    "prompt_registry": "cognitive",
    "initiative_engine": "cognitive",
    "planning_engine": "cognitive",
    "model_router": "cognitive",
    "cognition": "cognitive",
    "coder": "executive",
    "tool_registry": "executive",
    "execution_gateway": "executive",
    "task_supervisor": "executive",
    "antigravity": "executive",
    "command_executor": "executive",
    "terminal": "executive",
    "desktop": "executive",
    "sentinel": "executive",
    "evolution_planner": "executive",
    "evolution_patch": "executive",
    "event_runner": "autonomous",
    "event_trigger": "autonomous",
    "event_trigger_service": "autonomous",
    "scheduler": "autonomous",
    "task_scheduler": "autonomous",
    "spector": "autonomous",
    "gmail": "autonomous",
    "calendar": "autonomous",
    "knowledge": "memory",
    "knowledge_mode": "memory",
    "knowledge_core": "memory",
    "knowledge_store": "memory",
    "knowledge_retriever": "memory",
    "knowledge_context": "memory",
    "vault": "memory",
    "memory": "memory",
    "research_runtime": "exploratory",
    "research_mode": "exploratory",
    "spector_research": "exploratory",
    "web_search": "exploratory",
    "web_extract": "exploratory",
    "weather": "exploratory",
    "rss_source": "exploratory",
    "read_system_diagnostics": "exploratory",
    "tasks": "project",
    "focus": "project",
    "objective_manager": "project",
    "project_intelligence": "project",
    "get_current_time": "project",
    "guardian": "guardian",
    "permission_manager": "guardian",
    "approval_manager": "guardian",
    "focus_guardian": "guardian",
    "spector_approvals": "guardian",
    "spector_security": "guardian",
    "spector_policies": "guardian",
    "evidence_auditor": "guardian",
    "policy_manager": "guardian",
    "voice": "sensory",
    "speech_pipeline": "sensory",
    "conversational_runtime": "sensory",
    "notification_manager": "sensory",
    "music": "sensory",
    "asr": "sensory",
    "tts": "sensory",
    "wake_word": "sensory",
    "event_bus": "neural_stem",
    "background_runtime": "neural_stem",
    "tracer": "neural_stem",
    "metrics": "neural_stem",
    "db": "neural_stem",
    "lifecycle": "neural_stem",
}

_SUBSYSTEM_DEFS = (
    ("orchestrator", "cognitive", "Orquestrador central"),
    ("cognitive_engine", "cognitive", "Motor cognitivo"),
    ("inference_runtime", "cognitive", "Runtime de inferência"),
    ("personality_engine", "cognitive", "Personalidade"),
    ("prompt_registry", "cognitive", "Registro de prompts"),
    ("initiative_engine", "cognitive", "Iniciativa proativa"),
    ("execution_gateway", "executive", "Gateway de execução"),
    ("tool_registry", "executive", "Registro de ferramentas"),
    ("antigravity_adapter", "executive", "Agente Antigravity"),
    ("command_executor", "executive", "Executor de comandos"),
    ("terminal_specialist", "executive", "Especialista terminal"),
    ("evolution_planner", "executive", "Planejador de evolução"),
    ("event_runner", "autonomous", "Executor de eventos"),
    ("event_trigger_service", "autonomous", "Gatilhos de eventos"),
    ("spector_agents", "autonomous", "Agentes SPECTOR"),
    ("spector_discovery", "autonomous", "Descoberta SPECTOR"),
    ("spector_campaigns", "autonomous", "Campanhas SPECTOR"),
    ("spector_channels", "autonomous", "Canais SPECTOR"),
    ("spector_dossier", "autonomous", "Dossiê comercial"),
    ("spector_strategy", "autonomous", "Estratégia comercial"),
    ("knowledge_core", "memory", "Knowledge Core"),
    ("knowledge_store", "memory", "Repositório de conhecimento"),
    ("knowledge_retriever", "memory", "Recuperador semântico"),
    ("knowledge_context_manager", "memory", "Contexto de conhecimento"),
    ("vault_manager", "memory", "Vault Obsidian"),
    ("vault_monitor", "memory", "Monitor do Vault"),
    ("research_mode", "exploratory", "Pesquisa web"),
    ("spector_research", "exploratory", "Pesquisa SPECTOR"),
    ("objective_manager", "project", "Objetivos e metas"),
    ("approval_manager", "guardian", "Aprovações"),
    ("focus_guardian", "guardian", "Focus Guardian"),
    ("spector_approvals", "guardian", "Aprovações SPECTOR"),
    ("spector_security", "guardian", "Segurança SPECTOR"),
    ("spector_policies", "guardian", "Políticas SPECTOR"),
    ("evidence_auditor", "guardian", "Auditor de evidências"),
    ("voice_runtime", "sensory", "Runtime de voz"),
    ("speech_pipeline", "sensory", "Pipeline STT/TTS"),
    ("conversational_runtime", "sensory", "Runtime conversacional"),
    ("notification_manager", "sensory", "Notificações"),
    ("background_runtime", "neural_stem", "Runtime background"),
    ("tracer", "neural_stem", "Rastreamento"),
    ("metrics", "neural_stem", "Métricas"),
    ("db", "neural_stem", "Banco SQLite"),
)

_STRUCTURAL_LINKS = (
    ("orchestrator", "cognitive_engine", "routes"),
    ("orchestrator", "inference_runtime", "infers"),
    ("orchestrator", "execution_gateway", "executes"),
    ("orchestrator", "knowledge_retriever", "queries"),
    ("orchestrator", "research_mode", "investigates"),
    ("orchestrator", "objective_manager", "plans"),
    ("orchestrator", "approval_manager", "checks"),
    ("orchestrator", "event_runner", "triggers"),
    ("orchestrator", "voice_runtime", "speaks"),
    ("orchestrator", "personality_engine", "styles"),
    ("orchestrator", "initiative_engine", "initiates"),
    ("cognitive_engine", "prompt_registry", "uses"),
    ("knowledge_retriever", "knowledge_store", "reads"),
    ("knowledge_retriever", "knowledge_core", "indexes"),
    ("knowledge_retriever", "vault_manager", "reads"),
    ("knowledge_context_manager", "knowledge_retriever", "composes"),
    ("vault_monitor", "vault_manager", "watches"),
    ("execution_gateway", "tool_registry", "resolves"),
    ("execution_gateway", "approval_manager", "verifies"),
    ("execution_gateway", "command_executor", "runs"),
    ("execution_gateway", "antigravity_adapter", "delegates"),
    ("terminal_specialist", "command_executor", "runs"),
    ("event_runner", "event_trigger_service", "listens"),
    ("event_runner", "weather_read", "reads"),
    ("event_runner", "gmail_read", "reads"),
    ("event_runner", "calendar_read", "reads"),
    ("event_runner", "music_control", "controls"),
    ("event_runner", "spector_agents", "orchestrates"),
    ("spector_agents", "spector_discovery", "delegates"),
    ("spector_agents", "spector_research", "delegates"),
    ("spector_agents", "spector_dossier", "builds"),
    ("spector_agents", "spector_strategy", "plans"),
    ("spector_agents", "spector_campaigns", "runs"),
    ("spector_agents", "spector_channels", "dispatches"),
    ("spector_agents", "spector_approvals", "checks"),
    ("spector_security", "spector_policies", "enforces"),
    ("evidence_auditor", "execution_logs", "audits"),
    ("evidence_auditor", "knowledge_store", "verifies"),
    ("voice_runtime", "speech_pipeline", "streams"),
    ("voice_runtime", "conversational_runtime", "routes"),
    ("conversational_runtime", "notification_manager", "notifies"),
    ("objective_manager", "tasks", "tracks"),
    ("objective_manager", "focus", "aligns"),
    ("focus_guardian", "focus", "protects"),
    ("event_bus", "orchestrator", "signals"),
    ("event_bus", "execution_gateway", "signals"),
    ("event_bus", "event_runner", "signals"),
    ("event_bus", "knowledge_retriever", "signals"),
    ("event_bus", "research_mode", "signals"),
    ("event_bus", "tasks", "signals"),
    ("event_bus", "approval_manager", "signals"),
    ("event_bus", "voice_runtime", "signals"),
    ("event_bus", "spector_agents", "signals"),
    ("event_bus", "background_runtime", "signals"),
    ("event_bus", "tracer", "records"),
    ("background_runtime", "db", "persists"),
)

_STATE_MAP = {
    "available": "available",
    "ready": "available",
    "ok": "available",
    "running": "processing",
    "processing": "processing",
    "pending": "processing",
    "queued": "processing",
    "created": "processing",
    "delegating": "delegating",
    "awaiting_approval": "awaiting_intervention",
    "awaiting_intervention": "awaiting_intervention",
    "completed": "completed",
    "done": "completed",
    "failed": "failed",
    "error": "failed",
    "blocked": "failed",
    "cancelled": "cancelled",
    "canceled": "cancelled",
    "stale": "stale",
}

_SECRET_PATTERN = re.compile(
    r"(bearer\s+[A-Za-z0-9._-]+|sk-[A-Za-z0-9]{12,}|AIza[A-Za-z0-9_-]{20,}|ya29\.[A-Za-z0-9._-]+)",
    re.IGNORECASE,
)


def classify_region(component: str | None, event_type: str | None = None) -> str:
    """Deterministic classification into 9 functional regions or 'unknown' (zero LLM)."""
    comp = (component or "").strip().casefold()
    if comp in _COMPONENT_REGION_MAP:
        return _COMPONENT_REGION_MAP[comp]
    for prefix, region in _COMPONENT_REGION_MAP.items():
        if comp.startswith(prefix):
            return region
    ev = (event_type or "").strip().casefold()
    if ev.startswith("event."):
        return "autonomous"
    if ev.startswith("voice.") or ev.startswith("asr.") or ev.startswith("tts."):
        return "sensory"
    if ev.startswith("approval.") or ev.startswith("guardian."):
        return "guardian"
    return "unknown"


def normalize_operational_state(raw_state: str | None) -> str:
    return _STATE_MAP.get((raw_state or "").strip().casefold(), "unknown")


def sanitize_text(value: Any, *, max_len: int = 160) -> str:
    text = str(value or "").strip()
    text = _SECRET_PATTERN.sub("[REDACTED]", text)
    return text[:max_len]


class CortexProjectionService:
    """Read-only, bounded operational awareness projection reusing existing OROS stores."""

    def __init__(
        self,
        context: Any,
        *,
        app: Any = None,
        max_operations: int = 60,
        max_events: int = 80,
        stale_after_seconds: float = 300.0,
    ) -> None:
        self.context = context
        self.app = app
        self.max_operations = max(1, min(int(max_operations), 200))
        self.max_events = max(1, min(int(max_events), 200))
        self.stale_after_seconds = float(stale_after_seconds)
        self._lock = threading.RLock()
        self._revision = 0
        self._seen_event_ids: set[str] = set()
        self._last_event_ts: str | None = None

    def snapshot(
        self,
        *,
        user_id: str | None = None,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        ref_now = now or datetime.now(timezone.utc)
        partial_failures: list[dict[str, str]] = []
        operations: list[dict[str, Any]] = []

        # Real permanent components anchored in ApplicationContext + live OrosApplication
        components: list[dict[str, Any]] = [
            {"id": "event_bus", "region": "neural_stem", "kind": "permanent", "label": "EventBus", "state": "available"},
            {"id": "tasks", "region": "project", "kind": "permanent", "label": "Tarefas", "state": "available"},
            {"id": "focus", "region": "project", "kind": "permanent", "label": "Foco", "state": "available"},
            {"id": "execution_logs", "region": "executive", "kind": "permanent", "label": "Logs de execução", "state": "available"},
        ]
        seen_ids = {c["id"] for c in components}
        structural_relations: list[dict[str, str]] = []
        seen_edges: set[tuple[str, str]] = set()

        def _add_edge(src: str, dst: str, kind: str) -> None:
            if src in seen_ids and dst in seen_ids and src != dst and (src, dst) not in seen_edges:
                seen_edges.add((src, dst))
                structural_relations.append({"from": src, "to": dst, "kind": kind})

        if self.app is not None:
            for attr, reg, label in _SUBSYSTEM_DEFS:
                if getattr(self.app, attr, None) is not None and attr not in seen_ids:
                    seen_ids.add(attr)
                    components.append({
                        "id": attr,
                        "region": reg,
                        "kind": "subsystem",
                        "label": label,
                        "state": "available",
                    })

            # Real registered ExecutionGateway actions (what OROS can actually do today)
            gateway = getattr(self.app, "execution_gateway", None)
            actions = getattr(gateway, "_actions", None)
            if isinstance(actions, dict):
                for act_name, act_def in sorted(actions.items()):
                    if act_name in seen_ids:
                        continue
                    perm_obj = getattr(act_def, "permission", None)
                    perm_label = getattr(perm_obj, "name", str(perm_obj or "")) if perm_obj is not None else ""
                    domain = str(getattr(act_def, "domain", "") or "")
                    reg = classify_region(act_name)
                    if reg == "unknown":
                        reg = classify_region(domain) if classify_region(domain) != "unknown" else "executive"
                    seen_ids.add(act_name)
                    components.append({
                        "id": act_name,
                        "region": reg,
                        "kind": "capability",
                        "label": act_name.replace("_", " "),
                        "domain": domain,
                        "permission": perm_label,
                        "state": "available",
                    })

            for src, dst, kind in _STRUCTURAL_LINKS:
                _add_edge(src, dst, kind)

            if isinstance(actions, dict):
                for act_name, act_def in sorted(actions.items()):
                    _add_edge("execution_gateway", act_name, "executes")
                    perm_obj = getattr(act_def, "permission", None)
                    perm_name = getattr(perm_obj, "name", str(perm_obj or "")) if perm_obj is not None else ""
                    if perm_name in {"P2", "P3"}:
                        _add_edge("approval_manager", act_name, "guards")

        # Tasks as transient/active operations
        if getattr(self.context, "tasks", None) is not None:
            try:
                for task in self.context.tasks.list_all(limit=self.max_operations):
                    meta = getattr(task, "metadata", None)
                    if user_id and isinstance(meta, dict) and meta.get("user_id") and meta.get("user_id") != user_id:
                        continue
                    orig = getattr(getattr(task, "state", None), "value", "unknown")
                    norm_state = normalize_operational_state(orig)
                    updated = getattr(task, "updated_at", None)
                    if norm_state == "processing" and isinstance(updated, datetime):
                        age = (ref_now - (updated if updated.tzinfo else updated.replace(tzinfo=timezone.utc))).total_seconds()
                        if age > self.stale_after_seconds:
                            norm_state = "stale"
                    operations.append({
                        "id": task.id,
                        "kind": "task",
                        "region": classify_region(getattr(task, "origin", None)),
                        "title": sanitize_text(getattr(task, "description", "")),
                        "state": norm_state,
                        "original_state": orig,
                        "correlation_id": getattr(task, "correlation_id", None),
                        "trace_id": None,
                        "timestamp": updated.isoformat() if isinstance(updated, datetime) else ref_now.isoformat(),
                        "provenance": "oros_tasks",
                    })
            except Exception as exc:
                partial_failures.append({"source": "oros_tasks", "error": type(exc).__name__})

        # Recent execution logs (sanitized, read-only)
        if getattr(self.context, "execution_logs", None) is not None:
            try:
                for log in self.context.execution_logs.list_recent(limit=self.max_events):
                    details = log.get("details") if isinstance(log.get("details"), dict) else {}
                    if user_id and details.get("user_id") and details.get("user_id") != user_id:
                        continue
                    orig = str(log.get("status") or "unknown")
                    operations.append({
                        "id": str(log.get("id") or ""),
                        "kind": "execution_log",
                        "region": classify_region(log.get("component"), log.get("action")),
                        "title": sanitize_text(f"{log.get('component')}:{log.get('action')}"),
                        "state": normalize_operational_state(orig),
                        "original_state": orig,
                        "correlation_id": log.get("correlation_id"),
                        "trace_id": details.get("trace_id"),
                        "timestamp": str(log.get("created_at") or ref_now.isoformat()),
                        "provenance": "execution_logs",
                    })
            except Exception as exc:
                partial_failures.append({"source": "execution_logs", "error": type(exc).__name__})

        operations = operations[:self.max_operations]
        with self._lock:
            self._revision += 1
            revision = self._revision

        availability = (
            "unavailable" if partial_failures and not operations
            else "partial" if partial_failures
            else "empty" if not operations
            else "available"
        )
        return {
            "revision": revision,
            "availability": availability,
            "completeness": "partial" if partial_failures else "complete",
            "partial_failures": partial_failures,
            "regions": list(REGIONS),
            "components": components,
            "operations": operations,
            "structural_relations": structural_relations,
            "observed_flows": [],
            "counts": {
                "components": len(components),
                "subsystems": sum(1 for c in components if c.get("kind") in {"permanent", "subsystem"}),
                "capabilities": sum(1 for c in components if c.get("kind") == "capability"),
                "relations": len(structural_relations),
                "operations": len(operations),
            },
            "timestamp": ref_now.isoformat(),
            "read_only": True,
        }

    def apply_incremental_event(
        self,
        event: dict[str, Any],
        *,
        expected_revision: int | None = None,
    ) -> dict[str, Any]:
        """Normalize an EventBus event into an incremental Cortex update with gap/duplicate checks."""
        ev_id = str(event.get("id") or "")
        with self._lock:
            if expected_revision is not None and expected_revision != self._revision:
                return {"resync_required": True, "revision": self._revision, "reason": "revision_mismatch"}
            if ev_id and ev_id in self._seen_event_ids:
                return {"ignored": True, "reason": "duplicate", "revision": self._revision}
            ts = str(event.get("timestamp") or datetime.now(timezone.utc).isoformat())
            if self._last_event_ts and ts < self._last_event_ts:
                return {"ignored": True, "reason": "out_of_order", "revision": self._revision}
            if ev_id:
                self._seen_event_ids.add(ev_id)
                if len(self._seen_event_ids) > 500:
                    self._seen_event_ids.clear()
            self._last_event_ts = ts
            self._revision += 1
            revision = self._revision

        payload = event.get("payload") if isinstance(event.get("payload"), dict) else {}
        raw_state = str(payload.get("status") or payload.get("state") or "processing")
        return {
            "resync_required": False,
            "ignored": False,
            "revision": revision,
            "operation": {
                "id": ev_id or str(payload.get("execution_id") or ""),
                "kind": "event",
                "region": classify_region(event.get("source"), event.get("event_type")),
                "title": sanitize_text(event.get("event_type") or "event"),
                "state": normalize_operational_state(raw_state),
                "original_state": raw_state,
                "correlation_id": event.get("correlation_id"),
                "trace_id": payload.get("trace_id"),
                "timestamp": ts,
                "provenance": "event_bus",
            },
        }
