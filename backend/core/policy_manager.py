"""Permission policy resolution and enforcement outside the LLM (Section 13)."""

from __future__ import annotations

import json
from dataclasses import dataclass

from backend.config.config_manager import ConfigManager
from backend.contracts.events import Event, StandardEventType
from backend.contracts.policies import AutonomyLevel, ExecutionPolicy, PermissionLevel
from backend.security.command_policy import bare_executable, match_command_rule, split_command_tokens

from .event_bus import EventBus
from .protocols import LoggerProtocol


@dataclass(frozen=True)
class PolicyDecision:
    """Deterministic authorization outcome for an operational action."""

    allowed: bool
    requires_approval: bool
    blocked: bool
    domain: str
    level: PermissionLevel
    reason: str


class PolicyManager:
    """Resolves domain policies and prevents model self-escalation."""

    def __init__(
        self,
        config_manager: ConfigManager,
        event_bus: EventBus | None = None,
        logger: LoggerProtocol | None = None,
    ) -> None:
        self._config_manager = config_manager
        self._event_bus = event_bus
        self._logger = logger

    def resolve_policy(self, domain: str) -> ExecutionPolicy:
        cfg = self._config_manager.get()
        autonomy_level = cfg.autonomy.domain_levels.get(
            domain, cfg.autonomy.default_level
        )
        max_auto = (
            PermissionLevel.P0
            if autonomy_level == AutonomyLevel.OBSERVER
            else cfg.permissions.default_max_auto
        )
        return ExecutionPolicy(
            domain=domain,
            autonomy_level=autonomy_level,
            max_auto_permission=max_auto,
            allowed_paths=list(
                cfg.permissions.allowed_project_dirs + cfg.permissions.allowed_shell_dirs
            ),
            blocked_patterns=list(cfg.permissions.blocked_shell_patterns),
            max_timeout_seconds=cfg.execution.default_timeout_seconds,
        )

    def _emit_decision(self, decision: PolicyDecision, action: str) -> None:
        if self._logger is not None:
            self._logger.info(
                "policy.decision",
                f"domain={decision.domain} level={decision.level.value} allowed={decision.allowed}",
                data={
                    "domain": decision.domain,
                    "level": decision.level.value,
                    "allowed": decision.allowed,
                    "requires_approval": decision.requires_approval,
                    "blocked": decision.blocked,
                    "reason": decision.reason,
                    "action": action,
                },
            )
        if self._event_bus is not None:
            ev_type = (
                StandardEventType.POLICY_APPROVED
                if decision.allowed
                else StandardEventType.POLICY_DENIED
            )
            self._event_bus.publish(
                Event(
                    event_type=ev_type,
                    source="policy_manager",
                    payload={
                        "domain": decision.domain,
                        "level": decision.level.value,
                        "allowed": decision.allowed,
                        "requires_approval": decision.requires_approval,
                        "blocked": decision.blocked,
                        "reason": decision.reason,
                    },
                )
            )

    def evaluate(
        self,
        domain: str,
        level: PermissionLevel,
        action: str,
        *,
        explicit_approval: bool = False,
        model_self_grant_requested: bool = False,
    ) -> PolicyDecision:
        if model_self_grant_requested:
            decision = PolicyDecision(
                allowed=False,
                requires_approval=False,
                blocked=True,
                domain=domain,
                level=level,
                reason="Model cannot grant permissions to itself",
            )
            self._emit_decision(decision, action)
            return decision

        policy = self.resolve_policy(domain)

        if level in policy.blocked_levels or level == PermissionLevel.P4:
            decision = PolicyDecision(
                allowed=False,
                requires_approval=False,
                blocked=True,
                domain=domain,
                level=level,
                reason=f"Permission level {level.value} is blocked by policy",
            )
            self._emit_decision(decision, action)
            return decision

        folded_action = action.casefold()
        for pattern in policy.blocked_patterns:
            if pattern.casefold() in folded_action:
                decision = PolicyDecision(
                    allowed=False,
                    requires_approval=False,
                    blocked=True,
                    domain=domain,
                    level=level,
                    reason=f"Action matched blocked pattern '{pattern}'",
                )
                self._emit_decision(decision, action)
                return decision

        rule_mode = ""
        rule_id = ""
        cfg = self._config_manager.get()
        if cfg.permissions.command_rules and " " in action:
            action_name, raw_rest = action.split(" ", 1)
            if action_name in {"terminal_read", "terminal_workspace", "terminal_execute", "terminal_sensitive"}:
                try:
                    parsed_args = json.loads(raw_rest)
                except json.JSONDecodeError:
                    parsed_args = None
                if isinstance(parsed_args, dict) and parsed_args.get("command"):
                    bare = bare_executable(str(parsed_args["command"]))
                    cmd_args = [str(a) for a in (parsed_args.get("args") or ())]
                    wd = parsed_args.get("working_dir")
                    matched_rule, rule_mode = match_command_rule(
                        bare, cmd_args, str(wd) if wd else None, cfg.permissions.command_rules
                    )
                    rule_id = str(getattr(matched_rule, "id", "") or "")
            elif action_name == "run_shell":
                tokens = split_command_tokens(raw_rest)
                if tokens:
                    matched_rule, rule_mode = match_command_rule(
                        bare_executable(tokens[0]), tokens[1:], None, cfg.permissions.command_rules
                    )
                    rule_id = str(getattr(matched_rule, "id", "") or "")

        if rule_mode == "blocked":
            decision = PolicyDecision(
                allowed=False,
                requires_approval=False,
                blocked=True,
                domain=domain,
                level=level,
                reason=f"Blocked by Guard rule '{rule_id}'",
            )
            self._emit_decision(decision, action)
            return decision

        if rule_mode == "trusted" and level < PermissionLevel.P3 and domain != "files_delete":
            decision = PolicyDecision(
                allowed=True,
                requires_approval=False,
                blocked=False,
                domain=domain,
                level=level,
                reason=f"Authorized by trusted Guard rule '{rule_id}'",
            )
            self._emit_decision(decision, action)
            return decision

        needs_approval = (
            rule_mode == "require_approval"
            or level in policy.require_approval_levels
            or level > policy.max_auto_permission
        )
        if needs_approval:
            if explicit_approval:
                decision = PolicyDecision(
                    allowed=True,
                    requires_approval=True,
                    blocked=False,
                    domain=domain,
                    level=level,
                    reason="Explicit approval granted",
                )
            else:
                decision = PolicyDecision(
                    allowed=False,
                    requires_approval=True,
                    blocked=False,
                    domain=domain,
                    level=level,
                    reason=f"Level {level.value} exceeds automatic limit {policy.max_auto_permission.value}",
                )
            self._emit_decision(decision, action)
            return decision

        decision = PolicyDecision(
            allowed=True,
            requires_approval=False,
            blocked=False,
            domain=domain,
            level=level,
            reason=f"Permitted under {policy.autonomy_level.value} policy",
        )
        self._emit_decision(decision, action)
        return decision
