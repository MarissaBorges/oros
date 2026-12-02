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
| 2.2 | `OROS-F22` | `2.2.1` | Baixar e testar candidatos Qwen (~3B–4B Q4_K_M) e Gemma pequeno (`llama.cpp` vs Ollama) | `tests/benchmarks/` | `E2-01`, `E2-02` |
| 2.2 | `OROS-F22` | `2.2.2` | Calibrar offload GPU/CPU, threads, `n_ctx`, temperatura por perfil e atualizar `ModelRouter` (`specialist` incluso) | `backend/core/model_router.py`, `backend/config/defaults/default.yaml` | `E2-02`, `E2-13` |
| 2.2 | `OROS-F22` | `2.2.3` | Integrar perfil `Main Assistant` ao Core Runtime e registrar latência/qualidade PT-BR | `backend/cognition/`, `tests/benchmarks/` | `E2-01`, `E2-02` |
| 2.3 | `OROS-F23` | `2.3.1` | Implementar contratos e validação rigorosa de saída estruturada e tool calls no provider | `backend/infrastructure/models/`, `backend/cognition/tool_use.py` | `E2-04` |
| 2.3 | `OROS-F23` | `2.3.2` | Conectar requisições de ferramenta do modelo ao `ExecutionGateway` sem execução direta | `backend/cognition/engine.py`, `backend/security/execution_gateway.py` | `E2-04`, `E2-14` |
| 2.4 | `OROS-F24` | `2.4.1` | Encapsular busca/extração web em `backend/tools/web/` com isolamento de entrada externa e integração ao `ResearchMode` | `backend/tools/web/`, `backend/knowledge/research_mode.py` | `E2-08` |
| 2.4 | `OROS-F24` | `2.4.2` | Implementar pasta `research_session/` (`objective.md`, `hypotheses.md`, `sources.md`, `findings.md`, `decisions.md`, `checkpoint.md`) | `backend/knowledge/research_mode.py`, `backend/knowledge/context_manager.py` | `E2-03`, `E2-08` |
| 2.4 | `OROS-F24` | `2.4.3` | Adicionar atualização de índices e detecção de informações desatualizadas no `VaultManager` | `backend/knowledge/vault_manager.py`, `tests/knowledge/` | `E2-07` |
| 2.5 | `OROS-F25` | `2.5.1` | Implementar perfil `TerminalSpecialist` e `CommandExecutor` controlado em `backend/tools/terminal/` | `backend/tools/terminal/`, `backend/shell.py` | `E2-05`, `E2-15` |
| 2.5 | `OROS-F25` | `2.5.2` | Integrar `ExecutionGateway`, políticas P0–P3, limites de saída, logs e cancelamento via `CancellationManager` | `backend/security/execution_gateway.py`, `tests/tools/` | `E2-05`, `E2-14` |
| 2.6 | `OROS-F26` | `2.6.1` | Inspecionar CLI `agy 1.5.17` e mapear flags/comandos suportados | `.session-manager/notes/` | `E2-06` |
| 2.6 | `OROS-F26` | `2.6.2` | Implementar `AntigravityAdapter` independente (`backend/tools/antigravity/`) com sessões, monitoramento e `Evidence` | `backend/tools/antigravity/`, `backend/coder.py`, `tests/tools/` | `E2-06`, `E2-14`, `E2-15` |
| 2.7 | `OROS-F27` | `2.7.1` | Modularizar `backend/speech/` (`asr/whisper/`, `asr/vad/`, `asr/correction/`, `pipeline/`) mantendo `backend/voice.py` compatível | `backend/speech/`, `backend/voice.py` | `E2-09`, `E2-10` |
| 2.7 | `OROS-F27` | `2.7.2` | Configurar vocabulário YAML, correção pós-transcrição sem alucinação e gate de revisão por confiança | `backend/speech/asr/correction/`, `backend/config/` | `E2-09` |
| 2.7 | `OROS-F27` | `2.7.3` | Criar harness de benchmark de voz (WER, termos técnicos, latência, correções incorretas: `base` vs `small`) | `tests/speech/`, `tests/benchmarks/` | `E2-09`, `E2-10` |
| 2.8 | `OROS-F28` | `2.8.1` | Implementar `InferenceManager` e `ModelLifecycle` (unload ocioso, semáforo de concorrência, coordenação LLM/Whisper) | `backend/infrastructure/models/`, `backend/runtime/background/resource_manager.py` | `E2-11`, `E2-13` |
| 2.8 | `OROS-F28` | `2.8.2` | Integrar confirmações imediatas determinísticas vs execução assíncrona com métricas separadas e recovery | `backend/runtime/conversation/`, `backend/runtime/background/` | `E2-11`, `E2-12`, `E2-16` |
| 2.9 | `OROS-F29` | `2.9.1` | Executar bateria completa E2E (`E2-01..E2-17`), registrar 12 métricas §13.1 e fechar 8 decisões §17 | `tests/`, `.session-manager/notes/etapa-2-wbs.md` | `E2-01..E2-17` |
| 2.9 | `OROS-F29` | `2.9.2` | Documentar limitações conhecidas, atualizar `PROJECT_CONTEXT.md` e aprovar `session_manager.py audit` | `PROJECT_CONTEXT.md`, `.session-manager/SESSION.md` | §13, §16 |

