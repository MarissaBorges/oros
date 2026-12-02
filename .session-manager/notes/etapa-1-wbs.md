# Etapa 1 O.R.O.S. — WBS Categorizada e Matriz de Rastreabilidade

> Fonte normativa: [etapa_1_oros.md](../../etapa_1_oros.md) (v2.0)
> Backlog executável: [TASKS.md](../TASKS.md)
> Escopo arquitetural: Evolução modular in-place dentro de `backend/` ([ADR-0001](../decisions/0001-in-place-backend-evolution.md))

---

## 1. Visão Geral das Categorias e Fases

| Fase | Task ID | Categoria Principal | Escopo Resumido | Testes-Chave | Dependências |
|---|---|---|---|---|---|
| 1.1 | `OROS-F11` | **Foundation** | Contratos Pydantic, Config YAML/JSON/DB/Env, SQLite + Migrations + Repositórios, EventBus, Core, Logging, Bootstrap | `FND-01..06` | — |
| 1.2 | `OROS-F12` | **Runtime** | Conversational vs Background Runtime, Job Queue, Scheduler, Supervisor, Progress Reporter, Resource & Cancellation Manager | `AUT-01..04`, `AUT-07..09` | `OROS-F11` |
| 1.3 | `OROS-F13` | **Local Models** | `ModelProvider`, `LocalModelProvider`, `InferenceRuntime`, `ModelRouter` (3 perfis), Benchmarks locais | §4 + `FND-02` | `OROS-F11`, `OROS-F12` |
| 1.4 | `OROS-F14` | **Cognitive Core** | Prompt Registry, Context Engineering, Task Decomposer, Reasoning Strategies (ReAct/Chain/Eval), Prompt Injection defense | `COG-01..07` | `OROS-F11`, `OROS-F13` |
| 1.5 | `OROS-F15` | **Autonomy & Proactivity** | Discovery Analyzer, Initiative Engine, Evidence Tracker, Execution Gateway & Permission Manager (P0–P4) | `AUT-05`, `AUT-06`, `AUT-10` | `OROS-F12`, `OROS-F14` |
| 1.6 | `OROS-F16` | **Personality & Focus** | Personality Engine (Identity, Affect, Humor, Adaptation) + Focus Guardian (Objectives, Priorities, Deviation Detector) | `PER-01..05`, `FOC-01..07` | `OROS-F11`, `OROS-F14` |
| 1.7 | `OROS-F17` | **Self-Evolution** | Feedback Interpreter, Behavior Analyzer, Component Mapper, Change Planner, Patch Generator, Test Runner, Version & Rollback | `EVO-01..08` | `OROS-F14`, `OROS-F15`, `OROS-F16` |
| 1.8 | `OROS-F18` | **Knowledge Foundation** | Knowledge Mode, Selective Context & Checkpoints, Retrieval inicial, Vault Manager verificável com backup | `KNOW-01..05` | `OROS-F13`, `OROS-F14`, `OROS-F15` |
| 1.9 | `OROS-F19` | **Validação Integrada** | Tracing/Metrics/Evidence observability + Suíte E2E (unit/integ/behav/reg/bench/conc/rec/sec) + Aceite §21 | Todos os 48 IDs | `OROS-F11..F18` |

---

## 2. Catálogo Completo de Tarefas e Subtarefas

