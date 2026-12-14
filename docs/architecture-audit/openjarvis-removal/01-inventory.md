# 01 — Inventário da Cópia Incorporada do OpenJarvis

**Data da auditoria:** 11 de dezembro de 2026  
**Diretório raiz:** `vendor/OpenJarvis/`  
**Origem:** Cópia incorporada (vendored) do repositório OpenJarvis  
**Licença:** Apache-2.0 (conforme `vendor/OpenJarvis/pyproject.toml`)

---

## Estrutura de Diretórios

```
vendor/OpenJarvis/
├── pyproject.toml              # Manifesto do projeto OpenJarvis
├── uv.lock                     # Lockfile de dependências Python do OpenJarvis
├── frontend/                   # SPA frontend (React/Tauri) do OpenJarvis — NÃO usado pelo OROS
├── rust/                       # Crates Rust do OpenJarvis — NÃO usado pelo OROS
├── configs/                    # Configurações de exemplo do OpenJarvis
├── examples/                   # Exemplos de uso do OpenJarvis
└── src/openjarvis/             # Código-fonte Python do OpenJarvis
    ├── a2a/                    # Agent-to-Agent protocol
    ├── agents/                 # Agentes (OrchestratorAgent, etc.) — USADO pelo OROS
    ├── analytics/              # Analytics e telemetria
    ├── bench/                  # Benchmarks
    ├── channels/               # Canais de comunicação (WhatsApp, Slack, etc.)
    ├── cli/                    # CLI do OpenJarvis
    ├── connectors/             # Conectores (Google, Obsidian, etc.)
    ├── core/                   # Core (events, types, registry, config, paths) — USADO pelo OROS
    ├── daemon/                 # Daemon do OpenJarvis
    ├── engine/                 # Engines de inferência (Ollama, etc.) — USADO pelo OROS
    ├── evals/                  # Framework de avaliação
    ├── intelligence/           # Camada de inteligência (model catalog, etc.)
    ├── learning/               # Aprendizado / fine-tuning
    ├── mcp/                    # Model Context Protocol
    ├── memory/                 # Sistema de memória
    ├── mining/                 # Mineração (Pearl, etc.)
    ├── operators/              # Operadores
    ├── prompt/                 # Templates de prompt
    ├── recipes/                # Receitas de automação
    ├── scheduler/              # Agendador
    ├── sdk.py                  # SDK público
    ├── security/               # Segurança (guardrails, etc.)
    ├── server/                 # Servidor HTTP do OpenJarvis
    ├── sessions/               # Gerenciamento de sessões
    ├── skills/                 # Sistema de skills
    ├── speech/                 # STT/TTS (faster-whisper, elevenlabs) — PARCIALMENTE USADO
    ├── system/                 # Sistema (builder, orchestrator)
    ├── telemetry/              # Telemetria
    ├── templates/              # Templates de agente
    ├── tools/                  # Ferramentas (BaseTool, storage, etc.) — USADO pelo OROS
    ├── traces/                 # Traces
    └── workflow/               # Workflow engine
```

---

## Inventário de Componentes Python (src/openjarvis/)

