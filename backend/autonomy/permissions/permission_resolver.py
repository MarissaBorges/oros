"""Resolve action impact and domain autonomy outside the model."""

from __future__ import annotations

from backend.contracts.policies import PermissionLevel
from backend.core.policy_manager import PolicyDecision, PolicyManager

_DOMAIN_FLOORS = {
    "packages": PermissionLevel.P3,
    "files_delete": PermissionLevel.P3,
    "security": PermissionLevel.P3,
    "shell": PermissionLevel.P2,
}


class PermissionManager:
    def __init__(self, policy: PolicyManager) -> None:
        self._policy = policy

    def classify(self, domain: str, registered_level: PermissionLevel) -> PermissionLevel:
        floor = _DOMAIN_FLOORS.get(domain, PermissionLevel.P0)
        return max(registered_level, floor)

    def evaluate(self, domain: str, level: PermissionLevel, action: str, *, approved: bool = False) -> PolicyDecision:
        effective = self.classify(domain, level)
        return self._policy.evaluate(domain, effective, action, explicit_approval=approved)
