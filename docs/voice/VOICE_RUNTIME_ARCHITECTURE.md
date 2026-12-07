# Arquitetura do Voice Runtime em Tempo Real

> Módulos: [backend/speech/realtime/](../../backend/speech/realtime/) · Contratos: [CONTRACTS.md](CONTRACTS.md) · ADR: [ADR-0005](../../.session-manager/decisions/0005-realtime-voice-runtime-architecture.md)

---

## 1. Fluxo Full Duplex Ponta a Ponta

```text
  Microfone contínuo (AudioCaptureProtocol)
        │  AudioFrame (20 ms PCM s16le)
        ▼
  SoftwareEchoCanceller (NLMS + Double-Talk) ◄── Referência do alto-falante
        │                                          (AudioPlaybackProtocol)
        ├──[THINKING / SPEAKING]──► BargeInController
        │                              │ (sustained speech >= 140 ms)
        │                              ▼
        │                     bump generation_id + cancel VoiceCancellationToken
        │                     flush ContinuousAudioPlayback + abort LLM stream
        │
        └──[LISTENING / RECOGNIZING]──► StreamingVad (pre-roll + pausa curta vs fim de turno)
                                           │
                                           ▼
                                  StreamingAsrProtocol (WindowedStreamingAsrEngine)
                                    ├─ partial ──► VoiceTurnManager (prepara contexto; NÃO responde)
                                    └─ final   ──► ResidualTextEchoGuard
                                                      │
                                                      ▼
                                             VoiceTurnManager
                                               ├─ Local: Ollama / llama.cpp stream
                                               └─ Hybrid: OpenAI Responses SSE (fallback local explícito)
                                                      │ LlmStreamChunk deltas
                                                      ▼
                                             IncrementalTextChunker (pontuação / limites linguísticos)
                                                      │ TtsSegmentRequest (turn_id, generation_id, seq)
                                                      ▼
                                             IncrementalTtsPipeline ──► ContinuousAudioPlayback
```

## 2. Garantias Arquiteturais
1. **Sem bloqueio de captura:** `ContinuousAudioCapture` opera em thread separada com fila limitada (`DROP_OLDEST`) e permanece ativo durante `THINKING` e `SPEAKING`.
2. **Cercamento por geração (`turn_id`, `generation_id`):** Cada interrupção incrementa `generation_id`, cancela o `VoiceCancellationToken` hierárquico, limpa a fila do `ContinuousAudioPlayback` e descarta quaisquer chunks residuais de gerações antigas.
3. **Sem resposta prematura:** `AsrEventType.PARTIAL` atualiza legenda e contexto especulativo; a geração de resposta ocorre somente em `AsrEventType.FINAL`.
4. **Híbrido sem contenção de GPU:** Inferência remota via OpenAI não adquire o lease local do `InferenceManager`.
