# Diagramas — Remoção do OpenJarvis

**Data da auditoria:** 11 de dezembro de 2026  
**Base:** Análise direta do código-fonte. Todos os diagramas representam a situação encontrada no código, não uma arquitetura idealizada.

---

## Diagrama 1 — Estrutura do OpenJarvis Incorporado

```mermaid
graph TD
    subgraph Root [vendor/OpenJarvis/]
        pyproject[pyproject.toml]
        uvlock[uv.lock]
        
        subgraph Src [src/openjarvis/ — ~100+ módulos Python]
            
            subgraph Core_Used [Core — USADO pelo OROS (~9 módulos)]
                events[core/events.py]
                types[core/types.py]
                registry[core/registry.py]
                config[core/config.py]
                paths[core/paths.py]
                file_utils[security/file_utils.py]
            end
            
            subgraph Agents_Used [Agents — USADO pelo OROS (~3 módulos)]
                agents_stubs[agents/_stubs.py — BaseAgent, ToolUsingAgent, AgentContext]
                orchestrator[agents/orchestrator.py — OrchestratorAgent]
                loop_guard[agents/loop_guard.py — opcional]
            end
            
            subgraph Engine_Used [Engine — USADO pelo OROS (~5 módulos)]
                engine_stubs[engine/_stubs.py — InferenceEngine, StreamChunk]
                engine_base[engine/_base.py]
                engine_http[engine/_http_async.py]
                ollama[engine/ollama.py — OllamaEngine]
            end
            
            subgraph Tools_Used [Tools — USADO pelo OROS (~2 módulos)]
                tools_stubs[tools/_stubs.py — BaseTool, ToolSpec, ToolExecutor]
            end
            
            subgraph Speech_Used [Speech — PARCIALMENTE USADO (~2 módulos)]
                speech_stubs[speech/_stubs.py]
                speech_tts[speech/tts.py]
                faster_whisper[speech/faster_whisper.py — FasterWhisperBackend]
                elevenlabs[speech/elevenlabs_tts.py — _elevenlabs_synthesize]
            end
            
            subgraph Storage_NotUsed [Storage — NÃO USADO (apenas checado em diagnóstico)]
                storage_sqlite[tools/storage/sqlite.py — SQLiteMemory]
                rust_bridge[_rust_bridge.py — openjarvis_rust]
            end
            
            subgraph Not_Used [~80+ módulos NÃO USADOS pelo OROS]
                agents_hybrid[agents/hybrid/*]
                agents_cli[agents/* CLI]
                channels[channels/*]
                connectors[connectors/*]
                cli[cli/*]
                server[server/*]
                learning[learning/*]
                evals[evals/*]
                workflow[workflow/*]
                skills[skills/*]
                sessions[sessions/*]
                mcp[mcp/*]
                system[system/*]
                telemetry[telemetry/*]
                traces[traces/*]
                templates[templates/*]
                daemon[daemon/*]
                operators[operators/*]
                mining[mining/*]
                recipes[recipes/*]
                a2a[a2a/*]
                bench[bench/*]
                analytics[analytics/*]
                prompt[prompt/*]
                sandbox[sandbox/*]
            end
        end
        
        subgraph Frontend [frontend/ — SPA React/Tauri — NÃO USADO]
            frontend_spa[React + TypeScript + Tauri]
        end
        
        subgraph Rust [rust/ — crates Rust — NÃO USADO]
            rust_crates[~15 crates Rust]
        end
    end

    style Core_Used fill:#e1f5e1,stroke:#333
    style Agents_Used fill:#e1f5e1,stroke:#333
    style Engine_Used fill:#e1f5e1,stroke:#333
    style Tools_Used fill:#e1f5e1,stroke:#333
    style Speech_Used fill:#fff3e6,stroke:#cc6600
    style Storage_NotUsed fill:#ffe6e6,stroke:#990000,stroke-dasharray: 5 5
    style Not_Used fill:#f0f0f0,stroke:#999999,stroke-dasharray: 5 5
    style Frontend fill:#f0f0f0,stroke:#999999,stroke-dasharray: 5 5
    style Rust fill:#f0f0f0,stroke:#999999,stroke-dasharray: 5 5
```

