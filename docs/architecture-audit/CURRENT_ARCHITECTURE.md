# Arquitetura Atual — O.R.O.S.

**Data da auditoria:** 11 de dezembro de 2026  
**Base:** Análise direta do código-fonte do repositório (backend, frontend, contratos, infraestrutura, persistência).

---

## 1. Visão Geral de Alto Nível

O OROS é um assistente pessoal local-first com interface estilo JARVIS, executado em Arch Linux (Hyprland + PipeWire). A aplicação expõe uma API Django (`backend/views.py` + `backend/urls.py`) consumida por um frontend SPA vanilla JS (`frontend/`). Existem **dois caminhos paralelos** para processar uma mensagem do usuário:

1. **Caminho legado (Django + OpenJarvis):** `POST /api/chat` → `views.chat()` → `run_orchestrator()` em `backend/orchestrator.py` → `OrchestratorAgent` + `OllamaEngine` (vendored `vendor/OpenJarvis`).
2. **Caminho modular (bootstrap/Core):** `POST /api/runtime/message` → `views.runtime_message()` → `get_application()` → `app.conversational_runtime.handle_message()` → `ConversationManager` + `BackgroundExecutionRuntime`.

Ambos não compartilham estado de conversação (bancos diferentes: `chat-history.sqlite3` vs `oros.sqlite3`).

---

## 2. Pontos de Entrada da Aplicação

| Ponto de Entrada | Arquivo | Função / Responsabilidade |
|------------------|---------|---------------------------|
| Servidor Django | `backend/manage.py` | `runserver` — inicia o servidor de desenvolvimento |
| Montagem DI / singleton | `backend/app/bootstrap.py` | `create_application()` / `get_application()` — constrói e injeta todas as dependências |
| Ciclo de vida | `backend/app/lifecycle.py` | `OrosApplication` — start, stop, health check, migrações |
| Daemon wake-word | `backend/wake_daemon.py` | PipeWire, escuta "OROS" sempre ativo mesmo com navegador fechado |
| API HTTP (Django views) | `backend/views.py` | Todos os endpoints `/api/*` |
| Roteamento URLs | `backend/urls.py` | `urlpatterns` do Django |
| Bridge WhatsApp (Node) | `services/spector-whatsapp-bridge/server.mjs` | Baileys, porta 3001 |

---

## 3. Caminho Legado — `/api/chat` (OpenJarvis)

### Fluxo

```
Usuário envia mensagem
      ↓
POST /api/chat  (views.chat em backend/views.py)
      ↓
_run_chat_turn() em backend/views.py
      ├─► verifica "notícias na tela" (wants_screen_news)
      ├─► verifica "nova pesquisa" (wants_new_research) → ResearchRuntime
      ├─► _retrieve() do histórico de pesquisa (chat-history.sqlite3)
      └─► run_orchestrator()  [caminho legacy OpenJarvis]
            ├─► _normalize_user_question() (correções fonéticas PT-BR)
            ├─► search_sources() (RAG local)
            ├─► _gather_live_grounding() (memória FTS5 + Sentinel + projetos + janelas Hyprland)
            ├─► select_tools_for_query() (regras baseadas em palavras-chave → seleciona ferramentas)
            ├─► _build_system_prompt() (XML prompt com persona, regras, grounding, ferramentas)
            ├─► OllamaEngine (qwen2.5:3b via OpenJarvis OrchestratorAgent, max 5 turnos)
            │     └─► OpenJarvis chama ferramentas → _guardian_gate() → execução
            ├─► polish_oros_answer() (remove vírgula antes de "Senhor")
            └─► retorna {answer, steps, tools_used, model, runtime, latency_ms}
      ↓
_persist_chat_turn() (salva em chat-history.sqlite3)
      ↓
JsonResponse ao frontend
```

### Componentes envolvidos

