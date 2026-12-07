# Relatório da Fase F05 — TTS Incremental e Reprodução Contínua

## Resultado
- **Concluída** (agrupador linguístico `IncrementalTextChunker`, síntese incremental local `PiperIncrementalTtsEngine` + simulador, reprodução contínua `ContinuousAudioPlayback` com anel de referência para AEC e cancelamento imediato por `generation_id`, e pipeline concorrente `IncrementalTtsPipeline`).

## Inspeção
- Revisados [backend/voice.py](../../../backend/voice.py) (`clean_for_speech`, Piper ONNX) e API `PiperVoice.synthesize()` em `.venv`.

## Implementação
- **Arquivos criados:**
  - [backend/speech/realtime/text_chunker.py](../../../backend/speech/realtime/text_chunker.py)
  - [backend/speech/realtime/tts_engine.py](../../../backend/speech/realtime/tts_engine.py)
  - [backend/speech/realtime/playback.py](../../../backend/speech/realtime/playback.py)
  - [backend/speech/realtime/tts_pipeline.py](../../../backend/speech/realtime/tts_pipeline.py)
  - [tests/speech/test_incremental_tts_f05.py](../../../tests/speech/test_incremental_tts_f05.py)
  - [docs/voice/phases/F05_REPORT.md](F05_REPORT.md)
- **Arquivos alterados:**
  - [backend/speech/realtime/__init__.py](../../../backend/speech/realtime/__init__.py)
  - [.session-manager/TASKS.md](../../../.session-manager/TASKS.md) (`VOICE-F05` concluída)

## Testes
- **Focado F05:** `.venv/bin/pytest -v tests/speech/test_incremental_tts_f05.py` → **`4 passed in 1.22s`** (inclui `PiperIncrementalTtsEngine` real com `pt_BR-cadu-medium.onnx`, cancelamento mid-synthesis, reprodução contínua iniciando antes do fim do LLM, ordem estrita `(sequence, chunk_index)`, resiliência a falha de segmento e fence de `generation_id`).
- **Regressão offline completa & Django check:** em validação final abaixo.

## Desempenho
- Piper ONNX segmentado em sub-chunks de `40 ms` permite cancelamento cooperativo dentro de um único segmento e mantém a síntese do próximo trecho paralela à reprodução do anterior.

## Pendências
- Reprodução acústica em alto-falante físico via `pw-play` depende do socket PipeWire no host (fora do sandbox).

## Próxima fase
- Critérios da Fase F05 atendidos.
- Avançar para **Fase F06 — Full duplex, barge-in e cancelamento de eco**.
