# Fluxogramas — O.R.O.S.

**Data da auditoria:** 11 de dezembro de 2026  
**Base:** Todos os diagramas são baseados em evidências diretas do código-fonte (arquivos, classes, funções e relações reais).

---

## Legenda

- **Preenchimento verde:** componentes essenciais a preservar (funcionam, responsabilidade importante).
- **Preenchimento azul:** componentes a manter ou simplificar.
- **Preenchimento vermelho tracejado:** caminhos legacy com duplicação comprovada.
- **Preenchimento roxo tracejado:** camada `intelligence/` parcialmente integrada, paralela ao core.
- **Preenchimento cinza:** integrações externas.
- **Diagrama 7:** representa **apenas a proposta futura**, não o sistema atual.

---

## Diagrama 1 — Arquitetura Geral do OROS (atual)

```mermaid
graph TB
    subgraph Frontend [Frontend - SPA v2]
        UI[UI / Views / Store]
        RV[Realtime Voice Controller]
        WS[Web Audio FFT / SVG Core]
    end

    subgraph Django_API [Django API - backend/views.py + urls.py]
        CHAT[POST /api/chat - Legacy Orchestrator]
        CHAT_STREAM[POST /api/chat/stream - SSE]
        RUNTIME[POST /api/runtime/message - Modular]
        VOICE[POST /api/voice/* - Transcribe/Speak]
        VREALTIME[POST /api/voice/realtime/* - Full Duplex]
        TOOLS[POST /api/terminal/run, /api/code/agy]
        VAULT[GET/POST /api/vault/*]
        RESEARCH[POST /api/research, /api/research/stream]
        GUARDIAN[GET/POST /api/guardian]
    end

    subgraph Legacy_Path [Caminho Legacy - OpenJarvis]
        ORCH[run_orchestrator - backend/orchestrator.py]
        OJ[OpenJarvis OrchestratorAgent + OllamaEngine]
        OJ_TOOLS[BaseTools: shell, vault, web, antigravity, desktop]
        GUARDIAN_LEGACY[Guardian Gate inline]
        GROUNDING[_gather_live_grounding - memória + sentinel + projetos]
        CHAT_DB[(chat-history.sqlite3)]
    end

    subgraph Modular_Path [Caminho Modular - bootstrap.py]
        APP[OrosApplication singleton]
        CTX[ApplicationContext]
        CONV[ConversationalRuntime]
        BGR[BackgroundExecutionRuntime - JobQueue + TaskSupervisor]
        COG[CognitiveEngine]
        MODEL_ROUTER[DefaultModelRouter]
        INFER[InferenceRuntime + provider_pool {ollama, llama_cpp, openai}]
        INFER_MGR[InferenceManager - lease + idle unload]
        TOOL_REG[ToolRegistry + ExecutionGateway]
        MOD_DB[(oros.sqlite3 - 20 migrações)]
    end

    subgraph Voice [Sistemas de Voz]
        VOICE_LEGACY[backend/voice.py - STT FasterWhisper + TTS Edge/Piper/ElevenLabs]
        VOICE_MGR[backend/voice_manager/ - VoiceManager + adapters + config]
        VOICE_RT[backend/speech/realtime/ - RealtimeVoiceSession full-duplex]
        VOICE_CFG[data/voice-settings.json + data/active_voice_config.json]
    end

    subgraph Intelligence [Camada de Inteligência Paralela]
        MODEL_SEL[ModelSelector - intelligence/orchestrator/selector.py]
        EXEC_ADAPTER[ExecutionAdapter - providers/adapter.py]
        LITELLM[LiteLLMAdapter - cloud gateway]
        CIRCUIT[CircuitBreaker + Health + Quotas]
        CRED[CredentialManager]
        PROV_REG[ProviderRegistry - SQLite]
    end

    subgraph External [Integrações Externas]
        OLLAMA[Ollama 127.0.0.1:11434]
        LLAMA_CPP[llama.cpp]
        EDGE_TTS[Edge TTS (cloud)]
        PIPER[Piper ONNX local - data/voices/]
        ELEVEN[ElevenLabs API]
        SEARXNG[SearXNG - pesquisa web]
        QDRANT[Qdrant - pesquisa runtime]
        OBSIDIAN[Obsidian Vault - /home/borges/minha-mente]
        AGY[Antigravity CLI - agy]
        HYPRLAND[Hyprland - hyprctl]
        PIPEWIRE[PipeWire - wake daemon]
    end

    UI --> Django_API
    RV --> VREALTIME
    Django_API --> CHAT
    Django_API --> RUNTIME
    Django_API --> VOICE
    Django_API --> TOOLS
    Django_API --> VAULT
    Django_API --> RESEARCH
    Django_API --> GUARDIAN

    CHAT --> ORCH
    ORCH --> OJ
    ORCH --> OJ_TOOLS
    ORCH --> GUARDIAN_LEGACY
    ORCH --> GROUNDING
    ORCH --> CHAT_DB
    OJ --> OLLAMA

    RUNTIME --> CONV
    CONV --> BGR
    CONV --> COG
    COG --> MODEL_ROUTER
    COG --> TOOL_REG
    MODEL_ROUTER --> INFER
    INFER --> INFER_MGR
    INFER --> OLLAMA
    INFER --> LLAMA_CPP
    INFER --> LITELLM
    TOOL_REG --> EXEC_ADAPTER

    VOICE_RT --> VOICE_MGR
    VOICE_LEGACY --> VOICE_CFG
    VOICE_MGR --> VOICE_CFG
    VOICE_RT --> EDGE_TTS
    VOICE_RT --> PIPER
    VOICE_LEGACY --> EDGE_TTS
    VOICE_LEGACY --> PIPER
    VOICE_LEGACY --> ELEVEN
    VOICE_RT --> PIPEWIRE

    MODEL_SEL -.-> MODEL_ROUTER
    EXEC_ADAPTER -.-> LITELLM
    CIRCUIT -.-> MODEL_ROUTER
    CRED -.-> EXEC_ADAPTER
    PROV_REG -.-> MODEL_SEL

    style Frontend fill:#e1f5e1,stroke:#333
    style Django_API fill:#e1f5e1,stroke:#333
    style Legacy_Path fill:#ffe6e6,stroke:#990000,stroke-dasharray: 5 5
    style Modular_Path fill:#e6f3ff,stroke:#0066cc
    style Voice fill:#fff3e6,stroke:#cc6600
    style Intelligence fill:#e6e6ff,stroke:#6600cc,stroke-dasharray: 5 5
    style External fill:#f0f0f0,stroke:#666666
```