| Componente | Arquivo | Responsabilidade |
|------------|---------|------------------|
| `run_orchestrator()` | `backend/orchestrator.py` | Orquestra um turno completo: normalização, grounding, seleção de ferramentas, prompt, chamada LLM, execução de ferramentas, resposta |
| `OrchestratorAgent` | `vendor/OpenJarvis` | Agente do OpenJarvis que gerencia turnos e tool calling com Ollama |
| `OllamaEngine` | `vendor/OpenJarvis` | Engine de inferência local via Ollama HTTP API |
| `_guardian_gate()` | `backend/orchestrator.py` | Gate de aprovação para ações de risco (`run_shell`, `code_with_antigravity`, `vault_write_note`, `open_or_focus`) |
| `_gather_live_grounding()` | `backend/orchestrator.py` | Coleta contexto ao vivo: memória aprendida, Sentinel, projetos, janelas Hyprland |
| `select_tools_for_query()` | `backend/orchestrator.py` | Regras keyword-based para selecionar apenas ferramentas relevantes (reduz prompt para modelos 3B/4B) |
| `build_oros_tools()` | `backend/orchestrator.py` | Constrói lista de `BaseTool` (GetCurrentTime, ListProjects, VaultReadOrSearch, VaultWrite, DesktopContext, SystemHealth, RunShell, WebSearch, OpenOrFocus, AntigravityCoder, MemorySearch, SaveLearning, PresentOnScreen) |
| `select_best_chat_model()` | `backend/rag.py` | Seleciona o melhor modelo dentre os instalados no Ollama (não usa o `DefaultModelRouter`) |
| `chat-history.sqlite3` | `data/chat-history.sqlite3` | Banco de conversações e mensagens do caminho legado |

### Observações

- A seleção de modelo neste caminho é feita por `select_best_chat_model()` de `backend/rag.py`, **não** pelo `DefaultModelRouter` do core modular.
- O Guardian gate é implementado inline em `_guardian_gate()`, separado do `ExecutionGateway` modular.
- Streaming SSE via `chat_stream()` (fila em thread + gerador).

---

## 4. Caminho Modular — `/api/runtime/message` (Core/Bootstrap)

### Fluxo

```
Usuário envia mensagem
      ↓
POST /api/runtime/message  (views.runtime_message em backend/views.py)
      ↓
get_application()  →  app.conversational_runtime.handle_message()
      ↓
ConversationManager.handle_message()  [backend/runtime/conversation/conversation_manager.py]
      ├─► _ensure_session() (cria/retorna sessão em oros.sqlite3)
      ├─► parse_commitment() (foco/objetivo, se focus_guardian configurado)
      ├─► _match_trigger() (gatilho determinístico, ex: "saúde do sistema")
      ├─► _handle_task_control() (listar/pausar/retomar/cancelar tarefas)
      ├─► direct_responder (se configurado — NÃO está configurado por padrão no bootstrap)
      └─► response_handler.build_direct_reply() (resposta determinística)
      ↓
Se gatilho ou handler explícito:
      └─► BackgroundExecutionRuntime.submit_task() → JobQueue → TaskSupervisor → BackgroundWorker
            ├─► handlers registrados: system_diagnostics, knowledge_research, terminal_command, antigravity_task
            └─► estado da tarefa persistido em oros.sqlite3
      ↓
JsonResponse ao frontend
```

### Componentes envolvidos

| Componente | Arquivo | Responsabilidade |
|------------|---------|------------------|
| `create_application()` | `backend/app/bootstrap.py` | Container de DI que constrói ~80 objetos e fios dependências |
| `OrosApplication` | `backend/app/lifecycle.py` | Ciclo de vida da aplicação (start/stop/health) |
| `ApplicationContext` | `backend/core/application_context.py` | Container tipado de serviços e repositórios injetados |
| `ConversationManager` | `backend/runtime/conversation/conversation_manager.py` | Manipula mensagens imediatas, gatilhos, controle de tarefas, compromissos de foco |
| `BackgroundExecutionRuntime` | `backend/runtime/background/task_scheduler.py` | Runtime de tarefas assíncronas com JobQueue, TaskSupervisor |
| `TaskSupervisor` | `backend/runtime/background/task_supervisor.py` | Supervisiona execução de tarefas, checkpoints, progresso |
| `BackgroundWorker` | `backend/runtime/background/background_worker.py` | Executa um único job dentro de worker thread |
| `JobQueue` | `backend/runtime/background/job_queue.py` | Fila de jobs pendentes |
| `CancellationManager` | `backend/runtime/background/cancellation_manager.py` | Gerenciamento de cancelamento de tarefas |
| `oros.sqlite3` | `data/database/oros.sqlite3` | Banco modular com 20 migrações (WAL + FTS5) |

