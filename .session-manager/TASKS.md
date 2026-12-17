# Tasks

<!-- Session Manager task records. Markdown is authoritative. -->

## Active

### OROS-OBS-01 — Full Runtime Observability (F0–F4)
- Status: in_progress (infraestrutura F1–F4 concluída; aceite presencial de voz pendente)
- Created: 2026-12-16
- Updated: 2026-12-17
- Objective: Rastreamento unificado ponta a ponta (`traces` / `trace_spans`, `v027`), correção de falsos sucessos, herança automática no `ExecutionGateway`, cobertura transversal e evolução da aba Atividades (`activity.js`).
- Acceptance criteria:
  - [x] F0 auditoria e backlog de 11 achados (`notes/obs-01-f0-backlog.md`)
  - [x] F1 contexto unificado (`TraceContext`), persistência SQLite (`v027`), redação de segredos e guarda contra reuso de PID
  - [x] F2 fluxos verticais (Chat, Browser Hyprland com `before_windows`, Aprovação posterior em Tasks) + correção de falsos sucessos (`UNVERIFIED`, `EvidenceTracker`, `orchestrator.py`)
  - [x] F3/F4 cobertura transversal (`ExecutionGateway`, `BackgroundRuntime`, `VoiceTurnManager`, `RealtimeVoiceSession`, `WakeDaemon`, `Research` + `research_stream`, `VaultBridge`, `KnowledgeCore`, `Sentinel`, `Terminal`, `Code/Agy`, `RAG`, `Memory`) e fidelidade semântica (`derive_trace_semantics` com `indeterminate`)
  - [x] Validação visual em Chromium real (`val_f4_activity.png`) e instalação principal na porta `8000` (`v027`, `/api/observability/traces`, export JSON, SSE)
  - [ ] Validação presencial humana de voz (microfone PipeWire, `WakeDaemon`, `Immersion`, TTS físico e barge-in)
- Target files: `backend/observability/tracing/tracer.py`, `backend/infrastructure/persistence/migrations/v027_observability_traces.py`, `backend/security/execution_gateway.py`, `backend/cognition/{engine,tool_use}.py`, `backend/orchestrator.py`, `backend/views.py`, `backend/speech/realtime/{session,turn_manager}.py`, `backend/wake_daemon.py`, `frontend/js/views/{activity,vault-client}.js`
- Evidence: `test_observability_obs01.py` (`9 passed`), suíte consolidada (`84 passed, 3 skipped`), benchmark pós-F4 (`overhead_p50=11.65ms`, `p95=12.33ms`, `~5KB/trace`), porta `8000` (`154` traces, `302` spans).
- Next action: Reiniciar porta `8000` para carregar o ajuste final `indeterminate`/`research_stream` e executar **OROS-VAL-01** + rodada presencial de voz.

- Nenhuma tarefa SPECTOR-BI ativa em código offline; resta apenas validação manual em execução real com internet/browser e instalação opcional de dependências (`duckdb`, `pyarrow`, `rapidfuzz`, `selectolax`, `playwright`, `lighthouse`).

### VOICE-VAL-01 — Validação real e visual do Voice Manager
- Status: blocked
- Created: 2026-12-11
- Updated: 2026-12-11
- Objective: Confirmar áudio local/remoto e a aba Config fora dos mocks.
- Acceptance criteria:
  - [x] Piper real sintetiza WAV e chunks PCM no caminho realtime
  - [x] Edge real sintetiza MP3 e transmite chunks com monitor
  - [x] API local retorna `active_voice_config` alinhada à seleção
  - [ ] Inspeção visual da aba Config no navegador
- Target files: `backend/voice_manager/adapters.py`, `tests/voice_manager/test_adapters.py`, `frontend/js/views/config.js`
- Progress: Piper 2,15 s/39 chunks PCM; Edge MP3 e 19 chunks. Streaming Edge tenta de novo antes do primeiro chunk e cancela prontamente.
- Evidence: validação anterior registrou Piper WAV/PCM, Edge MP3/chunks e GET `/api/voice/config` HTTP 200; auditoria 2026-12-11 repetiu `tests/voice_manager/ tests/speech/` dentro de uma suíte focada de 126 testes, todos aprovados. Inspeção visual segue sem evidência.
- Blockers: Ferramenta de navegador retornou “browser access host is unavailable”; inspeção visual não concluída.
- Next action: Abrir a aba Config no navegador da máquina e conferir voz/rate exibidos e mudança sem reiniciar.

### OROS-F27 — [Etapa 2.7 · Whisper & Voz] Modularização ASR, Correção Contextual e Benchmark WER
- Status: blocked
- Created: 2026-12-02T14:20:00-03:00
- Updated: 2026-12-09
- Objective: Modularizar `backend/voice.py` em `backend/speech/`, configurar vocabulário/pós-correção/gate e validar ganho de WER sobre Whisper Base em dataset real.
- Acceptance criteria:
  - [x] 2.7.1 Modularizar `backend/speech/` preservando compatibilidade com `backend/voice.py` (`E2-10`)
  - [x] 2.7.2 Vocabulário YAML, pós-correção não-alucinatória e gate por baixa confiança
  - [ ] 2.7.3 Medir WER, termos-chave, latência e correções incorretas (`base` vs `small`) em gravações reais
