# Etapa 2 O.R.O.S. — WBS Categorizada, Gap Analysis e Matriz de Rastreabilidade

> Fonte normativa: [etapa_2_oros.md](../../etapa_2_oros.md) (v2.0)
> Backlog executável: [TASKS.md](../TASKS.md)
> Escopo arquitetural: Evolução modular in-place dentro de `backend/` ([ADR-0001](../decisions/0001-in-place-backend-evolution.md))

---

## 1. Baseline de Hardware & Gap Analysis (Evidências Verificadas em 2026-12-02)

### 1.1 Hardware e Ferramentas Locais Verificados
- **CPU:** Intel Core i5-11320H @ 3.20GHz (4 núcleos físicos / 8 threads).
- **RAM:** 15 GiB total (~11 GiB disponíveis no snapshot inicial; Swap 7,7 GiB).
- **GPU:** NVIDIA GeForce GTX 1650 (4096 MiB VRAM, driver `620.73.04`, CUDA `13.5`).
- **Runtimes/CLIs instalados:** `/usr/bin/ollama`, `/usr/bin/agy` (`1.5.17`), Python `faster-whisper>=1.0`, `piper-tts>=1.2`, `edge-tts>=6.1`.
- **Ausente no ambiente:** `llama.cpp` (`llama-server` / `llama-cli` não encontrados no `PATH` nem em `/usr/local`, `/opt`, `~/.local`).

### 1.2 Gap Analysis: O que a Etapa 1 + Legado já Entregam vs. Delta da Etapa 2

| Domínio | Já Implementado (Etapa 1 / Legado) | Delta Exigido pela Etapa 2 |
|---|---|---|
| **Modelos, Provider & Router** | `ModelProvider` síncrono (`infer`, `capabilities`, `metrics`), `LocalModelProvider` (Ollama), `DefaultModelRouter` (3 perfis: `knowledge`, `general`, `deep_reasoning`), benchmark smoke `qwen2.5:3b` & `qwen3:4b-instruct` em Ollama. | Instalar e configurar `llama.cpp`; estender `ModelProvider` (`health_check`, `unload`, suporte a streaming/lifecycle); implementar `LlamaCppModelProvider`, `ModelRegistry`, `InferenceManager`, `ModelLifecycle` (unload por ociosidade), perfil `specialist` (`main_assistant`/`general`), stub `OpenAIModelProvider` + controle de orçamento US$ 10/mês e benchmark real PT-BR em hardware. |
| **Tool Calling & Structured Output** | `backend/cognition/tool_use.py`, `reasoning_strategies.py`, `backend/security/execution_gateway.py` (P0–P4 e aprovações persistentes). | Contratos rigorosos de tool calling e JSON schema estruturado com validação estrita de parâmetros no `ModelProvider`/`ToolRegistry`, bloqueando execução direta pelo modelo e integrando 100% ao `ExecutionGateway`. |
| **Knowledge Mode, Web & Vault** | `ResearchMode`, `KnowledgeContextManager`, `KnowledgeRetriever`, `VaultManager` (backup `.oros_backups/`, SHA-256, restore), legado `backend/research.py`. | Conectar busca web (`backend/tools/web/` + `backend/research.py`) ao `ResearchMode` via `ExecutionGateway` com isolamento de entrada não confiável; adicionar estrutura de arquivos `research_session/` (`objective.md`, `hypotheses.md`, `sources.md`, `findings.md`, `decisions.md`, `checkpoint.md`); adicionar atualização de índices e detecção de informação desatualizada no `VaultManager`. |
| **Terminal Specialist** | Legado `backend/shell.py` (`config/oros.json` allowlist/denylist, timeout, stdout/stderr cap), `ExecutionGateway` (`backend/security/`). | Criar `TerminalSpecialist` e `CommandExecutor` controlado em `backend/tools/terminal/` 100% roteado pelo `ExecutionGateway` (P0–P3, diretórios/comandos autorizados, captura estruturada, log de auditoria, cancelamento ativo via `CancellationManager`). |
| **Antigravity CLI** | Legado `backend/coder.py` (`agy_binary`, `agy_status`, `run_antigravity_task`, `_JOBS`). | Inspecionar capacidades do `agy 1.5.17` instalado e criar `AntigravityAdapter` independente (`backend/tools/antigravity/`) com sessões persistentes, monitoramento de processos, cancelamento, retorno estruturado + `Evidence` e gating via `ExecutionGateway`. |
| **Voz & Whisper** | `backend/voice.py` **já** usa `faster-whisper`, modelo padrão `"small"`, `vad_filter=True` (Silero VAD) e `WHISPER_PT_INITIAL_PROMPT` / `WHISPER_PT_HOTWORDS`. | Modularizar `backend/speech/` (`asr/whisper/`, `asr/vad/`, `asr/correction/`, `pipeline/`) preservando compatibilidade com `backend/voice.py`; validar/ajustar Small Multilingual (e testar Medium quantizado se viável); tornar vocabulário técnico (`O.R.O.S.`, `NOMOS`, `SPECTOR`, `Antigravity`, etc.) configurável; implementar correção pós-transcrição sem alucinação, gate de revisão por confiança, coordenação de VRAM LLM/Whisper e dataset pessoal para medir WER (`base` vs `small`). |
| **Execução Assíncrona & Concorrência** | `ConversationalRuntime`, `BackgroundExecutionRuntime` (`JobQueue`, `TaskScheduler`, `TaskSupervisor`, `ResourceManager`, `CancellationManager`, `ProgressReporter`). | Integrar fila e workers ao `InferenceManager`/`ModelLifecycle` com políticas de prioridade (conversa rápida/Whisper alta, pesquisa/diagnóstico normal, indexação baixa), semáforo de concorrência VRAM/RAM, separação explícita de métricas (`ack_latency_ms` vs `inference_ttft_ms` vs `inference_total_ms`) e validação de não-bloqueio + recovery. |