### Observações

- O `direct_responder` callback existe na assinatura mas **não está configurado** na chamada `create_application()` em `bootstrap.py` (passado como `None`).
- A `ConversationManager` possui apenas um gatilho registrado por padrão: `system_diagnostics` para palavras-chave como "saúde do sistema".
- Este caminho não passa pelo `CognitiveEngine` nem pelo `DefaultModelRouter` no fluxo atual de `handle_message()`.

---

## 5. Sistema de Voz (Três Camadas Paralelas)

### Voz System 1 — Legacy (`backend/voice.py` + `backend/speech/`)

Usado por: `/api/voice/transcribe`, `/api/voice/speak`, `/api/voice/speak/stream`

| Componente | Arquivo | Responsabilidade |
|------------|---------|------------------|
| `transcribe_audio()` | `backend/voice.py` | Transcreve áudio via SpeechPipeline + Faster-Whisper |
| `synthesize_speech_detailed()` | `backend/voice.py` | Síntese via VoiceManager (edge/piper/elevenlabs) |
| `SpeechPipeline` | `backend/speech/pipeline/speech_pipeline.py` | Pipeline modular de ASR |
| `FasterWhisperBackend` | `vendor/OpenJarvis` | Backend de STT local (CPU int8) |
| `ConservativePostCorrector` | `backend/speech/asr/correction/post_corrector.py` | Pós-correção de transcrição |
| `normalize_spoken_tech_text()` | `backend/voice.py` | Normalização de texto falado (soletras, caminhos, siglas) |
| `voice-settings.json` | `data/voice-settings.json` | Configuração de voz legacy (JSON) |

### Voz System 2 — Novo (`backend/voice_manager/`)

Usado por: `/api/voice/config`, `/api/voice/speak` (via `get_voice_manager()`), `voice_speak_stream`

| Componente | Arquivo | Responsabilidade |
|------------|---------|------------------|
| `VoiceManager` | `backend/voice_manager/orchestrator.py` | Ponto único de síntese com snapshots de configuração |
| `VoiceConfigurationManager` | `backend/voice_manager/config.py` | `ActiveVoiceConfig` (Pydantic v2), gravação atômica em `active_voice_config.json` |
| `EdgeTtsAdapter` | `backend/voice_manager/adapters.py` | Adaptador TTS Edge (online) |
| `PiperTtsAdapter` | `backend/voice_manager/adapters.py` | Adaptador TTS Piper (ONNX local) |
| `ElevenLabsTtsAdapter` | `backend/voice_manager/adapters.py` | Adaptador TTS ElevenLabs (cloud) |
| `SimulatedTtsAdapter` | `backend/voice_manager/adapters.py` | Adaptador simulado (testes) |
| `VoiceRegistry` | `backend/voice_manager/registry.py` | Catálogo de vozes e capacidades |
| `LanguagePronunciationController` | `backend/voice_manager/controller.py` | Preparação de texto (idioma, siglas, números, SSML) |
| `VoiceConsistencyMonitor` | `backend/voice_manager/monitor.py` | Registros de síntese (500 registros, detecção de divergências) |
| `active_voice_config.json` | `data/active_voice_config.json` | Configuração de voz nova (Pydantic) |

### Voz System 3 — Realtime Full-Duplex (`backend/speech/realtime/`)

