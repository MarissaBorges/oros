"""Ollama implementation of the provider boundary shared with the OpenJarvis stack."""

from __future__ import annotations

import json
import threading
import time
from typing import Any

import httpx

from backend.config.config_manager import ConfigManager
from backend.contracts.models import (
    ModelCapabilities, ModelRequest, ModelResponse, ModelUsage, ProviderMetrics,
)
from .provider import ModelProviderError


class LocalModelProvider:
    """Use Ollama's chat API without coupling the Core to an inference engine."""

    def __init__(self, config_manager: ConfigManager, *, client: httpx.Client | None = None) -> None:
        self._config = config_manager
        self._client = client or httpx.Client(
            base_url=config_manager.get().models.local_endpoint.rstrip("/"),
            timeout=config_manager.get().execution.default_timeout_seconds,
        )
        self._owns_client = client is None
        self._lock = threading.Lock()
        self._requests = self._successes = self._failures = 0
        self._prompt_tokens = self._completion_tokens = 0
        self._latency_ms = 0.0
        self._last_error: str | None = None

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def capabilities(self, model_name: str) -> ModelCapabilities:
        cfg = self._config.get()
        try:
            response = self._client.post("/api/show", json={"model": model_name})
            response.raise_for_status()
            data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ModelProviderError(f"Could not inspect local model {model_name}") from exc
        details = data.get("details") or {}
        capabilities = data.get("capabilities") or []
        info = data.get("model_info") or {}
        context = next((v for k, v in info.items() if k.endswith(".context_length") and isinstance(v, int)), cfg.models.num_ctx)
        return ModelCapabilities(
            provider="local", model_name=model_name, is_local=True,
            supports_tools="tools" in capabilities,
            supports_structured_output="completion" in capabilities,
            max_context_tokens=max(256, context),
            supported_profiles=[p for p, name in cfg.models.profiles.items() if name == model_name],
        )

    def infer(self, request: ModelRequest) -> ModelResponse:
        cfg = self._config.get()
        model_name = request.model_name or cfg.models.profiles.get(request.profile.value, cfg.models.default_model)
        if request.max_tokens is not None and request.max_tokens > cfg.models.num_ctx:
            raise ModelProviderError("Requested output exceeds configured context limit")
        payload: dict[str, Any] = {
            "model": model_name,
            "messages": [msg.model_dump(exclude_none=True) for msg in request.messages],
            "stream": False,
            "options": {"temperature": request.temperature, "num_ctx": cfg.models.num_ctx},
        }
        if request.max_tokens is not None:
            payload["options"]["num_predict"] = request.max_tokens
        if request.tools:
            payload["tools"] = request.tools
        if request.response_schema is not None:
            payload["format"] = request.response_schema
        started = time.perf_counter()
        try:
            response = self._client.post("/api/chat", json=payload)
            response.raise_for_status()
            data = response.json()
            message = data["message"]
            if not isinstance(message, dict):
                raise ValueError("invalid message")
            content = message.get("content", "")
            if not isinstance(content, str):
                raise ValueError("invalid content")
            structured = None
            if request.response_schema is not None:
                structured = json.loads(content)
                if not isinstance(structured, dict):
                    raise ValueError("structured output is not an object")
            tool_calls = message.get("tool_calls") or []
            if not isinstance(tool_calls, list):
                raise ValueError("invalid tool calls")
            prompt_tokens = int(data.get("prompt_eval_count") or 0)
            completion_tokens = int(data.get("eval_count") or 0)
            result = ModelResponse(
                request_id=request.request_id, provider="local",
                model_name=str(data.get("model") or model_name), profile=request.profile,
                content=content, structured_output=structured, tool_calls=tool_calls,
                finish_reason=str(data.get("done_reason") or "stop"),
                usage=ModelUsage(
                    prompt_tokens=prompt_tokens, completion_tokens=completion_tokens,
                    total_tokens=prompt_tokens + completion_tokens,
                    latency_ms=(time.perf_counter() - started) * 1000,
                ),
            )
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            with self._lock:
                self._requests += 1
                self._failures += 1
                self._last_error = type(exc).__name__
            raise ModelProviderError(f"Local inference failed for {model_name}") from exc
        with self._lock:
            self._requests += 1
            self._successes += 1
            self._prompt_tokens += result.usage.prompt_tokens
            self._completion_tokens += result.usage.completion_tokens
            self._latency_ms += result.usage.latency_ms
        return result

    def metrics(self) -> ProviderMetrics:
        with self._lock:
            return ProviderMetrics(
                provider="local", total_requests=self._requests,
                successful_requests=self._successes, failed_requests=self._failures,
                total_prompt_tokens=self._prompt_tokens,
                total_completion_tokens=self._completion_tokens,
                total_latency_ms=self._latency_ms,
                avg_latency_ms=self._latency_ms / self._successes if self._successes else 0,
                last_error=self._last_error,
            )
