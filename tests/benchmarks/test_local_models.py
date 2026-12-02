"""Offline contract checks and optional live benchmark for local models.

Run the live evaluation explicitly with:
  .venv/bin/python tests/benchmarks/test_local_models.py
"""

from __future__ import annotations

import json
import statistics
import subprocess
import time
from pathlib import Path

import httpx

from backend.config.config_manager import ConfigManager
from backend.contracts.models import ModelMessage, ModelRequest
from backend.core.model_router import DefaultModelRouter
from backend.infrastructure.models import InferenceRuntime, LocalModelProvider, ModelProviderError


def _request(prompt: str, *, tools: list[dict] | None = None, schema: dict | None = None) -> ModelRequest:
    return ModelRequest(
        messages=[ModelMessage(role="user", content=prompt)],
        tools=tools or [], response_schema=schema, max_tokens=96, temperature=0,
    )


def test_local_provider_preserves_context_and_measures_failures() -> None:
    seen: list[dict] = []

    def reply(req: httpx.Request) -> httpx.Response:
        payload = json.loads(req.content)
        seen.append(payload)
        if len(seen) == 2:
            return httpx.Response(503, json={"error": "unavailable"})
        return httpx.Response(200, json={
            "model": payload["model"], "message": {"content": "ok"},
            "prompt_eval_count": 7, "eval_count": 2,
        })

    config = ConfigManager(legacy_json_path=None)
    config.load()
    with httpx.Client(transport=httpx.MockTransport(reply), base_url="http://localhost") as client:
        provider = LocalModelProvider(config, client=client)
        runtime = InferenceRuntime(provider, DefaultModelRouter(config))
        request = ModelRequest(messages=[
            ModelMessage(role="user", content="old context"),
            ModelMessage(role="assistant", content="previous answer"),
            ModelMessage(role="user", content="solve complex task"),
        ], metadata={"complexity": "high"})
        result, decision = runtime.infer(request)
        assert decision.selected_profile.value == "deep_reasoning"
        assert [m["content"] for m in seen[0]["messages"]] == [m.content for m in request.messages]
        assert request.profile.value == "general"
        assert result.usage.total_tokens == 9
        try:
            runtime.infer(request)
        except ModelProviderError:
            pass
        else:
            raise AssertionError("HTTP failure must be visible to callers")
        metrics = provider.metrics()
        assert (metrics.total_requests, metrics.successful_requests, metrics.failed_requests) == (2, 1, 1)


def test_unsupported_tools_are_not_silently_dropped() -> None:
    def reply(req: httpx.Request) -> httpx.Response:
        assert "tools" in json.loads(req.content)
        return httpx.Response(400, json={"error": "tools unsupported"})

    config = ConfigManager(legacy_json_path=None)
    config.load()
    with httpx.Client(transport=httpx.MockTransport(reply), base_url="http://localhost") as client:
        provider = LocalModelProvider(config, client=client)
        request = _request("call tool", tools=[{"type": "function", "function": {"name": "clock"}}])
        try:
            provider.infer(request)
        except ModelProviderError:
            assert provider.metrics().failed_requests == 1
        else:
            raise AssertionError("Unsupported tools must be reported")


def test_profile_routing_and_capability_probe() -> None:
    config = ConfigManager(legacy_json_path=None)
    config.load()
    router = DefaultModelRouter(config)
    assert router.select_profile(_request("hello")) == config.get().routing.default_profile
    assert router.select_profile(ModelRequest(
        messages=[ModelMessage(role="user", content="Search notes")],
        metadata={"task_kind": "research"},
    )).value == "knowledge"
    assert router.select_profile(ModelRequest(
        messages=[ModelMessage(role="user", content="Solve")],
        metadata={"complexity": "high", "resources_available": False},
    )).value == "general"

    def reply(req: httpx.Request) -> httpx.Response:
        assert req.url.path == "/api/show"
        return httpx.Response(200, json={
            "capabilities": ["completion", "tools"],
            "model_info": {"model.context_length": 8192},
        })

    with httpx.Client(transport=httpx.MockTransport(reply), base_url="http://localhost") as client:
        capabilities = LocalModelProvider(config, client=client).capabilities("qwen2.5:3b")
        assert capabilities.supports_tools
        assert capabilities.supports_structured_output
        assert capabilities.max_context_tokens == 8192


