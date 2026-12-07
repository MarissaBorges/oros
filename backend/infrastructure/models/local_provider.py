"""Ollama implementation of the provider boundary shared with the OpenJarvis stack."""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Iterator
from typing import Any

import httpx

from backend.config.config_manager import ConfigManager
from backend.contracts.models import (
    ModelCapabilities,
    ModelRequest,
    ModelResponse,
    ModelUsage,
    ProviderHealth,
    ProviderMetrics,
)
from backend.contracts.voice import LlmStreamChunk
from .provider import (
    ModelProviderError,
    compute_tokens_per_second,
    parse_structured_content,
)


class LocalModelProvider:
    """Use Ollama's chat API without coupling the Core to an inference engine."""

    def __init__(self, config_manager: ConfigManager, *, client: httpx.Client | None = None) -> None:
        self._config = config_manager
        self._endpoint = config_manager.get().models.local_endpoint.rstrip("/")
        self._client = client or httpx.Client(
            base_url=self._endpoint,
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
        capabilities = data.get("capabilities") or []
        info = data.get("model_info") or {}
        context = next(
            (v for k, v in info.items() if k.endswith(".context_length") and isinstance(v, int)),
            cfg.models.num_ctx,
        )
        return ModelCapabilities(
            provider="local",
            model_name=model_name,
            is_local=True,
            supports_tools="tools" in capabilities,
            supports_structured_output="completion" in capabilities,
            max_context_tokens=max(256, context),
            supported_profiles=[p for p, name in cfg.models.profiles.items() if name == model_name],
        )

    def infer(self, request: ModelRequest) -> ModelResponse:
        cfg = self._config.get()
        model_name = request.model_name or cfg.models.profiles.get(
            request.profile.value, cfg.models.default_model
        )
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
        if "think" in request.metadata and request.metadata["think"] is not None:
            payload["think"] = bool(request.metadata["think"])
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
            structured = (
                parse_structured_content(content, request.response_schema)
                if request.response_schema is not None
                else None
            )
            tool_calls = message.get("tool_calls") or []
            if not isinstance(tool_calls, list):
                raise ValueError("invalid tool calls")
            prompt_tokens = int(data.get("prompt_eval_count") or 0)
            completion_tokens = int(data.get("eval_count") or 0)
            latency_ms = (time.perf_counter() - started) * 1000
            eval_duration_ns = data.get("eval_duration")
            load_duration_ns = data.get("load_duration")
            prompt_eval_duration_ns = data.get("prompt_eval_duration")
            load_ms = (
                round(float(load_duration_ns) / 1_000_000.0, 3)
                if isinstance(load_duration_ns, (int, float)) and load_duration_ns >= 0
                else None
            )
            ttft_ms = (
                round(
                    ((float(load_duration_ns) if isinstance(load_duration_ns, (int, float)) and load_duration_ns >= 0 else 0.0)
                     + float(prompt_eval_duration_ns))
                    / 1_000_000.0,
                    3,
                )
                if isinstance(prompt_eval_duration_ns, (int, float)) and prompt_eval_duration_ns >= 0
                else None
            )
            tps = compute_tokens_per_second(
                completion_tokens,
                latency_ms,
                eval_duration_ns=eval_duration_ns if isinstance(eval_duration_ns, (int, float)) else None,
            )
            result = ModelResponse(
                request_id=request.request_id,
                provider="local",
                model_name=str(data.get("model") or model_name),
                profile=request.profile,
                content=content,
                structured_output=structured,
                tool_calls=tool_calls,
                finish_reason=str(data.get("done_reason") or "stop"),
                usage=ModelUsage(
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    total_tokens=prompt_tokens + completion_tokens,
                    latency_ms=latency_ms,
                    ttft_ms=ttft_ms,
                    load_ms=load_ms,
                    tokens_per_second=tps,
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

    def generate_structured(
        self, request: ModelRequest, schema: dict[str, Any]
    ) -> ModelResponse:
        return self.infer(request.model_copy(deep=True, update={"response_schema": schema}))

    def generate_with_tools(
        self, request: ModelRequest, tools: list[dict[str, Any]]
    ) -> ModelResponse:
        return self.infer(request.model_copy(deep=True, update={"tools": tools}))

    def stream_infer(
        self,
        request: ModelRequest,
        *,
        cancel_event: threading.Event | None = None,
    ) -> Iterator[LlmStreamChunk]:
        """Stream chat tokens via Ollama /api/chat NDJSON with cancellation support."""
        cfg = self._config.get()
        model_name = request.model_name or cfg.models.profiles.get(
            request.profile.value, cfg.models.default_model
        )
        if request.max_tokens is not None and request.max_tokens > cfg.models.num_ctx:
            raise ModelProviderError("Requested output exceeds configured context limit")
        payload: dict[str, Any] = {
            "model": model_name,
            "messages": [msg.model_dump(exclude_none=True) for msg in request.messages],
            "stream": True,
            "options": {"temperature": request.temperature, "num_ctx": cfg.models.num_ctx},
        }
        if request.max_tokens is not None:
            payload["options"]["num_predict"] = request.max_tokens
        if "think" in request.metadata and request.metadata["think"] is not None:
            payload["think"] = bool(request.metadata["think"])

        started = time.perf_counter()
        ttft_ms: float | None = None
        acc: list[str] = []
        prompt_tokens = 0
        completion_tokens = 0
        resolved_model = model_name
        finish_reason = "stop"
        done_emitted = False

        try:
            with self._client.stream("POST", "/api/chat", json=payload) as response:
                response.raise_for_status()
                for line in response.iter_lines():
                    if cancel_event is not None and cancel_event.is_set():
                        finish_reason = "cancelled"
                        break
                    clean = line.strip()
                    if not clean:
                        continue
                    data = json.loads(clean)
                    if data.get("model"):
                        resolved_model = str(data["model"])
                    msg = data.get("message") or {}
                    delta = str(msg.get("content") or "") if isinstance(msg, dict) else ""
                    if delta:
                        if ttft_ms is None:
                            ttft_ms = round((time.perf_counter() - started) * 1000.0, 3)
                        acc.append(delta)
                    is_done = bool(data.get("done"))
                    if is_done:
                        prompt_tokens = int(data.get("prompt_eval_count") or prompt_tokens)
                        completion_tokens = int(data.get("eval_count") or completion_tokens)
                        finish_reason = str(data.get("done_reason") or "stop")
                        latency_ms = round((time.perf_counter() - started) * 1000.0, 3)
                        tps = compute_tokens_per_second(
                            completion_tokens,
                            latency_ms,
                            eval_duration_ns=data.get("eval_duration"),
                        )
                        done_emitted = True
                        yield LlmStreamChunk(
                            request_id=request.request_id,
                            provider="local",
                            model_name=resolved_model,
                            delta=delta,
                            accumulated_text="".join(acc),
                            done=True,
                            finish_reason=finish_reason,
                            ttft_ms=ttft_ms if ttft_ms is not None else latency_ms,
                            latency_ms=latency_ms,
                            prompt_tokens=prompt_tokens,
                            completion_tokens=completion_tokens,
                            tokens_per_second=tps,
                        )
                        break
                    if delta:
                        yield LlmStreamChunk(
                            request_id=request.request_id,
                            provider="local",
                            model_name=resolved_model,
                            delta=delta,
                            accumulated_text="".join(acc),
                            done=False,
                            ttft_ms=ttft_ms,
                        )
            if not done_emitted and (cancel_event is None or not cancel_event.is_set()):
                latency_ms = round((time.perf_counter() - started) * 1000.0, 3)
                yield LlmStreamChunk(
                    request_id=request.request_id,
                    provider="local",
                    model_name=resolved_model,
                    delta="",
                    accumulated_text="".join(acc),
                    done=True,
                    finish_reason=finish_reason,
                    ttft_ms=ttft_ms if ttft_ms is not None else latency_ms,
                    latency_ms=latency_ms,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                )
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            with self._lock:
                self._requests += 1
                self._failures += 1
                self._last_error = type(exc).__name__
            raise ModelProviderError(f"Local streaming failed for {model_name}") from exc

        latency_ms = round((time.perf_counter() - started) * 1000.0, 3)
        with self._lock:
            self._requests += 1
            self._successes += 1
            self._prompt_tokens += prompt_tokens
            self._completion_tokens += completion_tokens
            self._latency_ms += latency_ms

    def health_check(self) -> ProviderHealth:
        started = time.perf_counter()
        try:
            response = self._client.get("/api/ps")
            response.raise_for_status()
            data = response.json()
            models = data.get("models") or []
            loaded = [
                str(item["name"])
                for item in models
                if isinstance(item, dict) and item.get("name")
            ]
            return ProviderHealth(
                provider="local",
                healthy=True,
                endpoint=self._endpoint,
                loaded_models=loaded,
                latency_ms=(time.perf_counter() - started) * 1000,
                detail="ok",
            )
        except (httpx.HTTPError, ValueError) as exc:
            return ProviderHealth(
                provider="local",
                healthy=False,
                endpoint=self._endpoint,
                loaded_models=[],
                latency_ms=(time.perf_counter() - started) * 1000,
                detail=str(exc),
            )

    def unload(self, model_name: str | None = None) -> bool:
        cfg = self._config.get()
        target_model = model_name or cfg.models.default_model
        try:
            response = self._client.post(
                "/api/generate",
                json={"model": target_model, "keep_alive": 0},
            )
            response.raise_for_status()
            return True
        except httpx.HTTPError:
            return False

    def metrics(self) -> ProviderMetrics:
        with self._lock:
            return ProviderMetrics(
                provider="local",
                total_requests=self._requests,
                successful_requests=self._successes,
                failed_requests=self._failures,
                total_prompt_tokens=self._prompt_tokens,
                total_completion_tokens=self._completion_tokens,
                total_latency_ms=self._latency_ms,
                avg_latency_ms=self._latency_ms / self._successes if self._successes else 0,
                last_error=self._last_error,
            )