| Fase | Categoria | Task ID | Subtask ID | Descrição | Caminhos-Alvo (`backend/` e `tests/`) | Dependências | Critérios de Aceite |
|---|---|---|---|---|---|---|---|
| 1.1 | Dependências | `OROS-F11` | `1.1.1` | Declarar `pydantic>=2.7` e `pyyaml>=6.0` em `pyproject.toml` e sincronizar `.venv` | `pyproject.toml`, `uv.lock` | — | Imports válidos |
| 1.1 | Contratos | `OROS-F11` | `1.1.2` | Implementar 10 contratos tipados Pydantic v2 e invariantes (11 `TaskState`, evidência obrigatória em `completed`, P0–P4) | `backend/contracts/*.py` | `1.1.1` | `FND-04` |
| 1.1 | Configuração | `OROS-F11` | `1.1.3` | Implementar `OrosConfig`, `default.yaml`, ponte `config/oros.json` e `ConfigManager` com camadas + reload atômico | `backend/config/**` | `1.1.2` | `FND-02` |
| 1.1 | Observabilidade | `OROS-F11` | `1.1.4` | Implementar `StructuredLogger` JSONL thread-safe com correlação e redação de segredos | `backend/observability/logging/*.py` | `1.1.1` | `FND-06` |
| 1.1 | Persistência | `OROS-F11` | `1.1.5` | Implementar `SQLiteDatabase` (WAL), `MigrationRunner` (`v001`) e 9 repositórios tipados + protocolos | `backend/infrastructure/persistence/**` | `1.1.2` | `FND-03` |
| 1.1 | Application Core | `OROS-F11` | `1.1.6` | Implementar `EventBus` (idempotente/persistente), `PolicyManager`, `ModelRouter`, `PlanningEngine`, `ApplicationContext`, `CoreOrchestrator` | `backend/core/*.py` | `1.1.2..1.1.5` | `FND-05` |
| 1.1 | Bootstrap & API | `OROS-F11` | `1.1.7` | Implementar `OrosApplication` (`lifecycle.py`), `bootstrap.py` e rota Django `/api/foundation/health` | `backend/app/*.py`, `backend/views.py`, `backend/urls.py` | `1.1.6` | `FND-01` |
| 1.1 | Testes Foundation | `OROS-F11` | `1.1.8` | Executar testes unitários, integração, persistência pós-reinício e verificação AST de desacoplamento | `tests/unit/test_fnd_*.py`, `tests/integration/test_fnd_foundation.py` | `1.1.7` | `FND-01..06` |
| 1.2 | Runtime Conversacional | `OROS-F12` | `1.2.1` | Implementar `ConversationManager` e `ResponseHandler` com confirmação inicial não-bloqueante | `backend/runtime/conversation/*.py` | `OROS-F11` | `AUT-01`, `AUT-02` |
| 1.2 | Fila & Escalonador | `OROS-F12` | `1.2.2` | Implementar `JobQueue`, `TaskScheduler` e `BackgroundWorker` sem duplicidade | `backend/runtime/background/{job_queue,task_scheduler,background_worker}.py` | `1.2.1` | `AUT-03` |
| 1.2 | Recursos | `OROS-F12` | `1.2.3` | Implementar `ResourceManager` (CPU, RAM, VRAM, GPU, disco, conflitos de inferência) | `backend/runtime/background/resource_manager.py` | `1.2.2` | `AUT-09` |
| 1.2 | Supervisão & Progresso | `OROS-F12` | `1.2.4` | Implementar `TaskSupervisor` e `ProgressReporter` adaptativo sem spam | `backend/runtime/background/{task_supervisor,progress_reporter}.py` | `1.2.2` | `AUT-02`, `AUT-07` |
| 1.2 | Cancelamento & Recovery | `OROS-F12` | `1.2.5` | Implementar `CancellationManager` e retomada idempotente pós-reinicialização | `backend/runtime/background/cancellation_manager.py` | `1.2.2` | `AUT-04`, `AUT-08` |
| 1.2 | Testes Runtime | `OROS-F12` | `1.2.6` | Validar concorrência, cancelamento limpo, falhas e recuperação após reinício | `tests/integration/test_runtime_*.py` | `1.2.1..1.2.5` | `AUT-01..04`, `AUT-07..09` |
| 1.3 | Provider Interface | `OROS-F13` | `1.3.1` | Definir interface `ModelProvider` agnóstica de provedor (capacidades, métricas, erros) | `backend/infrastructure/models/provider.py` | `OROS-F11` | §4.2 |
| 1.3 | Local Provider | `OROS-F13` | `1.3.2` | Implementar `LocalModelProvider` e `InferenceRuntime` sobre Ollama/OpenJarvis | `backend/infrastructure/models/{local_provider,inference_runtime}.py` | `1.3.1` | §4.1, §4.3 |
| 1.3 | Roteamento Adaptativo | `OROS-F13` | `1.3.3` | Implementar roteamento entre `Knowledge`, `General`, `Deep Reasoning` preservando contexto | `backend/core/model_router.py` | `1.3.2` | §4.4 |
| 1.3 | Benchmarks Locais | `OROS-F13` | `1.3.4` | Medir raciocínio, tool use, structured output, latência, RAM e VRAM | `tests/benchmarks/test_local_models.py` | `1.3.2`, `1.3.3` | §4.3 |
| 1.4 | Prompts & Registry | `OROS-F14` | `1.4.1` | Estruturar `backend/prompts/` e implementar `prompt_registry.py` com versionamento e rollback | `backend/prompts/**`, `backend/cognition/prompt_registry.py` | `OROS-F11` | §6.4, §6.5 |
| 1.4 | Context Engineering | `OROS-F14` | `1.4.2` | Implementar `context_engine.py` com seleção por relevância entre fontes | `backend/cognition/context_engine.py` | `1.4.1` | `COG-05` |
| 1.4 | Decomposição & Estratégias | `OROS-F14` | `1.4.3` | Implementar `task_decomposer.py` e `reasoning_strategies.py` (Chain, ReAct, Parallel, Eval-Opt) | `backend/cognition/{task_decomposer,reasoning_strategies}.py` | `OROS-F13`, `1.4.2` | `COG-01`, `COG-03` |
| 1.4 | Tool Use & Avaliação | `OROS-F14` | `1.4.4` | Implementar `evaluator.py` (Self-Evaluation, Reflection) e loop de Tool Use controlado | `backend/cognition/evaluator.py` | `1.4.3` | `COG-02`, `COG-04` |
| 1.4 | Segurança de Contexto | `OROS-F14` | `1.4.5` | Implementar proteção contra prompt injection tratando conteúdo externo como dado não confiável | `backend/security/input_validation.py` | `1.4.2` | `COG-06` |
| 1.4 | Testes Cognitivos | `OROS-F14` | `1.4.6` | Validar suíte cognitiva e testes de regressão | `tests/behavioral/test_cog_*.py`, `tests/regression/` | `1.4.1..1.4.5` | `COG-01..07` |
| 1.5 | Proatividade | `OROS-F15` | `1.5.1` | Implementar `DiscoveryAnalyzer` e `InitiativeEngine` preservando o objetivo original | `backend/autonomy/proactivity/{discovery_analyzer,initiative_engine}.py` | `OROS-F12`, `OROS-F14` | `AUT-05` |
| 1.5 | Honestidade Operacional | `OROS-F15` | `1.5.2` | Implementar `EvidenceTracker` validando execução real e impedindo alegação sem evidência | `backend/autonomy/proactivity/evidence_tracker.py` | `OROS-F11`, `1.5.1` | `AUT-06` |
| 1.5 | Execution Gateway | `OROS-F15` | `1.5.3` | Implementar `ExecutionGateway`, `PermissionManager` (P0–P4) e autonomia por domínio | `backend/security/{execution_gateway,permission_manager}.py`, `backend/autonomy/permissions/*.py` | `OROS-F11` | `AUT-10` |
| 1.5 | Testes Autonomia/Gate | `OROS-F15` | `1.5.4` | Validar descobertas, honestidade e bloqueio de ações não autorizadas | `tests/integration/test_autonomy_*.py` | `1.5.1..1.5.3` | `AUT-05`, `AUT-06`, `AUT-10` |
| 1.6 | Personality Engine | `OROS-F16` | `1.6.1` | Implementar identidade, expressão afetiva, humor/sarcasmo contextual, comunicação e adaptação | `backend/personality/*.py` | `OROS-F11`, `OROS-F14` | `PER-01..05` |
| 1.6 | Focus Guardian | `OROS-F16` | `1.6.2` | Implementar `objective_manager`, `milestone_manager`, `focus_guardian`, `deviation_detector`, `priority_manager`, `user_profile` | `backend/focus/**` | `OROS-F11`, `OROS-F14` | `FOC-01..07` |
| 1.6 | Testes Pers./Foco | `OROS-F16` | `1.6.3` | Validar consistência comportamental, humor contextual, desvios e persistência de objetivos | `tests/behavioral/test_personality_*.py`, `tests/integration/test_focus_*.py` | `1.6.1`, `1.6.2` | `PER-01..05`, `FOC-01..07` |
| 1.7 | Interpretação Evolução | `OROS-F17` | `1.7.1` | Implementar interpretação/classificação de feedback, análise de comportamento e mapeamento | `backend/evolution/{feedback_interpreter,behavior_analyzer,component_mapper,change_planner}.py` | `OROS-F14`, `OROS-F16` | `EVO-01`, `EVO-02` |
| 1.7 | Patch, Validação & Rollback | `OROS-F17` | `1.7.2` | Implementar gerador de patch, test runner, versionamento, rollback e aprovação para Core/segurança | `backend/evolution/{patch_generator,test_runner,version_manager,rollback_manager}.py` | `1.7.1`, `OROS-F15` | `EVO-03..08` |
| 1.7 | Testes Self-Evolution | `OROS-F17` | `1.7.3` | Validar fluxo completo de evolução, rejeição em falha, rollback e bloqueio de segurança | `tests/integration/test_evolution_*.py` | `1.7.2` | `EVO-01..08` |
| 1.8 | Knowledge & Economia | `OROS-F18` | `1.8.1` | Implementar `research_mode.py`, `context_manager.py` e retrieval com checkpoints/resumos | `backend/knowledge/{research_mode,context_manager}.py`, `backend/knowledge/retrieval/` | `OROS-F13`, `OROS-F14` | `KNOW-01`, `KNOW-03`, `KNOW-05` |
| 1.8 | Vault Verificável | `OROS-F18` | `1.8.2` | Implementar `vault_manager.py` com histórico/backup e rastreabilidade sobre `backend/vault.py` | `backend/knowledge/vault_manager.py` | `OROS-F15`, `1.8.1` | `KNOW-02`, `KNOW-04` |
| 1.8 | Testes Knowledge Mode | `OROS-F18` | `1.8.3` | Validar pesquisa longa, checkpoints, edição verificável no vault e economia de tokens | `tests/integration/test_knowledge_*.py` | `1.8.2` | `KNOW-01..05` |
| 1.9 | Observabilidade Completa | `OROS-F19` | `1.9.1` | Implementar `tracing/`, `metrics/` e `evidence/` para todas as métricas baseline (§14.3) | `backend/observability/{tracing,metrics,evidence}/` | `OROS-F11..F18` | §14.1–14.3 |
| 1.9 | Suíte E2E & Não-Funcional | `OROS-F19` | `1.9.2` | Executar unitários, integração, comportamentais, regressão, concorrência, recovery, segurança e benchmarks offline | `tests/**` | `1.9.1` | 48 critérios §17 |
| 1.9 | Matriz & Auditoria | `OROS-F19` | `1.9.3` | Fechar Matriz de Rastreabilidade e verificar `session_manager.py audit` sem pendências | `.session-manager/notes/etapa-1-wbs.md` | `1.9.2` | §18 |
| 1.9 | Critérios de Conclusão | `OROS-F19` | `1.9.4` | Verificar os 18 itens da Definição de Conclusão (§21) e documentar limitações conhecidas | `PROJECT_CONTEXT.md`, `.session-manager/SESSION.md` | `1.9.3` | §21 |

