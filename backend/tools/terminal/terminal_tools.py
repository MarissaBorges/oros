"""Gateway-registered terminal tools stratified by permission level (OROS-F25)."""

from __future__ import annotations

from typing import Any, Callable

from backend.cognition.tool_use import ToolDefinition, ToolRegistry
from backend.contracts.policies import PermissionLevel
from backend.security.execution_gateway import ActionOutcome

from .command_executor import CommandExecutor, CommandRequest

TERMINAL_COMMAND_PARAMETERS: dict[str, Any] = {
    "type": "object",
    "properties": {
        "command": {"type": "string", "minLength": 1, "maxLength": 64},
        "args": {
            "type": "array",
            "items": {"type": "string", "maxLength": 1000},
            "maxItems": 64,
        },
        "working_dir": {"type": "string", "minLength": 1, "maxLength": 1000},
        "timeout_seconds": {"type": "number", "minimum": 0.1, "maximum": 300.0},
        "max_output_bytes": {"type": "integer", "minimum": 256, "maximum": 262144},
    },
    "required": ["command"],
    "additionalProperties": False,
}


def build_terminal_tool_handler(
    executor: CommandExecutor,
    *,
    max_allowed_permission: PermissionLevel,
) -> Callable[[dict[str, Any]], ActionOutcome]:
    """Build an ExecutionGateway handler capping execution at ``max_allowed_permission``."""

    def _handle(args: dict[str, Any]) -> ActionOutcome:
        req = CommandRequest.model_validate(args)
        result = executor.execute(
            req, max_allowed_permission=max_allowed_permission
        )
        return ActionOutcome(
            success=result.ok,
            observed_result=result.model_dump_json(),
            goal_met=result.ok,
        )

    return _handle


def register_terminal_tools(
    tool_registry: ToolRegistry,
    executor: CommandExecutor,
) -> tuple[str, ...]:
    """Register P0..P3 terminal tools on ``tool_registry`` (and its ExecutionGateway)."""
    specs = (
        (
            "terminal_read",
            "Execute an allowlisted read-only/diagnostic terminal command inside allowed_shell_dirs (P0).",
            "diagnostics",
            PermissionLevel.P0,
        ),
        (
            "terminal_workspace",
            "Execute a controlled workspace terminal command or local Python script (P1).",
            "terminal_workspace",
            PermissionLevel.P1,
        ),
        (
            "terminal_execute",
            "Execute a mutating workspace shell command requiring P2 shell policy/approval.",
            "shell",
            PermissionLevel.P2,
        ),
        (
            "terminal_sensitive",
            "Execute a destructive file operation (e.g. rm) requiring explicit P3 approval.",
            "files_delete",
            PermissionLevel.P3,
        ),
    )
    existing = {spec.name for spec in tool_registry.list_tools()}
    registered_names: list[str] = []
    for name, description, domain, permission in specs:
        registered_names.append(name)
        if name in existing:
            continue
        tool_registry.register(
            ToolDefinition(
                name=name,
                description=description,
                parameters=TERMINAL_COMMAND_PARAMETERS,
                domain=domain,
                permission=permission,
                specialist="terminal",
                handler=build_terminal_tool_handler(
                    executor, max_allowed_permission=permission
                ),
            )
        )
    return tuple(registered_names)