Usado por: `/api/voice/realtime/*` (start, pause, resume, stop, interrupt, profile, devices, events, frame)

| Componente | Arquivo | Responsabilidade |
|------------|---------|------------------|
| `VoiceRuntimeManager` | `backend/speech/realtime/manager.py` | Lazy lifecycle, integra RealtimeVoiceSession com OrosApplication |
| `RealtimeVoiceSession` | `backend/speech/realtime/session.py` | Sessão full-duplex: captura, AEC, VAD, ASR, LLM, TTS, playback, barge-in |
| `ContinuousAudioCapture` | `backend/speech/realtime/capture.py` | Captura contínua de áudio do microfone |
| `SoftwareEchoCanceller` | `backend/speech/realtime/aec.py` | Cancelamento de eco acústico |
| `StreamingVad` | `backend/speech/realtime/streaming_vad.py` | Detecção de atividade de voz streaming |
| `BargeInController` | `backend/speech/realtime/barge_in.py` | Detecção de interrupção pelo usuário durante reprodução |
| `WindowedStreamingAsrEngine` | `backend/speech/realtime/streaming_asr.py` | ASR streaming (Faster-Whisper) |
| `NemotronWindowedAsrEngine` | `backend/speech/realtime/nemotron_asr.py` | ASR streaming (Nemotron, alternativo) |
| `RoutingIncrementalTtsEngine` | `backend/speech/realtime/tts_engine.py` | Roteamento de TTS incremental (piper/edge/eleven) |
| `IncrementalTtsPipeline` | `backend/speech/realtime/tts_pipeline.py` | Pipeline de segmentação e síntese incremental |
| `VoiceTurnManager` | `backend/speech/realtime/turn_manager.py` | Coordena turnos de voz: ASR → LLM → TTS |
| `ContinuousAudioPlayback` | `backend/speech/realtime/playback.py` | Reprodução contínua de áudio PCM |
| `VoiceEventDispatcher` | `backend/speech/realtime/bus.py` | Dispatcher de eventos de voz (SSE) |
| `VoiceTurnTimeline` | `backend/speech/realtime/turn_timeline.py` | Timeline de métricas por turno |

---

## 6. Sistema de Inteligência e Seleção de Modelos

### Sistema 1 — Core (`backend/core/model_router.py` + `backend/infrastructure/models/`)

Usado por: `bootstrap.py` → `InferenceRuntime` → `CognitiveEngine`

| Componente | Arquivo | Responsabilidade |
|------------|---------|------------------|
| `DefaultModelRouter` | `backend/core/model_router.py` | Roteamento adaptativo: perfil (knowledge/general/specialist/deep_reasoning), VRAM, latência, ferramentas |
| `ModelProfile` | `backend/contracts/models.py` | Enum de perfis: knowledge, general, specialist, deep_reasoning |
| `ModelRequest` / `ModelResponse` | `backend/contracts/models.py` | Contratos de requisição/resposta de modelo |
| `RoutingDecision` | `backend/contracts/models.py` | Decisão de roteamento: provider, runtime, model_name, preserved_context, unload flags |
| `InferenceRuntime` | `backend/infrastructure/models/inference_runtime.py` | Entry point provider-independent para inferência roteada |
| `InferenceManager` | `backend/infrastructure/models/inference_manager.py` | Lease prioritário, idle unload (300s), re-entrante por thread |
| `OllamaModelProvider` | `backend/infrastructure/models/local_provider.py` | Provedor local Ollama |
| `LlamaCppModelProvider` | `backend/infrastructure/models/llama_cpp_provider.py` | Provedor llama.cpp |
| `OpenAIModelProvider` | `backend/infrastructure/models/openai_provider.py` | Provedor OpenAI (stub) |
| `ConsumptionManager` | `backend/infrastructure/models/consumption.py` | Rastreamento de custo/orçamento cloud ($10/mês default) |
| `provider_pool` | `backend/app/bootstrap.py` | {openai, local, llama_cpp} montado no bootstrap |