### Explicação do fluxo

O frontend comunica-se com a API Django. Existem **dois caminhos de processamento** que não compartilham estado:

1. **Caminho Legacy (vermelho):** `/api/chat` → `run_orchestrator()` → OpenJarvis + Ollama. Usa `chat-history.sqlite3`.
2. **Caminho Modular (azul):** `/api/runtime/message` → `ConversationManager` → `BackgroundExecutionRuntime`. Usa `oros.sqlite3`.

O sistema de voz tem **três camadas** (legacy `voice.py`, novo `voice_manager/`, e realtime `speech/realtime/`). A camada `intelligence/` (roxa) existe paralelamente ao `DefaultModelRouter` do core, mas sem integração clara no fluxo principal.

---

## Diagrama 2 — Fluxo Completo de uma Conversa

```mermaid
flowchart TD
    A[Usuário envia mensagem] --> B{Endpoint}
    B -->|POST /api/chat| C[views.chat → _run_chat_turn]
    B -->|POST /api/runtime/message| D[views.runtime_message → ConversationalRuntime.handle_message]

    C --> E[_normalize_user_question correções fonéticas PT-BR]
    E --> F[_gather_live_grounding memória FTS5 + Sentinel + projetos + janelas]
    F --> G[select_tools_for_query regras keyword → ferramentas]
    G --> H[_build_system_prompt XML persona + regras + grounding]
    H --> I[run_orchestrator OpenJarvis OrchestratorAgent + Ollama]
    I --> J{Ollama disponível?}
    J -->|Não| K[Fallback HuggingFace API]
    J -->|Sim| L{Modelo suporta function calling?}
    L -->|Não| M[Fallback direto Ollama /api/chat sem ferramentas]
    L -->|Sim| N[OrchestratorAgent roda até 5 turnos com ferramentas]
    N --> O{Guardian Gate permite?}
    O -->|Não| P[Pending approval → aguarda usuário]
    O -->|Sim| Q[Executa ferramenta → resultado volta ao LLM]
    Q --> N
    N --> R[polish_oros_answer limpa resposta]
    R --> S[_persist_chat_turn salva chat-history.sqlite3]
    S --> T[JsonResponse com answer, steps, tools_used, latency_ms]

    D --> U{Matcher gatilho determinístico?}
    U -->|Sim| V[Background task via JobQueue → handler]
    U -->|Não| W{direct_responder configurado?}
    W -->|Sim| X[LLM resposta direta]
    W -->|Não| Y[Resposta determinística do ResponseHandler]
    V --> Z[Task state transitions + eventos EventBus]
    X --> AA[Salva mensagem em oros.sqlite3]
    Y --> AA
    AA --> AB[JsonResponse ok]

    style A fill:#e1f5e1
    style T fill:#e1f5e1
    style AB fill:#e1f5e1
    style I fill:#fff3e6
    style N fill:#fff3e6
    style C fill:#ffe6e6,stroke:#990000
    style D fill:#e6f3ff,stroke:#0066cc
```

