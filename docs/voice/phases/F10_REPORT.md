# Relatório da Fase F10 — Validação Ponta a Ponta e Encerramento

## Resultado
- **Concluída (suíte E2E Local + Híbrido + §14 executada e aprovada offline; 14 documentos §15 completos e indexados; auditoria limpa e `OROS-F27`/`SPECTOR-VAL-01` mantidas honestamente como `blocked`).**

## Inspeção
- Verificados todos os 10 documentos anteriores em [docs/voice/](..) e as ADRs [0005](../../.session-manager/decisions/0005-realtime-voice-runtime-architecture.md) e [0006](../../.session-manager/decisions/0006-voice-model-selection-profiles.md) antes da consolidação dos artefatos finais.
- Verificados [PROJECT_CONTEXT.md](../../PROJECT_CONTEXT.md), [SESSION.md](../../.session-manager/SESSION.md) e [TASKS.md](../../.session-manager/TASKS.md) para fechamento consistente do estado do projeto.

## Implementação
- **Arquivos criados:**
  - [tests/integration/test_voice_e2e_f10.py](../../tests/integration/test_voice_e2e_f10.py) (Cenário A Local real ASR/TTS + Cenário B Híbrido SSE/fallbacks + Cenários de Experiência §14 + exportação opcional de métricas reais)
  - [docs/voice/benchmarks/f10_e2e_results.json](../benchmarks/f10_e2e_results.json)
  - [docs/voice/E2E_VALIDATION_REPORT.md](../E2E_VALIDATION_REPORT.md)
  - [docs/voice/LIMITATIONS_AND_PENDENCIES.md](../LIMITATIONS_AND_PENDENCIES.md)
  - [docs/voice/README.md](../README.md)
  - [docs/voice/phases/F10_REPORT.md](F10_REPORT.md)
- **Arquivos atualizados:**
  - [PROJECT_CONTEXT.md](../../PROJECT_CONTEXT.md)
  - [.session-manager/SESSION.md](../../.session-manager/SESSION.md)
  - [.session-manager/TASKS.md](../../.session-manager/TASKS.md) (`VOICE-F10` → `completed`; `OROS-F27` e `SPECTOR-VAL-01` preservadas em `blocked`)

## Testes
- `OROS_WRITE_F10_REPORT=1 HF_HUB_OFFLINE=1 .venv/bin/pytest -v -s tests/integration/test_voice_e2e_f10.py` → **`3 passed in 37.80s`**.
- Suíte completa de voz/E2E (`tests/speech/` + `tests/integration/test_voice_e2e_f10.py`), regressão offline completa, `backend/manage.py check`, `compileall` e `session_manager.py audit` executados no fechamento final.

## Desempenho
- **Cenário A (real `faster-whisper-small` + real Piper `pt_BR-cadu-medium` + stub LLM):**
  - `asr_partial_ms`: méd. `1054.846 ms`, p95 `1157.0 ms` (`13` amostras)
  - `asr_final_ms`: méd. `1180.333 ms`, p95 `1263.0 ms` (`3` amostras)
  - `tts_first_audio_ms`: méd. `13.164 ms`, mediana `0.313 ms`, p95 `116.994 ms` (`17` amostras)
  - `tts_segment_ms`: méd. `157.458 ms`, p95 `210.92 ms` (`4` amostras)
  - `barge_in_ms`: `0.093 ms`
  - Overlap LLM → TTS comprovado e `15` turnos estáveis com `dropped_frames: 0`.
- **Cenário B (Híbrido):** streaming remoto SSE sem lease GPU + `3` fallbacks explícitos (`connect_error`, `read_timeout`, `budget_exceeded`) preservando contexto SQLite + `15` turnos estáveis.

## Pendências
- Registradas formalmente em [LIMITATIONS_AND_PENDENCIES.md](../LIMITATIONS_AND_PENDENCIES.md):
  - `OROS-F27` (`E2-09` / `E2-10` com corpus real do operador),
  - Validação ao vivo com microfone/alto-falante PipeWire físicos, navegador real e serviços Ollama/OpenAI live,
  - `SPECTOR-VAL-01` (módulo Spector).

## Próxima fase
- Roadmap `F00`–`F10` do O.R.O.S. Realtime Voice Runtime encerrado localmente.
- Próximo passo operacional sugerido: executar `scripts/voice-interactive-test.py --confirm-live-mic` e o benchmark de gravações autorizadas no host para fechar `OROS-F27`.