---

## 3. Matriz de Rastreabilidade Viva (§18)

| Requisito | Módulo Principal | Testes | Status | Evidência |
|---|---|---|---|---|
| Fundação modular | `backend/app/`, `backend/core/`, `backend/contracts/`, `backend/config/`, `backend/observability/` | `FND-01`, `FND-02`, `FND-04`, `FND-05`, `FND-06` | `completed` | `.venv/bin/pytest tests/unit/test_fnd_contracts.py tests/unit/test_fnd_config.py tests/unit/test_fnd_event_bus.py tests/unit/test_fnd_logging.py tests/integration/test_fnd_foundation.py -v` (16/16 passed) |
| Persistência | `backend/infrastructure/persistence/` | `FND-03` | `completed` | `test_foundation_persistence_survives_application_restart` (verified across stop/restart in `tests/integration/test_fnd_foundation.py`) |
| Execução assíncrona | `backend/runtime/` | `AUT-01..04`, `AUT-07..09` | `completed` | `.venv/bin/pytest tests/unit/ tests/integration/ -v` (26/26 passed: `test_runtime_resources_and_progress.py` + `test_runtime_execution.py` cobrindo `AUT-01`..`04`, `AUT-07`..`09` + API `/api/runtime/*`) |
| Modelos locais | `backend/infrastructure/models/`, `backend/core/model_router.py` | §4.1–4.4 | `completed` | `tests/benchmarks/test_local_models.py` e [benchmark local inicial](fase-1-3-benchmark.md): 6/6 casos em cada modelo; medição de RAM/VRAM por snapshots |
| Honestidade | `backend/autonomy/proactivity/evidence_tracker.py` | `AUT-06` | `completed` | `tests/integration/test_autonomy_phase15.py`: conclusão exige log de execução, retorno, aderência ao objetivo e evidência persistida |
| Proatividade | `backend/autonomy/proactivity/` | `AUT-05` | `completed` | `tests/integration/test_autonomy_phase15.py`: `task.completed` publica `initiative.detected` com evidência e objetivo original, sem executar a proposta |
| Raciocínio | `backend/cognition/`, `backend/prompts/`, `backend/security/input_validation.py` | `COG-01..07` | `completed` | `tests/behavioral/test_cog_phase14.py` (6/6) + regressão completa (72 passed, vault externo excluído); smoke Ollama de resposta e decomposição estruturada |
| Personalidade | `backend/personality/` | `PER-01..05` | `completed` | `tests/integration/test_personality_focus_phase16.py`: identidade estável, parâmetros persistidos, humor contextual, bloqueio em situações sensíveis e compromisso de honestidade |
| Acompanhamento | `backend/focus/` | `FOC-01..07` | `completed` | `tests/integration/test_personality_focus_phase16.py`: compromisso com prazo capturado na conversa Etapa 1, alerta consultivo, mudança justificada, ideia estacionada, conclusão, autonomia, proteção de dado sensível e persistência após reinício |
| Evolução | `backend/evolution/` | `EVO-01..08` | `completed` | `tests/integration/test_evolution_planning_phase17.py` + `tests/integration/test_evolution_phase17.py` (16/16 passed): classificação, mapeamento, staging imutável, validação isolada, bloqueio em falha, aprovação humana de uso único e rollback explícito/automático |
| Conhecimento | `backend/knowledge/` | `KNOW-01..05` | `completed` | `tests/integration/test_knowledge_phase18.py` (6/6 passed): checkpoints persistentes, vault manager verificável com backup/hashes/restore, recall com cache e invalidação, síntese sem fontes fabricadas e seleção econômica dentro do orçamento |
| Segurança | `backend/security/` | `AUT-10`, `COG-06`, `EVO-07` | `completed` | `COG-06`: conteúdo externo isolado; `AUT-10`: gateway com aprovações persistentes vinculadas e uso único, bloqueio P4 e evidência; `EVO-07`: barreira de aprovação humana para Core/Security/prompts críticos em `VersionManager` |