### Explicação do fluxo

**Caminho Legacy (texto, `/api/chat`):** A mensagem passa por normalização fonética, grounding ao vivo (memória aprendida, Sentinel, projetos, janelas Hyprland), seleção de ferramentas por regras keyword, construção de prompt XML, chamada ao OrchestratorAgent + Ollama (até 5 turnos com tool calling), Guardian Gate para ações de risco, e finalmente resposta polida e persistida em `chat-history.sqlite3`.

**Caminho Modular (`/api/runtime/message`):** A mensagem passa por `_match_trigger()` (gatilhos determinísticos como "saúde do sistema"), `_handle_task_control()` (controle de tarefas), ou `direct_responder` (não configurado por padrão). Se houver gatilho, submete uma tarefa ao `BackgroundExecutionRuntime`. Caso contrário, retorna resposta determinística. Persiste em `oros.sqlite3`.

---

## Diagrama 3 — Pipeline de Voz

```mermaid
flowchart LR
    subgraph Capture [Captura]
        MIC[Microfone browser / PipeWire wake daemon]
        CAP[ContinuousAudioCapture - frames PCM 16kHz]
    end

    subgraph PreProcess [Pré-processamento]
        AEC[SoftwareEchoCanceller - cancela eco de playback]
        BARG[BargeInController - detecta interrupção do usuário]
        VAD[StreamingVad - speech_started/frame/ended]
    end

    subgraph ASR [Transcrição]
        ASR_ENG[WindowedStreamingAsrEngine Faster-Whisper / Nemotron]
        PARTIAL[Eventos PARTIAL transcritos]
        FINAL[Evento FINAL - transcrição confirmada]
    end

    subgraph Turn [Gerenciamento de Turno]
        TURN_MGR[VoiceTurnManager]
        DET{Gatilho determinístico / notícias?}
        LLM_STREAM[InferenceRuntime.stream_infer - LLM streaming]
        TTS_PIPE[IncrementalTtsPipeline - segmentação de texto]
    end

    subgraph TTS [Síntese]
        TTS_ENG[RoutingIncrementalTtsEngine → Piper / Edge / ElevenLabs]
        PLAY[ContinuousAudioPlayback - reprodução PCM]
    end

    subgraph Events [Eventos SSE]
        DISP[VoiceEventDispatcher]
        SSE[SSE /api/voice/realtime/events]
    end

    MIC --> CAP
    CAP --> AEC
    AEC --> BARG
    BARG -->|interrompe| INT[Interrupt - cancela TTS/LLM → volta a ouvir]
    BARG --> VAD
    VAD -->|speech_started| ASR_ENG
    VAD -->|speech_frame| ASR_ENG
    VAD -->|speech_ended| ASR_ENG
    ASR_ENG --> PARTIAL
    ASR_ENG --> FINAL
    FINAL --> TURN_MGR
    TURN_MGR --> DET
    DET -->|Sim| RESP_DET[Resposta direta sem LLM]
    DET -->|Não| LLM_STREAM
    LLM_STREAM --> TTS_PIPE
    TTS_PIPE --> TTS_ENG
    TTS_ENG --> PLAY
    PLAY -->|nível de áudio| DISP
    TURN_MGR --> DISP
    DISP --> SSE
    RESP_DET --> TTS_PIPE

    style MIC fill:#e1f5e1
    style PLAY fill:#e1f5e1
    style INT fill:#ffe6e6
    style LLM_STREAM fill:#e6f3ff
    style TURN_MGR fill:#e6f3ff
```