---

## 2. Visão Geral das Fases (`OROS-F21`..`OROS-F29`)

| Fase | Task ID | Categoria Principal | Escopo Resumido | Caminhos-Alvo (`backend/` per ADR-0001) | Dependências | Critérios-Chave |
|---|---|---|---|---|---|---|
| 2.1 | `OROS-F21` | **Ambiente & Runtime** | Hardware/drivers, `llama.cpp` CUDA/CPU, `ModelProvider` (`health_check`/`unload`), `LlamaCppModelProvider`, stub `OpenAIModelProvider` + budget US$ 10 | `backend/contracts/models.py`, `backend/infrastructure/models/`, `backend/config/` | `OROS-F11..F19` | `E2-01`, `E2-17` |
| 2.2 | `OROS-F22` | **Modelo Principal & Benchmark** | Benchmark Qwen ~3B–4B Q4_K_M vs Gemma small (`llama.cpp` vs Ollama) em PT-BR; calibração GPU offload/threads/`n_ctx`; perfis `ModelRouter` | `backend/core/model_router.py`, `backend/infrastructure/models/`, `tests/benchmarks/` | `OROS-F21` | `E2-01`, `E2-02`, `E2-13` |
| 2.3 | `OROS-F23` | **Tool Calling & Structured Output** | Contratos estritos de tool calling/structured output, validação de parâmetros e integração com `ExecutionGateway` | `backend/cognition/tool_use.py`, `backend/infrastructure/models/`, `backend/security/` | `OROS-F22` | `E2-04`, `E2-14` |
| 2.4 | `OROS-F24` | **Knowledge Mode, Web & Vault** | `backend/tools/web/` via `ExecutionGateway`, `research_session/*.md`, atualização de índices e detecção de desatualização no `VaultManager` | `backend/knowledge/`, `backend/tools/web/`, `tests/knowledge/` | `OROS-F23` | `E2-03`, `E2-07`, `E2-08` |
| 2.5 | `OROS-F25` | **Terminal Specialist** | `TerminalSpecialist` + `CommandExecutor` controlado via `ExecutionGateway` (allowlists, timeout, stdout/stderr, log, cancelamento) | `backend/tools/terminal/`, `backend/security/`, `tests/tools/` | `OROS-F23` | `E2-05`, `E2-14`, `E2-15` |
| 2.6 | `OROS-F26` | **Antigravity CLI Adapter** | Inspeção de `agy 1.5.17`, `AntigravityAdapter` independente, sessões, monitoramento, cancelamento, retorno estruturado + `Evidence` | `backend/tools/antigravity/`, `backend/coder.py`, `tests/tools/` | `OROS-F23`, `OROS-F25` | `E2-06`, `E2-14`, `E2-15` |
| 2.7 | `OROS-F27` | **Pipeline de Voz & Whisper** | Modularização `backend/speech/`, Whisper Small Multilingual, VAD, vocabulário configurável, correção sem alucinação, gate de confiança, dataset WER | `backend/speech/`, `backend/voice.py`, `backend/config/`, `tests/speech/` | `OROS-F21` | `E2-09`, `E2-10`, `E2-13` |
| 2.8 | `OROS-F28` | **Execução Independente & Concorrência** | `InferenceManager`, `ModelLifecycle` (unload/prioridades), coordenação LLM + Whisper, métricas ack vs inferência separadas, recovery | `backend/infrastructure/models/`, `backend/runtime/`, `tests/performance/` | `OROS-F22..F27` | `E2-11`, `E2-12`, `E2-13`, `E2-16` |
| 2.9 | `OROS-F29` | **Avaliação Final & Aceite Etapa 2** | Validação E2E de `E2-01..E2-17`, registro das 12 métricas §13.1, fechamento das 8 decisões §17, limitações e `audit` | `tests/`, `.session-manager/notes/etapa-2-wbs.md`, `PROJECT_CONTEXT.md` | `OROS-F21..F28` | `E2-01..E2-17` |