**Legenda:**
- **Verde:** Módulos OpenJarvis efetivamente importados pelo OROS (~15 de ~100+)
- **Amarelo:** Módulos parcialmente usados (apenas como wrapper ou para funcionalidade opcional)
- **Vermelho tracejado:** Módulos não usados pelo OROS (apenas checados em diagnóstico)
- **Cinco tracejado:** Módulos completamente não relacionados ao OROS

---

## Diagrama 2 — Dependências entre OpenJarvis e OROS

```mermaid
graph TD
    subgraph OROS_Code [Código do OROS]
        orchestrator[backend/orchestrator.py — run_orchestrator]
        voice[backend/voice.py — STT/TTS]
        whisper_eng[backend/speech/asr/whisper/engine.py — FasterWhisperEngine]
        bridge[backend/openjarvis_bridge.py — ensure_openjarvis_path, runtime_info]
        views[backend/views.py — capabilities_status]
    end

    subgraph OROS_Próprio [Componentes próprios do OROS — equivalentes existentes]
        cog_engine[backend/cognition/engine.py — CognitiveEngine]
        ollama_provider[backend/infrastructure/models/local_provider.py — OllamaModelProvider]
        tool_registry[backend/cognition/tool_use.py — ToolRegistry]
        event_bus[backend/core/event_bus.py — EventBus]
        contracts[backend/contracts/ — ModelMessage, ToolResult, etc.]
        faster_whisper_oro[backend/speech/asr/whisper/engine.py — FasterWhisperEngine]
    end

    subgraph OpenJarvis_Vendored [vendor/OpenJarvis/src/openjarvis/]
        oj_orch[agents/orchestrator.py — OrchestratorAgent]
        oj_stubs[agents/_stubs.py — BaseAgent, ToolUsingAgent, AgentContext]
        oj_ollama[engine/ollama.py — OllamaEngine]
        oj_engine_stubs[engine/_stubs.py — InferenceEngine, StreamChunk]
        oj_engine_base[engine/_base.py]
        oj_engine_http[engine/_http_async.py]
        oj_tools_stubs[tools/_stubs.py — BaseTool, ToolSpec]
        oj_events[core/events.py — EventBus, EventType]
        oj_types[core/types.py — Message, Role, ToolResult]
        oj_config[core/config.py — load_config]
        oj_paths[core/paths.py]
        oj_file_utils[security/file_utils.py]
        oj_fw_speech[speech/faster_whisper.py — FasterWhisperBackend]
        oj_el_tts[speech/elevenlabs_tts.py — _elevenlabs_synthesize]
        oj_sqlite[tools/storage/sqlite.py — SQLiteMemory]
        oj_rust[_rust_bridge.py — openjarvis_rust]
    end

    subgraph External [Dependências externas]
        ollama[Ollama 127.0.0.1:11434]
        httpx[httpx]
        faster_whisper_pkg[faster-whisper]
        ctranslate2[ctranslate2 — opcional]
    end

    %% OROS → OpenJarvis (dependências diretas)
    orchestrator -->|importa| oj_orch
    orchestrator -->|importa| oj_stubs
    orchestrator -->|importa| oj_events
    orchestrator -->|importa| oj_types
    orchestrator -->|importa| oj_ollama
    orchestrator -->|importa| oj_tools_stubs
    
    voice -->|importa| bridge
    voice -->|importa| oj_fw_speech
    voice -->|importa| oj_el_tts
    
    whisper_eng -->|chama| bridge
    
    bridge -->|sys.path.insert| oj_src[vendor/OpenJarvis/src]
    
    views -->|chama| bridge

    %% OpenJarvis → OpenJarvis (dependências transitivas)
    oj_orch --> oj_stubs
    oj_orch --> oj_events
    oj_orch --> oj_types
    oj_orch --> oj_engine_stubs
    oj_orch --> oj_tools_stubs
    oj_orch -.->|opcional| oj_learning[learning/intelligence/...]
    
    oj_ollama --> oj_engine_base
    oj_ollama --> oj_engine_http
    oj_ollama --> oj_engine_stubs
    oj_ollama --> httpx
    
    oj_engine_base --> oj_engine_stubs
    oj_engine_http --> oj_engine_base
    
    oj_tools_stubs --> oj_events
    oj_tools_stubs --> oj_types
    
    oj_fw_speech --> faster_whisper_pkg
    oj_fw_speech -.-> ctranslate2
    oj_el_tts --> httpx
    
    oj_config --> oj_paths
    oj_config --> oj_file_utils
    
    oj_sqlite --> oj_rust[openjarvis_rust — NÃO INSTALADO]

    %% OROS → External
    orchestrator --> ollama
    voice --> ollama

    %% OROS → OROS Próprio (equivalentes que já existem)
    orchestrator -.->|pode usar| cog_engine
    orchestrator -.->|pode usar| tool_registry
    orchestrator -.->|pode usar| event_bus
    orchestrator -.->|pode usar| contracts
    oj_ollama -.->|equivalente| ollama_provider
    oj_fw_speech -.->|equivalente| faster_whisper_oro
    oj_el_tts -.->|equivalente| httpx

    style OROS_Code fill:#e1f5e1,stroke:#333
    style OROS_Próprio fill:#e6f3ff,stroke:#0066cc
    style OpenJarvis_Vendored fill:#ffe6e6,stroke:#990000,stroke-dasharray: 5 5
    style External fill:#f0f0f0,stroke:#666666
    
    linkStyle 0,1,2,3,4,5 stroke:#ff0000,stroke-width:2px
    linkStyle 6,7,8 stroke:#ff0000,stroke-width:2px
    linkStyle 9,10 stroke:#ff0000,stroke-width:2px
```

