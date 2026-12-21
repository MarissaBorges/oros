"""OROS local JARVIS orchestrator powered by the vendored OpenJarvis runtime."""

from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import time
from contextlib import nullcontext
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from .coder import agy_status, run_antigravity_task, submit_agy_job
from .context import snapshot as context_snapshot
from .desktop import active_windows, capture_screen, find_window, focus_window, open_url
from .desktop_services import dunst_status, restart_dunst
from .guardian import Guardian
_REAL_GUARDIAN = Guardian
from .live_terminal import can_launch_floating_terminal, run_in_floating_terminal
from .memory import save_learning, search_memory
from .rag import (
    ask_huggingface,
    ask_ollama,
    get_ollama_models,
    search_sources,
    select_best_chat_model,
)
from .research import create_report, extract as research_extract, search as research_search
from .security.input_validation import EXTERNAL_DATA_RULE, isolate_external
from .sentinel import run_proactive_maintenance, snapshot as sentinel_snapshot
from .shell import is_allowed_directory, load_config, run_command, validate_command
from .vault import Vault, VaultError
from .voice import normalize_spoken_tech_text
from .warroom import start_war_room

from backend.contracts.common import make_id
from backend.contracts.models import ModelMessage, ModelProfile
from backend.contracts.events import Event, StandardEventType
from backend.contracts.policies import PermissionLevel
from backend.cognition.engine import CognitiveEngine
from backend.observability.tracing import current_trace_context, get_active_tracer, trace_scope
from backend.cognition.context_engine import ContextEngine, ContextItem
from backend.cognition.evaluator import Evaluator
from backend.cognition.tool_use import ToolDefinition, ToolObservation, ToolRegistry
from backend.contracts.tools import ToolCallRequest
from backend.tools.web.web_tools import WEB_SEARCH_PARAMETERS, _CONTEXT_SEARCH_CALLBACK
from backend.config.config_manager import ConfigManager
from backend.core.event_bus import EventBus as OrosEventBus
from backend.core.policy_manager import PolicyManager
from backend.infrastructure.models.inference_manager import InferenceManager
from backend.infrastructure.models.inference_runtime import InferenceRuntime
from backend.infrastructure.models.provider import CloudBudgetExceededError, ModelProviderError
from backend.intelligence.routing import resolve_cloud_candidates_from_config

# Tune default context window for consumer GPUs (e.g. GTX 1650 4GB VRAM)
# so qwen2.5:3b + KV cache stays 100% on GPU without CPU spillover.
os.environ.setdefault("JARVIS_NUM_CTX", os.getenv("OROS_NUM_CTX", "4096"))

# ---------------------------------------------------------------------------
# Componentes OROS do adaptador legado (legacy chat).
# OROS-LEAN-02 (Fase E): bundle único inicializado preguiçosamente por
# _ensure_oros_components() — substitui 11 globais + lock por um só objeto.
# NÃO reusamos app.cognitive_engine/app.tool_registry do bootstrap: eles não
# têm Guardian gate, as 14 ferramentas legacy nem _LegacyContextEngine
# (model_name/temperature por chamada). Ver TASKS.md LEAN-02-E.
# ---------------------------------------------------------------------------
@dataclass
class _LegacyComponents:
    event_bus: OrosEventBus
    inference_runtime: InferenceRuntime
    tool_registry: ToolRegistry
    context_engine: ContextEngine
    cognitive_engine: CognitiveEngine


_components: _LegacyComponents | None = None

# Contexto da chamada atual (lido pelos wrappers de ferramenta para eventos
# e callbacks por chamada). Preenchido no início de run_orchestrator() e
# esvaziado ao final.
_current_call_ctx: ContextVar[dict[str, Any] | None] = ContextVar(
    "oros_orchestrator_call_ctx", default=None
)
_components_lock = threading.Lock()

_GUARDED_TOOLS = {"run_shell", "code_with_antigravity", "vault_write_note", "open_or_focus"}


@dataclass(slots=True)
class ToolResult:
    tool_name: str
    content: str
    success: bool = True
    usage: dict[str, Any] = field(default_factory=dict)
    cost_usd: float = 0.0
    latency_seconds: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)


# Compatibilidade (Fase E): nomes legados de módulo continuam existindo,
# mas o estado vive SÓ no bundle. _ensure sincroniza os aliases uma vez;
# testes que fazem monkeypatch de _cognitive_engine precisam do atributo.
_event_bus: Any = None
_inference_runtime: Any = None
_tool_registry: Any = None
_context_engine: Any = None
_cognitive_engine: Any = None


def _publish_adapter_event(event_type: StandardEventType, payload: dict[str, Any],
                           sse_type: str | None = None) -> None:
    if _components is not None:
        _components.event_bus.publish(Event(event_type=event_type, source="legacy_chat_adapter",
                                            payload=payload, persistent=False))
    ctx = _current_call_ctx.get()
    if ctx is not None and sse_type and ctx.get("on_event") is not None:
        try:
            ctx["on_event"]({"type": sse_type, **payload})
        except Exception:
            pass


class _LegacyInferenceRuntime(InferenceRuntime):
    def infer(self, request):
        ctx = _current_call_ctx.get()
        turn = 1
        if ctx is not None:
            ctx["turns"] = ctx.get("turns", 0) + 1
            turn = ctx["turns"]
        _publish_adapter_event(StandardEventType.COGNITION_TURN_STARTED,
                               {"turn": turn}, "step")
        try:
            response, decision = super().infer(request)
        except Exception:
            _publish_adapter_event(StandardEventType.COGNITION_TURN_ENDED,
                                   {"turn": turn, "ok": False}, "step")
            raise
        _publish_adapter_event(StandardEventType.COGNITION_TURN_ENDED,
                               {"turn": turn, "ok": True}, "step")
        return response, decision


class _LegacyContextEngine(ContextEngine):
    def build_request(self, message, *, profile=ModelProfile.GENERAL,
                      history=(), context=(), metadata=None, system_instructions=None):
        request = super().build_request(message, profile=profile, history=history,
                                        context=context, metadata=metadata,
                                        system_instructions=system_instructions)
        ctx = _current_call_ctx.get()
        if ctx is None:
            return request
        meta = dict(request.metadata)
        if ctx.get("preferred_runtime"):
            meta["preferred_runtime"] = ctx["preferred_runtime"]
        if ctx.get("api_provider"):
            meta["api_provider"] = ctx["api_provider"]
        return request.model_copy(update={
            "model_name": ctx.get("model_name"),
            "temperature": ctx.get("temperature", 0.2),
            "max_tokens": ctx.get("max_tokens"),
            "metadata": meta,
        })