- Progress:
  - Modularização `backend/speech/`, benchmark sintético Piper (18 amostras) e integração `InferenceManager` concluídos.
- Evidence:
  - [fase-2-7-validation.md](notes/fase-2-7-validation.md); `tests/speech/` (`10 passed`); Piper sintético: WER `0.2426` -> `0.1541`, recall `14/22` -> `19/22`, erros `0/18`.
  - Auditoria 2026-12-11: `tests/speech/` passou na suíte focada; `tests/benchmarks/corpus_manifest_v2.json` declara `pending_operator_recordings`, sem evidência de corpus humano autorizado.
- Blockers:
  - Aguardando corpus de gravações reais autorizadas do operador (`E2-09`/`E2-10`).
- Next action: Rodar `HF_HUB_OFFLINE=1 .venv/bin/python tests/benchmarks/benchmark_whisper_f27.py --manifest <caminho>` com gravações reais e fechar Decisão #5.

## Backlog

- OKE F0 e F1 concluídas em `docs/knowledge-ecosystem/TASKS.md`; F1 validada em PostgreSQL isolado (10 testes Core + 53 regressões), backups/restaurações SQLite verificados. F2–F7 pendentes; próximo passo OKE-KNOW-001 e OKE-LIB-001.

### OROS-LLM-00–08 — Reconciliação de aceite (auditoria 2026-12-11)
- Status: partial; os nove registros arquivados dizem `completed`, mas todos os critérios continuam desmarcados. Histórico preservado em [OROS-LLM-20261211.md](archive/OROS-LLM-20261211.md).
- OROS-LLM-00: quatro documentos existem; validação pelo operador não comprovada. Documentos contêm contagens/estado anteriores à migração.
- OROS-LLM-01: criptografia e CRUD em SQLite passam testes unitários; cadastro pela interface falha porque GET e POST compartilham a mesma rota e a view GET vence. Reinício/UI completa não comprovados.
- OROS-LLM-02/03: registry e adaptador LiteLLM existem, mas runtime só seleciona `openai`, `local`, `llama_cpp`; nenhum teste cloud real. Catálogo cloud não integrado; resposta LiteLLM omite `profile` obrigatório.
- OROS-LLM-04: health, quotas, circuit breaker e selector passam testes isolados; seleção do `DefaultModelRouter` não os chama. `QuotaManager.record_usage` chama método ausente em `ConsumptionManager`.
- OROS-LLM-05: fragmentos/contexto persistem em teste isolado; `ExecutionManager` é apenas memória e `RecoveryManager.verify_tool_result` retorna sempre `None`. Continuidade/falha real não comprovadas.
- OROS-LLM-06: routers STT/TTS e Voice Manager existem; integração com fluxo LLM e fallback STT cloud em sessão real não comprovados. Evidência de voz selecionada é local/testes; inspeção visual pendente em VOICE-VAL-01.
- OROS-LLM-07: quatro seções visuais existem; cadastro de provedor/credencial e edição de modelos não funcionam de ponta a ponta. Saúde/uso não mostram quota operacional do provedor.
- OROS-LLM-08: `backend/evolution/` tem rollback validado em 16 testes próprios; 14 critérios finais, etapas Shadow→Production e rollback específico da migração LLM sem evidência.
- Evidence: 126 testes focados (`tests/intelligence`, adaptador, voz, Spector F07) e 16 de evolução passaram nesta auditoria; são verificações locais, não aceite integrado LLM.
- Next action: revisão deste relatório antes de qualquer implementação.

### OROS-LEAN-02 — Redução efetiva de complexidade (Etapas 1–5)
- Status: completed (2026-12-16; commits `3ce8d3e`, `69c6a0f`, `cd8e82b`)
- Created: 2025-12-15
- Updated: 2026-12-16
- Objective: reduzir complexidade estrutural e duplicação semântica no núcleo cognitivo, runtime conversacional, bootstrap e views preservando segurança, contratos públicos e alterações concorrentes.
- Objective: reduzir código/responsabilidades duplicadas de `backend/orchestrator.py` (1749 LOC) preservando funcionalidades e proteções AUD-01..10. Sem OROS 3.0, sem novas camadas/registry/DI, sem redução artificial de LOC.
- Baseline (2026-12-15): orchestrator.py 1749 LOC; diff pré-existente não commitado +28/-4 (vault P2, V-03 SystemHealthTool, AUD-03 RunShellTool, httpx warmup) — preservar.
- Target files: `backend/orchestrator.py` (principal); possivelmente `tests/test_orchestrator_voice_coder.py`, `tests/test_security_aud.py`, `tests/test_security_repair02.py`