### Sistema 2 — Intelligence (`backend/intelligence/`)

Paralelo ao core, parcialmente integrado.

| Componente | Arquivo | Responsabilidade |
|------------|---------|------------------|
| `ModelSelector` | `backend/intelligence/orchestrator/selector.py` | Pontuação de provedores por health/circuit/quota (docstring diz ser "subordinado" ao model_router) |
| `ExecutionAdapter` | `backend/intelligence/providers/adapter.py` | Despacha chamada para adaptador registrado por provider_id |
| `LiteLLMAdapter` | `backend/intelligence/gateway/litellm_client.py` | Gateway cloud via LiteLLM SDK |
| `CircuitBreaker` | `backend/intelligence/orchestrator/circuit_breaker.py` | Circuito de disjuntor por provedor |
| `HealthMonitor` | `backend/intelligence/orchestrator/health.py` | Monitor de saúde de provedores |
| `QuotaManager` | `backend/intelligence/orchestrator/quotas.py` | Gerenciamento de quota/rate limit |
| `CredentialManager` | `backend/intelligence/credentials/manager.py` | Armazenamento de credenciais |
| `ProviderRegistryRepository` | `backend/intelligence/providers/registry.py` | Provedores/modelos/grupos de roteamento persistidos em SQLite |
| `intelligence_providers` / `intelligence_models` | migrações v019, v020 | Tabelas de provedores e modelos de inteligência |

### Observações

- `ModelSelector` **não é chamado diretamente** por `DefaultModelRouter` no fluxo atual de chat — são dois componentes de decisão separados que coexistem.
- `LiteLLMAdapter` está registrado no `ExecutionAdapter` no bootstrap (`execution_adapter.register_for_model(LiteLLMAdapter(), "default")`) mas não há evidência clara de que seja usado no caminho principal de conversação.
- O `default.yaml` define perfis: knowledge=qwen2.5:3b, general=qwen2.5:3b, specialist=qwen3:4b-instruct, deep_reasoning=qwen3:4b-instruct.

---

## 7. Cognição e Contexto

| Componente | Arquivo | Responsabilidade |
|------------|---------|------------------|
| `CognitiveEngine` | `backend/cognition/engine.py` | Contexto + inferência roteada + ferramentas gated (máx. 2 tool rounds) |
| `ContextEngine` | `backend/cognition/context_engine.py` | Seleciona contexto limitado e relevante, isola dados externos |
| `Evaluator` | `backend/cognition/evaluator.py` | Avaliação de respostas com critérios e erros de ferramenta |
| `ToolRegistry` | `backend/cognition/tool_use.py` | Registro e execução de ferramentas com aprovação |
| `PromptRegistry` | `backend/cognition/prompt_registry.py` | Registro de prompts versionados |
| `reasoning_strategies.py` | `backend/cognition/reasoning_strategies.py` | Estratégias de raciocínio |
| `task_decomposer.py` | `backend/cognition/task_decomposer.py` | Decomposição de tarefas |

**Observação:** `CognitiveEngine` é instanciada no bootstrap mas **não é usada** pelo caminho legado `/api/chat` nem pelo `ConversationManager.handle_message()`. É um caminho modular alternativo.

---

## 8. Memória e Conhecimento

| Componente | Arquivo | Responsabilidade |
|------------|---------|------------------|
| `ResearchMode` | `backend/knowledge/research_mode.py` | Modo de pesquisa com checkpoints SHA-256, síntese, vault |
| `VaultManager` | `backend/knowledge/vault_manager.py` | Gerenciamento de vault Obsidian |
| `KnowledgeRetriever` | `backend/knowledge/retrieval/retriever.py` | Recuperação de conhecimento |
| `KnowledgeContextManager` | `backend/knowledge/context_manager.py` | Contexto de conhecimento |
| `session_files.py` | `backend/knowledge/session_files.py` | Arquivos de sessão |
| `learned-memory.sqlite3` | `data/learned-memory.sqlite3` | Memória aprendida FTS5 |

