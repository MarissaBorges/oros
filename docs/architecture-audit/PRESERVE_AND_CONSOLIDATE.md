# Preservar e Consolidar — O.R.O.S.

**Data da auditoria:** 11 de dezembro de 2026  
**Base:** Análise direta do código-fonte. Todas as classificações possuem referências a arquivos, classes e funções reais.

---

## 1. Componentes Protegidos — PRESERVAR

Estes componentes apresentam funcionamento consistente e responsabilidade importante. Não devem ser reescritos ou substituídos sem justificativa muito forte.

| # | Componente | Arquivo(s) | O que faz | Por que preservar | Dependências a preservar | Risco de modificação |
|---|------------|------------|-----------|-------------------|--------------------------|----------------------|
| P1 | Fluxo de conversação texto (`/api/chat`) | `backend/orchestrator.py` (`run_orchestrator`), `backend/views.py` (`chat`, `chat_stream`) | Ponto principal de interação do usuário por texto. Estável e funcional. | É a interface conversacional principal do OROS. Reescrita quebraria a experiência do usuário. | `openjarvis` (vendored), `backend/rag.py` (modelo Ollama), `backend/guardian.py` (gate), `data/chat-history.sqlite3` | Alta — alterar pode quebrar a principal interface do produto |
| P2 | Seleção de modelo Ollama (`select_best_chat_model`) | `backend/rag.py` | Escolhe o melhor modelo dentre os instalados no Ollama. | Funciona com modelos locais 3B/4B em 4GB VRAM. Já está calibrado para o hardware alvo. | `backend/orchestrator.py`, `backend/views.py` | Média — alterar pode afetar qualidade de resposta |
| P3 | Pipeline STT/TTS legado | `backend/voice.py`, `backend/speech/pipeline/speech_pipeline.py` | Transcrição (Faster-Whisper) e síntese (Edge/Piper/ElevenLabs) cross-browser. | Funciona com navegadores Zen/Firefox/Chrome. Voices verificadas ao vivo. | `faster-whisper`, `edge-tts`, `piper-tts`, `data/voice-settings.json`, `data/voices/` | Alta — é o principal canal de voz do produto |
| P4 | Inferência com ciclo de vida (unload/idle) | `backend/infrastructure/models/inference_runtime.py`, `backend/infrastructure/models/inference_manager.py` | Serialização de inferência, lease por prioridade, idle unload (300s), fallback de modelo. | Essencial para GPU de 4GB VRAM (GTX 1650). Evita estouro de memória. | `backend/core/model_router.py`, `backend/infrastructure/models/*_provider.py` | Alta — alterar pode causar OOM na GPU |
| P5 | SQLite + migrações + repositórios | `backend/infrastructure/persistence/database.py`, `backend/infrastructure/persistence/repositories/`, migrações v001-v020 | Persistência estável com WAL + FTS5. | Base de dados de todo o sistema. Migrações versionadas. | Todos os componentes que persistem dados | Crítica — corromper o banco destrói dados do usuário |
| P6 | Execution Gateway / Guardian | `backend/security/execution_gateway.py`, `backend/guardian.py` | Controle de segurança de ações destrutivas (shell, vault, código). | Já resolveu problemas reais de segurança. Aprovação explícita para risco P3/P4. | `backend/security/permission_manager.py`, `backend/autonomy/permissions/approval_manager.py` | Alta — alterar pode expor comandos perigosos |
| P7 | CommandExecutor + Antigravity | `backend/tools/terminal/command_executor.py`, `backend/tools/antigravity/adapter.py` | Execução de shell segura e delegação de código ao `agy`. | Funcionalidade principal de automação do OROS. | `backend/security/execution_gateway.py`, `backend/tools/terminal/terminal_tools.py` | Média — alterar pode quebrar execução de tarefas |
| P8 | EventBus | `backend/core/event_bus.py` | Barramento de eventos interno. | Comunicação desacoplada entre componentes. | `backend/core/application_context.py` | Baixa — substituível, mas funcional |
| P9 | ConfigManager + schema | `backend/config/config_manager.py`, `backend/config/schema.py` | Configuração camada YAML/JSON/DB/env com atomic reload. | Configuração centralizada e validada (Pydantic v2). | `backend/config/defaults/default.yaml`, `config/oros.json` | Média — alterar pode quebrar inicialização |

---

## 2. Componentes Necessários que Podem Receber Melhorias — MANTER

