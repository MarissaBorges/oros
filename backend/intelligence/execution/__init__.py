"""Execution Manager: ID único de execução e ciclo de vida de cada solicitação.

Estados: CREATED -> RUNNING -> STREAMING -> COMPLETED
Alternativos: FAILED, RECOVERING, CANCELLED.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

from backend.contracts.common import make_id, utc_now


class ExecutionState(str):
    CREATED = "created"
    RUNNING = "running"
    STREAMING = "streaming"
    COMPLETED = "completed"
    FAILED = "failed"
    RECOVERING = "recovering"
    CANCELLED = "cancelled"


@dataclass
class ExecutionRecord:
    execution_id: str
    session_id: str
    request_id: str
    state: str = ExecutionState.CREATED
    provider_id: Optional[str] = None
    model_name: Optional[str] = None
    created_at: str = field(default_factory=utc_now().isoformat)
    updated_at: str = field(default_factory=utc_now().isoformat)
    completed_at: Optional[str] = None
    error: Optional[str] = None
    fragments_delivered: int = 0


class ExecutionManager:
    """Gerencia o ciclo de vida de execuções, permitindo recuperação controlada."""

    def __init__(self) -> None:
        self._executions: dict[str, ExecutionRecord] = {}

    def create(
        self,
        session_id: str,
        request_id: Optional[str] = None,
        provider_id: Optional[str] = None,
        model_name: Optional[str] = None,
    ) -> ExecutionRecord:
        exec_id = make_id("exec")
        record = ExecutionRecord(
            execution_id=exec_id,
            session_id=session_id,
            request_id=request_id or make_id("req"),
            provider_id=provider_id,
            model_name=model_name,
        )
        self._executions[exec_id] = record
        return record

    def get(self, execution_id: str) -> Optional[ExecutionRecord]:
        return self._executions.get(execution_id)

    def transition(self, execution_id: str, new_state: str, **patch) -> Optional[ExecutionRecord]:
        record = self._executions.get(execution_id)
        if record is None:
            return None
        record.state = new_state
        record.updated_at = utc_now().isoformat()
        for key, value in patch.items():
            if hasattr(record, key):
                setattr(record, key, value)
        if new_state == ExecutionState.COMPLETED:
            record.completed_at = utc_now().isoformat()
        return record

    def increment_fragments(self, execution_id: str) -> Optional[ExecutionRecord]:
        record = self._executions.get(execution_id)
        if record is None:
            return None
        record.fragments_delivered += 1
        record.updated_at = utc_now().isoformat()
        return record

    def list_by_session(self, session_id: str) -> list[ExecutionRecord]:
        return [
            r for r in self._executions.values() if r.session_id == session_id
        ]
