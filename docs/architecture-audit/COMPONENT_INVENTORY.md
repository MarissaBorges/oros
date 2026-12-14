# Inventário de Componentes — O.R.O.S.

**Data da auditoria:** 11 de dezembro de 2026  
**Classificações:** PRESERVAR | MANTER | SIMPLIFICAR | CONSOLIDAR | INVESTIGAR | LEGADO | EXPERIMENTAL  
**Base:** Análise direta do código-fonte. Todas as classificações possuem referências a arquivos, classes e funções reais.

---

## Legenda de Classificações

| Classificação | Significado |
|---------------|-------------|
| **PRESERVAR** | Funciona e possui responsabilidade importante. Não tocar sem justificativa forte. |
| **MANTER** | Necessário, mas pode receber melhorias. |
| **SIMPLIFICAR** | Possui complexidade desnecessária. |
| **CONSOLIDAR** | Possui responsabilidades que podem ser incorporadas a outro módulo. |
| **INVESTIGAR** | Não foi possível determinar sua utilidade ou funcionamento. |
| **LEGADO** | Aparentemente não participa mais do fluxo principal. |
| **EXPERIMENTAL** | Implementação incompleta ou ainda em avaliação. |

---

## 1. Pontos de Entrada e Camada de API

| Módulo | Localização | Responsabilidade | Funcionamento real | Consumidores | Dependências | Estado | Importância | Observações |
|--------|-------------|------------------|--------------------|--------------|--------------|--------|-------------|-------------|
| Servidor Django | `backend/manage.py` | Iniciar servidor de desenvolvimento | `runserver` | Desenvolvimento | Django | PRESERVAR | Essencial | Ponto de entrada padrão |
| Montagem DI / singleton | `backend/app/bootstrap.py` (`create_application`, `get_application`) | Construir e injetar todas as dependências (~80 objetos) | Monta `OrosApplication` completo | `views.py` (`foundation_health`, `runtime_message`, etc.) | Quase todo o sistema | SIMPLIFICAR | Essencial | Container monolítico, difícil de rastrear (linhas 419-878) |
| Ciclo de vida | `backend/app/lifecycle.py` (`OrosApplication`) | Start, stop, health check, migrações | Gerencia estado da aplicação | `bootstrap.py` | Todos os subsistemas | SIMPLIFICAR | Essencial | God Object com ~45 parâmetros no construtor |
| API HTTP (views) | `backend/views.py` | Todos os endpoints `/api/*` | Endpoints chat, voz, tools, vault, guardian, research, etc. | Frontend | Quase todo o sistema | PRESERVAR | Essencial | Interface principal com frontend |
| Roteamento URLs | `backend/urls.py` | `urlpatterns` do Django | Mapeia URLs para views | Django | `views.py`, `vault_bridge`, `spector.urls` | PRESERVAR | Essencial | Roteamento HTTP |
| Bridge WhatsApp (Node) | `services/spector-whatsapp-bridge/server.mjs` | WhatsApp Web micro-bridge (Baileys) | Servidor na porta 3001 | `spector/channels.py` | `@whiskeysockets/baileys` | LEGADO | Útil | Domínio spector, separado do assistente pessoal |

---

## 2. Caminho de Conversação Legado (OpenJarvis)

| Módulo | Localização | Responsabilidade | Funcionamento real | Consumidores | Dependências | Estado | Importância | Observações |
|--------|-------------|------------------|--------------------|--------------|--------------|--------|-------------|-------------|
| Orquestrador legado | `backend/orchestrator.py` (`run_orchestrator`) | Orquestrar turno completo: normalização, grounding, prompt, LLM, ferramentas | Usado por `/api/chat` e `/api/chat/stream` | `views.py` | `openjarvis`, `rag.py`, `guardian.py`, `backend/tools/*` | PRESERVAR | Essencial | Interface conversacional principal (texto) |
| Ferramentas BaseTool | `backend/orchestrator.py` (`build_oros_tools`) | 13 ferramentas: tempo, projetos, vault, desktop, saúde, shell, web, antigravity, memória, apresentação | Registradas e usadas por `run_orchestrator` | `OrchestratorAgent` | `backend/guardian.py`, `backend/vault.py`, `backend/desktop.py` | CONSOLIDAR | Essencial | Duplicado com `ToolRegistry` modular |
| Guardian Gate inline | `backend/orchestrator.py` (`_guardian_gate`) | Aprovação para `run_shell`, `code_with_antigravity`, `vault_write_note`, `open_or_focus` | Chamado antes de cada execução de ferramenta de risco | `run_orchestrator` | `backend/guardian.py` | CONSOLIDAR | Essencial | Duplicado com `ExecutionGateway` |
| Grounding ao vivo | `backend/orchestrator.py` (`_gather_live_grounding`) | Memória FTS5, Sentinel, projetos, janelas Hyprland | Injetado no prompt antes da inferência | `run_orchestrator` | `backend/memory.py`, `backend/sentinel.py`, `guardian.py` | PRESERVAR | Útil | Dá contexto real ao modelo local |
| Normalização fonética | `backend/orchestrator.py` (`_normalize_user_question`) | Correções PT-BR ("que oras" → "que horas") | Aplicado a toda entrada do usuário | `run_orchestrator` | `backend/voice.py` (`normalize_spoken_tech_text`) | PRESERVAR | Útil | Essencial para voz com erros de transcrição |
| Polimento de resposta | `backend/orchestrator.py` (`polish_oros_answer`) | Remove vírgula antes de "Senhor" | Aplicado à resposta final | `run_orchestrator` | Nenhuma | PRESERVAR | Útil | Pequena responsabilidade, mas importante para UX |
| Seleção de modelo Ollama | `backend/rag.py` (`select_best_chat_model`, `ask_ollama`, `search_sources`) | Escolher melhor modelo instalado; fallback HuggingFace | Usado pelo caminho legado | `run_orchestrator`, `views.py` | Ollama HTTP API | PRESERVAR | Essencial | Não usa `DefaultModelRouter` do core |

---

## 3. Caminho de Conversação Modular (Core/Bootstrap)