| # | Componente | Arquivo(s) | O que faz | Por que manter | Melhorias sugeridas |
|---|------------|------------|-----------|---------------|---------------------|
| M1 | Container de DI / bootstrap | `backend/app/bootstrap.py` (`create_application`) | Constrói e injeta todas as dependências (~80 objetos). | Funciona; centraliza a criação de dependências. | Dividir em factories menores; reduzir parâmetros do `OrosApplication` |
| M2 | Roteador de modelo | `backend/core/model_router.py` (`DefaultModelRouter`) | Roteamento adaptativo por perfil, VRAM, latência, ferramentas. | Bem implementado; sensível a hardware real. | Integrar lógica de health/circuit/quota do `ModelSelector` se for valiosa |
| M3 | Contexto de aplicação | `backend/core/application_context.py` (`ApplicationContext`) | Container tipado de serviços e repositórios. | Boa prática de injeção de dependência. | Reduzir número de campos se alguns não forem usados |
| M4 | Runtime modular de conversação | `backend/runtime/conversation/conversation_manager.py` (`ConversationManager`) | Manipula mensagens, gatilhos, controle de tarefas, compromissos de foco. | Caminho modular ativo (`/api/runtime/message`). | Unificar com `/api/chat`; configurar `direct_responder` se for usado |
| M5 | Runtime background | `backend/runtime/background/` (`BackgroundExecutionRuntime`, `TaskSupervisor`, `BackgroundWorker`, `JobQueue`) | Execução assíncrona de tarefas com fila, prioridade, cancelamento. | Essencial para tarefas longas (diagnóstico, pesquisa, código). | Documentar quais handlers são realmente usados em produção |
| M6 | Novo sistema de voz | `backend/voice_manager/` (`VoiceManager`, adaptadores, config, registry, monitor) | Síntese com snapshots, validação de config, monitoramento de consistência. | Bem estruturado; Pydantic v2; gravação atômica. | Unificar com `backend/voice.py` para evitar dois sistemas de TTS |
| M7 | Camada de inteligência (provedores) | `backend/intelligence/` (`LiteLLMAdapter`, `ExecutionAdapter`, `ProviderRegistry`) | Provedores cloud, registro de provedores/modelos, gateway LiteLLM. | Permite expansão futura para provedores cloud. | Determinar se é realmente usado no fluxo principal; senão, marcar como experimental |
| M8 | Engine cognitiva | `backend/cognition/engine.py` (`CognitiveEngine`) | Contexto + inferência + ferramentas gated (máx. 2 tool rounds). | Boa arquitetura para raciocínio com ferramentas. | Não é usado pelo caminho legacy principal; integrar ou remover |
| M9 | Memória e conhecimento | `backend/knowledge/` (`ResearchMode`, `VaultManager`, `KnowledgeRetriever`) | Pesquisa, vault, recuperação, memória aprendida. | Funcional para persistência de aprendizado. | Unificar com `chat-history.sqlite3` se fizer sentido |

---

## 3. Componentes com Complexidade Desnecessária — SIMPLIFICAR

| # | Componente | Arquivo(s) | Complexidade identificada | Custo | Benefício atual | Sugestão de simplificação |
|---|------------|------------|---------------------------|-------|-----------------|---------------------------|
| S1 | `bootstrap.py` | `backend/app/bootstrap.py` | Função `create_application()` com ~80 objetos e ~45 parâmetros para `OrosApplication`. | Difícil de rastrear dependências; alterar um componente exige entender todo o container. | Centraliza criação de dependências. | Dividir em factories por domínio (voz, modelo, ferramentas, persistencia). Reduzir parâmetros do `OrosApplication`. |
| S2 | `OrosApplication` | `backend/app/lifecycle.py` | God Object com ~45 parâmetros no construtor, agregando todos os subsistemas. | Qualquer mudança em qualquer subsistema pode exigir modificar a assinatura. | Único ponto de start/stop/health. | Extrair interfaces por domínio; `OrosApplication` deveria compor, não conter tudo diretamente. |
| S3 | Pipeline full-duplex de voz | `backend/speech/realtime/` (manager, session, turn_manager, tts_pipeline, etc.) | Múltiplas camadas (protocols, dispatchers, tokens, generation IDs, timeline). | Difícil de rastrear uma única operação de voz end-to-end. | Funcional para modo imersivo. | Agrupar responsabilidades relacionadas; reduzir número de classes intermediárias. |
| S4 | Camada `intelligence/orchestrator/` | `circuit_breaker.py`, `health.py`, `quotas.py`, `selector.py` | Componentes instanciados no `bootstrap.py` mas sem evidência de uso no fluxo principal. | Código para manter sem benefício comprovado no chat atual. | NÃO CONFIRMADO se adiciona valor. | Remover ou integrar diretamente no `DefaultModelRouter` / `InferenceRuntime`. |
| S5 | `backend/evolution/` | 9 arquivos de auto-evolução supervisionada | Sistema completo de auto-evolução (planejamento, patches, rollback, versionamento, teste automático). | NÃO CONFIRMADO se é invocado no fluxo principal. | Projetado para cenários futuros. | Mover para módulo separado ou desativar até ter uso real. |
| S6 | `backend/autonomy/` | `initiative_engine.py`, `discovery_analyzer.py`, `evidence_tracker.py` | Engine de iniciativas proativas. | NÃO CONFIRMADO se é invocado automaticamente em conversas. | Pouca evidência de uso em tempo real. | Avaliar uso real; se não houver, marcar como experimental. |

