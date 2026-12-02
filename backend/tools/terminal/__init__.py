"""Controlled terminal execution specialist routed exclusively via ExecutionGateway."""

from .command_executor import (
    CommandClassification,
    CommandExecutionResult,
    CommandExecutor,
    CommandRequest,
    CommandValidationError,
)
from .specialist import TerminalSpecialist, TerminalSpecialistReport
from .terminal_tools import (
    TERMINAL_COMMAND_PARAMETERS,
    build_terminal_tool_handler,
    register_terminal_tools,
)

__all__ = [
    "CommandClassification",
    "CommandExecutionResult",
    "CommandExecutor",
    "CommandRequest",
    "CommandValidationError",
    "TERMINAL_COMMAND_PARAMETERS",
    "TerminalSpecialist",
    "TerminalSpecialistReport",
    "build_terminal_tool_handler",
    "register_terminal_tools",
]