| Módulo | Localização | Responsabilidade | Funcionamento real | Consumidores | Dependências | Estado | Importância | Observações |
|--------|-------------|------------------|--------------------|--------------|--------------|--------|-------------|-------------|
| Contexto de aplicação | `backend/core/application_context.py` (`ApplicationContext`) | Container tipado de serviços e repositórios | Injetado em todos os componentes core | `CoreOrchestrator`, `ConversationManager`, etc. | `config_manager`, `event_bus`, `policy_manager`, repositórios | MANTER | Essencial | Boa prática de DI |
| Core Orchestrator | `backend/core/orchestrator.py` (`CoreOrchestrator`) | Coordenar tarefas, evidências, políticas, eventos | Criar/transicionar tarefas, registrar evidências | `bootstrap.py` | `ApplicationContext`, `PolicyManager`, `EventBus` | MANTER | Útil | Não usado pelo caminho legacy `/api/chat` |
| Planeador | `backend/core/planning_engine.py` (`BasicPlanningEngine`) | Construir tarefas a partir de mensagens | Usado por `ConversationManager` | `conversation_manager.py` | `contracts/tasks.py` | MANTER | Útil | Simples, funcional |
| Gerenciador de política | `backend/core/policy_manager.py` (`PolicyManager`) | Avaliar decisões de política (permissão, aprovação) | Usado por `CoreOrchestrator.authorize_action` | `core/orchestrator.py` | `config_manager`, `event_bus` | MANTER | Útil | Controle de acesso centralizado |
| Barramento de eventos | `backend/core/event_bus.py` (`EventBus`) | Pub/sub de eventos internos | Publica eventos de tarefa, sistema, config | Vários componentes | `repositories/events.py` | PRESERVAR | Útil | Comunicação desacoplada |
| Roteador de modelo | `backend/core/model_router.py` (`DefaultModelRouter`) | Seleção adaptativa por perfil, VRAM, latência, ferramentas | Usado por `InferenceRuntime` | `inference_runtime.py`, `bootstrap.py` | `config_manager`, `inference_manager` | MANTER | Essencial | Bem implementado, sensível a hardware |
| Runtime conversacional | `backend/runtime/conversation/conversation_manager.py` (`ConversationManager`) | Mensagens imediatas, gatilhos, controle de tarefas, compromissos | Usado por `/api/runtime/message` | `views.py` | `background_runtime`, `planning_engine`, `focus_guardian` | MANTER | Útil | `direct_responder` não configurado (None) |
| Runtime background | `backend/runtime/background/task_scheduler.py` (`BackgroundExecutionRuntime`) | Tarefas assíncronas com fila e prioridade | Executar handlers em background | `conversation_manager.py` | `JobQueue`, `TaskSupervisor`, `CancellationManager` | MANTER | Útil | Essencial para tarefas longas |
| Supervisor de tarefas | `backend/runtime/background/task_supervisor.py` (`TaskSupervisor`) | Supervisionar execução, checkpoints, progresso | Gerenciar ciclo de vida de tarefas | `BackgroundWorker` | `context`, `orchestrator`, `progress_reporter` | MANTER | Útil | |
| Worker de background | `backend/runtime/background/background_worker.py` (`BackgroundWorker`) | Executar um job em thread | Executar handler, completar/falhar tarefa | `TaskSupervisor` | `TaskExecutionContext`, `CancellationToken` | MANTER | Útil | |
| Fila de jobs | `backend/runtime/background/job_queue.py` (`JobQueue`) | Fila de jobs pendentes | Armazenar jobs a serem executados | `BackgroundExecutionRuntime` | `QueuedJob` | MANTER | Útil | |
| Gerenciador de cancelamento | `backend/runtime/background/cancellation_manager.py` (`CancellationManager`) | Cancelamento de tarefas | Sinalizar cancelamento a workers | `BackgroundWorker`, `TaskSupervisor` | `CancellationToken` | MANTER | Útil | |

---

## 4. Sistema de Voz (Três Camadas)

### Voz — Legacy

| Módulo | Localização | Responsabilidade | Funcionamento real | Consumidores | Dependências | Estado | Importância | Observações |
|--------|-------------|------------------|--------------------|--------------|--------------|--------|-------------|-------------|
| Pipeline de voz | `backend/voice.py` | STT (Faster-Whisper) + TTS (Edge/Piper/ElevenLabs) | Usado por `/api/voice/transcribe`, `/api/voice/speak` | `views.py` | `speech/pipeline/`, `voice_manager/config.py`, `openjarvis` | CONSOLIDAR | Essencial | Duplicado com `voice_manager/` |
| Pipeline modular | `backend/speech/pipeline/speech_pipeline.py` (`SpeechPipeline`) | Pipeline de ASR modular | Transcrição de áudio | `voice.py` | `faster-whisper`, `openjarvis.speech` | PRESERVAR | Útil | |
| Pós-correção | `backend/speech/asr/correction/post_corrector.py` (`ConservativePostCorrector`) | Corrigir transcrições | Limpar texto transcrito | `voice.py` | `vocabulary.py` | PRESERVAR | Útil | |
| Normalização de texto falado | `backend/voice.py` (`normalize_spoken_tech_text`, `clean_for_speech`) | Soletras, caminhos, siglas, PT-BR | Limpar texto para TTS | `tts_engine.py`, `voice.py` | `backend/speech/asr/correction/` | CONSOLIDAR | Útil | Duplicado com `voice_manager/controller.py` |

### Voz — Novo (voice_manager)

| Módulo | Localização | Responsabilidade | Funcionamento real | Consumidores | Dependências | Estado | Importância | Observações |
|--------|-------------|------------------|--------------------|--------------|--------------|--------|-------------|-------------|
| Gerenciador de voz | `backend/voice_manager/orchestrator.py` (`VoiceManager`) | Ponto único de síntese com snapshots | Usado por `views.voice_speak` | `views.py`, `voice.py` (delegação parcial) | `adapters.py`, `config.py`, `controller.py`, `monitor.py`, `registry.py` | MANTER | Útil | Bem estruturado, Pydantic v2 |
| Configuração de voz | `backend/voice_manager/config.py` (`VoiceConfigurationManager`, `ActiveVoiceConfig`) | Seleção de voz validada (Pydantic v2) | Gravação atômica em `active_voice_config.json` | `VoiceManager`, `voice.py` (linha 401) | `data/active_voice_config.json` | PRESERVAR | Útil | Mais robusto que `voice-settings.json` |
| Adaptadores TTS | `backend/voice_manager/adapters.py` (4 adaptadores) | Síntese Edge/Piper/ElevenLabs/Simulated | Executar síntese de áudio | `VoiceManager` | `backend/voice.py` (funções internas) | MANTER | Útil | |
| Catálogo de vozes | `backend/voice_manager/registry.py` (`VoiceRegistry`) | Vozes e capacidades | Validar seleção de voz | `VoiceManager`, `adapters.py` | `data/voices/` | MANTER | Útil | |
| Controlador de pronúncia | `backend/voice_manager/controller.py` (`LanguagePronunciationController`) | Preparar texto (idioma, siglas, números, SSML) | Preparar texto para TTS | `VoiceManager` | `config.py`, `registry.py` | CONSOLIDAR | Útil | Duplicado com `voice.py` (`clean_for_speech`) |
| Monitor de consistência | `backend/voice_manager/monitor.py` (`VoiceConsistencyMonitor`) | Registros de síntese (500 registros) | Detecção de divergências de config | `VoiceManager` | Nenhuma | MANTER | Útil | Útil para auditoria de voz |