---

## 4. Responsabilidades Duplicadas — CONSOLIDAR

### C1 — Dois caminhos de conversação

| Atualmente | Poderia absorver | Motivo técnico | Dependências envolvidas | Benefício esperado | Risco |
|------------|-----------------|----------------|-------------------------|-------------------|-------|
| `run_orchestrator()` (`backend/orchestrator.py`) | `ConversationManager.handle_message()` (`conversation_manager.py`) ou um novo orchestrator unificado | Ambos processam mensagens de usuário e retornam resposta. Unificar evita dois bancos e duas lógicas de persistência. | `openjarvis`, `rag.py`, `guardian.py`, `chat-history.sqlite3`, `oros.sqlite3` | Um único ponto de entrada; estado de conversação unificado; menos código para manter. | Alta — reescrever o caminho principal pode introduzir regressões na experiência do usuário. |
| `ConversationManager.handle_message()` | `run_orchestrator()` ou novo orchestrator unificado | Mesmo motivo acima. | Mesmos acima. | Mesmo acima. | Alta — mesmo risco. |

**Recomendação:** Criar um único `ChatOrchestrator` que delegue para handlers específicos (texto, voz, tarefas background), usando um único banco de conversação. Manter ambos os endpoints funcionando durante a transição.

### C2 — Dois sistemas de voz (TTS)

| Atualmente | Poderia absorver | Motivo técnico | Dependências envolvidas | Benefício esperado | Risco |
|------------|-----------------|----------------|-------------------------|-------------------|-------|
| `backend/voice.py` (síntese via `synthesize_speech_detailed`) | `backend/voice_manager/orchestrator.py` (`VoiceManager.synthesize`) | Ambos fazem TTS com Edge/Piper/ElevenLabs. `voice_manager` já tem snapshots, validação e monitoramento. | `edge-tts`, `piper-tts`, `elevenlabs`, `data/voice-settings.json`, `data/active_voice_config.json` | Um único gerenciador de TTS; um único arquivo de configuração; menos duplicação. | Média — `voice.py` é usado por endpoints críticos; mudança precisa de testes cuidadosos. |
| `backend/voice_manager/` | `backend/voice.py` | Inverso também possível, mas `voice_manager` é mais moderno (Pydantic v2). | Mesmos acima. | Mesmo acima. | Média. |

**Recomendação:** Manter `voice_manager/` como base, adaptar `voice.py` para delegar síntese a `get_voice_manager()`. Unificar configuração em `active_voice_config.json`.

### C3 — Dupla normalização de texto para fala

| Atualmente | Poderia absorver | Motivo técnico | Benefício | Risco |
|------------|-----------------|----------------|-----------|-------|
| `clean_for_speech()` (`voice.py` linha 947) | `LanguagePronunciationController.prepare()` (`voice_manager/controller.py` linha 40) | Ambos fazem limpeza/normalização de texto para fala (siglas, números, caminhos, pontuação). | Uma única função de preparação de texto falado. | Baixa — são funções puras, fáceis de consolidar. |

### C4 — Função `_rate_to_length_scale` duplicada

| Onde 1 | Onde 2 | Benefício | Risco |
|--------|--------|-----------|-------|
| `backend/voice.py` linha 1045 | `backend/speech/realtime/tts_engine.py` linha 30 | Uma única função utilitária. | Baixa — função pura. |

### C5 — Dois roteadores de modelo