---

## 9. Ferramentas e Integrações

### Ferramentas Legado (OpenJarvis BaseTool)

Definidas em `backend/orchestrator.py` (`build_oros_tools()`), usadas apenas pelo caminho legacy:

- `GetCurrentTimeTool`, `ListProjectsTool`, `VaultReadOrSearchTool`, `VaultWriteTool`, `DesktopContextTool`, `SystemHealthTool`, `RunShellTool`, `WebSearchTool`, `OpenOrFocusTool`, `AntigravityCoderTool`, `MemorySearchTool`, `SaveLearningTool`, `PresentOnScreenTool`

### Ferramentas Modulares (ToolRegistry + ExecutionGateway)

Registradas em `bootstrap.py`:

| Componente | Arquivo | Responsabilidade |
|------------|---------|------------------|
| `ToolRegistry` | `backend/cognition/tool_use.py` | Registro de ferramentas com policy e gateway |
| `ExecutionGateway` | `backend/security/execution_gateway.py` | Gate de execução com PermissionManager, ApprovalManager, EvidenceTracker |
| `PermissionManager` | `backend/security/permission_manager.py` | Gerenciamento de permissões (P0-P4) |
| `ApprovalManager` | `backend/autonomy/permissions/approval_manager.py` | Gerenciador de aprovações |
| `CommandExecutor` | `backend/tools/terminal/command_executor.py` | Execução de shell segura |
| `TerminalSpecialist` | `backend/tools/terminal/terminal_tools.py` | Especialista de terminal |
| `AntigravityAdapter` | `backend/tools/antigravity/adapter.py` | Adaptador para Antigravity CLI (`agy`) |
| `register_web_tools()` | `backend/tools/web/web_tools.py` | Registro de ferramentas web |
| `Guardian` | `backend/guardian.py` | Guardian Gate (legacy, usado por views.py e orchestrator.py) |

---

## 10. Persistência

| Componente | Arquivo | Responsabilidade |
|------------|---------|------------------|
| `SQLiteDatabase` | `backend/infrastructure/persistence/database.py` | Banco SQLite WAL |
| `MigrationRunner` | `backend/infrastructure/persistence/database.py` | Execução de 20 migrações (v001 a v020) |
| Repositórios | `backend/infrastructure/persistence/repositories/` | Repositórios SQLite para conversas, eventos, evidências, tarefas, foco, evolução, conhecimento, prompts, execução |
| `chat-history.sqlite3` | `data/chat-history.sqlite3` | Conversas legado |
| `oros.sqlite3` | `data/database/oros.sqlite3` | Banco modular |
| `guardian.sqlite3` | `data/guardian.sqlite3` | Guardian Gate |
| `learned-memory.sqlite3` | `data/learned-memory.sqlite3` | Memória aprendida |

### Migrações relevantes

- v001_initial_foundation, v002_approvals, v003_evolution_changes, v004_knowledge_foundation, v005_model_usage, v006 a v018 (spector), v019_credentials, v020_intelligence_providers

---

## 11. Configuração

| Componente | Arquivo | Responsabilidade |
|------------|---------|------------------|
| `ConfigManager` | `backend/config/config_manager.py` | Configuração camada YAML/JSON/DB/env com atomic reload |
| `OrosConfig` | `backend/config/schema.py` | Schema Pydantic v2 (system, models, routing, personality, autonomy, permissions, communication, memory, execution, resources, knowledge, voice, spector, research_runtime) |
| `default.yaml` | `backend/config/defaults/default.yaml` | Valores defaults de configuração |
| `oros.json` | `config/oros.json` | Config legacy (mapeada pelo ConfigManager) |
| `voice-settings.json` | `data/voice-settings.json` | Config voz legacy |
| `active_voice_config.json` | `data/active_voice_config.json` | Config voz nova (Pydantic) |
| `ui-voice-active.json` | `data/ui-voice-active.json` | Estado efêmero UI voz |

---

## 12. Observabilidade

