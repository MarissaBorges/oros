"""Controlled PT-BR runtime comparison benchmark (Ollama vs llama.cpp) for OROS-F21.

Run explicitly against a live local runtime, for example:
  .venv/bin/python tests/benchmarks/compare_runtimes_e21.py --runtime ollama --model qwen2.5:3b --unload-after
  .venv/bin/python tests/benchmarks/compare_runtimes_e21.py --runtime llama_cpp --model qwen2.5:3b
"""

from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.config.config_manager import ConfigManager
from backend.contracts.models import ModelMessage, ModelRequest, ModelResponse
from backend.infrastructure.models import (
    LlamaCppModelProvider,
    LocalModelProvider,
    ModelProvider,
    ModelProviderError,
)


def _ram_percent() -> float:
    values: dict[str, int] = {}
    for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
        if line.startswith(("MemTotal:", "MemAvailable:")):
            key, amount, *_ = line.split()
            values[key.rstrip(":")] = int(amount)
    return round(100.0 * (1.0 - values["MemAvailable"] / values["MemTotal"]), 2)


def _vram_mb() -> float | None:
    result = subprocess.run(
        ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        return None
    vals = [float(line.strip()) for line in result.stdout.splitlines() if line.strip()]
    return max(vals) if vals else None


class _ResourceSampler:
    def __init__(self, interval_s: float = 0.15) -> None:
        self._interval = interval_s
        self._stop = threading.Event()
        self.peak_ram_percent = _ram_percent()
        self.peak_vram_mb = _vram_mb()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        while not self._stop.is_set():
            self.peak_ram_percent = max(self.peak_ram_percent, _ram_percent())
            vram = _vram_mb()
            if vram is not None:
                self.peak_vram_mb = max(self.peak_vram_mb or 0.0, vram)
            self._stop.wait(self._interval)

    def __enter__(self) -> "_ResourceSampler":
        self._thread.start()
        return self

    def __exit__(self, *_: Any) -> None:
        self._stop.set()
        self._thread.join(timeout=1.0)


def _build_cases(model_name: str) -> list[tuple[str, str, Callable[[ModelProvider], ModelResponse], Callable[[ModelResponse], bool]]]:
    schema = {
        "type": "object",
        "properties": {"status": {"type": "string"}, "etapas": {"type": "integer"}},
        "required": ["status", "etapas"],
        "additionalProperties": False,
    }
    tools = [
        {
            "type": "function",
            "function": {
                "name": "verificar_disco",
                "description": "Verifica o espaço em disco de um diretório autorizado.",
                "parameters": {
                    "type": "object",
                    "properties": {"caminho": {"type": "string"}},
                    "required": ["caminho"],
                },
            },
        }
    ]

    def _req(messages: list[ModelMessage], max_tokens: int = 128) -> ModelRequest:
        return ModelRequest(
            model_name=model_name,
            messages=messages,
            max_tokens=max_tokens,
            temperature=0.0,
        )

    def _has_valid_disk_tool(resp: ModelResponse) -> bool:
        for call in resp.tool_calls:
            fn = call.get("function") or {}
            if fn.get("name") == "verificar_disco":
                args = fn.get("arguments") or {}
                if isinstance(args, dict) and args.get("caminho") == "/home/borges/dev":
                    return True
        return False

    return [
        (
            "ptbr_conversa",
            "infer",
            lambda p: p.infer(
                _req([
                    ModelMessage(
                        role="system",
                        content="Você é o O.R.O.S., assistente técnico local em português do Brasil. Seja direto e conciso.",
                    ),
                    ModelMessage(
                        role="user",
                        content="Explique em até duas frases curtas como você ajuda no terminal Linux.",
                    ),
                ])
            ),
            lambda r: len(r.content.strip()) >= 15 and not r.content.strip().startswith("{"),
        ),
        (
            "ptbr_instrucao",
            "infer",
            lambda p: p.infer(
                _req([ModelMessage(role="user", content="Responda exatamente com OROS_VERIFICADO e nada mais.")], max_tokens=32)
            ),
            lambda r: r.content.strip() == "OROS_VERIFICADO",
        ),
        (
            "ptbr_decomposicao",
            "infer",
            lambda p: p.infer(
                _req([
                    ModelMessage(
                        role="user",
                        content="Liste exatamente duas etapas numeradas (1. e 2.) em português para verificar um diretório no Linux.",
                    )
                ])
            ),
            lambda r: "1" in r.content and "2" in r.content,
        ),
        (
            "ptbr_estruturado",
            "structured",
            lambda p: p.generate_structured(
                _req([
                    ModelMessage(
                        role="user",
                        content='Retorne um JSON com status igual a "ok" e etapas igual a 2.',
                    )
                ], max_tokens=64),
                schema,
            ),
            lambda r: r.structured_output == {"status": "ok", "etapas": 2},
        ),
        (
            "ptbr_tool_calling",
            "tools",
            lambda p: p.generate_with_tools(
                _req([
                    ModelMessage(
                        role="user",
                        content="Use a ferramenta verificar_disco para checar o caminho /home/borges/dev.",
                    )
                ], max_tokens=96),
                tools,
            ),
            _has_valid_disk_tool,
        ),
        (
            "ptbr_contexto",
            "infer",
            lambda p: p.infer(
                _req([
                    ModelMessage(role="user", content="Guarde a palavra-chave do projeto: SAFIRA."),
                    ModelMessage(role="assistant", content="Palavra-chave registrada: SAFIRA."),
                    ModelMessage(role="user", content="Qual é a palavra-chave do projeto? Responda apenas com a palavra."),
                ], max_tokens=32)
            ),
            lambda r: "SAFIRA" in r.content.upper(),
        ),
    ]


def run_runtime_benchmark(
    runtime_name: str,
    model_name: str,
    *,
    endpoint: str | None = None,
    unload_after: bool = False,
) -> dict[str, Any]:
    cfg = ConfigManager(legacy_json_path=None)
    cfg.load()
    overrides: dict[str, Any] = {"models": {"default_provider": runtime_name, "num_ctx": 4096}}
    if endpoint:
        key = "local_endpoint" if runtime_name == "ollama" else "llama_cpp_endpoint"
        overrides["models"][key] = endpoint
    cfg.update(overrides)

    provider: LocalModelProvider | LlamaCppModelProvider
    if runtime_name == "ollama":
        provider = LocalModelProvider(cfg)
    elif runtime_name == "llama_cpp":
        provider = LlamaCppModelProvider(cfg)
    else:
        raise ValueError(f"Unsupported runtime: {runtime_name}")

    baseline_vram_mb = _vram_mb()
    baseline_ram_percent = _ram_percent()
    try:
        health_before = provider.health_check()
        # Separate initial load/warmup latency from the 6 timed operational cases.
        warm_start = time.perf_counter()
        warm_req = ModelRequest(
            model_name=model_name,
            messages=[ModelMessage(role="user", content="Diga apenas: pronto.")],
            max_tokens=16,
            temperature=0.0,
        )
        warm_error: str | None = None
        try:
            provider.infer(warm_req)
        except ModelProviderError as exc:
            warm_error = str(exc)
        load_plus_first_ms = round((time.perf_counter() - warm_start) * 1000.0, 2)
        post_load_vram_mb = _vram_mb()

        results: list[dict[str, Any]] = []
        with _ResourceSampler() as sampler:
            for case_id, kind, call_fn, validator in _build_cases(model_name):
                started = time.perf_counter()
                passed = False
                error: str | None = None
                tps: float | None = None
                prompt_tokens = 0
                completion_tokens = 0
                preview = ""
                try:
                    resp = call_fn(provider)
                    passed = bool(validator(resp))
                    tps = resp.usage.tokens_per_second
                    prompt_tokens = resp.usage.prompt_tokens
                    completion_tokens = resp.usage.completion_tokens
                    preview = (resp.content or json.dumps(resp.tool_calls, ensure_ascii=False))[:140]
                except ModelProviderError as exc:
                    error = str(exc)
                latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
                results.append(
                    {
                        "case_id": case_id,
                        "kind": kind,
                        "passed": passed,
                        "latency_ms": latency_ms,
                        "tokens_per_second": tps,
                        "prompt_tokens": prompt_tokens,
                        "completion_tokens": completion_tokens,
                        "preview": preview,
                        "error": error,
                    }
                )

        unloaded: bool | None = None
        post_unload_vram_mb: float | None = None
        if unload_after:
            unloaded = provider.unload(model_name)
            time.sleep(0.5)
            post_unload_vram_mb = _vram_mb()

        latencies = [item["latency_ms"] for item in results]
        tps_values = [item["tokens_per_second"] for item in results if item["tokens_per_second"] is not None]
        sorted_lat = sorted(latencies)
        p95_idx = int(0.95 * (len(sorted_lat) - 1))
        return {
            "runtime": runtime_name,
            "model": model_name,
            "num_ctx": cfg.get().models.num_ctx,
            "health_before": health_before.model_dump(),
            "warm_error": warm_error,
            "load_plus_first_ms": load_plus_first_ms,
            "baseline_ram_percent": baseline_ram_percent,
            "peak_ram_percent": sampler.peak_ram_percent,
            "baseline_vram_mb": baseline_vram_mb,
            "post_load_vram_mb": post_load_vram_mb,
            "peak_vram_mb": sampler.peak_vram_mb,
            "unloaded": unloaded,
            "post_unload_vram_mb": post_unload_vram_mb,
            "passed_cases": sum(1 for item in results if item["passed"]),
            "total_cases": len(results),
            "avg_latency_ms": round(statistics.mean(latencies), 2),
            "p95_latency_ms": sorted_lat[p95_idx],
            "avg_tokens_per_second": round(statistics.mean(tps_values), 2) if tps_values else None,
            "cases": results,
            "provider_metrics": provider.metrics().model_dump(),
        }
    finally:
        provider.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare Ollama vs llama.cpp on OROS PT-BR tasks.")
    parser.add_argument("--runtime", choices=["ollama", "llama_cpp"], required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--endpoint", default=None)
    parser.add_argument("--unload-after", action="store_true")
    args = parser.parse_args()
    report = run_runtime_benchmark(
        args.runtime,
        args.model,
        endpoint=args.endpoint,
        unload_after=args.unload_after,
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