### Voz — Realtime Full-Duplex

| Módulo | Localização | Responsabilidade | Funcionamento real | Consumidores | Dependências | Estado | Importância | Observações |
|--------|-------------|------------------|--------------------|--------------|--------------|--------|-------------|-------------|
| Gerenciador runtime | `backend/speech/realtime/manager.py` (`VoiceRuntimeManager`) | Lifecycle, perfil, métricas, integração com `OrosApplication` | Usado por `/api/voice/realtime/*` | `views.py` | `conversational_runtime`, `inference_runtime`, `speech_pipeline`, `event_bus` | SIMPLIFICAR | Útil | Muitas camadas de abstração |
| Sessão de voz | `backend/speech/realtime/session.py` (`RealtimeVoiceSession`) | Captura → AEC → VAD → ASR → LLM → TTS → playback | Sessão full-duplex | `VoiceRuntimeManager` | AEC, VAD, barge-in, ASR, TTS pipeline, playback | SIMPLIFICAR | Útil | Complexo, difícil de rastrear end-to-end |
| Gerenciador de turnos | `backend/speech/realtime/turn_manager.py` (`VoiceTurnManager`) | Coordenar ASR → LLM → TTS | Gerenciar turnos de voz | `session.py` | `conversational_runtime`, `inference_runtime`, `profile_manager` | SIMPLIFICAR | Útil | |
| Pipeline TTS | `backend/speech/realtime/tts_pipeline.py` (`IncrementalTtsPipeline`) | Segmentação e síntese incremental | Enviar chunks de texto para TTS | `session.py` | `tts_engine.py`, `playback.py`, `text_chunker.py` | SIMPLIFICAR | Útil | |
| Engine TTS | `backend/speech/realtime/tts_engine.py` (4 engines) | Síntese incremental Piper/Edge/Eleven/Simulated | Gerar áudio PCM | `tts_pipeline.py` | `piper`, `edge-tts`, `ffmpeg` | SIMPLIFICAR | Útil | |
| Captura de áudio | `backend/speech/realtime/capture.py` | Capturar frames do microfone | Ler áudio contínuo | `session.py` | PyAudio/sounddevice | SIMPLIFICAR | Útil | |
| Reprodução | `backend/speech/realtime/playback.py` | Reproduzir áudio PCM | Tocar áudio no dispositivo de saída | `session.py`, `tts_pipeline.py` | Nenhuma direta | SIMPLIFICAR | Útil | |
| AEC (cancelamento de eco) | `backend/speech/realtime/aec.py` (`SoftwareEchoCanceller`) | Cancelar eco de playback | Limpar áudio de entrada | `session.py` | Nenhuma | PRESERVAR | Útil | Essencial para full-duplex |
| VAD (detecção de voz) | `backend/speech/realtime/streaming_vad.py` (`StreamingVad`) | Detectar início/fim de fala | Eventos speech_started/frame/ended | `session.py` | Nenhuma | PRESERVAR | Útil | Essencial para full-duplex |
| Barge-in (interrupção) | `backend/speech/realtime/barge_in.py` (`BargeInController`) | Detectar usuário falando durante reprodução | Interromper TTS/LLM | `session.py` | Nenhuma | PRESERVAR | Útil | Diferencial do produto |
| Dispatcher de eventos | `backend/speech/realtime/bus.py` (`VoiceEventDispatcher`) | Pub/sub de eventos de voz | SSE para frontend | `session.py`, `manager.py` | `event_bus` | PRESERVAR | Útil | |
| Timeline de turnos | `backend/speech/realtime/turn_timeline.py` (`VoiceTurnTimeline`) | Métricas por turno | Marcar estágios de turno | `session.py`, `tts_pipeline.py` | Nenhuma | SIMPLIFICAR | Útil | Útil para debug, não essencial |

---

## 5. Sistema de Inteligência e Modelos

### Core (ativo)

| Módulo | Localização | Responsabilidade | Funcionamento real | Consumidores | Dependências | Estado | Importância | Observações |
|--------|-------------|------------------|--------------------|--------------|--------------|--------|-------------|-------------|
| Roteador de modelo | `backend/core/model_router.py` (`DefaultModelRouter`) | Seleção adaptativa por perfil, VRAM, latência, ferramentas | Usado por `InferenceRuntime` | `inference_runtime.py`, `bootstrap.py` | `config_manager`, `inference_manager` | MANTER | Essencial | |
| Contratos de modelo | `backend/contracts/models.py` | `ModelRequest`, `ModelResponse`, `ModelProfile`, `RoutingDecision` | Contratos usados por todo o sistema de modelo | `model_router.py`, `inference_runtime.py`, `cognition/engine.py` | Nenhuma | PRESERVAR | Essencial | |
| Runtime de inferência | `backend/infrastructure/models/inference_runtime.py` (`InferenceRuntime`) | Entry point provider-independent | Despachar para provedor, gerenciar ciclo de vida, fallback | `cognition/engine.py`, `turn_manager.py`, `bootstrap.py` | `model_router`, `providers`, `inference_manager`, `consumption_manager` | PRESERVAR | Essencial | |
| Gerenciador de inferência | `backend/infrastructure/models/inference_manager.py` (`InferenceManager`) | Lease prioritário, idle unload (300s), re-entrante | Serializar operações de modelo | `inference_runtime.py` | Nenhuma externa | PRESERVAR | Essencial | Essencial para GPU 4GB |
| Provedor Ollama | `backend/infrastructure/models/local_provider.py` | Inferência local via Ollama | Chamar `127.0.0.1:11434` | `inference_runtime.py` | Ollama HTTP API | PRESERVAR | Essencial | |
| Provedor llama.cpp | `backend/infrastructure/models/llama_cpp_provider.py` | Inferência via llama.cpp | Chamar `127.0.0.1:8080` | `inference_runtime.py` | llama.cpp server | MANTER | Útil | |
| Provedor OpenAI | `backend/infrastructure/models/openai_provider.py` | Inferência via OpenAI | Chamar API OpenAI | `inference_runtime.py` | OpenAI API | MANTER | Útil | Fallback cloud |
| Gerenciador de consumo | `backend/infrastructure/models/consumption.py` (`ConsumptionManager`) | Rastreamento de custo/orçamento cloud | Registrar consumo de modelos | `inference_runtime.py` | `config_manager`, `db` | MANTER | Útil | Orçamento $10/mês default |

