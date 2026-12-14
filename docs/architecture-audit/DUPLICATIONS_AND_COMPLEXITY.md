# Duplicações e Complexidade — O.R.O.S.

**Data da auditoria:** 11 de dezembro de 2026  
**Base:** Análise direta do código-fonte. Todas as duplicações listadas possuem referências a arquivos, classes e funções reais.

---

## D1 — Dois Caminhos de Conversação (Alta)

### Primeira implementação
- **Onde:** `run_orchestrator()` em `backend/orchestrator.py`
- **Usado por:** `POST /api/chat` e `POST /api/chat/stream` em `backend/views.py`
- **Responsabilidade:** Orquestra turno completo: normalização, grounding, seleção de ferramentas, prompt XML, chamada OpenJarvis + Ollama, execução de ferramentas, resposta polida, persistência em `chat-history.sqlite3`.

### Segunda implementação
- **Onde:** `ConversationManager.handle_message()` em `backend/runtime/conversation/conversation_manager.py`
- **Usado por:** `POST /api/runtime/message` em `backend/views.py`
- **Responsabilidade:** Manipula mensagens imediatas, gatilhos determinísticos, controle de tarefas, compromissos de foco, submissão de tarefas ao `BackgroundExecutionRuntime`, persistência em `oros.sqlite3`.

### Qual é realmente utilizada
Ambas. O frontend utiliza `/api/chat` como ponto principal; `/api/runtime/message` é um caminho paralelo ativo.

### Justificativa técnica para manter ambas
**NÃO CONFIRMADA.** O caminho modular parece ser uma reescrita em andamento, mas não substituiu o legacy. Não há documentação no repositório explicando por que ambos devem coexistir permanentemente.

### Possibilidade de consolidação
**Sim.** Unificar em um único ponto de entrada que delegue para handlers específicos (texto, voz, tarefas background). O `ConversationManager` poderia absorver a lógica de `_run_chat_turn()` ou vice-versa, com um único banco de conversação.

### Custo da complexidade
- Dois bancos de conversação não sincronizados (`chat-history.sqlite3` e `oros.sqlite3`)
- Um usuário que inicia conversa em um caminho não pode continuar no outro
- Dupla manutenção de lógica de conversação (grounding, prompts, persistência)
- Frontend precisa conhecer dois endpoints para a mesma função

---

## D2 — Dois Sistemas de Voz (TTS/STT) (Alta)

### Primeira implementação (Legado)
- **Onde:** `backend/voice.py` + `backend/speech/pipeline/speech_pipeline.py`
- **Funções:** `transcribe_audio()`, `synthesize_speech_detailed()`, `synthesize_speech_with_mime()`, `synthesize_speech()`, `_run_edge_tts_sync()`, `_synthesize_piper_local()`, `_synthesize_elevenlabs()`
- **Config:** `data/voice-settings.json` (JSON simples)
- **Usado por:** `/api/voice/transcribe`, `/api/voice/speak`, `/api/voice/speak/stream`

### Segunda implementação (Novo)
- **Onde:** `backend/voice_manager/orchestrator.py` (`VoiceManager.synthesize()`), `backend/voice_manager/adapters.py` (4 adaptadores), `backend/voice_manager/config.py` (`VoiceConfigurationManager`)
- **Config:** `data/active_voice_config.json` (Pydantic v2, gravação atômica)
- **Usado por:** `/api/voice/config`, `/api/voice/speak` (via `get_voice_manager()`), `voice_speak_stream`

### Qual é realmente utilizada
Ambas. `views.voice_speak` usa `get_voice_manager().synthesize()`; `views.voice_transcribe` usa `voice.py`/`SpeechPipeline`. Há sobreposição de funcionalidade (ambos fazem TTS).

### Justificativa técnica para manter ambas
**NÃO CONFIRMADA.** Parece ser uma migração parcial em andamento: `voice.py` ainda chama `get_voice_configuration_manager()` internamente (linha 401-407), sugerindo que o novo sistema já está sendo absorvido parcialmente, mas sem remoção do antigo.

### Possibilidade de consolidação
**Sim.** Manter `voice_manager/` como único gerenciador de TTS e adaptar `voice.py` para delegar síntese a ele. O `SpeechPipeline` (STT) pode permanecer como componente de transcrição, mas a configuração de voz deve ser única.

### Custo da complexidade
- Dois arquivos de configuração de voz que podem ficar divergentes
- Dupla lógica de seleção de provedor TTS (Edge/Piper/ElevenLabs)
- Dois sistemas de normalização de texto para fala: `clean_for_speech()` em `voice.py` (linha 947) e `LanguagePronunciationController.prepare()` em `voice_manager/controller.py` (linha 40)
- Função `_rate_to_length_scale()` duplicada: `voice.py` linha 1045 e `speech/realtime/tts_engine.py` linha 30

