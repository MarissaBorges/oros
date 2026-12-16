"""Repository protocols and dependency bundle for persistence abstraction."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol

from backend.contracts.events import Event
from backend.contracts.evidence import Evidence
from backend.contracts.evolution import EvolutionProposal, EvolutionStatus
from backend.contracts.focus import FocusObjective
from backend.contracts.tasks import Task, TaskState


class ConversationRepositoryProtocol(Protocol):
    def create_session(
        self, title: str, *, session_id: str | None = None, metadata: dict[str, Any] | None = None
    ) -> dict[str, Any]: ...

    def get_session(self, session_id: str) -> dict[str, Any] | None: ...

    def list_sessions(self, *, limit: int = 50) -> list[dict[str, Any]]: ...

    def add_message(
        self,
        session_id: str,
        role: str,
        content: str,
        *,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]: ...

    def get_messages(self, session_id: str, *, limit: int = 100) -> list[dict[str, Any]]: ...


class EvidenceRepositoryProtocol(Protocol):
    def add(self, evidence: Evidence) -> Evidence: ...

    def get(self, evidence_id: str) -> Evidence | None: ...

    def list_by_task(self, task_id: str) -> list[Evidence]: ...

    def list_by_action(self, action_ref: str) -> list[Evidence]: ...


class TaskRepositoryProtocol(Protocol):
    def save(self, task: Task) -> Task: ...

    def get(self, task_id: str) -> Task | None: ...

    def list_by_state(self, state: TaskState) -> list[Task]: ...

    def list_all(self, *, limit: int = 100) -> list[Task]: ...

    def list_recoverable(self) -> list[Task]: ...

    def update_metadata(self, task_id: str, patch: dict[str, Any]) -> Task: ...

    def transition_state(
        self,
        task_id: str,
        new_state: TaskState,
        *,
        reason: str = "",
        result: dict[str, Any] | None = None,
        expected_from_state: TaskState | None = None,
    ) -> Task: ...

    def state_history(self, task_id: str) -> list[dict[str, Any]]: ...


class EventRepositoryProtocol(Protocol):
    def append(self, event: Event) -> tuple[Event, bool]: ...

    def exists_idempotency_key(self, idempotency_key: str) -> bool: ...

    def get(self, event_id: str) -> Event | None: ...

    def list_events(
        self,
        *,
        event_type: str | None = None,
        task_id: str | None = None,
        correlation_id: str | None = None,
        since: datetime | None = None,
        limit: int = 200,
    ) -> list[Event]: ...


class ConfigRepositoryProtocol(Protocol):
    def set_override(
        self, key: str, value: Any, *, updated_by: str = "system"
    ) -> None: ...

    def get_override(self, key: str) -> Any | None: ...

    def list_overrides(self) -> dict[str, Any]: ...

    def delete_override(self, key: str) -> bool: ...


class PromptVersionRepositoryProtocol(Protocol):
    def save_version(
        self,
        *,
        prompt_name: str,
        version: str,
        content: str,
        origin: str,
        justification: str = "",
        tests_run: list[str] | None = None,
        evaluation_result: dict[str, Any] | None = None,
        active: bool = False,
        version_id: str | None = None,
    ) -> dict[str, Any]: ...

    def get_active(self, prompt_name: str) -> dict[str, Any] | None: ...

    def list_versions(self, prompt_name: str) -> list[dict[str, Any]]: ...

    def activate_version(self, prompt_name: str, version: str) -> dict[str, Any]: ...

    def deactivate_all(self, prompt_name: str) -> None: ...


class FocusObjectiveRepositoryProtocol(Protocol):
    def save(self, objective: FocusObjective) -> FocusObjective: ...

    def get(self, objective_id: str) -> FocusObjective | None: ...

    def list_active(self) -> list[FocusObjective]: ...

    def list_all(self) -> list[FocusObjective]: ...


class EvolutionProposalRepositoryProtocol(Protocol):
    def save(self, proposal: EvolutionProposal) -> EvolutionProposal: ...

    def get(self, proposal_id: str) -> EvolutionProposal | None: ...

    def list_by_status(self, status: EvolutionStatus) -> list[EvolutionProposal]: ...

    def list_all(self) -> list[EvolutionProposal]: ...


class ExecutionLogRepositoryProtocol(Protocol):
    def record(
        self,
        *,
        component: str,
        action: str,
        status: str,
        task_id: str | None = None,
        correlation_id: str | None = None,
        details: dict[str, Any] | None = None,
        log_id: str | None = None,
    ) -> dict[str, Any]: ...

    def list_by_task(self, task_id: str) -> list[dict[str, Any]]: ...

    def list_by_correlation(self, correlation_id: str) -> list[dict[str, Any]]: ...

    def list_recent(self, *, limit: int = 100) -> list[dict[str, Any]]: ...


@dataclass(frozen=True)
class RepositoryBundle:
    """All persistence repositories injected into ApplicationContext."""

    conversations: ConversationRepositoryProtocol
    evidences: EvidenceRepositoryProtocol
    tasks: TaskRepositoryProtocol
    events: EventRepositoryProtocol
    configs: ConfigRepositoryProtocol
    prompts: PromptVersionRepositoryProtocol
    focus: FocusObjectiveRepositoryProtocol
    evolution: EvolutionProposalRepositoryProtocol
    execution_logs: ExecutionLogRepositoryProtocol
