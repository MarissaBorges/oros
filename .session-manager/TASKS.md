# Tasks

<!-- Session Manager task records. Markdown is authoritative. -->

## Active

**Spector (F00–F20): implementado com pendências** (todas as fases F00–F20 concluídas e verificadas em modo offline; `SPECTOR-SEC-01` encerrada na F19). Permanecem abertas apenas as pendências externas/manuais listadas abaixo, além das tasks O.R.O.S. pausadas/backlog:

- Pendências externas/manuais abertas do Spector:
  - `SPECTOR-VAL-01`: validação controlada da F07 (`ResearchEngine`) com fontes públicas web reais.
  - Bot WhatsApp Web real (F14): pareamento QR e entrega/recepção via webhook HMAC com serviço bot ativo.
  - Inspeção visual em navegador real (F05, F11–F13, F19): verificação visual e SSE ao vivo de `/api/spector/catalog` e `/api/spector/panel`.

### SPECTOR-VAL-01 — Validação F07 com fontes públicas reais

- Status: blocked
- Created: 2026-12-04
- Updated: 2026-12-07
- Objective: validar o Research Engine em fontes públicas reais, além das respostas simuladas usadas na F07.
- Acceptance criteria:
  - [ ] Execução controlada com URLs públicas reais e registro de data, origem, resultados e falhas
  - [ ] Rastreabilidade, conflito, atualidade, ausência de evidência e isolamento de conteúdo externo verificados
  - [ ] Relatório separado dos testes offline, sem exposição da API em rede
- Blockers: Requer execução controlada com fontes públicas web reais (fora do escopo offline).
- Evidence: `docs/spector/IMPLEMENTATION_STATE.md` e `docs/spector/phases/F07_AUDIT.md`.
- Next action: preservar entre fases até teste externo real e relatório de validação.

### OROS-F27 — [Etapa 2.7 · Whisper & Voz] Modularização ASR, Correção Contextual e Benchmark WER

- Status: blocked
- Created: 2026-12-02T14:20:00-03:00
- Updated: 2026-12-07
- Objective: Modularizar o pipeline existente de `backend/voice.py` (`faster-whisper` + `small` + Silero VAD) em `backend/speech/`, tornar o vocabulário de domínio configurável, adicionar pós-correção sem alucinação e gate de confiança, e validar ganho mensurável de WER sobre Whisper Base em dataset real.
- Acceptance criteria:
  - [x] 2.7.1 Modularizar `backend/speech/` (`asr/whisper/`, `asr/vad/`, `asr/correction/`, `pipeline/`) preservando compatibilidade com `backend/voice.py` (`E2-10`)
  - [x] 2.7.2 Configurar vocabulário YAML (`O.R.O.S.`, `NOMOS`, `SPECTOR`, `Antigravity`, termos técnicos), pós-correção não-alucinatória e gate de confirmação por baixa confiança
  - [ ] 2.7.3 Criar dataset e harness de avaliação de voz medindo WER, termos-chave, latência e taxa de correção incorreta comparando `base` vs `small` (`E2-09`, `E2-10` real, `E2-13`)
- Blockers: Aguardando corpus de gravações reais autorizadas do operador com transcrições de referência para validar `E2-09`/`E2-10` em microfone real (benchmark sintético Piper de 18 amostras já concluído; integração com `InferenceManager`/`ModelLifecycle` verificada em 2026-12-07).
- Evidence: [fase-2-7-validation.md](notes/fase-2-7-validation.md); `tests/speech/test_vad_e2.py` + `tests/speech/test_whisper_pipeline_e2.py` (`10 passed in 1.37s` após F28); benchmark sintético 18 amostras: WER `0.2426` (`base`) → `0.1541` (`small`), recall `14/22` → `19/22`, correções incorretas `0/18`.
- Next action: Executar `HF_HUB_OFFLINE=1 .venv/bin/python tests/benchmarks/benchmark_whisper_f27.py --manifest <caminho>` com gravações reais autorizadas do operador e fechar Decisão #5 (§17).

## Backlog

### OROS-UI-V2-01 — [Interface v2] Melhorar a aba de Knowledge

- Status: backlog
- Created: 2026-12-07
- Updated: 2026-12-07
- Objective: Melhorar a experiência, organização e recursos da aba Knowledge na interface v2 do O.R.O.S. (`frontend-v2-test/js/views/knowledge.js` e estilos associados).
- Acceptance criteria:
  - [ ] Revisar e aprimorar layout, ergonomia e interações dos modos Editor, Grafo e Canvas da aba Knowledge
  - [ ] Garantir integração fluida com o Vault Dock lateral e responsividade em todos os estilos visuais da interface v2
  - [ ] Validar sintaxe, auditoria CSS/HTML e renderização sem erros na interface v2
- Evidence: Solicitado pelo operador em 2026-12-07; arquivo alvo `frontend-v2-test/js/views/knowledge.js`.
- Next action: Definir e implementar as melhorias na aba Knowledge da interface v2 (`frontend-v2-test/`).

## Completed

### VOICE-F10 — [Voice Runtime · Fase 10] Validação ponta a ponta e encerramento

- Status: completed
- Created: 2026-12-07
- Updated: 2026-12-07
- Objective: Executar suíte E2E dos cenários Local e Híbrido com métricas por estágio, consolidar os 14 documentos obrigatórios e encerrar o ciclo com auditoria limpa.
- Acceptance criteria:
  - [x] Suíte E2E Local + Híbrido + experiência aprovada, 14 documentos completos, limitações registradas e `session_manager.py audit` limpo
- Evidence: `tests/integration/test_voice_e2e_f10.py` (`3 passed in 37.80s`), `docs/voice/benchmarks/f10_e2e_results.json`, `docs/voice/README.md` (14 docs §15 completos + `F00`..`F10`), `docs/voice/E2E_VALIDATION_REPORT.md`, `docs/voice/LIMITATIONS_AND_PENDENCIES.md`, `docs/voice/phases/F10_REPORT.md` (`OROS-F27` e `SPECTOR-VAL-01` mantidas `blocked`).
- Next action: Completed

### VOICE-F09 — [Voice Runtime · Fase 9] Interface de conversação por voz

- Status: completed
- Created: 2026-12-07
- Updated: 2026-12-07
- Objective: Expor endpoints `/api/voice/realtime/*` com SSE e controles em tempo real na Câmara Neural e Configurações preservando contratos existentes.
- Acceptance criteria:
  - [x] API, SSE e UI para sessão contínua, parciais/finais, interrupção e perfil/dispositivos testados sem regressão
- Evidence: `tests/speech/test_voice_ui_api_f09.py` + `tests/test_orchestrator_voice_coder.py` (`26 passed in 7.32s`), `backend/views.py`, `backend/urls.py`, `frontend/{index.html,css/style.css,js/app.js}`, `docs/voice/phases/F09_REPORT.md`.
- Next action: Completed

### VOICE-F08 — [Voice Runtime · Fase 8] Substituição dos testes de gravação e tratamento de F27

- Status: completed
- Created: 2026-12-07
- Updated: 2026-12-07
- Objective: Implementar validação em 3 níveis (CI determinístico, benchmark versionado, sessão interativa) e publicar matriz de substituição tratando honestamente `OROS-F27`.
- Acceptance criteria:
  - [x] Níveis 1, 2 e 3 operacionais e matriz/relatório F27 publicados sem fechar `OROS-F27` indevidamente
- Evidence: `tests/speech/test_voice_ci_level1_f08.py`, `docs/voice/benchmarks/level2_benchmark_results.json`, `scripts/voice-interactive-test.py`, `tests/speech/test_interactive_session_f08.py`, `docs/voice/RECORDING_TEST_MIGRATION_REPORT.md` (`OROS-F27` mantida `blocked`).
- Next action: Completed

### VOICE-F07 — [Voice Runtime · Fase 7] Recursos e integração com o Core

- Status: completed
- Created: 2026-12-07
- Updated: 2026-12-07
- Objective: Integrar prioridades de voz e cancelamento no `InferenceManager`, `ModelLifecycle`, 15 métricas de voz no `MetricsCollector` e `VoiceRuntimeManager` no `OrosApplication`.
- Acceptance criteria:
  - [x] Sem deadlocks ou contenção indevida; LLM remoto não ocupa lease de GPU; 15 métricas integradas
- Evidence: `tests/speech/test_voice_core_resources_f07.py`, `InferenceManager` + `ModelLifecycle` + `MetricsCollector` + `OrosApplication`.
- Next action: Completed

### VOICE-F06 — [Voice Runtime · Fase 6] Full duplex, barge-in e cancelamento de eco

- Status: completed
- Created: 2026-12-07
- Updated: 2026-12-07
- Objective: Implementar sessão full duplex com AEC adaptativo em software, guarda textual residual e `BargeInController` com cercamento por `generation_id`/`turn_id`.
- Acceptance criteria:
  - [x] Captura ativa durante reprodução, barge-in interrompe playback/TTS/LLM sem emitir segmentos obsoletos e AEC suprime eco simulado
- Evidence: `tests/speech/test_full_duplex_barge_in_f06.py` (`2 passed in 0.98s`), `docs/voice/VOICE_RUNTIME_ARCHITECTURE.md`, `docs/voice/AUDIO_DIAGNOSTICS_GUIDE.md`.
- Next action: Completed

### VOICE-F05 — [Voice Runtime · Fase 5] TTS incremental e reprodução contínua

- Status: completed
- Created: 2026-12-07
- Updated: 2026-12-07
- Objective: Sintetizar segmentos textuais incrementais via Piper local e reproduzir continuamente em ordem estrita com cancelamento imediato.
- Acceptance criteria:
  - [x] Primeiro áudio reproduzido antes do fim da resposta, fila limitada, ordem preservada e cancelamento validado