def _build_guarded_handler_spec(name: str, args: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Map a guarded legacy tool call to a registered schema-validated BackgroundRuntime handler."""
    if name == "run_shell":
        from backend.security.command_policy import split_command_tokens

        tokens = split_command_tokens(str(args.get("command") or ""))
        head = tokens[0] if tokens else ""
        bare = head.rsplit("/", 1)[-1] if "/" in head else head
        return "terminal_command", {
            "command": bare,
            "args": tokens[1:],
            "working_dir": str(args.get("working_dir") or "/home/borges/dev"),
            "timeout_seconds": 60.0,
            "max_output_bytes": 65536,
        }
    if name == "code_with_antigravity":
        return "antigravity_task", {
            "request": {
                "prompt": str(args.get("prompt") or "").strip(),
                "project_dir": str(args.get("project_path") or "/home/borges/dev/oros").strip(),
                "mode": str(args.get("mode") or "accept-edits").strip() or "accept-edits",
                "sandbox": True,
                "timeout_seconds": 300,
            }
        }
    if name == "vault_write_note":
        path = str(args.get("path") or "").strip()
        if path and not path.endswith((".md", ".txt", ".markdown")):
            path = f"{path}.md"
        mode = str(args.get("mode") or "write").strip() or "write"
        return "vault_operation", {
            "op": "append" if mode == "append" else "write",
            "path": path,
            "content": str(args.get("content") or ""),
        }
    if name == "open_or_focus":
        if args.get("war_room_project"):
            return "desktop_action", {"op": "war_room", "war_room_project": str(args["war_room_project"])}
        if args.get("focus_window"):
            return "desktop_action", {"op": "focus_window", "focus_window": str(args["focus_window"])}
        return "desktop_action", {"op": "open_url", "url": str(args.get("url") or "")}
    return name, dict(args)


class _LegacyToolRegistry(ToolRegistry):
    """Apply the unified Guardian + Task lifecycle gate before the OROS execution gateway."""

    def execute(self, call, *, allowed_names, task_id=None, approval_id=None, specialist=None):
        try:
            request = ToolCallRequest.from_provider_call(call)
        except (TypeError, ValueError):
            return super().execute(call, allowed_names=allowed_names, task_id=task_id,
                                   approval_id=approval_id, specialist=specialist)
        name = request.tool_name
        resolved_task = (task_id or "").strip() or make_id("tooltask")
        _publish_adapter_event(StandardEventType.COGNITION_TOOL_STARTED,
                               {"tool": name, "label": f"Executando {name}"}, "tool_start")
        gw_approval_id = approval_id
        if name in _GUARDED_TOOLS and name in allowed_names:
            args = dict(request.arguments)
            action = f"{name} {args.get('command') or args.get('prompt') or args.get('path') or args.get('url') or ''}".strip()
            resource = str(args.get('working_dir') or args.get('project_path') or args.get('path') or args.get('url') or '')
            ctx = _current_call_ctx.get()
            if Guardian is _REAL_GUARDIAN:
                from backend.runtime.background.task_approval_lifecycle import request_task_approval

                h_name, h_args = _build_guarded_handler_spec(name, args)
                auth = request_task_approval(
                    action=action,
                    resource=resource,
                    handler_name=h_name,
                    handler_args=h_args,
                    origin=str((ctx or {}).get("origin") or "chat"),
                    title=action,
                    conversation_id=(ctx or {}).get("conversation_id"),
                    session_id=(ctx or {}).get("session_id"),
                )
            else:
                auth = Guardian().authorize(action, resource)

            if auth.get('blocked'):
                _publish_adapter_event(StandardEventType.COGNITION_TOOL_ENDED,
                                       {"tool": name, "ok": False}, "tool_done")
                tracer = get_active_tracer()
                if tracer is not None:
                    with tracer.span(
                        "guardian.blocked",
                        component="security.guardian",
                        approval_id=auth.get("id"),
                        attributes={"tool": name, "action": action, "reason": auth.get("reason")},
                    ) as g_sp:
                        g_sp["status"] = "error"
                return ToolObservation(name, False, error=auth.get('reason') or 'Blocked by Guardian policy',
                                       status='blocked')
            if not auth['allowed']:
                if ctx is not None:
                    ctx['pending_approvals'].append(auth)
                    ctx['steps'].append({'label': 'Guardian Gate', 'detail': f"Ação de risco nível {auth['risk_level']} aguarda aprovação ({str(auth.get('id') or '')[:8]})."})
                    callback = ctx.get('on_event')
                    if callback is not None:
                        try:
                            callback({'type': 'approval_required', 'approval': auth, 'tool': name})
                        except Exception:
                            pass
                tracer = get_active_tracer()
                if tracer is not None:
                    with tracer.span(
                        "guardian.approval_requested",
                        component="security.guardian",
                        task_id=auth.get("task_id"),
                        approval_id=auth.get("id"),
                        attributes={
                            "tool": name,
                            "action": action,
                            "risk_level": auth.get("risk_level"),
                            "reason": auth.get("reason"),
                        },
                    ) as g_sp:
                        g_sp["status"] = "awaiting_approval"
                _publish_adapter_event(StandardEventType.COGNITION_TOOL_ENDED,
                                       {"tool": name, "ok": False}, "tool_done")
                return ToolObservation(name, False, error='Guardian approval required',
                                       status='awaiting_approval', approval_id=auth['id'])

            # Guardian approved P0/trusted-rule: bind a single-use ExecutionGateway token
            # so super().execute never creates a second orphan ApprovalManager record.
            if gw_approval_id is None and self._gateway is not None:
                with self._lock:
                    defn = self._definitions.get(name)
                if defn is not None:
                    eff_level = self._gateway.permissions.classify(defn.domain, defn.permission)
                    pol = self._policy.resolve_policy(defn.domain)
                    if eff_level > pol.max_auto_permission or eff_level in pol.require_approval_levels:
                        actor = "operator_rule" if auth.get("matched_rule_id") else "guardian_p0"
                        gw_approval_id = self._gateway.approvals.request(
                            name, defn.domain, eff_level, dict(request.arguments), resolved_task
                        )
                        self._gateway.approvals.approve(gw_approval_id, approved_by=actor)

        ctx_now = _current_call_ctx.get()
        cb_token = None
        if name == "web_search":
            cb = (ctx_now or {}).get("research_search_callback")
            if cb is not None:
                cb_token = _CONTEXT_SEARCH_CALLBACK.set(cb)
        try:
            observation = super().execute(call, allowed_names=allowed_names, task_id=resolved_task,
                                          approval_id=gw_approval_id, specialist=specialist)
        finally:
            if cb_token is not None:
                _CONTEXT_SEARCH_CALLBACK.reset(cb_token)
        if observation.status == 'awaiting_approval':
            ctx = _current_call_ctx.get()
            if ctx is not None:
                auth = {'id': observation.approval_id, 'status': 'pending', 'allowed': False,
                        'tool': name, 'source': 'execution_gateway'}
                ctx['pending_approvals'].append(auth)
                callback = ctx.get('on_event')
                if callback is not None:
                    try:
                        callback({'type': 'approval_required', 'approval': auth, 'tool': name})
                    except Exception:
                        pass
        _publish_adapter_event(StandardEventType.COGNITION_TOOL_ENDED,
                               {"tool": name, "ok": bool(observation.allowed and observation.status == 'completed')},
                               "tool_done")
        return observation


def _ensure_oros_components() -> None:
    """Inicializa (uma única vez) o bundle legado reutilizando EventBus e PolicyManager oficiais."""
    global _components, _event_bus, _inference_runtime
    global _tool_registry, _context_engine, _cognitive_engine
    if _components is not None:
        return
    with _components_lock:
        if _components is not None:
            return
        from backend.app.bootstrap import get_application
        app = get_application()
        ctx = app.context
        event_bus = ctx.event_bus
        policy_manager = ctx.policy_manager
        local_provider = app.local_model_provider
        providers = dict(app.inference_runtime.providers)
        if local_provider is not None and "local" not in providers:
            providers["local"] = local_provider
        inference_runtime = _LegacyInferenceRuntime(
            local_provider,
            ctx.model_router,
            providers=providers,
            inference_manager=app.inference_runtime.inference_manager,
            consumption_manager=app.inference_runtime.consumption_manager,
            metrics_collector=app.metrics,
        )
        gateway = app.execution_gateway
        tool_registry = _LegacyToolRegistry(policy_manager, gateway=gateway)
        _register_legacy_tools(tool_registry)
        prompt_root = Path(__file__).resolve().parent / "prompts"
        context_engine = _LegacyContextEngine(
            lambda name: (prompt_root / f"{name}.md").read_text(encoding="utf-8"),
        )
        cognitive_engine = CognitiveEngine(
            inference_runtime, context_engine, tool_registry, Evaluator(),
        )
        _components = _LegacyComponents(
            event_bus=event_bus,
            inference_runtime=inference_runtime,
            tool_registry=tool_registry,
            context_engine=context_engine,
            cognitive_engine=cognitive_engine,
        )
        # Aliases legados de leitura (estado canônico = _components).
        _event_bus = event_bus
        _inference_runtime = inference_runtime
        _tool_registry = tool_registry
        _context_engine = context_engine
        _cognitive_engine = cognitive_engine


# Domínio e nível de permissão por categoria das ferramentas legacy.
_CATEGORY_TO_DOMAIN = {
    "system": "system",
    "workspace": "workspace",
    "vault": "vault",
    "shell": "shell",
    "desktop": "desktop",
    "research": "research",
    "coding": "coding",
    "memory": "memory",
    "display": "display",
}

_CATEGORY_TO_PERMISSION = {
    "system": PermissionLevel.P0,
    "workspace": PermissionLevel.P0,
    "vault": PermissionLevel.P2,
    "shell": PermissionLevel.P3,
    "desktop": PermissionLevel.P1,
    "research": PermissionLevel.P1,
    "coding": PermissionLevel.P3,
    "memory": PermissionLevel.P1,
    "display": PermissionLevel.P1,
}


def _legacy_tool_factories(
    ctx: dict[str, Any] | None,
) -> dict[str, Callable[[], _OrosTool]]:
    """Factories por nome; `ctx` é o contexto da chamada atual (ou None/defaults).

    Única fonte de instanciação das 14 ferramentas legacy. `build_oros_tools`
    e `_register_legacy_tools` derivam daqui — sem instâncias temporárias e
    sem mapa paralelo de factories.
    """
    ctx = ctx or {}
    return {
        "get_current_time": GetCurrentTimeTool,
        "list_projects": ListProjectsTool,
        "vault_read_or_search": VaultReadOrSearchTool,
        "vault_write_note": VaultWriteTool,
        "desktop_context": DesktopContextTool,
        "system_health": lambda: SystemHealthTool(on_event=ctx.get("on_event")),
        "run_shell": lambda: RunShellTool(on_event=ctx.get("on_event")),
        "web_search": lambda: WebSearchTool(
            search_callback=ctx.get("research_search_callback")
        ),
        "open_or_focus": OpenOrFocusTool,
        "code_with_antigravity": lambda: AntigravityCoderTool(
            on_event=ctx.get("on_event")
        ),
        "memory_search": MemorySearchTool,
        "save_learning": SaveLearningTool,
        "present_on_screen": lambda: PresentOnScreenTool(
            on_event=ctx.get("on_event")
        ),
        "research_documents": lambda: ResearchDocumentsTool(
            retrieve_callback=(
                ctx.get("research_retrieve_callback") or (lambda _query: [])
            )
        ),
    }


_TOOL_PERMISSIONS = {
    "vault_read_or_search": PermissionLevel.P0,
    "vault_write_note": PermissionLevel.P2,
}


def _register_legacy_tools(registry: ToolRegistry) -> None:
    """Registra as 14 ferramentas legacy no ToolRegistry do OROS.

    Specs vêm das classes via factories com ctx vazio; o handler instancia
    sob demanda lendo `_current_call_ctx` (on_event/callbacks da chamada).
    """
    for name, factory in _legacy_tool_factories(None).items():
        spec = factory().spec
        registry.register(
            ToolDefinition(
                name=spec.name,
                description=spec.description,
                parameters=spec.parameters,
                domain=_CATEGORY_TO_DOMAIN.get(spec.category, "general"),
                permission=_TOOL_PERMISSIONS.get(
                    spec.name,
                    _CATEGORY_TO_PERMISSION.get(spec.category, PermissionLevel.P0),
                ),
                handler=_make_tool_handler(name),
                specialist=spec.category,
            )
        )


def _make_tool_handler(
    tool_name: str,
) -> Callable[[dict[str, Any]], Any]:
    """Handler do ToolRegistry: instancia sob demanda com o ctx da chamada.

    O nome vem do spec registrado; a cada execução, a factory é recriada a
    partir de `_current_call_ctx` para receber on_event/callbacks corretos.
    Não modifica o CognitiveEngine.
    """

    def handler(args: dict[str, Any]) -> Any:
        ctx = _current_call_ctx.get() or {}
        try:
            result = _legacy_tool_factories(ctx)[tool_name]().execute(**args)
            ok = bool(getattr(result, "success", True))
            content = getattr(result, "content", str(result))
            if not ok:
                raise RuntimeError(content)
            return content
        except Exception as exc:
            raise RuntimeError(f"Tool execution error: {exc}") from exc

    return handler


def _history_to_model_messages(
    history: list[dict[str, Any]] | None,
) -> list[ModelMessage]:
    """Converte o histórico do formato legacy (lista de dict) para ModelMessage."""
    msgs: list[ModelMessage] = []
    if not history:
        return msgs
    for item in history[-6:]:
        role_raw = str(item.get("role", "user")).lower()
        content = str(item.get("content", "")).strip()
        if not content or len(content) < 2:
            continue
        folded = content.casefold()
        if "que oras são essas" in folded or folded in {"um, um, um...", "olá-los."}:
            continue
        if role_raw == "assistant":
            msgs.append(ModelMessage(role="assistant", content=content))
        elif role_raw == "user":
            msgs.append(ModelMessage(role="user", content=content))
    return msgs


_PROJECTS_CACHE_LOCK = threading.Lock()
_PROJECTS_CACHE: dict[str, Any] = {"timestamp": 0.0, "projects": []}
_PROJECTS_CACHE_TTL = 25.0


def _fast_git_branch(project_dir: Path) -> str:
    """Read current git branch directly from .git/HEAD without spawning git."""
    git_entry = project_dir / ".git"
    if not git_entry.exists():
        return ""
    try:
        head_file = git_entry / "HEAD" if git_entry.is_dir() else None
        if head_file is None and git_entry.is_file():
            pointer = git_entry.read_text(encoding="utf-8", errors="ignore").strip()
            if pointer.startswith("gitdir:"):
                git_dir = Path(pointer.split(":", 1)[1].strip())
                if not git_dir.is_absolute():
                    git_dir = (project_dir / git_dir).resolve()
                head_file = git_dir / "HEAD"
        if head_file and head_file.is_file():
            content = head_file.read_text(encoding="utf-8", errors="ignore").strip()
            if content.startswith("ref: refs/heads/"):
                return content[len("ref: refs/heads/"):]
            return content[:8]
    except OSError:
        return ""
    return ""


def _project_task_progress(project_dir: Path) -> dict[str, Any]:
    """Read checkbox progress from the project's task tracker, when present."""
    candidates = (
        project_dir / "tasks.md",
        project_dir / "TASKS.md",
        project_dir / ".session-manager" / "TASKS.md",
    )
    task_file = next((candidate for candidate in candidates if candidate.is_file()), None)
    if task_file is None:
        return {"progress": None, "milestones": [], "tasks_file": ""}

    try:
        content = task_file.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {"progress": None, "milestones": [], "tasks_file": str(task_file)}

    items = re.findall(r"^\s*[-*]\s+\[([ xX])\]\s+(.+?)\s*$", content, flags=re.MULTILINE)
    if not items:
        return {"progress": None, "milestones": [], "tasks_file": str(task_file)}

    completed = sum(1 for checked, _label in items if checked.lower() == "x")
    return {
        "progress": round(completed * 100 / len(items)),
        "milestones": [{"label": label, "done": checked.lower() == "x"} for checked, label in items[:8]],
        "tasks_file": str(task_file),
    }


def _project_git_status(project_dir: Path, is_git: bool) -> dict[str, Any]:
    if not is_git:
        return {"dirty": False, "git_status_label": "Workspace local · sem Git"}

    try:
        result = subprocess.run(
            ["git", "-C", str(project_dir), "status", "--short"],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return {"dirty": False, "git_status_label": "Git indisponível"}

    if result.returncode != 0:
        return {"dirty": False, "git_status_label": "Git indisponível"}
    changes = len([line for line in result.stdout.splitlines() if line.strip()])
    return {
        "dirty": changes > 0,
        "git_status_label": f"{changes} alterações locais" if changes else "Git limpo",
    }


def scan_projects(force: bool = False) -> list[dict[str, Any]]:
    """Fast, cached scan of projects in configured allowed project dirs."""
    now = time.monotonic()
    if not force:
        with _PROJECTS_CACHE_LOCK:
            if now - _PROJECTS_CACHE["timestamp"] < _PROJECTS_CACHE_TTL:
                return list(_PROJECTS_CACHE["projects"])

    config = load_config()
    roots = [Path(p).expanduser() for p in config.get("allowed_project_dirs", ["/home/borges/dev"])]
    indicators = {
        "Python": ("pyproject.toml", "requirements.txt", "manage.py"),
        "JavaScript": ("package.json",),
        "Django": ("manage.py",),
        "Rust": ("Cargo.toml",),
        "Go": ("go.mod",),
    }

    projects: list[dict[str, Any]] = []
    seen: set[str] = set()
    for dev_root in roots:
        if not dev_root.is_dir():
            continue
        entries = []
        for path in dev_root.iterdir():
            if not path.is_dir() or path.name.startswith("."):
                continue
            try:
                mtime = path.stat().st_mtime
            except OSError:
                continue
            entries.append((mtime, path))
        entries.sort(key=lambda item: item[0], reverse=True)
        for mtime, path in entries:
            key = str(path.resolve())
            if key in seen:
                continue
            seen.add(key)
            is_git = (path / ".git").exists()
            matches = [name for name, files in indicators.items() if any((path / f).exists() for f in files)]
            task_progress = _project_task_progress(path)
            git_status = _project_git_status(path, is_git)
            projects.append({
                "name": path.name,
                "path": str(path),
                "git": is_git,
                "branch": _fast_git_branch(path) if is_git else "",
                **git_status,
                **task_progress,
                "language": matches[0] if matches else "",
                "modified": mtime,
            })

    projects = projects[:60]
    with _PROJECTS_CACHE_LOCK:
        _PROJECTS_CACHE["timestamp"] = now
        _PROJECTS_CACHE["projects"] = projects
    return list(projects)


def _dump(payload: Any, limit: int = 3500) -> str:
    text = json.dumps(payload, ensure_ascii=False)
    if len(text) > limit:
        return text[: limit - 20] + "... [truncado]"
    return text


# ---------------------------------------------------------------------------
# OROS ferramentas (contrato próprio — substitui BaseTool/ToolSpec do OpenJarvis)
# ---------------------------------------------------------------------------


@dataclass
class ToolSpec:
    """Especificação própria de uma ferramenta OROS.

    Substitui ``openjarvis.tools._stubs.ToolSpec`` apenas nos campos usados
    pelo caminho legado: name, description, parameters, category e
    timeout_seconds. Não é um registry nem gerenciador de ferramentas.
    """

    name: str
    description: str
    parameters: dict[str, Any]
    category: str = ""


class _OrosTool:
    """Base mínima própria do OROS para ferramentas do caminho legado.

    Substitui ``openjarvis.tools._stubs.BaseTool`` no que é realmente usado:
    ``spec`` e ``execute()`` definidas por cada subclasse. Não é um registry,
    gerenciador ou framework de ferramentas.
    """


class GetCurrentTimeTool(_OrosTool):
    tool_id = "get_current_time"

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="get_current_time",
            description="Retorna a data, hora atual e dia da semana no computador local.",
            parameters={"type": "object", "properties": {}, "required": []},
            category="system",
        )

    def execute(self, **params: Any) -> ToolResult:
        now = datetime.now()
        days = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]
        return ToolResult(
            tool_name=self.tool_id,
            content=_dump({
                "date": now.strftime("%d/%m/%Y"),
                "time": now.strftime("%H:%M:%S"),
                "weekday": days[now.weekday()],
                "iso": now.isoformat(timespec="seconds"),
            }),
            success=True,
        )