---

## D3 — Dois Roteadores de Modelo (Média)

### Primeira implementação
- **Onde:** `DefaultModelRouter` em `backend/core/model_router.py`
- **Métodos:** `select_profile()`, `resolve_model_name()`, `route()`
- **Usado por:** `InferenceRuntime` em `backend/infrastructure/models/inference_runtime.py` (via `bootstrap.py`)

### Segunda implementação
- **Onde:** `ModelSelector` em `backend/intelligence/orchestrator/selector.py`
- **Método:** `select()` — pontuação por health, circuit breaker, quota
- **Docstring própria:** "O router continua sendo o único a tomar a decisão final; este módulo apenas pontua e filtra candidatos"
- **Usado por:** Não há chamada direta clara no fluxo principal de chat

### Qual é realmente utilizada
`DefaultModelRouter` é usada ativamente no `InferenceRuntime._prepare_and_route()`. `ModelSelector` não tem chamada direta identificada no caminho de conversação principal.

### Justificativa técnica para manter ambas
**NÃO CONFIRMADA.** O `ModelSelector` parece ser uma camada de pontuação paralela que não afeta a decisão final atual. Seu próprio docstring admite ser subordinado ao `model_router.py`.

### Possibilidade de consolidação
**Sim.** Integrar a lógica de health/circuit/quota do `ModelSelector` diretamente no `DefaultModelRouter` (ou no `InferenceRuntime`), ou remover `ModelSelector` se não for usado.

### Custo da complexidade
- Dois componentes tomando decisões semelhantes sobre qual modelo usar
- Código morto ou subutilizado em `intelligence/orchestrator/`
- Dificuldade para rastrear qual componente decidiu o modelo em uma chamada específica

---

## D4 — Dois Bancos de Conversação (Média)

### Primeira implementação
- **Onde:** `data/chat-history.sqlite3`
- **Tabelas:** `conversations`, `messages`
- **Usado por:** `_run_chat_turn()` e `chat()`/`chat_stream()` em `backend/views.py`

### Segunda implementação
- **Onde:** `data/database/oros.sqlite3` (20 migrações)
- **Tabelas:** conversas, tarefas, evidências, eventos, foco, evolução, conhecimento, etc.
- **Usado por:** `ConversationManager` e `BackgroundExecutionRuntime` (via `ApplicationContext`)

### Qual é realmente utilizada
Ambas, por endpoints diferentes.

### Possibilidade de consolidação
**Sim,** mas requer migração de dados e mudança nos dois endpoints (`chat()` e `runtime_message()`).

### Custo da complexidade
- Estado de conversação duplicado e não sincronizado
- Dupla lógica de persistência de mensagens

---

## D5 — Dois Arquivos de Configuração de Voz (Média)

### Primeira implementação
- **Onde:** `data/voice-settings.json`
- **Lido por:** `load_voice_config()` e `save_voice_config()` em `backend/voice.py`

### Segunda implementação
- **Onde:** `data/active_voice_config.json`
- **Lido por:** `VoiceConfigurationManager` em `backend/voice_manager/config.py`

### Qual é realmente utilizada
Ambas. `save_voice_config()` em `voice.py` escreve no JSON legacy E chama `get_voice_configuration_manager().update_selection()` (linha 401-407 de `voice.py`), escrevendo também no novo arquivo.

### Possibilidade de consolidação
**Sim.** Usar apenas `active_voice_config.json` (Pydantic v2, mais robusto, com validação e gravação atômica).

---

## D6 — JEV Não Existe (Lacuna de Documentação)

Busca por `JEV`, `jev`, `jeV` em todos os arquivos `.py` do repositório retornou **zero resultados**. O componente "JEV" mencionado no escopo desta auditoria (interpretação de intenções) **não está implementado** em nenhum arquivo.

As responsabilidades que um "JEV" poderia ter são distribuídas por:
- `select_tools_for_query()` em `backend/orchestrator.py` (regras baseadas em palavras-chave)
- `ConversationManager._match_trigger()` e `_handle_task_control()` em `conversation_manager.py` (regras determinísticas por palavra-chave/regex)
- `VoiceTurnManager` (confirmação de baixa confiança, gatilhos, notícias na tela)

Não há evidência de um componente dedicado chamado JEV. Não é duplicação — é uma lacuna entre o escopo da auditoria e a realidade do código.

---

## D7 — Módulo Spector Acoplado ao Assistente Pessoal (Média)

