"""Gateway-registered Antigravity CLI tools with strict JSON schemas (OROS-F26)."""

from __future__ import annotations

import json
from typing import Any, Callable

from backend.cognition.tool_use import ToolDefinition, ToolRegistry
from backend.contracts.policies import PermissionLevel
from backend.security.execution_gateway import ActionOutcome

from .adapter import AntigravityAdapter, AntigravityTaskRequest

ANTIGRAVITY_INSPECT_PARAMETERS: dict[str, Any] = {
    "type": "object",
    "properties": {
        "force": {"type": "boolean"},
        "include_sessions": {"type": "boolean"},
    },
    "additionalProperties": False,
}

ANTIGRAVITY_TASK_PARAMETERS: dict[str, Any] = {
    "type": "object",
    "properties": {
        "prompt": {"type": "string", "minLength": 1, "maxLength": 16000},
        "project_dir": {"type": "string", "minLength": 1, "maxLength": 1000},
        "mode": {"type": "string", "enum": ["plan", "accept-edits", "auto"]},
        "output_format": {"type": "string", "enum": ["json", "text", "stream-json"]},
        "conversation_id": {"type": "string", "minLength": 1, "maxLength": 128},
        "session_id": {"type": "string", "minLength": 1, "maxLength": 128},
        "model": {"type": "string", "minLength": 1, "maxLength": 120},
        "agent": {"type": "string", "minLength": 1, "maxLength": 120},
        "effort": {"type": "string", "enum": ["low", "medium", "high", "xhigh", "max"]},
        "sandbox": {"type": "boolean"},
        "disable_slash_commands": {"type": "boolean"},
        "timeout_seconds": {"type": "number", "minimum": 0.1, "maximum": 900.0},
        "max_output_bytes": {"type": "integer", "minimum": 512, "maximum": 524288},
        "extra_dirs": {
            "type": "array",
            "items": {"type": "string", "minLength": 1, "maxLength": 1000},
            "maxItems": 8,
        },
    },
    "required": ["prompt", "project_dir"],
    "additionalProperties": False,
}


def build_antigravity_inspect_handler(
    adapter: AntigravityAdapter,
) -> Callable[[dict[str, Any]], ActionOutcome]:
    def _handle(args: dict[str, Any]) -> ActionOutcome:
        caps = adapter.inspect_capabilities(force=bool(args.get("force", False)))
        payload: dict[str, Any] = {"capabilities": caps.model_dump(mode="json")}
        if args.get("include_sessions"):
            payload["sessions"] = [s.model_dump(mode="json") for s in adapter.list_sessions()]
        return ActionOutcome(
            success=caps.available,
            observed_result=json.dumps(payload, ensure_ascii=False),
            goal_met=caps.available,
        )

    return _handle


def build_antigravity_task_handler(
    adapter: AntigravityAdapter,
    *,
    allowed_modes: set[str],
) -> Callable[[dict[str, Any]], ActionOutcome]:
    def _handle(args: dict[str, Any]) -> ActionOutcome:
        req = AntigravityTaskRequest.model_validate(args)
        result = adapter.execute_direct(req, allowed_modes=allowed_modes)
        return ActionOutcome(
            success=result.ok,
            observed_result=result.model_dump_json(),
            goal_met=result.ok,
        )

    return _handle


def register_antigravity_tools(
    tool_registry: ToolRegistry,
    adapter: AntigravityAdapter,
) -> tuple[str, ...]:
    """Register ``antigravity_inspect``, ``antigravity_plan``, and ``antigravity_execute``."""
    specs = (
        (
            "antigravity_inspect",
            "Inspect installed Antigravity CLI (agy) capabilities and tracked sessions (P0).",
            ANTIGRAVITY_INSPECT_PARAMETERS,
            "diagnostics",
            PermissionLevel.P0,
            build_antigravity_inspect_handler(adapter),
        ),
        (
            "antigravity_plan",
            "Run Antigravity CLI in read/plan mode inside an allowlisted directory with sandbox enabled (P1).",
            ANTIGRAVITY_TASK_PARAMETERS,
            "terminal_workspace",
            PermissionLevel.P1,
            build_antigravity_task_handler(adapter, allowed_modes={"plan"}),
        ),
        (
            "antigravity_execute",
            "Run Antigravity CLI in code-editing modes (accept-edits/auto) requiring P2 approval (P2).",
            ANTIGRAVITY_TASK_PARAMETERS,
            "shell",
            PermissionLevel.P2,
            build_antigravity_task_handler(
                adapter, allowed_modes={"plan", "accept-edits", "auto"}
            ),
        ),
    )
    existing = {spec.name for spec in tool_registry.list_tools()}
    names: list[str] = []
    for name, description, parameters, domain, permission, handler in specs:
        names.append(name)
        if name in existing:
            continue
        tool_registry.register(
            ToolDefinition(
                name=name,
                description=description,
                parameters=parameters,
                domain=domain,
                permission=permission,
                specialist="antigravity",
                handler=handler,
            )
        )
    return tuple(names)