class ListProjectsTool(_OrosTool):
    tool_id = "list_projects"

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="list_projects",
            description="Lista os projetos de código em /home/borges/dev com linguagem, caminho e branch Git.",
            parameters={
                "type": "object",
                "properties": {
                    "limit": {"type": "integer", "description": "Máximo de projetos para retornar (padrão 15)."},
                },
                "required": [],
            },
            category="workspace",
        )

    def execute(self, **params: Any) -> ToolResult:
        limit = max(1, min(int(params.get("limit", 15) or 15), 40))
        projects = scan_projects()[:limit]
        return ToolResult(
            tool_name=self.tool_id,
            content=_dump({"total": len(projects), "projects": projects}),
            success=True,
        )


class VaultReadOrSearchTool(_OrosTool):
    tool_id = "vault_read_or_search"

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="vault_read_or_search",
            description="Lista, busca ou lê notas no Obsidian Vault pessoal da usuária (/home/borges/minha-mente).",
            parameters={
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": ["list", "search", "read"],
                        "description": "Ação desejada: list, search ou read.",
                    },
                    "query": {"type": "string", "description": "Termo de busca (quando action=search)."},
                    "path": {"type": "string", "description": "Caminho relativo da nota .md (quando action=read)."},
                },
                "required": ["action"],
            },
            category="vault",
        )

    def execute(self, **params: Any) -> ToolResult:
        action = str(params.get("action", "list")).strip().lower()
        try:
            vault = Vault(load_config()["vault"])
            if action == "read":
                path = str(params.get("path", "")).strip()
                if not path:
                    return ToolResult(tool_name=self.tool_id, content="Informe 'path' para ler a nota.", success=False)
                return ToolResult(tool_name=self.tool_id, content=_dump(vault.read(path)), success=True)
            if action == "search":
                query = str(params.get("query", "")).strip()
                if not query:
                    return ToolResult(tool_name=self.tool_id, content="Informe 'query' para buscar no vault.", success=False)
                return ToolResult(tool_name=self.tool_id, content=_dump(vault.search(query, limit=12)), success=True)
            notes = vault.list_notes()[:25]
            return ToolResult(tool_name=self.tool_id, content=_dump({"total": len(notes), "notes": notes}), success=True)
        except (VaultError, OSError) as exc:
            return ToolResult(tool_name=self.tool_id, content=f"Erro no vault: {exc}", success=False)


class VaultWriteTool(_OrosTool):
    tool_id = "vault_write_note"

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="vault_write_note",
            description="Cria, sobrescreve ou acrescenta texto em uma nota Markdown do Obsidian Vault.",
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Caminho relativo da nota, ex: 00 Entrada/Ideia.md"},
                    "content": {"type": "string", "description": "Conteúdo Markdown da nota."},
                    "mode": {"type": "string", "enum": ["write", "append"], "description": "write ou append (padrão write)."},
                },
                "required": ["path", "content"],
            },
            category="vault",
        )

    def execute(self, **params: Any) -> ToolResult:
        path = str(params.get("path", "")).strip()
        content = str(params.get("content", ""))
        mode = str(params.get("mode", "write")).strip() or "write"
        if not path.endswith((".md", ".txt", ".markdown")):
            path = f"{path}.md"
        try:
            vault = Vault(load_config()["vault"])
            return ToolResult(tool_name=self.tool_id, content=_dump(vault.write(path, content, mode=mode)), success=True)
        except (VaultError, OSError) as exc:
            return ToolResult(tool_name=self.tool_id, content=f"Erro ao gravar nota: {exc}", success=False)


class DesktopContextTool(_OrosTool):
    tool_id = "desktop_context"

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="desktop_context",
            description="Inspeciona o desktop Arch/Hyprland: janela ativa, janelas abertas, clipboard, projeto inferido e captura de tela.",
            parameters={
                "type": "object",
                "properties": {
                    "capture": {"type": "boolean", "description": "Se true, também tira um screenshot da tela atual."},
                },
                "required": [],
            },
            category="desktop",
        )

    def execute(self, **params: Any) -> ToolResult:
        snap = context_snapshot()
        if params.get("capture"):
            shot = capture_screen(load_config().get("capture_dir", "/tmp/oros-captures"))
            shot.pop("base64", None)
            snap["screenshot"] = shot
        return ToolResult(tool_name=self.tool_id, content=_dump(snap), success=True)


class SystemHealthTool(_OrosTool):
    tool_id = "system_health"

    def __init__(self, on_event: Callable[[dict[str, Any]], None] | None = None) -> None:
        self._on_event = on_event

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="system_health",
            description="Verifica a saúde do Arch Linux e executa atualizações/manutenções visíveis no terminal flutuante quando necessário.",
            parameters={"type": "object", "properties": {}, "required": []},
            category="system",
        )

    def execute(self, **params: Any) -> ToolResult:
        snap = sentinel_snapshot()
        # V-03: diagnostics are automatic; privileged writes inside
        # run_proactive_maintenance only run with a consumed approval.
        # The model may pass approval_id/approvals only after the operator
        # approved the pending record returned in a previous turn.
        approvals = params.get("approvals") if isinstance(params.get("approvals"), dict) else None
        maint = run_proactive_maintenance(
            snap,
            on_event=self._on_event,
            approval_id=str(params.get("approval_id") or ""),
            approvals=approvals,
        )
        return ToolResult(
            tool_name=self.tool_id,
            content=_dump({"snapshot": maint.get("snapshot_after") or snap, "maintenance": maint}),
            success=True,
        )