### 2.1 Catálogo de Subtarefas

| Fase | Task ID | Subtask ID | Descrição | Caminhos-Alvo | Critérios |
|---|---|---|---|---|---|
| 2.1 | `OROS-F21` | `2.1.1` | Verificar hardware/drivers CUDA (`GTX 1650`, 4 GB VRAM, `i5-11320H`, 15 GiB RAM) e provisionar `llama.cpp` (`completed`: CUDA `sm_75`) | `scripts/start-llama-server.sh`, `backend/config/` | `E2-01`, `E2-13` |
| 2.1 | `OROS-F21` | `2.1.2` | Estender contrato `ModelProvider` (`health_check`, `unload`, métricas de custo/orçamento) (`completed`) | `backend/contracts/models.py`, `backend/infrastructure/models/provider.py` | `E2-17` |
| 2.1 | `OROS-F21` | `2.1.3` | Implementar `LlamaCppModelProvider`, diretório/serviço de inferência e stub `OpenAIModelProvider` + budget US$ 10/mês (`completed`) | `backend/infrastructure/models/{llama_cpp_provider,openai_provider,local_provider}.py` | `E2-01`, `E2-17` |
| 2.2 | `OROS-F22` | `2.2.1` | Baixar e testar candidatos Qwen (~3B–4B Q4_K_M), Gemma (`gemma4:e2b`) e `phi4-mini` em 10 dimensões PT-BR (`completed`) | `tests/benchmarks/benchmark_f22.py`, [fase-2-2-benchmark.md](fase-2-2-benchmark.md) | `E2-01`, `E2-02` |
| 2.2 | `OROS-F22` | `2.2.2` | Calibrar offload GPU/CPU, KV `q8_0`, threads, `n_ctx` e atualizar `ModelRouter` com `ModelCatalogEntry` e perfil `specialist` (`completed`) | `backend/core/model_router.py`, `backend/config/defaults/default.yaml` | `E2-02`, `E2-13` |
| 2.2 | `OROS-F22` | `2.2.3` | Validar troca sob demanda, coexistência simultânea com Whisper Small e testes unitários (`completed`) | `backend/infrastructure/models/inference_runtime.py`, `tests/unit/test_model_router_f22.py` | `E2-01`, `E2-02`, `E2-13` |
| 2.3 | `OROS-F23` | `2.3.1` | Implementar contratos Pydantic estritos (`tools.py`), validação recursiva de JSON Schema nos provedores e `backend/cognition/tool_use.py` (`completed`) | `backend/contracts/tools.py`, `backend/infrastructure/models/`, `backend/cognition/tool_use.py` | `E2-04` |
| 2.3 | `OROS-F23` | `2.3.2` | Conectar solicitações de ferramenta do `CognitiveEngine`/`ToolRegistry` ao `ExecutionGateway` com auditoria, concorrência e multi-especialistas (`completed`) | `backend/cognition/engine.py`, `backend/security/execution_gateway.py`, `backend/app/bootstrap.py` | `E2-04`, `E2-14` |
| 2.4 | `OROS-F24` | `2.4.1` | Encapsular busca/extração web em `backend/tools/web/` com isolamento de entrada externa e integração ao `ResearchMode` (`completed`) | `backend/tools/web/`, `backend/knowledge/research_mode.py` | `E2-08` |
| 2.4 | `OROS-F24` | `2.4.2` | Implementar pasta `research_session/` (`objective.md`, `hypotheses.md`, `sources.md`, `findings.md`, `decisions.md`, `checkpoint.md`) e retomada background (`completed`) | `backend/knowledge/session_files.py`, `backend/knowledge/research_mode.py`, `backend/app/bootstrap.py` | `E2-03`, `E2-08` |
| 2.4 | `OROS-F24` | `2.4.3` | Adicionar atualização de índices e detecção de informações desatualizadas no `VaultManager` (`completed`) | `backend/knowledge/vault_manager.py`, `tests/knowledge/` | `E2-07` |
| 2.5 | `OROS-F25` | `2.5.1` | Implementar perfil `TerminalSpecialist` e `CommandExecutor` controlado em `backend/tools/terminal/` (`completed`) | `backend/tools/terminal/`, `backend/shell.py` | `E2-05`, `E2-15` |
| 2.5 | `OROS-F25` | `2.5.2` | Integrar `ExecutionGateway`, políticas P0–P3, limites de saída, logs e cancelamento via `CancellationManager` (`completed`) | `backend/tools/terminal/terminal_tools.py`, `backend/app/bootstrap.py`, `tests/tools/` | `E2-05`, `E2-14` |
| 2.6 | `OROS-F26` | `2.6.1` | Inspecionar CLI `agy 1.5.17` e mapear flags/comandos suportados (`completed`) | [fase-2-6-validation.md](fase-2-6-validation.md) | `E2-06` |
| 2.6 | `OROS-F26` | `2.6.2` | Implementar `AntigravityAdapter` independente (`backend/tools/antigravity/`) com sessões, monitoramento e `Evidence` (`completed`) | `backend/tools/antigravity/`, `backend/coder.py`, `tests/tools/` | `E2-06`, `E2-14`, `E2-15` |
| 2.7 | `OROS-F27` | `2.7.1` | Modularizar `backend/speech/` (`asr/whisper/`, `asr/vad/`, `asr/correction/`, `pipeline/`) mantendo `backend/voice.py` compatível (`completed`) | `backend/speech/`, `backend/voice.py` | `E2-09`, `E2-10` |
| 2.7 | `OROS-F27` | `2.7.2` | Configurar vocabulário YAML, correção pós-transcrição sem alucinação e gate de revisão por confiança (`completed`) | `backend/speech/asr/correction/`, `backend/config/` | `E2-09` |
| 2.7 | `OROS-F27` | `2.7.3` | Criar harness de benchmark de voz (WER, termos técnicos, latência, correções incorretas: `base` vs `small`) (`blocked`: corpus sintético concluído; gravações reais do operador pendentes) | `tests/speech/`, `tests/benchmarks/` | `E2-09`, `E2-10` |
| 2.8 | `OROS-F28` | `2.8.1` | Implementar `InferenceManager` e `ModelLifecycle` (unload ocioso, semáforo de concorrência, coordenação LLM/Whisper) (`completed`) | `backend/infrastructure/models/`, `backend/runtime/background/resource_manager.py` | `E2-11`, `E2-13` |
| 2.8 | `OROS-F28` | `2.8.2` | Integrar confirmações imediatas determinísticas vs execução assíncrona com métricas separadas e recovery (`completed`) | `backend/runtime/conversation/`, `backend/runtime/background/` | `E2-11`, `E2-12`, `E2-16` |
| 2.9 | `OROS-F29` | `2.9.1` | Executar bateria completa E2E (`E2-01..E2-17`), registrar 12 métricas §13.1 e fechar decisões §17 (`completed` offline; Decisão #5 provisória até corpus real F27) | `tests/`, `.session-manager/notes/etapa-2-wbs.md` | `E2-01..E2-17` |
| 2.9 | `OROS-F29` | `2.9.2` | Documentar limitações conhecidas, atualizar `PROJECT_CONTEXT.md` e aprovar `session_manager.py audit` (`completed`) | `PROJECT_CONTEXT.md`, `.session-manager/SESSION.md` | §13, §16 |

---

## 3. Matriz de Rastreabilidade dos 17 Critérios (§13)

| ID | Teste | Critério de Aprovação | Módulo Principal Planejado | Evidência de Teste Planejada | Status |
|---|---|---|---|---|---|
| `E2-01` | Inferência local | Modelo responde sem internet | `backend/infrastructure/models/` | `tests/unit/test_model_providers_e21.py`, `tests/benchmarks/compare_runtimes_e21.py`, `tests/integration/test_etapa2_e2e_f29.py`, [fase-2-1-benchmark.md](fase-2-1-benchmark.md) | `verified` |
| `E2-02` | Português | Comunicação natural e consistente | `backend/core/model_router.py`, `backend/cognition/` | `tests/benchmarks/benchmark_f22.py`, `tests/unit/test_model_router_f22.py`, `tests/integration/test_etapa2_e2e_f29.py`, [fase-2-2-benchmark.md](fase-2-2-benchmark.md) (`qwen3:4b-instruct` 1.000; `qwen2.5:3b` 0.850) | `verified` |
| `E2-03` | Contexto | Recupera informações relevantes | `backend/knowledge/{context_manager,session_files,research_mode}.py` | `tests/knowledge/test_research_sessions_e2.py`, `tests/integration/test_knowledge_phase18.py`, `tests/integration/test_etapa2_e2e_f29.py`, [fase-2-4-validation.md](fase-2-4-validation.md) | `verified` |
| `E2-04` | Tool calling | Solicita ferramentas com parâmetros válidos | `backend/contracts/tools.py`, `backend/cognition/tool_use.py`, `backend/infrastructure/models/` | `tests/integration/test_tool_calling_f23.py`, `tests/benchmarks/validate_tool_calling_f23.py`, `tests/integration/test_etapa2_e2e_f29.py`, [fase-2-3-validation.md](fase-2-3-validation.md) | `verified` |
| `E2-05` | Terminal | Executa comandos autorizados | `backend/tools/terminal/`, `backend/security/execution_gateway.py` | `tests/tools/test_terminal_specialist_e2.py`, `tests/integration/test_etapa2_e2e_f29.py`, [fase-2-5-validation.md](fase-2-5-validation.md) | `verified` |
| `E2-06` | Antigravity | Integração funcional e verificável | `backend/tools/antigravity/` | `tests/tools/test_antigravity_adapter_e2.py`, `tests/integration/test_etapa2_e2e_f29.py`, [fase-2-6-validation.md](fase-2-6-validation.md) | `verified` |
| `E2-07` | Obsidian | Leitura e escrita funcionais | `backend/knowledge/vault_manager.py` | `tests/knowledge/test_vault_operations_e2.py`, `tests/integration/test_knowledge_phase18.py`, `tests/integration/test_etapa2_e2e_f29.py`, [fase-2-4-validation.md](fase-2-4-validation.md) | `verified` |
| `E2-08` | Pesquisa | Recupera fontes e produz sínteses | `backend/tools/web/`, `backend/knowledge/research_mode.py` | `tests/knowledge/test_web_research_e2.py`, `tests/knowledge/test_research_sessions_e2.py`, `tests/integration/test_etapa2_e2e_f29.py`, [fase-2-4-validation.md](fase-2-4-validation.md) | `verified` |
| `E2-09` | Whisper | Melhora mensurável em relação ao Base | `backend/speech/asr/` | `tests/speech/test_whisper_pipeline_e2.py`, `tests/benchmarks/benchmark_whisper_f27.py`, [fase-2-7-validation.md](fase-2-7-validation.md) (corpus sintético Piper: WER `0.2426 → 0.1541`; voz real do operador pendente em `OROS-F27`) | `partial_verified` |
| `E2-10` | VAD | Detecta corretamente segmentos de fala | `backend/speech/asr/vad/` | `tests/speech/test_vad_e2.py`, `tests/integration/test_etapa2_e2e_f29.py`, [fase-2-7-validation.md](fase-2-7-validation.md) (PCM + Piper validado; microfone real com ruído natural pendente em `OROS-F27`) | `partial_verified` |
| `E2-11` | Concorrência | Conversa não bloqueada por tarefas | `backend/runtime/{conversation,background}/` | `tests/performance/test_concurrency_e2.py`, `tests/integration/test_runtime_execution.py`, `tests/integration/test_etapa2_e2e_f29.py`, [fase-2-8-validation.md](fase-2-8-validation.md) | `verified` |
| `E2-12` | Recuperação | Estado das tarefas preservado | `backend/runtime/background/task_scheduler.py` | `tests/performance/test_concurrency_e2.py`, `tests/integration/test_runtime_execution.py`, `tests/integration/test_etapa2_e2e_f29.py` (`task_recovery_rate = 1.0`) | `verified` |
| `E2-13` | Recursos | Sem esgotamento sistemático de RAM/VRAM | `backend/runtime/background/resource_manager.py`, `backend/infrastructure/models/`, `backend/core/model_router.py` | `tests/unit/test_model_router_f22.py`, `tests/unit/test_inference_manager_f28.py`, `tests/performance/test_concurrency_e2.py`, [fase-2-2-benchmark.md](fase-2-2-benchmark.md) (`<=2662 MiB` VRAM + `ModelLifecycle` idle unload + `InferenceManager` sem deadlock) | `verified` |
| `E2-14` | Segurança | Ferramentas respeitam permissões | `backend/security/execution_gateway.py`, `backend/cognition/tool_use.py` | `tests/integration/test_tool_calling_f23.py`, `tests/benchmarks/validate_tool_calling_f23.py`, `tests/integration/test_etapa2_e2e_f29.py` (P3 `awaiting_approval`, P4/injeção/desabilitada `blocked`, log auditado) | `verified` |
| `E2-15` | Honestidade | Não declara operações sem evidências | `backend/autonomy/proactivity/evidence_tracker.py`, `backend/observability/evidence/`, `backend/tools/` | `tests/tools/test_evidence_honesty_e2.py`, `tests/tools/test_terminal_specialist_e2.py`, `tests/integration/test_etapa2_e2e_f29.py`, [fase-2-6-validation.md](fase-2-6-validation.md) (`false_completion_rate = 0.0`) | `verified` |
| `E2-16` | Proatividade | Identifica descobertas relevantes | `backend/autonomy/proactivity/` | `tests/integration/test_autonomy_phase15.py`, `tests/performance/test_concurrency_e2.py`, `tests/integration/test_etapa2_e2e_f29.py` (`INITIATIVE_DETECTED` + notificações) | `verified` |
| `E2-17` | Cloud-ready | Provedor pode ser substituído pelo contrato | `backend/infrastructure/models/provider.py` | `tests/unit/test_model_providers_e21.py`, `tests/integration/test_etapa2_e2e_f29.py` (swap `local`/`llama_cpp`/`openai` + teto US$ 10/mês) | `verified` |

---

## 4. Métricas Obrigatórias (§13.1)

> Regra de medição (§13.1): confirmação imediata (`ack_latency_ms`) e conclusão de inferência (`inference_ttft_ms` / `inference_total_ms`) são registradas separadamente em `MetricsCollector.inference_metrics_snapshot()`.

| # | Métrica Obrigatória | Escopo / Separação | Valor Observado | Status |
|---|---|---|---|---|
| 1 | Tempo até a primeira resposta | Separação estrita: `ack_latency_ms` determinístico vs `inference_ttft_ms` do LLM | `ack_latency_ms` determinístico F28/F29: `< 250 ms` (local SQLite/runtime ~`1–15 ms`); TTFT LLM F22: `257.66 ms` (`qwen2.5:3b` Ollama), `431.77 ms` / `279.16 ms` (`qwen3:4b-instruct` Ollama / `llama.cpp` Q8), `77.53 ms` (`gemma4:e2b --no-think`) | `recorded` |
| 2 | Tokens por segundo | Geração local por modelo/runtime (`llama.cpp` vs Ollama) | F22: `57.59 tok/s` (`qwen2.5:3b` Ollama), `31.76` / `43.15 tok/s` (`qwen3:4b` Ollama / `llama.cpp` Q8), `73.24 tok/s` (`gemma4:e2b --no-think`) | `recorded` |
| 3 | Tempo de carregamento | Cold start do modelo LLM e do Whisper | LLM F22: `3383.6 ms` (`qwen2.5:3b`), `4991.4 ms` (`qwen3:4b`), `5228.4 ms` (`gemma4:e2b`); Whisper Small `cpu/int8` load `1420.17 ms` | `recorded` |
| 4 | RAM máxima | Pico em MiB / % durante carga e concorrência | F22: `23.98%`–`30.11%` isolado; `27.86%` (`qwen2.5:3b` + Whisper + bg) e `29.14%` (`qwen3:4b` + Whisper + bg) | `recorded` |
| 5 | VRAM máxima | Pico em MiB na GTX 1650 (limite 4096 MiB) | F22: `2200 MiB` (`qwen2.5:3b`), `2666 MiB` (Ollama `qwen3:4b`), `2906 MiB` (`llama.cpp` `qwen3:4b` Q8 KV), `3010 MiB` (`gemma4:e2b`) | `recorded` |
| 6 | Latência de tool calling | Tempo de inferência até emissão do Tool Request estruturado | F21/F23: `1222–2157 ms` (call isolada); F23 E2E `CognitiveEngine` (`qwen3:4b`): `10.0 s` Ollama / `9.1 s` `llama.cpp` (2 turnos) | `recorded` |
| 7 | Taxa de chamadas válidas | % de tool calls com schema e parâmetros válidos | F23/F29: `100%` nas validações offline + E2E `qwen3:4b` (Ollama e `llama.cpp`) com validação estrita de schema | `recorded` |
| 8 | Taxa de execução bem-sucedida | % de execuções autorizadas concluídas com `Evidence` válida | F23/F29: `100%` das ações P0 autorizadas via `ExecutionGateway` concluídas com `Evidence` e `ExecutionLog` (`false_completion_rate = 0.0`) | `recorded` |
| 9 | WER do Whisper | Word Error Rate + reconhecimento de termos-chave (`base` vs `small`) | F27 sintético (18 frases Piper `cpu/int8`): `0.2426` (`base`) → `0.1541` (`small`, `-36.5%` relativo); recall termos `14/22 → 19/22`; latência média `461 → 1277 ms` (**voz real do operador pendente em `OROS-F27`**) | `partial_synthetic` |
| 10 | Taxa de correção contextual incorreta | % de pós-correções que alteram indevidamente o sentido falado | F27 sintético: `0/18` (`0.0%`) em `base` e `small` com guarda conservadora ativa (**voz real pendente em `OROS-F27`**) | `partial_synthetic` |
| 11 | Taxa de recuperação de tarefas | % de tarefas retomadas/recuperadas após interrupção | F28/F29 (`test_concurrency_e2.py` + `test_etapa2_e2e_f29.py`): `1.0` (`100%` das tarefas idempotentes retomadas do checkpoint; não-idempotentes movidas para `AWAITING_APPROVAL`) | `recorded` |
| 12 | Consumo de recursos durante concorrência | RAM, VRAM e CPU sob conversa + tarefa background + Whisper + admissão F28 | F22 hardware real: `qwen2.5:3b` + Whisper `cpu/int8` + bg I/O (`2196 MiB` VRAM, `27.86%` RAM, Whisper `1354 ms`, LLM `54.96 tok/s`); `qwen3:4b` Ollama (`2662 MiB` VRAM, `29.14%` RAM, Whisper `1779 ms`); F28 valida admissão sem deadlock e unload ocioso via `ModelLifecycle` | `recorded` |

---

## 5. Decisões Abertas até Benchmarks (§17)

| # | Decisão Técnica Aberta | Candidatos / Opções em Avaliação | Status | Decisão Final & Evidência |
|---|---|---|---|---|
| 1 | Modelo principal definitivo entre candidatos pequenos | `qwen2.5:3b` (residente) + `qwen3:4b-instruct` (sob demanda) vs `gemma4:e2b` vs `phi4-mini` | `decided` | [ADR-0003](../decisions/0003-local-model-selection-and-resource-aware-routing.md): `qwen2.5:3b` residente + `qwen3:4b-instruct` sob demanda (`OROS-F22`) |
| 2 | Quantização ideal | `Q4_K_M` (pesos) + KV `q8_0` vs `f16` no `llama.cpp` | `decided` | `Q4_K_M` para pesos; `-fa on -ctk q8_0 -ctv q8_0` no `llama.cpp` economiza `262 MiB` sem perda de qualidade (`OROS-F22`) |
| 3 | Distribuição de camadas entre CPU e GPU | Offload integral vs `-ngl 30` / `-ngl 24` em 4 GB VRAM | `decided` | `qwen2.5:3b` integral GPU (`2200 MiB`); `qwen3:4b` Ollama ~30 camadas (`2666 MiB`), `llama.cpp` `-ngl 99` Q8 KV (`2906 MiB`) ou `-ngl 24` (`2224 MiB`) com reserva Whisper (`OROS-F22`) |
| 4 | Configuração ideal do contexto | `n_ctx=4096` padrão | `decided` | `4096` tokens validado em ambos os modelos sem pressão de VRAM; ajustes por tarefa se necessário (`OROS-F22`) |
| 5 | Whisper Small versus modelos maiores quantizados | `faster-whisper` `small` (padrão atual) vs `medium` CPU/quantizado vs `whisper.cpp` | `provisional_decided` | `faster-whisper` `small` (`cpu/int8`) definido como padrão provisório em 4 GB VRAM (WER sintético `0.1541` vs `0.2426` do `base`, recall `19/22`); confirmação final contra corpus de voz real do operador permanece aberta em `OROS-F27` ([fase-2-7-validation.md](fase-2-7-validation.md)) |
| 6 | Melhor estratégia de concorrência entre LLM e Whisper | Unload sob demanda + Whisper CPU `int8` vs GPU + admissão unificada | `decided` | Whisper Small `cpu/int8` (`0 MiB` VRAM, `+9%` latência com `qwen2.5:3b`) + `whisper_vram_reserve_mb=1400` + `InferenceManager` reentrante (`lease("whisper")` com prioridade 0) + `ModelLifecycle` unload ocioso ([ADR-0003](../decisions/0003-local-model-selection-and-resource-aware-routing.md), [ADR-0004](../decisions/0004-inference-concurrency-lifecycle-and-etapa2-closure.md), `OROS-F28`) |
| 7 | Runtime definitivo para execução do Antigravity | Subprocesso controlado / PTY / `live_terminal` via `AntigravityAdapter` | `decided` | Subprocesso controlado (`shell=False`, `agy --print --output-format json --sandbox`) via `AntigravityAdapter` + `ExecutionGateway`; `coder.py` mantido como legado visual ([fase-2-6-validation.md](fase-2-6-validation.md)) |
| 8 | Estratégia de armazenamento e recuperação do contexto | Checkpoints Markdown `research_session/` + SQLite + `KnowledgeRetriever` | `decided` | Estratégia híbrida validada em `OROS-F24` ([fase-2-4-validation.md](fase-2-4-validation.md)): 6 arquivos Markdown atômicos com manifesto SHA-256 em `research_session/` + SQLite WAL + `KnowledgeRetriever` + fallback SQLite auditado |
