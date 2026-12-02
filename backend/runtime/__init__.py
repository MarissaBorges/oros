"""Dual-stream Conversational & Background Execution Runtime (Fase 1.2)."""

from __future__ import annotations

from .background import (
    BackgroundExecutionRuntime,
    BackgroundWorker,
    CancellationManager,
    CancellationToken,
    JobQueue,
    ProgressReporter,
    QueuedJob,
    ResourceManager,
    ResourceRequest,
    ResourceSnapshot,
    TaskCancelledError,
    TaskExecutionContext,
    TaskHandler,
    TaskScheduler,
    TaskSupervisor,
    default_linux_probe,
)
from .conversation import (
    ConversationManager,
    ConversationTurnResult,
    ConversationalRuntime,
    DirectResponder,
    NotificationManager,
    ResponseHandler,
    RuntimeNotification,
)

__all__ = [
    "BackgroundExecutionRuntime",
    "BackgroundWorker",
    "CancellationManager",
    "CancellationToken",
    "ConversationManager",
    "ConversationTurnResult",
    "ConversationalRuntime",
    "DirectResponder",
    "JobQueue",
    "NotificationManager",
    "ProgressReporter",
    "QueuedJob",
    "ResourceManager",
    "ResourceRequest",
    "ResourceSnapshot",
    "ResponseHandler",
    "RuntimeNotification",
    "TaskCancelledError",
    "TaskExecutionContext",
    "TaskHandler",
    "TaskScheduler",
    "TaskSupervisor",
    "default_linux_probe",
]
