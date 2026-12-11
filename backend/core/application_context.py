"""Controlled operational context injected across Core components."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from backend.config.config_manager import ConfigManager

from .event_bus import EventBus
from .model_router import ModelRouter
from .planning_engine import PlanningEngine
from .policy_manager import PolicyManager
from .protocols import (
    ConfigOverrideStoreProtocol,
    ConversationStoreProtocol,
    EventStoreProtocol,
    EvidenceStoreProtocol,
    EvolutionProposalStoreProtocol,
    ExecutionLogStoreProtocol,
    FocusObjectiveStoreProtocol,
    LoggerProtocol,
    PromptVersionStoreProtocol,
    TaskStoreProtocol,
)


@dataclass
class ApplicationContext:
    """Typed service & repository container passed to Core orchestrator."""

    config_manager: ConfigManager
    event_bus: EventBus
    logger: LoggerProtocol
    policy_manager: PolicyManager
    model_router: ModelRouter
    planning_engine: PlanningEngine
    conversations: ConversationStoreProtocol
    evidences: EvidenceStoreProtocol
    tasks: TaskStoreProtocol
    events: EventStoreProtocol
    configs: ConfigOverrideStoreProtocol
    prompts: PromptVersionStoreProtocol
    focus: FocusObjectiveStoreProtocol
    evolution: EvolutionProposalStoreProtocol
    execution_logs: ExecutionLogStoreProtocol
    credentials: Optional["CredentialManager"] = None
