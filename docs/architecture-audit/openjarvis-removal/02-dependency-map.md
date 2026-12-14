# 02 — Mapa de Dependências: OpenJarvis → OROS

**Data da auditoria:** 11 de dezembro de 2026  
**Base:** Análise estática de imports em todos os arquivos `.py` do backend, frontend, testes e scripts do OROS.

---

## 1. Imports Diretos de OpenJarvis no Código do OROS

Os seguintes arquivos do OROS importam código do OpenJarvis diretamente:

### 1.1 `backend/orchestrator.py` — Fluxo principal de conversação (`/api/chat`)

```python
from .openjarvis_bridge import ensure_openjarvis_path   # linha 21
ensure_openjarvis_path()                                 # linha 38
from openjarvis.agents._stubs import AgentContext         # linha 40
from openjarvis.agents.orchestrator import OrchestratorAgent  # linha 41
from openjarvis.core.events import Event, EventBus, EventType  # linha 42
from openjarvis.core.types import Conversation, Message, Role, ToolResult  # linha 43
from openjarvis.engine.ollama import OllamaEngine          # linha 44
from openjarvis.tools._stubs import BaseTool, ToolSpec     # linha 45
```

**Uso em tempo de execução:** Todas essas importações são usadas na função `run_orchestrator()`:
- `OrchestratorAgent` — instanciado na linha 226 para executar o loop multi-turno com tool calling
- `OllamaEngine` — instanciado na linha 1221 via `_get_ollama_engine()`
- `AgentContext` — instanciado na linha 239 para passar contexto de conversação
- `Event, EventBus, EventType` — usados nas linhas 166-182 para publicar eventos de tool call
- `Conversation, Message, Role, ToolResult` — usados nas linhas 166-182 e 239 para construir mensagens
- `BaseTool, ToolSpec` — usadas nas linhas 757-773 para definir as 13 ferramentas do OROS (classes que herdam de `BaseTool`)

### 1.2 `backend/openjarvis_bridge.py` — Bridge de integração

```python
def ensure_openjarvis_path() -> bool:   # linha 12
    """Add vendored OpenJarvis src directory to sys.path if present."""
    ...
    sys.path.insert(0, src_str)          # linha 18

def runtime_info() -> dict:              # linha 22
    ...
    import openjarvis                    # linha 35
    __import__("openjarvis.engine.ollama")     # linha 42
    __import__("openjarvis.agents.orchestrator") # linha 43
    __import__("openjarvis.speech.faster_whisper") # linha 44
    __import__("openjarvis.tools.storage.sqlite") # linha 45
```

**Uso em tempo de execução:**
- `ensure_openjarvis_path()` — chamado por `orchestrator.py`, `voice.py`, `speech/asr/whisper/engine.py` para adicionar `vendor/OpenJarvis/src` ao `sys.path` antes de importar módulos OpenJarvis
- `runtime_info()` — chamado apenas por `views.capabilities_status` (endpoint `/api/capabilities/status`) para diagnóstico

### 1.3 `backend/voice.py` — Pipeline de voz (STT/TTS)

```python
from .openjarvis_bridge import ensure_openjarvis_path   # linha 32
ensure_openjarvis_path()                                 # linha 532 (em _get_stt_backend)
from openjarvis.speech.faster_whisper import FasterWhisperBackend  # linha 534
ensure_openjarvis_path()                                 # linha 1081 (em _synthesize_elevenlabs)
from openjarvis.speech.elevenlabs_tts import _elevenlabs_synthesize  # linha 1082
```

**Uso em tempo de execução:**
- `FasterWhisperBackend` — instanciado na linha 563 de `_get_stt_backend()`. OROS cria seu próprio `WhisperModel` (da biblioteca `faster-whisper` diretamente) e apenas o atribui a `backend._model`. A classe `FasterWhisperBackend` serve como wrapper.
- `_elevenlabs_synthesize` — chamado na linha 1084 de `_synthesize_elevenlabs()`. Usado apenas quando o usuário seleciona voz ElevenLabs.

### 1.4 `backend/speech/asr/whisper/engine.py` — Engine ASR modular

