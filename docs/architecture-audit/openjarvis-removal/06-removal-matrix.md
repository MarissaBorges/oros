# 06 — Matriz de Decisão: Remoção do OpenJarvis

**Data da auditoria:** 11 de dezembro de 2026  
**Critérios de classificação:**
- **PRESERVAR:** já pertence ao OROS e deve continuar.
- **MIGRAR:** funcionalidade necessária ainda depende da cópia do OpenJarvis.
- **INCORPORAR:** código pequeno que pode ser incorporado a um módulo existente do OROS.
- **SUBSTITUIR:** dependência externa com alternativa adequada já presente no OROS.
- **REMOVER:** código comprovadamente sem utilização.
- **INVESTIGAR:** evidências insuficientes.

---

## Matriz Consolidada

| Componente | Origem | Uso real | Dependências | Decisão | Justificativa |
|---|---|---|---|---|---|
| `openjarvis.agents._stubs` (BaseAgent, ToolUsingAgent, AgentContext, AgentResult) | OpenJarvis original | Sim — `backend/orchestrator.py` usa `AgentContext`, `OrchestratorAgent` herda de `ToolUsingAgent` | `openjarvis.core.config`, `openjarvis.core.events`, `openjarvis.core.types`, `openjarvis.engine._stubs` | **MIGRAR** | `OrchestratorAgent` é o core do loop de conversação `/api/chat`. `AgentContext` é um container de dados simples. `BaseAgent` fornece helpers de evento e geração. Precisa ser reimplementado no OROS antes da remoção. |
| `openjarvis.agents.orchestrator` (OrchestratorAgent) | OpenJarvis original | Sim — `backend/orchestrator.py` linha 226 instancia `OrchestratorAgent` para loop multi-turno com tool calling | `openjarvis.agents._stubs`, `openjarvis.core.events`, `openjarvis.core.registry`, `openjarvis.core.types`, `openjarvis.engine._stubs`, `openjarvis.tools._stubs` | **MIGRAR** | O loop de function calling multi-turno é a funcionalidade central do `/api/chat`. O OROS não tem equivalente próprio. |
| `openjarvis.core.events` (EventBus, EventType, Event) | OpenJarvis original | Sim — `backend/orchestrator.py` assina `TOOL_CALL_START`/`TOOL_CALL_END` e publica eventos | Nenhuma (standalone) | **INCORPORAR** | O OROS já tem `backend/core/event_bus.py` com `EventBus`, `StandardEventType`, `Event`. Os tipos de evento do OpenJarvis (`INFERENCE_START`, `TOOL_CALL_START`, etc.) podem ser mapeados para `StandardEventType` existente. |
| `openjarvis.core.types` (Conversation, Message, Role, ToolCall, ToolResult) | OpenJarvis original | Sim — usado para construir mensagens para o LLM e resultados de ferramenta | Nenhuma (standalone) | **INCORPORAR** | O OROS já tem `backend/contracts/models.py` com `ModelMessage`, `ModelResponse`, etc. e `backend/contracts/tools.py` com `ToolDefinition`. Os tipos podem ser mapeados. |
| `openjarvis.engine.ollama` (OllamaEngine) | OpenJarvis original | Sim — `backend/orchestrator.py` linha 1221 instancia `OllamaEngine` para falar com Ollama | `openjarvis.core.registry`, `openjarvis.core.types`, `openjarvis.engine._base`, `openjarvis.engine._http_async`, `openjarvis.engine._stubs`, `httpx` | **MIGRAR** | O OROS tem `backend/infrastructure/models/local_provider.py` (`OllamaModelProvider`) que já faz a mesma coisa. O caminho legacy usa `OllamaEngine` diretamente; pode ser migrado para o provedor próprio. |
| `openjarvis.engine._stubs` (InferenceEngine, StreamChunk, ResponseFormat) | OpenJarvis original | Sim — usado indiretamente por `ollama.py` | `openjarvis.core.types` | **INCORPORAR** | O OROS tem `backend/contracts/models.py` (`ModelRequest`, `ModelResponse`) e `backend/contracts/voice.py` (`LlmStreamChunk`). |
| `openjarvis.engine._base` (EngineConnectionError, utilitários) | OpenJarvis original | Sim — usado indiretamente por `ollama.py` | `openjarvis.core.types`, `openjarvis.engine._stubs` | **INCORPORAR** | Utilitários simples de tratamento de erro de engine. |
| `openjarvis.engine._http_async` (AsyncHTTPEngineMixin, STREAM_TRANSPORT_ERRORS) | OpenJarvis original | Sim — usado indiretamente por `ollama.py` | `openjarvis.engine._base`, `httpx` | **INCORPORAR** | Mixin de streaming HTTP. O OROS já usa `httpx` diretamente em vários lugares. |
| `openjarvis.tools._stubs` (BaseTool, ToolSpec, ToolExecutor) | OpenJarvis original | Sim — `backend/orchestrator.py` classes de ferramentas herdam de `BaseTool` | `openjarvis.core.events`, `openjarvis.core.types` | **MIGRAR** | As 13 ferramentas do OROS (`GetCurrentTimeTool`, `ListProjectsTool`, etc.) herdam de `BaseTool`. O OROS tem `backend/cognition/tool_use.py` (`ToolRegistry`) mas as classes de ferramenta legacy herdam de `BaseTool` do OpenJarvis. |
| `openjarvis.core.config` (load_config) | OpenJarvis original | Sim — chamado por `BaseAgent.__init__` para ler `intelligence.temperature` e `max_tokens` | `openjarvis.core.paths`, `openjarvis.security.file_utils`, `tomllib` | **SUBSTITUIR** | O ROS passa `temperature` e `max_tokens` explicitamente ao criar `OrchestratorAgent`. O `load_config()` é um side effect que lê `~/.openjarvis/config.toml`. Pode ser eliminado. |
| `openjarvis.core.paths` (get_config_dir, etc.) | OpenJarvis original | Sim — indiretamente via `config.py` | Nenhuma | **SUBSTITUIR** | Usado apenas para localizar `~/.openjarvis/`. Não necessário para o OROS. |
| `openjarvis.security.file_utils` (secure_mkdir, etc.) | OpenJarvis original | Sim — indiretamente via `config.py` | Nenhuma | **SUBSTITUIR** | Usado apenas para criar diretórios com permissões restritas em `~/.openjarvis/`. |
| `openjarvis.speech.faster_whisper` (FasterWhisperBackend) | OpenJarvis original | Sim — `backend/voice.py` linha 563 instancia `FasterWhisperBackend` e atribui seu próprio `WhisperModel` | `openjarvis.core.registry`, `openjarvis.speech._stubs`, `faster-whisper`, `ctranslate2` (opcional) | **INCORPORAR** | O OROS já cria seu próprio `WhisperModel` (da biblioteca `faster-whisper` diretamente). A classe `FasterWhisperBackend` é apenas um wrapper. O `backend/speech/pipeline/speech_pipeline.py` já tem `FasterWhisperEngine` próprio. |
| `openjarvis.speech.elevenlabs_tts` (_elevenlabs_synthesize) | OpenJarvis original | Sim — `backend/voice.py` linha 1082 para TTS ElevenLabs | `openjarvis.core.registry`, `openjarvis.speech.tts`, `httpx` | **SUBSTITUIR** | Pode ser substituído por chamada direta via `httpx` para a API ElevenLabs (já é dependência do OROS). |
| `openjarvis.tools.storage.sqlite` (SQLiteMemory) | OpenJarvis original | **Não** — apenas checado em `runtime_info()` do bridge, nunca usado por código OROS | `openjarvis.core.events`, `openjarvis.core.registry`, `openjarvis.tools.storage._stubs`, `openjarvis._rust_bridge` | **REMOVER** | Comprovadamente sem utilização no OROS. Tem dependência hard de `openjarvis_rust` (extensão Rust não instalada). |
| `openjarvis._rust_bridge` (get_rust_module) | OpenJarvis original | **Não** — apenas usado por `sqlite.py` | `openjarvis_rust` (extensão Rust compilada, não instalada) | **REMOVER** | Comprovadamente sem utilização no OROS. |
| `openjarvis.core.registry` (AgentRegistry, EngineRegistry, etc.) | OpenJarvis original | Sim — usado indiretamente por vários módulos | Nenhuma (standalone genérico) | **INCORPORAR** | O OROS já tem seu próprio sistema de registros (ToolRegistry, etc.). Os registries do OpenJarvis são simples dicionários de classe. |
| `openjarvis.speech._stubs` (Segment, SpeechBackend, TranscriptionResult) | OpenJarvis original | Sim — usado indiretamente por `faster_whisper.py` | Nenhuma | **INCORPORAR** | O OROS tem `backend/contracts/voice.py` com tipos de áudio próprios. |
| `openjarvis.speech.tts` (TTSBackend, TTSResult) | OpenJarvis original | Sim — usado indiretamente por `elevenlabs_tts.py` | Nenhuma | **INCORPORAR** | O OROS tem tipos de TTS próprios em `backend/voice_manager/adapters.py` (`SynthesizedAudio`). |
| `openjarvis.sdk` (Jarvis, etc.) | OpenJarvis original | **Não** — não importado pelo OROS | Vários | **REMOVER** | Não utilizado pelo OROS. |
| `openjarvis.server.*` (servidor HTTP) | OpenJarvis original | **Não** — não importado pelo OROS | Vários | **REMOVER** | Não utilizado pelo OROS. |
| `openjarvis.cli.*` (CLI) | OpenJarvis original | **Não** — não importado pelo OROS | Vários | **REMOVER** | Não utilizado pelo OROS. |
| `openjarvis.channels.*` (canais) | OpenJarvis original | **Não** — não importado pelo OROS | Vários | **REMOVER** | Não utilizado pelo OROS. |
| `openjarvis.connectors.*` (conectores) | OpenJarvis original | **Não** — não importado pelo OROS | Vários | **REMOVER** | Não utilizado pelo OROS. |
| `openjarvis.learning.*` (aprendizado) | OpenJarvis original | **Não** — não importado pelo OROS | Vários | **REMOVER** | Não utilizado pelo OROS. |
| `openjarvis.evals.*` (avaliação) | OpenJarvis original | **Não** — não importado pelo OROS | Vários | **REMOVER** | Não utilizado pelo OROS. |
| `openjarvis.workflow.*` (workflow) | OpenJarvis original | **Não** — não importado pelo OROS | Vários | **REMOVER** | Não utilizado pelo OROS. |
| `openjarvis.skills.*` (skills) | OpenJarvis original | **Não** — não importado pelo OROS | Vários | **REMOVER** | Não utilizado pelo OROS. |
| `openjarvis.sessions.*` (sessões) | OpenJarvis original | **Não** — não importado pelo OROS | Vários | **REMOVER** | Não utilizado pelo OROS. |
| `openjarvis.mcp.*` (MCP) | OpenJarvis original | **Não** — não importado pelo OROS | Vários | **REMOVER** | Não utilizado pelo OROS. |
| `openjarvis.system.*` (sistema) | OpenJarvis original | **Não** — não importado pelo OROS | Vários | **REMOVER** | Não utilizado pelo OROS. |
| `openjarvis.telemetry.*` (telemetria) | OpenJarvis original | **Não** — não importado pelo OROS | Vários | **REMOVER** | Não utilizado pelo OROS. |
| `openjarvis.templates.*` (templates) | OpenJarvis original | **Não** — não importado pelo OROS | Vários | **REMOVER** | Não utilizado pelo OROS. |
| `openjarvis.traces.*` (traces) | OpenJarvis original | **Não** — não importado pelo OROS | Vários | **REMOVER** | Não utilizado pelo OROS. |
| `openjarvis.daemon.*` (daemon) | OpenJarvis original | **Não** — não importado pelo OROS | Vários | **REMOVER** | Não utilizado pelo OROS. |
| `openjarvis.operators.*` (operadores) | OpenJarvis original | **Não** — não importado pelo OROS | Vários | **REMOVER** | Não utilizado pelo OROS. |
| `openjarvis.mining.*` (mineração) | OpenJarvis original | **Não** — não importado pelo OROS | Vários | **REMOVER** | Não utilizado pelo OROS. |
| `openjarvis.recipes.*` (receitas) | OpenJarvis original | **Não** — não importado pelo OROS | Vários | **REMOVER** | Não utilizado pelo OROS. |
| `openjarvis.a2a.*` (agent-to-agent) | OpenJarvis original | **Não** — não importado pelo OROS | Vários | **REMOVER** | Não utilizado pelo OROS. |
| `openjarvis.bench.*` (benchmarks) | OpenJarvis original | **Não** — não importado pelo OROS | Vários | **REMOVER** | Não utilizado pelo OROS. |
| `openjarvis.analytics.*` (analytics) | OpenJarvis original | **Não** — não importado pelo OROS | Vários | **REMOVER** | Não utilizado pelo OROS. |
| `openjarvis.prompt.*` (prompts) | OpenJarvis original | **Não** — não importado pelo OROS | Vários | **REMOVER** | Não utilizado pelo OROS. |
| `openjarvis.sandbox.*` (sandbox) | OpenJarvis original | **Não** — não importado pelo OROS | Vários | **REMOVER** | Não utilizado pelo OROS. |
| `frontend/` (SPA do OpenJarvis) | OpenJarvis original | **Não** — não usado pelo OROS | Node.js, React, Tauri | **REMOVER** | Não utilizado pelo OROS. |
| `rust/` (crates Rust) | OpenJarvis original | **Não** — não usado pelo OROS | Rust toolchain | **REMOVER** | Não utilizado pelo OROS. |