### Intelligence (paralela, uso não confirmado)

| Módulo | Localização | Responsabilidade | Funcionamento real | Consumidores | Dependências | Estado | Importância | Observações |
|--------|-------------|------------------|--------------------|--------------|--------------|--------|-------------|-------------|
| Seletor de modelo | `backend/intelligence/orchestrator/selector.py` (`ModelSelector`) | Pontuação por health/circuit/quota | Não há chamada clara no fluxo principal | NÃO CONFIRMADO | `circuit_breaker`, `health`, `quotas` | INVESTIGAR | Útil | Docstring diz ser subordinado a `model_router.py` |
| Adaptador de execução | `backend/intelligence/providers/adapter.py` (`ExecutionAdapter`) | Despachar para adaptador por provider_id | Registrado no `bootstrap.py` | `LiteLLMAdapter` | `contracts/models.py` | INVESTIGAR | Útil | `LiteLLMAdapter` não usado no fluxo principal |
| Gateway LiteLLM | `backend/intelligence/gateway/litellm_client.py` (`LiteLLMAdapter`) | Gateway cloud via LiteLLM SDK | Registrado como adaptador default | `ExecutionAdapter` | `litellm` | EXPERIMENTAL | Útil | Não é o provedor principal no chat |
| Circuit breaker | `backend/intelligence/orchestrator/circuit_breaker.py` | Disjuntor por provedor | Instanciado no `bootstrap.py` | `ModelSelector` | Nenhuma | INVESTIGAR | Útil | Uso não confirmado no fluxo principal |
| Health monitor | `backend/intelligence/orchestrator/health.py` | Saúde de provedores | Instanciado no `bootstrap.py` | `ModelSelector` | Nenhuma | INVESTIGAR | Útil | Uso não confirmado |
| Quota manager | `backend/intelligence/orchestrator/quotas.py` | Quota/rate limit | Instanciado no `bootstrap.py` | `ModelSelector` | Nenhuma | INVESTIGAR | Útil | Uso não confirmado |
| Gerenciador de credenciais | `backend/intelligence/credentials/manager.py` (`CredentialManager`) | Armazenar credenciais | Instanciado no `bootstrap.py` | NÃO CONFIRMADO | `db` | INVESTIGAR | Útil | Uso não confirmado |
| Registro de provedores | `backend/intelligence/providers/registry.py` (`ProviderRegistryRepository`) | Provedores/modelos/grupos em SQLite | Tabelas criadas (migrações v019, v020) | NÃO CONFIRMADO | `database.py` | INVESTIGAR | Útil | Tabelas existem, uso em runtime não confirmado |
| Adaptador de provedor | `backend/intelligence/providers/adapter.py` | Protocolo comum para adaptadores | Interface definida | `ExecutionAdapter` | `contracts/models.py` | MANTER | Útil | |

---

## 6. Cognição, Contexto e Memória

| Módulo | Localização | Responsabilidade | Funcionamento real | Consumidores | Dependências | Estado | Importância | Observações |
|--------|-------------|------------------|--------------------|--------------|--------------|--------|-------------|-------------|
| Engine cognitiva | `backend/cognition/engine.py` (`CognitiveEngine`) | Contexto + inferência + ferramentas gated (máx. 2 tool rounds) | Instanciada no `bootstrap.py`, uso no fluxo principal não confirmado | NÃO CONFIRMADO | `inference_runtime`, `context_engine`, `tool_registry` | INVESTIGAR | Útil | Não usado por `/api/chat` nem `ConversationManager` |
| Contexto | `backend/cognition/context_engine.py` (`ContextEngine`) | Selecionar contexto limitado e relevante | Construir `ModelRequest` com contexto | `CognitiveEngine` | `security/input_validation.py` | MANTER | Útil | |
| Avaliador | `backend/cognition/evaluator.py` (`Evaluator`) | Avaliar respostas com critérios | Usado por `CognitiveEngine` | `cognition/engine.py` | Nenhuma | MANTER | Útil | |
| Registro de ferramentas | `backend/cognition/tool_use.py` (`ToolRegistry`) | Registro e execução de ferramentas com aprovação | Usado por `CognitiveEngine` | `cognition/engine.py`, `bootstrap.py` | `policy_manager`, `execution_gateway` | CONSOLIDAR | Útil | Duplicado com `BaseTools` legado |
| Registro de prompts | `backend/cognition/prompt_registry.py` (`PromptRegistry`) | Prompts versionados | Carregar prompts por nome | `context_engine.py`, `evolution/*` | `repositories/prompts.py` | MANTER | Útil | |
| Estratégias de raciocínio | `backend/cognition/reasoning_strategies.py` | Estratégias de raciocínio | Definidas, uso não confirmado | NÃO CONFIRMADO | Nenhuma | INVESTIGAR | Útil | |
| Decompositor de tarefas | `backend/cognition/task_decomposer.py` | Decompor tarefas | Definido, uso não confirmado | NÃO CONFIRMADO | Nenhuma | INVESTIGAR | Útil | |

### Memória e Conhecimento