```python
from backend.openjarvis_bridge import ensure_openjarvis_path   # linha 16
ensure_openjarvis_path()                                       # linha 233 (em _build_default_model)
```

**Uso em tempo de execução:** Apenas chama `ensure_openjarvis_path()` para garantir que o caminho esteja no `sys.path`. Em seguida importa `faster_whisper` diretamente (não do OpenJarvis). Não importa nenhum módulo OpenJarvis de speech.

### 1.5 `backend/views.py` — Endpoints da API

```python
from .openjarvis_bridge import runtime_info   # linha 26
...
openjarvis_info = runtime_info()              # linha 457
```

**Uso em tempo de execução:** Apenas no endpoint `/api/capabilities/status` para retornar diagnóstico sobre disponibilidade do OpenJarvis.

### 1.6 `tests/test_orchestrator_voice_coder.py` — Teste

```python
from backend.openjarvis_bridge import runtime_info   # linha 13
...
def test_openjarvis_bridge_available() -> None:     # linha 34
    info = runtime_info()
    assert info["available"] is True
    assert info["modules"]["ollama_engine"] is True
    assert info["modules"]["orchestrator"] is True
    assert info["modules"]["faster_whisper"] is True
```

---

## 2. Cadeia Transitiva de Dependências (OpenJarvis → OpenJarvis)

Cada módulo OpenJarvis importado pelo OROS traz suas próprias dependências internas:

### 2.1 `openjarvis.agents._stubs` (importado por orchestrator.py)

| Importa | De onde | Uso |
|---|---|---|
| `load_config` | `openjarvis.core.config` | Chamado em `BaseAgent.__init__` para ler `intelligence.temperature` e `intelligence.max_tokens` |
| `EventBus, EventType` | `openjarvis.core.events` | Usado por `BaseAgent` para publicar eventos |
| `Conversation, Message, Role, ToolResult` | `openjarvis.core.types` | Tipos de dados usados por `AgentContext` |
| `InferenceEngine` | `openjarvis.engine._stubs` | Type hint para parâmetro `engine` de `BaseAgent` |

### 2.2 `openjarvis.core.config` (importado por _stubs.py)

| Importa | De onde | Uso |
|---|---|---|
| `get_config_dir, get_config_path` | `openjarvis.core.paths` | Resolução de `~/.openjarvis/` |
| `ConfigurationError` | `openjarvis.core.paths` | Exceção de configuração |
| `secure_mkdir` | `openjarvis.security.file_utils` | Criação de diretório com permissões restritas |
| `tomllib` / `tomli` | Biblioteca padrão / externa | Leitura de `config.toml` |

### 2.3 `openjarvis.core.paths` (importado por config.py)

| Importa | De onde | Uso |
|---|---|---|
| — | — | Nenhum import de OpenJarvis (apenas `os`, `pathlib`) |

### 2.4 `openjarvis.security.file_utils` (importado por config.py)

| Importa | De onde | Uso |
|---|---|---|
| — | — | Nenhum import de OpenJarvis (apenas `json`, `os`, `tempfile`, `pathlib`) |

### 2.5 `openjarvis.agents.orchestrator` (importado por orchestrator.py)

| Importa | De onde | Uso |
|---|---|---|
| `AgentContext, AgentResult, ToolUsingAgent` | `openjarvis.agents._stubs` | Classes base do agente |
| `EventBus` | `openjarvis.core.events` | Barramento de eventos |
| `AgentRegistry` | `openjarvis.core.registry` | Decorador `@AgentRegistry.register("orchestrator")` |
| `Message, Role, ToolCall, ToolResult` | `openjarvis.core.types` | Tipos de dados |
| `InferenceEngine` | `openjarvis.engine._stubs` | Type hint para engine |
| `BaseTool` | `openjarvis.tools._stubs` | Type hint para tools |
| `build_system_prompt` | `openjarvis.learning.intelligence.orchestrator.prompt_registry` | Apenas em modo "structured" (NÃO usado pelo OROS — usa modo "function_calling") |
| `LoopGuard, LoopGuardConfig` | `openjarvis.agents.loop_guard` | Import opcional (try/except ImportError) |

### 2.6 `openjarvis.core.events` (importado por _stubs.py, orchestrator.py, tools/_stubs.py)

