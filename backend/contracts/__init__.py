"""Typed Pydantic v2 contract layer for O.R.O.S. inter-module communication."""

from __future__ import annotations

from .common import BaseContract, make_id, utc_now
from .events import Event, StandardEventType
from .evidence import Evidence, EvidenceType
from .evolution import EvolutionCategory, EvolutionProposal, EvolutionStatus
from .focus import FocusObjective, FocusStatus, FocusStep
from .initiative import InitiativeProposal
from .models import (
    CloudBudgetStatus,
    ModelCatalogEntry,
    ModelMessage,
    ModelProfile,
    ModelRequest,
    ModelResponse,
    ModelUsage,
    ProviderHealth,
)
from .policies import AutonomyLevel, ExecutionPolicy, PermissionLevel
from .tasks import Task, TaskState
from .tools import (
    StructuredOutputValidation,
    ToolCallRequest,
    ToolCallStatus,
    ToolExecutionResult,
    ToolSpecSummary,
)
from .voice import (
    AsrEvent,
    AsrEventType,
    AsrSegment,
    AudioDeviceInfo,
    AudioFrame,
    LlmStreamChunk,
    QueueDropPolicy,
    StreamingMode,
    TtsAudioChunk,
    TtsEventType,
    TtsSegmentRequest,
    VoiceProfile,
    VoiceProfileStatus,
    VoiceProviderCapabilities,
    VoiceSessionMetricsSnapshot,
    VoiceSessionState,
    VoiceSessionStatus,
)

__all__ = [
    "AutonomyLevel",
    "BaseContract",
    "CloudBudgetStatus",
    "Event",
    "Evidence",
    "EvidenceType",
    "EvolutionCategory",
    "EvolutionProposal",
    "EvolutionStatus",
    "ExecutionPolicy",
    "FocusObjective",
    "FocusStatus",
    "FocusStep",
    "InitiativeProposal",
    "ModelCatalogEntry",
    "ModelMessage",
    "ModelProfile",
    "ModelRequest",
    "ModelResponse",
    "ModelUsage",
    "PermissionLevel",
    "ProviderHealth",
    "StandardEventType",
    "StructuredOutputValidation",
    "Task",
    "TaskState",
    "ToolCallRequest",
    "ToolCallStatus",
    "ToolExecutionResult",
    "ToolSpecSummary",
    "AsrEvent",
    "AsrEventType",
    "AsrSegment",
    "AudioDeviceInfo",
    "AudioFrame",
    "LlmStreamChunk",
    "QueueDropPolicy",
    "StreamingMode",
    "TtsAudioChunk",
    "TtsEventType",
    "TtsSegmentRequest",
    "VoiceProfile",
    "VoiceProfileStatus",
    "VoiceProviderCapabilities",
    "VoiceSessionMetricsSnapshot",
    "VoiceSessionState",
    "VoiceSessionStatus",
    "make_id",
    "utc_now",
]