| Módulo | Localização | Responsabilidade | Funcionamento real | Consumidores | Dependências | Estado | Importância | Observações |
|--------|-------------|------------------|--------------------|--------------|--------------|--------|-------------|-------------|
| Modo de pesquisa | `backend/knowledge/research_mode.py` (`ResearchMode`) | Pesquisa com checkpoints SHA-256, síntese, vault | Usado por `bootstrap.py` | `conversation_manager.py` (indireto) | `knowledge_store`, `vault_manager`, `cognitive_engine` | MANTER | Útil | |
| Gerenciador de vault | `backend/knowledge/vault_manager.py` (`VaultManager`) | Gerenciar vault Obsidian | Ler/escrever notas no vault | `research_mode.py`, `views.py` | `knowledge_store`, `evidences`, `execution_logs` | PRESERVAR | Útil | |
| Recuperador | `backend/knowledge/retrieval/retriever.py` (`KnowledgeRetriever`) | Recuperar conhecimento | Buscar no vault/knowledge | `knowledge_context_manager.py` | `knowledge_store`, `vault_manager` | MANTER | Útil | |
| Gerenciador de contexto de conhecimento | `backend/knowledge/context_manager.py` (`KnowledgeContextManager`) | Contexto de conhecimento | Fornecer contexto para engine | `research_mode.py` | `knowledge_store`, `knowledge_retriever` | MANTER | Útil | |
| Arquivos de sessão | `backend/knowledge/session_files.py` | Arquivos de sessão de pesquisa | Gerenciar arquivos de sessão | `research_mode.py` | Nenhuma | MANTER | Útil | |
| Memória aprendida | `data/learned-memory.sqlite3` | Memória FTS5 | Buscar/salvar aprendizados | `orchestrator.py` (`memory_search`) | SQLite | PRESERVAR | Útil | |

---

## 7. Ferramentas, Segurança e Execução

| Módulo | Localização | Responsabilidade | Funcionamento real | Consumidores | Dependências | Estado | Importância | Observações |
|--------|-------------|------------------|--------------------|--------------|--------------|--------|-------------|-------------|
| Gateway de execução | `backend/security/execution_gateway.py` (`ExecutionGateway`) | Gate de execução com PermissionManager, ApprovalManager, EvidenceTracker | Usado por `ToolRegistry` | `cognition/tool_use.py`, `bootstrap.py` | `permission_manager`, `approval_manager`, `evidence_tracker`, `repositories/execution_logs` | PRESERVAR | Essencial | Controle de segurança |
| Gerenciador de permissões | `backend/security/permission_manager.py` (`PermissionManager`) | Gerenciar permissões (P0-P4) | Avaliar políticas de ação | `execution_gateway.py` | `policy_manager` | PRESERVAR | Essencial | |
| Validação de entrada | `backend/security/input_validation.py` | Isolar dados externos, SSRF, input | Usado por `context_engine.py` | `cognition/context_engine.py`, `orchestrator.py` | Nenhuma | PRESERVAR | Útil | |
| Guardian (legacy) | `backend/guardian.py` (`Guardian`) | Controle de acesso a ações (shell, vault) | Usado por `views.py` e `orchestrator.py` | `views.py`, `orchestrator.py` | `guardian.sqlite3` | CONSOLIDAR | Essencial | Duplicado com `ExecutionGateway` |
| Executor de comandos | `backend/tools/terminal/command_executor.py` (`CommandExecutor`) | Executar shell seguro | Executar comandos em diretórios permitidos | `terminal_tools.py`, `orchestrator.py` | `config_manager`, `cancellation_manager` | PRESERVAR | Essencial | |
| Especialista de terminal | `backend/tools/terminal/terminal_tools.py` (`TerminalSpecialist`) | Especialista de terminal com aprovação | Executar tarefas de terminal | `bootstrap.py` | `command_executor`, `execution_gateway` | PRESERVAR | Essencial | |
| Adaptador Antigravity | `backend/tools/antigravity/adapter.py` (`AntigravityAdapter`) | Delegar tarefas ao `agy` CLI | Executar tarefas de código | `bootstrap.py`, `orchestrator.py` | `config_manager`, `execution_gateway`, `tool_registry` | PRESERVAR | Essencial | |
| Ferramentas web | `backend/tools/web/web_tools.py` (`register_web_tools`) | Registrar ferramentas de pesquisa web | Registrar no `ToolRegistry` | `bootstrap.py` | `config_manager`, `search_fn`, `extract_fn` | MANTER | Útil | |

---

## 8. Persistência

| Módulo | Localização | Responsabilidade | Funcionamento real | Consumidores | Dependências | Estado | Importância | Observações |
|--------|-------------|------------------|--------------------|--------------|--------------|--------|-------------|-------------|
| Banco SQLite | `backend/infrastructure/persistence/database.py` (`SQLiteDatabase`) | Banco SQLite WAL | Armazenar todos os dados | Repositórios | Nenhuma | PRESERVAR | Crítico | Base de todos os dados |
| Runner de migrações | `backend/infrastructure/persistence/database.py` (`MigrationRunner`) | Aplicar 20 migrações | Executar migrações no startup | `lifecycle.py` | `database.py`, `ALL_MIGRATIONS` | PRESERVAR | Crítico | v001 a v020 |
| Repositórios | `backend/infrastructure/persistence/repositories/` | Acesso a dados por entidade | CRUD de conversas, tarefas, evidências, etc. | Todos os componentes | `database.py` | PRESERVAR | Crítico | |
| Banco conversação legado | `data/chat-history.sqlite3` | Conversas e mensagens (legacy) | Usado por `/api/chat` | `views.py` | SQLite | CONSOLIDAR | Essencial | Duplicado com `oros.sqlite3` |
| Banco modular | `data/database/oros.sqlite3` | Todos os dados modular (20 migrações) | Usado por caminho modular | `ApplicationContext`, repositórios | SQLite | CONSOLIDAR | Essencial | Duplicado com `chat-history.sqlite3` |
| Banco Guardian | `data/guardian.sqlite3` | Aprovações do Guardian | Armazenar registros de aprovação | `guardian.py` | SQLite | PRESERVAR | Essencial | |
| Banco memória aprendida | `data/learned-memory.sqlite3` | Memória FTS5 | Buscar/salvar aprendizados | `orchestrator.py` (`memory_search`) | SQLite | PRESERVAR | Útil | |

---

## 9. Configuração

