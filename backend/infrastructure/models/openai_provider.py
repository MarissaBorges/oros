"""OpenAI Responses API adapter behind the shared ModelProvider contract."""

from __future__ import annotations

import json
import os
import threading
import time
from collections.abc import Iterator
from typing import Any

import httpx

from backend.config.config_manager import ConfigManager
from backend.contracts.models import (
    CloudBudgetStatus,
    ModelCapabilities,
    ModelRequest,
    ModelResponse,
    ModelUsage,
    ProviderHealth,
    ProviderMetrics,
)
from backend.contracts.voice import LlmStreamChunk
from .provider import (
    CloudBudgetExceededError,
    ModelProviderError,
    compute_tokens_per_second,
    parse_structured_content,
)


class OpenAIModelProvider:
    """Responses API provider; enabled only with an injected client or API key."""

    def __init__(
        self,
        config_manager: ConfigManager,
        *,
        client: httpx.Client | None = None,
        endpoint: str = "https://api.openai.com",
    ) -> None:
        self._config = config_manager
        self._endpoint = endpoint.rstrip("/")
        api_key = os.getenv("OPENAI_API_KEY")
        self._client = client or (httpx.Client(base_url=self._endpoint, headers={"Authorization": f"Bearer {api_key}"}, timeout=30.0) if api_key else None)
        self._lock = threading.Lock()
        self._requests = self._successes = self._failures = 0
        self._prompt_tokens = self._completion_tokens = 0
        self._latency_ms = 0.0
        self._spent_usd = 0.0
        self._budget_requests = 0
        self._last_error: str | None = None

    def close(self) -> None:
        if self._client is not None:
            self._client.close()

    def budget_status(self) -> CloudBudgetStatus:
        limit = self._config.get().models.cloud_monthly_budget_usd
        with self._lock:
            return CloudBudgetStatus(
                monthly_limit_usd=limit,
                spent_usd=round(self._spent_usd, 6),
                blocked=self._spent_usd >= limit,
                requests_recorded=self._budget_requests,
            )

    def record_cost(
        self, estimated_cost_usd: float, actual_cost_usd: float | None = None
    ) -> CloudBudgetStatus:
        charge = actual_cost_usd if actual_cost_usd is not None else estimated_cost_usd
        limit = self._config.get().models.cloud_monthly_budget_usd
        with self._lock:
            self._spent_usd += max(0.0, float(charge))
            self._budget_requests += 1
            return CloudBudgetStatus(
                monthly_limit_usd=limit,
                spent_usd=round(self._spent_usd, 6),
                blocked=self._spent_usd >= limit,
                requests_recorded=self._budget_requests,
            )

    def capabilities(self, model_name: str) -> ModelCapabilities:
        return ModelCapabilities(
            provider="openai",
            model_name=model_name,
            is_local=False,
            supports_tools=True,
            supports_structured_output=True,
            max_context_tokens=self._config.get().models.num_ctx,
        )

    def infer(self, request: ModelRequest) -> ModelResponse:
        status = self.budget_status()
        if status.blocked:
            with self._lock:
                self._requests += 1
                self._failures += 1
                self._last_error = "CloudBudgetExceededError"
            raise CloudBudgetExceededError(
                f"Monthly cloud budget reached ({status.spent_usd:.4f} >= {status.monthly_limit_usd:.2f} USD)"
            )
        if self._client is None:
            with self._lock:
                self._requests += 1
                self._failures += 1
                self._last_error = "MissingOpenAIClient"
            raise ModelProviderError(
                "OpenAI provider requires an API key or injected client"
            )

        cfg = self._config.get()
        model_name = request.model_name or cfg.models.default_model
        payload: dict[str, Any] = {
            "model": model_name,
            "input": [msg.model_dump(exclude_none=True) for msg in request.messages],
            "temperature": request.temperature,
            "store": False,
        }
        if request.max_tokens is not None:
            payload["max_output_tokens"] = request.max_tokens
        if request.tools:
            payload["tools"] = [
                {"type": "function", **tool["function"]} if tool.get("type") == "function" and isinstance(tool.get("function"), dict) else tool
                for tool in request.tools
            ]
        if request.response_schema is not None:
            payload["text"] = {"format": {
                    "type": "json_schema",
                    "name": "oros_structured",
                    "strict": True,
                    "schema": request.response_schema,
            }}

        started = time.perf_counter()
        try:
            response = self._client.post("/v1/responses", json=payload)
            response.raise_for_status()
            data = response.json()
            if data.get("status") != "completed":
                raise ValueError(f"response status: {data.get('status')}")
            output = data.get("output")
            if not isinstance(output, list):
                raise ValueError("missing output")
            texts: list[str] = []
            tool_calls: list[dict[str, Any]] = []
            for item in output:
                if item.get("type") == "message":
                    for part in item.get("content", []):
                        if part.get("type") == "refusal":
                            raise ValueError("model refused structured response")
                        if part.get("type") == "output_text":
                            texts.append(part["text"])
                elif item.get("type") == "function_call":
                    args = json.loads(item.get("arguments", "{}"))
                    if not isinstance(args, dict):
                        raise ValueError("tool arguments must be an object")
                    tool_calls.append({"id": item["call_id"], "type": "function", "function": {"name": item["name"], "arguments": args}})
            content = "".join(texts)
            structured = (
                parse_structured_content(content, request.response_schema)
                if request.response_schema is not None
                else None
            )
            usage = data.get("usage") or {}
            if not isinstance(usage, dict) or "input_tokens" not in usage or "output_tokens" not in usage:
                raise ValueError("missing token usage")
            prompt_tokens = int(usage.get("input_tokens") or 0)
            completion_tokens = int(usage.get("output_tokens") or 0)
            cached_tokens = int((usage.get("input_tokens_details") or {}).get("cached_tokens") or 0)
            if cached_tokens > prompt_tokens:
                raise ValueError("cached tokens exceed input tokens")
            est_cost = float(usage.get("estimated_cost_usd") or 0.0)
            act_cost = (
                float(usage["actual_cost_usd"])
                if usage.get("actual_cost_usd") is not None
                else None
            )
            latency_ms = (time.perf_counter() - started) * 1000
            tps = compute_tokens_per_second(completion_tokens, latency_ms)
            result = ModelResponse(
                request_id=request.request_id,
                provider="openai",
                model_name=str(data.get("model") or model_name),
                profile=request.profile,
                content=content,
                structured_output=structured,
                tool_calls=tool_calls,
                finish_reason="tool_calls" if tool_calls else "stop",
                usage=ModelUsage(
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    cached_input_tokens=cached_tokens,
                    total_tokens=prompt_tokens + completion_tokens,
                    latency_ms=latency_ms,
                    estimated_cost_usd=est_cost,
                    actual_cost_usd=act_cost,
                    tokens_per_second=tps,
                ),
            )
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            with self._lock:
                self._requests += 1
                self._failures += 1
                self._last_error = type(exc).__name__
            raise ModelProviderError(f"OpenAI inference failed for {model_name}") from exc

        self.record_cost(result.usage.estimated_cost_usd, result.usage.actual_cost_usd)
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
        """Stream text deltas from OpenAI Responses API (/v1/responses, stream=true)."""
        status = self.budget_status()
        if status.blocked:
            with self._lock:
                self._requests += 1
                self._failures += 1
                self._last_error = "CloudBudgetExceededError"
            raise CloudBudgetExceededError(
                f"Monthly cloud budget reached ({status.spent_usd:.4f} >= {status.monthly_limit_usd:.2f} USD)"
            )
        if self._client is None:
            with self._lock:
                self._requests += 1
                self._failures += 1
                self._last_error = "MissingOpenAIClient"
            raise ModelProviderError("OpenAI provider requires an API key or injected client")

        cfg = self._config.get()
        model_name = request.model_name or cfg.models.default_model
        payload: dict[str, Any] = {
            "model": model_name,
            "input": [msg.model_dump(exclude_none=True) for msg in request.messages],
            "temperature": request.temperature,
            "store": False,
            "stream": True,
        }
        if request.max_tokens is not None:
            payload["max_output_tokens"] = request.max_tokens

        started = time.perf_counter()
        ttft_ms: float | None = None
        acc: list[str] = []
        prompt_tokens = 0
        completion_tokens = 0
        cached_tokens = 0
        est_cost = 0.0
        act_cost: float | None = None
        resolved_model = model_name
        finish_reason = "stop"
        done_emitted = False

        try:
            with self._client.stream("POST", "/v1/responses", json=payload) as response:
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
                        break
                    data = json.loads(data_str)
                    ev_type = str(data.get("type") or "")
                    if ev_type == "response.output_text.delta":
                        delta = str(data.get("delta") or "")
                        if delta:
                            if ttft_ms is None:
                                ttft_ms = round((time.perf_counter() - started) * 1000.0, 3)
                            acc.append(delta)
                            yield LlmStreamChunk(
                                request_id=request.request_id,
                                provider="openai",
                                model_name=resolved_model,
                                delta=delta,
                                accumulated_text="".join(acc),
                                done=False,
                                ttft_ms=ttft_ms,
                            )
                    elif ev_type == "response.completed":
                        resp_obj = data.get("response") or data
                        if isinstance(resp_obj, dict):
                            if resp_obj.get("model"):
                                resolved_model = str(resp_obj["model"])
                            usage = resp_obj.get("usage") or {}
                            if isinstance(usage, dict):
                                prompt_tokens = int(usage.get("input_tokens") or 0)
                                completion_tokens = int(usage.get("output_tokens") or 0)
                                cached_tokens = int((usage.get("input_tokens_details") or {}).get("cached_tokens") or 0)
                                est_cost = float(usage.get("estimated_cost_usd") or 0.0)
                                if usage.get("actual_cost_usd") is not None:
                                    act_cost = float(usage["actual_cost_usd"])
                        latency_ms = round((time.perf_counter() - started) * 1000.0, 3)
                        tps = compute_tokens_per_second(completion_tokens, latency_ms)
                        done_emitted = True
                        yield LlmStreamChunk(
                            request_id=request.request_id,
                            provider="openai",
                            model_name=resolved_model,
                            delta="",
                            accumulated_text="".join(acc),
                            done=True,
                            finish_reason="stop",
                            ttft_ms=ttft_ms if ttft_ms is not None else latency_ms,
                            latency_ms=latency_ms,
                            prompt_tokens=prompt_tokens,
                            completion_tokens=completion_tokens,
                            cached_input_tokens=cached_tokens,
                            tokens_per_second=tps,
                            estimated_cost_usd=est_cost,
                            actual_cost_usd=act_cost,
                        )
                        break
                    elif ev_type in ("response.failed", "error"):
                        raise ValueError(str(data.get("error") or ev_type))

            if not done_emitted and (cancel_event is None or not cancel_event.is_set()):
                latency_ms = round((time.perf_counter() - started) * 1000.0, 3)
                yield LlmStreamChunk(
                    request_id=request.request_id,
                    provider="openai",
                    model_name=resolved_model,
                    delta="",
                    accumulated_text="".join(acc),
                    done=True,
                    finish_reason=finish_reason,
                    ttft_ms=ttft_ms if ttft_ms is not None else latency_ms,
                    latency_ms=latency_ms,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    cached_input_tokens=cached_tokens,
                    estimated_cost_usd=est_cost,
                    actual_cost_usd=act_cost,
                )
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            with self._lock:
                self._requests += 1
                self._failures += 1
                self._last_error = type(exc).__name__
            # Never propagate raw exception text that might carry auth/transport details
            raise ModelProviderError(f"OpenAI streaming failed for {model_name}: {type(exc).__name__}") from None

        self.record_cost(est_cost, act_cost)
        latency_ms = round((time.perf_counter() - started) * 1000.0, 3)
        with self._lock:
            self._requests += 1
            self._successes += 1
            self._prompt_tokens += prompt_tokens
            self._completion_tokens += completion_tokens
            self._latency_ms += latency_ms

    def health_check(self) -> ProviderHealth:
        if self._client is None:
            return ProviderHealth(
                provider="openai",
                healthy=False,
                endpoint=self._endpoint,
                loaded_models=[],
                latency_ms=0.0,
                detail="OpenAI client is not configured",
            )
        started = time.perf_counter()
        try:
            response = self._client.get("/v1/models")
            response.raise_for_status()
            return ProviderHealth(
                provider="openai",
                healthy=True,
                endpoint=self._endpoint,
                loaded_models=[],
                latency_ms=(time.perf_counter() - started) * 1000,
                detail="ok",
            )
        except httpx.HTTPError as exc:
            return ProviderHealth(
                provider="openai",
                healthy=False,
                endpoint=self._endpoint,
                loaded_models=[],
                latency_ms=(time.perf_counter() - started) * 1000,
                detail=str(exc),
            )

    def unload(self, model_name: str | None = None) -> bool:
        return True

    def metrics(self) -> ProviderMetrics:
        with self._lock:
            return ProviderMetrics(
                provider="openai",
                total_requests=self._requests,
                successful_requests=self._successes,
                failed_requests=self._failures,
                total_prompt_tokens=self._prompt_tokens,
                total_completion_tokens=self._completion_tokens,
                total_latency_ms=self._latency_ms,
                avg_latency_ms=self._latency_ms / self._successes if self._successes else 0,
                last_error=self._last_error,
            )