def _ram_percent() -> float:
    values = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith(("MemTotal:", "MemAvailable:")):
            key, amount, *_ = line.split()
            values[key.rstrip(":")] = int(amount)
    return 100 * (1 - values["MemAvailable"] / values["MemTotal"])


def _vram_mb() -> float | None:
    result = subprocess.run(
        ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
        capture_output=True, text=True, check=False,
    )
    if result.returncode:
        return None
    return max(float(line.strip()) for line in result.stdout.splitlines() if line.strip())


def run_live_benchmark() -> list[dict]:
    config = ConfigManager(legacy_json_path=None)
    config.load()
    provider = LocalModelProvider(config)
    cases = [
        ("reasoning", _request("What is 17 * 19? Reply with only the number."), lambda r: "323" in r.content),
        ("instruction", _request("Reply with exactly OR0S_OK and nothing else."), lambda r: r.content.strip() == "OR0S_OK"),
        ("decomposition", _request("List exactly two numbered steps to test a Python function."), lambda r: "1" in r.content and "2" in r.content),
        ("structured", _request("Return JSON with key answer and numeric value 4.", schema={"type": "object", "properties": {"answer": {"type": "integer"}}, "required": ["answer"]}), lambda r: r.structured_output == {"answer": 4}),
        ("tool_use", _request("Use the multiply tool for 6 times 7.", tools=[{"type": "function", "function": {"name": "multiply", "description": "Multiply two integers", "parameters": {"type": "object", "properties": {"a": {"type": "integer"}, "b": {"type": "integer"}}, "required": ["a", "b"]}}}]), lambda r: any(call.get("function", {}).get("name") == "multiply" for call in r.tool_calls)),
        ("context_retention", ModelRequest(messages=[
            ModelMessage(role="user", content="Remember the project word: COBALT."),
            ModelMessage(role="assistant", content="I will remember COBALT."),
            ModelMessage(role="user", content="What was the project word? Reply with only the word."),
        ], max_tokens=64, temperature=0), lambda r: "COBALT" in r.content.upper()),
    ]
    reports = []
    try:
        for model in dict.fromkeys(config.get().models.profiles.values()):
            results = []
            peak_ram, peak_vram = _ram_percent(), _vram_mb()
            for dimension, request, check in cases:
                request.model_name = model
                start = time.perf_counter()
                try:
                    response = provider.infer(request)
                    passed = bool(check(response))
                    error = None
                except ModelProviderError as exc:
                    passed, error = False, str(exc)
                results.append({"dimension": dimension, "passed": passed, "latency_ms": round((time.perf_counter() - start) * 1000), "error": error})
                peak_ram = max(peak_ram, _ram_percent())
                measured_vram = _vram_mb()
                if measured_vram is not None:
                    peak_vram = max(peak_vram or 0, measured_vram)
            latencies = [item["latency_ms"] for item in results]
            reports.append({
                "model": model, "cases": results,
                "score": sum(item["passed"] for item in results) / len(results),
                "avg_latency_ms": round(statistics.mean(latencies)),
                "p95_latency_ms": sorted(latencies)[int(0.95 * (len(latencies) - 1))],
                "peak_ram_percent": round(peak_ram, 2),
                "peak_vram_mb": peak_vram,
                "resource_note": "RAM/VRAM are snapshots after each request, not continuous peaks",
            })
    finally:
        provider.close()
    return reports


if __name__ == "__main__":
    print(json.dumps(run_live_benchmark(), indent=2))