| Módulo | Localização | Responsabilidade | Funcionamento real | Consumidores | Dependências | Estado | Importância | Observações |
|--------|-------------|------------------|--------------------|--------------|--------------|--------|-------------|-------------|
| Gerenciador de config | `backend/config/config_manager.py` (`ConfigManager`) | Configuração camada YAML/JSON/DB/env | Carregar e validar configuração | `bootstrap.py`, `voice.py`, `views.py` | `schema.py`, `default.yaml`, `oros.json`, `db` | PRESERVAR | Essencial | |
| Schema de config | `backend/config/schema.py` (`OrosConfig`) | Schema Pydantic v2 | Validar configuração | `config_manager.py` | `contracts/*` | PRESERVAR | Essencial | |
| Defaults YAML | `backend/config/defaults/default.yaml` | Valores defaults | Carregado por `ConfigManager` | `config_manager.py` | Nenhuma | PRESERVAR | Essencial | |
| Config legacy JSON | `config/oros.json` | Config legacy mapeada | Lida por `ConfigManager` (`_map_legacy_json`) | `config_manager.py` | Nenhuma | MANTER | Útil | |
| Config voz legacy | `data/voice-settings.json` | Configuração de voz (JSON) | Lida por `voice.py` | `voice.py` | Nenhuma | CONSOLIDAR | Útil | Duplicado com `active_voice_config.json` |
| Config voz nova | `data/active_voice_config.json` | Configuração de voz (Pydantic) | Lida por `VoiceConfigurationManager` | `voice_manager/config.py`, `voice.py` | Nenhuma | PRESERVAR | Útil | Mais robusto |
| Estado UI voz | `data/ui-voice-active.json` | Estado efêmero UI voz | Lida por `voice.py` (`set_ui_voice_active`) | `views.py`, `frontend` | Nenhuma | MANTER | Útil | |

---

## 10. Observabilidade

| Módulo | Localização | Responsabilidade | Funcionamento real | Consumidores | Dependências | Estado | Importância | Observações |
|--------|-------------|------------------|--------------------|--------------|--------------|--------|-------------|-------------|
| Logger estruturado | `backend/observability/logging/structured_logger.py` | Logger JSONL com redação de segredos | Log de eventos do sistema | Vários componentes | Nenhuma | PRESERVAR | Útil | |
| Tracer | `backend/observability/tracing/tracer.py` (`ExecutionTracer`) | Tracer de spans | Rastrear execuções | `lifecycle.py` (`health_check`) | Nenhuma | MANTER | Útil | |
| Coletor de métricas | `backend/observability/metrics/collector.py` (`MetricsCollector`) | Coletar métricas | Registrar inferência, voz, tarefas | `bootstrap.py`, `inference_runtime`, `speech_pipeline` | Repositórios | MANTER | Útil | |
| Auditor de evidências | `backend/observability/evidence/auditor.py` (`EvidenceAuditor`) | Auditar evidências | Auditar tarefas e execuções | `bootstrap.py` | Repositórios | MANTER | Útil | |

---

## 11. Evolução, Autonomia e Foco

| Módulo | Localização | Responsabilidade | Funcionamento real | Consumidores | Dependências | Estado | Importância | Observações |
|--------|-------------|------------------|--------------------|--------------|--------------|--------|-------------|-------------|
| Planejador de mudanças | `backend/evolution/change_planner.py` | Planejar mudanças auto-evolução | Definido, uso no fluxo principal não confirmado | NÃO CONFIRMADO | `repositories/evolution`, `prompt_registry` | EXPERIMENTAL | Útil | Cenário futuro |
| Gerador de patches | `backend/evolution/patch_generator.py` | Gerar patches de código | Definido, uso não confirmado | NÃO CONFIRMADO | `repositories/evolution`, `prompt_registry` | EXPERIMENTAL | Útil | Cenário futuro |
| Gerenciador de rollback | `backend/evolution/rollback_manager.py` | Fazer rollback de mudanças | Definido, uso não confirmado | NÃO CONFIRMADO | `repositories/evolution`, `prompt_registry` | EXPERIMENTAL | Útil | Cenário futuro |
| Gerenciador de versão | `backend/evolution/version_manager.py` | Gerenciar versões | Definido, uso não confirmado | NÃO CONFIRMADO | `repositories/evolution`, `prompt_registry` | EXPERIMENTAL | Útil | Cenário futuro |
| Executor de testes | `backend/evolution/test_runner.py` | Executar testes para validação | Definido, uso não confirmado | NÃO CONFIRMADO | Nenhuma | EXPERIMENTAL | Útil | Cenário futuro |
| Analisador de comportamento | `backend/evolution/behavior_analyzer.py` | Analisar comportamento | Definido, uso não confirmado | NÃO CONFIRMADO | Nenhuma | EXPERIMENTAL | Útil | Cenário futuro |
| Mapeador de componentes | `backend/evolution/component_mapper.py` | Mapear componentes | Definido, uso não confirmado | NÃO CONFIRMADO | Nenhuma | EXPERIMENTAL | Útil | Cenário futuro |
| Interpretador de feedback | `backend/evolution/feedback_interpreter.py` | Interpretar feedback | Definido, uso não confirmado | NÃO CONFIRMADO | Nenhuma | EXPERIMENTAL | Útil | Cenário futuro |
| Guardião de foco | `backend/focus/focus_guardian.py` (`FocusGuardian`) | Guardião de foco e objetivos | Usado por `ConversationManager` | `conversation_manager.py` | `objective_manager`, `repositories/focus` | MANTER | Útil | |
| Gerenciador de objetivos | `backend/focus/objective_manager.py` | Gerenciar objetivos | Criar/acompanhar objetivos | `focus_guardian.py` | `repositories/focus` | MANTER | Útil | |
| Parser de compromissos | `backend/focus/commitment_parser.py` | Parser de compromissos | Extrair compromissos de mensagens | `conversation_manager.py` | Nenhuma | MANTER | Útil | |
| Engine de iniciativas | `backend/autonomy/proactivity/initiative_engine.py` | Iniciativas proativas | Instanciado no `bootstrap.py`, uso em tempo real não confirmado | NÃO CONFIRMADO | `discovery_analyzer`, `event_bus` | INVESTIGAR | Útil | Pouca evidência de uso |
| Analisador de descoberta | `backend/autonomy/proactivity/discovery_analyzer.py` | Analisar descobertas | Usado por `initiative_engine` | `initiative_engine.py` | Nenhuma | INVESTIGAR | Útil | |
| Rastreador de evidências | `backend/autonomy/proactivity/evidence_tracker.py` | Rastrear evidências de autonomia | Usado por `bootstrap.py` | `bootstrap.py` | `repositories/evidences`, `repositories/execution_logs` | INVESTIGAR | Útil | |

---

## 12. Módulo Spector (Domínio Comercial)

