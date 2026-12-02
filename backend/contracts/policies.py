"""Permission and execution policy contracts (Section 3.1 & 13)."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import Field, field_validator

from .common import BaseContract

_PERMISSION_RANK: dict[str, int] = {
    "P0": 0,
    "P1": 1,
    "P2": 2,
    "P3": 3,
    "P4": 4,
}


class PermissionLevel(str, Enum):
    """Five-tier operational risk/permission taxonomy."""

    P0 = "P0"  # Leitura e observação
    P1 = "P1"  # Operações locais reversíveis e de baixo risco
    P2 = "P2"  # Alterações com impacto controlado
    P3 = "P3"  # Operações sensíveis que exigem aprovação
    P4 = "P4"  # Operações críticas, restritas ou proibidas por política

    @property
    def rank(self) -> int:
        return _PERMISSION_RANK[self.value]

    def __lt__(self, other: object) -> bool:
        if isinstance(other, PermissionLevel):
            return self.rank < other.rank
        return NotImplemented

    def __le__(self, other: object) -> bool:
        if isinstance(other, PermissionLevel):
            return self.rank <= other.rank
        return NotImplemented

    def __gt__(self, other: object) -> bool:
        if isinstance(other, PermissionLevel):
            return self.rank > other.rank
        return NotImplemented

    def __ge__(self, other: object) -> bool:
        if isinstance(other, PermissionLevel):
            return self.rank >= other.rank
        return NotImplemented


class AutonomyLevel(str, Enum):
    """Domain autonomy modes (Section 8.3)."""

    OBSERVER = "observer"
    COLLABORATOR = "collaborator"
    AUTONOMOUS = "autonomous"


class ExecutionPolicy(BaseContract):
    """Permissions and execution limits enforced outside the model."""

    domain: str = Field(min_length=1)
    autonomy_level: AutonomyLevel = AutonomyLevel.COLLABORATOR
    max_auto_permission: PermissionLevel = PermissionLevel.P1
    require_approval_levels: list[PermissionLevel] = Field(
        default_factory=lambda: [PermissionLevel.P3]
    )
    blocked_levels: list[PermissionLevel] = Field(
        default_factory=lambda: [PermissionLevel.P4]
    )
    allowed_paths: list[str] = Field(default_factory=list)
    blocked_patterns: list[str] = Field(default_factory=list)
    allow_model_self_grant: Literal[False] = False
    max_timeout_seconds: int = Field(default=60, ge=1, le=3600)

    @field_validator("max_auto_permission")
    @classmethod
    def _disallow_sensitive_auto_grant(cls, value: PermissionLevel) -> PermissionLevel:
        if value in (PermissionLevel.P3, PermissionLevel.P4):
            raise ValueError("max_auto_permission cannot be P3 or P4")
        return value
