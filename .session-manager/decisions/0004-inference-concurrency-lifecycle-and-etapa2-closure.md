# ADR-0004: Re-entrant admission scheduling, idle cleanup, and separated telemetry

- Status: accepted
- Date: 2026-12-07
- Deciders: User, Session Manager
- Related tasks: OROS-F28, OROS-F29

## Context
Running local LLMs (`qwen2.5:3b`, `qwen3:4b-instruct`), Faster-Whisper (`small`), and asynchronous background tasks concurrently on a 15 GiB RAM / 4 GB VRAM machine requires deterministic admission ordering, protection against deadlocks when Whisper requests LLM VRAM release (`allow_llm_unload=True`), idle unloading to avoid stale GPU/RAM retention, and strict metric separation between immediate deterministic acknowledgements (`ack_latency_ms`) and actual model inference latencies (`inference_ttft_ms` / `inference_total_ms`).

## Decision
1. **Re-entrant `InferenceManager` scheduling:** Serializar concessões por ordem operacional (`PRIORITIES`), permitir reentrância na mesma thread (`_owner_thread`, `_recursion_depth`) evitando deadlock na liberação de memória durante decodificação de fala, e notificar os listeners do `ResourceManager` fora do lock da condição.
2. **Monitor `ModelLifecycle`:** Integrar `ModelLifecycle` ao `OrosApplication` com limiar e intervalo configurados em `ResourcesConfig` (`schema.py`) para liberar instâncias ociosas com segurança quando não houver fila nem chamada em curso, publicando evento no `EventBus`.
3. **Telemetria §13.1 desacoplada:** Preservar as 11 chaves originais de `MetricsCollector.baseline_snapshot()` e expor `MetricsCollector.inference_metrics_snapshot()`, registrando turnos determinísticos (`response_mode="deterministic"`) separadamente dos tempos de execução do `InferenceRuntime` e do `SpeechPipeline`.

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