### Explicação do fluxo

O áudio do microfone passa por: **AEC** (cancelamento de eco usando referência de playback) → **Barge-in** (detecta interrupção do usuário durante THINKING/SPEAKING) → **VAD** (detecta início/fim de fala) → **ASR** (transcrição streaming com eventos PARTIAL e FINAL). Quando o FINAL é confirmado, o `VoiceTurnManager` verifica gatilhos determinísticos. Se não houver, chama o LLM via `InferenceRuntime.stream_infer()`. Os chunks de LLM são segmentados pelo `IncrementalTtsPipeline` e enviados para TTS (Piper/Edge/ElevenLabs), reproduzidos pelo `ContinuousAudioPlayback`. Eventos são publicados via `VoiceEventDispatcher` para SSE. O barge-in cancela a geração atual e retorna ao estado de escuta.

---

## Diagrama 4 — Fluxo de Inteligência e Seleção de Modelos

```mermaid
flowchart TD
    A[ModelRequest - mensagem + ferramentas + metadados] --> B[DefaultModelRouter.select_profile]
    B --> C{strategy == fixed?}
    C -->|Sim| D[default_profile]
    C -->|Não| E{complexity/deep ou tools>3?}
    E -->|Sim| F[DEEP_REASONING]
    E -->|Não| G{task_kind specialist?}
    G -->|Sim| H[SPECIALIST]
    G -->|Não| I{task_kind knowledge?}
    I -->|Sim| J[KNOWLEDGE]
    I -->|Não| K[default_profile GENERAL]

    D & F & H & J & K --> L[DefaultModelRouter.route]
    L --> M{vrambudget suficiente?}
    M -->|Não| N[fallback: modelo menor ou vram_budget_fallback]
    M -->|Sim| O[seleção por perfil do catálogo Ollama]
    N & O --> P[RoutingDecision - provider, runtime, model_name, unload flags]

    P --> Q[InferenceRuntime._prepare_and_route]
    Q --> R[InferenceManager.lease - fila por prioridade]
    R --> S[provedor.infer - Ollama local / llama.cpp / OpenAI]
    S --> T{erro do provedor?}
    T -->|Sim e não openai| U[fallback: exclui modelo, re-route, tenta novamente]
    T -->|Não| V[ModelResponse + ModelUsage]
    U --> V

    subgraph Intelligence_Camada [Camada intelligence - paralela/subordinada]
        MS[ModelSelector - pontuação por health/circuit/quota]
        EA[ExecutionAdapter - despacha adaptador por provider_id]
        LL[LiteLLMAdapter - cloud]
        CB[CircuitBreaker + HealthMonitor + QuotaManager]
    end

    MS -.-> P
    EA -.-> S
    CB -.-> MS
    LL -.-> EA

    style A fill:#e1f5e1
    style V fill:#e1f5e1
    style P fill:#e6f3ff
    style Intelligence_Camada fill:#f0e6ff,stroke:#6600cc,stroke-dasharray: 5 5
```

### Explicação do fluxo

O `DefaultModelRouter.select_profile()` escolhe um perfil (knowledge/general/specialist/deep_reasoning) baseado em complexidade, `task_kind`, qualidade, recursos e latência. O `route()` então seleciona o modelo do catálogo respeitando orçamento de VRAM, capacidades (tools, structured output) e preferência de runtime. A `InferenceRuntime` adquire um lease pelo `InferenceManager` (fila por prioridade) e chama o provedor. Se o provedor falhar (e não for OpenAI/estrito), faz fallback excluindo o modelo falho.