#### OROS-LEAN-02-A — Baseline e código morto (Fase A) ✓ executada 2026-12-15
- Status: completed (baseline + remoções comprovadas aplicadas; ver Evidence)
- Evidence (Fase A):
  - Baseline: orchestrator.py 1749 LOC; módulos envolvidos 6327 LOC (cognition 721, core 1171, bootstrap 935, rag 257, guardian 303, shell 144, sentinel 701, gateway 320). Diff pré-existente preservado (+28/-4: vault P2, V-03, AUD-03, httpx).
  - Testes baseline (63 diretos, DJANGO_SECRET_KEY de teste): 60 passed, 3 failed pré-existentes (`test_orchestrator_adapter.py:...multiple_tool_calls/reports_tool_failure/returns_pending_guardian_approval` — `tools_used` ganhou `status`/`error`, testes esperam só `name`/`ok`; reproduz no HEAD limpo), 0 skipped. `test_stt_spelling_dotfiles_and_model_switch` é flaky de infra (Whisper real) — passa isolado.
  - Vereditos: `_guardian_gate` DEAD (só definição+docs); `build_instant_ack` stub sempre-None (só testes); `_OrosTool.to_openai_function` sem chamador de produção (só 1 teste); `ToolSpec` campos `cost_estimate/latency_estimate/requires_confirmation/timeout_seconds/required_capabilities/metadata` nunca lidos; `_Legacy*` INTERNAL-ONLY; `warmup_llm_async`/`get_current_system_prompt`/`select_tools_for_query`/`scan_projects` consumers externos legítimos (preservados); `ack` é contrato (`payload["ack"]=""` assertido + frontend lê evento SSE `ack`).
- Subtasks:
  - A1: consumidores de `_guardian_gate`, `build_instant_ack`, `_OrosTool.to_openai_function`, adaptadores `_Legacy*`, `ToolSpec` (campos não lidos), globais `_components_lock` etc. — agent Explore read-only.
  - A2: LOC baseline dos módulos envolvidos + inventário/resultado de testes do orchestrator + chaves do payload consumidas por frontend/testes — agent Explore read-only.
- Acceptance: tabela símbolo→referências→DEAD/INTERNAL/EXTERNAL com path:line; LOC antes registrado; testes baseline com contagem passed/failed/skipped.
- Next action: aplicar remoções comprovadas; registrar bloqueios sem declarar aceite.

#### OROS-LEAN-02-B — Simplificação local ✓ executada 2026-12-15 (aguardando aceite)
- Status: completed_pending_acceptance (2026-12-15)
- Evidence (Fase B):
  - `_payload()` interno em `run_orchestrator` consolida os 4 dicts de retorno (Dunst, Ollama-off ação, Ollama-off runtime/HF, caminho principal); chaves e valores idênticos, incluindo `ack=""`; comportamento de eventos preservado (HF continua sem emitir "done", como no original).
  - Removidos: `_guardian_gate` morto + `guardian = Guardian()` órfão, `ack_text` (sempre None), `build_instant_ack`, `_OrosTool.to_openai_function`, 6 campos mortos de `ToolSpec` + `timeout_seconds=310.0` em `AntigravityCoderTool`. Testes ajustados só nos contratos removidos (`tests/test_orchestrator_voice_coder.py`).
  - Métricas: orchestrator.py 1749 → 1704 LOC (−45 líquidas na working tree; diff total +81/−102 incluindo o +28/−4 pré-existente). Caminhos de inferência inalterados (4); sem novas camadas/registry.
  - Testes pós-A+B (128 coletados, 8 arquivos diretos+segurança): 125 passed, 3 failed = exatamente as 3 falhas pré-existentes do adapter (nenhuma regressão nova), 0 skipped. `test_stt_spelling_*` flaky de infra passa isolado.
- Blockers:
  - Aceite pendente do operador (não declarar aceite sem revisão do diff).
  - 3 testes de `test_orchestrator_adapter.py` seguem vermelhos por contrato `tools_used` (pré-existente, HEAD) — corrigir exige atualizar as asserções para o shape atual `{name, ok, status, error}`; fora do escopo A+B, não mascarado.
- Escopo: consolidar montagem de payload em `run_orchestrator` (4 dicts repetidos, early returns Dunst/Ollama-off/HF), remover variáveis/estados redundantes (ex.: `_guardian_gate` morto, `ack` sempre vazio), eliminar conversões desnecessárias. Preservar contrato SSE/payload e comportamento.
- Acceptance: diff + métricas antes/depois (LOC, caminhos de inferência, complexidade de run_orchestrator) + testes relevantes verdes por fase; suíte segurança/integração no fim da rodada.
- Next action: executar após LEAN-02-A.

#### OROS-LEAN-02-C — Registro de ferramentas ✓ executada 2026-12-15 (aceite A+B preliminar)
- Status: completed_pending_acceptance (2026-12-15)
- Evidence:
  - `_legacy_tool_factories(ctx)` = única fonte de instanciação das 14 ferramentas; `build_oros_tools` (13 públicas, sem `research_documents`) e `_register_legacy_tools` derivam dela. Removidos: `temp_tools` + mapa paralelo de 14 lambdas em `_register_legacy_tools` e lista manual duplicada em `build_oros_tools`. `_make_tool_handler(tool_name)` reinstancia via factory+ctx atual a cada execução (on_event/callbacks corretos). Nomes/parâmetros/permissões/domínios/`specialist`, `ToolResult` estruturado e eventos inalterados; nenhum registry/manager novo.
  - Verificação: `build_oros_tools()` = 13 nomes únicos na ordem original; `research_documents` continua 14ª registrada e só entra no turno com callback (contrato de `test_orchestrator_adapter.py:53`).