---

## 3. Matriz de Rastreabilidade dos 17 Critérios (§13)

| ID | Teste | Critério de Aprovação | Módulo Principal Planejado | Evidência de Teste Planejada | Status |
|---|---|---|---|---|---|
| `E2-01` | Inferência local | Modelo responde sem internet | `backend/infrastructure/models/` | `tests/unit/test_model_providers_e21.py`, `tests/benchmarks/compare_runtimes_e21.py`, [fase-2-1-benchmark.md](fase-2-1-benchmark.md) | `verified` |
| `E2-02` | Português | Comunicação natural e consistente | `backend/core/model_router.py`, `backend/cognition/` | `tests/benchmarks/test_local_models.py` | `planned` |
| `E2-03` | Contexto | Recupera informações relevantes | `backend/knowledge/context_manager.py`, `backend/cognition/` | `tests/knowledge/test_research_sessions_e2.py` | `planned` |
| `E2-04` | Tool calling | Solicita ferramentas com parâmetros válidos | `backend/cognition/tool_use.py`, `backend/infrastructure/models/` | `tests/inference/test_tool_calling_e2.py` | `planned` |
| `E2-05` | Terminal | Executa comandos autorizados | `backend/tools/terminal/`, `backend/security/execution_gateway.py` | `tests/tools/test_terminal_specialist_e2.py` | `planned` |
| `E2-06` | Antigravity | Integração funcional e verificável | `backend/tools/antigravity/` | `tests/tools/test_antigravity_adapter_e2.py` | `planned` |
| `E2-07` | Obsidian | Leitura e escrita funcionais | `backend/knowledge/vault_manager.py` | `tests/knowledge/test_vault_operations_e2.py` | `planned` |
| `E2-08` | Pesquisa | Recupera fontes e produz sínteses | `backend/tools/web/`, `backend/knowledge/research_mode.py` | `tests/knowledge/test_web_research_e2.py` | `planned` |
| `E2-09` | Whisper | Melhora mensurável em relação ao Base | `backend/speech/asr/` | `tests/speech/test_whisper_pipeline_e2.py` | `planned` |
| `E2-10` | VAD | Detecta corretamente segmentos de fala | `backend/speech/asr/vad/` | `tests/speech/test_vad_e2.py` | `planned` |
| `E2-11` | Concorrência | Conversa não bloqueada por tarefas | `backend/runtime/{conversation,background}/` | `tests/performance/test_concurrency_e2.py` | `planned` |
| `E2-12` | Recuperação | Estado das tarefas preservado | `backend/runtime/background/task_scheduler.py` | `tests/integration/test_runtime_execution.py` | `planned` |
| `E2-13` | Recursos | Sem esgotamento sistemático de RAM/VRAM | `backend/runtime/background/resource_manager.py`, `backend/infrastructure/models/` | `tests/performance/test_resource_budget_e2.py` | `planned` |
| `E2-14` | Segurança | Ferramentas respeitam permissões | `backend/security/execution_gateway.py` | `tests/tools/test_gateway_security_e2.py` | `planned` |
| `E2-15` | Honestidade | Não declara operações sem evidências | `backend/autonomy/proactivity/evidence_tracker.py`, `backend/observability/evidence/` | `tests/tools/test_evidence_honesty_e2.py` | `planned` |
| `E2-16` | Proatividade | Identifica descobertas relevantes | `backend/autonomy/proactivity/` | `tests/integration/test_autonomy_phase15.py` | `planned` |
| `E2-17` | Cloud-ready | Provedor pode ser substituído pelo contrato | `backend/infrastructure/models/provider.py` | `tests/unit/test_model_providers_e21.py` (`test_openai_stub_disabled_budget_cap_and_swappability_e2_17`, `test_provider_factory_switches_without_core_changes`) | `verified` |

---

## 4. Métricas Obrigatórias (§13.1)

> Regra de medição (§13.1): confirmação imediata (`ack_latency_ms`) e conclusão de inferência (`inference_ttft_ms` / `inference_total_ms`) devem ser registradas separadamente.