A camada `intelligence/` (roxa, tracejada) existe paralelamente: `ModelSelector` pontua provedores por health/circuit/quota, `ExecutionAdapter` despacha adaptadores, e `LiteLLMAdapter` é o gateway cloud. No entanto, **não há evidência de que `ModelSelector` seja chamado no fluxo principal de chat** — ele é descrito em seu próprio docstring como "subordinado" ao `model_router.py`.

---

## Diagrama 5 — Execução de Ferramentas e Integrações

```mermaid
flowchart TD
    A[Intenção do usuário] --> B[LLM decide usar ferramenta]
    B --> C{Tipo de ferramenta}

    C -->|Legado OpenJarvis BaseTool| D[run_orchestrator → OrchestratorAgent chama tool]
    C -->|Modular ToolRegistry| E[CognitiveEngine.answer → tool_use.execute]

    D --> F[_guardian_gate - verifica run_shell/code/antigravity/vault_write]
    F -->|Negado| G[Pending approval - aguarda usuário aprovar]
    F -->|Permitido| H[Executa ferramenta]
    G -->|Aprovado| H

    E --> I[ExecutionGateway - PermissionManager + ApprovalManager + EvidenceTracker]
    I -->|Não autorizado| J[Bloqueado + log de evidência]
    I -->|Autorizado| K[Executa via CommandExecutor / AntigravityAdapter / web tools]

    H --> L[Resultado volta ao LLM como observação de ferramenta]
    K --> L
    L --> M[LLM gera resposta final com base no resultado]

    subgraph Ferramentas_Conhecidas [Ferramentas implementadas]
        TS[get_current_time]
        LP[list_projects]
        VR[vault_read_or_search / vault_write_note]
        DC[desktop_context]
        SH[system_health]
        RS[run_shell]
        WS[web_search]
        RD[research_documents]
        OF[open_or_focus]
        CW[code_with_antigravity]
        MS2[memory_search / save_learning]
        PS[present_on_screen]
    end

    subgraph Integrações_Externas [Integrações]
        OLL[Ollama - modelo local]
        AGY[Antigravity CLI - agy]
        OBS[Obsidian Vault]
        HYP[Hyprland desktop]
        WEB[Pesquisa web / SearXNG]
        GUARD[Guardian Gate - aprovação de risco]
    end

    TS & LP & VR & DC & SH & RS & WS & RD & OF & CW & MS2 & PS --> H & K

    style A fill:#e1f5e1
    style M fill:#e1f5e1
    style G fill:#ffe6e6
    style J fill:#ffe6e6
    style Ferramentas_Conhecidas fill:#e6f3ff
    style Integrações_Externas fill:#f0f0f0
```

### Explicação do fluxo

Existem **dois sistemas de ferramentas** paralelos:

1. **Legado (OpenJarvis BaseTool):** Usado pelo `run_orchestrator()`. O `OrchestratorAgent` chama ferramentas diretamente, com `_guardian_gate()` fazendo verificação inline para ações de risco (`run_shell`, `code_with_antigravity`, `vault_write_note`, `open_or_focus`). Se negado, gera `Pending approval` e aguarda o usuário.

2. **Modular (ToolRegistry + ExecutionGateway):** Usado pelo `CognitiveEngine.answer()`. Passa pelo `ExecutionGateway` que combina `PermissionManager`, `ApprovalManager` e `EvidenceTracker`. Se não autorizado, é bloqueado com log de evidência.

Ambos retornam o resultado ao LLM como observação de ferramenta, que gera a resposta final.

---

## Diagrama 6 — Dependências Internas