**Legenda:**
- **Vermelho:** Dependências diretas do OROS em relação ao OpenJarvis (10 ligações)
- **Cinza tracejado:** Dependências transitivas dentro do OpenJarvis
- **Azul tracejado:** Equivalentes próprios do OROS que podem substituir o OpenJarvis

---

## Diagrama 3 — Fluxos de Execução Afetados

```mermaid
flowchart TD
    subgraph Fluxo_Legacy [Fluxo Legacy /api/chat — DEPENDE do OpenJarvis]
        A[Usuário envia mensagem] --> B[POST /api/chat]
        B --> C[views.chat → _run_chat_turn]
        C --> D[run_orchestrator em backend/orchestrator.py]
        D --> D1[ensure_openjarvis_path()]
        D --> D2[_get_ollama_engine → OllamaEngine]
        D --> D3[OrchestratorAgent ← OpenJarvis]
        D --> D4[BaseTool subclasses ← OpenJarvis]
        D --> D5[EventBus/EventType ← OpenJarvis]
        D --> D6[Message/Role/Conversation ← OpenJarvis]
        D3 --> E[Ollama 127.0.0.1:11434]
        D --> F[_guardian_gate → Guardian]
        D --> G[polish_oros_answer]
        G --> H[JsonResponse ao frontend]
    end

    subgraph Fluxo_Modular [Fluxo Modular /api/runtime/message — NÃO depende do OpenJarvis]
        A2[Usuário envia mensagem] --> B2[POST /api/runtime/message]
        B2 --> C2[views.runtime_message → ConversationalRuntime]
        C2 --> D2[ConversationManager.handle_message]
        D2 --> E2[BackgroundExecutionRuntime / direct_responder]
        E2 --> F2[JsonResponse ao frontend]
    end

    subgraph Fluxo_Voz [Fluxo de Voz — PARCIALMENTE depende do OpenJarvis]
        A3[Áudio do usuário] --> B3[POST /api/voice/transcribe]
        B3 --> C3[voice.py transcribe_audio → SpeechPipeline]
        C3 --> D3[FasterWhisperEngine próprio do OROS]
        D3 --> E3[Texto transcrito]
        
        A4[Texto para falar] --> B4[POST /api/voice/speak]
        B4 --> C4[voice.py synthesize_speech*]
        C4 --> D4{Provedor?}
        D4 -->|Edge| E4[_run_edge_tts_sync — próprio do OROS]
        D4 -->|Piper| F4[_synthesize_piper_local — próprio do OROS]
        D4 -->|ElevenLabs| G4[_synthesize_elevenlabs ← OpenJarvis _elevenlabs_synthesize]
        E4 & F4 & G4 --> H4[Áudio de resposta]
    end

    style Fluxo_Legacy fill:#ffe6e6,stroke:#990000,stroke-dasharray: 5 5
    style Fluxo_Modular fill:#e1f5e1,stroke:#333
    style Fluxo_Voz fill:#fff3e6,stroke:#cc6600
    
    style D1 fill:#ffe6e6
    style D2 fill:#ffe6e6
    style D3 fill:#ffe6e6
    style D4 fill:#ffe6e6
    style D5 fill:#ffe6e6
    style D6 fill:#ffe6e6
    style G4 fill:#ffe6e6
```