| Atualmente | Poderia absorver | Motivo | Benefício | Risco |
|------------|-----------------|--------|-----------|-------|
| `ModelSelector` (`intelligence/orchestrator/selector.py`) | `DefaultModelRouter` (`core/model_router.py`) | O `ModelSelector` docstring já diz ser subordinado ao router. Integrar health/circuit/quota diretamente no router evita camada paralela. | Um único ponto de decisão de modelo. | Média — alterar o router pode afetar seleção de modelo em produção. |

### C6 — Dois sistemas de ferramentas

| Atualmente | Poderia absorver | Motivo | Benefício | Risco |
|------------|-----------------|--------|-----------|-------|
| `BaseTools` legado (`orchestrator.py` `build_oros_tools`) | `ToolRegistry` (`cognition/tool_use.py`) + `ExecutionGateway` (`security/execution_gateway.py`) | Ambos registram e executam ferramentas (shell, web, antigravity, vault). Unificar evita duas APIs de ferramentas. | Um único registro de ferramentas; um único gate de execução. | Média — o caminho legacy depende diretamente das `BaseTools`. |

### C7 — Dois arquivos de configuração de voz

| Atualmente | Poderia absorver | Motivo | Benefício | Risco |
|------------|-----------------|--------|-----------|-------|
| `data/voice-settings.json` | `data/active_voice_config.json` | `voice.py` já chama `voice_manager.config` internamente. Manter dois arquivos risks divergência. | Um único arquivo de configuração de voz, com validação Pydantic. | Baixa — migração simples de dados. |

### C8 — Dois bancos de conversação

| Atualmente | Poderia absorver | Motivo | Benefício | Risco |
|------------|-----------------|--------|-----------|-------|
| `data/chat-history.sqlite3` | `data/database/oros.sqlite3` (ou vice-versa) | Dois bancos para a mesma entidade (conversas). | Estado de conversação unificado; um único esquema. | Alta — requer migração de dados e mudança em dois endpoints. |

### C9 — Dois sistemas de controle de acesso (Guardian)

| Atualmente | Poderia absorver | Motivo | Benefício | Risco |
|------------|-----------------|--------|-----------|-------|
| `Guardian` (`guardian.py`) | `PermissionManager` + `ExecutionGateway` (`security/`) | Ambos controlam acesso a ações (shell, vault). | Um único sistema de permissões e aprovações. | Média — `Guardian` é usado diretamente em `views.py`; mudança requer atualizar endpoints. |

---

## 5. Componentes a Investigar — INVESTIGAR

| # | Componente | Arquivo(s) | Por que investigar | Evidências atuais |
|---|------------|------------|-------------------|-------------------|
| I1 | `CredentialManager` | `backend/intelligence/credentials/manager.py` | Armazena credenciais; uso no fluxo principal não confirmado. | Instanciado no `bootstrap.py` (linha 501), mas não há chamada clara nos endpoints de chat. |
| I2 | `CircuitBreaker` / `HealthMonitor` / `QuotaManager` | `backend/intelligence/orchestrator/` | Instanciados no `bootstrap.py` e anexados ao `model_router`, mas não há evidência de que bloqueiem decisões no chat. | `model_router.is_provider_available()` consulta esses componentes, mas o fluxo principal não parece depender deles. |
| I3 | `LiteLLMAdapter` | `backend/intelligence/gateway/litellm_client.py` | Registrado no `ExecutionAdapter`, mas não há evidência de uso no caminho principal de chat. | `execution_adapter.register_for_model(LiteLLMAdapter(), "default")` em `bootstrap.py` linha 505. |
| I4 | `ProviderRegistryRepository` | `backend/intelligence/providers/registry.py` | Tabelas criadas (migrações v019, v020), uso em runtime não confirmado. | Tabelas `intelligence_providers`, `intelligence_models`, `intelligence_routing_groups` existem no banco. |
| I5 | `CognitiveEngine` | `backend/cognition/engine.py` | Instanciada no `bootstrap.py`, mas não usada pelo caminho legacy `/api/chat` nem por `ConversationManager.handle_message()`. | Não há chamada direta em `views.py` ou endpoints ativos. |
| I6 | `InitiativeEngine` | `backend/autonomy/proactivity/initiative_engine.py` | Engine de iniciativas proativas; não há evidência de invocação automática em conversas. | Instanciada no `bootstrap.py` (linha 584) e `observe_completed_tasks` chamado (linha 585). |
| I7 | `Evolution` (todo o módulo) | `backend/evolution/` | Auto-evolução supervisionada; sem uso confirmado no fluxo principal. | 9 arquivos; migrações v003; não há chamada em `views.py` ou fluxos de chat. |