| Importa | De onde | Uso |
|---|---|---|
| — | — | Nenhum import de OpenJarvis (módulo standalone) |

### 2.7 `openjarvis.core.types` (importado por vários módulos)

| Importa | De onde | Uso |
|---|---|---|
| — | — | Nenhum import de OpenJarvis (módulo standalone) |

### 2.8 `openjarvis.core.registry` (importado por orchestrator.py, faster_whisper.py, elevenlabs_tts.py, storage/sqlite.py)

| Importa | De onde | Uso |
|---|---|---|
| — | — | Nenhum import de OpenJarvis (apenas `typing` — módulo standalone genérico) |

### 2.9 `openjarvis.engine._stubs` (importado por _stubs.py, ollama.py)

| Importa | De onde | Uso |
|---|---|---|
| `Message` | `openjarvis.core.types` | Type hint para `generate()` e `stream()` |

### 2.10 `openjarvis.engine._base` (importado by ollama.py)

| Importa | De onde | Uso |
|---|---|---|
| `Message` | `openjarvis.core.types` | Utilitários de mensagem |
| `InferenceEngine` | `openjarvis.engine._stubs` | Classe base |

### 2.11 `openjarvis.engine._http_async` (importado by ollama.py)

| Importa | De onde | Uso |
|---|---|---|
| `EngineConnectionError, EngineContextLengthError, looks_like_context_length_error` | `openjarvis.engine._base` | Tratamento de erros de conexão |
| `httpx` | Biblioteca externa | Cliente HTTP assíncrono |

### 2.12 `openjarvis.engine.ollama` (importado por orchestrator.py)

| Importa | De onde | Uso |
|---|---|---|
| `EngineRegistry` | `openjarvis.core.registry` | Registro de engines |
| `Message` | `openjarvis.core.types` | Tipo de mensagem |
| `EngineConnectionError, InferenceEngine, estimate_prompt_tokens, messages_to_dicts` | `openjarvis.engine._base` | Utilitários de engine |
| `STREAM_TRANSPORT_ERRORS, AsyncHTTPEngineMixin` | `openjarvis.engine._http_async` | Mixin de streaming HTTP |
| `StreamChunk` | `openjarvis.engine._stubs` | Tipo de chunk de streaming |
| `httpx` | Biblioteca externa | Cliente HTTP |

### 2.13 `openjarvis.tools._stubs` (importado por orchestrator.py)

| Importa | De onde | Uso |
|---|---|---|
| `EventBus, EventType` | `openjarvis.core.events` | Eventos de tool call |
| `ToolCall, ToolResult` | `openjarvis.core.types` | Tipos de chamada e resultado de ferramenta |

### 2.14 `openjarvis.speech.faster_whisper` (importado por voice.py)

| Importa | De onde | Uso |
|---|---|---|
| `SpeechRegistry` | `openjarvis.core.registry` | Decorador `@SpeechRegistry.register("faster-whisper")` |
| `Segment, SpeechBackend, TranscriptionResult` | `openjarvis.speech._stubs` | Tipos de STT |
| `faster_whisper` | Biblioteca externa | `WhisperModel` (já em dependências do OROS) |
| `ctranslate2` | Biblioteca externa | Detecção de compute type (opcional) |

### 2.15 `openjarvis.speech.elevenlabs_tts` (importado por voice.py)

| Importa | De onde | Uso |
|---|---|---|
| `TTSRegistry` | `openjarvis.core.registry` | Registro de backends TTS |
| `TTSBackend, TTSResult` | `openjarvis.speech.tts` | Tipos de TTS |
| `httpx` | Biblioteca externa | Cliente HTTP para API ElevenLabs |

### 2.16 `openjarvis.tools.storage.sqlite` (apenas checado em runtime_info, NÃO usado)

| Importa | De onde | Uso |
|---|---|---|
| `EventType, get_event_bus` | `openjarvis.core.events` | Evento `MEMORY_STORE` |
| `MemoryRegistry` | `openjarvis.core.registry` | Registro de backends de memória |
| `MemoryBackend, MemoryBackendUnavailable, RetrievalResult` | `openjarvis.tools.storage._stubs` | Classes base de memória |
| `get_rust_module` | `openjarvis._rust_bridge` | **Obrigatório** — levanta `ImportError` se `openjarvis_rust` não estiver disponível |
| `openjarvis.security.types` | `openjarvis.security` | Usado por `scan_result_from_json` |

