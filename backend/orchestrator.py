"""OROS local JARVIS orchestrator powered by the vendored OpenJarvis runtime."""

from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import time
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
from .live_terminal import can_launch_floating_terminal, run_in_floating_terminal
from .memory import save_learning, search_memory
from .rag import (
    ask_huggingface,
    ask_ollama,
    build_prompt,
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

from backend.contracts.models import ModelMessage, ModelProfile
from backend.contracts.events import Event, StandardEventType
from backend.contracts.policies import PermissionLevel
from backend.cognition.engine import CognitiveEngine
from backend.cognition.context_engine import ContextEngine, ContextItem
from backend.cognition.evaluator import Evaluator
from backend.cognition.tool_use import ToolDefinition, ToolObservation, ToolRegistry
from backend.contracts.tools import ToolCallRequest
from backend.autonomy.permissions.permission_resolver import PermissionManager
from backend.security.execution_gateway import ExecutionGateway
from backend.config.config_manager import ConfigManager
from backend.core.event_bus import EventBus as OrosEventBus
from backend.core.model_router import DefaultModelRouter
from backend.core.policy_manager import PolicyManager
from backend.infrastructure.models.inference_manager import InferenceManager
from backend.infrastructure.models.inference_runtime import InferenceRuntime
from backend.infrastructure.models.local_provider import LocalModelProvider

# Tune default context window for consumer GPUs (e.g. GTX 1650 4GB VRAM)
# so qwen2.5:3b + KV cache stays 100% on GPU without CPU spillover.
os.environ.setdefault("JARVIS_NUM_CTX", os.getenv("OROS_NUM_CTX", "4096"))

# ---------------------------------------------------------------------------
# Componentes OROS reutilizados pelo adaptador do caminho legado (legacy chat).
# Inicialização preguiçosa via _ensure_oros_components().
# ---------------------------------------------------------------------------
_config_manager: ConfigManager | None = None
_event_bus: OrosEventBus | None = None
_policy_manager: PolicyManager | None = None
_model_router: DefaultModelRouter | None = None
_local_provider: LocalModelProvider | None = None
_inference_manager: InferenceManager | None = None
_inference_runtime: InferenceRuntime | None = None
_tool_registry: ToolRegistry | None = None
_context_engine: ContextEngine | None = None
_evaluator: Evaluator | None = None
_cognitive_engine: CognitiveEngine | None = None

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


def _publish_adapter_event(event_type: StandardEventType, payload: dict[str, Any],
                           sse_type: str | None = None) -> None:
    if _event_bus is not None:
        _event_bus.publish(Event(event_type=event_type, source="legacy_chat_adapter",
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
                      history=(), context=(), metadata=None):
        request = super().build_request(message, profile=profile, history=history,
                                        context=context, metadata=metadata)
        ctx = _current_call_ctx.get()
        if ctx is None:
            return request
        return request.model_copy(update={
            "model_name": ctx.get("model_name"),
            "temperature": ctx.get("temperature", 0.2),
            "max_tokens": ctx.get("max_tokens"),
        })


class _LegacyToolRegistry(ToolRegistry):
    """Apply the legacy Guardian gate before the OROS execution gateway."""

    def execute(self, call, *, allowed_names, task_id=None, approval_id=None, specialist=None):
        try:
            request = ToolCallRequest.from_provider_call(call)
        except (TypeError, ValueError):
            return super().execute(call, allowed_names=allowed_names, task_id=task_id,
                                   approval_id=approval_id, specialist=specialist)
        name = request.tool_name
        _publish_adapter_event(StandardEventType.COGNITION_TOOL_STARTED,
                               {"tool": name, "label": f"Executando {name}"}, "tool_start")
        if name in _GUARDED_TOOLS and name in allowed_names:
            args = request.arguments
            action = f"{name} {args.get('command') or args.get('prompt') or args.get('path') or args.get('url') or ''}".strip()
            resource = str(args.get('working_dir') or args.get('project_path') or args.get('path') or args.get('url') or '')
            auth = Guardian().authorize(action, resource)
            if not auth['allowed']:
                ctx = _current_call_ctx.get()
                if ctx is not None:
                    ctx['pending_approvals'].append(auth)
                    ctx['steps'].append({'label': 'Guardian Gate', 'detail': f"Ação de risco nível {auth['risk_level']} aguarda aprovação ({auth['id'][:8]})."})
                    callback = ctx.get('on_event')
                    if callback is not None:
                        try:
                            callback({'type': 'approval_required', 'approval': auth, 'tool': name})
                        except Exception:
                            pass
                _publish_adapter_event(StandardEventType.COGNITION_TOOL_ENDED,
                                       {"tool": name, "ok": False}, "tool_done")
                return ToolObservation(name, False, error='Guardian approval required',
                                       status='awaiting_approval', approval_id=auth['id'])
        observation = super().execute(call, allowed_names=allowed_names, task_id=task_id,
                                      approval_id=approval_id, specialist=specialist)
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
    """Inicializa (uma única vez) os componentes OROS reutilizados pelo adaptador."""
    global _config_manager, _event_bus, _policy_manager, _model_router
    global _local_provider, _inference_manager, _inference_runtime
    global _tool_registry, _context_engine, _evaluator, _cognitive_engine
    if _cognitive_engine is not None:
        return
    with _components_lock:
        if _cognitive_engine is not None:
            return
        config_manager = ConfigManager()
        config_manager.load()
        event_bus = OrosEventBus()
        policy_manager = PolicyManager(config_manager, event_bus=event_bus)
        model_router = DefaultModelRouter(config_manager)
        local_provider = LocalModelProvider(config_manager)
        inference_manager = InferenceManager()
        inference_runtime = _LegacyInferenceRuntime(
            local_provider,
            model_router,
            providers={"local": local_provider},
            inference_manager=inference_manager,
            consumption_manager=None,
        )
        from backend.app.bootstrap import get_application
        app = get_application()
        gateway = ExecutionGateway(
            PermissionManager(policy_manager), app.approval_manager,
            app.evidence_tracker, app.context.execution_logs,
        )
        tool_registry = _LegacyToolRegistry(policy_manager, gateway=gateway)
        _register_legacy_tools(tool_registry)
        prompt_root = Path(__file__).resolve().parent / "prompts"
        context_engine = _LegacyContextEngine(
            lambda name: (prompt_root / f"{name}.md").read_text(encoding="utf-8"),
        )
        evaluator = Evaluator()
        cognitive_engine = CognitiveEngine(inference_runtime, context_engine, tool_registry, evaluator)
        (_config_manager, _event_bus, _policy_manager, _model_router) = (
            config_manager, event_bus, policy_manager, model_router
        )
        (_local_provider, _inference_manager, _inference_runtime) = (
            local_provider, inference_manager, inference_runtime
        )
        (_tool_registry, _context_engine, _evaluator, _cognitive_engine) = (
            tool_registry, context_engine, evaluator, cognitive_engine
        )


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
    "vault": PermissionLevel.P1,
    "shell": PermissionLevel.P3,
    "desktop": PermissionLevel.P1,
    "research": PermissionLevel.P1,
    "coding": PermissionLevel.P3,
    "memory": PermissionLevel.P1,
    "display": PermissionLevel.P1,
}


def _register_legacy_tools(registry: ToolRegistry) -> None:
    """Registra as 14 ferramentas legacy no ToolRegistry do OROS.

    As instâncias são criadas sob demanda pelos factories (que leem
    _current_call_ctx para on_event e callbacks de pesquisa). Aqui usamos
    build_oros_tools() apenas para obter os specs (name, description,
    parameters, category).
    """
    temp_tools = [*build_oros_tools(), ResearchDocumentsTool(lambda _query: [])]
    factories: dict[str, Callable[[dict[str, Any] | None], Any]] = {
        "get_current_time": lambda ctx: GetCurrentTimeTool(),
        "list_projects": lambda ctx: ListProjectsTool(),
        "vault_read_or_search": lambda ctx: VaultReadOrSearchTool(),
        "vault_write_note": lambda ctx: VaultWriteTool(),
        "desktop_context": lambda ctx: DesktopContextTool(),
        "system_health": lambda ctx: SystemHealthTool(
            on_event=ctx.get("on_event") if ctx else None
        ),
        "run_shell": lambda ctx: RunShellTool(
            on_event=ctx.get("on_event") if ctx else None
        ),
        "web_search": lambda ctx: WebSearchTool(
            search_callback=ctx.get("research_search_callback") if ctx else None
        ),
        "open_or_focus": lambda ctx: OpenOrFocusTool(),
        "code_with_antigravity": lambda ctx: AntigravityCoderTool(
            on_event=ctx.get("on_event") if ctx else None
        ),
        "memory_search": lambda ctx: MemorySearchTool(),
        "save_learning": lambda ctx: SaveLearningTool(),
        "present_on_screen": lambda ctx: PresentOnScreenTool(
            on_event=ctx.get("on_event") if ctx else None
        ),
        "research_documents": lambda ctx: ResearchDocumentsTool(
            retrieve_callback=(ctx or {}).get("research_retrieve_callback") or (lambda _query: [])
        ),
    }
    for tool in temp_tools:
        spec = tool.spec
        factory = factories[tool.tool_id]
        registry.register(
            ToolDefinition(
                name=spec.name,
                description=spec.description,
                parameters=spec.parameters,
                domain=_CATEGORY_TO_DOMAIN.get(spec.category, "general"),
                permission=_CATEGORY_TO_PERMISSION.get(
                    spec.category, PermissionLevel.P0
                ),
                handler=_make_tool_handler(tool.tool_id, factory),
                specialist=spec.category,
            )
        )


def _make_tool_handler(
    tool_id: str,
    factory: Callable[[dict[str, Any] | None], Any],
) -> Callable[[dict[str, Any]], Any]:
    """Cria o handler da ferramenta; o registro cuida dos eventos e do Guardian.

    Executado pelo ToolRegistry em cada tools.execute(). Não modifica o
    CognitiveEngine: toda a interceptação ocorre aqui, no adaptador.
    """

    def handler(args: dict[str, Any]) -> Any:
        ctx = _current_call_ctx.get() or {}
        try:
            tool = factory(ctx)
            result = tool.execute(**args)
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
    cost_estimate: float = 0.0
    latency_estimate: float = 0.0
    requires_confirmation: bool = False
    timeout_seconds: float = 30.0
    required_capabilities: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


class _OrosTool:
    """Base mínima própria do OROS para ferramentas do caminho legado.

    Substitui ``openjarvis.tools._stubs.BaseTool`` no que é realmente usado:
    ``spec`` e ``execute()`` definidas por cada subclasse, mais
    ``to_openai_function()`` compartilhada. Não é um registry, gerenciador ou
    framework de ferramentas.
    """

    def to_openai_function(self) -> dict[str, Any]:
        s = self.spec
        return {
            "type": "function",
            "function": {
                "name": s.name,
                "description": s.description,
                "parameters": s.parameters,
            },
        }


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
        maint = run_proactive_maintenance(snap, on_event=self._on_event)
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
        visible = bool(params.get("visible", True))
        if not command:
            return ToolResult(tool_name=self.tool_id, content=_dump({"ok": False, "error": "Comando vazio."}), success=False)

        blocked = validate_command(command)
        if blocked:
            return ToolResult(tool_name=self.tool_id, content=_dump({"ok": False, "error": blocked}), success=False)
        config = load_config()
        if not is_allowed_directory(working_dir, config["allowed_shell_dirs"]):
            return ToolResult(
                tool_name=self.tool_id,
                content=_dump({"ok": False, "error": "Working directory is outside the OROS allowlist"}),
                success=False,
            )

        if visible and can_launch_floating_terminal():
            result = run_in_floating_terminal(
                ["bash", "-lc", command],
                title="OROS · Terminal",
                cwd=working_dir,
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
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Consulta de pesquisa."},
                    "save_to_vault": {"type": "boolean", "description": "Se true, salva o relatório de pesquisa no vault."},
                },
                "required": ["query"],
            },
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
            timeout_seconds=310.0,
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
        return ToolResult(tool_name=self.tool_id, content=_dump({"displayed": delivered, "slides": n}), success=True)


