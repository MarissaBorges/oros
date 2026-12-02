# Tasks

<!-- Session Manager task records. Markdown is authoritative. -->

## Active

_Nenhuma tarefa ativa no momento; Etapa 1 (`OROS-F11`..`OROS-F19`) concluída localmente._

## Backlog

_Backlog da Etapa 1 vazio; aguardando direcionamento do usuário para a Etapa 2._

## Completed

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