| Arquivo/módulo | Origem provável | Responsabilidade | Situação |
|---|---|---|---|
| `src/openjarvis/__init__.py` | Original | Inicialização do pacote, versão, exports lazy do SDK | Utilizado (via `import openjarvis` no bridge) |
| `src/openjarvis/core/__init__.py` | Original | Re-exports de registries e types | Utilizado (indireto) |
| `src/openjarvis/core/events.py` | Original | EventBus, EventType, Event — pub/sub | **Utilizado** (by orchestrator.py) |
| `src/openjarvis/core/types.py` | Original | Conversation, Message, Role, ToolCall, ToolResult, etc. | **Utilizado** (by orchestrator.py) |
| `src/openjarvis/core/registry.py` | Original | RegistryBase, AgentRegistry, EngineRegistry, etc. | Utilizado (indireto) |
| `src/openjarvis/core/config.py` | Original | load_config(), hardware detection, JarvisConfig | Utilizado (indireto, via BaseAgent.__init__) |
| `src/openjarvis/core/paths.py` | Original | Resolução de diretórios (~/.openjarvis, etc.) | Utilizado (indireto, via config.py) |
| `src/openjarvis/core/utils.py` | Original | Utilitários de processo | Não utilizado diretamente |
| `src/openjarvis/agents/__init__.py` | Original | Inicialização do pacote agents | Não utilizado diretamente |
| `src/openjarvis/agents/_stubs.py` | Adaptado | BaseAgent, ToolUsingAgent, AgentContext, AgentResult | **Utilizado** (by orchestrator.py) |
| `src/openjarvis/agents/orchestrator.py` | Original | OrchestratorAgent — loop multi-turno com tool calling | **Utilizado** (by orchestrator.py) |
| `src/openjarvis/agents/loop_guard.py` | Original | Detecção de loops de chamada de ferramenta | Opcional (try/except ImportError) |
| `src/openjarvis/agents/hybrid/*` | Original | Agentes híbridos (Archon, Conductor, etc.) | Não utilizado |
| `src/openjarvis/agents/simple.py` | Original | Agente simples | Não utilizado |
| `src/openjarvis/agents/operative.py` | Original | Agente operativo | Não utilizado |
| `src/openjarvis/agents/orchestrator.py` | Original | (dup) — veja acima | — |
| `src/openjarvis/agents/tools.py` | Original | (não existe, veja tools/_stubs.py) | — |
| `src/openjarvis/agents/tool_resolver.py` | Original | Resolvedor de ferramentas | Não utilizado |
| `src/openjarvis/engine/__init__.py` | Original | Inicialização do pacote engine | Não utilizado diretamente |
| `src/openjarvis/engine/_stubs.py` | Original | InferenceEngine, StreamChunk, ResponseFormat | **Utilizado** (indireto, via ollama.py) |
| `src/openjarvis/engine/_base.py` | Original | EngineConnectionError, utilitários compartilhados | **Utilizado** (indireto, via ollama.py) |
| `src/openjarvis/engine/_http_async.py` | Original | AsyncHTTPEngineMixin, STREAM_TRANSPORT_ERRORS | **Utilizado** (indireto, via ollama.py) |
| `src/openjarvis/engine/ollama.py` | Original | OllamaEngine — engine de inferência local | **Utilizado** (by orchestrator.py) |
| `src/openjarvis/engine/cloud.py` | Original | Engine de inferência cloud | Não utilizado |
| `src/openjarvis/engine/litellm.py` | Original | Engine LiteLLM | Não utilizado |
| `src/openjarvis/engine/multi.py` | Original | Engine multiplexado | Não utilizado |
| `src/openjarvis/tools/__init__.py` | Original | Inicialização do pacote tools | Não utilizado diretamente |
| `src/openjarvis/tools/_stubs.py` | Original | BaseTool, ToolSpec, ToolExecutor | **Utilizado** (by orchestrator.py) |
| `src/openjarvis/tools/storage/__init__.py` | Original | Inicialização do pacote storage | Não utilizado diretamente |
| `src/openjarvis/tools/storage/_stubs.py` | Original | MemoryBackend, RetrievalResult | Utilizado (indireto, via sqlite.py) |
| `src/openjarvis/tools/storage/sqlite.py` | Original | SQLiteMemory — backend FTS5 com dependência Rust | **Não utilizado** (apenas checado em runtime_info) |
| `src/openjarvis/tools/storage/dense.py` | Original | Backend de busca densa | Não utilizado |
| `src/openjarvis/tools/storage/hybrid.py` | Original | Backend híbrido | Não utilizado |
| `src/openjarvis/tools/storage/sqlite.py` | Original | (dup) | — |
| `src/openjarvis/speech/__init__.py` | Original | Inicialização do pacote speech | Não utilizado diretamente |
| `src/openjarvis/speech/_stubs.py` | Original | Segment, SpeechBackend, TranscriptionResult | Utilizado (indireto, via faster_whisper.py) |
| `src/openjarvis/speech/tts.py` | Original | TTSBackend, TTSResult | Utilizado (indireto, via elevenlabs_tts.py) |
| `src/openjarvis/speech/faster_whisper.py` | Original | FasterWhisperBackend — backend STT local | **Utilizado** (by voice.py) |
| `src/openjarvis/speech/elevenlabs_tts.py` | Original | _elevenlabs_synthesize — TTS ElevenLabs | **Utilizado** (by voice.py) |
| `src/openjarvis/speech/deepgram.py` | Original | Backend Deepgram | Não utilizado |
| `src/openjarvis/speech/cartesia_tts.py` | Original | Backend Cartesia | Não utilizado |
| `src/openjarvis/speech/kokoro_tts.py` | Original | Backend Kokoro | Não utilizado |
| `src/openjarvis/speech/openai_tts.py` | Original | Backend OpenAI TTS | Não utilizado |
| `src/openjarvis/speech/openai_whisper.py` | Original | Backend OpenAI Whisper | Não utilizado |
| `src/openjarvis/intelligence/__init__.py` | Original | Inicialização do pacote intelligence | Não utilizado diretamente |
| `src/openjarvis/intelligence/model_catalog.py` | Original | Catálogo de modelos | Não utilizado pelo OROS |
| `src/openjarvis/sdk.py` | Original | SDK público (Jarvis, etc.) | Não utilizado |
| `src/openjarvis/_rust_bridge.py` | Original | Ponte para extensão Rust openjarvis_rust | Utilizado (indireto, via sqlite.py — não usado) |
| `src/openjarvis/security/__init__.py` | Original | Inicialização do pacote security | Não utilizado diretamente |
| `src/openjarvis/security/file_utils.py` | Original | secure_mkdir, secure_create, secure_write_text | Utilizado (indireto, via config.py) |
| `src/openjarvis/security/guardrails.py` | Original | Guardrails de segurança | Não utilizado |
| `src/openjarvis/memory/__init__.py` | Original | Inicialização do pacote memory | Não utilizado diretamente |
| `src/openjarvis/memory/service.py` | Original | Serviço de memória | Não utilizado |
| `src/openjarvis/memory/store.py` | Original | Armazenamento de memória | Não utilizado |
| `src/openjarvis/channels/*` | Original | Canais de comunicação | Não utilizados |
| `src/openjarvis/connectors/*` | Original | Conectores externos | Não utilizados |
| `src/openjarvis/cli/*` | Original | CLI do OpenJarvis | Não utilizados |
| `src/openjarvis/server/*` | Original | Servidor HTTP do OpenJarvis | Não utilizado |
| `src/openjarvis/learning/*` | Original | Aprendizado/fine-tuning | Não utilizado |
| `src/openjarvis/evals/*` | Original | Framework de avaliação | Não utilizado |
| `src/openjarvis/workflow/*` | Original | Workflow engine | Não utilizado |
| `src/openjarvis/skills/*` | Original | Sistema de skills | Não utilizado |
| `src/openjarvis/sessions/*` | Original | Gerenciamento de sessões | Não utilizado |
| `src/openjarvis/mcp/*` | Original | Model Context Protocol | Não utilizado |
| `src/openjarvis/system/*` | Original | Sistema (builder, orchestrator) | Não utilizado |
| `src/openjarvis/telemetry/*` | Original | Telemetria | Não utilizado |
| `src/openjarvis/templates/*` | Original | Templates de agente | Não utilizado |
| `src/openjarvis/traces/*` | Original | Traces | Não utilizado |
| `src/openjarvis/daemon/*` | Original | Daemon do OpenJarvis | Não utilizado |
| `src/openjarvis/operators/*` | Original | Operadores | Não utilizado |
| `src/openjarvis/mining/*` | Original | Mineração (Pearl) | Não utilizado |
| `src/openjarvis/recipes/*` | Original | Receitas de automação | Não utilizado |
| `src/openjarvis/a2a/*` | Original | Agent-to-Agent protocol | Não utilizado |
| `src/openjarvis/bench/*` | Original | Benchmarks | Não utilizado |
| `src/openjarvis/analytics/*` | Original | Analytics | Não utilizado |
| `src/openjarvis/prompt/*` | Original | Templates de prompt | Não utilizado |
| `src/openjarvis/sandbox/*` | Original | Sandbox | Não utilizado |
| `frontend/` | Original | SPA frontend (React/Tauri) | **Não utilizado** pelo OROS |
| `rust/` | Original | Crates Rust | **Não utilizado** pelo OROS |

---

## Componentes que NÃO pertencem ao OpenJarvis mas estão no diretório

Não foram encontrados componentes não-OpenJarvis dentro de `vendor/OpenJarvis/`. Todo o conteúdo do diretório pertence ao projeto OpenJarvis.

---

## Observações

- O frontend (`frontend/`) e as crates Rust (`rust/`) do OpenJarvis são completamente independentes do OROS e não são importados nem referenciados por nenhum código Python do OROS.
- Muitos módulos Python dentro de `src/openjarvis/` existem mas não são importados pelo OROS (agents/hybrid, engine/cloud, channels, connectors, cli, server, learning, evals, workflow, skills, etc.).
- A dependência do OROS está concentrada em um subconjunto pequeno e específico de módulos OpenJarvis (ver seção 02).

**Próximo documento:** `02-dependency-map.md` — Mapeamento de imports e dependências.
