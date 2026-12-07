"""llama.cpp HTTP server implementation of the ModelProvider contract."""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable, Iterator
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
    normalize_openai_tool_calls,
    parse_structured_content,
)


class LlamaCppModelProvider:
    """Interact with llama-server's OpenAI-compatible HTTP API."""

    def __init__(
        self,
        config_manager: ConfigManager,
        *,
        client: httpx.Client | None = None,
        on_unload: Callable[[str | None], bool] | None = None,
    ) -> None:
        self._config = config_manager
        self._endpoint = config_manager.get().models.llama_cpp_endpoint.rstrip("/")
        self._client = client or httpx.Client(
            base_url=self._endpoint,
            timeout=config_manager.get().execution.default_timeout_seconds,
        )
        self._owns_client = client is None
        self._on_unload = on_unload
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
        n_ctx = cfg.models.num_ctx
        try:
            response = self._client.get("/props")
            response.raise_for_status()
            data = response.json()
            gen_settings = data.get("default_generation_settings") or {}
            if isinstance(gen_settings, dict) and isinstance(gen_settings.get("n_ctx"), int):
                n_ctx = gen_settings["n_ctx"]
        except (httpx.HTTPError, ValueError):
            pass
        return ModelCapabilities(
            provider="llama_cpp",
            model_name=model_name,
            is_local=True,
            supports_tools=True,
            supports_structured_output=True,
            max_context_tokens=max(256, n_ctx),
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
            "temperature": request.temperature,
            "stream": False,
        }
        if request.max_tokens is not None:
            payload["max_tokens"] = request.max_tokens
        if request.tools:
            payload["tools"] = request.tools
            payload["tool_choice"] = "auto"
        if request.response_schema is not None:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": "oros_structured",
                    "strict": True,
                    "schema": request.response_schema,
                },
            }

        started = time.perf_counter()
        try:
            response = self._client.post("/v1/chat/completions", json=payload)
            response.raise_for_status()
            data = response.json()
            choices = data.get("choices")
            if not isinstance(choices, list) or not choices:
                raise ValueError("missing choices")
            first = choices[0]
            if not isinstance(first, dict):
                raise ValueError("invalid choice entry")
            message = first.get("message")
            if not isinstance(message, dict):
                raise ValueError("invalid message")

            raw_content = message.get("content")
            content = "" if raw_content is None else raw_content
            if not isinstance(content, str):
                raise ValueError("invalid content")

            structured = (
                parse_structured_content(content, request.response_schema)
                if request.response_schema is not None
                else None
            )
            tool_calls = normalize_openai_tool_calls(message.get("tool_calls"))
            usage = data.get("usage") or {}
            prompt_tokens = int(usage.get("prompt_tokens") or 0)
            completion_tokens = int(usage.get("completion_tokens") or 0)
            latency_ms = (time.perf_counter() - started) * 1000
            timings = data.get("timings") or {}
            predicted_tps = (
                timings.get("predicted_per_second")
                if isinstance(timings, dict) and isinstance(timings.get("predicted_per_second"), (int, float))
                else None
            )
            prompt_ms = (
                timings.get("prompt_ms")
                if isinstance(timings, dict) and isinstance(timings.get("prompt_ms"), (int, float))
                else None
            )
            ttft_ms = round(float(prompt_ms), 3) if prompt_ms is not None and prompt_ms >= 0 else None
            tps = compute_tokens_per_second(
                completion_tokens,
                latency_ms,
                predicted_per_second=predicted_tps,
            )
            result = ModelResponse(
                request_id=request.request_id,
                provider="llama_cpp",
                model_name=str(data.get("model") or model_name),
                profile=request.profile,
                content=content,
                structured_output=structured,
                tool_calls=tool_calls,
                finish_reason=str(first.get("finish_reason") or "stop"),
                usage=ModelUsage(
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    total_tokens=prompt_tokens + completion_tokens,
                    latency_ms=latency_ms,
                    ttft_ms=ttft_ms,
                    tokens_per_second=tps,
                ),
            )
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            with self._lock:
                self._requests += 1
                self._failures += 1
                self._last_error = type(exc).__name__
            raise ModelProviderError(f"llama.cpp inference failed for {model_name}") from exc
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
        """Stream OpenAI-compatible SSE tokens from llama-server /v1/chat/completions."""
        cfg = self._config.get()
        model_name = request.model_name or cfg.models.profiles.get(
            request.profile.value, cfg.models.default_model
        )
        if request.max_tokens is not None and request.max_tokens > cfg.models.num_ctx:
            raise ModelProviderError("Requested output exceeds configured context limit")
        payload: dict[str, Any] = {
            "model": model_name,
            "messages": [msg.model_dump(exclude_none=True) for msg in request.messages],
            "temperature": request.temperature,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if request.max_tokens is not None:
            payload["max_tokens"] = request.max_tokens

        started = time.perf_counter()
        ttft_ms: float | None = None
        acc: list[str] = []
        prompt_tokens = 0
        completion_tokens = 0
        resolved_model = model_name
        finish_reason = "stop"
        done_emitted = False

        try:
            with self._client.stream("POST", "/v1/chat/completions", json=payload) as response:
                response.raise_for_status()
                for line in response.iter_lines():
                    if cancel_event is not None and cancel_event.is_set():
                        finish_reason = "cancelled"
                        break
                    clean = line.strip()
                    if not clean or not clean.startswith("data:"):
                        continue
                    data_str = clean[5:].strip()
                    if data_str == "[DONE]":
                        latency_ms = round((time.perf_counter() - started) * 1000.0, 3)
                        tps = compute_tokens_per_second(completion_tokens, latency_ms)
                        done_emitted = True
                        yield LlmStreamChunk(
                            request_id=request.request_id,
                            provider="llama_cpp",
                            model_name=resolved_model,
                            delta="",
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
                    data = json.loads(data_str)
                    if data.get("model"):
                        resolved_model = str(data["model"])
                    usage = data.get("usage")
                    if isinstance(usage, dict):
                        prompt_tokens = int(usage.get("prompt_tokens") or prompt_tokens)
                        completion_tokens = int(usage.get("completion_tokens") or completion_tokens)
                    choices = data.get("choices") or []
                    if choices and isinstance(choices[0], dict):
                        if choices[0].get("finish_reason"):
                            finish_reason = str(choices[0]["finish_reason"])
                        delta_obj = choices[0].get("delta") or {}
                        delta = str(delta_obj.get("content") or "") if isinstance(delta_obj, dict) else ""
                        if delta:
                            if ttft_ms is None:
                                ttft_ms = round((time.perf_counter() - started) * 1000.0, 3)
                            acc.append(delta)
                            yield LlmStreamChunk(
                                request_id=request.request_id,
                                provider="llama_cpp",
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
                    provider="llama_cpp",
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
            raise ModelProviderError(f"llama.cpp streaming failed for {model_name}") from exc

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
            response = self._client.get("/health")
            latency_ms = (time.perf_counter() - started) * 1000
            if response.status_code == 503:
                return ProviderHealth(
                    provider="llama_cpp",
                    healthy=False,
                    endpoint=self._endpoint,
                    loaded_models=[],
                    latency_ms=latency_ms,
                    detail="loading model",
                )
            response.raise_for_status()
            data = response.json()
            status = str(data.get("status") or "ok") if isinstance(data, dict) else "ok"
            loaded: list[str] = []
            try:
                models_resp = self._client.get("/v1/models")
                if models_resp.status_code == 200:
                    models_data = models_resp.json().get("data") or []
                    loaded = [
                        str(item["id"])
                        for item in models_data
                        if isinstance(item, dict) and item.get("id")
                    ]
            except (httpx.HTTPError, ValueError):
                pass
            return ProviderHealth(
                provider="llama_cpp",
                healthy=status == "ok",
                endpoint=self._endpoint,
                loaded_models=loaded,
                latency_ms=latency_ms,
                detail=status,
            )
        except (httpx.HTTPError, ValueError) as exc:
            return ProviderHealth(
                provider="llama_cpp",
                healthy=False,
                endpoint=self._endpoint,
                loaded_models=[],
                latency_ms=(time.perf_counter() - started) * 1000,
                detail=str(exc),
            )

    def unload(self, model_name: str | None = None) -> bool:
        if self._on_unload is not None:
            return bool(self._on_unload(model_name))
        # Standalone llama-server owns its loaded model lifecycle externally.
        return False

    def metrics(self) -> ProviderMetrics:
        with self._lock:
            return ProviderMetrics(
                provider="llama_cpp",
                total_requests=self._requests,
                successful_requests=self._successes,
                failed_requests=self._failures,
                total_prompt_tokens=self._prompt_tokens,
                total_completion_tokens=self._completion_tokens,
                total_latency_ms=self._latency_ms,
                avg_latency_ms=self._latency_ms / self._successes if self._successes else 0,
                last_error=self._last_error,
            )