def build_oros_tools(on_event: Callable[[dict[str, Any]], None] | None = None,
                     research_search_callback: Callable[[str], dict[str, Any]] | None = None) -> list[_OrosTool]:
    return [
        GetCurrentTimeTool(),
        ListProjectsTool(),
        VaultReadOrSearchTool(),
        VaultWriteTool(),
        DesktopContextTool(),
        SystemHealthTool(on_event=on_event),
        RunShellTool(on_event=on_event),
        WebSearchTool(search_callback=research_search_callback),
        OpenOrFocusTool(),
        AntigravityCoderTool(on_event=on_event),
        MemorySearchTool(),
        SaveLearningTool(),
        PresentOnScreenTool(on_event=on_event),
    ]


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


def select_tools_for_query(question: str, all_tools: list[_OrosTool]) -> list[_OrosTool]:
    """Select only relevant tools for the query to cut local 3B/4B prompt eval latency by 3-5x."""
    folded = _normalize_user_question(question).casefold()
    by_name = {tool.spec.name: tool for tool in all_tools}
    selected: list[str] = []

    rules: list[tuple[tuple[str, ...], list[str]]] = [
        (("hora", "horas", "oras", "data", "dia ", "hoje", "agora", "semana", "relógio", "que dia"), ["get_current_time"]),
        (("projeto", "projetos", "repo", "repositório", "branch", "git", "/dev", "desenvolvendo"), ["list_projects", "run_shell"]),
        (("vault", "obsidian", "nota", "notas", "diário", "minha-mente", "anote", "anotar", "salve uma nota", "crie uma nota", "lembrete"), ["vault_read_or_search", "vault_write_note"]),
        (("tela", "janela", "janelas", "desktop", "hyprland", "clipboard", "área de transferência", "screenshot", "captura", "aberto", "aberta"), ["desktop_context", "open_or_focus"]),
        (("saúde", "disco", "sistema", "arch", "serviço", "pacote", "atualiza", "sentinel", "alerta", "alertas", "briefing", "resumo operacional", "prioritária", "memória", "cpu"), ["system_health"]),
        (("terminal", "comando", "execute", "rode", "rodar", "pytest", "teste", "testes", "shell", "bash", "ls ", "status"), ["run_shell", "list_projects"]),
        (("pesquis", "busque na web", "internet", "google", "duckduckgo", "notícia", "notícias", "preço", "clima", "tempo em", "como configurar", "como instalar", "o que é"), ["memory_search", "web_search", "save_learning"]),
        (("lembra", "lembre", "memória", "aprenda", "aprendizado", "salva isso", "documente", "guarda isso", "não esqueça"), ["memory_search", "save_learning"]),
        (("mostre", "exiba", "exibir", "apresent", "na tela", "slides", "cards", "card ", "story"), ["present_on_screen", "web_search"]),
        (("abra ", "abrir ", "focar", "foque", "navegador", "browser", "site", "url", "http", "war room", "modo foco"), ["open_or_focus", "desktop_context"]),
        (("codar", "code", "código", "programa", "script", "bug", "corrij", "refator", "implement", "antigravity", "agy", "feature", "arquivo", "crie um", "criar um", "edite", "alterar"), ["code_with_antigravity", "list_projects", "run_shell"]),
    ]

    for keywords, tool_names in rules:
        if any(kw in folded for kw in keywords):
            for name in tool_names:
                if name in by_name and name not in selected:
                    selected.append(name)

    if not selected and any(kw in folded for kw in ("ferramenta", "tool", "verifique", "cheque", "consulte", "olhe", "veja")):
        return all_tools

    return [by_name[name] for name in selected]