| Componente | Arquivo | Responsabilidade |
|------------|---------|------------------|
| `StructuredLogger` | `backend/observability/logging/structured_logger.py` | Logger estruturado JSONL com redação de segredos |
| `ExecutionTracer` | `backend/observability/tracing/tracer.py` | Tracer de spans |
| `MetricsCollector` | `backend/observability/metrics/collector.py` | Coletor de métricas |
| `EvidenceAuditor` | `backend/observability/evidence/auditor.py` | Auditor de evidências |
| `EventBus` | `backend/core/event_bus.py` | Barramento de eventos interno |

---

## 13. Evolução e Autonomia

| Componente | Arquivo | Responsabilidade |
|------------|---------|------------------|
| `ChangePlanner` | `backend/evolution/change_planner.py` | Planejamento de mudanças auto-evolução |
| `PatchGenerator` | `backend/evolution/patch_generator.py` | Geração de patches |
| `RollbackManager` | `backend/evolution/rollback_manager.py` | Gerenciamento de rollback |
| `VersionManager` | `backend/evolution/version_manager.py` | Gerenciamento de versões |
| `TestRunner` | `backend/evolution/test_runner.py` | Executor de testes para validação de evolução |
| `FocusGuardian` | `backend/focus/focus_guardian.py` | Guardião de foco e objetivos |
| `ObjectiveManager` | `backend/focus/objective_manager.py` | Gerenciamento de objetivos |
| `commitment_parser.py` | `backend/focus/commitment_parser.py` | Parser de compromissos |
| `InitiativeEngine` | `backend/autonomy/proactivity/initiative_engine.py` | Engine de iniciativas proativas |
| `DiscoveryAnalyzer` | `backend/autonomy/proactivity/discovery_analyzer.py` | Analisador de descoberta |
| `EvidenceTracker` | `backend/autonomy/proactivity/evidence_tracker.py` | Rastreador de evidências de autonomia |

---

## 14. Módulo Spector (Domínio Comercial Separado)

`backend/spector/` é um sistema de prospecção comercial/CRM totalmente distinto do assistente pessoal, com agentes, campanhas, canais (WhatsApp via Baileys), aprovações, políticas, dossiês, estratégia de vendas, pesquisa, discovery, qualificação, analytics, security.

| Componente | Arquivo | Responsabilidade |
|------------|---------|------------------|
| `SpectorAgents` | `backend/spector/agents.py` | Agentes de prospecção |
| `SpectorInference` | `backend/spector/inference.py` | Inferência para spector |
| `DiscoveryEngine` | `backend/spector/discovery.py` | Descoberta de oportunidades |
| `ResearchEngine` | `backend/spector/research.py` | Pesquisa comercial |
| `CampaignManager` | `backend/spector/campaigns.py` | Gerenciamento de campanhas |
| `OutreachDispatcher` | `backend/spector/channels.py` | Dispatcher de canais de outreach |
| `WhatsAppWebBotAdapter` | `backend/spector/channels.py` | Adaptador WhatsApp Web |
| `server.mjs` | `services/spector-whatsapp-bridge/` | Bridge Node.js Baileys (porta 3001) |

**Observação:** É acoplado ao mesmo `backend/` e compartilha `inference_runtime` via `SpectorInference(config_manager, inference_runtime)` no `bootstrap.py`.

---

## 15. Frontend

| Componente | Arquivo | Responsabilidade |
|------------|---------|------------------|
| SPA principal | `frontend/index.html` | Página única da aplicação v2 |
| Bootstrapper | `frontend/js/main.js` | Inicialização da aplicação, shell, views |
| Store | `frontend/js/store.js` | Estado global da aplicação |
| Realtime Voice | `frontend/js/realtime-voice.js` | Controle de voz full-duplex, TTS queue, áudio |
| API Client | `frontend/js/api-client.js` | Cliente HTTP para chamadas à API |
| Views | `frontend/js/views/*.js` | 14 views (dashboard, immersion, projects, knowledge, research, focus, tasks, pulse, memory, command, automations, chat, system, config) |
| Módulos de apoio | `frontend/js/*.js` | backgrounds, boot-welcome, shell, life-state, presentation-overlay, studio-catalog, etc. |