### 2.17 `openjarvis._rust_bridge` (importado por storage/sqlite.py)

| Importa | De onde | Uso |
|---|---|---|
| `openjarvis_rust` | Extensão Rust compilada | **Não é um pacote Python instalado** — é uma extensão compilada |
| `openjarvis.security.types` | `openjarvis.security` | Conversão de JSON para dataclasses |

---

## 3. Fluxos de Execução e Dependência do OpenJarvis

### 3.1 Fluxo de Conversação Textual (`/api/chat`)

```
views.chat() → _run_chat_turn() → run_orchestrator()
```

**Dependências do OpenJarvis neste fluxo:**

| Componente | Linha | Classificação | Justificativa |
|---|---|---|---|
| `ensure_openjarvis_path()` | 38 | A — Essencial | Adiciona caminho para imports OpenJarvis |
| `OllamaEngine` | 1221 (via `_get_ollama_engine`) | A — Essencial | Engine de inferência que fala com Ollama |
| `OrchestratorAgent` | 226 | A — Essencial | Loop multi-turno com tool calling |
| `AgentContext` | 239 | B — Adaptável | Container de contexto (pode ser substituído) |
| `Event, EventBus, EventType` | 166-182 | A — Essencial | Eventos de tool_call_start/end |
| `Conversation, Message, Role` | 239 | B — Adaptável | Tipos de dados (pode ser substituído) |
| `ToolResult` | 253 | B — Adaptável | Tipo de resultado de ferramenta (pode ser substituído) |
| `BaseTool, ToolSpec` | 757-773 | B — Adaptável | Classes base das 13 ferramentas (OROS herda de BaseTool) |
| `load_config()` (via BaseAgent.__init__) | Indireto | B — Adaptável | Lê ~/.openjarvis/config.toml (side effect de filesystem) |

**Observação:** O `run_orchestrator` usa `select_best_chat_model()` de `backend/rag.py` para escolher o modelo, **não** o `DefaultModelRouter` do core modular. O OpenJarvis `OllamaEngine` é instanciado diretamente com o endpoint `127.0.0.1:11434`.

### 3.2 Fluxo de Conversação Modular (`/api/runtime/message`)

```
views.runtime_message() → ConversationalRuntime.handle_message()
```

**Dependências do OpenJarvis neste fluxo: NENHUMA.** O caminho modular usa `ConversationManager`, `BackgroundExecutionRuntime`, `PlanningEngine`, `ResponseHandler` — todos próprios do OROS. Não importa nada do OpenJarvis.

### 3.3 Fluxo de Voz — STT (`/api/voice/transcribe`)

```
views.voice_transcribe() → transcribe_audio() → SpeechPipeline.transcribe()
```

**Dependências do OpenJarvis:**
- `ensure_openjarvis_path()` — chamado por `_get_speech_pipeline()` e `_get_stt_backend()`
- `FasterWhisperBackend` — usado em `_get_stt_backend()` (linha 563), mas OROS cria seu próprio `WhisperModel` diretamente

**Nota:** O `SpeechPipeline` em `backend/speech/pipeline/speech_pipeline.py` usa `FasterWhisperEngine` próprio do OROS (`backend/speech/asr/whisper/engine.py`), que apenas chama `ensure_openjarvis_path()` e depois importa `faster_whisper` diretamente.

### 3.4 Fluxo de Voz — TTS (`/api/voice/speak`)

```
views.voice_speak() → get_voice_manager().synthesize() → VoiceManager.synthesize()
```

**Dependências do OpenJarvis:**
- `ensure_openjarvis_path()` — chamado por `save_voice_config()` e `_synthesize_elevenlabs()`
- `_elevenlabs_synthesize` — usado apenas quando voz ElevenLabs é selecionada (linha 1082 de voice.py)

**Nota:** A maioria do TTS (Edge, Piper) usa adaptadores próprios do `voice_manager/` ou funções diretas de `voice.py` (`_run_edge_tts_sync`, `_synthesize_piper_local`). Apenas ElevenLabs depende do OpenJarvis.

