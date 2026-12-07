# Relatório da Fase F02 — Benchmark e Seleção dos Modelos

## Resultado
- **Concluída** (benchmark real em subprocessos isolados para ASR e TTS locais, sondagem de hardware e pacotes, cálculo de orçamento conjunto em 4 GB VRAM e ADR-0006 de seleção).

## Inspeção
- Verificado `piper.PiperVoice.synthesize()` em `.venv` retornando `AudioChunk` incremental por sentença (`sample_rate=22050`, `audio_int16_bytes`).
- Sondados `nvidia-smi`, `ctranslate2.get_cuda_device_count()`, `default_cuda_ready()`, pacotes Python instalados e `data/voices/*.onnx`.

## Implementação
- **Arquivos criados:**
  - [tests/benchmarks/benchmark_voice_models_f02.py](../../../tests/benchmarks/benchmark_voice_models_f02.py)
  - [docs/voice/benchmarks/f02_benchmark_results.json](../benchmarks/f02_benchmark_results.json)
  - [docs/voice/MODEL_BENCHMARK_F02.md](../MODEL_BENCHMARK_F02.md)
  - [docs/voice/MODEL_INSTALLATION_GUIDE.md](../MODEL_INSTALLATION_GUIDE.md)
  - [tests/speech/test_voice_benchmark_f02.py](../../../tests/speech/test_voice_benchmark_f02.py)
  - [.session-manager/decisions/0006-voice-model-selection-profiles.md](../../../.session-manager/decisions/0006-voice-model-selection-profiles.md)
  - [docs/voice/phases/F02_REPORT.md](F02_REPORT.md)
- **Arquivos alterados:**
  - [.session-manager/TASKS.md](../../../.session-manager/TASKS.md) (`VOICE-F02` concluída).

## Testes
- **Benchmark real offline:** `HF_HUB_OFFLINE=1 .venv/bin/python tests/benchmarks/benchmark_voice_models_f02.py --json-out docs/voice/benchmarks/f02_benchmark_results.json` → exit code `0`.
- **Focado F02:** `.venv/bin/pytest -v tests/speech/test_voice_benchmark_f02.py` → executado abaixo com regressão completa.

## Desempenho
- **ASR (`cpu/int8`, 4 threads):**
  - `faster-whisper-base`: load `395.60 ms`, RSS delta `524.95 MiB`, parcial 1s `425.95 ms`, final `572.80 ms` (p95 `717.29 ms`), WER PT-BR `0.4019`.
  - `faster-whisper-small`: load `614.15 ms`, RSS delta `1182.52 MiB`, parcial 1s `1224.83 ms`, final `1553.00 ms` (p95 `2046.73 ms`), WER PT-BR `0.2895`.
- **TTS (`piper-onnx`, CPU):**
  - `pt_BR-cadu-medium`: load `221.52 ms`, RSS delta `165.42 MiB`, TTFA `105.37 ms`, segmento `98.49 ms`, RTF `0.0415`, cancelamento `83.94 ms`, VRAM `0 MiB`.
  - `pt_BR-faber-medium`: TTFA `72.62 ms`, segmento `64.98 ms`, RTF `0.0294`, cancelamento `48.95 ms`.
  - `pt_BR-jeff-medium`: TTFA `83.31 ms`, segmento `68.08 ms`, RTF `0.0309`, cancelamento `50.54 ms`.
- **Orçamento conjunto (GTX 1650 `3673 MiB` livres):** Perfil Local `2200 MiB` (`qwen2.5:3b` + `small` CPU + `cadu` CPU, folga `1473 MiB`); Perfil Híbrido `0 MiB` local no LLM.

## Pendências
- `Qwen3-ASR`, `Kokoro`, `torch` e voz Piper `en_US` não estão instalados localmente (documentados em [MODEL_INSTALLATION_GUIDE.md](../MODEL_INSTALLATION_GUIDE.md)).
- `libcublas.so.12` ausente no ambiente atual impede uso de `faster-whisper` na GPU; caso instalada futuramente, o Perfil Híbrido pode mover ASR para GPU.

## Próxima fase
- Critérios da Fase F02 atendidos.
- Avançar para **Fase F03 — Streaming ASR e captura contínua**.
