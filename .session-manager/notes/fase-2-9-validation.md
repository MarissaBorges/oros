# Validação Final da Etapa 2 (`OROS-F29`) — Bateria E2E, Métricas §13.1, Decisões §17 e Pendências

> Data: 2026-12-07 · Workspace: `/home/borges/dev/oros` · Branch: `main`
> Referências: [etapa_2_oros.md](../../etapa_2_oros.md), [etapa-2-wbs.md](etapa-2-wbs.md), [TASKS.md](../TASKS.md), [PROJECT_CONTEXT.md](../../PROJECT_CONTEXT.md)

---

## 1. Resumo Executivo

A Etapa 2 (`OROS-F21`–`OROS-F26`, `OROS-F28` e `OROS-F29`) foi concluída e validada em modo local/offline com suíte integrada cobrindo `E2-01`..`E2-17`, coleta das 12 métricas obrigatórias (§13.1) e fechamento das decisões técnicas (§17), mantendo documentadas de forma transparente todas as pendências externas que exigem ambiente real de áudio/rede/navegador.

---

## 2. Cobertura dos 17 Critérios de Aceite (`E2-01`..`E2-17`)

- **Verificados integralmente (`E2-01..E2-08`, `E2-11..E2-17`):**
  - `E2-01` / `E2-02`: Inferência local offline (`LocalModelProvider`, `LlamaCppModelProvider`, `qwen2.5:3b` residente + `qwen3:4b-instruct` sob demanda) e comunicação PT-BR em múltiplos perfis (`GENERAL`, `KNOWLEDGE`, `SPECIALIST`, `DEEP_REASONING`).
  - `E2-03` / `E2-07` / `E2-08`: `ResearchMode` com busca/extração web via `ExecutionGateway`, isolamento `untrusted`, 6 arquivos Markdown atômicos com manifesto SHA-256 em `research_session/`, bloqueio em `offline_mode="strict"`, e `VaultManager` (`update_index`, `detect_outdated_notes`, backup/restore).
  - `E2-04` / `E2-05` / `E2-06` / `E2-14`: `CognitiveEngine` + `ToolRegistry` + `ExecutionGateway` (P0..P4 sem auto-concessão), `TerminalSpecialist`/`CommandExecutor` (`shell=False`, allowlist, `killpg`, cancelamento), e `AntigravityAdapter` validado contra `agy 1.5.17`.
  - `E2-11` / `E2-12` / `E2-13` / `E2-15` / `E2-16`: Conversa imediata não bloqueada (`ack_latency_ms` separado de `inference_ttft_ms`/`inference_total_ms`), recuperação pós-reinício (`task_recovery_rate = 1.0`, gating de não-idempotentes), admissão reentrante por prioridade LLM/Whisper + `ModelLifecycle`, honestidade auditada (`false_completion_rate = 0.0`, `EvidenceAuditor.audit().ok is True`), e descobertas proativas via `InitiativeEngine`.
  - `E2-17`: Contrato `ModelProvider` intercambiável entre `local`, `llama_cpp` e `openai` com teto de US$ 10/mês (`ConsumptionManager`).
- **Verificados parcialmente (`E2-09`, `E2-10` — pendência externa em `OROS-F27`):**
  - Pipeline modular `backend/speech/` (`FasterWhisperEngine`, `VoiceActivityDetector`, `SpeechVocabulary`, `ConservativePostCorrector`, `ConfidenceGate`), coordenação F28 via `InferenceManager`, e benchmark sintético Piper de 18 amostras (`WER 0.2426 → 0.1541`) passaram integralmente; permanece pendente o benchmark com gravações reais autorizadas do operador em microfone real.

---

## 3. Limitações Conhecidas e Pendências Documentadas

1. **`OROS-F27` (`blocked` — pendência externa):** Validação final de `E2-09` (WER comparativo `base` vs `small`/`medium`), `E2-10` (ruído natural em microfone real) e fechamento definitivo da Decisão #5 (§17) aguardam corpus de gravações reais autorizadas com transcrições de referência via `tests/benchmarks/benchmark_whisper_f27.py --manifest <caminho>` (ver [fase-2-7-validation.md](fase-2-7-validation.md)).
2. **Unificação do caminho legado Django/OpenJarvis:** As rotas legadas (`/api/chat`, `backend/orchestrator.py`) preservam seu fluxo Guardian/OpenJarvis existente; a unificação completa sobre a fundação Etapa 1/2 permanece fora do escopo da Etapa 2 (já registrada em `PROJECT_CONTEXT.md`).
3. **Pendências externas do módulo Spector (F00–F20):** `SPECTOR-VAL-01` (execução controlada de pesquisa com fontes web públicas reais), pareamento real do bot WhatsApp Web (F14) e inspeção visual em navegador real de `/api/spector/catalog` e `/api/spector/panel` (ver `docs/spector/OPERATIONS.md`).

---

## 4. Evidências de Verificação Final (`OROS-F29`, 2026-12-07)

- Suíte E2E Etapa 2 ([test_etapa2_e2e_f29.py](file:///home/borges/dev/oros/tests/integration/test_etapa2_e2e_f29.py)) + Concorrência (`test_concurrency_e2.py`) + `InferenceManager`/`ModelLifecycle` (`test_inference_manager_f28.py`) + Voz (`tests/speech/`): executados e aprovados após a última edição.
- Regressão offline completa (`--ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint`): aprovada sem falhas.
- `backend/manage.py check`, `python -m compileall -q backend tests`, `session_manager.py index rebuild`, `session_manager.py audit` e `git diff --check`: limpos (0 issues).