### 3.5 Fluxo de Voz Full-Duplex (`/api/voice/realtime/*`)

```
views.voice_realtime_frame_view() → VoiceRuntimeManager.feed_frame() → RealtimeVoiceSession.process_frame()
```

**Dependências do OpenJarvis: NENHUMA.** O pipeline full-duplex usa componentes próprios do `speech/realtime/` e `voice_manager/`.

---

## 4. Dependências Indiretas e Transbordamento de Side Effects

### 4.1 Side Effect de Filesystem: `load_config()`

Quando `OrchestratorAgent` é instanciado, `BaseAgent.__init__` chama `load_config()` de `openjarvis.core.config`. Esta função:
1. Chama `_ensure_config_dir()` → `secure_mkdir(get_config_dir())` — cria `~/.openjarvis/` se não existir
2. Tenta ler `~/.openjarvis/config.toml` (arquivo não existe no ambiente atual)
3. Retorna config com defaults

**Impacto:** Qualquer uso do `OrchestratorAgent` tem side effect de tocar o diretório `~/.openjarvis/`.

### 4.2 Variáveis de Ambiente

- `backend/orchestrator.py` linha 49: `os.environ.setdefault("JARVIS_NUM_CTX", os.getenv("OROS_NUM_CTX", "4096"))` — define variável de ambiente usada pelo `OllamaEngine._default_num_ctx()` do OpenJarvis
- `openjarvis.core.paths` respeita `OPENJARVIS_HOME` e `XDG_DATA_HOME`

### 4.3 `openjarvis_rust` — Extensão Compilada Não Instalada

O módulo `openjarvis.tools.storage.sqlite` (apenas checado em `runtime_info()`) importa `openjarvis._rust_bridge.get_rust_module()`, que faz `import openjarvis_rust`. Esta extensão Rust compilada **não está instalada** no ambiente. Como `sqlite_memory` não é usado por nenhum código do OROS (apenas verificado no diagnóstico), isso não causa falha.

---

## 5. Dependências Externas Usadas pelo Código OpenJarvis (já no pyproject.toml do OROS)

| Pacote | Usado por | Já no pyproject.toml do OROS? |
|---|---|---|
| `httpx` | `openjarvis.engine.ollama`, `openjarvis.speech.elevenlabs_tts` | Sim (`httpx>=0.27`) |
| `faster-whisper` | `openjarvis.speech.faster_whisper` | Sim (`faster-whisper>=1.0`) |
| `ctranslate2` | `openjarvis.speech.faster_whisper` (opcional) | Não declarado, mas pode estar instalado |

---

## 6. Resumo da Superfície de Dependência

| Camada | Módulos OpenJarvis usados pelo OROS | Classificação |
|---|---|---|
| Core (estatal) | `core.events`, `core.types`, `core.registry`, `core.paths`, `core.utils` | Base de tipos e utilitários |
| Core (com dependências) | `core.config` | Lê `~/.openjarvis/config.toml`, cria diretórios |
| Agents | `agents._stubs`, `agents.orchestrator` | **Essencial** — loop de conversação principal |
| Engine | `engine._stubs`, `engine._base`, `engine._http_async`, `engine.ollama` | **Essencial** — inferência via Ollama |
| Tools | `tools._stubs` | **Essencial** — classes base `BaseTool`, `ToolSpec` |
| Speech | `speech._stubs`, `speech.tts`, `speech.faster_whisper`, `speech.elevenlabs_tts` | **Parcial** — apenas faster_whisper e elevenlabs_tts |
| Storage | `tools.storage.sqlite` | **Não usado** — apenas checado em diagnóstico |
| Rust bridge | `_rust_bridge` | **Não usado** — apenas via sqlite storage |
| Security | `security.file_utils` | Indireto — via config.py |
| Outros (40+ módulos) | channels, cli, connectors, learning, evals, workflow, etc. | **Não usados** |

**Total de módulos OpenJarvis efetivamente usados pelo OROS:** ~15 de aproximadamente 100+ módulos Python.

**Próximo documento:** `03-intelligence-analysis.md` — Análise específica da camada Intelligence.
