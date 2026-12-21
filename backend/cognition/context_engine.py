"""Select bounded, relevant context while keeping external data untrusted."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Iterable

from backend.contracts.models import ModelMessage, ModelProfile, ModelRequest
from backend.security.input_validation import EXTERNAL_DATA_RULE, isolate_external

_WORDS = re.compile(r"[\wÀ-ÿ]{3,}", re.UNICODE)


@dataclass(frozen=True)
class ContextItem:
    kind: str
    source: str
    content: str
    priority: float = 0.0


class ContextEngine:
    def __init__(self, prompt_loader, *, max_context_chars: int = 8000, max_history_turns: int = 6,
                 personality_guidance: Callable[[str], str] | None = None) -> None:
        if max_context_chars < 256 or max_history_turns < 0:
            raise ValueError("Invalid context budget")
        self._load = prompt_loader
        self._budget = max_context_chars
        self._history_limit = max_history_turns
        self._personality_guidance = personality_guidance

    @staticmethod
    def _relevance(query: str, item: ContextItem) -> float:
        terms = set(_WORDS.findall(query.casefold()))
        words = set(_WORDS.findall(item.content.casefold()))
        return item.priority + len(terms & words) / max(len(terms), 1)

    def build_request(
        self, message: str, *, profile: ModelProfile = ModelProfile.GENERAL,
        history: Iterable[ModelMessage] = (), context: Iterable[ContextItem] = (),
        metadata: dict | None = None,
        system_instructions: str | None = None,
    ) -> ModelRequest:
        if not message.strip():
            raise ValueError("Current message is required")
        trusted = [self._load(f"core/{name}") for name in ("identity", "principles", "honesty", "safety")]
        trusted.append(self._load(f"modes/{profile.value}"))
        if system_instructions and system_instructions.strip():
            trusted.append(system_instructions.strip())
        if self._personality_guidance is not None:
            trusted.append(self._personality_guidance(message))
        selected: list[str] = []
        remaining = self._budget
        for item in sorted(context, key=lambda x: self._relevance(message, x), reverse=True):
            if remaining < 64 or self._relevance(message, item) <= 0:
                break
            encoded = isolate_external(item.source, item.content, max_chars=max(1, remaining - 64))
            if len(encoded) > remaining:
                continue
            selected.append(encoded)
            remaining -= len(encoded)
        if selected:
            trusted.append(EXTERNAL_DATA_RULE)
        turns = [turn.model_copy(deep=True) for turn in history if turn.role in ("user", "assistant")]
        turns = turns[-self._history_limit:] if self._history_limit else []
        if turns and turns[-1].role == "user" and turns[-1].content == message:
            turns.pop()
        messages = [ModelMessage(role="system", content="\n\n".join(trusted)), *turns]
        if selected:
            messages.append(ModelMessage(role="user", content="External data records:\n" + "\n".join(selected)))
        messages.append(ModelMessage(role="user", content=message))
        return ModelRequest(messages=messages, profile=profile, metadata=dict(metadata or {}))
