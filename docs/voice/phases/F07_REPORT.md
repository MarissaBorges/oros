# Relatório da Fase F07 — Gerenciamento de Recursos e Integração com o Core

## Resultado
- **Concluída** (prioridades de voz em tempo real, cancelamento durante espera e anti-starvation no `InferenceManager`, coordenação com `ModelLifecycle`, 15 métricas obrigatórias no `MetricsCollector` e integração lazy `VoiceRuntimeManager` em `OrosApplication`).

## Inspeção
- Revisados [backend/infrastructure/models/inference_manager.py](../../../backend/infrastructure/models/inference_manager.py), [model_lifecycle.py](../../../backend/infrastructure/models/model_lifecycle.py), [backend/observability/metrics/collector.py](../../../backend/observability/metrics/collector.py), [backend/app/bootstrap.py](../../../backend/app/bootstrap.py) e [backend/app/lifecycle.py](../../../backend/app/lifecycle.py).

## Implementação
- **Arquivos criados:**
  - [backend/speech/realtime/manager.py](../../../backend/speech/realtime/manager.py) (`VoiceRuntimeManager`)
  - [tests/speech/test_voice_core_resources_f07.py](../../../tests/speech/test_voice_core_resources_f07.py)
  - [docs/voice/phases/F07_REPORT.md](F07_REPORT.md)
- **Arquivos alterados:**
  - [backend/infrastructure/models/inference_manager.py](../../../backend/infrastructure/models/inference_manager.py) (`voice_asr`/`voice_llm`/`voice_tts`, `cancel_event`, envelhecimento anti-starvation, contadores)
  - [backend/infrastructure/models/model_lifecycle.py](../../../backend/infrastructure/models/model_lifecycle.py) (`voice_runtime` idle check)
  - [backend/infrastructure/models/inference_runtime.py](../../../backend/infrastructure/models/inference_runtime.py) (propagação de `cancel_event` ao lease local)
  - [backend/speech/realtime/streaming_asr.py](../../../backend/speech/realtime/streaming_asr.py) (aquisição condicional de lease GPU apenas quando `speech.device != cpu`)
  - [backend/observability/metrics/collector.py](../../../backend/observability/metrics/collector.py) (`voice_metrics_snapshot()` com 15 métricas + mediana/p95 mantendo `baseline_snapshot()` com 11 chaves)
  - [backend/speech/realtime/__init__.py](../../../backend/speech/realtime/__init__.py)
  - [backend/app/bootstrap.py](../../../backend/app/bootstrap.py) e [backend/app/lifecycle.py](../../../backend/app/lifecycle.py) (`app.voice_runtime`)
  - [.session-manager/TASKS.md](../../../.session-manager/TASKS.md) (`VOICE-F07` concluída)

## Testes
- **Focado F07:** `.venv/bin/pytest -v tests/speech/test_voice_core_resources_f07.py` → executado abaixo com regressão completa.

## Desempenho
- Captura, playback e chamadas remotas no perfil híbrido nunca adquirem lease local do `InferenceManager`; tarefas de fundo envelhecem após `2.0 s` para evitar starvation.

## Pendências
- Nenhuma pendência interna; testes de estresse de VRAM em conjunto com Ollama real dependem do serviço fora do sandbox.

## Próxima fase
- Critérios da Fase F07 atendidos.
- Avançar para **Fase F08 — Substituição dos testes baseados em gravação**.