**Legenda:**
- **Vermelho tracejado:** Fluxo legacy `/api/chat` — depende completamente do OpenJarvis
- **Verde:** Fluxo modular `/api/runtime/message` — não depende do OpenJarvis
- **Amarelo:** Fluxo de voz — parcialmente depende (apenas ElevenLabs TTS e FasterWhisperBackend wrapper)

---

## Diagrama 4 — Relação entre Core, Intelligence e Componentes Herdados

```mermaid
graph TD
    subgraph Core_OROS [Core próprio do OROS — independente do OpenJarvis]
        model_router[backend/core/model_router.py — DefaultModelRouter]
        app_ctx[backend/core/application_context.py — ApplicationContext]
        event_bus_oro[backend/core/event_bus.py — EventBus]
        policy_mgr[backend/core/policy_manager.py — PolicyManager]
        planning[backend/core/planning_engine.py — PlanningEngine]
    end

    subgraph Intelligence_OROS [Intelligence próprio do OROS — independente do OpenJarvis]
        inference_rt[backend/infrastructure/models/inference_runtime.py — InferenceRuntime]
        inference_mgr[backend/infrastructure/models/inference_manager.py — InferenceManager]
        providers[backend/infrastructure/models/*_provider.py — Ollama, llama.cpp, OpenAI]
        consumption[backend/infrastructure/models/consumption.py — ConsumptionManager]
        
        subgraph Intelligence_Para [backend/intelligence/ — camada paralela]
            model_sel[intelligence/orchestrator/selector.py — ModelSelector]
            exec_adapter[intelligence/providers/adapter.py — ExecutionAdapter]
            litellm[intelligence/gateway/litellm_client.py — LiteLLMAdapter]
            provider_reg[intelligence/providers/registry.py — ProviderRegistryRepository]
            credentials[intelligence/credentials/ — CredentialManager]
        end
    end

    subgraph Cognição_OROS [Cognição próprio do OROS]
        cog_engine[backend/cognition/engine.py — CognitiveEngine]
        ctx_engine[backend/cognition/context_engine.py — ContextEngine]
        tool_reg[backend/cognition/tool_use.py — ToolRegistry]
    end

    subgrid Herdados [Componentes herdados do OpenJarvis — EM USO]
        oj_orch[OrchestratorAgent]
        oj_ollama[OllamaEngine]
        oj_base_tool[BaseTool / ToolSpec]
        oj_events[EventBus / EventType]
        oj_types[Message / Role / Conversation / ToolResult]
        oj_fw[FasterWhisperBackend]
        oj_el[_elevenlabs_synthesize]
    end

    %% Core usa Intelligence
    model_router --> inference_rt
    app_ctx --> model_router
    app_ctx --> event_bus_oro
    app_ctx --> policy_mgr
    app_ctx --> planning
    
    %% Intelligence para é paralela (não usada pelo Core no fluxo principal)
    model_sel -.->|não usado no fluxo principal| model_router
    exec_adapter -.->|não usado no fluxo principal| providers
    litellm -.->|registrado mas não usado| exec_adapter
    
    %% Cognição usa Core e Intelligence
    cog_engine --> inference_rt
    cog_engine --> ctx_engine
    cog_engine --> tool_reg
    
    %% Herdados são usados pelo caminho legacy (backend/orchestrator.py)
    legacy[backend/orchestrator.py — run_orchestrator] --> oj_orch
    legacy --> oj_ollama
    legacy --> oj_base_tool
    legacy --> oj_events
    legacy --> oj_types
    legacy --> oj_fw
    legacy --> oj_el
    
    %% Legado também usa OROS próprio
    legacy --> model_router
    legacy --> providers
    legacy --> tool_reg

    style Core_OROS fill:#e6f3ff,stroke:#0066cc
    style Intelligence_OROS fill:#e6f3ff,stroke:#0066cc
    style Intelligence_Para fill:#f0e6ff,stroke:#6600cc,stroke-dasharray: 5 5
    style Cognição_OROS fill:#e6f3ff,stroke:#0066cc
    style Herdados fill:#ffe6e6,stroke:#990000,stroke-dasharray: 5 5
    style legacy fill:#fff3e6,stroke:#cc6600
```