#### OROS-LEAN-02-D — Seleção e grounding ✓ executada 2026-12-15
- Status: completed_pending_acceptance (2026-12-15)
- Evidence:
  - `_TOOL_KEYWORDS`/`_TOOL_COMPANIONS`/`_FALLBACK_ALL_KEYWORDS` + `_matches_any`: critérios únicos reusados por `select_tools_for_query`, `_gather_live_grounding` e pelo filtro do turno (removida a refiltragem duplicada de `get_current_time`). Conjuntos por ferramenta idênticos aos anteriores (incl. sobreposições `memória`→system_health+memory_search preservadas).
  - Grounding somente leitura: removidas a chamada a `run_proactive_maintenance`, o evento SSE "Manutenção Proativa" e o bloco `<acoes_proativas_executadas>` do `_gather_live_grounding`. Manutenção ativa preservada em `SystemHealthTool.execute` → `run_proactive_maintenance(approval_id/aprovals)` (V-03, sem tocar `sentinel.py`/gates). Prompt atualizado (regras 2–3) para apontar à ferramenta. `system_health` permanece em `enabled_tools` quando selecionada (não removida pelo filtro grounded).
  - Verificação executada: grounding de "saúde+projetos" → `run_proactive_maintenance` 0 chamadas, 0 eventos de manutenção, `auto_tools=[system_health, list_projects]`, `<dados_reais_ao_vivo>` presente. Seleção: greeting→`[]`, coding→`[agy, list_projects, run_shell]`, projects→`[list_projects, run_shell]`, health→`[system_health]`, vault→`[vault_read, vault_write]`, fallback→13.
  - Métricas: orchestrator.py 1704 → 1709 LOC (**+5 líquidas** — ganho é deduplicação, não LOC: −209/+225 no diff total da working tree vs HEAD, incluindo A+B e o +28/−4 pré-existente). Testes (128, 8 arquivos): 125 passed, 3 failed = pré-existentes do adapter (não corrigidos, conforme instrução), 0 skipped.
- Blockers:
  - Aceite pendente do operador para C+D (não declarar aceite).
  - Risco residual de qualidade contextual: sem manutenção no grounding, modelo 3B/4B precisa acionar `system_health` para executar correções — mitigado por prompt + ferramenta selecionada; confirmar em uso real.
  - Fases E–H NÃO iniciadas (conforme instrução).

#### OROS-LEAN-02-E — Bootstrap e DI ✓ executada 2026-12-15 (aceite C+D preliminar)
- Status: completed_pending_acceptance (2026-12-15)
- Evidence:
  - Bundle único `_LegacyComponents` (event_bus, inference_runtime, tool_registry, context_engine, cognitive_engine) substitui 11 globais + lock; `_components_lock` mantido (double-checked init, thread-safety real). Aliases legados (`_event_bus`, `_tool_registry`, ...) ficam sincronizados no `_ensure` e `run_orchestrator` dá precedência ao alias só quando monkeypatchado (testes) — estado canônico é o bundle.
  - Reuso oficial: `get_application()` já fornecia `approval_manager`, `evidence_tracker`, `context.execution_logs` (agora `ctx.config_manager` também para Policy/Router/Provider). NÃO consolidados `app.cognitive_engine`/`app.tool_registry`: contratos incompatíveis (sem Guardian gate, sem as 14 ferramentas, prompts versionados, providers/metrics diferentes) e a Fase G exige prova antes de remover gates.
  - Baseline E: 128 testes (8 arquivos) → 125 passed, 3 failed pré-existentes do adapter, 0 skipped. Nenhuma regressão nova.

#### OROS-LEAN-02-F — Inferência e prompts ✓ executada 2026-12-15
- Status: completed_pending_acceptance (2026-12-15)
- Evidence:
  - Adaptadores `_LegacyInferenceRuntime`/`_LegacyContextEngine` AVALIADOS e MANTIDOS: têm efeitos com contrato de teste vigente (publicação de eventos cognition.turn/tool e `model_name`/`temperature`/`max_tokens` por chamada via ContextVar). Removê-los exigiria mover efeitos para o engine genérico sem equivalência comprovada.
  - Seletor de modelo: NÃO migrado para `DefaultModelRouter.route()` (evidência: probe real retornaria `qwen2.5:3b` para os modelos instalados, enquanto o atual retorna `qwen3:4b-instruct`; o router não vê modelos instalados do Ollama nem `OROS_OLLAMA_MODEL`). Seleção legada já é única: `rag.select_best_chat_model` (orquestrador, `ask_ollama`, warmup, views).
  - Warmup corrigido reutilizando `ask_ollama` (sem POST httpx próprio nem num_ctx/endpoint duplicados); `_WARMUP_DONE` só após sucesso (retry na próxima chamada se Ollama estava fora).
  - Prompt consolidado: `_fallback_prompt` agora deriva de `_build_system_prompt` (persona/grounding/RAG/research) + histórico + pergunta; `rag.build_prompt` removido do orquestrador.
  - Fallbacks preservados: `ask_ollama` (local) e `ask_huggingface` (offline) intactos; Ollama real validado (turno simples "Que horas são?" → `qwen3:4b-instruct`, 1 turno, 14,7 s, resposta correta) e warmup real (`True` → segunda chamada `False`).
  - Dúvida de 3B/4B pós-D validação: `system_health` foi acionado pelo modelo real e executou; a resposta final do qwen3:4b veio vazia (limite `max_tokens=700` com modelo de raciocínio), não por falta da ferramenta.
  - LOC: orchestrator.py 1709 → 1731 (+22; helpers/comentários de evidência; E+F não têm redução líquida comprovada sem mudar comportamento). Testes: 125 passed / 3 failed pré-existentes / 0 skipped.

