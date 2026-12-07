# Relatório da Fase F00 — Auditoria e Planejamento Técnico

## Resultado
- **Concluída** (somente auditoria, inventário, matriz de substituição e documentação; nenhum código de aplicação alterado).

## Inspeção
- **Arquivos examinados:**
  - Speech & Voz: [backend/speech/contracts.py](../../../backend/speech/contracts.py), [backend/speech/metrics.py](../../../backend/speech/metrics.py), [backend/speech/pipeline/speech_pipeline.py](../../../backend/speech/pipeline/speech_pipeline.py), [backend/speech/asr/whisper/engine.py](../../../backend/speech/asr/whisper/engine.py), [backend/speech/asr/vad/detector.py](../../../backend/speech/asr/vad/detector.py), [backend/voice.py](../../../backend/voice.py), [backend/wake_daemon.py](../../../backend/wake_daemon.py).
  - Core, Runtime & Modelos: [backend/runtime/conversation/conversation_manager.py](../../../backend/runtime/conversation/conversation_manager.py), [backend/infrastructure/models/provider.py](../../../backend/infrastructure/models/provider.py), [local_provider.py](../../../backend/infrastructure/models/local_provider.py), [llama_cpp_provider.py](../../../backend/infrastructure/models/llama_cpp_provider.py), [openai_provider.py](../../../backend/infrastructure/models/openai_provider.py), [inference_manager.py](../../../backend/infrastructure/models/inference_manager.py), [inference_runtime.py](../../../backend/infrastructure/models/inference_runtime.py), [model_lifecycle.py](../../../backend/infrastructure/models/model_lifecycle.py), [consumption.py](../../../backend/infrastructure/models/consumption.py), [backend/core/model_router.py](../../../backend/core/model_router.py), [backend/core/event_bus.py](../../../backend/core/event_bus.py), [backend/runtime/background/resource_manager.py](../../../backend/runtime/background/resource_manager.py).
  - Bootstrap, Config, Observabilidade, API & Frontend: [backend/app/bootstrap.py](../../../backend/app/bootstrap.py), [backend/app/lifecycle.py](../../../backend/app/lifecycle.py), [backend/config/schema.py](../../../backend/config/schema.py), [backend/config/defaults/default.yaml](../../../backend/config/defaults/default.yaml), [backend/observability/metrics/collector.py](../../../backend/observability/metrics/collector.py), [backend/urls.py](../../../backend/urls.py), [backend/views.py](../../../backend/views.py), [frontend/index.html](../../../frontend/index.html), [frontend/js/app.js](../../../frontend/js/app.js).
  - Documentação Etapa 2 & Testes: [etapa_2_oros.md](../../../etapa_2_oros.md), [PROJECT_CONTEXT.md](../../../PROJECT_CONTEXT.md), [.session-manager/SESSION.md](../../../.session-manager/SESSION.md), [.session-manager/TASKS.md](../../../.session-manager/TASKS.md), [fase-2-7-validation.md](../../../.session-manager/notes/fase-2-7-validation.md), [fase-2-8-validation.md](../../../.session-manager/notes/fase-2-8-validation.md), [fase-2-9-validation.md](../../../.session-manager/notes/fase-2-9-validation.md), [ADR-0004](../../../.session-manager/decisions/0004-inference-concurrency-lifecycle-and-etapa2-closure.md), [tests/speech/test_vad_e2.py](../../../tests/speech/test_vad_e2.py), [tests/speech/test_whisper_pipeline_e2.py](../../../tests/speech/test_whisper_pipeline_e2.py), [tests/benchmarks/benchmark_whisper_f27.py](../../../tests/benchmarks/benchmark_whisper_f27.py), [tests/test_orchestrator_voice_coder.py](../../../tests/test_orchestrator_voice_coder.py), [tests/performance/test_concurrency_e2.py](../../../tests/performance/test_concurrency_e2.py), [tests/integration/test_etapa2_e2e_f29.py](../../../tests/integration/test_etapa2_e2e_f29.py).

## Implementação
- **Arquivos criados:**
  - [docs/voice/AUDIT_REPORT.md](../AUDIT_REPORT.md)
  - [docs/voice/phases/F00_REPORT.md](F00_REPORT.md)
- **Arquivos alterados:**
  - [.session-manager/TASKS.md](../../../.session-manager/TASKS.md) (registro das tarefas `VOICE-F00`..`VOICE-F10` preservando `SPECTOR-VAL-01` e `OROS-F27`).
- **Arquivos removidos:** nenhum.

## Testes
- **Baseline offline executada:** `.venv/bin/pytest -q --ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint` → `300 passed, 1 deselected` (exit code `0`).
- **Verificação de ambiente real:** `nvidia-smi` (`GTX 1650`, `4096 MiB`, `3673 MiB` livres, `compute_cap 7.5`), `lscpu`/`free -h`, `arecord -l`/`aplay -l`, inspeção de `.venv`, cache HuggingFace e `data/voices/`.
- **Session Manager audit:** executado após atualizar `TASKS.md`.

## Desempenho
- Nenhuma alteração de código ou benchmark novo nesta fase (medições reais de ASR/TTS ocorrerão na Fase F02).

## Pendências
- `OROS-F27` (`E2-09`/`E2-10` com voz real do operador) permanece aberta.
- Socket PipeWire (`/run/user/1000`), serviço Ollama local e APIs externas estão isolados fora do sandbox; `libcublas.so.12`, `torch`, `kokoro` e voz Piper `en_US` não estão instalados.

## Próxima fase
- Todos os critérios de conclusão da Fase F00 atendidos.
- Avançar para **Fase F01 — Contratos e arquitetura de voz em tempo real**.