```mermaid
graph TD
    subgraph Views [Camada de Entrada]
        views[backend/views.py - Django views]
        urls[backend/urls.py]
    end

    subgraph Bootstrap [DI Container]
        bootstrap[backend/app/bootstrap.py - create_application]
        lifecycle[backend/app/lifecycle.py - OrosApplication]
    end

    subgraph Core [Core Modular]
        app_ctx[backend/core/application_context.py]
        model_router[backend/core/model_router.py]
        orchestrator_core[backend/core/orchestrator.py - CoreOrchestrator]
        event_bus[backend/core/event_bus.py]
        policy_mgr[backend/core/policy_manager.py]
        planning[backend/core/planning_engine.py]
    end

    subgraph Runtime [Runtime]
        conv_rt[backend/runtime/conversation/conversation_manager.py]
        bg_rt[backend/runtime/background/ - JobQueue, TaskSupervisor, Worker]
    end

    subgraph Inferência [Inferência]
        inf_rt[backend/infrastructure/models/inference_runtime.py]
        inf_mgr[backend/infrastructure/models/inference_manager.py]
        providers[backend/infrastructure/models/*_provider.py]
        consumption[backend/infrastructure/models/consumption.py]
    end

    subgraph Intelligence [Inteligência Paralela]
        int_sel[backend/intelligence/orchestrator/selector.py]
        int_adapter[backend/intelligence/providers/adapter.py]
        int_litellm[backend/intelligence/gateway/litellm_client.py]
        int_registry[backend/intelligence/providers/registry.py]
    end

    subgraph Cognição [Cognição]
        cog[backend/cognition/engine.py]
        ctx_eng[backend/cognition/context_engine.py]
        tool_use[backend/cognition/tool_use.py]
    end

    subgraph Voz [Voz]
        voice[backend/voice.py]
        voice_mgr[backend/voice_manager/]
        voice_rt[backend/speech/realtime/]
    end

    subgraph Legacy [Legado OpenJarvis]
        oj_orch[backend/orchestrator.py - run_orchestrator]
        rag[backend/rag.py]
    end

    subgraph Persistência [Persistência]
        db[backend/infrastructure/persistence/database.py - SQLite]
        repos[backend/infrastructure/persistence/repositories/]
        migrations[backend/infrastructure/persistence/migrations/ - v001 a v020]
    end

    views --> bootstrap
    views --> oj_orch
    views --> conv_rt
    bootstrap --> app_ctx
    bootstrap --> model_router
    bootstrap --> inf_rt
    bootstrap --> cog
    bootstrap --> voice_rt
    bootstrap --> voice_mgr
    bootstrap --> int_sel
    bootstrap --> int_adapter
    bootstrap --> db

    app_ctx --> model_router
    app_ctx --> event_bus
    app_ctx --> policy_mgr
    app_ctx --> planning
    conv_rt --> bg_rt
    cog --> inf_rt
    cog --> ctx_eng
    cog --> tool_use
    inf_rt --> model_router
    inf_rt --> providers
    inf_rt --> inf_mgr
    inf_rt --> consumption
    int_adapter --> int_litellm
    int_sel -.-> model_router
    voice_mgr --> voice_rt
    oj_orch --> rag

    db --> repos
    repos --> migrations

    style bootstrap fill:#fff3e6,stroke:#cc6600
    style views fill:#e1f5e1
    style Core fill:#e6f3ff
    style Inteligência fill:#f0e6ff,stroke:#6600cc,stroke-dasharray: 5 5
    style Legado fill:#ffe6e6,stroke:#990000,stroke-dasharray: 5 5

    linkStyle 0 stroke:#ff0000,stroke-width:2px
    linkStyle 1 stroke:#ff0000,stroke-width:2px
```

### Explicação do acoplamento

O `bootstrap.py` é o **ponto central de acoplamento elevado**: ele constrói e injeta praticamente todos os componentes do sistema (~80 objetos). As ligações vermelhas grossas destacam que `views.py` depende diretamente tanto do caminho legacy (`oj_orch`) quanto do modular (`conv_rt`), e que `bootstrap` depende de quase tudo.

A camada `Inteligência` (roxa, tracejada) está acoplada ao `model_router` apenas por uma ligação tracejada (`.->`), indicando que `ModelSelector` não afeta diretamente a decisão de rota no fluxo atual.

O `OrosApplication` (`lifecycle.py`) agrega todos os componentes como atributos, tornando a aplicação um "god object" de ciclo de vida.

---

## Diagrama 7 — OROS Simplificado (Proposta Futura)