---

## 6. Componentes Provavelmente Legado — LEGADO

| # | Componente | Arquivo(s) | Motivo | Evidência |
|---|------------|------------|--------|-----------|
| L1 | `openjarvis_bridge.py` | `backend/openjarvis_bridge.py` | Apenas `runtime_info()` para endpoint de capabilities. | Usado apenas em `views.capabilities_status` (linha 457). |
| L2 | `direct_responder` callback | `conversation_manager.py` linha 65, 241 | Existe na assinatura mas não configurado no `bootstrap.py` (passado como `None`). | `direct_responder=direct_responder` onde `direct_responder` é `None` na chamada `create_application`. |
| L3 | Migrações spector (v006-v018) | `backend/infrastructure/persistence/migrations/` | Pertencem ao módulo spector (domínio comercial), não ao assistente pessoal. | Nomes das migrações: `v006_spector_foundation` a `v018_spector_security_privacy`. |
| L4 | `langchain_tools.py` | `backend/research_runtime/providers/langchain_tools.py` | Usado apenas em pesquisa web, não no caminho principal de chat. | Confirmado pelo docstring de `docs/arquitetura-atual.md` linha 9. |

> **Nota:** Nenhum desses foi classificado como LEGADO apenas por falta de chamada direta. Cada um foi verificado por registros dinâmicos, imports indiretos e uso em eventos/plugins.

---

## 7. Componentes Experimentais — EXPERIMENTAL

| # | Componente | Arquivo(s) | Por que experimental | Evidência |
|---|------------|------------|---------------------|-----------|
| E1 | `backend/intelligence/` | Todo o diretório | Camada nova, parcialmente integrada. LiteLLM não é o provedor principal no fluxo de chat. | `LiteLLMAdapter` registrado mas não usado no caminho principal; `ModelSelector` não chamado no fluxo principal. |
| E2 | `backend/voice_manager/` | Todo o diretório | Novo sistema de voz coexistindo com legacy sem migração completa. | Dois sistemas de voz ativos simultaneamente; configuração duplicada. |
| E3 | `backend/spectator/` / spector | `backend/spector/` | Módulo comercial de prospecção no mesmo repositório do assistente pessoal. | Integração com `inference_runtime` no `bootstrap.py`; bridge Node.js separada. |

---

## 8. Riscos de Alterações por Área

| Área | Risco de modificar | Justificativa |
|------|-------------------|---------------|
| Conversação texto (`/api/chat`) | **Crítico** | É a principal interface do usuário. Regressão quebra o produto. |
| Pipeline de voz | **Alto** | Voz é um diferencial do produto; múltiplos endpoints dependem dele. |
| Persistência (SQLite) | **Crítico** | Perda de dados do usuário. |
| Segurança / Guardian | **Crítico** | Alterar pode expor comandos destrutivos sem aprovação. |
| Roteador de modelo | **Médio** | Pode afetar qualidade e latência de respostas. |
| `intelligence/` | **Baixo** | Não há evidência de uso no fluxo principal. |
| `evolution/` | **Baixo** | Não há evidência de uso no fluxo principal. |
| `autonomy/` | **Baixo** | Pouca evidência de uso em tempo real. |
| `spector/` | **Médio** | Domínio diferente; alterar pode afetar prospecção comercial se estiver em uso. |

---

## 9. Recomendações de Preservação (Lista Final Protegida)

Os seguintes componentes devem ser considerados **intangíveis** em qualquer esforço de simplificação inicial:

1. `backend/orchestrator.py` — `run_orchestrator()` e todas as `BaseTool`
2. `backend/rag.py` — `select_best_chat_model()`, `ask_ollama()`, `search_sources()`
3. `backend/voice.py` — `transcribe_audio()`, `synthesize_speech*()`
4. `backend/infrastructure/models/inference_runtime.py` e `inference_manager.py`
5. `backend/infrastructure/persistence/` — todo o diretório
6. `backend/security/execution_gateway.py` e `backend/guardian.py`
7. `backend/tools/terminal/command_executor.py` e `backend/tools/antigravity/adapter.py`
8. `backend/core/event_bus.py`
9. `backend/config/config_manager.py` e `schema.py`
10. `backend/views.py` — endpoints de API (interface com frontend)

**Próximo documento:** `SIMPLIFICATION_PROPOSAL.md` — Arquitetura futura sugerida, princípios, o que permanece, o que muda, ordem recomendada de implementação.