**Legenda:**
- **Azul:** Componentes próprios do OROS (Core, Intelligence, Cognição) — independentes do OpenJarvis
- **Roxo tracejado:** Camada Intelligence paralela — não usada no fluxo principal de chat
- **Vermelho tracejado:** Componentes herdados do OpenJarvis — em uso pelo caminho legacy
- **Amarelo:** Caminho legacy `run_orchestrator` — usa tanto componentes próprios quanto herdados

---

## Diagrama 5 — Arquitetura Esperada Após a Remoção

```mermaid
graph TB
    subgraph Frontend [Frontend SPA]
        UI[UI / Realtime Voice]
    end

    subgraph API_Gateway [API Gateway Único — Django views]
        CHAT[POST /api/chat — único ponto de entrada]
        VOICE[POST /api/voice/*]
        RUNTIME[POST /api/runtime/message]
    end

    subgraph Runtime_Unificado [Runtime Unificado — OROS próprio]
        APP[OrosApplication singleton]
        CTX[ApplicationContext]
        CONV[ConversationalRuntime]
        COG[CognitiveEngine — substitui OrchestratorAgent]
        BGR[BackgroundExecutionRuntime]
    end

    subgraph Modelo [Camada de Modelo — OROS próprio]
        ROUTER[DefaultModelRouter]
        INFER[InferenceRuntime]
        INFER_MGR[InferenceManager]
        PROVIDERS[provider_pool: OllamaModelProvider, LlamaCppModelProvider, OpenAIModelProvider]
    end

    subgraph Voz_Unificada [Voz — OROS próprio]
        STT[FasterWhisperEngine — substitui FasterWhisperBackend]
        TTS[VoiceManager + adaptadores — substitui elevenlabs_tts]
        VAD[VAD + Barge-in]
        PIPELINE[Pipeline full-duplex]
    end

    subgraph Ferramentas [Ferramentas — OROS próprio]
        TOOL_REG[ToolRegistry — substitui BaseTool]
        GATEWAY[ExecutionGateway — Guardian + aprovação]
    end

    subgraph Memória [Memória]
        CHAT_DB[(SQLite único — conversas + contexto)]
    end

    UI --> API_Gateway
    API_Gateway --> CHAT
    API_Gateway --> VOICE
    API_Gateway --> RUNTIME
    CHAT --> CONV
    CHAT --> COG
    VOICE --> PIPELINE
    RUNTIME --> CONV
    CONV --> COG
    CONV --> BGR
    COG --> ROUTER
    COG --> TOOL_REG
    ROUTER --> INFER
    INFER --> INFER_MGR
    INFER --> PROVIDERS
    PIPELINE --> STT
    PIPELINE --> TTS
    TOOL_REG --> GATEWAY
    GATEWAY --> CHAT_DB
    CONV --> CHAT_DB
    TOOL_REG --> CHAT_DB

    %% Nenhuma seta aponta para vendor/OpenJarvis

    style COG fill:#e6f3ff,stroke:#0066cc
    style TOOL_REG fill:#e6f3ff,stroke:#0066cc
    style STT fill:#e6f3ff,stroke:#0066cc
    style TTS fill:#e6f3ff,stroke:#0066cc
    style CHAT_DB fill:#e1f5e1,stroke:#333
    style API_Gateway fill:#e1f5e1,stroke:#333
    style Runtime_Unificado fill:#e1f5e1,stroke:#333
    style Modelo fill:#e6f3ff,stroke:#0066cc
    style Voz_Unificada fill:#e6f3ff,stroke:#0066cc
    style Ferramentas fill:#e6f3ff,stroke:#0066cc

    note right of COG: Substitui OrchestratorAgent (OpenJarvis)
    note right of TOOL_REG: Substitui BaseTool/ToolSpec (OpenJarvis)
    note right of STT: Substitui FasterWhisperBackend (OpenJarvis)
    note right of TTS: Substitui _elevenlabs_synthesize (OpenJarvis)
```