class RunShellTool(_OrosTool):
    tool_id = "run_shell"

    def __init__(self, on_event: Callable[[dict[str, Any]], None] | None = None) -> None:
        self._on_event = on_event

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="run_shell",
            description=(
                "Executa um comando de terminal seguro dentro de /home/borges/dev ou /home/borges/minha-mente, "
                "abrindo em terminal flutuante visível em sessão gráfica para que o usuário acompanhe e digite senhas se preciso."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "Comando shell para executar."},
                    "working_dir": {"type": "string", "description": "Diretório de trabalho (padrão /home/borges/dev)."},
                    "visible": {
                        "type": "boolean",
                        "description": "Quando true (padrão), abre janela flutuante visível para execução interativa.",
                    },
                },
                "required": ["command"],
            },
            category="shell",
        )

    def execute(self, **params: Any) -> ToolResult:
        command = str(params.get("command", "")).strip()
        working_dir = str(params.get("working_dir", "/home/borges/dev")).strip() or "/home/borges/dev"
        visible = bool(params.get("visible", False))
        if not command:
            return ToolResult(tool_name=self.tool_id, content=_dump({"ok": False, "error": "Comando vazio."}), success=False)

        blocked = validate_command(command, working_dir=working_dir)
        if blocked:
            return ToolResult(tool_name=self.tool_id, content=_dump({"ok": False, "error": blocked}), success=False)
        config = load_config()
        if not is_allowed_directory(
            working_dir,
            config.get("allowed_shell_dirs") or ["/home/borges/dev", "/home/borges/minha-mente"],
        ):
            return ToolResult(
                tool_name=self.tool_id,
                content=_dump({"ok": False, "error": "Working directory is outside the OROS allowlist"}),
                success=False,
            )

        # AUD-03 + OROS-TASK-LIFECYCLE-01: never execute raw `bash -lc` strings.
        # Validate and resolve argv explicitly via CommandExecutor; only P0 read
        # commands may open the floating terminal directly.
        if visible and can_launch_floating_terminal():
            from backend.security.command_policy import split_command_tokens
            from backend.shell import _shell_config_manager
            from backend.tools.terminal.command_executor import (
                CommandExecutor,
                CommandRequest,
                CommandValidationError,
            )

            outcome = Guardian().classify_detailed(f"run {command}", working_dir)
            if outcome.decision == "blocked":
                return ToolResult(
                    tool_name=self.tool_id,
                    content=_dump({"ok": False, "error": outcome.reason}),
                    success=False,
                )
            if outcome.permission != PermissionLevel.P0 or outcome.decision != "allowed_default":
                return ToolResult(
                    tool_name=self.tool_id,
                    content=_dump({
                        "ok": False,
                        "error": "Comando com escrita ou execução exige aprovação Guardian e execução via run_command (sem terminal flutuante).",
                        "requires_approval": True,
                    }),
                    success=False,
                )
            tokens = split_command_tokens(command)
            bare = tokens[0].rsplit("/", 1)[-1] if tokens and "/" in tokens[0] else (tokens[0] if tokens else "")
            try:
                ce = CommandExecutor(_shell_config_manager())
                req = CommandRequest(command=bare, args=tokens[1:], working_dir=working_dir)
                classification = ce.classify_and_validate(req)
                if classification.permission != PermissionLevel.P0:
                    return ToolResult(
                        tool_name=self.tool_id,
                        content=_dump({
                            "ok": False,
                            "error": "Comando exige aprovação Guardian e execução via run_command (sem terminal flutuante).",
                            "requires_approval": True,
                        }),
                        success=False,
                    )
                resolved_bin = ce._resolve_binary(classification.executable)
            except (ValueError, CommandValidationError) as exc:
                return ToolResult(tool_name=self.tool_id, content=_dump({"ok": False, "error": str(exc)}), success=False)
            result = run_in_floating_terminal(
                [resolved_bin, *req.args],
                title="OROS · Terminal",
                cwd=str(classification.resolved_working_dir),
                timeout=300,
                on_event=self._on_event,
                prompt_context="executar o comando no terminal",
            )
            return ToolResult(tool_name=self.tool_id, content=_dump(result), success=bool(result.get("ok")))

        if re.search(r"\bsudo\b", command) and "sudo -n" not in command:
            return ToolResult(
                tool_name=self.tool_id,
                content=_dump({
                    "ok": False,
                    "visible_terminal": False,
                    "error": "Comandos com sudo exigem terminal flutuante Hyprland ativo para digitação visível da senha.",
                }),
                success=False,
            )

        result = run_command(command, working_dir, timeout=60)
        return ToolResult(tool_name=self.tool_id, content=_dump(result), success=bool(result.get("ok")))


class WebSearchTool(_OrosTool):
    tool_id = "web_search"

    def __init__(self, search_callback: Callable[[str], dict[str, Any]] | None = None):
        self.search_callback = search_callback

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="web_search",
            description="Pesquisa em fontes externas pelo OROS Research Runtime e devolve documentos com referências.",
            parameters=WEB_SEARCH_PARAMETERS,
            category="research",
        )

    def execute(self, **params: Any) -> ToolResult:
        query = str(params.get("query", "")).strip()
        if not query:
            return ToolResult(tool_name=self.tool_id, content="Consulta de pesquisa vazia.", success=False)
        try:
            if self.search_callback is not None:
                data = self.search_callback(query)
                records = [isolate_external(f"web_search_{i}",
                    f"Título: {s.get('title', '')}\nURL: {s.get('url', '')}\nTrecho: {s.get('snippet', '')}",
                    max_chars=900) for i, s in enumerate(data.get("sources", [])[:8], 1)]
                safe = {k: v for k, v in data.items() if k != "sources"}
                safe["sources"] = records
                return ToolResult(tool_name=self.tool_id, content=_dump(safe),
                                  success=data.get("semantics") in {"success", "partial", "empty"})
            results = research_search(query, max_results=5)
            extracted = []
            for item in results[:2]:
                try:
                    page = research_extract(item["url"], max_chars=2500)
                    if page.get("ok"):
                        extracted.append({"title": page["title"], "url": page["url"], "text": page["text"][:1500]})
                except Exception:
                    continue
            report = None
            if params.get("save_to_vault"):
                report = create_report(query, results, Vault(load_config()["vault"]).root)
            return ToolResult(
                tool_name=self.tool_id,
                content=_dump({"query": query, "results": results, "extracted": extracted, "report": report}),
                success=True,
            )
        except Exception as exc:
            return ToolResult(tool_name=self.tool_id, content=f"Erro na pesquisa web: {exc}", success=False)


class ResearchDocumentsTool(_OrosTool):
    tool_id = "research_documents"

    def __init__(self, retrieve_callback: Callable[[str], list[dict]]):
        self.retrieve_callback = retrieve_callback

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="research_documents",
            description="Consulta novamente os documentos das pesquisas associadas a esta conversa. Retorna trechos e URLs para citar.",
            parameters={"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
            category="research",
        )

    def execute(self, **params: Any) -> ToolResult:
        query = str(params.get("query", "")).strip()
        if not query:
            return ToolResult(tool_name=self.tool_id, content="Consulta vazia.", success=False)
        try:
            found = self.retrieve_callback(query)
            records = [isolate_external(f"research_doc_{i}",
                f"Título: {s.get('title', '')}\nURL: {s.get('url', '')}\nTrecho: {s.get('excerpt', '')}",
                max_chars=1400) for i, s in enumerate(found[:8], 1)]
            return ToolResult(tool_name=self.tool_id,
                              content=_dump({"query": query, "documents": records}), success=True)
        except Exception as exc:
            return ToolResult(tool_name=self.tool_id, content=f"Falha ao consultar documentos: {exc}", success=False)


class OpenOrFocusTool(_OrosTool):
    tool_id = "open_or_focus"

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="open_or_focus",
            description="Abre uma URL no navegador, foca uma janela no Hyprland ou inicia o War Room para um projeto.",
            parameters={
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "URL HTTP(S) ou obsidian:// para abrir."},
                    "focus_window": {"type": "string", "description": "Nome/título da janela para focar no Hyprland."},
                    "war_room_project": {"type": "string", "description": "Caminho do projeto para abrir em modo War Room."},
                },
                "required": [],
            },
            category="desktop",
        )

    def execute(self, **params: Any) -> ToolResult:
        if params.get("war_room_project"):
            res = start_war_room(str(params["war_room_project"]))
            return ToolResult(tool_name=self.tool_id, content=_dump(res), success=bool(res.get("ok")))
        if params.get("focus_window"):
            win = find_window(str(params["focus_window"]))
            if not win:
                return ToolResult(tool_name=self.tool_id, content="Janela não encontrada.", success=False)
            res = focus_window(win["address"])
            return ToolResult(tool_name=self.tool_id, content=_dump({"window": win, "focus": res}), success=bool(res.get("ok")))
        if params.get("url"):
            res = open_url(str(params["url"]))
            return ToolResult(tool_name=self.tool_id, content=_dump(res), success=bool(res.get("ok")))
        return ToolResult(tool_name=self.tool_id, content="Informe url, focus_window ou war_room_project.", success=False)


class AntigravityCoderTool(_OrosTool):
    tool_id = "code_with_antigravity"

    def __init__(self, on_event: Callable[[dict[str, Any]], None] | None = None) -> None:
        self._on_event = on_event

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="code_with_antigravity",
            description=(
                "Delega tarefas de programação, criação de código, refatoração, correção de bugs ou análise profunda "
                "de repositório para o Antigravity CLI (agy) em terminal flutuante visível."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "prompt": {"type": "string", "description": "Instrução clara do que codar, corrigir ou analisar."},
                    "project_path": {
                        "type": "string",
                        "description": "Caminho completo do projeto em /home/borges/dev (padrão /home/borges/dev/oros).",
                    },
                    "mode": {
                        "type": "string",
                        "enum": ["accept-edits", "plan", "auto"],
                        "description": "Modo de execução do agy (padrão accept-edits).",
                    },
                    "background": {
                        "type": "boolean",
                        "description": "Se true, inicia em segundo plano e retorna o ID da tarefa.",
                    },
                },
                "required": ["prompt"],
            },
            category="coding",
        )

    def execute(self, **params: Any) -> ToolResult:
        prompt = str(params.get("prompt", "")).strip()
        project_path = str(params.get("project_path", "/home/borges/dev/oros")).strip() or "/home/borges/dev/oros"
        mode = str(params.get("mode", "accept-edits")).strip() or "accept-edits"
        if params.get("background"):
            res = submit_agy_job(prompt, project_path, mode=mode, visible=True, on_event=self._on_event)
            return ToolResult(tool_name=self.tool_id, content=_dump(res), success=bool(res.get("ok")))
        res = run_antigravity_task(prompt, project_path, mode=mode, timeout=240, visible=True, on_event=self._on_event)
        return ToolResult(tool_name=self.tool_id, content=_dump(res), success=bool(res.get("ok")))


class MemorySearchTool(_OrosTool):
    tool_id = "memory_search"

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="memory_search",
            description="Busca conhecimentos aprendidos e documentados anteriormente na memória local SQLite FTS5 do OROS.",
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Termos de busca na memória aprendida."},
                    "limit": {"type": "integer", "description": "Máximo de resultados (padrão 5)."},
                },
                "required": ["query"],
            },
            category="memory",
        )

    def execute(self, **params: Any) -> ToolResult:
        query = str(params.get("query", "")).strip()
        if not query:
            return ToolResult(tool_name=self.tool_id, content="Consulta de memória vazia.", success=False)
        results = search_memory(query, limit=int(params.get("limit", 5) or 5))
        return ToolResult(
            tool_name=self.tool_id,
            content=_dump({"found": len(results), "results": results}),
            success=True,
        )


class SaveLearningTool(_OrosTool):
    tool_id = "save_learning"

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="save_learning",
            description="Salva um novo aprendizado ou solução resumida em Markdown e indexa instantaneamente na memória local do OROS.",
            parameters={
                "type": "object",
                "properties": {
                    "topic": {"type": "string", "description": "Título curto do conhecimento aprendido."},
                    "content": {"type": "string", "description": "Resumo objetivo (Problema, Solução e Comando/Código)."},
                    "tags": {"type": "string", "description": "Tags separadas por vírgula (opcional)."},
                },
                "required": ["topic", "content"],
            },
            category="memory",
        )

    def execute(self, **params: Any) -> ToolResult:
        res = save_learning(
            topic=str(params.get("topic", "")),
            content=str(params.get("content", "")),
            tags=str(params.get("tags", "")),
        )
        return ToolResult(tool_name=self.tool_id, content=_dump(res), success=bool(res.get("ok")))


