"""Validated contracts for user-configured event triggers and activations."""

from __future__ import annotations

from datetime import datetime, time as clock_time
from enum import Enum
import re
from typing import Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, model_validator

from .common import BaseContract, make_id, utc_now


class TriggerType(str, Enum):
    VOICE = "voice"
    TEXT = "text"
    MANUAL = "manual"
    SCHEDULE = "schedule"
    SYSTEM = "system"
    INTERNAL = "internal"


class TriggerConditions(BaseContract):
    minimum_locked_seconds: int = Field(default=0, ge=0, le=31_536_000)
    cooldown_seconds: int = Field(default=0, ge=0, le=31_536_000)
    deduplication_seconds: int = Field(default=3, ge=0, le=3600)
    require_active_session: bool = True
    respect_do_not_disturb: bool = True
    suppress_if_fullscreen: bool = False


class EventTrigger(BaseContract):
    id: str = Field(default_factory=lambda: make_id("trg"), min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=120)
    type: TriggerType
    parameters: dict[str, Any] = Field(default_factory=dict, max_length=64)
    event_id: str = Field(min_length=1, max_length=120, pattern=r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*$")
    enabled: bool = True
    conditions: TriggerConditions = Field(default_factory=TriggerConditions)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def validate_parameters(self) -> "EventTrigger":
        if self.type in {TriggerType.VOICE, TriggerType.TEXT}:
            aliases = self.parameters.get("phrases", self.parameters.get("aliases"))
            if not isinstance(aliases, list) or not aliases or len(aliases) > 100 or any(not isinstance(p, str) or not p.strip() or len(p) > 250 for p in aliases):
                raise ValueError("voice/text triggers require a non-empty phrases or aliases list")
        elif self.type == TriggerType.SYSTEM:
            signal = self.parameters.get("signal")
            if not isinstance(signal, str) or not re.fullmatch(r"system\.[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*", signal):
                raise ValueError("system triggers require a normalized system.* signal")
        elif self.type == TriggerType.INTERNAL:
            event_type = self.parameters.get("event_type")
            if not isinstance(event_type, str) or not re.fullmatch(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+", event_type):
                raise ValueError("internal triggers require an event_type")
        elif self.type == TriggerType.SCHEDULE:
            schedule = self.parameters.get("schedule")
            if not isinstance(schedule, dict) or not isinstance(schedule.get("time"), str):
                raise ValueError("schedule triggers require schedule.time (HH:MM)")
            try:
                if len(schedule["time"]) != 5 or schedule["time"][2] != ":":
                    raise ValueError("not HH:MM")
                clock_time.fromisoformat(schedule["time"])
            except ValueError as exc:
                raise ValueError("schedule.time must use HH:MM format") from exc
            days = schedule.get("days", list(range(7)))
            if not isinstance(days, list) or any(type(day) is not int or day < 0 or day > 6 for day in days):
                raise ValueError("schedule.days must be a list of weekdays (0=Monday)")
            if schedule.get("timezone"):
                try:
                    ZoneInfo(str(schedule["timezone"]))
                except (ZoneInfoNotFoundError, ValueError) as exc:
                    raise ValueError("schedule.timezone must be an installed IANA timezone") from exc
        if self.conditions.minimum_locked_seconds and (
            self.type != TriggerType.SYSTEM or self.parameters.get("signal") != "system.session_unlocked"
        ):
            raise ValueError("minimum_locked_seconds applies only to system.session_unlocked triggers")
        return self


class ConditionResult(BaseContract):
    passed: bool
    checks: dict[str, bool]
    reason: str = ""


class EventActivation(BaseContract):
    schema_version: int = 1
    status: Literal["accepted"] = "accepted"
    activation_id: str = Field(default_factory=lambda: make_id("act"), min_length=1)
    event_id: str
    trigger_id: str
    source: str
    context: dict[str, Any] = Field(default_factory=dict)
    conditions: ConditionResult
    trace_id: str
    emitted_at: datetime = Field(default_factory=utc_now)
