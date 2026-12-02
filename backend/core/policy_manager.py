"""Permission policy resolution and enforcement outside the LLM (Section 13)."""

from __future__ import annotations

from dataclasses import dataclass

from backend.config.config_manager import ConfigManager
from backend.contracts.events import Event, StandardEventType
from backend.contracts.policies import AutonomyLevel, ExecutionPolicy, PermissionLevel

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

        needs_approval = (
            level in policy.require_approval_levels or level > policy.max_auto_permission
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