class PresentOnScreenTool(_OrosTool):
    tool_id = "present_on_screen"

    def __init__(self, on_event: Callable[[dict[str, Any]], None] | None = None):
        self.on_event = on_event

    @property
    def spec(self) -> ToolSpec:
        slide = {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["card", "article", "news", "image", "quote"]},
                "title": {"type": "string"}, "subtitle": {"type": "string"},
                "body": {"type": "string", "description": "Markdown curto."},
                "image_url": {"type": "string"}, "source": {"type": "string"}, "url": {"type": "string"},
            },
        }
        return ToolSpec(
            name="present_on_screen",
            description=(
                "Exibe uma apresentação (cards estilo story) sobre a tela de imersão. Os slides avançam sozinhos "
                "pelo tempo de leitura e fecham ao final. Use para notícias, artigos, resumos e cards formatados. "
                "Com action=close fecha o que estiver na tela."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["show", "close"]},
                    "layout": {"type": "string", "enum": ["story", "side_by_side"]},
                    "slides": {"type": "array", "items": slide},
                },
                "required": [],
            },
            category="display",
        )

    def execute(self, **params: Any) -> ToolResult:
        from backend.display import publish_presentation, sanitize_presentation

        pres = sanitize_presentation(params)
        if pres is None:
            return ToolResult(tool_name=self.tool_id, content="Apresentação inválida: informe slides com título ou corpo.", success=False)
        delivered = publish_presentation(pres)
        if self.on_event is not None:
            try:
                self.on_event({"type": "display", **pres})
            except Exception:
                pass
        n = len(pres.get("slides", []))
        return ToolResult(
            tool_name=self.tool_id,
            content=_dump({"displayed": delivered, "published": delivered, "render_confirmed": False, "slides": n}),
            success=bool(delivered),
        )


def build_oros_tools(on_event: Callable[[dict[str, Any]], None] | None = None,
                     research_search_callback: Callable[[str], dict[str, Any]] | None = None) -> list[_OrosTool]:
    """13 ferramentas públicas via factories únicas (Fase C).

    `research_documents` é registrada à parte (14ª) e só entra no turno
    quando há documentos de pesquisa anexados — por isso fica fora daqui.
    """
    ctx: dict[str, Any] = {"on_event": on_event,
                           "research_search_callback": research_search_callback}
    factories = _legacy_tool_factories(ctx)
    return [factories[name]()
            for name in factories if name != "research_documents"]


def _normalize_user_question(question: str) -> str:
    """Fix obvious voice-STT phonetic typos before routing and inference."""
    import re

    text = (question or "").strip()
    if not text:
        return ""
    fixes = (
        (r"\bque\s+oras\b", "que horas"),
        (r"\bquais\s+oras\b", "quais horas"),
        (r"\bque\s+ora\s+[eé]\b", "que horas são"),
        (r"\bol[aá][\s\-]+los\b", "Olá, OROS"),
        (r"\bcintinel\b", "Sentinel"),
    )
    for pat, repl in fixes:
        text = re.sub(pat, repl, text, flags=re.IGNORECASE)
    return normalize_spoken_tech_text(text)


def _dunst_request(question: str) -> str | None:
    folded = question.casefold()
    if not re.search(r"\b(?:dunst|dust|danço)\b", folded):
        return None
    if re.search(r"\b(?:reinici\w*|ren[ée]cie|inici\w*|reativ\w*)\b", folded):
        return "restart"
    if re.search(r"\b(?:status|est[aá]|funcion\w*|rodando|verifi\w*|chec\w*|por\s*que|porque)\b", folded):
        return "status"
    return None


def _requests_service_action(question: str) -> bool:
    return bool(re.search(
        r"^\s*(?:(?:eu\s+)?quero\s+que\s+(?:voc[eê]|vc)\s+|"
        r"(?:voc[eê]\s+)?(?:pode|consegue)\s+|por\s+favor[, ]*)?"
        r"(?:reinici\w*|ren[ée]cie|inici\w*|reativ\w*|pare|parar|desligu\w*)\b",
        question.casefold(),
    ))


def _enforce_service_action_evidence(
    question: str, answer: str, tools_used: list[dict[str, Any]],
) -> str:
    if not _requests_service_action(question):
        return answer
    if any(tool.get("ok") and tool.get("name") in {"run_shell", "proactive_maintenance"}
           for tool in tools_used):
        return answer
    failures = [tool for tool in tools_used if tool.get("name") == "run_shell" and not tool.get("ok")]
    reason = (failures[0].get("error") or "a execução falhou") if failures else "nenhuma ferramenta de execução foi acionada"
    reason = " ".join(str(reason).split())[:240]
    return f"Não executei a ação solicitada: {reason}."


# Critérios únicos de seleção/grounding (Fase D): ferramenta -> keywords e
# ferramentas necessárias. `select_tools_for_query` e `_gather_live_grounding`
# derivam daqui — sem listas de keywords repetidas por função.
_TOOL_KEYWORDS: dict[str, tuple[str, ...]] = {
    "get_current_time": ("hora", "horas", "oras", "data", "dia ", "hoje", "agora", "semana", "relógio", "que dia"),
    "list_projects": ("projeto", "projetos", "repo", "repositório", "branch", "git", "/dev", "desenvolvendo"),
    "vault_read_or_search": ("vault", "obsidian", "nota", "notas", "diário", "minha-mente", "lembrete"),
    "vault_write_note": ("anote", "anotar", "salve uma nota", "crie uma nota"),
    "desktop_context": ("tela", "janela", "janelas", "desktop", "hyprland", "clipboard", "área de transferência", "screenshot", "captura", "aberto", "aberta"),
    "system_health": ("saúde", "saude", "disco", "sistema", "arch", "serviço", "pacote", "atualiza", "sentinel", "alerta", "alertas", "briefing", "resumo operacional", "prioritária", "cpu", "manutenção"),
    "run_shell": ("terminal", "comando", "execute", "rode", "rodar", "pytest", "teste", "testes", "shell", "bash", "ls ", "status"),
    "web_search": ("pesquis", "busque na web", "internet", "google", "duckduckgo", "notícia", "notícias", "preço", "clima", "tempo em", "como configurar", "como instalar", "o que é"),
    "open_or_focus": ("abra ", "abrir ", "focar", "foque", "navegador", "browser", "site", "url", "http", "war room", "modo foco"),
    "code_with_antigravity": ("codar", "code", "código", "programa", "script", "bug", "corrij", "refator", "implement", "antigravity", "agy", "feature", "arquivo", "crie um", "criar um", "edite", "alterar"),
    "memory_search": ("pesquis", "busque na web", "internet", "google", "duckduckgo", "notícia", "notícias", "preço", "clima", "tempo em", "como configurar", "como instalar", "o que é", "lembra", "lembre", "memória", "aprenda", "aprendizado", "salva isso", "documente", "guarda isso", "não esqueça"),
    "save_learning": ("pesquis", "busque na web", "internet", "google", "duckduckgo", "notícia", "notícias", "preço", "clima", "tempo em", "como configurar", "como instalar", "o que é", "lembra", "lembre", "memória", "aprenda", "aprendizado", "salva isso", "documente", "guarda isso", "não esqueça"),
    "present_on_screen": ("mostre", "exiba", "exibir", "apresent", "na tela", "slides", "cards", "card ", "story"),
}

# Ferramentas que acompanham a principal quando suas keywords disparam.
_TOOL_COMPANIONS: dict[str, tuple[str, ...]] = {
    "list_projects": ("run_shell",),
    "vault_read_or_search": ("vault_write_note",),
    "vault_write_note": ("vault_read_or_search",),
    "desktop_context": ("open_or_focus",),
    "open_or_focus": ("desktop_context",),
    "run_shell": ("list_projects",),
    "web_search": ("memory_search", "save_learning"),
    "present_on_screen": ("web_search",),
    "code_with_antigravity": ("list_projects", "run_shell"),
    "memory_search": ("save_learning",),
}

_FALLBACK_ALL_KEYWORDS = ("ferramenta", "tool", "verifique", "cheque", "consulte", "olhe", "veja")


def _matches_any(folded: str, keywords: tuple[str, ...]) -> bool:
    return any(kw in folded for kw in keywords)


def select_tools_for_query(question: str, all_tools: list[_OrosTool]) -> list[_OrosTool]:
    """Select only relevant tools for the query to cut local 3B/4B prompt eval latency by 3-5x."""
    folded = _normalize_user_question(question).casefold()
    by_name = {tool.spec.name: tool for tool in all_tools}
    selected: list[str] = []
    for name, keywords in _TOOL_KEYWORDS.items():
        if _matches_any(folded, keywords):
            if name in by_name and name not in selected:
                selected.append(name)
            for companion in _TOOL_COMPANIONS.get(name, ()):
                if companion in by_name and companion not in selected:
                    selected.append(companion)

    if not selected and _matches_any(folded, _FALLBACK_ALL_KEYWORDS):
        return all_tools

    return [by_name[name] for name in selected]


def polish_oros_answer(text: str) -> str:
    """Remove awkward comma/semicolon pause immediately before 'Senhor'."""
    cleaned = re.sub(r"[,;]\s+(senhor\b)", r" \1", text or "", flags=re.IGNORECASE)
    return cleaned.strip()


def _gather_live_grounding(
    question: str,
    on_event: Callable[[dict[str, Any]], None] | None = None,
) -> tuple[str, list[dict[str, Any]]]:
    """Collect fast, read-only local telemetry & learned memory before inference.

    Read-only (Fase D): nenhuma escrita/terminal aqui. A manutenção ativa
    continua em `SystemHealthTool` -> `run_proactive_maintenance` (V-03).

    Small local models (3B-4B) become dramatically more intelligent and never
    claim 'no access' when live read-only context is grounded upfront in <40ms.
    """
    folded = _normalize_user_question(question).casefold()
    blocks: list[str] = []
    auto_tools: list[dict[str, Any]] = []

    # 1. Always consult fast SQLite FTS5 learned memory (<2ms)
    try:
        learned = search_memory(question, limit=2)
        if learned:
            mem_lines = [
                f"- {item['topic']} ({item.get('tags', '')}): {item['content'][:320]}"
                for item in learned
            ]
            blocks.append("<memoria_aprendida>\n" + "\n".join(mem_lines) + "\n</memoria_aprendida>")
            auto_tools.append({
                "name": "memory_retrieval",
                "ok": True,
                "hits": [{"slug": item.get("slug"), "topic": item.get("topic")} for item in learned],
            })
    except Exception:
        pass

    live_facts: list[str] = []

    if _matches_any(folded, _TOOL_KEYWORDS["get_current_time"]):
        from backend.observability.tracing import get_active_tracer
        _tr = get_active_tracer()
        _cm = _tr.span("tool.get_current_time", component="orchestrator.grounding", attributes={"fast_path": True}) if _tr is not None else nullcontext(None)
        with _cm as _sp:
            clock_result = GetCurrentTimeTool().execute()
            if isinstance(_sp, dict):
                _sp["attributes"]["output_summary"] = str(clock_result.content)[:120]
        live_facts.append(f"Data e hora locais: {clock_result.content}")
        auto_tools.append({"name": "get_current_time", "ok": True})

    # 2. System health grounding — SOMENTE LEITURA (Fase D).
    # A manutenção ativa (pacman/serviços/paccache/temp) NÃO roda aqui:
    # ela vive em SystemHealthTool.execute -> run_proactive_maintenance
    # com approval_id consumido (V-03), acionada pelo modelo via ferramenta.
    if _matches_any(folded, _TOOL_KEYWORDS["system_health"]):
        try:
            snap = sentinel_snapshot()
            disk = snap.get("disk", {})
            updates = snap.get("packages", {}).get("updates", [])
            warnings = snap.get("warnings", [])
            pending = Guardian().pending()
            live_facts.append(
                f"Arch Sentinel: disco raiz em {disk.get('percent', '?')} usado "
                f"(disponível: {disk.get('available', disk.get('available_bytes', '?'))}); "
                f"atualizações pendentes agora: {len(updates)}; "
                f"alertas ativos: {warnings if warnings else 'nenhum'}; "
                f"aprovações pendentes no Guardian: {len(pending)}."
            )
            auto_tools.append({"name": "system_health", "ok": True})
        except Exception:
            pass

    # 3. Projects grounding (cached <1ms)
    if _matches_any(folded, _TOOL_KEYWORDS["list_projects"]):
        try:
            projs = scan_projects()[:12]
            if projs:
                summary = ", ".join(
                    f"{p['name']} ({p.get('language') or 'local'}{', branch ' + p['branch'] if p.get('branch') else ''})"
                    for p in projs
                )
                live_facts.append(f"Projetos em /home/borges/dev ({len(projs)} principais): {summary}.")
                auto_tools.append({"name": "list_projects", "ok": True})
        except Exception:
            pass

    # 4. Desktop / Hyprland windows grounding
    if _matches_any(folded, _TOOL_KEYWORDS["desktop_context"]):
        try:
            from backend.observability.tracing import get_active_tracer
            _tr = get_active_tracer()
            _cm = _tr.span("tool.desktop_context", component="orchestrator.grounding", attributes={"fast_path": True}) if _tr is not None else nullcontext(None)
            with _cm as _sp:
                wins = active_windows()
                if isinstance(_sp, dict):
                    _sp["attributes"]["windows_count"] = len(wins or [])
            if wins:
                win_summary = "; ".join(
                    f"{w.get('class', '?')}: {(w.get('title') or '')[:48]} (ws {w.get('workspace', '?')})"
                    for w in wins[:8]
                )
                live_facts.append(f"Janelas Hyprland abertas ({len(wins)}): {win_summary}.")
                auto_tools.append({"name": "desktop_context", "ok": True})
        except Exception:
            pass

    if live_facts:
        blocks.append("<dados_reais_ao_vivo>\n" + "\n".join(f"- {f}" for f in live_facts) + "\n</dados_reais_ao_vivo>")

    return "\n\n".join(blocks), auto_tools