---

## 16. Serviços e Runtime Externos

| Serviço | Descrição |
|---------|-----------|
| Ollama | Modelo local (`127.0.0.1:11434`), `qwen2.5:3b`, `qwen3:4b-instruct` |
| llama.cpp | Provedor alternativo local (`127.0.0.1:8080`) |
| Edge TTS | Síntese neural online (Microsoft) |
| Piper | Síntese local OFFLINE (ONNX em `data/voices/`) |
| ElevenLabs | Síntese premium cloud (requer API key) |
| Faster-Whisper | STT local (CPU int8, modelo base) |
| Nemotron ASR | ASR alternativo (configurável via `asr_engine`) |
| SearXNG | Pesquisa web (Research Runtime) |
| Qdrant | Banco vetorial (Research Runtime, via Docker) |
| Redis | Cache/fila (Research Runtime, via Docker) |
| Hyprland | Compositora Wayland (janelas, foco) |
| PipeWire | Áudio (wake daemon, captura) |
| Antigravity CLI (`agy`) | Delegação de tarefas de código |
| Obsidian Vault | `/home/borges/minha-mente` |

---

## 17. Fluxos de Execução Efetivamente Utilizados vs. Abandonados

### Utilizados (comprovados por chamadas diretas)

1. `/api/chat` → `run_orchestrator()` → OpenJarvis + Ollama (texto)
2. `/api/chat/stream` → SSE streaming do mesmo fluxo
3. `/api/voice/transcribe` → STT legado
4. `/api/voice/speak` → TTS via VoiceManager
5. `/api/voice/realtime/frame` → full-duplex voice session
6. `/api/runtime/message` → ConversationManager (modular)
7. `/api/runtime/tasks/*` → BackgroundExecutionRuntime
8. `/api/guardian/*` → Guardian Gate
9. `/api/vault/*` → Vault operations
10. `/api/terminal/run` → execução de shell
11. `/api/code/agy` → Antigravity CLI

### Parcialmente utilizados / NÃO CONFIRMADO

- `CognitiveEngine.answer()` — instanciada no bootstrap, mas sem chamada clara nos endpoints de chat atuais
- `ModelSelector.select()` — existe, mas sem chamada direta no fluxo principal
- `LiteLLMAdapter.infer()` — registrado, sem evidência de uso no caminho de chat
- `intelligence/providers/registry.py` — tabelas criadas (migrações v019, v020), uso em runtime não confirmado

### Provavelmente abandonados / legacy

- `backend/openjarvis_bridge.py` — apenas `runtime_info()` para endpoint de capabilities
- Algumas migrações v006 a v018 (spector) — pertencem ao módulo spector, não ao assistente pessoal
- `direct_responder` em `ConversationManager` — não configurado no bootstrap

---

## 18. Tratamento de Erros e Fallbacks

| Situação | Fallback implementado | Arquivo |
|----------|----------------------|---------|
| Ollama indisponível | HuggingFace API (`ask_huggingface`) | `backend/orchestrator.py` |
| Modelo não suporta function calling | Fallback direto Ollama `/api/chat` sem ferramentas | `backend/orchestrator.py` |
| Modelo falha | Re-route excluindo o modelo falho | `backend/inference_runtime.py` |
| Edge TTS falha (2x) | Cooldown de 12s, tenta novamente | `backend/voice.py` |
| Whisper CUDA falha | Fallback para CPU int8 | `backend/voice.py` |
| Pesquisa web falha | Fallback legacy DuckDuckGo scraping | `backend/views.py` (`research()`) |
| TTS sem áudio | Retorna erro 503 | `backend/voice_manager/adapters.py` |

---

**Próximo documento:** `FLOWCHARTS.md` — Sete diagramas Mermaid obrigatórios.