- Evidence: `tests/speech/test_incremental_tts_f05.py` (`4 passed in 1.22s`), Piper ONNX chunk streaming + `ContinuousAudioPlayback` validados.
- Next action: Completed

### VOICE-F04 — [Voice Runtime · Fase 4] Conversation Runtime e LLM em streaming

- Status: completed
- Created: 2026-12-07
- Updated: 2026-12-07
- Objective: Adicionar streaming nos providers Local, llama.cpp e OpenAI, conectar ao `VoiceTurnManager` e suportar fallback explícito `hybrid -> local` preservando contexto.
- Acceptance criteria:
  - [x] Streaming local/remoto com cancelamento, reserva/liquidação de orçamento, e controle de turnos sem responder prematuramente a parciais
- Evidence: `tests/speech/test_streaming_llm_and_turns_f04.py` (`3 passed in 0.58s`), `docs/voice/OFFLINE_EXECUTION_GUIDE.md`, `docs/voice/API_CONFIGURATION_GUIDE.md`.
- Next action: Completed

### VOICE-F03 — [Voice Runtime · Fase 3] Streaming ASR e captura contínua

- Status: completed
- Created: 2026-12-07
- Updated: 2026-12-07
- Objective: Implementar captura contínua não-bloqueante, Streaming VAD com pre-roll e reconhecimento incremental por janelas PT-BR/EN.
- Acceptance criteria:
  - [x] Captura contínua com métricas de perda de frames, Streaming VAD e `WindowedStreamingAsrEngine` com deduplicação e cancelamento validados
- Evidence: `tests/speech/test_streaming_asr_f03.py` (`5 passed in 4.17s`), captura/VAD/ASR incremental implementados e validados com áudio real Piper->Whisper offline.
- Next action: Completed

### VOICE-F02 — [Voice Runtime · Fase 2] Benchmark real e seleção de modelos (Local e Híbrido)

- Status: completed
- Created: 2026-12-07
- Updated: 2026-12-07
- Objective: Medir em hardware real os modelos candidatos de ASR/TTS/LLM disponíveis e registrar escolha dos modelos dos Perfis A e B em ADR.
- Acceptance criteria:
  - [x] Benchmark reproduzível executado em processos isolados com VRAM/RAM/latência/WER reais
  - [x] Tabela comparativa e ADR de seleção publicados com limitações registradas
- Evidence: `docs/voice/benchmarks/f02_benchmark_results.json`, `docs/voice/MODEL_BENCHMARK_F02.md`, `ADR-0006`, `tests/speech/test_voice_benchmark_f02.py`.
- Next action: Completed

### VOICE-F01 — [Voice Runtime · Fase 1] Contratos, perfis operacionais e primitivas de eventos

- Status: completed
- Created: 2026-12-07
- Updated: 2026-12-07
- Objective: Definir contratos agnósticos de ASR streaming, TTS incremental, captura contínua, perfis Local/Híbrido em `VoiceConfig` e primitivas limitadas de eventos/cancelamento.
- Acceptance criteria:
  - [x] Contratos Pydantic v2 e `StandardEventType.VOICE_*` documentados e testados sem acoplamento a modelos específicos
  - [x] `VoiceConfig` validado com rejeição de chaves em texto claro e sem troca silenciosa de perfil
  - [x] Testes unitários, de cancelamento e de concorrência aprovados
- Evidence: `tests/speech/test_voice_contracts_f01.py` (`5 passed`), regressão offline (`305 passed, 1 deselected`), `ADR-0005`, `docs/voice/CONTRACTS.md`, `docs/voice/PROFILES_CONFIG.md`.
- Next action: Completed

### VOICE-F00 — [Voice Runtime · Fase 0] Auditoria técnica e planejamento da migração de voz

- Status: completed
- Created: 2026-12-07
- Updated: 2026-12-07
- Objective: Inspecionar código, testes dependentes de gravação, F27, hardware real, runtimes e modelos disponíveis e produzir o plano de arquitetura e substituição.
- Acceptance criteria:
  - [x] Relatório de auditoria (`docs/voice/AUDIT_REPORT.md`) com mapa de componentes, inventário, matriz de substituição, hardware e riscos
  - [x] Relatório da fase (`docs/voice/phases/F00_REPORT.md`) e suíte basal (`300 passed, 1 deselected`) verificados
- Evidence: `docs/voice/AUDIT_REPORT.md`, `docs/voice/phases/F00_REPORT.md`, baseline offline `300 passed, 1 deselected`.
- Next action: Completed

### OROS-F29 — [Etapa 2.9 · Avaliação Final] Bateria E2E, Métricas §13.1, Fechamento de Decisões §17 e Aceite

- Status: completed
- Created: 2026-12-02T14:20:00-03:00
- Updated: 2026-12-07
- Objective: Executar a validação integrada completa dos 17 critérios de aceite (`E2-01`..`E2-17`), registrar todas as 12 métricas obrigatórias (§13.1), fechar as 8 decisões abertas (§17) com evidências reais de hardware, documentar limitações e aprovar `session_manager.py audit`.
- Acceptance criteria:
  - [x] 2.9.1 Executar suíte E2E completa validando `E2-01`..`E2-17` em modo offline/local e registrar as 12 métricas obrigatórias de §13.1
  - [x] 2.9.2 Fechar as 8 decisões técnicas de §17 com evidências reais, documentar limitações conhecidas e passar `session_manager.py audit`
