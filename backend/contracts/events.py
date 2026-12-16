"""Typed Event contract and standard event types (Section 3.4)."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import Field

from .common import BaseContract, make_id, utc_now


class StandardEventType(str, Enum):
    """Canonical event names used across O.R.O.S. modules."""

    CONVERSATION_MESSAGE_RECEIVED = "conversation.message_received"
    TASK_CREATED = "task.created"
    TASK_STARTED = "task.started"
    TASK_PROGRESS = "task.progress"
    TASK_COMPLETED = "task.completed"
    TASK_FAILED = "task.failed"
    TASK_CANCELLED = "task.cancelled"
    TASK_PAUSED = "task.paused"
    TASK_RESUMED = "task.resumed"
    TASK_BLOCKED = "task.blocked"
    TASK_RECOVERED = "task.recovered"
    INITIATIVE_DETECTED = "initiative.detected"
    FOCUS_DEVIATION_DETECTED = "focus.deviation_detected"
    EVOLUTION_PROPOSED = "evolution.proposed"
    EVOLUTION_APPROVED = "evolution.approved"
    EVOLUTION_APPLIED = "evolution.applied"
    EVOLUTION_ROLLED_BACK = "evolution.rolled_back"
    SYSTEM_STARTED = "system.started"
    SYSTEM_STOPPED = "system.stopped"
    CONFIG_RELOADED = "config.reloaded"
    POLICY_APPROVED = "policy.approved"
    POLICY_DENIED = "policy.denied"
    MODEL_ROUTED = "model.routed"
    MODEL_INFERENCE_FAILED = "model.inference_failed"
    COGNITION_TURN_STARTED = "cognition.turn_started"
    COGNITION_TURN_ENDED = "cognition.turn_ended"
    COGNITION_TOOL_STARTED = "cognition.tool_started"
    COGNITION_TOOL_ENDED = "cognition.tool_ended"
    VOICE_SESSION_STARTED = "voice.session_started"
    VOICE_SESSION_STOPPED = "voice.session_stopped"
    VOICE_STATE_CHANGED = "voice.state_changed"
    VOICE_PROFILE_CHANGED = "voice.profile_changed"
    VOICE_PROVIDER_FALLBACK = "voice.provider_fallback"
    VOICE_ASR_PARTIAL = "voice.asr_partial"
    VOICE_ASR_FINAL = "voice.asr_final"
    VOICE_AUDIO_LEVEL = "voice.audio_level"
    VOICE_SPEECH_STARTED = "voice.speech_started"
    VOICE_SPEECH_ENDED = "voice.speech_ended"
    VOICE_LLM_CHUNK = "voice.llm_chunk"
    VOICE_TTS_CHUNK = "voice.tts_chunk"
    VOICE_BARGE_IN = "voice.barge_in"
    VOICE_ERROR = "voice.error"
    VOICE_DISPLAY = "voice.display"
    VOICE_APPROVAL_REQUIRED = "voice.approval_required"


class Event(BaseContract):
    """Decoupled typed event message with correlation and idempotency metadata."""

    id: str = Field(default_factory=lambda: make_id("evt"), min_length=1)
    event_type: str = Field(pattern=r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$")
    source: str = Field(min_length=1)
    payload: dict[str, Any] = Field(default_factory=dict)
    task_id: str | None = None
    session_id: str | None = None
    correlation_id: str = Field(
        default_factory=lambda: uuid.uuid4().hex, min_length=1
    )
    idempotency_key: str | None = None
    persistent: bool = True
    timestamp: datetime = Field(default_factory=utc_now)