---

## 6. Resumo por Decisão

| Decisão | Quantidade | Componentes principais |
|---|---|---|
| **PRESERVAR** | 0 | Nenhum componente OpenJarvis é preservado como está — todos precisam ser migrados, incorporados, substituídos ou removidos |
| **MIGRAR** | 3 | `OrchestratorAgent`, `OllamaEngine`, `BaseTool` — funcionalidade central do `/api/chat` |
| **INCORPORAR** | 8 | `EventBus`, `Message/Role/Conversation/ToolResult`, `InferenceEngine/StreamChunk`, `EngineConnectionError`, `AsyncHTTPEngineMixin`, `RegistryBase`, `SpeechBackend`, `TTSBackend` |
| **SUBSTITUIR** | 3 | `load_config()`/`config.py`, `FasterWhisperBackend` (wrapper), `_elevenlabs_synthesize` |
| **REMOVER** | 40+ | Todos os módulos não usados + `sqlite_memory` + `_rust_bridge` + frontend + rust crates |
| **INVESTIGAR** | 0 | Nenhum componente com evidências insuficientes |

---

## 7. Componentes que Precisam Ser Migrados Antes da Remoção

Estes 3 componentes são a barreira principal para a remoção do OpenJarvis:

| Componente | O que faz | Onde é usado | O que o OROS já tem de equivalente |
|---|---|---|---|
| `OrchestratorAgent` | Loop multi-turno com tool calling (function_calling mode) | `backend/orchestrator.py` linha 226 | `CognitiveEngine` (`backend/cognition/engine.py`) — faz algo similar mas não é usado pelo caminho legacy |
| `OllamaEngine` | Comunicação com Ollama HTTP API | `backend/orchestrator.py` linha 1221 (via `_get_ollama_engine`) | `OllamaModelProvider` (`backend/infrastructure/models/local_provider.py`) — já existe |
| `BaseTool` / `ToolSpec` | Classe base para ferramentas | `backend/orchestrator.py` linhas 757-773 (13 classes herdam de `BaseTool`) | `ToolDefinition` / `ToolRegistry` (`backend/cognition/tool_use.py`) — já existe |

**Nota:** O OROS já possui implementações próprias para todas essas funcionalidades (`CognitiveEngine`, `OllamaModelProvider`, `ToolRegistry`), mas o caminho legado `/api/chat` (`backend/orchestrator.py`) ainda não as usa. A migração envolve adaptar `run_orchestrator()` para usar os componentes próprios do OROS em vez dos do OpenJarvis.

**Próximo documento:** `07-removal-plan.md` — Plano de implementação gradual.