### Onde
- **Onde:** `backend/spector/` (agentes, campanhas, canais, aprovações, políticas, dossiês, estratégia, pesquisa, discovery, qualificação, analytics, security)
- **Bridge:** `services/spector-whatsapp-bridge/server.mjs` (Node.js + Baileys)
- **Integração no core:** `SpectorInference(config_manager, inference_runtime)` instanciado em `backend/app/bootstrap.py` (linha 689)

### Problema
Um módulo comercial de prospecção (CRM/outreach/Whatsapp) está acoplado ao mesmo repositório e mesmo processo do assistente pessoal local-first. Compartilha `inference_runtime`, `event_bus`, `config_manager` e `db`.

### Custo da complexidade
- Superfície de manutenção ampliada para um domínio diferente (vendas vs assistente pessoal)
- Risco de regressão no assistente pessoal ao modificar código do spector
- Dependências do spector (Baileys, WhatsApp) afetam o build/deploy do OROS

---

## D8 — Três Camadas de Pipeline de Voz (Média)

### Sobreposição
1. `backend/voice.py` — endpoints simples de transcrição e síntese
2. `backend/voice_manager/` — gerenciador de voz com snapshots e adaptadores
3. `backend/speech/realtime/` — pipeline full-duplex com captura, AEC, VAD, ASR, LLM, TTS, playback

### Problema
Não há unificação clara de responsabilidades. Cada camada tem sua própria lógica de TTS, STT e configuração.

---

## D9 — Duplicação de Sistemas de Ferramentas (Média)

### Primeira implementação (Legado)
- **Onde:** `build_oros_tools()` em `backend/orchestrator.py`
- **Classes:** `BaseTool` subclasses (GetCurrentTimeTool, ListProjectsTool, VaultReadOrSearchTool, VaultWriteTool, DesktopContextTool, SystemHealthTool, RunShellTool, WebSearchTool, OpenOrFocusTool, AntigravityCoderTool, MemorySearchTool, SaveLearningTool, PresentOnScreenTool)
- **Gate:** `_guardian_gate()` inline em `run_orchestrator()`

### Segunda implementação (Modular)
- **Onde:** `ToolRegistry` em `backend/cognition/tool_use.py`, `ExecutionGateway` em `backend/security/execution_gateway.py`
- **Registro:** `register_web_tools()`, `register_terminal_tools()`, `register_antigravity_tools()` em `bootstrap.py`
- **Gate:** `ExecutionGateway` + `PermissionManager` + `ApprovalManager`

### Qual é usada
Ambas coexistem. O caminho legacy usa `BaseTools`; o caminho modular/cognição usa `ToolRegistry`.

---

## D10 — Guardián Duplo (Média)

### Primeira implementação
- **Onde:** `Guardian` em `backend/guardian.py`
- **Usado por:** `backend/views.py` (termina_run, desktop_open, vault_note) e `backend/orchestrator.py` (`_guardian_gate`)

### Segunda implementação
- **Onde:** `PermissionManager` + `ExecutionGateway` em `backend/security/`
- **Usado por:** `ToolRegistry` e `CognitiveEngine`

### Problema
Dois sistemas de controle de acesso para ações semelhantes (shell, vault, etc.) com lógicas potencialmente divergentes.

---

## D11 — Complexidade Sem Benefício Comprovado

### 1. `backend/app/bootstrap.py` — Container monolítico de DI (~80 objetos)

**Arquivo:** `backend/app/bootstrap.py`, função `create_application()` (linhas 419-878)

**Complexidade:** Monta ~80 objetos em uma única função, com ~70 parâmetros passados para `OrosApplication`. Difícil de rastrear qual dependência é realmente necessária para cada fluxo.

**Benefício atual:** Centraliza a criação de todas as dependências.

**Custo:** Alterar um componente exige entender todo o container. Altamente acoplado. Difícil de testar unidades isoladas.

**NÃO CONFIRMADO:** Se todos os ~80 objetos são realmente usados no fluxo de execução típico (chat simples por texto).

### 2. `OrosApplication` — God Object de ciclo de vida

**Arquivo:** `backend/app/lifecycle.py`, classe `OrosApplication` (linhas 58-256)

**Complexidade:** Recebe ~45 parâmetros no construtor, agregando todos os componentes do sistema (spector, evolution, knowledge, voice, tools, etc.).

**Benefício atual:** Único ponto de start/stop/health.

**Custo:** Qualquer mudança em qualquer subsistema pode exigir modificar a assinatura do construtor. Viola o princípio de responsabilidade única.

### 3. `backend/intelligence/orchestrator/` — Componentes subordinados sem uso claro

**Arquivos:** `circuit_breaker.py`, `health.py`, `quotas.py`, `selector.py`

**Complexidade:** Circuit breaker, health monitor, quota manager e model selector instanciados no `bootstrap.py` (linhas 476-481) e anexados ao `model_router`.