#### OROS-LEAN-02-G — Segurança (em revisão)
- Status: in_progress (2026-12-15)
- Evidence:
  - Nenhum controle removido. Papéis distintos: `Guardian` (ação/recurso legados), `ApprovalManager` (fingerprint de nome+domínio+nível+argumentos+task_id, TTL, consumo único), `ExecutionGateway` (policy/schema/evidência), `CommandExecutor` (allowlist argv, metacharacters, confinamento de paths), `validate_command` (caminho histórico) e `RunShellTool` (terminal flutuante só risco 0).
  - Sondas: `rg --pre /tmp/...` e `find -fprintf /tmp/out` são bloqueados quando o caminho está fora de `allowed_shell_dirs`, mas o classificador textual pode dar risco 0 a cabeças como `rg`, `cat` e `echo`. O terminal flutuante executa via `bash -lc`, portanto a equivalência entre gates não foi comprovada para preprocessor já dentro da allowlist ou expansão/redirecionamento do shell. Achado residual a decidir, sem simplificação nesta rodada.
- Next action: registrar como risco residual; não remover gates.

#### OROS-LEAN-02-H — Validação final e revisão crítica (em execução)
- Status: in_progress (2026-12-15)
- Evidence:
  - Testes de segurança focados passaram inline (Guardian/executor/gateway, `test_security_aud.py`, `test_security_repair02.py`).
  - Suíte completa repetida: EXIT=1, 27 FAILED e 62 ERROR, concentrados em SPECTOR/integração; as três falhas pré-existentes do adapter continuam. O executor não devolveu um total agregado confiável nesta saída.
  - Prompt: principal ~3033–3327 chars (≈758–832 tokens estimados) nos quatro cenários; fallback atual 2866 chars (≈716 tokens) contra ~500–533 chars (≈125–133 tokens) do antigo `rag.build_prompt` → a consolidação aumentou esse caminho em ~2333–2366 chars.
  - `system_health`: payload diagnóstico medido em ~5599 chars (~1400 tokens estimados). Resposta vazia real em investigação.
- Blockers:
  - Suíte completa vermelha por falhas fora do Orchestrator (SPECTOR/integração/migrations) e pelas três asserções pré-existentes do adapter; LEAN-02 NÃO concluído.
  - Risco residual de classificação de leitura no caminho `bash -lc` (LEAN-02-G).
- Next action: concluir diagnóstico da resposta vazia, atualizar asserções só se `status`/`error` forem extensão intencional, e fechar comparativo HEAD vs atual.

## Completed

### OROS-TASK-LIFECYCLE-VAL-01 — Auditoria de Aceite e Consolidação Residual
- Status: completed (com ressalvas documentadas; 223/223 testes pós-consolidação final + Chromium real + reconciliação de bancos com backups em `data/backups/pre_val_reconcile_20261216/`)
- Created: 2026-12-16
- Updated: 2026-12-16
- Objective: Comprovar critérios da `OROS-TASK-LIFECYCLE-01` e executar consolidação residual antes dos adaptadores CLI do OROS 3.0 (Gateway único, escopo de locks multi-processo, métricas para `OROS-LEAN-02` e diagnóstico empírico das falhas residuais).
- Acceptance criteria:
  - [x] Reconciliação dos bancos (`Guardian.reconcile`, `Guardian.expire_stale` para linhas legadas NULL, `ApprovalManager.reconcile_stale`): backup consistente + ensaio isolado idempotente (`0`/`0` na 2ª execução) + reconciliação viva preservando histórico (`guardian_audit`: 141 mantidos, `pending` `20→0`, `approved` `40→0`, `expired` `56→116`, `consumed` `25`; `oros.sqlite3`: `tasks` intactas `failed:18/completed:2`, `action_approvals` `pending:18,approved:8,consumed:8 → rejected:26,consumed:8`).
  - [x] Janelas 1–6 de falha/recuperação e deduplicação concorrente cross-channel + preservação de novas solicitações idênticas comprovadas em `tests/integration/test_lifecycle_acceptance_val01.py` (`7 passed`), com `_schema_lock` + proteção SQLite `"duplicate column name"`, `_REQUEST_LOCK` e `dedup_key` sem `origin`.
  - [x] Restrição multi-processo explícita: `_REQUEST_LOCK` é `threading.Lock` (processo único `manage.py runserver --noreload`); em execução com `backend.wake_daemon` (2º processo OS), `_schema_lock` é protegido pelo tratamento `"duplicate column name"` no SQLite, enquanto deduplicação de novas pendências entre processos depende de delegação HTTP ou índice/tabela compartilhada a evoluir no OROS 3.0.
  - [x] Unificação do `ExecutionGateway`: schema de `web_search` normalizado em `backend/tools/web/web_tools.py` (`WEB_SEARCH_PARAMETERS` com `query`, `max_results`, `save_to_vault` e `_CONTEXT_SEARCH_CALLBACK`) e `get_current_time` compatível em `bootstrap.py` — eliminando a 2ª instância de `ExecutionGateway` em `orchestrator.py` (restam apenas **1** `ExecutionGateway` e **1** `PolicyManager` em `bootstrap.py`).
  - [x] Regressão `VoiceTurnManager` em `test_e2e_scenario_a` (`_VOICE_OPERATIONAL_RE` capturando `"status do sistema"`) corrigida; `tests/integration/test_voice_e2e_f10.py` passou `3/3`.
  - [x] Classificação empírica das 4 falhas: (1) `tests/frontend/test_remote_voice.mjs` preexistente/concorrente (`git diff 6e72c9c` em `frontend/js/remote-voice.js`); (2) `test_phase19_e2e_observability` preexistente (`[1..18]` vs 26 migrações em `v001..v026`); (3) `test_api::test_vault_notes_endpoint` apenas bloqueio do sandbox (`/home/borges/minha-mente`; passa `3/3` fora do sandbox); (4) `test_voice_e2e_f10::test_e2e_scenario_a` corrigida (`3/3`).
  - [x] Insumo registrado para `OROS-LEAN-02`: delta consolidado e separação entre complexidade necessária (segurança, contratos Pydantic, state machine, lifecycle) vs duplicação evitável (`views.py`, wrappers legados em `orchestrator.py`).
