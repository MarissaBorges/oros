# Relatório da Fase F03 — Streaming ASR e Captura Contínua

## Resultado
- **Concluída** (captura contínua não-bloqueante via `pw-record`/`parecord`/`arecord`, simulador PCM/WAV, `StreamingVad` com pre-roll e tolerância a pausas curtas, `IncrementalTextMerger` e `WindowedStreamingAsrEngine` integrado ao `FasterWhisperEngine` com detecção PT-BR/EN e cancelamento).

## Inspeção
- Revisados [backend/speech/asr/whisper/engine.py](../../../backend/speech/asr/whisper/engine.py), [backend/speech/asr/vad/detector.py](../../../backend/speech/asr/vad/detector.py) e [backend/wake_daemon.py](../../../backend/wake_daemon.py) para reaproveitar coordenação de VRAM, vocabulário YAML, pós-correção conservadora e gate de confiança.

## Implementação
- **Arquivos criados:**
  - [backend/speech/realtime/capture.py](../../../backend/speech/realtime/capture.py) (`ContinuousAudioCapture`, `SimulatedAudioCapture`, `list_audio_devices`, `build_capture_command`)
  - [backend/speech/realtime/streaming_vad.py](../../../backend/speech/realtime/streaming_vad.py) (`StreamingVad`, `StreamingVadOutcome`)
  - [backend/speech/realtime/streaming_asr.py](../../../backend/speech/realtime/streaming_asr.py) (`IncrementalTextMerger`, `WindowedStreamingAsrEngine`)
  - [tests/speech/test_streaming_asr_f03.py](../../../tests/speech/test_streaming_asr_f03.py)
  - [docs/voice/phases/F03_REPORT.md](F03_REPORT.md)
- **Arquivos alterados:**
  - [backend/speech/realtime/__init__.py](../../../backend/speech/realtime/__init__.py)
  - [.session-manager/TASKS.md](../../../.session-manager/TASKS.md) (`VOICE-F03` concluída)

## Testes
- **Focado F03:** `HF_HUB_OFFLINE=1 .venv/bin/pytest -v tests/speech/test_streaming_asr_f03.py` → **`5 passed in 4.17s`** (inclui captura simulada com pipe e descarte controlado, VAD com pre-roll e pausa curta vs longa, deduplicação de texto em janelas, cancelamento e fluxo real Piper → `FasterWhisperEngine` em modo `windowed_incremental`).
- **Regressão offline completa & Django check:** em validação final abaixo.

## Desempenho
- `WindowedStreamingAsrEngine` declara explicitamente `StreamingMode.WINDOWED_INCREMENTAL`, usando `beam_size=1` em parciais periódicas e `beam_size=cfg.speech.beam_size` na consolidação final com retenção de sobreposição acústica (`window_overlap_ms`).

## Pendências
- Captura ao vivo no microfone físico via PipeWire (`pw-record`) depende do socket `/run/user/1000` no host (fora do sandbox); listagem ALSA real verificada.

## Próxima fase
- Critérios da Fase F03 atendidos.
- Avançar para **Fase F04 — Conversation Runtime e geração em streaming**.
