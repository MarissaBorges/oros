"""SQLite repository implementations and factory."""

from __future__ import annotations

from ..database import SQLiteDatabase
from .base import (
    ConfigRepositoryProtocol,
    ConversationRepositoryProtocol,
    EventRepositoryProtocol,
    EvidenceRepositoryProtocol,
    EvolutionProposalRepositoryProtocol,
    ExecutionLogRepositoryProtocol,
    FocusObjectiveRepositoryProtocol,
    PromptVersionRepositoryProtocol,
    RepositoryBundle,
    TaskRepositoryProtocol,
)
from .configs import SQLiteConfigRepository
from .conversations import SQLiteConversationRepository
from .events import SQLiteEventRepository
from .evidence import SQLiteEvidenceRepository
from .evolution import SQLiteEvolutionProposalRepository
from .evolution_changes import SQLiteEvolutionChangeSetRepository
from .execution_logs import SQLiteExecutionLogRepository
from .focus import SQLiteFocusObjectiveRepository
from .knowledge import SQLiteKnowledgeRepository
from .prompts import SQLitePromptVersionRepository
from .tasks import SQLiteTaskRepository


def create_sqlite_repositories(db: SQLiteDatabase) -> RepositoryBundle:
    """Instantiate all concrete SQLite repositories sharing one SQLiteDatabase."""
    return RepositoryBundle(
        conversations=SQLiteConversationRepository(db),
        evidences=SQLiteEvidenceRepository(db),
        tasks=SQLiteTaskRepository(db),
        events=SQLiteEventRepository(db),
        configs=SQLiteConfigRepository(db),
        prompts=SQLitePromptVersionRepository(db),
        focus=SQLiteFocusObjectiveRepository(db),
        evolution=SQLiteEvolutionProposalRepository(db),
        execution_logs=SQLiteExecutionLogRepository(db),
    )


__all__ = [
    "ConfigRepositoryProtocol",
    "ConversationRepositoryProtocol",
    "EventRepositoryProtocol",
    "EvidenceRepositoryProtocol",
    "EvolutionProposalRepositoryProtocol",
    "ExecutionLogRepositoryProtocol",
    "FocusObjectiveRepositoryProtocol",
    "PromptVersionRepositoryProtocol",
    "RepositoryBundle",
    "SQLiteConfigRepository",
    "SQLiteConversationRepository",
    "SQLiteEventRepository",
    "SQLiteEvidenceRepository",
    "SQLiteEvolutionChangeSetRepository",
    "SQLiteEvolutionProposalRepository",
    "SQLiteExecutionLogRepository",
    "SQLiteFocusObjectiveRepository",
    "SQLiteKnowledgeRepository",
    "SQLitePromptVersionRepository",
    "SQLiteTaskRepository",
    "TaskRepositoryProtocol",
    "create_sqlite_repositories",
]
