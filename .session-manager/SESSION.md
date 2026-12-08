# Session Snapshot

- Updated: 2026-12-07 (America/Sao_Paulo); O.R.O.S. `main`.
- Active: Voice Runtime Contínuo (`VOICE-F00`..`VOICE-F10`) concluído e validado offline/E2E ([docs/voice/README.md](../docs/voice/README.md)). Etapa 2 concluída em modo offline/local; `OROS-F27` e `SPECTOR-VAL-01` permanecem honestamente `blocked` aguardando validações externas no host.
- Changes (`VOICE-F00`..`VOICE-F10`):
  - `VOICE-F01`..`VOICE-F07`: Contratos `backend/contracts/voice.py`, perfis `local`/`hybrid` sem troca silenciosa, captura contínua, VAD/ASR por janelas (`FasterWhisperEngine`), streaming `Local`/`LlamaCpp`/`OpenAI` + `VoiceTurnManager` com fallback explícito preservando histórico, chunker + Piper ONNX incremental + playback contínuo, sessão full duplex com AEC NLMS + `BargeInController`, prioridades no `InferenceManager`, `ModelLifecycle`, 15+ métricas no `MetricsCollector` e `VoiceRuntimeManager` em `OrosApplication`.
  - `VOICE-F08`..`VOICE-F10`: Suíte em 3 níveis + CLI interativa ([scripts/voice-interactive-test.py](../scripts/voice-interactive-test.py)), API `/api/voice/realtime/*` + SSE + UI (`#rt-voice-hud`), suíte E2E [test_voice_e2e_f10.py](../tests/integration/test_voice_e2e_f10.py) (Cenário A/B + §14) e os 14 documentos obrigatórios em [docs/voice/README.md](../docs/voice/README.md).
- Decisions: [ADR-0004](decisions/0004-inference-concurrency-lifecycle-and-etapa2-closure.md), [ADR-0005](decisions/0005-realtime-voice-runtime-architecture.md), [ADR-0006](decisions/0006-voice-model-selection-profiles.md).
- Pendencies:
  1. `OROS-F27` e Áudio Físico: validar no host fora do sandbox com microfone/alto-falante PipeWire (`scripts/voice-interactive-test.py --confirm-live-mic`), navegador live e gravações humanas reais (`benchmark_whisper_f27.py --manifest <caminho>`).
  2. Serviços Live: validar streaming Ollama CUDA `sm_75` (`local`) e OpenAI API real (`hybrid`) fora do sandbox ([LIMITATIONS_AND_PENDENCIES.md](../docs/voice/LIMITATIONS_AND_PENDENCIES.md)).
  3. Spector: `SPECTOR-VAL-01` (`docs/spector/OPERATIONS.md`) e unificação do caminho legado Django/OpenJarvis.
  4. Interface v2 (`OROS-UI-V2-01`): melhorar a aba Knowledge em `frontend-v2-test/`.
- Next: executar teste interativo em microfone real no host (`--confirm-live-mic`) e fechar `OROS-F27`, ou prosseguir para `SPECTOR-VAL-01`.