**Legenda:**
- Todos os componentes são próprios do OROS
- Nenhuma seta aponta para `vendor/OpenJarvis/`
- A camada Intelligence (`backend/intelligence/`) continua existindo como camada paralela opcional

---

## Diagrama 6 — Sequência de Migração e Validação

```mermaid
flowchart LR
    subgraph Fase0 [Fase 0 — Baseline de testes (prévia)]
        E0[Etapa 0: Executar suíte e registrar falhas preexistentes]
    end

    subgraph Fase1 [Fase 1 — Voz e limpeza (baixo risco)]
        E1[Etapa 1: Remover ensure_openjarvis_path de whisper/engine.py]
        E2[Etapa 2: Migrar FasterWhisperBackend]
        E3[Etapa 3: Substituir _elevenlabs_synthesize via httpx]
    end

    subgraph Fase2 [Fase 2 — Ferramentas, eventos e tipos (médio risco)]
        E4[Etapa 4: Migrar BaseTool → ToolRegistry]
        E5[Etapa 5: Migrar EventBus → event_bus próprio]
        E6[Etapa 6: Migrar tipos Message/Role → contracts]
    end

    subgraph Fase3 [Fase 3 — Inferência e Conversação (alto risco — adiado)]
        E7[Etapa 7: Migrar OllamaEngine → OllamaModelProvider]
        E8[Etapa 9: Migrar OrchestratorAgent → CognitiveEngine]
    end

    subgraph Fase4 [Fase 4 — Limpeza e Validação]
        E9[Etapa 10: Remover load_config() side effect]
        E10[Etapa 11: Validar inicialização sem OpenJarvis]
        E11[Etapa 12: Remover pasta vendor/OpenJarvis/]
        E12[Etapa 13: Executar suíte e comparar com baseline]
    end

    E0 --> E1
    E1 --> E2
    E2 --> E3
    E3 --> E4
    E4 --> E5
    E5 --> E6
    E6 --> E7
    E7 --> E8
    E8 --> E9
    E9 --> E10
    E10 --> E11
    E11 --> E12

    style E0 fill:#e1f5e1,stroke:#333
    style E1 fill:#fff3e6,stroke:#cc6600
    style E2 fill:#fff3e6,stroke:#cc6600
    style E3 fill:#fff3e6,stroke:#cc6600
    style E4 fill:#ffe6e6,stroke:#990000
    style E5 fill:#ffe6e6,stroke:#990000
    style E6 fill:#ffe6e6,stroke:#990000
    style E7 fill:#ffe6e6,stroke:#990000
    style E8 fill:#ffe6e6,stroke:#990000,stroke-width:3px
    style E9 fill:#fff3e6,stroke:#cc6600
    style E10 fill:#e1f5e1,stroke:#333
    style E11 fill:#e1f5e1,stroke:#333
    style E12 fill:#e1f5e1,stroke:#333

    style Fase0 fill:#e1f5e1,stroke:#333,stroke-dasharray: 5 5
    style Fase1 fill:#fff3e6,stroke:#cc6600,stroke-dasharray: 5 5
    style Fase2 fill:#ffe6e6,stroke:#990000,stroke-dasharray: 5 5
    style Fase3 fill:#ffe6e6,stroke:#990000,stroke-dasharray: 5 5
    style Fase4 fill:#e1f5e1,stroke:#333,stroke-dasharray: 5 5
```