- Notes: Validação offline concluída (`E2-09`/`E2-10` em microfone real do operador e fechamento definitivo da Decisão #5 permanecem documentados como pendência externa aberta em `OROS-F27`).
- Evidence: [fase-2-9-validation.md](notes/fase-2-9-validation.md), [etapa-2-wbs.md](notes/etapa-2-wbs.md), `tests/integration/test_etapa2_e2e_f29.py`, regressão offline completa, Django check (`0 issues`) e `session_manager.py audit` limpo.
- Next action: Executar corpus de voz real de `OROS-F27` ou avançar para Etapa 3 / validações externas do Spector conforme prioridade do usuário.

### OROS-F28 — [Etapa 2.8 · Execução Independente] InferenceManager, Concorrência LLM/Whisper e Recovery

- Status: completed
- Created: 2026-12-02T14:20:00-03:00
- Updated: 2026-12-07
- Objective: Implementar `InferenceManager` e `ModelLifecycle` (unload ocioso, políticas de prioridade e semáforo de concorrência em 16 GB RAM / 4 GB VRAM), conectar confirmações imediatas determinísticas com métricas separadas da inferência e validar concorrência e recuperação pós-falha.
- Acceptance criteria:
  - [x] 2.8.1 Implementar `InferenceManager` e `ModelLifecycle` com unload ocioso, prioridades (conversa/Whisper > pesquisa/diagnóstico > indexação) e coordenação LLM/Whisper (`E2-13`)
  - [x] 2.8.2 Validar conversa instantânea não bloqueada por tarefas em background com métricas separadas (`ack_latency_ms` vs `inference_ttft_ms`) e recuperação de estado (`E2-11`, `E2-12`, `E2-16`)
- Progress: `InferenceManager` reentrante por thread/prioridade, `ModelLifecycle` integrado ao `OrosApplication`, `SpeechPipeline` coordenado via `lease("whisper")` sem deadlock, `MetricsCollector.inference_metrics_snapshot()` separando `ack_latency_ms` de `inference_ttft_ms`/`inference_total_ms`/`whisper_latency_ms`, e correção de corrida em `BackgroundExecutionRuntime.wait_for_task`.
- Evidence: [fase-2-8-validation.md](notes/fase-2-8-validation.md), [ADR-0004](decisions/0004-inference-concurrency-lifecycle-and-etapa2-closure.md); `tests/unit/test_inference_manager_f28.py` + `tests/performance/test_concurrency_e2.py` + `tests/speech/` + `tests/integration/test_runtime_execution.py` (`31 passed`); regressão offline completa (`298 passed, 1 deselected`); Django check (`0 issues`).
- Next action: Revisar pendência externa de `OROS-F27` e executar `OROS-F29`.

### SPECTOR-ROADMAP — [Spector · Etapas 01–07] Fases F02–F20

- Status: completed
- Notes: offline — implementado com pendências externas (`SPECTOR-VAL-01`, bot WhatsApp Web real e inspeção visual em navegador).
- Created: 2026-12-03T14:40:00-03:00
- Updated: 2026-12-07
- Objective: Executar sequencialmente F02–F20 (providers, agentes governados, modelo de dados, base de serviços, discovery/research, diagnóstico/qualificação/estratégia, interface/aprovação, WhatsApp/conversas/handoff/políticas, observabilidade/segurança/E2E).
- Acceptance criteria:
  - [x] Fases `SPECTOR-F02`..`SPECTOR-F20` implementadas e verificadas em modo offline (`110 passed` em `tests/spector/`, `292 passed` offline)
  - [x] Pendência `SPECTOR-SEC-01` encerrada na F19 e pendências externas preservadas em `SPECTOR-VAL-01` e `docs/spector/OPERATIONS.md`
- Source of truth: `docs/spector/IMPLEMENTATION_PLAN.md`, `docs/spector/IMPLEMENTATION_STATE.md` e `docs/spector/OPERATIONS.md`.
- Evidence: todas as fases `SPECTOR-F02`..`SPECTOR-F20` concluídas offline (`110 passed` em `tests/spector/`, `292 passed` offline), `SPECTOR-SEC-01` encerrada na F19; pendências externas preservadas em `SPECTOR-VAL-01` e `docs/spector/OPERATIONS.md`.
- Next action: validações externas/manuais (`SPECTOR-VAL-01`, bot WhatsApp Web real e inspeção visual em navegador).

### SPECTOR-F20 — [Spector · Etapa 07] Testes end-to-end e release

- Status: completed
- Notes: Escopo offline concluído.
- Created: 2026-12-07
- Updated: 2026-12-07
- Objective: validar o ciclo comercial completo de ponta a ponta com reinício da aplicação e publicar guia operacional/release.
- Acceptance criteria:
  - [x] Suíte `tests/spector/test_e2e_release_f20.py` cobrindo as 16 etapas integradas (Discovery até LGPD com reinício completo via `create_application`)
  - [x] Guia operacional em `docs/spector/OPERATIONS.md` incluindo itens externos abertos
  - [x] `pytest tests/spector/` (110 passed), regressão offline completa (292 passed, 1 deselected) e Django check (0 issues)
- Evidence: `docs/spector/phases/F20_AUDIT.md`; 110 passaram em `tests/spector/`, 292 regressão offline, Django check (0 issues).
- Next action: validações externas/manuais (`SPECTOR-VAL-01`, bot WhatsApp Web real e navegador real).

### SPECTOR-F19 — [Spector · Etapa 07] Segurança e resiliência

- Status: completed
- Notes: Escopo offline concluído.
- Created: 2026-12-07
- Updated: 2026-12-07
- Objective: autenticar/autorizar rotas do Spector (`SPECTOR-SEC-01`), validar proteção SSRF, redação de segredos, prompt injection, apagamento LGPD preservando supressão e resiliência de entregas.
- Acceptance criteria:
  - [x] `spector_operator_token` (SHA-256) e `spector_lgpd_request` imutável na migração 18
  - [x] `SpectorSecurityService` com RBAC (`viewer`/`operator`/`approver`/`admin`), sessão assinada (`HttpOnly; SameSite=Strict`), `validate_public_url`, `redact_secrets`, `sanitize_untrusted_text` e `erase_contact_data` preservando `spector_suppression_list`
  - [x] Rotas protegidas em `views.py`/`urls.py`, barra de login em `services.html`/`dashboard.html`, testes F19, regressão offline (291 passed) e Django check (0 issues)
- Evidence: `docs/spector/phases/F19_AUDIT.md`; 6 testes F19, 89 F04–F19, 291 regressão offline e Django check (0 issues). Encerra `SPECTOR-SEC-01`.
- Next action: F20 Testes end-to-end e documentação operacional/release; preservar `SPECTOR-VAL-01`.

### SPECTOR-SEC-01 — Autenticação e autorização das rotas do catálogo

- Status: completed
- Notes: Encerrada na F19.
- Created: 2026-12-04
- Updated: 2026-12-07
- Objective: proteger leitura e escrita das rotas F05/F11–F18 com identidade e permissões verificáveis antes de qualquer exposição em rede.
- Acceptance criteria:
  - [x] Autenticação e autorização próprias implementadas para o catálogo e painel (tokens `spector_tok_*` em SHA-256 e cookie assinado `spector_session`)
  - [x] Testes de acesso não autenticado (`401`) e sem permissão (`403` entre `viewer`/`operator`/`approver`/`admin`) em `tests/spector/test_security_resilience_f19.py`
  - [x] Política de acesso revisada mantendo restrição loopback local + CSRF como controles complementares
- Evidence: `docs/spector/phases/F19_AUDIT.md` e `tests/spector/test_security_resilience_f19.py`.

### SPECTOR-F18 — [Spector · Etapa 07] Observabilidade e analytics

- Status: completed
- Notes: Escopo offline concluído.
- Created: 2026-12-07
- Updated: 2026-12-07
- Objective: consolidar métricas por campanha, consumo de tokens/custos por provider via `model_usage` e correlação por `trace_id`.
- Acceptance criteria:
  - [x] `spector_trace_span` imutável na migração 17 com `record_span` e `trace_timeline`
  - [x] `SpectorAnalytics.campaign_metrics` calculado diretamente do SQLite e `model_usage`
  - [x] Rotas `/campaigns/<id>/metrics` e `/traces/<trace_id>`; testes F18, regressão offline e Django check
- Evidence: `docs/spector/phases/F18_AUDIT.md`; 2 testes F18, 83 F04–F18, 285 regressão offline e Django check (0 issues).
- Next action: F19 Segurança e resiliência (incluindo `SPECTOR-SEC-01`); preservar `SPECTOR-VAL-01`.

### SPECTOR-F17 — [Spector · Etapa 06] Políticas de atendimento e proteção

- Status: completed
- Notes: Escopo offline concluído.
- Created: 2026-12-07
- Updated: 2026-12-07
- Objective: aplicar camada central de proteção contra spam/recusas com atrasos variáveis (1–30 min), janela de 5 min entre destinatários, supressão global entre campanhas e pausa automática >= 24h.
- Acceptance criteria:
  - [x] `spector_suppression_list`, `spector_protection_state`, `spector_protection_audit` imutável e `spector_delivery_telemetry` na migração 16
  - [x] `OutreachPolicyGuard` ligado a `OutreachDispatcher` e `ConversationManager` bloqueando envios suspensos/suprimidos/fora de cadência enquanto pesquisa/qualificação continuam permitidas
  - [x] Retomada apenas por ator humano após avaliação/prazo; testes F17, regressão offline e Django check
- Evidence: `docs/spector/phases/F17_AUDIT.md`; 3 testes F17, 81 F04–F17, 283 regressão offline e Django check (0 issues).
- Next action: F18 Observabilidade e analytics; preservar `SPECTOR-SEC-01` (até F19) e `SPECTOR-VAL-01`.

### SPECTOR-F16 — [Spector · Etapa 06] Human Handoff

- Status: completed
- Notes: Escopo offline concluído.
- Created: 2026-12-07
- Updated: 2026-12-07
- Objective: pausar automação, cancelar envios pendentes, gerar resumo estruturado (§9.4) e permitir aceite/assunção/resolução humana via `HandoffService` e API local.
- Acceptance criteria:
  - [x] Pausa automática, cancelamento de fila outbox e `Handoff` com prioridade por motivo (`urgent`/`high`/`normal`)
  - [x] Notificação única via `CampaignManager`/`EventBus` e resumo §9.4 com sugestão de resposta
  - [x] Rotas `/handoffs`, `/accept` e `/resolve` sob loopback + CSRF; testes F16, regressão offline e Django check
- Evidence: `docs/spector/phases/F16_AUDIT.md`; 3 testes F16, 78 F04–F16, 280 regressão offline e Django check (0 issues).
- Next action: F17 Políticas de atendimento; preservar `SPECTOR-SEC-01` e `SPECTOR-VAL-01`.

### SPECTOR-F15 — [Spector · Etapa 06] Conversation Manager

- Status: completed
- Notes: Escopo offline concluído.
- Created: 2026-12-07
- Updated: 2026-12-07
- Objective: conduzir conversas dentro dos limites da base de serviços F05, controlando modos de atendimento (`auto_authorized`, `approve_each`, `human_only`), opt-out, perguntas fora da base e assunção humana.
- Acceptance criteria:
  - [x] `spector_conversation_control` na migração 15 com pausa persistente e bloqueio durante atendimento humano
  - [x] Classificação determinística de intenções e respostas ancoradas no catálogo (`validate_message_grounding`)
  - [x] Retomada apenas por ator humano e tratamento de opt-out; testes F15, regressão offline e Django check
- Evidence: `docs/spector/phases/F15_AUDIT.md`; 3 testes F15, 75 F04–F15, 277 regressão offline e Django check (0 issues).
- Next action: F16 Human Handoff; preservar `SPECTOR-SEC-01` e `SPECTOR-VAL-01`.

### SPECTOR-F14 — [Spector · Etapa 06] Channel Adapter

- Status: completed
- Notes: Escopo offline concluído.
- Created: 2026-12-07
- Updated: 2026-12-07
- Objective: encapsular a integração de canal (`ChannelAdapter` / `WhatsAppWebBotAdapter`), persistir fila outbox com idempotência e ingerir webhooks deduplicados exigindo consumo da aprovação F13 no primeiro envio.
- Acceptance criteria:
  - [x] `spector_outbox_message` e `spector_webhook_event` na migração 14 com idempotência e status de entrega
  - [x] `OutreachDispatcher` exige `verify_and_consume` F13 no primeiro envio, trata falhas sem marcar `sent_at` e enfileira/despacha respostas agendadas
  - [x] `WhatsAppWebBotAdapter` com HMAC/env secrets e rota `/channels/<channel>/webhook`; testes F14, regressão offline e Django check
- Evidence: `docs/spector/phases/F14_AUDIT.md`; 5 testes F14, 72 F04–F14, 274 regressão offline e Django check (0 issues).
- Next action: F15 Conversation Manager; preservar `SPECTOR-SEC-01` e `SPECTOR-VAL-01`.

### SPECTOR-F13 — [Spector · Etapa 05] Aprovação de envio

- Status: completed
- Notes: Escopo offline concluído.
- Created: 2026-12-07
- Updated: 2026-12-07
- Objective: exigir aprovação humana explícita, com token de uso único e expiração vinculado a conteúdo, versão, canal e destinatário, revogando automaticamente em caso de edição.
- Acceptance criteria:
  - [x] `spector_send_approval` e `spector_send_approval_audit` imutável na migração 13 com vínculo a `ApprovalManager` (P3)
  - [x] Consumo único (`verify_and_consume`), revogação por edição/divergência/expiração e rejeição de `approved=True` sem hash ou ator não humano
  - [x] Rotas HTTP e fluxo no painel local; testes F13, regressão offline e Django check
- Evidence: `docs/spector/phases/F13_AUDIT.md`; 5 testes F13, 67 F04–F13, 269 regressão offline e Django check (0 issues).
- Next action: F14 Channel Adapter; preservar `SPECTOR-SEC-01` e `SPECTOR-VAL-01`.

### SPECTOR-F12 — [Spector · Etapa 05] Ficha interativa e revisão

- Status: completed
- Notes: Escopo offline concluído.
- Created: 2026-12-07
- Updated: 2026-12-07
- Objective: disponibilizar ficha interativa de 6 seções por oportunidade e ações de revisão/edição humana sem autorizar ou executar envio automático na abertura.
- Acceptance criteria:
  - [x] `get_dossier` somente leitura com 6 seções (§8.1) completas ou parciais e evidências marcadas como não confiáveis
  - [x] Ações interativas (`approve_opportunity`, `discard`, `pause`/`resume`, `request_more_research`, `update_company_info`, `edit_draft_message`, `regenerate_approach`)
  - [x] Rotas HTTP e extensão segura do painel (`/api/spector/panel`); testes F12, regressão offline e Django check
- Evidence: `docs/spector/phases/F12_AUDIT.md`; 5 testes F12, 62 F04–F12, 264 regressão offline e Django check (0 issues).
- Next action: F13 Aprovação de envio; preservar `SPECTOR-SEC-01` e `SPECTOR-VAL-01`.

### SPECTOR-F11 — [Spector · Etapa 05] Painel de campanhas e oportunidades

- Status: completed
- Notes: Escopo offline concluído.
- Created: 2026-12-07
- Updated: 2026-12-07
- Objective: gerenciar campanhas, progresso, filtragem de oportunidades e atualização em tempo real via SSE no painel local do Spector.
- Acceptance criteria:
  - [x] CRUD e transições válidas de campanhas (`activate`, `pause`, `resume`, `cancel`) com isolamento e progresso agregado
  - [x] Listagem e filtros de oportunidades (`state`, `priority`, `min_score`, `q`) sobre estados da §8.3 na migração 12
  - [x] Painel HTML local (`/api/spector/panel`) e SSE (`/events`) sob loopback + CSRF; testes F11, regressão offline e Django check
- Evidence: `docs/spector/phases/F11_AUDIT.md`; 4 testes F11, 57 F04–F11, 259 regressão offline e Django check (0 issues).
- Next action: F12 Ficha interativa e revisão; preservar `SPECTOR-SEC-01` e `SPECTOR-VAL-01`.

### SPECTOR-F10 — [Spector · Etapa 04] Sales Strategy

- Status: completed
- Notes: Escopo offline concluído.
- Created: 2026-12-07
- Updated: 2026-12-07
- Objective: gerar estratégias comerciais e rascunhos de abordagem (`OutreachDraft`) exclusivamente a partir de qualificação F09 válida e catálogo F05, com perguntas de descoberta e bloqueio determinístico contra promessas não cadastradas.
- Acceptance criteria:
  - [x] Exigir qualificação `current_snapshot` e serviço ativo compatível; persistir `spector_sales_strategy` imutável na migração 11
  - [x] Validar mensagens (`validate_message_grounding`) contra preços/descontos/garantias/prazos não cadastrados e manutenção de `approval_status='draft'`
  - [x] Suporte a edição segura (`edit_draft`), regeneração e `use_model=True` governado; testes F10, regressão offline e Django check
- Evidence: `docs/spector/phases/F10_AUDIT.md`; 8 testes F10, 53 F04–F10, 255 regressão offline e Django check (0 issues).
- Next action: F11 Painel de campanhas e oportunidades; preservar `SPECTOR-SEC-01` e `SPECTOR-VAL-01`.

### SPECTOR-F09 — [Spector · Etapa 04] Service Matching e Qualification

- Status: completed
- Notes: Escopo offline concluído.
- Created: 2026-12-07
- Updated: 2026-12-07
- Objective: corresponder hipóteses F08 válidas a serviços ativos do catálogo F05 e qualificar oportunidades com score determinístico, pesos configuráveis, explicação de adequação/riscos/lacunas e bloqueio de promessas fora do catálogo.
- Acceptance criteria:
  - [x] Matching determinístico com serviços `active` (problema, ICP/target_market, limitações e requisitos) sem recomendar `draft`/`archived`
  - [x] Score determinístico reproduzível com pesos/limiares configuráveis (`model_score_used=False`) e persistência imutável na migração 10
  - [x] `no_suitable_service` / `needs_more_research` explícitos, invalidação por mudança no catálogo ou evidência, testes F09, regressão offline e Django check
- Evidence: `docs/spector/phases/F09_AUDIT.md`; 8 testes F09, 45 F04–F09, 247 regressão offline e Django check (0 issues).
- Next action: F10 Sales Strategy; preservar `SPECTOR-SEC-01` e `SPECTOR-VAL-01`.

### SPECTOR-F08 — [Spector · Etapa 04] Problem Detection

- Status: completed
- Notes: Escopo offline concluído.
- Created: 2026-12-04
- Updated: 2026-12-04
- Objective: produzir hipóteses comerciais cautelosas ou ausência explícita de hipótese, com evidência rastreável, confiança determinística e impacto condicionado.
- Acceptance criteria:
  - [x] Hipótese exige sinais específicos de fontes independentes e permanece marcada como hipótese
  - [x] Confiança explicável, impacto sustentado separadamente, lacunas e ausência de problema persistidas
  - [x] Fonte contestada/vencida invalida contexto de agente; testes F08, regressão offline e Django check
- Evidence: `docs/spector/phases/F08_AUDIT.md`; 10 testes F08, 37 F04–F08, regressão offline e Django check.
- Next action: F09 Matching/Qualification; preservar `SPECTOR-SEC-01` e `SPECTOR-VAL-01`.

### SPECTOR-F07 — [Spector · Etapa 03] Research Engine e Evidence Manager

- Status: completed
- Notes: Escopo offline concluído.
- Created: 2026-12-04
- Updated: 2026-12-04
- Objective: investigar empresas identificadas com fontes, trechos literais, estados de confiabilidade, prazo de revalidação e retomada sem inventar informação.
- Acceptance criteria:
  - [x] Fontes e afirmações rastreáveis, confirmação independente, conflito e ausência explícita
  - [x] Atualidade, dados externos isolados para agentes, nenhuma hipótese de problema F08
  - [x] Falha parcial, retomada, testes F07, regressão offline e Django check
- Evidence: `docs/spector/phases/F07_AUDIT.md`; 9 testes F07, 27 F04–F07, regressão offline e Django check.
- Next action: F08 Problem Detection; preservar `SPECTOR-SEC-01`.

### SPECTOR-F06 — [Spector · Etapa 03] Discovery Engine

- Status: completed
- Notes: Escopo offline concluído.
- Created: 2026-12-04
- Updated: 2026-12-04
- Objective: Descobrir candidatos empresariais por fontes independentes com origem, normalização, deduplicação e execução limitada/retomável, sem pesquisar problemas.
- Acceptance criteria:
  - [x] Web governada e adaptador de fonte estruturada; consultas determinísticas e limite de tentativas
  - [x] Candidatos/hits persistentes com origem, dedup forte de empresas, conflito conservador e isolamento por campanha
  - [x] Pausa, retomada, cancelamento e proteção contra resposta antiga; testes focados, regressão offline e Django check
- Evidence: `docs/spector/phases/F06_AUDIT.md`; 6 testes F06, 18 com F04/F05, regressão offline e Django check.
- Next action: F07 Research Engine e Evidence Manager; não antecipar F08.

### SPECTOR-F05 — [Spector · Etapa 02] Base de conhecimento comercial

- Status: completed
- Notes: Escopo offline concluído.
- Created: 2026-12-03
- Updated: 2026-12-03
- Objective: Expor cadastro, edição, arquivamento, versionamento e recuperação do catálogo de serviços com interface inicial.
- Acceptance criteria:
  - [x] Campos de documentação, cases, problemas, requisitos, limitações, argumentos e objeções editáveis
  - [x] Busca por conteúdo e campanha, versões imutáveis e conflitos de edição bloqueados
  - [x] API/UI local, CSRF, validações, reinício, testes F04/F05, regressão offline e Django check
- Evidence: `docs/spector/phases/F05_AUDIT.md`; 5 testes F05, 6 testes F04 e regressão offline passaram.
- Next action: F06 Discovery Engine; não iniciar comunicação externa.

### SPECTOR-F04 — [Spector · Etapa 02] Modelo de dados comercial

- Status: completed
- Notes: Escopo offline concluído.
- Created: 2026-12-03
- Updated: 2026-12-03
- Objective: Criar entidades, migração, repositórios, relações, histórico e deduplicação comercial no SQLite do Core.
- Acceptance criteria:
  - [x] 12 entidades tipadas e migração 6 com FKs, checks, índices e triggers
  - [x] Repositório transacional, histórico/versionamento, dedup e vínculos validados
  - [x] Testes de persistência, concorrência, reinício, regressão offline e Django check
- Evidence: `docs/spector/phases/F04_AUDIT.md`; 6 testes focados passaram; regressão offline final passou com 1 exclusão e override temporário de CPU.
- Next action: F05 base de serviços, sem antecipar score F09 ou envio F14.


### SPECTOR-F03 — [Spector · Etapa 01] Agentes e execução governada

- Status: completed
- Notes: Escopo offline concluído.
- Created: 2026-12-03
- Updated: 2026-12-03
- Objective: Inicializar perfis de agentes, registrar capacidades, executar tarefas pelo Core, interceptar ferramentas no Gateway e registrar eventos/resultados.
- Acceptance criteria:
  - [x] Perfis e capacidades explícitas, execução síncrona e background persistente
  - [x] Ferramentas permitidas/negadas, Guardian falho, aprovação humana e limites testados
  - [x] Local/OpenAI simulados, provider falho, timeout/schema inválido e regressão documentados
- Evidence: `docs/spector/phases/F03_AUDIT.md`; 7 testes F03, 12 com F23, regressão offline e Django check passaram.
- Next action: F04 modelo de dados; não iniciar sem ler o estado e contratos.


### SPECTOR-F02 — [Spector · Etapa 01] Integração com Model Router e providers

- Status: completed
- Notes: Controles financeiros e fallback validados offline.
- Created: 2026-12-03
- Updated: 2026-12-03
- Objective: Integrar perfis Spector ao Model Router e preparar provider OpenAI pela Responses API, mantendo domínio independente de SDK.
- Acceptance criteria:
  - [x] Contrato e roteamento Spector testados com providers simulados
  - [x] Responses API integrada e validada com saídas estruturadas/ferramentas
  - [x] Limites de custo, fallback e regressão verificados
- Evidence: `docs/spector/phases/F02_AUDIT.md`; 25 testes focados passaram; regressão offline passou.
- Next action: F03 somente após revisão do relatório de auditoria F02.

### SPECTOR-F00 — [Spector · Etapa 00] Auditoria final do O.R.O.S. Core para o Spector

- Status: completed
- Created: 2026-12-03T14:40:00-03:00
- Updated: 2026-12-03
- Objective: Consolidar a integração real do Spector (módulo de inteligência comercial) com o Core: model router/providers, runtime/background, persistência/migrações, event bus, Guardian/ExecutionGateway, OpenJarvis, endpoints, frontend e testes. Sem funcionalidade comercial.
- Spec: guia "SPECTOR — Guia de arquitetura e implementação no O.R.O.S." (fornecido pelo usuário em 2026-12-03); plano em `docs/spector/IMPLEMENTATION_PLAN.md`.
- Acceptance criteria:
  - [x] `docs/spector/REPOSITORY_AUDIT.md` com caminho, responsabilidade, símbolos/linhas, reuso e lacunas por componente (commit auditado 4625723)
  - [x] `docs/spector/DECISIONS.md` com decisões de integração e motivos
  - [x] Mapa de reutilização, lista de lacunas e plano de integração (`IMPLEMENTATION_PLAN.md`, `IMPLEMENTATION_STATE.md`, `phases/F00.md`, `phases/F01.md`)
  - [x] Testes de imports/inicialização do Core, execução background, Guardian/ExecutionGateway executados com resultados registrados
  - [x] Cada componente reutilizável com evidência de implementação+teste ou pendência explícita
- Next action: F01 concluída; documentação em `docs/spector/` e 25 testes direcionados passaram.

### SPECTOR-F01 — [Spector · Etapa 00] Fundação do módulo `backend/spector/`

- Status: completed
- Created: 2026-12-03T14:40:00-03:00
- Updated: 2026-12-03
- Objective: Criar pacote, registro, configuração (habilitado/desabilitado), rotas básicas, logging e estrutura de testes sem alterar comportamento existente.
- Acceptance criteria:
  - [x] Importação do módulo e inicialização do Django
  - [x] Rotas básicas verificadas; config enabled/disabled testada
  - [x] Regressão do backend existente aprovada
- Next action: F02 iniciada; regressão offline: 184 testes passaram, 1 excluído.

### OROS-F26 — [Etapa 2.6 · Antigravity CLI] Inspeção de Capacidades e AntigravityAdapter Independente

- Status: completed
- Created: 2026-12-02T14:20:00-03:00
- Updated: 2026-12-02
- Objective: Inspecionar o `agy 1.5.17` efetivamente instalado, mapear suas capacidades e implementar `AntigravityAdapter` independente (`backend/tools/antigravity/`) com sessões, monitoramento de processos, retorno estruturado e geração de `Evidence` via `ExecutionGateway`.
- Acceptance criteria:
  - [x] 2.6.1 Inspecionar `agy 1.5.17` instalado e documentar comandos, flags e contratos suportados
  - [x] 2.6.2 Implementar `AntigravityAdapter` em `backend/tools/antigravity/` com sessões, monitoramento, cancelamento e integração ao `ExecutionGateway` (`E2-06`, `E2-14`, `E2-15`)
- Progress:
  - Inspecionado `/usr/bin/agy 1.5.17` (`--version`, `--help`, `acp`, `models`, `agent`) e fechada a Decisão #7 (subprocesso controlado com `--print --output-format json --sandbox` atrás de `ExternalAgentAdapter`/`AntigravityAdapter`).
  - Criado `backend/tools/antigravity/` (`adapter.py`, `antigravity_tools.py`, `__init__.py`) com `inspect_capabilities()`, validação de diretórios/symlinks em allowlist, bloqueio de `--dangerously-skip-permissions`/flags remotas, sessões persistentes com retomada `--conversation`, limites de saída, timeout + `os.killpg`, ferramentas `antigravity_inspect`/`antigravity_plan`/`antigravity_execute` no `ExecutionGateway` e handler background `antigravity_task` em `backend/app/bootstrap.py`.
- Evidence:
  - `.venv/bin/pytest -v tests/tools/ tests/integration/test_fnd_foundation.py`: `31 passed in 3.78s` (incluindo `test_real_installed_agy_cli_capabilities_inspection` e `test_evidence_honesty_e2.py`).
  - Suíte completa offline `.venv/bin/pytest --ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint`: `170 passed, 1 deselected in 19.32s`.
  - Relatório registrado em [fase-2-6-validation.md](notes/fase-2-6-validation.md).
- Next action: Aguardar autorização do usuário para iniciar `OROS-F27` (Etapa 2.7 · Modularização `backend/speech/`, Whisper Small, VAD, vocabulário YAML, pós-correção sem alucinação e benchmark WER).

### OROS-F25 — [Etapa 2.5 · Terminal Specialist] Executor Controlado, Permissões e Cancelamento

- Status: completed
- Created: 2026-12-02T14:20:00-03:00
- Updated: 2026-12-02
- Objective: Implementar `TerminalSpecialist` e `CommandExecutor` controlado em `backend/tools/terminal/` 100% roteado pelo `ExecutionGateway`, com políticas P0–P3, allowlist de diretórios/operações, limites de saída, captura de stdout/stderr/código de saída, auditoria e cancelamento ativo.
- Acceptance criteria:
  - [x] 2.5.1 Implementar perfil `TerminalSpecialist` e `CommandExecutor` em `backend/tools/terminal/` com timeout, limites de saída e captura estruturada
  - [x] 2.5.2 Integrar `ExecutionGateway`, políticas de permissão (P0–P3), aprovação para operações sensíveis e cancelamento via `CancellationManager` (`E2-05`, `E2-14`, `E2-15`)
- Progress:
  - Criado `CommandExecutor` em `backend/tools/terminal/command_executor.py` (`shell=False`, allowlist P0–P3, bloqueio de injeções/flags perigosas/symlinks e escape de `allowed_shell_dirs`, limites de `stdout`/`stderr`, timeout com `os.killpg` e cancelamento via `CancellationToken`).
  - Registradas ferramentas `terminal_read`, `terminal_workspace`, `terminal_execute` e `terminal_sensitive` em `backend/tools/terminal/terminal_tools.py` e implementado `TerminalSpecialist` (`backend/tools/terminal/specialist.py`) integrado ao `ExecutionGateway` e ao handler background `terminal_command` em `backend/app/bootstrap.py`.
- Evidence:
  - `.venv/bin/pytest -v tests/tools/test_terminal_specialist_e2.py tests/integration/test_tool_calling_f23.py tests/integration/test_fnd_foundation.py`: `29 passed in 2.87s`.
  - Suíte completa offline `.venv/bin/pytest --ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint`: `163 passed, 1 deselected in 17.86s`.
  - Relatório registrado em [fase-2-5-validation.md](notes/fase-2-5-validation.md).
- Next action: Aguardar autorização do usuário para iniciar `OROS-F26` (Etapa 2.6 · Inspeção de `agy 1.5.17` e `AntigravityAdapter` via `ExecutionGateway`).

### OROS-F24 — [Etapa 2.4 · Knowledge Mode] Busca Web Controlada, Checkpoints Markdown e VaultManager

- Status: completed
- Created: 2026-12-02T14:20:00-03:00
- Updated: 2026-12-02
- Objective: Integrar busca web em `backend/tools/web/` ao `ResearchMode` via `ExecutionGateway` com isolamento de conteúdo externo, implementar checkpoints em pasta `research_session/` (`objective.md`, `hypotheses.md`, `sources.md`, `findings.md`, `decisions.md`, `checkpoint.md`) e evoluir `VaultManager` com atualização de índices e detecção de desatualização.
- Acceptance criteria:
  - [x] 2.4.1 Conectar busca/extração web (`backend/tools/web/`, `backend/research.py`) ao `ResearchMode` via `ExecutionGateway` com sanitização anti-injeção (`E2-08`)
  - [x] 2.4.2 Implementar persistência de checkpoints em estrutura `research_session/*.md` e recuperação contínua de sessões longas (`E2-03`, `E2-08`)
  - [x] 2.4.3 Adicionar atualização de índices e detecção de informações desatualizadas/duplicadas no `VaultManager` mantendo backup e restauração (`E2-07`)
- Progress:
  - Criadas ferramentas web `web_search` e `web_extract` em `backend/tools/web/web_tools.py` com schemas estritos, proteção SSRF (`validate_public_http_url`), bloqueio em `offline_mode="strict"`, isolamento `isolate_external(..., trust="untrusted")` e roteamento exclusivo pelo `ExecutionGateway`.
  - Criado `backend/knowledge/session_files.py` com escrita atômica e manifesto SHA-256 dos 6 arquivos em `research_session/<session_id>/*.md`, verificação cruzada com SQLite, detecção de adulteração/ausência e fallback SQLite auditado.
  - Evoluídos `ResearchMode` (hipóteses ativas/descartadas, decisões, fontes, descobertas, retomada e submissão background), `VaultManager` (`detect_outdated_notes`, `update_index` com backup/SHA-256/Evidence/restore) e `bootstrap.py` (handler `knowledge_research` sem bloquear `ConversationalRuntime`).
- Evidence:
  - `.venv/bin/pytest -v tests/knowledge/ tests/integration/test_knowledge_phase18.py`: `25 passed in 2.02s`.
  - Suíte completa offline `.venv/bin/pytest --ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint`: `142 passed, 1 deselected in 13.55s`.
  - Relatório detalhado e smoke check web registrados em [fase-2-4-validation.md](notes/fase-2-4-validation.md).
- Next action: Aguardar autorização do usuário para iniciar `OROS-F25` (Etapa 2.5 · `TerminalSpecialist` + `CommandExecutor` controlado via `ExecutionGateway`).

### OROS-F23 — [Etapa 2.3 · Tool Calling] Contratos Estruturados, Validação e Integração ao Execution Gateway

- Status: completed
- Created: 2026-12-02T14:20:00-03:00
- Updated: 2026-12-02
- Objective: Consolidar contratos de saída estruturada e tool calling com validação estrita de parâmetros no `ModelProvider`/`ToolRegistry`, garantindo que o modelo apenas solicite ferramentas e toda execução passe pelo `ExecutionGateway`.
- Acceptance criteria:
  - [x] 2.3.1 Implementar validação rigorosa de schemas de saída estruturada e tool calls no `LlamaCppModelProvider` e `backend/cognition/tool_use.py`
  - [x] 2.3.2 Integrar solicitações de ferramenta do `CognitiveEngine` ao `ExecutionGateway` impedindo execução direta pelo modelo (`E2-04`, `E2-14`)
- Progress:
  - Criados contratos Pydantic estritos (`ToolCallRequest`, `ToolExecutionResult`, `StructuredOutputValidation`, `ToolSpecSummary`, `validate_json_schema`, `validate_structured_output`) em `backend/contracts/tools.py` e validação nos 3 provedores (`LocalModelProvider`, `LlamaCppModelProvider`, `OpenAIModelProvider`).
  - Integrados `ToolRegistry` e `CognitiveEngine` ao `ExecutionGateway` em `bootstrap.py`, com `RLock`, `parameter_schema`, suporte a múltiplos especialistas, rejeições auditadas em `execution_logs`, `backend/prompts/modes/specialist.md` e bloqueio de repetição em `awaiting_approval`.
- Evidence:
  - Offline: `tests/integration/test_tool_calling_f23.py` (segurança P0/P3/P4/injeção, falhas, 8 threads concorrentes em SQLite WAL, multi-especialistas e bootstrap); suíte completa `--ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint`.
  - Ao vivo ([fase-2-3-validation.md](notes/fase-2-3-validation.md)): `qwen3:4b-instruct` passou E2E no Ollama (`structured_valid=True`, P0 `ev_475447cc307f4b89`, P3 `awaiting_approval` sem execução) e no `llama.cpp` Q8_0 KV (`structured_valid=True`, P0 `ev_10dc36f07be64463`, P3 `awaiting_approval` sem execução).
- Next action: Aguardar direcionamento do usuário para iniciar `OROS-F24` (Etapa 2.4 · Knowledge Mode, Busca Web via Gateway, Checkpoints Markdown e `VaultManager`).

### OROS-F22 — [Etapa 2.2 · Modelo Principal] Benchmark Real, Calibração e Perfis do Model Router

- Status: completed
- Created: 2026-12-02T14:20:00-03:00
- Updated: 2026-12-02
- Objective: Avaliar modelos pequenos candidatos (Qwen ~3B–4B Q4_K_M, Gemma e Phi-4 mini) em 10 dimensões operacionais PT-BR, calibrar quantização/GPU offload/KV cache com reserva para Whisper e evoluir o `ModelRouter` para roteamento orientado a capacidades, recursos e prioridade.
- Acceptance criteria:
  - [x] 2.2.1 Baixar candidatos Qwen, Gemma (`gemma4:e2b`) e `phi4-mini` e executar benchmark comparativo em 10 dimensões PT-BR (latência/TTFT, tok/s, RAM, VRAM, tool calling, consistência, honestidade)
  - [x] 2.2.2 Calibrar offload GPU/CPU e KV cache `q8_0` (com reserva para Whisper em 4 GB VRAM) em `backend/config/` e evoluir `ModelRouter` com `ModelCatalogEntry` e perfil `specialist`
  - [x] 2.2.3 Validar troca sob demanda, coexistência simultânea com Whisper Small e testes automatizados sem regressões (`E2-01`, `E2-02`, `E2-13`)
- Progress:
  - Avaliados 4 candidatos de 3 famílias (`qwen2.5:3b`, `qwen3:4b-instruct`, `gemma4:e2b`, `phi4-mini:latest`) em Ollama e `llama.cpp` via `tests/benchmarks/benchmark_f22.py` (10 dimensões PT-BR + TTFT streaming), incluindo 4 níveis de offload/KV cache (`-ngl 99`, `-ngl 99 -fa on -ctk/-ctv q8_0`, `-ngl 30`, `-ngl 24`), troca sob demanda e teste simultâneo com Whisper Small + tarefa de I/O.
  - Evoluídos `ModelProfile.SPECIALIST`, `ModelCatalogEntry`, `RoutingDecision`, `DefaultModelRouter` (orientado a catálogo, capacidades, orçamento de VRAM, complexidade e prioridade) e `InferenceRuntime` (troca e unload sob demanda entre provedores).
- Evidence:
  - [fase-2-2-benchmark.md](notes/fase-2-2-benchmark.md): `qwen3:4b-instruct` atingiu `1.000` em qualidade/consistência (`31.76 tok/s` / `2666 MiB` Ollama; `43.15 tok/s` / `2906 MiB` `llama.cpp` Q8_0 KV; `25.85 tok/s` / `2224 MiB` `-ngl 24`); `qwen2.5:3b` atingiu `0.850` / `57.59 tok/s` / `2200 MiB` e coexistiu com Whisper `cpu/int8` (`1354 ms` Whisper, `54.96 tok/s` LLM, `2196 MiB` VRAM).
  - Suíte offline: `.venv/bin/pytest --ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint -v` (`118 passed, 1 deselected in 10.84s`), incluindo `tests/unit/test_model_router_f22.py` e verificação AST de desacoplamento do Core.
- Decisions: ADR-0003
- Next action: Aguardar direcionamento do usuário para iniciar `OROS-F23` (Etapa 2.3 · Contratos estritos de Tool Calling, Structured Output e integração ao `ExecutionGateway`).

### OROS-F21 — [Etapa 2.1 · Ambiente & Runtime] Preparação do Ambiente, llama.cpp e Contrato ModelProvider

- Status: completed
- Created: 2026-12-02T14:20:00-03:00
- Updated: 2026-12-02
- Objective: Verificar drivers CUDA/RAM/VRAM no hardware real (`i5-11320H`, 15 GiB RAM, `GTX 1650` 4 GB VRAM), provisionar o runtime `llama.cpp`, estender `ModelProvider` (`health_check`, `unload`, métricas de custo) e implementar `LlamaCppModelProvider` + stub `OpenAIModelProvider` com controle de orçamento de US$ 10/mês.
- Acceptance criteria:
  - [x] 2.1.1 Verificar drivers/CUDA, medir RAM/VRAM disponíveis e provisionar runtime `llama.cpp` com diretório de modelos e serviço local
  - [x] 2.1.2 Estender contrato `ModelProvider` (`health_check`, `unload`, registro de tokens/custo) em `backend/contracts/models.py` e `backend/infrastructure/models/provider.py`
  - [x] 2.1.3 Implementar `LlamaCppModelProvider` e stub `OpenAIModelProvider` + controle de orçamento US$ 10/mês validando inferência local e substituição de provedor (`E2-01`, `E2-17`)
- Progress:
  - Contrato `ModelProvider` evoluído in-place (`backend/contracts/models.py`, `backend/infrastructure/models/{provider,local_provider,llama_cpp_provider,openai_provider,inference_runtime}.py`) com `generate_structured`, `generate_with_tools`, `health_check`, `unload`, `tokens_per_second`, `ProviderHealth`, `CloudBudgetStatus` e fábrica `create_model_provider` ligada em `bootstrap.py`/`lifecycle.py`.
  - `llama.cpp` (`1.1.0-dev`, commit `18264f8`) compilado localmente em `/home/borges/.local/src/llama.cpp` com `-DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=75` (CUDA `13.5.37`, GTX 1650 `3731 MiB` total / `3617 MiB` livres), binários ligados em `/home/borges/.local/bin/{llama-server,llama-cli}`, diretório `data/models` e launcher `scripts/start-llama-server.sh` criados.
  - Benchmark controlado PT-BR executando os mesmos blobs GGUF (`qwen2.5:3b` e `qwen3:4b-instruct`, `Q4_K_M`, `n_ctx=4096`) em Ollama e `llama.cpp` (incluindo offload parcial `-ngl 24` e decomposição real de KV cache) registrado em `.session-manager/notes/fase-2-1-benchmark.md`.
- Evidence:
  - Suíte offline: `.venv/bin/pytest -q --ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint` (113 passed, incluindo `tests/unit/test_model_providers_e21.py` para `E2-01` e `E2-17`).
  - Compatibilidade ao vivo Ollama: `qwen2.5:3b` `6/6` (`955.66 ms` média, `64.47 tok/s`, pico `2198 MiB`, `unload=True`); `qwen3:4b-instruct` `6/6` (`1510.03 ms` média, `35.93 tok/s`, pico `2662 MiB`, `unload=True`).
  - Benchmark ao vivo `llama.cpp` CUDA `sm_75`: `qwen2.5:3b` (`-ngl 99`) `6/6` (`991.88 ms` média, `57.30 tok/s`, pico `2198 MiB`); `qwen3:4b-instruct` (`-ngl 99`) `6/6` (`1132.99 ms` média, `44.73 tok/s`, pico `3164 MiB`, KV `576 MiB`); `qwen3:4b-instruct` (`-ngl 24`) `6/6` (`1801.95 ms` média, `26.03 tok/s`, pico `2220 MiB`).
- Next action: Aguardar direcionamento do usuário para iniciar `OROS-F22` (Etapa 2.2 · Benchmark comparativo ampliado de modelos candidatos e calibração de perfis).

### OROS-F19 — [Fase 1.9 · Validação Integrada] Suíte End-to-End, Tracing/Metrics, Matriz Final e Aceite

- Status: completed
- Created: 2026-11-27T13:15:00-03:00
- Updated: 2026-12-02
- Objective: Consolidar observabilidade (`tracing/`, `metrics/`, `evidence/`), executar toda a pirâmide de validação (unitário, integração, comportamental, regressão, concorrência, recuperação, segurança e benchmarks) e fechar a Matriz de Rastreabilidade e Critérios da Etapa 1 (§17–§21).
- Acceptance criteria:
  - [x] 1.9.1 [Observabilidade Completa] Implementar `backend/observability/tracing/`, `metrics/` e `evidence/` coletando métricas baseline de §14.3
  - [x] 1.9.2 [Validação E2E & Não-Funcional] Executar suíte completa (unitários, integração, comportamentais, regressão, benchmarks locais, concorrência, recuperação e segurança) em modo offline/local
  - [x] 1.9.3 [Matriz de Rastreabilidade] Atualizar `.session-manager/notes/etapa-1-wbs.md` ligando todos os 48 testes (`FND`, `AUT`, `COG`, `EVO`, `FOC`, `KNOW`, `PER`) às evidências observadas
  - [x] 1.9.4 [Definição de Conclusão §21] Validar os 18 critérios de conclusão da Etapa 1 e documentar limitações conhecidas
- Progress:
  - `backend/observability/{tracing,metrics,evidence}/` implementados e integrados a `bootstrap.py`/`lifecycle.py` com spans JSONL redigidos, coleta das 11 métricas baseline de §14.3 e auditoria `EvidenceAuditor`.
  - Matriz completa dos 48 critérios de §17 e dos 18 critérios da Definição de Conclusão §21 fechada em `.session-manager/notes/etapa-1-wbs.md` com limitações conhecidas documentadas.
- Evidence:
  - `tests/integration/test_phase19_e2e_observability.py`: 3 passed; suíte completa offline/local (`--ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint`): 109 passed, 0 falhas.
  - `python -m compileall -q backend tests`, `git diff --check` e `session_manager.py audit` aprovados sem pendências bloqueantes.
- Next action: Aguardar direcionamento do usuário para próxima etapa ou push remoto.

### OROS-F18 — [Fase 1.8 · Knowledge Foundation] Knowledge Mode, Economia de Contexto e Vault Verificável

- Status: completed
- Created: 2026-11-27T13:15:00-03:00
- Updated: 2026-12-02
- Objective: Construir `backend/knowledge/` para sessões longas de pesquisa e documentação com retrieval seletivo, checkpoints, resumos incrementais e operações verificáveis/backup no vault Obsidian (`KNOW-01..05`).
- Acceptance criteria:
  - [x] 1.8.1 [Knowledge & Context Economy · KNOW-01/KNOW-03/KNOW-05] Implementar `research_mode.py`, `context_manager.py` e `retrieval/` com checkpoints e resumos incrementais
  - [x] 1.8.2 [Vault Manager Verificável · KNOW-02/KNOW-04] Implementar `vault_manager.py` integrando `backend/vault.py` com histórico/backup pré-edição e rastreabilidade de fontes
  - [x] 1.8.3 [Testes de Conhecimento · KNOW-01..05] Validar `KNOW-01` a `KNOW-05` para pesquisa longa, economia de contexto e edição verificável no vault
- Progress:
  - `backend/knowledge/` completo (`ResearchMode`, `KnowledgeContextManager`, `KnowledgeRetriever`, `VaultManager`) com migração `v004_knowledge_foundation`, `SQLiteKnowledgeRepository` e integração em `bootstrap.py`/`lifecycle.py`.
  - Checkpoints persistentes com resumo acumulado, cache TTL com invalidação automática, isolamento seguro de fontes para `ContextEngine`, rejeição de fontes fabricadas e edições no vault com backup pré-edição em `.oros_backups/`, SHA-256 verificado, `Evidence` e restauração.
- Evidence:
  - `tests/integration/test_knowledge_phase18.py`: 6 passed (`KNOW-01..05`); regressão completa: 106 passed com teste de vault externo excluído (`test_vault_notes_endpoint`).
  - `python -m compileall -q backend tests` e `git diff --check` passaram sem avisos ou erros.
- Next action: Aguardar aprovação do usuário para iniciar OROS-F19.

### OROS-F17 — [Fase 1.7 · Self-Evolution] Evolução Supervisionada com Versionamento e Rollback

- Status: completed
- Created: 2026-11-27T13:15:00-03:00
- Updated: 2026-12-02
- Objective: Transformar feedback em propostas auditáveis de melhoria para prompts e configurações autorizadas, exigindo aprovação para Core/segurança e rollback automático se testes falharem (`EVO-01..08`).
- Acceptance criteria:
  - [x] 1.7.1 [Interpretação & Planejamento · EVO-01/EVO-02] Implementar `feedback_interpreter.py`, `behavior_analyzer.py`, `component_mapper.py` e `change_planner.py` em `backend/evolution/`
  - [x] 1.7.2 [Aplicação, Testes & Rollback · EVO-03..08] Implementar `patch_generator.py`, `test_runner.py`, `version_manager.py` e `rollback_manager.py` com barreira de aprovação para Core/Execution Gateway/Segurança
  - [x] 1.7.3 [Testes de Evolução · EVO-01..08] Validar `EVO-01` a `EVO-08` comprovando bloqueio de ativação quando testes falham e restauração via rollback
- Progress:
  - `backend/evolution/` completo (`FeedbackInterpreter`, `BehaviorAnalyzer`, `ComponentMapper`, `ChangePlanner`, `PatchGenerator`, `TestRunner`, `VersionManager`, `RollbackManager`) e conectado ao `bootstrap.py`/`lifecycle.py` com migração `v003_evolution_changes` e `SQLiteEvolutionChangeSetRepository`.
  - Aprovação humana vinculada de uso único via `ApprovalManager` exigida para Core, Security (`ExecutionGateway`), `prompts/core/` e alterações de arquivo; rollback explícito e automático em falha pós-ativação validados.
- Evidence:
  - `tests/integration/test_evolution_planning_phase17.py` + `tests/integration/test_evolution_phase17.py`: 16 passed; regressão completa: 100 passed com teste de vault externo excluído (`test_vault_notes_endpoint`).
  - `python -m compileall -q backend tests` e `git diff --check` passaram sem avisos ou erros.
- Next action: Aguardar aprovação do usuário para iniciar OROS-F18.

### OROS-F16 — [Fase 1.6 · Personality & Focus] Personalidade Consistente e Focus Guardian

- Status: completed
- Created: 2026-11-27T13:15:00-03:00
- Updated: 2026-12-01
- Objective: Estruturar identidade comportamental parametrizável sem comprometer honestidade (`PER-01..05`) e implementar acompanhamento persistente de objetivos, prioridades e desvios sem coerção (`FOC-01..07`).
- Acceptance criteria:
  - [x] 1.6.1 [Personality Engine · PER-01..05] Implementar `backend/personality/` (`identity.py`, `affective_expression.py`, `humor.py`, `communication.py`, `adaptation.py`) com sarcasmo/humor contextuais
  - [x] 1.6.2 [Focus Guardian · FOC-01..07] Implementar `backend/focus/` (`objective_manager.py`, `milestone_manager.py`, `focus_guardian.py`, `deviation_detector.py`, `priority_manager.py`, `user_profile.py` com consentimento explícito para dados sensíveis)
  - [x] 1.6.3 [Testes Comportamentais & Foco] Validar `PER-01` a `PER-05` e `FOC-01` a `FOC-07` garantindo persistência entre sessões e preservação da autonomia do usuário
- Progress:
  - Orientações de personalidade entram no prompt cognitivo; parâmetros persistem pela configuração local e feedback explícito gera proposta de mudança.
  - Objetivos, etapas, prazos, prioridades, bloqueios e ideias paralelas usam o repositório SQLite; compromissos explícitos com prazo são capturados na conversa Etapa 1 e alertas de desvio são consultivos.
- Evidence:
  - `tests/integration/test_personality_focus_phase16.py`: 6 testes passaram; regressão: 84 testes passaram com teste de vault externo excluído.
  - Configuração e objetivos verificados após reinício; alteração de prioridade exige justificativa; dado sensível requer consentimento explícito.
  - Commits locais `6e135cd`, `2bda605` e `6915e5b` (primeiro registro de documentação).
- Next action: Aguardar aprovação do usuário para iniciar OROS-F17.

### OROS-F15 — [Fase 1.5 · Autonomy & Proactivity] Proatividade, Evidence Tracker e Execution Gateway

- Status: completed
- Created: 2026-11-27T13:15:00-03:00
- Updated: 2026-12-01
- Objective: Implementar detecção de descobertas relevantes, conversão em iniciativas, rastreamento estrito de evidências (honestidade operacional) e gateway centralizado de permissões P0–P4 (`AUT-05`, `AUT-06`, `AUT-10`).
- Acceptance criteria:
  - [x] 1.5.1 [Proatividade · AUT-05] Implementar `discovery_analyzer.py` e `initiative_engine.py` em `backend/autonomy/proactivity/` preservando o pedido original
  - [x] 1.5.2 [Evidence Tracker · AUT-06] Implementar `evidence_tracker.py` validando execução real, retorno, aderência ao objetivo e proibição de conclusões fabricadas
  - [x] 1.5.3 [Execution Gateway & Permissões · AUT-10] Implementar `backend/security/execution_gateway.py`, `permission_manager.py` e `backend/autonomy/permissions/` com níveis P0–P4 e autonomia por domínio (`Observer`/`Collaborator`/`Autonomous`)
  - [x] 1.5.4 [Testes de Autonomia & Segurança] Validar `AUT-05`, `AUT-06` e `AUT-10` com cenários adversariais de bloqueio e honestidade operacional
- Progress:
  - EventBus publica propostas fundamentadas após conclusão de tarefa, sem iniciar trabalho novo.
  - Gateway registra ações, aplica política por domínio, usa aprovação persistente vinculada à tarefa/argumentos e associa evidência ao retorno real.
- Evidence:
  - `tests/integration/test_autonomy_phase15.py`: 6 passed; regressão completa: 78 passed, teste de vault externo excluído.
  - Migração v002 validada em banco v001 existente; app executou diagnóstico P0 com evidência e publicou iniciativa fundamentada.
- Next action: Fase 1.6 concluída; aguardar aprovação para OROS-F17.

### OROS-F14 — [Fase 1.4 · Cognitive Core] Engenharia de Contexto, Prompts Versionados e Estratégias Cognitivas

- Status: completed
- Created: 2026-11-27T13:15:00-03:00
- Updated: 2026-12-01
- Objective: Construir `backend/cognition/` e `backend/prompts/` com prompts modulares versionados, contexto seletivo, decomposição, tool use/ReAct, autoavaliação e proteção contra prompt injection (`COG-01..07`).
- Acceptance criteria:
  - [x] 1.4.1 [Prompt Architecture & Registry] Organizar `backend/prompts/` (`core/`, `cognition/`, `personality/`, `modes/`, `templates/`) e implementar `prompt_registry.py` com comparação e rollback
  - [x] 1.4.2 [Context Engineering · COG-05] Implementar `context_engine.py` com montagem seletiva de fontes sem carregar histórico indiscriminado
  - [x] 1.4.3 [Task Decomposition & Strategies · COG-01/COG-03] Implementar `task_decomposer.py` e `reasoning_strategies.py` (Prompt Chaining, ReAct, Parallelization, Evaluator-Optimizer, Few-shot, Structured Outputs)
  - [x] 1.4.4 [Tool Use & Self-Evaluation · COG-02/COG-04] Integrar execução segura de ferramentas e `evaluator.py` (Reflection e Iterative Refinement)
  - [x] 1.4.5 [Context Security · COG-06] Implementar sanitização/isolamento em `backend/security/input_validation.py` tratando conteúdo externo como dado não confiável
  - [x] 1.4.6 [Testes Cognitivos · COG-01..07] Validar `COG-01` a `COG-07` incluindo proteção contra prompt injection e testes de regressão
- Progress:
  - Prompt registry versionado e ligado ao repositório SQLite; contexto seletivo; decomposição tipada; estratégias e loop de ferramentas limitado.
  - Injeção em documento externo não habilita ferramenta fora do registro/política.
- Evidence:
  - `tests/behavioral/test_cog_phase14.py`: 6 passed (COG-01..06); regressão completa: 72 passed, um teste de vault externo excluído.
  - Ollama local: `CognitiveEngine.answer` respondeu OK; `TaskDecomposer` retornou plano válido com duas etapas.
- Next action: Aguardar aprovação do usuário para iniciar OROS-F15.

### OROS-F13 — [Fase 1.3 · Local Models] Infraestrutura Agnóstica de Modelos Locais e Roteamento

- Status: completed
- Created: 2026-11-27T13:15:00-03:00
- Updated: 2026-12-01
- Objective: Desacoplar o núcleo do provedor de inferência via `ModelProvider`, implementar `LocalModelProvider` com métricas/limites, ativar roteamento adaptativo por perfil (`Knowledge`, `General`, `Deep Reasoning`) e executar benchmarks locais.
- Acceptance criteria:
  - [x] 1.3.1 [Provider Interface] Implementar `backend/infrastructure/models/provider.py` com contratos `ModelRequest`/`ModelResponse`, métricas e capacidades
  - [x] 1.3.2 [Local Provider & Runtime] Implementar `local_provider.py` e `inference_runtime.py` integrando Ollama/OpenJarvis sem acoplamento no Core
  - [x] 1.3.3 [Roteamento Adaptativo] Evoluir `backend/core/model_router.py` para selecionar `knowledge`, `general` ou `deep_reasoning` sem invalidar contexto na troca de perfil
  - [x] 1.3.4 [Benchmarks & Telemetria] Criar benchmarks locais em `tests/benchmarks/` medindo raciocínio, tool use, structured output, latência, RAM e VRAM antes de fixar modelo padrão
- Progress:
  - Provider e runtime ligados ao bootstrap; roteamento preserva as mensagens originais.
  - Ollama local validado com os dois modelos já configurados.
- Evidence:
  - `tests/benchmarks/test_local_models.py`; `.session-manager/notes/fase-1-3-benchmark.md` (6/6 casos em cada modelo).
  - Suíte ampla passou após as alterações finais, com exclusão do teste de vault dependente de caminho externo.
- Next action: Aguardar aprovação do usuário para iniciar OROS-F14.

### OROS-F12 — [Fase 1.2 · Runtime] Runtime Conversacional, Execução em Background e Supervisão

- Status: completed
- Created: 2026-11-27T13:15:00-03:00
- Updated: 2026-11-27T17:09:22-03:00
- Objective: Separar o runtime conversacional imediato do runtime de execução assíncrona em background com persistência, recuperação, controle de recursos, progresso adaptativo e cancelamento seguro (`AUT-01..04`, `AUT-07..09`).
- Acceptance criteria:
  - [x] 1.2.1 [Conversational Runtime · AUT-01/AUT-02] Implementar `backend/runtime/conversation/` (`conversation_manager.py`, `response_handler.py`) com confirmação inicial rápida sem bloquear a conversa
  - [x] 1.2.2 [Fila & Escalonador · AUT-03] Implementar `job_queue.py`, `task_scheduler.py` e `background_worker.py` em `backend/runtime/background/` com prevenção de duplicidade e paralelismo seguro
  - [x] 1.2.3 [Gerenciamento de Recursos · AUT-09] Implementar `resource_manager.py` para CPU, RAM, VRAM, GPU, disco e prevenção de contenção de GPU durante inferência
  - [x] 1.2.4 [Supervisão & Progresso · AUT-02/AUT-07] Implementar `task_supervisor.py` e `progress_reporter.py` com atualizações adaptativas sem spam redundante
  - [x] 1.2.5 [Cancelamento & Recuperação · AUT-04/AUT-08] Implementar `cancellation_manager.py` e retomada idempotente de tarefas interrompidas após reinicialização
  - [x] 1.2.6 [Testes de Runtime] Validar `AUT-01` a `AUT-04` e `AUT-07` a `AUT-09` com testes automatizados de concorrência, cancelamento e crash recovery
- Progress:
  - Context recovered from SESSION.md; starting Phase 1.2 Runtime implementation
- Evidence:
  - tests/unit/ + tests/integration/: 26 passed in 1.18s (AUT-01..04, AUT-07..09 + FND-01..06); legacy suite (excluding test_vault_notes_endpoint): 37 passed in 6.90s
- Next action: Completed

### OROS-F11 — [Fase 1.1 · Foundation] Fundação modular, contratos, configuração, persistência e eventos

- Status: completed
- Created: 2026-11-27T13:15:00-03:00
- Updated: 2026-11-27T13:23:00-03:00
- Objective: Implementar e validar a fundação operacional da Etapa 1 dentro de `backend/` (`contracts/`, `config/`, `infrastructure/persistence/`, `core/`, `observability/`, `app/`) atendendo aos critérios `FND-01` a `FND-06` sem quebrar módulos existentes.
- Acceptance criteria:
  - [x] 1.1.1 [Dependências] Adicionar `pydantic>=2.7` e `pyyaml>=6.0` no `pyproject.toml` e sincronizar `.venv`
  - [x] 1.1.2 [Contratos · FND-04] Implementar camada Pydantic v2 em `backend/contracts/` (10 contratos, 11 `TaskState`, regra de evidência em `completed`, política P0–P4 sem auto-concessão)
  - [x] 1.1.3 [Configuração · FND-02] Implementar `ConfigManager` e `OrosConfig` em `backend/config/` com `defaults/default.yaml`, ponte `config/oros.json`, override YAML/DB/env e reload atômico
  - [x] 1.1.4 [Observabilidade · FND-06] Implementar `StructuredLogger` em `backend/observability/logging/` com JSONL, contexto correlacionado e redação automática de segredos
  - [x] 1.1.5 [Persistência · FND-03] Implementar `SQLiteDatabase` (WAL), `MigrationRunner` (`v001_initial_foundation`), protocolos de repositório e os 9 repositórios SQLite em `backend/infrastructure/persistence/`
  - [x] 1.1.6 [Application Core · FND-05] Implementar `EventBus` (idempotência, isolamento de falhas, persistência e replay), `PolicyManager`, `ModelRouter`, `PlanningEngine`, `ApplicationContext` e `CoreOrchestrator` em `backend/core/` sem acoplamento a `sqlite3` ou `infrastructure`
  - [x] 1.1.7 [App & Bootstrap · FND-01] Implementar `OrosApplication` (`lifecycle.py`), `bootstrap.py` e endpoint aditivo `GET /api/foundation/health`
  - [x] 1.1.8 [Validação · FND-01..06] Criar e aprovar suíte unitária/integração/AST da Fase 1.1 sem regressões nos testes legados
- Progress:
  - Planejamento concluído e sessão inicializada; implementação da Fase 1.1 iniciada.
- Evidence:
  - FND-01..06: 16 passed in 0.84s; regression suite (excluding test_vault_notes_endpoint): 37 passed in 6.97s; AST core decoupling verified
- Decisions: ADR-0001, ADR-0002
- Next action: Completed
