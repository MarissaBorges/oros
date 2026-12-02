"""Controlled, replaceable Antigravity CLI (agy) adapter package (OROS-F26)."""

from .adapter import (
    AntigravityAdapter,
    AntigravityCapabilities,
    AntigravityExecutionResult,
    AntigravitySessionRecord,
    AntigravityTaskRequest,
    AntigravityValidationError,
    ExternalAgentAdapter,
)
from .antigravity_tools import (
    ANTIGRAVITY_INSPECT_PARAMETERS,
    ANTIGRAVITY_TASK_PARAMETERS,
    build_antigravity_inspect_handler,
    build_antigravity_task_handler,
    register_antigravity_tools,
)

__all__ = [
    "ANTIGRAVITY_INSPECT_PARAMETERS",
    "ANTIGRAVITY_TASK_PARAMETERS",
    "AntigravityAdapter",
    "AntigravityCapabilities",
    "AntigravityExecutionResult",
    "AntigravitySessionRecord",
    "AntigravityTaskRequest",
    "AntigravityValidationError",
    "ExternalAgentAdapter",
    "build_antigravity_inspect_handler",
    "build_antigravity_task_handler",
    "register_antigravity_tools",
]
