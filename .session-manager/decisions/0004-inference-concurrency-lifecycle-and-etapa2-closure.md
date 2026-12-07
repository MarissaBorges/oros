# ADR-0004: Inference Concurrency Admission, Idle Model Lifecycle, and Separated Latency Telemetry

- Status: accepted
- Date: 2026-12-07
- Deciders: User, Session Manager
- Related tasks: OROS-F28, OROS-F29

## Context
Running local LLMs (`qwen2.5:3b`, `qwen3:4b-instruct`), Faster-Whisper (`small`), and asynchronous background tasks concurrently on a 15 GiB RAM / 4 GB VRAM machine requires deterministic admission ordering, protection against deadlocks when Whisper requests LLM VRAM release (`allow_llm_unload=True`), idle unloading to avoid stale GPU/RAM retention, and strict metric separation between immediate deterministic acknowledgements (`ack_latency_ms`) and actual model inference latencies (`inference_ttft_ms` / `inference_total_ms`).

## Decision
1. **Same-thread re-entrant priority `InferenceManager`:** Serialize model leases by operational priority (`conversation`/`whisper`: 0, `research`/`diagnostics`/`specialist`: 1, `indexing`/`background`: 2), allow same-thread re-entrancy (`_owner_thread`, `_recursion_depth`) so `SpeechPipeline.transcribe` (`lease("whisper")`) can invoke `InferenceRuntime.unload_active()` without deadlocking, and notify `ResourceManager.set_inference_active()` outside the condition lock.
2. **Managed `ModelLifecycle` monitor:** Introduce `ModelLifecycle` wired into `OrosApplication.start()`/`stop()` and `health_check()` using `resources.model_idle_unload_seconds` (`300.0` s) and `resources.lifecycle_poll_interval_seconds` (`15.0` s) to unload idle LLM and Whisper instances safely only when no inference or waiter is active, publishing `model.unloaded` events.
3. **Strict telemetry separation (§13.1):** Preserve the 11 Etapa 1 baseline keys in `MetricsCollector.baseline_snapshot()` while adding `MetricsCollector.inference_metrics_snapshot()`, ensuring `ConversationalRuntime` only records `response_mode="deterministic"` turns into `ack_latency_ms` and `InferenceRuntime` / `SpeechPipeline` record `inference_ttft_ms`, `inference_total_ms`, `inference_load_ms`, `tokens_per_second`, and `whisper_latency_ms` independently.

## Alternatives considered
- **Separate locks for LLM and Whisper:** Rejected because `allow_llm_unload=True` bridges both pipelines and separate locks would allow concurrent GPU contention or lock-order deadlocks.
- **Replacing `MetricsCollector.baseline_snapshot()` keys:** Rejected to preserve full backward compatibility with Etapa 1 §14.3 observability contracts and existing integration tests.

## Consequences
- **Positive:** Eliminates Whisper/LLM unload deadlocks, guarantees conversational priority over background indexing, reclaims VRAM/RAM after idle periods, and satisfies Etapa 2 §13.1 honesty rules for ack vs inference metrics.
- **Negative:** Adds one lightweight daemon thread (`oros-model-lifecycle`) during `OrosApplication` lifetime when running, cleanly joined on `stop()`.

## Evidence and references
- [fase-2-8-validation.md](../notes/fase-2-8-validation.md)
- [backend/infrastructure/models/inference_manager.py](../../backend/infrastructure/models/inference_manager.py)
- [backend/infrastructure/models/model_lifecycle.py](../../backend/infrastructure/models/model_lifecycle.py)
- [backend/observability/metrics/collector.py](../../backend/observability/metrics/collector.py)