| # | Métrica Obrigatória | Escopo / Separação | Valor Observado | Status |
|---|---|---|---|---|
| 1 | Tempo até a primeira resposta | Separar confirmação determinística (`ack_latency_ms`) de TTFT do LLM (`inference_ttft_ms`) | — | `pending_benchmark` |
| 2 | Tokens por segundo | Geração local por modelo/runtime (`llama.cpp` vs Ollama) | Baseline F21 (`qwen2.5:3b` / `qwen3:4b-instruct`): Ollama `64.47` / `35.93 tok/s`; `llama.cpp` `-ngl 99` `57.30` / `44.73 tok/s`; `-ngl 24` `26.03 tok/s` | `baseline_recorded` |
| 3 | Tempo de carregamento | Cold start do modelo LLM e do Whisper | Baseline F21 LLM: Ollama `2371.88 ms` (`qwen2.5:3b`) / `2989.87 ms` (`qwen3:4b-instruct`); `llama-server` startup `1284 ms` / `1538 ms` (Whisper pendente `OROS-F27`) | `partial_baseline` |
| 4 | RAM máxima | Pico em MiB / % durante carga e concorrência | Baseline F21: `28.31%`–`30.11%` de 15 GiB sob carga isolada | `partial_baseline` |
| 5 | VRAM máxima | Pico em MiB na GTX 1650 (limite 4096 MiB) | Baseline F21: `2198 MiB` (`qwen2.5:3b`), `2662 MiB` (Ollama `qwen3:4b`), `3164 MiB` (`llama.cpp` `qwen3:4b -ngl 99`), `2220 MiB` (`-ngl 24`) | `partial_baseline` |
| 6 | Latência de tool calling | Tempo de inferência até emissão do Tool Request estruturado | Baseline F21 (`ptbr_tool_calling`): `1222.04 ms` / `2156.95 ms` (Ollama); `1376.41 ms` / `1788.49 ms` (`llama.cpp -ngl 99`) | `baseline_recorded` |
| 7 | Taxa de chamadas válidas | % de tool calls com schema e parâmetros válidos | Baseline F21: 100% nos 5 runs comparativos (`ptbr_tool_calling` + `ptbr_estruturado`) | `baseline_recorded` |
| 8 | Taxa de execução bem-sucedida | % de execuções autorizadas concluídas com `Evidence` válida | — | `pending_benchmark` |
| 9 | WER do Whisper | Word Error Rate + reconhecimento de termos-chave (`base` vs `small`) | — | `pending_benchmark` |
| 10 | Taxa de correção contextual incorreta | % de pós-correções que alteram indevidamente o sentido falado | — | `pending_benchmark` |
| 11 | Taxa de recuperação de tarefas | % de tarefas retomadas/recuperadas após interrupção | — | `pending_benchmark` |
| 12 | Consumo de recursos durante concorrência | RAM, VRAM e CPU sob conversa + tarefa background + Whisper | — | `pending_benchmark` |

---

## 5. Decisões Abertas até Benchmarks (§17)

| # | Decisão Técnica Aberta | Candidatos / Opções em Avaliação | Status | Decisão Final & Evidência |
|---|---|---|---|---|
| 1 | Modelo principal definitivo entre candidatos pequenos | Qwen (~3B–4B Q4_K_M) vs Gemma pequeno | `open` | Pendente benchmark real (`OROS-F22`) |
| 2 | Quantização ideal | `Q4_K_M` (ponto inicial) vs alternativas Q4/Q5 | `open` | Pendente benchmark real (`OROS-F22`) |
| 3 | Distribuição de camadas entre CPU e GPU | Offload parcial em 4 GB VRAM mantendo margem para Whisper | `open` | Pendente benchmark real (`OROS-F22`) |
| 4 | Configuração ideal do contexto | `2048` / `4096` / `8192` tokens vs latência e VRAM | `open` | Pendente benchmark real (`OROS-F22`) |
| 5 | Whisper Small versus modelos maiores quantizados | `faster-whisper` `small` (padrão atual) vs `medium` CPU/quantizado vs `whisper.cpp` | `open` | Pendente benchmark WER (`OROS-F27`) |
| 6 | Melhor estratégia de concorrência entre LLM e Whisper | Unload sob demanda vs LLM GPU parcial + Whisper CPU `int8` | `open` | Pendente teste concorrência (`OROS-F28`) |
| 7 | Runtime definitivo para execução do Antigravity | Subprocesso controlado / PTY / `live_terminal` via `AntigravityAdapter` | `open` | Pendente inspeção `agy 1.5.17` (`OROS-F26`) |
| 8 | Estratégia de armazenamento e recuperação do contexto | Checkpoints Markdown `research_session/` + SQLite + `KnowledgeRetriever` | `open` | Pendente validação (`OROS-F24`) |