> **IMPORTANTE:** Este diagrama representa uma **arquitetura proposta**, não o sistema atual. Ele preserva todas as funcionalidades existentes e reduz fragmentações e duplicações comprovadas.

```mermaid
graph TB
    subgraph Frontend [Frontend SPA]
        UI[UI / Realtime Voice]
    end

    subgraph API_Gateway [API Gateway Único - Django views]
        CHAT[POST /api/chat - único ponto de entrada]
        VOICE[POST /api/voice/*]
        TOOLS[POST /api/tools/*]
        VAULT[POST /api/vault/*]
    end

    subgraph Runtime_Unificado [Runtime Unificado]
        APP[Application singleton]
        CTX[Application Context - DI]
        CONV[Conversational Runtime - uma sessão por usuário]
        BGR[Background Runtime - tarefas assíncronas]
    end

    subgraph Modelo [Camada de Modelo Única]
        ROUTER[Model Router - seleção de perfil + provedor]
        INFER[Inference Runtime - Ollama local + fallback cloud]
        INFER_MGR[Inference Manager - lease + idle unload]
    end

    subgraph Voz_Unificada [Voz Única]
        STT[STT - Faster-Whisper streaming]
        TTS[TTS - Edge/Piper/ElevenLabs via um gerenciador]
        VAD[VAD + Barge-in]
        PIPELINE[Pipeline full-duplex]
    end

    subgraph Ferramentas [Ferramentas Únicas]
        TOOL_REG[Tool Registry - shell, web, antigravity, vault, desktop]
        GATEWAY[Execution Gateway - Guardian + aprovação]
    end

    subgraph Memória [Memória]
        CHAT_DB[(SQLite único - conversas + contexto)]
        VECTOR[FTS5 + opcional vetorial]
    end

    UI --> API_Gateway
    API_Gateway --> CHAT
    API_Gateway --> VOICE
    API_Gateway --> TOOLS
    API_Gateway --> VAULT
    CHAT --> CONV
    VOICE --> PIPELINE
    TOOLS --> TOOL_REG
    VAULT --> TOOL_REG
    CONV --> ROUTER
    CONV --> BGR
    ROUTER --> INFER
    INFER --> INFER_MGR
    PIPELINE --> STT
    PIPELINE --> TTS
    TOOL_REG --> GATEWAY
    GATEWAY --> CHAT_DB
    CONV --> CHAT_DB
    TOOL_REG --> CHAT_DB

    style PIPELINE fill:#e6f3ff
    style TOOL_REG fill:#e6f3ff
    style CHAT_DB fill:#e1f5e1
    style API_Gateway fill:#e1f5e1
    style Runtime_Unificado fill:#e1f5e1
    style Modelo fill:#e6f3ff
    style Voz_Unificada fill:#e6f3ff

    note right of ROUTER: Substitui DefaultModelRouter + ModelSelector
    note right of TOOL_REG: Substitui BaseTools legado + ToolRegistry modular
    note right of CHAT_DB: Unifica chat-history.sqlite3 + oros.sqlite3
    note right of PIPELINE: Unifica voice.py + voice_manager/ + speech/realtime/
```

### Diferença entre atual e proposta

| Aspecto | Atual (Diagrama 1) | Proposta (Diagrama 7) |
|---------|-------------------|----------------------|
| Pontos de entrada de chat | 2 (`/api/chat` + `/api/runtime/message`) | 1 único |
| Bancos de conversação | 2 (`chat-history.sqlite3` + `oros.sqlite3`) | 1 único |
| Sistemas de voz | 3 (`voice.py`, `voice_manager/`, `speech/realtime/`) | 1 unificado |
| Configuração de voz | 2 arquivos (`voice-settings.json` + `active_voice_config.json`) | 1 arquivo |
| Roteador de modelo | 2 (`DefaultModelRouter` + `ModelSelector`) | 1 único |
| Ferramentas | 2 sistemas (BaseTools legado + ToolRegistry modular) | 1 registro unificado |

---

**Próximo documento:** `DUPLICATIONS_AND_COMPLEXITY.md` — Responsabilidades duplicadas, abstrações desnecessárias, acoplamento, complexidade sem benefício comprovado.