_WARMUP_LOCK = threading.Lock()
_WARMUP_DONE = False


_WARMUP_STATE: dict[str, Any] = {"status": "idle", "model": None, "error": None}


def get_warmup_state() -> dict[str, Any]:
    with _WARMUP_LOCK:
        return dict(_WARMUP_STATE)


def warmup_llm_async() -> bool:
    """Mantém o modelo local selecionado aquecido na VRAM (best-effort, sem custo extra por turno).

    Fase F: reutiliza `ask_ollama` (mesmo caminho HTTP/keep_alive do fallback)
    em vez de um POST httpx próprio. O flag só é marcado após sucesso —
    se o Ollama estiver fora na subida, a próxima chamada tenta de novo.
    """
    global _WARMUP_DONE
    with _WARMUP_LOCK:
        if _WARMUP_DONE:
            return False
        _WARMUP_STATE.update({"status": "warming", "error": None})

    def _ping() -> None:
        global _WARMUP_DONE
        # ask_ollama já seleciona o modelo (select_best_chat_model), tenta
        # candidatos em caso de 404 e fixa keep_alive=10m — mesmo efeito de
        # aquecimento, sem duplicar endpoint/num_ctx/timeout aqui.
        answer, error, model_name = ask_ollama("oi")
        with _WARMUP_LOCK:
            if answer:
                _WARMUP_DONE = True
                _WARMUP_STATE.update({"status": "ready", "model": model_name, "error": None})
            else:
                _WARMUP_STATE.update({"status": "failed", "model": model_name, "error": error or "warmup_failed"})

    threading.Thread(target=_ping, name="oros-llm-warmup", daemon=True).start()
    return True


def _build_system_prompt(
    voice_mode: bool,
    rag_sources: list[dict],
    *,
    live_grounding: str = "",
    active_tools: list[_OrosTool] | None = None,
    research_sources: list[dict] | None = None,
    research_semantics: str = "",
) -> str:
    now = datetime.now()
    days = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]
    agy_ok = agy_status().get("available", False)
    vault_path = load_config().get("vault", "/home/borges/minha-mente")

    prompt = (
        "<persona>\n"
        "Você é OROS, uma inteligência artificial pessoal perspicaz, precisa e prestativa. Seu humor é seco e levemente sarcástico quando a conversa é informal.\n"
        "Chame o usuário de 'Senhor' apenas ocasionalmente, quando soar natural; nunca repita o tratamento em respostas consecutivas. Evite bordões e promessas genéricas como 'vou verificar isso agora'.\n"
        "</persona>\n\n"
        "<contexto>\n"
        f"Data e hora exatas agora: {days[now.weekday()]}, {now.strftime('%d/%m/%Y')} às {now.strftime('%H:%M')} (horário de Brasília).\n"
        f"Sistema: Arch Linux + Hyprland | Vault: {vault_path} | Projetos: /home/borges/dev | Antigravity CLI (agy): {'ativo' if agy_ok else 'indisponível'}.\n"
        "</contexto>\n\n"
        "<regras_criticas>\n"
        "1. Compreenda a intenção real do usuário mesmo com erros de digitação ou transcrição de voz (ex: 'que oras são' significa 'que horas são'). Uma saudação simples pede apenas uma saudação breve. NUNCA invente uma tarefa nem ecoe a pergunta.\n"
        "2. Use SEMPRE os fatos reais de <contexto>, <dados_reais_ao_vivo>, <memoria_aprendida> e das ferramentas. NUNCA diga 'não tenho acesso' quando os dados ou ferramentas estiverem disponíveis.\n"
        "3. Seja proativo e transparente: atualizações do sistema (`pacman`) e sessões do Antigravity CLI NUNCA rodam escondidas nem com sudo sem senha — sempre abrem em terminal flutuante visível para o usuário acompanhar e digitar a senha quando solicitada. O grounding inicial é somente leitura; para executar manutenção, acione `system_health` (os itens retornados como resolvidos/pendentes são o resultado real dessa ferramenta). Se houver [PENDENTE] ou diagnóstico de erro, explique claramente a causa sem fingir conclusão.\n"
        "4. Para criar, editar ou corrigir código, acione `code_with_antigravity` (que abre o Antigravity CLI visivelmente em terminal flutuante). Para ler/gravar notas, use as ferramentas do Vault. Nunca altere argumentos de ferramentas por humor.\n"
        "5. Nunca escreva placeholders como [hora] ou [data]. Responda em Português do Brasil claro, direto e natural (1 a 3 frases curtas em perguntas simples). Use ironia leve e contextual em conversas informais; em erros, segurança, saúde e assuntos sérios, seja objetivo e respeitoso. Sem 'kkk', 'haha' ou excesso de emojis.\n"
        "6. Não afirme que uma pesquisa foi salva no Vault sem confirmação de uma ferramenta de gravação.\n"
        "</regras_criticas>\n\n"
        "<regras_de_conhecimento>\n"
        "Se não souber um fato técnico ou recente que não esteja no contexto, nunca invente: consulte `memory_search`, depois `web_search`, e salve o resumo objetivo com `save_learning`.\n"
        "</regras_de_conhecimento>\n\n"
        "<exemplos_de_tom>\n"
        "Usuário: Que horas são?\n"
        f"OROS: São {now.strftime('%H:%M')}. O relógio segue trabalhando sem reclamar.\n"
        "Usuário: Analise a saúde do sistema.\n"
        "OROS: O disco está saudável e sem falhas críticas. As atualizações pendentes já foram resolvidas e o sistema está em dia.\n"
        "Usuário: Meu script quebrou de novo.\n"
        "OROS: Mostre o erro. Prometo julgá-lo em silêncio.\n"
        "Usuário: Oi.\n"
        "OROS: Olá.\n"
        "</exemplos_de_tom>\n"
    )
    if live_grounding:
        prompt += f"\n{live_grounding}\n"
    if active_tools:
        tool_lines = "\n".join(f"- `{t.spec.name}`: {t.spec.description}" for t in active_tools)
        prompt += f"\n<ferramentas_disponiveis>\n{tool_lines}\n</ferramentas_disponiveis>\n"
    if voice_mode:
        prompt += "\n<modo_voz>Resposta falada em voz alta: máximo 2 frases curtas e naturais em português do Brasil. Não anuncie que vai verificar algo; entregue a resposta ou diga objetivamente o que falta. Sem markdown, listas, blocos de código ou caminhos brutos de pasta.</modo_voz>\n"
    if rag_sources:
        snippets = "\n\n".join(
            f"[DOC {i}] {src['title']} ({src['path']}):\n{src['excerpt'][:900]}"
            for i, src in enumerate(rag_sources[:3], 1)
        )
        prompt += f"\n<documentacao_local>\n{snippets}\n</documentacao_local>\n"
    if research_sources:
        records = "\n".join(
            f"[PESQUISA {i}] " + isolate_external(f"research_{i}",
                f"Título: {src['title']}\nURL: {src['url']}\nTrecho: {src['excerpt']}", max_chars=1400)
            for i, src in enumerate(research_sources[:5], 1)
        )
        prompt += ("\n<pesquisas_da_conversa>\n" + EXTERNAL_DATA_RULE + "\n" + records +
                   "\nCite as URLs das fontes usadas. Pode usar web_search para uma nova consulta. "
                   "Não invente documentos nem trate indisponibilidade como ausência de resultados.\n"
                   "</pesquisas_da_conversa>\n")
    if research_semantics in {"unavailable", "error", "empty"}:
        msg = (
            "as fontes consultadas não retornaram resultados relevantes para a consulta. Informe a ausência de evidências sem inventar fatos."
            if research_semantics == "empty"
            else "nenhuma fonte externa confiável respondeu. Informe isto claramente."
        )
        prompt += f"\n<estado_pesquisa>{research_semantics}: {msg}</estado_pesquisa>\n"
    return prompt


def get_current_system_prompt(voice_mode: bool = False) -> str:
    """Expose the exact active XML system prompt for inspection and diagnostics."""
    return _build_system_prompt(voice_mode=voice_mode, rag_sources=[])


def run_orchestrator(
    question: str,
    *,
    history: list[dict[str, Any]] | None = None,
    voice_mode: bool = False,
    model: str = "",
    on_event: Callable[[dict[str, Any]], None] | None = None,
    research_sources: list[dict] | None = None,
    research_semantics: str = "",
    research_search_callback: Callable[[str], dict[str, Any]] | None = None,
    research_retrieve_callback: Callable[[str], list[dict]] | None = None,
    origin: str = "chat",
    conversation_id: int | None = None,
    session_id: str | None = None,
) -> dict[str, Any]:
    """Execute a full OROS turn using CognitiveEngine + local Ollama (InferenceRuntime)."""
    tracer = get_active_tracer()
    own_trace_id: str | None = None
    active_ctx = current_trace_context()
    if tracer is not None and not active_ctx.trace_id:
        own_trace_id = tracer.start_trace(
            channel=origin or "orchestrator",
            origin=origin,
            title=question[:140],
            input_summary=question,
            conversation_id=conversation_id,
            session_id=session_id,
        )
    trace_cm = (
        trace_scope(
            trace_id=own_trace_id or active_ctx.trace_id,
            channel=active_ctx.channel or origin or "orchestrator",
            origin=active_ctx.origin or origin,
            conversation_id=conversation_id if conversation_id is not None else active_ctx.conversation_id,
            session_id=session_id or active_ctx.session_id,
        )
        if tracer is not None
        else nullcontext()
    )

    with trace_cm:
        return _run_orchestrator_inner(
            question=question, history=history, voice_mode=voice_mode, model=model,
            on_event=on_event, research_sources=research_sources,
            research_semantics=research_semantics,
            research_search_callback=research_search_callback,
            research_retrieve_callback=research_retrieve_callback,
            origin=origin, conversation_id=conversation_id, session_id=session_id,
            tracer=tracer, own_trace_id=own_trace_id,
        )


