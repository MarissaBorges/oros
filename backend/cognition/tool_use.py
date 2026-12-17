"""Registered tool definitions routed through ExecutionGateway and policy controls."""

from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

from backend.contracts.common import make_id
from backend.contracts.policies import PermissionLevel
from backend.contracts.tools import (
    ToolCallRequest,
    ToolSpecSummary,
    validate_json_schema,
)
from backend.core.policy_manager import PolicyManager

if TYPE_CHECKING:
    from backend.security.execution_gateway import ExecutionGateway


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    parameters: dict[str, Any]
    domain: str
    permission: PermissionLevel
    handler: Callable[[dict[str, Any]], Any]
    specialist: str = "general"

    def schema(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


@dataclass(frozen=True)
class ToolObservation:
    name: str
    allowed: bool
    result: Any = None
    error: str | None = None
    status: str = "completed"
    action_ref: str | None = None
    approval_id: str | None = None
    evidence_id: str | None = None
    specialist: str | None = None
    call_id: str | None = None
    verification_status: str = "not_applicable"
    observed_effect: str | None = None


_READ_ONLY_TOOLS = frozenset({
    "get_current_time",
    "desktop_context",
    "list_projects",
    "memory_search",
    "research_documents",
    "web_search",
    "web_extract",
    "terminal_read",
    "system_health",
    "antigravity_inspect",
    "antigravity_plan",
})
_BROWSER_CLASSES = (
    "firefox", "chromium", "chrome", "google-chrome", "brave",
    "zen", "vivaldi", "opera", "librewolf", "epiphany", "thorium",
)


def _assess_tool_outcome(
    tool_name: str,
    args: dict[str, Any],
    raw: Any,
    *,
    before_windows: list[dict[str, Any]] | None = None,
) -> Any:
    """Convert raw tool output into an ActionOutcome without faking effect verification."""
    from backend.security.execution_gateway import ActionOutcome

    if isinstance(raw, ActionOutcome):
        return raw

    raw_str = raw if isinstance(raw, str) else json.dumps(raw, ensure_ascii=False, default=str)
    if not raw_str.strip():
        raw_str = "{}"
    parsed: Any = raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            parsed = raw

    if isinstance(parsed, dict):
        if parsed.get("ok") is False or parsed.get("success") is False:
            return ActionOutcome(
                success=False,
                observed_result=raw_str,
                goal_met=False,
                verification_status="failed",
                observed_effect=str(parsed.get("error") or parsed.get("stderr") or "Tool reported failure"),
            )
        rc = parsed.get("returncode")
        if rc is not None and rc != 0:
            return ActionOutcome(
                success=False,
                observed_result=raw_str,
                goal_met=False,
                verification_status="failed",
                observed_effect=f"Process exited with code {rc}",
            )

    if tool_name in ("open_or_focus", "desktop_execute"):
        try:
            from backend import desktop

            if args.get("url") or (isinstance(parsed, dict) and parsed.get("url")):
                time.sleep(0.35)
                wins = desktop.active_windows()
                browsers = [
                    w for w in wins
                    if any(b in str(w.get("class") or "").casefold() for b in _BROWSER_CLASSES)
                ]
                before_addrs = {w.get("address") for w in (before_windows or []) if w.get("address")}
                new_browsers = [w for w in browsers if w.get("address") and w.get("address") not in before_addrs]
                if new_browsers:
                    w = new_browsers[-1]
                    return ActionOutcome(
                        success=True,
                        observed_result=raw_str,
                        goal_met=True,
                        verification_status="verified",
                        observed_effect=f"New browser window opened: {w.get('class')} ({w.get('title')})",
                    )
                if browsers and not before_addrs:
                    w = browsers[-1]
                    return ActionOutcome(
                        success=True,
                        observed_result=raw_str,
                        goal_met=True,
                        verification_status="verified",
                        observed_effect=f"Browser window observed: {w.get('class')} ({w.get('title')})",
                    )
                return ActionOutcome(
                    success=True,
                    observed_result=raw_str,
                    goal_met=False,
                    verification_status="unverified",
                    observed_effect="No new browser window observed in desktop session after open_url",
                )
            if args.get("focus_window"):
                aw = desktop.run(["hyprctl", "-j", "activewindow"])
                if aw.get("ok"):
                    try:
                        active = json.loads(aw.get("stdout") or "{}")
                        target = str(args["focus_window"]).casefold()
                        hay = f"{active.get('class', '')} {active.get('title', '')}".casefold()
                        if target in hay:
                            return ActionOutcome(
                                success=True,
                                observed_result=raw_str,
                                goal_met=True,
                                verification_status="verified",
                                observed_effect=f"Focused window verified: {active.get('class')}",
                            )
                    except (json.JSONDecodeError, TypeError):
                        pass
                return ActionOutcome(
                    success=True,
                    observed_result=raw_str,
                    goal_met=False,
                    verification_status="unverified",
                    observed_effect="Could not verify active window focus change",
                )
            if isinstance(parsed, dict) and parsed.get("path"):
                exists = Path(str(parsed["path"])).is_file()
                return ActionOutcome(
                    success=exists,
                    observed_result=raw_str,
                    goal_met=exists,
                    verification_status="verified" if exists else "failed",
                    observed_effect=f"File {'exists' if exists else 'missing'}: {parsed['path']}",
                )
        except Exception:
            pass
        return ActionOutcome(
            success=True,
            observed_result=raw_str,
            goal_met=False,
            verification_status="unverified",
            observed_effect="Desktop effect could not be independently verified",
        )

    if tool_name in ("run_shell", "terminal_execute", "terminal_workspace", "terminal_sensitive"):
        if isinstance(parsed, dict) and (parsed.get("returncode") == 0 or parsed.get("ok") is True):
            return ActionOutcome(
                success=True,
                observed_result=raw_str,
                goal_met=True,
                verification_status="verified",
                observed_effect="Command exited with code 0",
            )

    if tool_name in ("vault_write_note", "code_with_antigravity", "antigravity_execute"):
        if isinstance(parsed, dict) and parsed.get("path"):
            p = Path(str(parsed["path"]))
            exists = p.is_file()
            content_ok = True
            if exists and tool_name == "vault_write_note" and args.get("content"):
                try:
                    content_ok = str(args["content"]) in p.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    content_ok = False
            verified = exists and content_ok
            return ActionOutcome(
                success=verified,
                observed_result=raw_str,
                goal_met=verified,
                verification_status="verified" if verified else "failed",
                observed_effect=(
                    f"File verified on disk: {parsed['path']}"
                    if verified
                    else f"File missing or content mismatch: {parsed['path']}"
                ),
            )
        return ActionOutcome(
            success=True,
            observed_result=raw_str,
            goal_met=False,
            verification_status="unverified",
            observed_effect=f"No independent effect verifier registered for {tool_name}",
        )

    return ActionOutcome(
        success=True,
        observed_result=raw_str,
        goal_met=True,
        verification_status="not_applicable",
    )


class ToolRegistry:
    """Thread-safe tool catalog enforcing ExecutionGateway mediation when attached."""

    def __init__(
        self,
        policy: PolicyManager,
        *,
        gateway: "ExecutionGateway | None" = None,
    ) -> None:
        self._policy = policy
        self._gateway = gateway
        self._lock = threading.RLock()
        self._definitions: dict[str, ToolDefinition] = {}

    @property
    def is_governed(self) -> bool:
        return self._gateway is not None

    def register(self, definition: ToolDefinition) -> None:
        if not definition.name.isidentifier():
            raise ValueError("Invalid or duplicate tool name")
        with self._lock:
            if definition.name in self._definitions:
                raise ValueError("Invalid or duplicate tool name")
            if self._gateway is not None:
                from backend.security.execution_gateway import ActionOutcome, RegisteredAction

                def _gateway_handler(args: dict[str, Any]) -> ActionOutcome:
                    before_wins = None
                    if definition.name in ("open_or_focus", "desktop_execute"):
                        try:
                            from backend import desktop

                            before_wins = desktop.active_windows()
                        except Exception:
                            before_wins = None
                    raw = definition.handler(args)
                    return _assess_tool_outcome(definition.name, args, raw, before_windows=before_wins)

                if not self._gateway.has_action(definition.name):
                    self._gateway.register(
                        RegisteredAction(
                            name=definition.name,
                            domain=definition.domain,
                            permission=definition.permission,
                            parameter_types={},
                            parameter_schema=definition.parameters,
                            specialist=definition.specialist,
                            description=definition.description,
                            handler=_gateway_handler,
                        )
                    )
            self._definitions[definition.name] = definition

    def schemas(self, names: list[str]) -> list[dict[str, Any]]:
        with self._lock:
            return [self._definitions[name].schema() for name in names]

    def schemas_for_specialist(self, specialist: str) -> list[dict[str, Any]]:
        with self._lock:
            return [
                defn.schema()
                for defn in self._definitions.values()
                if defn.specialist == specialist
            ]

    def list_tools(self, *, specialist: str | None = None) -> list[ToolSpecSummary]:
        with self._lock:
            items = list(self._definitions.values())
        return [
            ToolSpecSummary(
                name=defn.name,
                description=defn.description,
                domain=defn.domain,
                specialist=defn.specialist,
                permission=defn.permission,
                parameters=defn.parameters,
            )
            for defn in items
            if specialist is None or defn.specialist == specialist
        ]

    def execute(
        self,
        call: dict[str, Any] | ToolCallRequest,
        *,
        allowed_names: set[str],
        task_id: str | None = None,
        approval_id: str | None = None,
        specialist: str | None = None,
    ) -> ToolObservation:
        resolved_task = (task_id or "").strip() or make_id("tooltask")
        try:
            req = (
                call
                if isinstance(call, ToolCallRequest)
                else ToolCallRequest.from_provider_call(
                    call,
                    specialist=specialist,
                    task_id=resolved_task,
                    approval_id=approval_id,
                )
            )
            if req.task_id is None or req.specialist is None or req.approval_id is None:
                req = req.model_copy(
                    update={
                        "task_id": req.task_id or resolved_task,
                        "specialist": req.specialist or specialist,
                        "approval_id": req.approval_id or approval_id,
                    }
                )
        except (ValueError, TypeError) as exc:
            raw_name = str(((call or {}).get("function") or {}).get("name")) if isinstance(call, dict) else "invalid"
            if self._gateway is not None:
                rejected = self._gateway.record_rejected_call(
                    call_id=make_id("call"),
                    tool_name=raw_name,
                    task_id=resolved_task,
                    reason=f"Invalid tool call payload: {exc}",
                    specialist=specialist,
                )
                return ToolObservation(
                    raw_name,
                    False,
                    error="Invalid tool arguments",
                    status=rejected.status.value,
                    action_ref=rejected.action_ref,
                    specialist=specialist,
                    call_id=rejected.call_id,
                )
            return ToolObservation(raw_name, False, error="Invalid tool arguments", status="blocked")

        with self._lock:
            definition = self._definitions.get(req.tool_name)
        if req.tool_name not in allowed_names or definition is None:
            reason = "Tool not registered or not enabled"
            if self._gateway is not None:
                rejected = self._gateway.record_rejected_call(
                    call_id=req.call_id,
                    tool_name=req.tool_name,
                    task_id=resolved_task,
                    reason=reason,
                    specialist=req.specialist or (definition.specialist if definition else None),
                )
                return ToolObservation(
                    req.tool_name,
                    False,
                    error=reason,
                    status=rejected.status.value,
                    action_ref=rejected.action_ref,
                    specialist=rejected.specialist,
                    call_id=req.call_id,
                )
            return ToolObservation(req.tool_name, False, error=reason, status="blocked", call_id=req.call_id)

        effective_specialist = req.specialist or definition.specialist
        if req.specialist != effective_specialist:
            req = req.model_copy(update={"specialist": effective_specialist})

        if self._gateway is not None:
            gw_out = self._gateway.execute_tool_request(req)
            return ToolObservation(
                gw_out.tool_name,
                gw_out.allowed,
                result=gw_out.result,
                error=gw_out.error,
                status=gw_out.status.value,
                action_ref=gw_out.action_ref,
                approval_id=gw_out.approval_id,
                evidence_id=gw_out.evidence_id,
                specialist=gw_out.specialist,
                call_id=gw_out.call_id,
                verification_status=gw_out.verification_status,
                observed_effect=gw_out.observed_effect,
            )

        # Fallback path when ToolRegistry is used standalone without an ExecutionGateway:
        # strictly enforce P0-only and full JSON Schema parameter validation.
        if definition.permission != PermissionLevel.P0:
            return ToolObservation(
                req.tool_name,
                False,
                error="Use ExecutionGateway for actions above P0",
                status="blocked",
                specialist=effective_specialist,
                call_id=req.call_id,
            )
        errors = validate_json_schema(
            req.arguments, definition.parameters, reject_additional_by_default=True
        )
        if errors:
            return ToolObservation(
                req.tool_name,
                False,
                error="Invalid tool arguments",
                status="blocked",
                specialist=effective_specialist,
                call_id=req.call_id,
            )
        decision = self._policy.evaluate(
            definition.domain, definition.permission, req.tool_name
        )
        if not decision.allowed:
            return ToolObservation(
                req.tool_name,
                False,
                error=decision.reason,
                status="blocked",
                specialist=effective_specialist,
                call_id=req.call_id,
            )
        try:
            return ToolObservation(
                req.tool_name,
                True,
                result=definition.handler(req.arguments),
                status="completed",
                specialist=effective_specialist,
                call_id=req.call_id,
            )
        except Exception as exc:
            return ToolObservation(
                req.tool_name,
                False,
                error=f"Tool failed: {type(exc).__name__}",
                status="failed",
                specialist=effective_specialist,
                call_id=req.call_id,
                verification_status="failed",
            )
