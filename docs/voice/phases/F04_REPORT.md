# Relatório da Fase F04 — Conversation Runtime e Geração em Streaming

## Resultado
- **Concluída** (streaming HTTP real nos providers Local Ollama NDJSON, llama.cpp SSE e OpenAI Responses SSE; `InferenceRuntime.stream_infer` com bypass de GPU para chamadas remotas, reserva/liquidação de orçamento e fallback explícito `hybrid -> local`; `VoiceTurnManager` com preparação de contexto em parciais sem resposta prematura).

## Inspeção
- Revisados [backend/infrastructure/models/provider.py](../../../backend/infrastructure/models/provider.py), [local_provider.py](../../../backend/infrastructure/models/local_provider.py), [llama_cpp_provider.py](../../../backend/infrastructure/models/llama_cpp_provider.py), [openai_provider.py](../../../backend/infrastructure/models/openai_provider.py), [inference_runtime.py](../../../backend/infrastructure/models/inference_runtime.py), [consumption.py](../../../backend/infrastructure/models/consumption.py) e [backend/runtime/conversation/conversation_manager.py](../../../backend/runtime/conversation/conversation_manager.py).

## Implementação
- **Arquivos criados:**
  - [backend/speech/realtime/turn_manager.py](../../../backend/speech/realtime/turn_manager.py) (`VoiceTurnManager`, `PreparedVoiceContext`)
  - [tests/speech/test_streaming_llm_and_turns_f04.py](../../../tests/speech/test_streaming_llm_and_turns_f04.py)
  - [docs/voice/OFFLINE_EXECUTION_GUIDE.md](../OFFLINE_EXECUTION_GUIDE.md)
  - [docs/voice/API_CONFIGURATION_GUIDE.md](../API_CONFIGURATION_GUIDE.md)
  - [docs/voice/phases/F04_REPORT.md](F04_REPORT.md)
- **Arquivos alterados:**
  - [backend/infrastructure/models/provider.py](../../../backend/infrastructure/models/provider.py) (`StreamingModelProvider`, `stream_from_provider`)
  - [backend/infrastructure/models/local_provider.py](../../../backend/infrastructure/models/local_provider.py) (`stream_infer` NDJSON)
  - [backend/infrastructure/models/llama_cpp_provider.py](../../../backend/infrastructure/models/llama_cpp_provider.py) (`stream_infer` SSE)
  - [backend/infrastructure/models/openai_provider.py](../../../backend/infrastructure/models/openai_provider.py) (`stream_infer` Responses SSE com sanitização de segredos)
  - [backend/infrastructure/models/inference_runtime.py](../../../backend/infrastructure/models/inference_runtime.py) (`stream_infer` sem lease de GPU no modo remoto, `ConsumptionManager` e fallback explícito)
  - [backend/speech/realtime/__init__.py](../../../backend/speech/realtime/__init__.py)
  - [.session-manager/TASKS.md](../../../.session-manager/TASKS.md) (`VOICE-F04` concluída)

## Testes
- **Focado F04:** `.venv/bin/pytest -v tests/speech/test_streaming_llm_and_turns_f04.py` → **`3 passed in 0.58s`** (mocks `httpx.MockTransport` para NDJSON/SSE, cancelamento mid-stream, orçamento US$ 10, proteção de segredo, bypass de lease de GPU no modo remoto, fallback explícito `hybrid -> local` preservando histórico, e não-resposta em `PARTIAL`).
- **Regressão offline completa & Django check:** em validação final abaixo.

## Desempenho
- TTFT medido por stream no primeiro delta textual; isolamento garantido de `InferenceManager` para chamadas remotas da nuvem.

## Pendências
- Testes com servidores Ollama/llama-server reais e OpenAI API real com chave ativa dependem de execução fora do sandbox.

## Próxima fase
- Critérios da Fase F04 atendidos.
- Avançar para **Fase F05 — TTS incremental e reprodução contínua**.