**Benefício atual:** NÃO CONFIRMADO. O `model_router.py` tem seu próprio método `is_provider_available()` que consulta esses componentes, mas não há evidência de que eles bloqueiem ou alterem decisões no fluxo principal de chat.

**Custo:** Código adicional para manter, testar e documentar sem benefício comprovado no fluxo atual.

### 4. `backend/evolution/` — Auto-evolução supervisionada sem uso no fluxo principal

**Arquivos:** `change_planner.py`, `patch_generator.py`, `rollback_manager.py`, `version_manager.py`, `test_runner.py`, `behavior_analyzer.py`, `component_mapper.py`, `feedback_interpreter.py`

**Complexidade:** Sistema completo de auto-evolução com planejamento, geração de patches, rollback, versionamento e teste automático.

**Benefício atual:** NÃO CONFIRMADO. Não há evidência de que seja invocado no fluxo de conversação ou execução de ferramentas do OROS. Parece ser um sistema projetado para cenários futuros.

**Custo:** ~9 arquivos de complexidade significativa que não participam do fluxo principal.

### 5. `backend/autonomy/` — Proatividade e descoberta de iniciativas

**Arquivos:** `initiative_engine.py`, `discovery_analyzer.py`, `evidence_tracker.py`, `permission_resolver.py`, `approval_manager.py`

**Complexidade:** Engine de iniciativas proativas, analisador de descoberta, rastreador de evidências.

**Benefício atual:** NÃO CONFIRMADO. A `ConversationManager` registra apenas um gatilho (`system_diagnostics`). Não há evidência de que a `InitiativeEngine` seja invocada automaticamente durante conversas.

**Custo:** Componentes de autonomia que consomem recursos e complexidade sem uso claro no tempo de execução típico.

### 6. Pipeline de voz full-duplex vs. endpoints simples

**Arquivos:** `backend/speech/realtime/` (manager, session, turn_manager, tts_pipeline, tts_engine, aec, barge_in, streaming_vad, etc.)

**Complexidade:** Pipeline completo com captura, AEC, VAD, barge-in, ASR streaming, LLM streaming, TTS incremental, playback, timeline de turnos, eventos SSE.

**Benefício atual:** Funcional para modo imersivo de voz.

**Custo:** Múltiplas camadas de abstração (protocols, dispatchers, tokens de cancelamento, generation IDs) que aumentam a dificuldade de rastrear uma única operação de voz.

---

## D12 — Dependências Circulares ou Altamente Acopladas

### Não há dependências circulares confirmadas
Não foi detectado import circular direto no código analisado. O `core/` é projetado para não importar `sqlite3` ou `backend.infrastructure.*` diretamente (Protocolo DI apenas — conforme `PROJECT_CONTEXT.md` invariante #3).

### Acoplamento elevado identificado

| Componente | Acopla-se a | Gravidade |
|------------|-------------|-----------|
| `bootstrap.py` | Quase todo o sistema (~80 objetos) | Crítica |
| `OrosApplication` | Todos os subsistemas | Crítica |
| `views.py` | Caminho legacy + modular + spector + vault + guardian + voice | Alta |
| `InferenceRuntime` | `model_router`, `provider_pool`, `inference_manager`, `consumption_manager` | Alta |
| `VoiceRuntimeManager` | `conversational_runtime`, `inference_runtime`, `speech_pipeline`, `event_bus`, `metrics` | Alta |
| `ConversationManager` | `background_runtime`, `planning_engine`, `focus_guardian`, `notification_manager`, `response_handler` | Alta |

### Componentes intermediários (apenas encaminham chamadas)

| Componente | O que faz | Justificativa |
|------------|-----------|---------------|
| `ModelSelector` | Pontua provedores; `model_router` toma decisão final | NÃO CONFIRMADO se adiciona valor além do router |
| `CircuitBreaker` / `HealthMonitor` / `QuotaManager` | Consultados por `is_provider_available()` | NÃO CONFIRMADO se afetam decisões reais |
| `ExecutionAdapter` | Despacha para adaptador registrado | Útil para abstrair provedores, mas `LiteLLMAdapter` não é usado no fluxo principal |

---

## D13 — Complexidade na Comunicação Frontend-Backend

- Dois endpoints de chat (`/api/chat` e `/api/runtime/message`) retornam estruturas diferentes
- Dois sistemas de eventos (SSE legado em `chat_stream` + EventBus modular + VoiceEventDispatcher)
- Dois bancos de estado que o frontend não consegue unificar

---

**Próximo documento:** `PRESERVE_AND_CONSOLIDATE.md` — Componentes que devem ser preservados, a simplificar, possibilidades de consolidação e riscos de alterações.