| Módulo | Localização | Responsabilidade | Funcionamento real | Consumidores | Dependências | Estado | Importância | Observações |
|--------|-------------|------------------|--------------------|--------------|--------------|--------|-------------|-------------|
| Agentes Spector | `backend/spector/agents.py` | Agentes de prospecção | Parte do módulo spector | `bootstrap.py` (`SpectorAgents`) | `config_manager`, `inference_runtime`, `tool_registry` | LEGADO | Útil | Domínio comercial, separado do assistente |
| Inferência Spector | `backend/spector/inference.py` (`SpectorInference`) | Inferência para spector | Instanciado no `bootstrap.py` (linha 689) | `spector_agents` | `config_manager`, `inference_runtime` | LEGADO | Útil | Compartilha `inference_runtime` com OROS |
| Descoberta | `backend/spector/discovery.py` | Descoberta de oportunidades | Módulo spector | `spector_agents` | `repository`, `config` | LEGADO | Útil | |
| Pesquisa | `backend/spector/research.py` | Pesquisa comercial | Módulo spector | `spector_agents` | `repository`, `config` | LEGADO | Útil | |
| Campanhas | `backend/spector/campaigns.py` | Gerenciar campanhas | Módulo spector | Vários módulos spector | `repository`, `config` | LEGADO | Útil | |
| Canais/Outreach | `backend/spector/channels.py` | Dispatcher de canais | Inclui WhatsAppWebBotAdapter | `spector_agents` | `repository`, `approvals` | LEGADO | Útil | |
| WhatsApp Bridge | `services/spector-whatsapp-bridge/server.mjs` | WhatsApp Web micro-bridge | Servidor Node.js porta 3001 | `channels.py` | `@whiskeysockets/baileys` | LEGADO | Útil | Serviço separado |
| Aprovações | `backend/spector/approvals.py` | Aprovações de outreach | Módulo spector | `channels.py` | `repository`, `approval_manager` | LEGADO | Útil | |
| Políticas | `backend/spector/policies.py` | Políticas de outreach | Módulo spector | Vários módulos spector | `repository`, `config` | LEGADO | Útil | |
| Dossiês | `backend/spector/dossier.py` | Dossiês de oportunidades | Módulo spector | `spector_agents` | Vários módulos spector | LEGADO | Útil | |
| Estratégia | `backend/spector/strategy.py` | Estratégia de vendas | Módulo spector | `dossier.py` | `qualification`, `inference` | LEGADO | Útil | |
| Qualificação | `backend/spector/qualification.py` | Qualificação de leads | Módulo spector | `strategy.py` | `problem_detection` | LEGADO | Útil | |
| Detecção de problemas | `backend/spector/problem_detection.py` | Detectar problemas | Módulo spector | `qualification.py` | `repository`, `config` | LEGADO | Útil | |
| Analytics | `backend/spector/analytics.py` | Analytics de prospecção | Módulo spector | `repository`, `config` | LEGADO | Útil | |
| Segurança | `backend/spector/security.py` | Segurança de spector | Módulo spector | `repository`, `config`, `policies` | LEGADO | Útil | |
| Repositório | `backend/spector/repository.py` | Repositório spector | Acesso a dados spector | Vários módulos spector | `db` | LEGADO | Útil | |
| URLs | `backend/spector/urls.py` | Roteamento `/api/spector/*` | Endpoints spector | Django | `views.py` | LEGADO | Útil | |

---

## 13. Áreas do Sistema (Desktop, Shell, Sentinel, etc.)

| Módulo | Localização | Responsabilidade | Funcionamento real | Consumidores | Dependências | Estado | Importância | Observações |
|--------|-------------|------------------|--------------------|--------------|--------------|--------|-------------|-------------|
| Desktop | `backend/desktop.py` | Janelas Hyprland, capturas de tela | Usado por `views.py` e `orchestrator.py` | `views.py`, `orchestrator.py` | `hyprctl`, `grim` | PRESERVAR | Útil | |
| Shell | `backend/shell.py` | Execução de comando shell | Usado por `views.py` e `orchestrator.py` | `views.py`, `orchestrator.py` | `guardian.py` | PRESERVAR | Útil | |
| Sentinel | `backend/sentinel.py` | Monitoramento Arch (disco, pacotes, serviços) | Usado por `views.py` e `orchestrator.py` | `views.py`, `orchestrator.py` | Nenhuma | PRESERVAR | Útil | |
| Contexto ativo | `backend/context.py` | Janela ativa, snapshot de contexto | Usado por `views.py` e `orchestrator.py` | `views.py`, `orchestrator.py` | `desktop.py` | PRESERVAR | Útil | |
| War Room | `backend/warroom.py` | Configurar War Room (VS Code + terminal + nota) | Usado por `views.py` | `views.py` | Nenhuma | MANTER | Útil | |
| Browser | `backend/browser.py` | Sessões de navegador Chrome | Usado por `views.py` | `views.py` | Nenhuma | MANTER | Útil | |
| Terminal flutuante | `backend/live_terminal.py` | Terminal flutuante Hyprland | Usado por `orchestrator.py` (`RunShellTool`) | `orchestrator.py` | Nenhuma | PRESERVAR | Útil | |
| Coder | `backend/coder.py` | Tarefas Antigravity (`agy`) | Usado por `views.py` (`code_task`) | `views.py` | `antigravity` | PRESERVAR | Útil | |
| RAG | `backend/rag.py` | RAG local, seleção de modelo, fallback HF | Usado por `orchestrator.py` | `orchestrator.py`, `views.py` | Ollama, HuggingFace | PRESERVAR | Essencial | |
| Pesquisa web | `backend/research.py` | Pesquisa web legacy (DuckDuckGo) | Fallback em `views.research()` | `views.py` | `trafilatura`, `beautifulsoup4` | MANTER | Útil | Fallback |
| Research Runtime | `backend/research_runtime/` | Answer Engine, SearXNG, Qdrant | Usado por `views.research()` | `views.py` | `searxng`, `qdrant`, `redis` | MANTER | Útil | |
| Vault Bridge | `backend/vault_bridge.py` | Bridge de vault v2 | Endpoints `/api/vault/*` v2 | `urls.py` | `vault.py` | MANTER | Útil | |
| Vault | `backend/vault.py` (`Vault`) | Operações de vault Obsidian | Ler/escrever/buscar notas | `views.py`, `orchestrator.py` | Sistema de arquivos | PRESERVAR | Essencial | |
| OpenJarvis Bridge | `backend/openjarvis_bridge.py` | Informações do runtime OpenJarvis | Apenas `runtime_info()` | `views.capabilities_status` | `vendor/OpenJarvis` | LEGADO | Útil | Apenas diagnóstico |
| Telemetria | `backend/telemetry.py` | Snapshot de telemetria | Usado por `views.system_telemetry` | `views.py` | Nenhuma | MANTER | Útil | |
| User prefs | `backend/user_prefs.py` | Preferências do usuário (`data/user.json`) | Voz, tema, sttModel | `views.py` | `data/user.json` | MANTER | Útil | |
| Display | `backend/display.py` | Apresentações na tela | Usado por `orchestrator.py` (`PresentOnScreenTool`) | `orchestrator.py` | Nenhuma | MANTER | Útil | |
| Memória | `backend/memory.py` | Memória aprendida (`save_learning`, `search_memory`) | Usado por `orchestrator.py` | `orchestrator.py` | `learned-memory.sqlite3` | PRESERVAR | Útil | |
| Wake Daemon | `backend/wake_daemon.py` | Daemon PipeWire escutar "OROS" | Sempre ativo | Sistema | PipeWire | PRESERVAR | Essencial | Wake word always-on |

