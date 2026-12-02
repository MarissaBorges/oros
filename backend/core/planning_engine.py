"""Planning engine abstraction and initial foundation implementation."""

from __future__ import annotations

from typing import Any, Protocol

from backend.contracts.policies import PermissionLevel
from backend.contracts.tasks import Task


class PlanningEngine(Protocol):
    def build_task(
        self,
        description: str,
        *,
        origin: str,
        priority: int = 3,
        required_permissions: list[PermissionLevel] | None = None,
        session_id: str | None = None,
        correlation_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> Task: ...


class BasicPlanningEngine:
    """Creates validated executable Task contracts from high-level goals."""

    def build_task(
        self,
        description: str,
        *,
        origin: str,
        priority: int = 3,
        required_permissions: list[PermissionLevel] | None = None,
        session_id: str | None = None,
        correlation_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> Task:
        return Task(
            description=description,
            origin=origin,
            priority=priority,
            required_permissions=required_permissions or [PermissionLevel.P0],
            session_id=session_id,
            correlation_id=correlation_id,
            metadata=dict(metadata or {}),
        )