- Evidence:
  - Pós-consolidação final (`9c70f14`): `DJANGO_SECRET_KEY=test-secret-key .venv/bin/pytest tests/test_guard_rules.py tests/test_guardian.py tests/test_shell.py tests/test_security_aud.py tests/test_security_repair02.py tests/integration/test_tasks_audit_flow.py tests/integration/test_task_lifecycle_stage2.py tests/integration/test_task_approval_e2e.py tests/integration/test_lifecycle_acceptance_val01.py tests/integration/test_autonomy_phase15.py tests/integration/test_vault_bridge_api.py tests/integration/test_fnd_foundation.py tests/integration/test_runtime_execution.py tests/integration/test_tool_calling_f23.py tests/integration/test_frontend_v2_official.py tests/integration/test_voice_e2e_f10.py tests/unit tests/behavioral tests/test_orchestrator_adapter.py tests/tools/test_terminal_specialist_e2.py tests/speech/test_streaming_llm_and_turns_f04.py tests/speech/test_full_duplex_barge_in_f06.py tests/speech/test_interactive_session_f08.py tests/speech/test_wake_global_regressions.py -v` → `223 passed in 66.17s`.
  - Fora do sandbox: `tests/test_api.py` → `3 passed in 3.46s`.
  - Chromium headless (`browser_e2e_check.py`) contra servidor WSGI/SQLite isolado → exit `0`; `node --check` nos 6 JS editados → exit `0`.
- Caveats: (1) `tests/frontend/test_remote_voice.mjs` segue falhando por alteração concorrente alheia; (2) `test_phase19_e2e_observability` espera 18 migrações contra 26 existentes e `test_etapa2_e2e_f29:359` preexistente vê `allow_in_strict_offline=True` em `bootstrap.py:760`; (3) terminal flutuante Hyprland com `pacman`/`systemctl` vivos não foi aberto por segurança; (4) deduplicação de novas tarefas é thread-safe no processo servidor único (cross-process com `wake_daemon` depende de HTTP/índice em SQLite no OROS 3.0).

### OROS-TASK-LIFECYCLE-01 — Consolidação do Ciclo de Vida Operacional, Aprovações Persistentes e Guard Rules
- Status: completed (com ressalvas documentadas — ver `OROS-TASK-LIFECYCLE-VAL-01`)
- Created: 2026-12-16
- Updated: 2026-12-16
- Objective: Consolidar o ciclo operacional ponta a ponta do O.R.O.S. (solicitação em qualquer canal → `Task(AWAITING_APPROVAL)` persistente + `Guardian` vinculado por digest SHA-256 → aprovação no painel Tasks → revalidação e despacho via `BackgroundExecutionRuntime` + `ExecutionGateway` → evidências verificáveis → retorno ao Tasks, notificações e conversa original), incluindo regras configuráveis do Guard (Opção 1B), entrega de resultado à origem (Opção 2A) e roteamento de voz (Opção 3A aprimorada).
- Acceptance criteria:
  - [x] Correções críticas de segurança: `backend/security/command_policy.py`, remoção de `bash -lc` no `RunShellTool`, bloqueio de flags perigosas (`rg --pre`, `wc --files0-from`, `tail --pid`, `git -c...`), reclassificação de interpretadores/runners para `P2`, fix de `_ROOT_RM_RE`, e Opção 1B (`trusted` restrito à allowlist com `prefix`/`exact` sem alterar `PermissionLevel`).
  - [x] Identidade persistente pré-aprovação com vinculação `(task_id, tool_name, args_sha256, origin, conversation_id)`, deduplicação, expiração, rollback em falha de enfileiramento e reconciliação no startup (`TaskScheduler.reconcile_pending_approvals`).
  - [x] Integração aprovação→execução (`backend/runtime/background/task_approval_lifecycle.py`, handlers registrados em `bootstrap.py`, `/api/guardian/<id>/approve` com `execute`, `/api/guardian/rules*`).
  - [x] Integração dos canais (`views.py`, `vault_bridge.py`, `sentinel.py`, `remote_voice.py`, `wake_daemon.py`) e `VoiceTurnManager` (Opção 3A aprimorada + evento `voice.approval_required`).
  - [x] Interface Tasks e notificações (`tasks.js`, `chat.js`, `immersion.js`, `dashboard.js`, `realtime-voice.js`, `command.js`).
