# Session Snapshot

- Updated: 2026-12-07 (America/Sao_Paulo); O.R.O.S. `main`.
- Active: Etapa 2 concluída em modo offline/local (`OROS-F28` e `OROS-F29` finalizadas; `OROS-F27` permanece `blocked` exclusivamente pela validação em corpus de voz real do operador). Spector (F00–F20) segue implementado com pendências externas.
- Changes (`OROS-F28` / `OROS-F27` / `OROS-F29`):
  - `OROS-F28` (commit `1f59de3`): `InferenceManager` reentrante por prioridade, `ModelLifecycle` (`model_lifecycle.py`), coordenação `SpeechPipeline`/`FasterWhisperEngine` sem deadlock, `MetricsCollector.inference_metrics_snapshot()`, `ConversationManager` (`response_mode`), correção de corrida em `BackgroundExecutionRuntime.wait_for_task()`, [fase-2-8-validation.md](notes/fase-2-8-validation.md) e [ADR-0004](decisions/0004-inference-concurrency-lifecycle-and-etapa2-closure.md).
  - `OROS-F27` & `OROS-F29`: [test_etapa2_e2e_f29.py](../tests/integration/test_etapa2_e2e_f29.py), [fase-2-7-validation.md](notes/fase-2-7-validation.md), [fase-2-9-validation.md](notes/fase-2-9-validation.md), [etapa-2-wbs.md](notes/etapa-2-wbs.md), [TASKS.md](TASKS.md) normalizado para `audit` limpo, e [PROJECT_CONTEXT.md](../PROJECT_CONTEXT.md).
- Evidence: suíte E2E F29 + F28 + Speech executada e aprovada; regressão offline completa sem falhas; `backend/manage.py check` (0 issues); `session_manager.py audit` limpo (0 bloqueios).
- Decisions: [ADR-0004](decisions/0004-inference-concurrency-lifecycle-and-etapa2-closure.md); Decisões #1–#4 e #6–#8 da Etapa 2 §17 fechadas; Decisão #5 provisória (`small` `cpu/int8`) aguardando corpus de voz real (`OROS-F27`).
- Pendencies:
  1. `OROS-F27`: rodar `tests/benchmarks/benchmark_whisper_f27.py --manifest <caminho>` com gravações reais autorizadas do operador para fechar `E2-09`/`E2-10` real e Decisão #5.
  2. Spector: `SPECTOR-VAL-01` (fontes públicas web reais), pareamento real do bot WhatsApp Web e inspeção visual em navegador (`docs/spector/OPERATIONS.md`).
  3. Unificação do caminho legado Django/OpenJarvis com a fundação Etapa 1/2.
- Next: executar benchmark de voz real para fechar `OROS-F27` ou avançar para a Etapa 3 / validações externas do Spector conforme prioridade do usuário.