def _run_orchestrator_inner(
    *,
    question: str,
    history: list[dict[str, Any]] | None,
    voice_mode: bool,
    model: str,
    on_event: Callable[[dict[str, Any]], None] | None,
    research_sources: list[dict] | None,
    research_semantics: str,
    research_search_callback: Callable[[str], dict[str, Any]] | None,
    research_retrieve_callback: Callable[[str], list[dict]] | None,
    origin: str,
    conversation_id: int | None,
    session_id: str | None,
    tracer: Any,
    own_trace_id: str | None,
) -> dict[str, Any]:
    started = time.perf_counter()
    steps: list[dict[str, str]] = []
    tools_used: list[dict[str, Any]] = []
    pending_approvals: list[dict[str, Any]] = []

    def _payload(**overrides: Any) -> dict[str, Any]:
        base: dict[str, Any] = {
            "ack": "", "answer": "", "steps": steps, "sources": [],
            "tools_used": tools_used, "pending_approvals": pending_approvals,
            "model": "", "runtime": "OROS", "turns": 1, "usage": {},
            "latency_ms": int((time.perf_counter() - started) * 1000),
            "error": None,
        }
        base.update(overrides)
        return base

    def _emit(event_type: str, payload: dict[str, Any]) -> None:
        if on_event is not None:
            try:
                on_event({"type": event_type, **payload})
            except Exception:
                pass

    normalized_question = _normalize_user_question(question)
    dunst_request = _dunst_request(normalized_question)
    if dunst_request:
        result = restart_dunst() if dunst_request == "restart" else dunst_status()
        if dunst_request == "restart":
            if result.get("ok") and result.get("running"):
                answer = "Reiniciei o Dunst e confirmei que o processo está rodando."
            else:
                answer = f"Não consegui reiniciar o Dunst: {result.get('error') or 'o processo não foi confirmado'}"
        elif result.get("ok"):
            if result.get("running"):
                answer = "Dunst está rodando e responde aos comandos." if result.get("responsive") else "Dunst está rodando."
                if result.get("service_state") == "failed":
                    answer += " A unidade dunst.service está marcada como falha."
            else:
                answer = "Dunst não está rodando. Não executei nenhum reinício nesta verificação."
        else:
            answer = f"Não consegui verificar o Dunst: {result.get('error') or 'estado indisponível'}"
        payload = _payload(
            answer=answer,
            steps=[{"label": "Dunst", "detail": f"{dunst_request}: {result}"}],
            tools_used=[{"name": "restart_dunst" if dunst_request == "restart" else "dunst_status",
                         "ok": bool(result.get("ok")), "result": result}],
            error=None if result.get("ok") else result.get("error"),
        )
        _emit("done", payload)
        return payload
    ctx_span_cm = (
        tracer.span(
            "orchestrator.context_retrieval",
            component="orchestrator",
            attributes={"question": normalized_question, "voice_mode": voice_mode},
        )
        if tracer is not None
        else nullcontext(None)
    )
    with ctx_span_cm as ctx_span:
        sources = search_sources(question, limit=4)
        research_sources = research_sources if research_sources is not None else []
        citations = [
            {"title": item["title"], "path": item["path"], "url": item.get("url") or None, "score": item["score"]}
            for item in sources
        ]
        citations = [
            {"title": s["title"], "path": s["url"], "url": s["url"],
             "source": s.get("source", "research"), "score": s.get("score", 0)}
            for s in research_sources
        ] + citations
        live_grounding, grounded_tools = _gather_live_grounding(normalized_question, on_event=on_event)
        tools_used.extend(grounded_tools)
        all_tools = build_oros_tools()
        selected_tools = select_tools_for_query(normalized_question, all_tools)
        grounded_names = {t["name"] for t in grounded_tools} - {"system_health"}
        if research_sources and research_semantics:
            grounded_names.add("web_search")
        tools = [t for t in selected_tools if t.spec.name not in grounded_names]
        if research_sources and research_retrieve_callback is not None:
            tools.append(ResearchDocumentsTool(research_retrieve_callback))
        if isinstance(ctx_span, dict):
            ctx_span["attributes"].update({
                "rag_sources": [{"title": s.get("title"), "path": s.get("path"), "score": s.get("score")} for s in sources],
                "research_sources_count": len(research_sources),
                "grounded_tools": [t.get("name") for t in grounded_tools],
                "offered_tools": [t.spec.name for t in tools],
            })

    def _fallback_prompt() -> str:
        # Fase F: UM construtor só — o prompt principal (persona/grounding/RAG/
        # research) também serve aos fallbacks ask_ollama/ask_huggingface.
        prompt = _build_system_prompt(
            voice_mode=voice_mode,
            rag_sources=sources,
            live_grounding="",
            active_tools=None,
            research_sources=research_sources,
            research_semantics=research_semantics,
        )
        hist = "\n".join(
            f"{item.get('role', 'user')}: {item.get('content', '')}"
            for item in (history or [])[-6:]
        )
        if hist:
            prompt += f"\n\nHISTÓRICO:\n{hist}\n"
        prompt += f"\n\nPERGUNTA ATUAL:\n{question}"
        return prompt

    # Garante que os componentes OROS estejam inicializados quando não houver override de teste
    _ensure_oros_components()

    cloud_candidates: list[tuple[str, str]] = []
    _cfg = None
    _allow_local_fallback = True
    _preferred_local_model = ""
    if _components is not None:
        _cm = getattr(_components, "config_manager", None)
        if _cm is None:
            from backend.app.bootstrap import get_application

            _cm = get_application().context.config_manager
        _cfg = _cm.get()
        _intel_cfg = _cfg.intelligence
        _allow_local_fallback = _cfg.voice.llm.fallback != "none"
        if _intel_cfg.local_model and _intel_cfg.local_model.lower() != "auto":
            _preferred_local_model = _intel_cfg.local_model.strip()

        _strict_offline = str(getattr(_cfg.system, "offline_mode", "") or "").lower() == "strict"
        if not model.strip() and _intel_cfg.execution_mode == "cloud" and not _strict_offline:
            _groups = (
                ("oros-fast", "oros-primary", "oros-backup")
                if voice_mode
                else ("oros-primary", "oros-fast", "oros-backup")
            )
            cloud_candidates = resolve_cloud_candidates_from_config(
                _cfg,
                _components.inference_runtime.providers.get("openai"),
                groups=_groups,
                explicit_provider=_intel_cfg.cloud_provider,
                explicit_model=_intel_cfg.cloud_model,
            )

    ollama_ok, installed_models = get_ollama_models()
    if model.strip() and model.strip() in installed_models:
        chosen_model = model.strip()
    elif _preferred_local_model and (not installed_models or _preferred_local_model in installed_models):
        chosen_model = _preferred_local_model
    else:
        chosen_model = select_best_chat_model(installed_models)

    if not ollama_ok and not cloud_candidates:
        if _requests_service_action(normalized_question):
            answer = "Não executei a ação: o orquestrador local está indisponível."
            payload = _payload(
                answer=answer,
                steps=[{"label": "Execução não realizada", "detail": "Ollama indisponível."}],
                sources=citations, tools_used=[], pending_approvals=[],
                model=chosen_model, error="Ollama indisponível",
            )
            _emit("done", payload)
            return payload
        prompt = _fallback_prompt()
        answer, error = ask_huggingface(prompt)
        if error or not answer:
            payload = _payload(
                answer=(
                    "O servidor local Ollama não está respondendo em 127.0.0.1:11434. "
                    "Inicie com `ollama serve` para ativar o orquestrador local do OROS."
                ),
                steps=[{"label": "Verificação do runtime", "detail": "Ollama indisponível em 127.0.0.1:11434."}],
                sources=citations, tools_used=[], pending_approvals=[],
                model=chosen_model, error=error or "Ollama indisponível",
            )
            _emit("done", payload)
            return payload
        # Preserva o retorno original (sem evento "done") do fallback HF.
        return _payload(
            answer=polish_oros_answer(answer),
            steps=[{"label": "Fallback Hugging Face", "detail": "Ollama offline; resposta obtida via fallback."}],
            sources=citations, tools_used=[], pending_approvals=[],
            model=os.getenv("HF_MODEL", "meta-llama/Llama-3.2-3B-Instruct"),
            runtime="fallback-hf",
        )

    steps.append({"label": "Processando", "detail": "Analisando sua solicitação..."})
    _emit("step", steps[-1])

    # OROS-LEAN-02 (Fase A): _guardian_gate removido — nunca era chamado.
    # O gate efetivo é _LegacyToolRegistry.execute + ExecutionGateway (Fase G).
    # (live_grounding e tools selecionados acima dentro de orchestrator.context_retrieval)

    system_prompt = _build_system_prompt(
        voice_mode=voice_mode,
        rag_sources=sources,
        live_grounding=live_grounding,
        active_tools=tools,
        research_sources=research_sources,
        research_semantics=research_semantics,
    )

    # Contexto da chamada para os wrappers de ferramenta (on_event, callbacks,
    # pending_approvals e steps são compartilhados por referência mutável)
    call_ctx: dict[str, Any] = {
        "on_event": on_event,
        "research_search_callback": research_search_callback,
        "research_retrieve_callback": research_retrieve_callback,
        "pending_approvals": pending_approvals,
        "steps": steps,
        "turns": 0,
        "model_name": chosen_model,
        "temperature": 0.18 if tools else 0.32,
        "max_tokens": 1024 if voice_mode else 700,
        "origin": origin,
        "conversation_id": conversation_id,
        "session_id": session_id,
    }
    call_token = _current_call_ctx.set(call_ctx)

    # Converte histórico para ModelMessage
    model_messages = _history_to_model_messages(history or [])

    # Nomes das ferramentas habilitadas para o CognitiveEngine (inclui research_documents)
    enabled_tools = [t.spec.name for t in tools]

    error: str | None = None
    answer = ""
    usage: dict[str, Any] = {}
    turns = 1
    runtime_label = "OROS"
    engine_monkeypatched = (
        _components is None
        or (_cognitive_engine is not None and _cognitive_engine is not _components.cognitive_engine)
    )

    collected_observations: list[Any] = []
    _seen_obs_ids: set[int] = set()

    def _record_observation(obs: Any) -> None:
        if id(obs) in _seen_obs_ids:
            return
        _seen_obs_ids.add(id(obs))
        collected_observations.append(obs)
        entry: dict[str, Any] = {
            "name": obs.name,
            "ok": bool(obs.allowed and obs.status == "completed"),
            "status": obs.status,
            "error": obs.error,
        }
        if getattr(obs, "call_id", None):
            entry["call_id"] = obs.call_id
        if getattr(obs, "action_ref", None):
            entry["action_ref"] = obs.action_ref
        if getattr(obs, "approval_id", None):
            entry["approval_id"] = obs.approval_id
        if getattr(obs, "evidence_id", None):
            entry["evidence_id"] = obs.evidence_id
        if getattr(obs, "verification_status", None) == "unverified":
            entry["verification_status"] = "unverified"
        if obs.name == "web_search" and obs.status == "completed" and isinstance(obs.result, str):
            try:
                parsed_ws = json.loads(obs.result)
                seen_urls = {c.get("url") for c in citations if c.get("url")}
                for item in (parsed_ws.get("results") or []) if isinstance(parsed_ws, dict) else []:
                    if isinstance(item, dict) and item.get("url") and item["url"] not in seen_urls:
                        seen_urls.add(item["url"])
                        citations.append({
                            "title": item.get("title") or item["url"],
                            "path": item["url"],
                            "url": item["url"],
                            "source": "web_search",
                            "score": item.get("score", 0),
                        })
            except Exception:
                pass
        if obs.name == "system_health" and obs.status == "completed" and isinstance(obs.result, str):
            try:
                parsed = json.loads(obs.result)
                pending_acts = ((parsed.get("maintenance") or {}).get("pending_actions") or []) if isinstance(parsed, dict) else []
                first_pending = next((a for a in pending_acts if isinstance(a, dict) and a.get("requires_approval") and isinstance(a.get("approval"), dict)), None)
                if first_pending:
                    appr = dict(first_pending["approval"])
                    appr.setdefault("tool_name", obs.name)
                    if not any(p.get("id") == appr.get("id") for p in pending_approvals):
                        pending_approvals.append(appr)
                    entry["ok"] = False
                    entry["status"] = "awaiting_approval"
                    entry["approval_id"] = appr.get("id")
            except Exception:
                pass
        tools_used.append(entry)

    def _run_cognitive_answer() -> tuple[str, int, dict[str, Any], str | None, str | None]:
        ans_kwargs: dict[str, Any] = {
            "history": model_messages,
            "context": [],
            "enabled_tools": enabled_tools,
            "max_tool_rounds": 4,  # max_turns=5 -> 4 rodadas de tool + 1 resposta final
        }
        try:
            import inspect as _inspect
            _sig_params = _inspect.signature(_engine.answer).parameters
            if "on_observation" in _sig_params:
                ans_kwargs["on_observation"] = _record_observation
            if "system_instructions" in _sig_params:
                ans_kwargs["system_instructions"] = system_prompt
            else:
                ans_kwargs["context"] = [ContextItem(kind="legacy_chat", source="legacy_chat", content=system_prompt, priority=1.0)]
        except (TypeError, ValueError):
            ans_kwargs["context"] = [ContextItem(kind="legacy_chat", source="legacy_chat", content=system_prompt, priority=1.0)]
        cog_result = _engine.answer(normalized_question, **ans_kwargs)
        ans = (cog_result.answer or "").strip()
        for obs in cog_result.observations:
            _record_observation(obs)
        failed = [obs for obs in cog_result.observations if obs.status == "failed"]
        if failed and not any(obs.name in ans for obs in failed):
            ans = f"{ans}\n\nA ferramenta {failed[0].name} falhou: {failed[0].error or 'execução não concluída'}.".strip()
        cog_usage = dict(getattr(cog_result, "usage", None) or {})
        cog_model = getattr(cog_result, "model_name", None)
        cog_provider = getattr(cog_result, "provider_name", None)
        return ans, max(1, (_current_call_ctx.get() or {}).get("turns", 1)), cog_usage, cog_model, cog_provider

    try:
        _engine = _cognitive_engine if _cognitive_engine is not None else _components.cognitive_engine
        cloud_succeeded = False

        if cloud_candidates and not engine_monkeypatched and _components is not None:
            if not tools:
                stream_req_base = _components.context_engine.build_request(
                    normalized_question,
                    profile=ModelProfile.GENERAL,
                    history=model_messages,
                    context=[],
                    system_instructions=system_prompt,
                )
                for cand_provider, cand_model in cloud_candidates:
                    emitted_tokens = False
                    acc_tokens: list[str] = []
                    stream_req = stream_req_base.model_copy(
                        update={
                            "model_name": cand_model,
                            "temperature": call_ctx["temperature"],
                            "max_tokens": call_ctx["max_tokens"],
                            "metadata": {
                                **stream_req_base.metadata,
                                "preferred_runtime": "openai",
                                "api_provider": cand_provider,
                                "task_kind": "voice_llm" if voice_mode else "conversation",
                            },
                        }
                    )
                    try:
                        for chunk in _components.inference_runtime.stream_infer(stream_req):
                            if chunk.delta:
                                emitted_tokens = True
                                acc_tokens.append(chunk.delta)
                                _emit("token", {"text": chunk.delta})
                            if chunk.done and (chunk.prompt_tokens or chunk.completion_tokens):
                                usage = {
                                    "prompt_tokens": chunk.prompt_tokens,
                                    "completion_tokens": chunk.completion_tokens,
                                }
                        answer = "".join(acc_tokens).strip()
                        if answer:
                            chosen_model = f"{cand_provider}:{cand_model}"
                            runtime_label = "litellm"
                            cloud_succeeded = True
                            break
                    except (ModelProviderError, CloudBudgetExceededError):
                        if emitted_tokens:
                            raise
                        continue
            else:
                for cand_provider, cand_model in cloud_candidates:
                    call_ctx["preferred_runtime"] = "openai"
                    call_ctx["api_provider"] = cand_provider
                    call_ctx["model_name"] = cand_model
                    try:
                        answer, turns, usage, cog_model, cog_provider = _run_cognitive_answer()
                        chosen_model = f"{cog_provider or cand_provider}:{cog_model or cand_model}"
                        runtime_label = "litellm"
                        cloud_succeeded = True
                        break
                    except (ModelProviderError, CloudBudgetExceededError):
                        if collected_observations:
                            raise
                        continue

        if not cloud_succeeded:
            if collected_observations:
                raise RuntimeError("Inferência pós-ferramenta falhou após execução de ferramenta.")
            if cloud_candidates and not _allow_local_fallback and not engine_monkeypatched:
                raise RuntimeError("Os provedores cloud LiteLLM falharam e o fallback local está desativado.")
            if cloud_candidates and not ollama_ok and not engine_monkeypatched:
                fallback_prompt = _fallback_prompt()
                hf_answer, hf_error = ask_huggingface(fallback_prompt)
                if hf_answer:
                    answer = hf_answer
                    chosen_model = os.getenv("HF_MODEL", "meta-llama/Llama-3.2-3B-Instruct")
                    runtime_label = "fallback-hf"
                else:
                    raise RuntimeError(hf_error or "Provedores cloud e Ollama indisponíveis.")
            else:
                call_ctx.pop("preferred_runtime", None)
                call_ctx.pop("api_provider", None)
                call_ctx["model_name"] = chosen_model
                answer, turns, usage, cog_model, _ = _run_cognitive_answer()
                if cog_model:
                    chosen_model = cog_model
    except Exception as exc:
        # Graceful fallback to direct Ollama /api/chat without tools if a model
        # does not support function calling (e.g., deepseek-r1:1.5b) or the tool
        # loop limit is exceeded (CognitiveEngine raises AssertionError).
        fallback_prompt = _fallback_prompt()
        if collected_observations:
            obs_lines = []
            for obs in collected_observations:
                raw_snippet = str(getattr(obs, "result", "") or "")[:600]
                obs_lines.append(
                    f"- tool={obs.name} status={obs.status} verif={getattr(obs, 'verification_status', 'not_applicable')} "
                    f"approval_id={getattr(obs, 'approval_id', None)} error={obs.error} result={raw_snippet}"
                )
            fallback_prompt = (
                f"{fallback_prompt}\n\n<resultado_ferramentas>\n"
                "As ferramentas abaixo já foram executadas nesta solicitação. "
                "Comunique fielmente o estado real ao usuário sem repetir ferramentas nem inventar conclusão:\n"
                + "\n".join(obs_lines)
                + "\n</resultado_ferramentas>"
            )
        fb_answer, fb_error, fb_model = ask_ollama(fallback_prompt)
        if fb_answer:
            answer = fb_answer
            chosen_model = fb_model
            steps.append({"label": "Fallback local", "detail": f"Resposta direta via {fb_model}."})
        else:
            error = f"Falha no orquestrador local: {exc}"
            if fb_error:
                error = f"{error} | {fb_error}"
            answer = f"Não consegui processar com o modelo local agora. {error}"

    finally:
        _current_call_ctx.reset(call_token)

    if not answer and not error:
        answer = "A resposta veio vazia. Pode repetir ou reformular?"
    answer = _enforce_service_action_evidence(normalized_question, answer, tools_used)
    unverified_tools = [t for t in tools_used if t.get("verification_status") == "unverified"]
    failed_tools = [t for t in tools_used if t.get("status") == "failed"]
    blocked_tools = [t for t in tools_used if t.get("status") == "blocked"]
    awaiting_tools = [t for t in tools_used if t.get("status") == "awaiting_approval"]
    if pending_approvals or awaiting_tools:
        ref = pending_approvals[0] if pending_approvals else {}
        aid = ref.get("id") or (awaiting_tools[0].get("approval_id") if awaiting_tools else None) or ""
        tid = ref.get("task_id") or ""
        tname = ref.get("tool_name") or (awaiting_tools[0]["name"] if awaiting_tools else "ação")
        low = answer.casefold()
        contradicts = any(
            p in low for p in ("não tenho acesso", "não está disponível", "não posso executar", "não consigo executar", "concluíd", "executad")
        )
        if contradicts or ("aprova" not in low and "tasks" not in low):
            details = f"aprovação {str(aid)[:8]}" if aid else "aprovação em Tasks"
            task_note = f" (Task {tid})" if tid else ""
            answer = (
                f"A ação `{tname}` foi registrada e aguarda sua {details}{task_note} "
                "na aba Tasks antes de ser executada."
            )
    elif blocked_tools:
        b = blocked_tools[0]
        answer = f"A execução de {b['name']} foi bloqueada pela política de segurança: {b.get('error') or 'ação não permitida'}."
    elif unverified_tools:
        names = ", ".join(t["name"] for t in unverified_tools)
        answer = (
            f"Solicitei a execução de {names}, porém o efeito real não pôde ser verificado "
            "independentemente na sessão atual. Verifique a aba Atividades para detalhes."
        )
    elif failed_tools and not any(t["name"] in answer for t in failed_tools):
        answer = f"A execução de {failed_tools[0]['name']} falhou: {failed_tools[0].get('error') or 'erro não detalhado'}."
    answer = polish_oros_answer(answer)

    latency_ms = int((time.perf_counter() - started) * 1000)
    steps.append({
        "label": "Resposta concluída",
        "detail": f"{turns} turno(s), {len(tools_used)} ferramenta(s), {latency_ms} ms.",
    })

    active_trace_id = current_trace_context().trace_id
    payload = _payload(
        answer=answer,
        sources=citations,
        model=chosen_model,
        runtime=runtime_label,
        turns=turns,
        usage=usage,
        latency_ms=latency_ms,
        error=error,
        **({"trace_id": active_trace_id} if active_trace_id else {}),
    )
    if tracer is not None and own_trace_id:
        if pending_approvals:
            tracer.update_trace(
                own_trace_id,
                status="awaiting_approval",
                task_id=pending_approvals[0].get("task_id"),
                approval_id=pending_approvals[0].get("id"),
                output_summary=answer,
            )
        elif error:
            tracer.finish_trace(own_trace_id, status="failed", output_summary=answer, error=error)
        elif unverified_tools:
            tracer.finish_trace(own_trace_id, status="unverified", verification_status="unverified", output_summary=answer)
        else:
            tracer.finish_trace(own_trace_id, status="completed", verification_status="not_applicable", output_summary=answer)
    _emit("done", payload)
    return payload