**Legenda:**
- **Verde:** Etapa 0 — baseline de testes (deve ser feita primeiro)
- **Amarelo:** Etapas 1-3 — baixo risco (duas substituições de voz + limpeza de imports)
- **Vermelho:** Etapas 4-8 — médio a alto risco (E8/E9 é o ponto crítico)
- **Verde claro:** Etapas 9-12 — limpeza e validação

**Ponto crítico:** A migração do `OrchestratorAgent` para `CognitiveEngine` (etapa 9 na nova numeração) é o ponto de não-retorno. Sem ela, o OpenJarvis não pode ser removido porque o caminho legado `/api/chat` depende diretamente dele. Esta migração é deliberadamente adiada para depois do baseline de testes e das substituições de voz, permitindo eliminar dependências de escopo menor primeiro sem riscos ao fluxo principal de conversação.

---

## Critérios de Aceitação para Cada Etapa

| Etapa | Critério de Aceitação |
|-------|----------------------|
| 0 | Baseline de testes documentado em `05-test-baseline.md` |
| 1 | `speech/asr/whisper/engine.py` não importa `ensure_openjarvis_path` |
| 2 | `voice.py` não importa `openjarvis.speech.faster_whisper` |
| 3 | `voice.py` não importa `openjarvis.speech.elevenlabs_tts` |
| 4 | Nenhuma classe de ferramenta herda de `openjarvis.tools._stubs.BaseTool` |
| 5 | `orchestrator.py` não importa `openjarvis.core.events` |
| 6 | `orchestrator.py` não importa `openjarvis.core.types` |
| 7 | `orchestrator.py` não importa `openjarvis.engine.ollama` |
| 8 | `orchestrator.py` não importa `openjarvis.agents.orchestrator` nem `openjarvis.agents._stubs` |
| 9 | Nenhum código importa `openjarvis.core.config` |
| 10 | Backend inicializa com `vendor/OpenJarvis/src` removido do `sys.path` |
| 11 | Diretório `vendor/OpenJarvis/` não existe |
| 12 | Suíte de testes passa (exceto falhas preexistentes documentadas no baseline) |

---

**Documentos relacionados:**
- `01-inventory.md` — Inventário da cópia OpenJarvis
- `02-dependency-map.md` — Mapa de dependências
- `03-intelligence-analysis.md` — Análise da camada Intelligence
- `04-dependency-audit.md` — Auditoria de dependências externas
- `05-test-baseline.md` — Baseline de testes
- `06-removal-matrix.md` — Matriz de decisão
- `07-removal-plan.md` — Plano de remoção gradual
- `08-final-assessment.md` — Avaliação final