- Evidence: `DJANGO_SECRET_KEY=test-secret-key .venv/bin/pytest tests/test_guard_rules.py tests/test_guardian.py tests/test_shell.py tests/test_security_aud.py tests/test_security_repair02.py tests/integration/test_tasks_audit_flow.py tests/integration/test_task_lifecycle_stage2.py tests/integration/test_task_approval_e2e.py tests/integration/test_autonomy_phase15.py tests/integration/test_vault_bridge_api.py tests/test_orchestrator_adapter.py tests/tools/test_terminal_specialist_e2.py tests/speech/test_streaming_llm_and_turns_f04.py tests/speech/test_full_duplex_barge_in_f06.py tests/speech/test_interactive_session_f08.py tests/speech/test_wake_global_regressions.py -v` (`159 passed in 19.18s`); `node --check` em `tasks.js`, `chat.js`, `immersion.js`, `dashboard.js`, `command.js`, `realtime-voice.js` (exit 0).
- Limitations: `node --test tests/frontend/*.mjs` teve `2 passed` (`test_global_wake.mjs`, `test_toast_stack.mjs`) e `1 failed` pré-existente em `tests/frontend/test_remote_voice.mjs` (`processing !== speaking`, fora do escopo alterado); UI no navegador e execução real de `pacman`/`systemctl` em terminal flutuante não foram exercitadas ao vivo.

### SPECTOR-BI-13..14 — Fase V: Validação, Segurança, Observabilidade e Benchmark
- Status: completed (suíte offline verificada; benchmark conectado com internet real pendente de janela online)
- Created: 2026-12-14
- Updated: 2026-12-14
- Objective: Suíte E2E com os 15 casos obrigatórios e benchmark Catalão 50 empresas (`BI-13`), telemetria 12 métricas `/api/spector/bi/metrics`, `SourcePolicy`, proteção SSRF/prompt/AIza e docs (`BI-14`).
- Target files: `backend/spector/infrastructure/{__init__,telemetry,source_policy,rate_limiter,quota_manager}.py`, `backend/spector/{security,runtime,urls,views}.py`, `backend/spector/business/benchmark.py`, `docs/spector/BUSINESS_INTELLIGENCE.md`, `tests/spector/{test_business_e2e,test_benchmark_catalao}.py`
- Evidence: `test_business_e2e.py` + `test_benchmark_catalao.py` (`16 passed`, 50/50 Catalão offline, 0 falsos positivos), suíte Fases I–IV + `google_places/` + Frontend v2 (`63 passed`), `tests/unit/` + `test_guardian.py` + `test_context.py` (`33 passed`), `node --check`/`node --test` (`3/3`), `git diff --check` limpo.

### SPECTOR-BI-11..12 & GP-07 — Fase IV: Orquestração, Streaming SSE e Interface/Config
- Status: completed
- Created: 2026-12-14
- Updated: 2026-12-14
- Objective: Runtime progressivo com 14 eventos SSE e cancelamento (`BI-11`), cards ricos com painel de evidências/Deep Scan/exportação sem dados restritos (`BI-12`) e painel Google Places Zero-Cost + OROS Pulse (`GP-07`).
- Target files: `backend/spector/runtime.py`, `backend/spector/{urls,views}.py`, `backend/config/{schema.py,defaults/default.yaml}`, `frontend/js/automations/plugins/spector.js`, `frontend/js/views/config.js`
- Evidence: `test_bi_runtime_streaming.py` (`3 passed`), regressão Fases I–III (`45 passed`), `node --check`, `node --test tests/frontend/*.mjs` (`3/3`), `git diff --check` limpo.

### SPECTOR-BI-08..10 — Fase III: Presença Digital, Oportunidades e Lead Scoring
- Status: completed
- Created: 2026-12-14
- Updated: 2026-12-14
- Objective: Auditoria digital Quick/Deep Scan (`BI-08`), motor de oportunidades com regras de segurança semântica (`BI-09`) e ranking reproduzível separando cobertura de score (`BI-10`).
- Target files: `backend/spector/digital/{quick_scan,deep_scan,lighthouse,accessibility,technology_detection,website_discovery}.py`, `backend/spector/business/{opportunity,scoring}.py`
- Evidence: `test_digital_presence.py` + `test_opportunities.py` + `test_lead_scoring.py` (`5 passed`) + regressão Fases I–II/Frontend v2 (`45 passed` total), `git diff --check` limpo.

