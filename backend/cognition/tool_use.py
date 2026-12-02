"""Registered tool execution with a mandatory policy decision outside the model."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Callable

from backend.contracts.policies import PermissionLevel
from backend.core.policy_manager import PolicyManager


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    parameters: dict[str, Any]
    domain: str
    permission: PermissionLevel
    handler: Callable[[dict[str, Any]], Any]

    def schema(self) -> dict[str, Any]:
        return {"type": "function", "function": {
            "name": self.name, "description": self.description, "parameters": self.parameters,
        }}


@dataclass(frozen=True)
class ToolObservation:
    name: str
    allowed: bool
    result: Any = None
    error: str | None = None


class ToolRegistry:
    def __init__(self, policy: PolicyManager) -> None:
        self._policy = policy
        self._definitions: dict[str, ToolDefinition] = {}

    def register(self, definition: ToolDefinition) -> None:
        if not definition.name.isidentifier() or definition.name in self._definitions:
            raise ValueError("Invalid or duplicate tool name")
        self._definitions[definition.name] = definition

    def schemas(self, names: list[str]) -> list[dict[str, Any]]:
        return [self._definitions[name].schema() for name in names]

    def execute(self, call: dict[str, Any], *, allowed_names: set[str]) -> ToolObservation:
        function = call.get("function") or {}
        name = function.get("name")
        if not isinstance(name, str) or name not in allowed_names or name not in self._definitions:
            return ToolObservation(str(name), False, error="Tool not registered or not enabled")
        definition = self._definitions[name]
        if definition.permission != PermissionLevel.P0:
            return ToolObservation(name, False, error="Use ExecutionGateway for actions above P0")
        raw = function.get("arguments", {})
        try:
            args = json.loads(raw) if isinstance(raw, str) else raw
            if not isinstance(args, dict):
                raise ValueError("Arguments must be an object")
            properties = definition.parameters.get("properties", {})
            required = definition.parameters.get("required", [])
            if any(key not in properties for key in args) or any(key not in args for key in required):
                raise ValueError("Arguments do not match registered tool schema")
            python_types = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "object": dict, "array": list}
            for key, value in args.items():
                rule = properties[key]
                expected = python_types.get(rule.get("type"))
                if expected is None or not isinstance(value, expected):
                    raise ValueError("Invalid argument type")
                if isinstance(value, bool) and rule.get("type") in ("integer", "number"):
                    raise ValueError("Boolean is not numeric")
                if "enum" in rule and value not in rule["enum"]:
                    raise ValueError("Invalid argument value")
        except (ValueError, TypeError):
            return ToolObservation(name, False, error="Invalid tool arguments")
        decision = self._policy.evaluate(
            definition.domain, definition.permission, name,
        )
        if not decision.allowed:
            return ToolObservation(name, False, error=decision.reason)
        try:
            return ToolObservation(name, True, result=definition.handler(args))
        except Exception as exc:
            return ToolObservation(name, True, error=f"Tool failed: {type(exc).__name__}")
