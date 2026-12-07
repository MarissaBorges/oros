"""Provider boundary and shared parsing helpers for model inference."""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from typing import Any, Protocol, runtime_checkable

from backend.contracts.models import (
    ModelCapabilities,
    ModelRequest,
    ModelResponse,
    ProviderHealth,
    ProviderMetrics,
)
from backend.contracts.tools import validate_json_schema, validate_structured_output
from backend.contracts.voice import LlmStreamChunk


class ModelProviderError(RuntimeError):
    """Inference failed or a requested capability is unavailable."""


class CloudBudgetExceededError(ModelProviderError):
    """Monthly cloud expenditure limit reached; request blocked."""


def compute_tokens_per_second(
    completion_tokens: int,
    latency_ms: float,
    *,
    eval_duration_ns: int | float | None = None,
    predicted_per_second: float | None = None,
) -> float | None:
    """Compute generation throughput from engine timings or measured request latency."""
    if predicted_per_second is not None and predicted_per_second > 0:
        return round(float(predicted_per_second), 2)
    if eval_duration_ns is not None and eval_duration_ns > 0 and completion_tokens > 0:
        return round(completion_tokens / (float(eval_duration_ns) / 1_000_000_000), 2)
    if completion_tokens > 0 and latency_ms > 0:
        return round(completion_tokens / (latency_ms / 1000.0), 2)
    return None


def parse_structured_content(
    content: str, schema: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Parse JSON object and optionally enforce the requested response schema."""
    parsed = json.loads(content)
    if not isinstance(parsed, dict):
        raise ValueError("structured output is not an object")
    if schema is not None:
        errors = validate_json_schema(parsed, schema)
        if errors:
            raise ValueError("Structured output failed schema validation: " + "; ".join(errors))
    return parsed


def normalize_openai_tool_calls(raw_calls: Any) -> list[dict[str, Any]]:
    """Normalize OpenAI-format tool calls so function arguments are dicts."""
    if raw_calls is None:
        return []
    if not isinstance(raw_calls, list):
        raise ValueError("invalid tool calls")
    normalized: list[dict[str, Any]] = []
    for call in raw_calls:
        if not isinstance(call, dict):
            raise ValueError("invalid tool call entry")
        item = dict(call)
        fn = item.get("function")
        if isinstance(fn, dict):
            fn_copy = dict(fn)
            args = fn_copy.get("arguments")
            if isinstance(args, str):
                stripped = args.strip()
                parsed_args = json.loads(stripped) if stripped else {}
                if not isinstance(parsed_args, dict):
                    raise ValueError("tool call arguments must decode to an object")
                fn_copy["arguments"] = parsed_args
            item["function"] = fn_copy
        normalized.append(item)
    return normalized


class ModelProvider(Protocol):
    """Provider-agnostic inference and lifecycle contract."""

    def infer(self, request: ModelRequest) -> ModelResponse: ...

    def generate_structured(
        self, request: ModelRequest, schema: dict[str, Any]
    ) -> ModelResponse: ...

    def generate_with_tools(
        self, request: ModelRequest, tools: list[dict[str, Any]]
    ) -> ModelResponse: ...

    def capabilities(self, model_name: str) -> ModelCapabilities: ...

    def metrics(self) -> ProviderMetrics: ...

    def health_check(self) -> ProviderHealth: ...

    def unload(self, model_name: str | None = None) -> bool: ...


@runtime_checkable
class StreamingModelProvider(Protocol):
    """Optional streaming extension implemented by providers supporting token deltas."""

    def stream_infer(
        self,
        request: ModelRequest,
        *,
        cancel_event: threading.Event | None = None,
    ) -> Iterator[LlmStreamChunk]: ...


def stream_from_provider(
    provider: ModelProvider,
    request: ModelRequest,
    *,
    cancel_event: threading.Event | None = None,
) -> Iterator[LlmStreamChunk]:
    """Stream tokens from a provider, falling back to single-chunk infer() for legacy stubs."""
    if cancel_event is not None and cancel_event.is_set():
        return
    if hasattr(provider, "stream_infer"):
        yield from provider.stream_infer(request, cancel_event=cancel_event)  # type: ignore[attr-defined]
        return
    response = provider.infer(request)
    if cancel_event is not None and cancel_event.is_set():
        return
    yield LlmStreamChunk(
        request_id=response.request_id,
        provider=response.provider,
        model_name=response.model_name,
        delta=response.content,
        accumulated_text=response.content,
        done=True,
        finish_reason=response.finish_reason,
        ttft_ms=response.usage.ttft_ms if response.usage.ttft_ms is not None else response.usage.latency_ms,
        latency_ms=response.usage.latency_ms,
        prompt_tokens=response.usage.prompt_tokens,
        completion_tokens=response.usage.completion_tokens,
        cached_input_tokens=response.usage.cached_input_tokens,
        tokens_per_second=response.usage.tokens_per_second,
        estimated_cost_usd=response.usage.estimated_cost_usd,
        actual_cost_usd=response.usage.actual_cost_usd,
    )