### SPECTOR-BI-04..07 & GP-01..12 — Fase II: Descoberta, Enriquecimento, CNPJ e Google Places Zero-Cost
- Status: completed (`GP-07` UI programado na Fase IV)
- Created: 2026-12-14
- Updated: 2026-12-14
- Objective: Discovery multifonte paralelo (`BI-04`), Web Enrichment por regras (`BI-07`), CNPJ DuckDB/SQLite+BrasilAPI (`BI-06`), Google Places isolado (`BI-05`) e Zero-Cost Controller completo (`GP-01..12`).
- Acceptance criteria:
  - [x] Discovery paralelo com sinônimos PT-BR, isolamento de falhas, paginação e cancelamento (`BI-04`)
  - [x] Web Enrichment determinístico com Schema.org, validação de domínio, SSRF e bloqueio de CAPTCHA (`BI-07`)
  - [x] CNPJ local + BrasilAPI/MinhaReceita sem inferir faturamento/funcionários nem expor CPF (`BI-06`)
  - [x] 15 SKUs, FieldMask Intelligence, reserva atômica (10k concorrentes), `America/Los_Angeles`, reconciliação e fail-closed (`BI-05`, `GP-01..12`)
- Target files: `backend/spector/business/{discovery,enrichment_engine}.py`, `backend/spector/providers/{brasilapi,cnpj_local}.py`, `backend/spector/billing/google_places/*`, `backend/spector/providers/google_places/*`, `v026_spector_google_places_quota.py`
- Evidence: `test_discovery.py` + `test_web_enrichment.py` + `test_cnpj_intelligence.py` + `tests/spector/google_places/` (`24 passed`, incluindo 10.000 reqs concorrentes) + regressão Fase I/Frontend v2 (`55 passed` total), `git diff --check` limpo.

### SPECTOR-BI-01..03 — Fase I: Auditoria, Semântica de Evidências e Entity Resolution
- Status: completed
- Created: 2026-12-14
- Updated: 2026-12-14
- Objective: Mapear arquitetura SPECTOR/causa do falso positivo Letícia Rufino (`BI-01`), implementar contrato por atributo com 7 estados e migração `v025` (`BI-02`) e Entity Resolution Engine (`BI-03`).
- Acceptance criteria:
  - [x] Auditoria documentada e causa raiz da Letícia Rufino identificada (`notes/spector-bi-audit.md`)
  - [x] Contrato `FieldAttribute`/`FieldStatus` (7 estados), confiança determinística, conflitos e filtro de persistência por licença (`v025`)
  - [x] `EntityResolver` com normalização BR, separação de homônimos/filiais e fila de ambiguidade
  - [x] Regressão Letícia Rufino validada (descoberta em fonte independente + `UNAVAILABLE` sem falso positivo `OFERTAR SITE`)
- Target files: `backend/spector/business/{schemas,evidence,normalization,entity_resolution}.py`, `backend/spector/{models,repository,enrichment,views}.py`, `backend/infrastructure/persistence/migrations/v025_spector_business_evidence.py`
- Evidence: `test_evidence_model.py` + `test_entity_resolution.py` + `test_maps_enrichment_flow.py` (`28 passed`), `test_frontend_v2_official.py` (`3 passed`), `git diff --check` limpo.

### SPECTOR-MAPS-01 — Redesign Spector Maps/CNPJ + Filtros Geo + Oferta de Site
- Status: completed
- Created: 2026-12-14
- Updated: 2026-12-14
- Objective: Busca Maps gratuita + CNPJ/Receita, filtros Regional/Estadual/Federal, verificação ativa de site + boas avaliações ("Lista para Oferecer") e novo layout Automations.
- Acceptance criteria:
  - [x] Conectores gratuitos (`google_maps_places` OSM/Overpass + `google_maps_web`) + enriquecimento BrasilAPI/CNPJa/ReceitaWS (`v023`) e site/avaliações (`v024`)
  - [x] Filtros Regional/Estadual/Federal + Modo Oferta (`min_rating`, `website_filter`, `only_offer_eligible`, `offer_list`)
  - [x] Hub Automations com cards + drawer lateral inline + tela cheia top-bar (`Busca e Execução` | `Eventos` | `Indicadores`) e pitch WhatsApp
- Evidence: `tests/spector/test_maps_enrichment_flow.py` (9/9), `tests/integration/test_frontend_v2_official.py` (3/3), `tests/spector/test_research_f07.py` (9/9), `tests/spector/test_operational_api.py -k "whatsapp or manual_discovery"` (2/2), `node --check` aprovados.
- Next action: inspeção visual no navegador e validação em execução real com internet.

- `SPECTOR-VAL-01` (F07 real, [F07_LIVE_VALIDATION.md](../docs/spector/F07_LIVE_VALIDATION.md)), `OROS-ADAPT-01–06` ([OROS-ADAPT-20261211.md](archive/OROS-ADAPT-20261211.md)), `VOICE-F01–F10` ([VOICE-A-20261211.md](archive/VOICE-A-20261211.md)), `OROS-UI-DASH-LAYOUT`, `OROS-UI-V2-01` e 51 tarefas anteriores em [TASKS-202612.md](archive/TASKS-202612.md).
