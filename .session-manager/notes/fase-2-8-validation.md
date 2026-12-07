# Validação `OROS-F28` — InferenceManager, ModelLifecycle, Coordenação LLM/Whisper, Métricas Separadas e Recovery

> Data: 2026-12-07 · Workspace: `/home/borges/dev/oros` · Branch: `main`
> Referências: [etapa_2_oros.md](../../etapa_2_oros.md) §9, §13.1, [etapa-2-wbs.md](etapa-2-wbs.md), [TASKS.md](../TASKS.md), [ADR-0004](../decisions/0004-inference-concurrency-lifecycle-and-etapa2-closure.md)

---

## 1. Arquitetura Entregue

1. **`InferenceManager` Reentrante por Prioridade ([inference_manager.py](file:///home/borges/dev/oros/backend/infrastructure/models/inference_manager.py)):**
   - Fila de admissão com prioridades explícitas alinhadas à §9.3 (`conversation`: 0, `whisper`: 0, `research`: 1, `diagnostics`: 1, `specialist`: 1, `indexing`: 2, `background`: 2).
   - Reentrância na mesma thread (`_owner_thread`, `_recursion_depth`) para evitar deadlock quando o fluxo do Whisper adquire `lease("whisper")` e chama `InferenceRuntime.unload_active()` dentro da própria concessão.
   - Suporte a `timeout` com limpeza garantida de `_waiters` e listeners de estado (`add_state_listener`) notificados fora do `Condition` para sincronizar `ResourceManager.set_inference_active(active)` sem inversão de locks.

2. **`ModelLifecycle` ([model_lifecycle.py](file:///home/borges/dev/oros/backend/infrastructure/models/model_lifecycle.py), [bootstrap.py](file:///home/borges/dev/oros/backend/app/bootstrap.py), [lifecycle.py](file:///home/borges/dev/oros/backend/app/lifecycle.py)):**
   - Monitor leve em daemon thread (`oros-model-lifecycle`) iniciado em `OrosApplication.start()` e encerrado em `OrosApplication.stop()`, governado por `resources.model_idle_unload_seconds` (`300.0` s) e `resources.lifecycle_poll_interval_seconds` (`15.0` s) em [schema.py](file:///home/borges/dev/oros/backend/config/schema.py) e [default.yaml](file:///home/borges/dev/oros/backend/config/defaults/default.yaml).
   - Executa `check_idle_once()` sobre `InferenceRuntime.unload_if_idle()` e `SpeechPipeline.unload_if_idle()`, emitindo `model.unloaded` no `EventBus` e log estruturado `model.idle_unloaded`.

3. **Coordenação LLM/Whisper sem Deadlock ([speech_pipeline.py](file:///home/borges/dev/oros/backend/speech/pipeline/speech_pipeline.py), [engine.py](file:///home/borges/dev/oros/backend/speech/asr/whisper/engine.py)):**
   - `SpeechPipeline.transcribe()` mantém a filtragem rápida de silêncio por VAD PCM **fora** do lease e adquire `inference_manager.lease("whisper")` ao redor da decodificação Whisper (incluindo fallback e eventual `allow_llm_unload=True`).
   - `FasterWhisperEngine` rastreia `_last_used` e expõe `unload_if_idle(idle_seconds)` coordenado com o estado ocupado/em espera do `InferenceManager`.

4. **Separação Explícita de Métricas (§13.1) e Resposta Imediata (§9.2) ([collector.py](file:///home/borges/dev/oros/backend/observability/metrics/collector.py), [conversation_manager.py](file:///home/borges/dev/oros/backend/runtime/conversation/conversation_manager.py), [inference_runtime.py](file:///home/borges/dev/oros/backend/infrastructure/models/inference_runtime.py)):**
   - `ModelUsage` estendido com `ttft_ms` e `load_ms` preenchidos por `LocalModelProvider` (`load_duration`, `prompt_eval_duration`) e `LlamaCppModelProvider` (`timings.prompt_ms`).
   - `MetricsCollector.baseline_snapshot()` preserva exatamente as 11 chaves originais da Etapa 1; `MetricsCollector.inference_metrics_snapshot()` separa explicitamente `ack_latency_ms` (apenas confirmações determinísticas, `response_mode="deterministic"`) de `inference_ttft_ms`, `inference_total_ms`, `inference_load_ms`, `tokens_per_second` e `whisper_latency_ms`.
   - `ConversationManager` reconhece os comandos de diagnóstico da §9.2 (`"verifica meu computador"` etc.) e nunca registra respostas de LLM direto em `ack_latency_ms`.
   - Correção de corrida em `BackgroundExecutionRuntime.wait_for_task()` ([task_scheduler.py](file:///home/borges/dev/oros/backend/runtime/background/task_scheduler.py)) garantindo que a limpeza final (`mark_finished` após `progress_reporter.report("completed")`) conclua antes do retorno do waiter.

---

## 2. Evidências de Verificação (2026-12-07)

- **Suíte F28 + Speech + Runtime + Observabilidade + Fundação:**
  - Comando: `.venv/bin/pytest -v tests/unit/test_inference_manager_f28.py tests/performance/test_concurrency_e2.py tests/speech/ tests/integration/test_runtime_execution.py tests/integration/test_phase19_e2e_observability.py tests/integration/test_fnd_foundation.py`
  - Resultado: **`31 passed in 3.80s`**:
    - [test_inference_manager_f28.py](file:///home/borges/dev/oros/tests/unit/test_inference_manager_f28.py) (5 testes): prioridade `conversation`/`whisper` > `indexing`, bloqueio de `unload_if_idle` sob concorrência, reentrância na mesma thread + listener de estado, limpeza de `_waiters` em `timeout`, e `ModelLifecycle` descarregando LLM + Whisper ociosos com evento `model.unloaded`.
    - [test_concurrency_e2.py](file:///home/borges/dev/oros/tests/performance/test_concurrency_e2.py) (3 testes — `E2-11`, `E2-12`, `E2-13`, `E2-16`): conversa determinística não bloqueada (`ack_latency_ms < 250.0` ms) separada de `inference_ttft_ms` (`82.5` ms) e `inference_total_ms` (`>= 180.0` ms) com descoberta proativa (`INITIATIVE_DETECTED`); concorrência LLM + Whisper sem deadlock com prioridade sobre `indexing`, `allow_llm_unload=True` e `ModelLifecycle.check_idle_once()`; recuperação de 3 tarefas idempotentes interrompidas com checkpoints + gate `AWAITING_APPROVAL` para tarefa não-idempotente (`task_recovery_rate == 1.0`).
- **Regressão completa offline (pós-ajuste em `task_scheduler.py`):**
  - Comando: `.venv/bin/pytest -q --ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint`
  - Resultado: **exit code 0 (`298` testes executados e aprovados, `1` deselecionado)**.
- **Django check & higiene:**
  - `.venv/bin/python backend/manage.py check`: `System check identified no issues (0 silenced).`
  - `git diff --check`: limpo.