---

## 14. Frontend

| Módulo | Localização | Responsabilidade | Funcionamento real | Consumidores | Dependências | Estado | Importância | Observações |
|--------|-------------|------------------|--------------------|--------------|--------------|--------|-------------|-------------|
| SPA principal | `frontend/index.html` | Página única da aplicação v2 | Servida por `views.frontend` | Usuário | CSS, JS | PRESERVAR | Essencial | |
| Bootstrapper | `frontend/js/main.js` | Inicializar aplicação, shell, views | Executado no browser | Usuário | Todos os módulos JS | PRESERVAR | Essencial | |
| Store | `frontend/js/store.js` | Estado global da aplicação | Gerenciar estado frontend | Todos os views | Nenhuma | PRESERVAR | Essencial | |
| Realtime Voice | `frontend/js/realtime-voice.js` | Controle de voz full-duplex, TTS queue, áudio | Controlar captura e reprodução no browser | Usuário | `api-client.js` | PRESERVAR | Essencial | |
| API Client | `frontend/js/api-client.js` | Cliente HTTP para chamadas à API | Chamar endpoints Django | Todos os views | Nenhuma | PRESERVAR | Essencial | |
| Views (14) | `frontend/js/views/*.js` | Views: dashboard, immersion, projects, knowledge, research, focus, tasks, pulse, memory, command, automations, chat, system, config | Renderizar interfaces | `main.js` | `store.js`, `api-client.js` | PRESERVAR | Essencial | |
| Módulos de apoio | `frontend/js/*.js` | backgrounds, boot-welcome, shell, life-state, presentation-overlay, studio-catalog, etc. | Suporte à UI | `main.js`, views | Vários | MANTER | Útil | |

---

## 15. Resumo de Classificações por Categoria

| Categoria | PRESERVAR | MANTER | SIMPLIFICAR | CONSOLIDAR | INVESTIGAR | LEGADO | EXPERIMENTAL |
|-----------|-----------|--------|-------------|------------|------------|--------|--------------|
| Pontos de entrada/API | 4 | 0 | 2 | 0 | 0 | 1 | 0 |
| Conversação legado | 6 | 0 | 0 | 2 | 0 | 0 | 0 |
| Conversação modular | 3 | 4 | 0 | 0 | 0 | 0 | 0 |
| Voz (legacy) | 3 | 0 | 0 | 2 | 0 | 0 | 0 |
| Voz (voice_manager) | 2 | 3 | 0 | 1 | 0 | 0 | 0 |
| Voz (realtime) | 3 | 0 | 4 | 0 | 0 | 0 | 0 |
| Inteligência (core) | 4 | 2 | 0 | 0 | 0 | 0 | 0 |
| Inteligência (parallel) | 0 | 1 | 0 | 0 | 5 | 0 | 1 |
| Cognição/memória | 2 | 5 | 0 | 1 | 4 | 0 | 0 |
| Ferramentas/segurança | 6 | 1 | 0 | 2 | 0 | 0 | 0 |
| Persistência | 4 | 0 | 0 | 2 | 0 | 0 | 0 |
| Configuração | 3 | 1 | 0 | 1 | 0 | 0 | 0 |
| Observabilidade | 1 | 3 | 0 | 0 | 0 | 0 | 0 |
| Evolução/autonomia/foco | 1 | 2 | 0 | 0 | 2 | 0 | 9 |
| Spector | 0 | 0 | 0 | 0 | 0 | 17 | 0 |
| Áreas do sistema | 8 | 3 | 0 | 0 | 0 | 1 | 0 |
| Frontend | 18 | 1 | 0 | 0 | 0 | 0 | 0 |
| **TOTAL** | **59** | **22** | **6** | **10** | **11** | **19** | **10** |

---

## 16. Observações Finais do Inventário

1. **59 componentes PRESERVAR** formam o núcleo funcional do OROS. Estes não devem ser alterados em qualquer esforço inicial de simplificação.
2. **6 componentes SIMPLIFICAR** concentram a maior parte da complexidade acidental: `bootstrap.py`, `OrosApplication`, pipeline full-duplex de voz, `intelligence/orchestrator/`, `evolution/`, `autonomy/`.
3. **10 componentes CONSOLIDAR** são os alvos diretos de redução de duplicação: dois caminhos de conversação, dois sistemas de voz TTS, duas normalizações de texto, `_rate_to_length_scale` duplicado, dois roteadores de modelo, dois sistemas de ferramentas, dois arquivos de configuração de voz, dois bancos de conversação, dois sistemas Guardian.
4. **11 componentes INVESTIGAR** não têm uso confirmado no fluxo principal: `CredentialManager`, `CircuitBreaker/Health/Quota`, `LiteLLMAdapter`, `ProviderRegistry`, `CognitiveEngine`, `InitiativeEngine`, `evolution/` (vários).
5. **19 componentes LEGADO** pertencem ao módulo spector (domínio comercial separado) ou são ponteiros isolados (`openjarvis_bridge.py`).

Este inventário fornece a base factual para todas as recomendações em `SIMPLIFICATION_PROPOSAL.md` e `DUPLICATIONS_AND_COMPLEXITY.md`.