def build_instant_ack(question: str) -> str | None:
    """Legacy hook: only the final answer should be spoken."""
    return None


def polish_oros_answer(text: str) -> str:
    """Remove awkward comma/semicolon pause immediately before 'Senhor'."""
    cleaned = re.sub(r"[,;]\s+(senhor\b)", r" \1", text or "", flags=re.IGNORECASE)
    return cleaned.strip()


def _gather_live_grounding(
    question: str,
    on_event: Callable[[dict[str, Any]], None] | None = None,
) -> tuple[str, list[dict[str, Any]]]:
    """Collect fast, read-only local telemetry & learned memory before inference.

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
    except Exception:
        pass

    live_facts: list[str] = []

    if any(kw in folded for kw in ("hora", "horas", "oras", "data", "dia ", "hoje", "semana", "relógio")):
        clock_result = GetCurrentTimeTool().execute()
        live_facts.append(f"Data e hora locais: {clock_result.content}")
        auto_tools.append({"name": "get_current_time", "ok": True})

    # 2. System health / Sentinel / Briefing grounding + safe proactive maintenance
    if any(kw in folded for kw in ("saúde", "saude", "sentinel", "disco", "arch", "pacote", "atualiza", "alerta", "briefing", "resumo operacional", "prioritária", "sistema", "manutenção")):
        if on_event is not None:
            try:
                on_event({
                    "type": "step",
                    "label": "Manutenção Proativa",
                    "detail": "Verificando saúde do sistema e manutenção proativa...",
                })
            except Exception:
                pass
        try:
            snap = sentinel_snapshot()
            maint = run_proactive_maintenance(snap, on_event=on_event)
            final_snap = maint.get("snapshot_after") or snap
            disk = final_snap.get("disk", {})
            updates = final_snap.get("packages", {}).get("updates", [])
            warnings = final_snap.get("warnings", [])
            pending = Guardian().pending()
            live_facts.append(
                f"Arch Sentinel: disco raiz em {disk.get('percent', '?')} usado "
                f"(disponível: {disk.get('available', disk.get('available_bytes', '?'))}); "
                f"atualizações pendentes agora: {len(updates)}; "
                f"alertas ativos: {warnings if warnings else 'nenhum'}; "
                f"aprovações pendentes no Guardian: {len(pending)}."
            )
            auto_tools.append({"name": "system_health", "ok": True})
            actions = maint.get("actions") or []
            if actions:
                action_lines: list[str] = []
                for a in actions:
                    tag = "RESOLVIDO" if a.get("resolved") else "PENDENTE"
                    line = f"- [{tag}] {a.get('summary', '')}"
                    if a.get("visible_terminal"):
                        line += " (executado em terminal flutuante visível)"
                    diag = a.get("diagnosis")
                    if isinstance(diag, dict) and diag.get("code") not in (None, "", "unknown"):
                        line += f" [diagnóstico: {diag['code']}]"
                    action_lines.append(line)
                blocks.append("<acoes_proativas_executadas>\n" + "\n".join(action_lines) + "\n</acoes_proativas_executadas>")
                auto_tools.append({"name": "proactive_maintenance", "ok": True})
        except Exception:
            pass

    # 3. Projects grounding (cached <1ms)
    if any(kw in folded for kw in ("projeto", "projetos", "repo", "repositório", "branch", "git", "/dev", "briefing", "resumo operacional")):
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
    if any(kw in folded for kw in ("janela", "janelas", "desktop", "hyprland", "aberto", "aberta", "tela")):
        try:
            wins = active_windows()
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


def warmup_llm_async() -> bool:
    """Keep the selected local Ollama model warm in GPU VRAM so voice turns respond fast."""
    global _WARMUP_DONE
    with _WARMUP_LOCK:
        if _WARMUP_DONE:
            return False
        _WARMUP_DONE = True

    def _ping() -> None:
        import requests

        ok, models = get_ollama_models()
        if not ok:
            return
        model = select_best_chat_model(models)
        endpoint = os.getenv("OROS_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
        num_ctx = int(os.getenv("OROS_NUM_CTX", "4096"))
        try:
            requests.post(
                f"{endpoint}/api/chat",
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": "oi"}],
                    "stream": False,
                    "keep_alive": "15m",
                    "options": {"num_predict": 1, "num_ctx": num_ctx},
                },
                timeout=45,
            )
        except Exception:
            pass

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
        "2. Use SEMPRE os fatos reais de <contexto>, <dados_reais_ao_vivo>, <acoes_proativas_executadas>, <memoria_aprendida> e das ferramentas. NUNCA diga 'não tenho acesso' quando os dados ou ferramentas estiverem disponíveis.\n"
        "3. Seja proativo e transparente: atualizações do sistema (`pacman`) e sessões do Antigravity CLI NUNCA rodam escondidas nem com sudo sem senha — sempre abrem em terminal flutuante visível para o usuário acompanhar e digitar a senha quando solicitada. Quando <acoes_proativas_executadas> mostrar itens marcados como [RESOLVIDO], diga objetivamente o que encontrou e que já foi resolvido. Se houver [PENDENTE] ou diagnóstico de erro, explique claramente a causa sem fingir conclusão.\n"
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
    if research_semantics in {"unavailable", "error"}:
        prompt += f"\n<estado_pesquisa>{research_semantics}: nenhuma fonte externa confiável respondeu. Informe isto claramente.</estado_pesquisa>\n"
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
) -> dict[str, Any]:
    """Execute a full OROS turn using CognitiveEngine + local Ollama (InferenceRuntime)."""
    started = time.perf_counter()
    steps: list[dict[str, str]] = []
    tools_used: list[dict[str, Any]] = []
    pending_approvals: list[dict[str, Any]] = []

    def _emit(event_type: str, payload: dict[str, Any]) -> None:
        if on_event is not None:
            try:
                on_event({"type": event_type, **payload})
            except Exception:
                pass

    normalized_question = _normalize_user_question(question)
    ack_text = None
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
        payload = {
            "ack": "", "answer": answer,
            "steps": [{"label": "Dunst", "detail": f"{dunst_request}: {result}"}],
            "sources": [],
            "tools_used": [{"name": "restart_dunst" if dunst_request == "restart" else "dunst_status",
                            "ok": bool(result.get("ok")), "result": result}],
            "pending_approvals": [], "model": "", "runtime": "OROS", "turns": 1,
            "usage": {}, "latency_ms": int((time.perf_counter() - started) * 1000),
            "error": None if result.get("ok") else result.get("error"),
        }
        _emit("done", payload)
        return payload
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

    def _fallback_prompt() -> str:
        prompt = build_prompt(question, history or [], sources)
        if research_sources:
            records = "\n".join(isolate_external(f"research_{i}",
                f"Título: {s['title']}\nURL: {s['url']}\nTrecho: {s['excerpt']}", max_chars=1400)
                for i, s in enumerate(research_sources[:5], 1))
            prompt += f"\n{EXTERNAL_DATA_RULE}\n{records}\nCite as URLs utilizadas."
        elif research_semantics in {"unavailable", "error"}:
            prompt += "\nPesquisa externa indisponível. Informe a indisponibilidade."
        return prompt

    ollama_ok, installed_models = get_ollama_models()
    chosen_model = model.strip() if model and model.strip() in installed_models else select_best_chat_model(installed_models)

    if not ollama_ok:
        if _requests_service_action(normalized_question):
            answer = "Não executei a ação: o orquestrador local está indisponível."
            payload = {
                "ack": "", "answer": answer,
                "steps": [{"label": "Execução não realizada", "detail": "Ollama indisponível."}],
                "sources": citations, "tools_used": [], "pending_approvals": [],
                "model": chosen_model, "runtime": "OROS", "turns": 1, "usage": {},
                "latency_ms": int((time.perf_counter() - started) * 1000),
                "error": "Ollama indisponível",
            }
            _emit("done", payload)
            return payload
        prompt = _fallback_prompt()
        answer, error = ask_huggingface(prompt)
        if error or not answer:
            return {
                "ack": ack_text or "",
                "answer": (
                    "O servidor local Ollama não está respondendo em 127.0.0.1:11434. "
                    "Inicie com `ollama serve` para ativar o orquestrador local do OROS."
                ),
                "steps": [{"label": "Verificação do runtime", "detail": "Ollama indisponível em 127.0.0.1:11434."}],
                "sources": citations,
                "tools_used": [],
                "model": chosen_model,
                "runtime": "OROS",
                "error": error or "Ollama indisponível",
                "latency_ms": int((time.perf_counter() - started) * 1000),
            }
        return {
            "ack": ack_text or "",
            "answer": polish_oros_answer(answer),
            "steps": [{"label": "Fallback Hugging Face", "detail": "Ollama offline; resposta obtida via fallback."}],
            "sources": citations,
            "tools_used": [],
            "model": os.getenv("HF_MODEL", "meta-llama/Llama-3.2-3B-Instruct"),
            "runtime": "fallback-hf",
            "error": None,
            "latency_ms": int((time.perf_counter() - started) * 1000),
        }

    steps.append({"label": "Processando", "detail": "Analisando sua solicitação..."})
    _emit("step", steps[-1])

    guardian = Guardian()

    def _guardian_gate(tool_name: str, args: dict[str, Any]) -> bool:
        if tool_name in {"run_shell", "code_with_antigravity", "vault_write_note", "open_or_focus"}:
            action_desc = f"{tool_name} {args.get('command') or args.get('prompt') or args.get('path') or args.get('url') or ''}".strip()
            resource = str(args.get("working_dir") or args.get("project_path") or args.get("path") or args.get("url") or "")
            auth = guardian.authorize(action_desc, resource)
            if not auth["allowed"]:
                pending_approvals.append(auth)
                steps.append({
                    "label": "Guardian Gate",
                    "detail": f"Ação de risco nível {auth['risk_level']} aguarda aprovação ({auth['id'][:8]}).",
                })
                _emit("approval_required", {"approval": auth, "tool": tool_name})
                return False
        return True

    live_grounding, grounded_tools = _gather_live_grounding(normalized_question, on_event=on_event)
    tools_used.extend(grounded_tools)

    all_tools = build_oros_tools()
    selected_tools = select_tools_for_query(normalized_question, all_tools)
    if research_sources and research_retrieve_callback is not None:
        selected_tools.append(ResearchDocumentsTool(research_retrieve_callback))
    # Remove read-only tools whose live output is already grounded in <dados_reais_ao_vivo>
    # so the local 3B/4B model answers accurately in 1 fast turn instead of wasting tool loops.
    grounded_names = {t["name"] for t in grounded_tools}
    if any(kw in normalized_question.casefold() for kw in ("hora", "horas", "data", "dia ", "hoje", "semana", "relógio")):
        grounded_names.add("get_current_time")
    tools = [t for t in selected_tools if t.spec.name not in grounded_names]

    system_prompt = _build_system_prompt(
        voice_mode=voice_mode,
        rag_sources=sources,
        live_grounding=live_grounding,
        active_tools=tools,
        research_sources=research_sources,
        research_semantics=research_semantics,
    )

    # Garante que os componentes OROS estejam inicializados
    _ensure_oros_components()

    # Contexto da chamada para os wrappers de ferramenta (on_event, callbacks,
    # pending_approvals e steps são compartilhados por referência mutável)
    call_token = _current_call_ctx.set({
        "on_event": on_event,
        "research_search_callback": research_search_callback,
        "research_retrieve_callback": research_retrieve_callback,
        "pending_approvals": pending_approvals,
        "steps": steps,
        "turns": 0,
        "model_name": chosen_model,
        "temperature": 0.18 if tools else 0.32,
        "max_tokens": 320 if voice_mode else 700,
    })

    # Converte histórico para ModelMessage
    model_messages = _history_to_model_messages(history or [])

    # Nomes das ferramentas habilitadas para o CognitiveEngine
    enabled_tools = [t.spec.name for t in tools]
    if research_sources and research_retrieve_callback is not None:
        enabled_tools.append("research_documents")

    error: str | None = None
    answer = ""
    usage: dict[str, Any] = {}
    turns = 1

    try:
        cog_result = _cognitive_engine.answer(
            normalized_question,
            history=model_messages,
            context=[ContextItem(kind="legacy_chat", source="legacy_chat", content=system_prompt, priority=1.0)],
            enabled_tools=enabled_tools,
            max_tool_rounds=4,  # max_turns=5 -> 4 rodadas de tool + 1 resposta final
        )
        answer = (cog_result.answer or "").strip()
        # Constrói tools_used a partir das observações do CognitiveEngine
        for obs in cog_result.observations:
            tools_used.append({
                "name": obs.name,
                "ok": bool(obs.allowed and obs.status == "completed"),
                "status": obs.status,
                "error": obs.error,
            })
        failed = [obs for obs in cog_result.observations if obs.status == "failed"]
        if failed and not any(obs.name in answer for obs in failed):
            answer = f"{answer}\n\nA ferramenta {failed[0].name} falhou: {failed[0].error or 'execução não concluída'}.".strip()
        usage = {}
        turns = max(1, (_current_call_ctx.get() or {}).get("turns", 1))
    except Exception as exc:
        # Graceful fallback to direct Ollama /api/chat without tools if a model
        # does not support function calling (e.g., deepseek-r1:1.5b) or the tool
        # loop limit is exceeded (CognitiveEngine raises AssertionError).
        fallback_prompt = _fallback_prompt()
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
    answer = polish_oros_answer(answer)

    latency_ms = int((time.perf_counter() - started) * 1000)
    steps.append({
        "label": "Resposta concluída",
        "detail": f"{turns} turno(s), {len(tools_used)} ferramenta(s), {latency_ms} ms.",
    })

    payload = {
        "ack": ack_text or "",
        "answer": answer,
        "steps": steps,
        "sources": ([
            {"title": s["title"], "path": s["url"], "url": s["url"],
             "source": s.get("source", "research"), "score": s.get("score", 0)}
            for s in research_sources
        ] + [c for c in citations if not c.get("source")]),
        "tools_used": tools_used,
        "pending_approvals": pending_approvals,
        "model": chosen_model,
        "runtime": "OROS",
        "turns": turns,
        "usage": usage,
        "latency_ms": latency_ms,
        "error": error,
    }
    _emit("done", payload)
    return payload
