# 04 — Auditoria de Dependências Externas

**Data da auditoria:** 11 de dezembro de 2026  
**Objetivo:** Verificar se o OROS depende de pacotes Python, módulos ou recursos instalados exclusivamente para executar funcionalidades do OpenJarvis.

---

## 1. Dependências Declaradas no OROS (`pyproject.toml`)

```toml
[project]
dependencies = [
  "django>=5",
  "requests>=2",
  "httpx>=0.27",
  "faster-whisper>=1.0",
  "av>=11,<19",
  "edge-tts>=6.1",
  "piper-tts>=1.2",
  "pydantic>=2.7",
  "pyyaml>=6.0",
  "cryptography>=51.0.1",
  "litellm>=1.113.2",
]

[project.optional-dependencies]
dev = ["pytest>=8"]
browser = ["playwright>=1.40"]
research-tools = [
    "google-search-results>=2.4.2",
    "langchain-community>=0.4.2",
    "langchain-exa>=1.2.0",
    "langchain-tavily>=0.2.18",
]
```

---

## 2. Dependências Declaradas pelo OpenJarvis (`vendor/OpenJarvis/pyproject.toml`)

```toml
[project]
dependencies = [
    "aiohttp>=3.14.4",
    "click>=8",
    "croniter>=2.0",
    "datasets>=5.0.1",
    "ddgs>=9.11.4",
    "httpx>=0.27",
    "filelock>=4.2.1",
    "fsspec>=2026.6.0",
    "lxml>=6.1.0",
    "multidict>=6.9.1",
    "openai>=1.30",
    "nvidia-ml-py>=12.560.30",
    "posthog>=3.0",
    "psutil>=5.9",
    "python-telegram-bot>=22.8",
    "rich>=13",
    "pygments>=2.20.0",
    "requests>=2.33.0",
    "urllib3>=2.8.0",
    "tomlkit>=0.12",
    "tzdata>=2025.3",
    "websockets>=15.0.1",
]
```

---

## 3. Análise de Dependências Reais Usadas pelo Código OpenJarvis (no contexto do OROS)

O OROS importa apenas um subconjunto de módulos OpenJarvis. Vamos analisar quais dependências externas esses módulos específicos realmente precisam:

### 3.1 Módulos OpenJarvis efetivamente importados pelo OROS e suas dependências externas

| Módulo OpenJarvis | Importado por | Dependências externas reais | Já no pyproject.toml do OROS? |
|---|---|---|---|
| `openjarvis.engine.ollama` | `backend/orchestrator.py` | `httpx` | Sim |
| `openjarvis.speech.faster_whisper` | `backend/voice.py` | `faster-whisper`, `ctranslate2` (opcional) | `faster-whisper` sim; `ctranslate2` não declarado |
| `openjarvis.speech.elevenlabs_tts` | `backend/voice.py` | `httpx` | Sim |
| `openjarvis.core.events` | `backend/orchestrator.py` | Nenhuma | N/A |
| `openjarvis.core.types` | `backend/orchestrator.py` | Nenhuma | N/A |
| `openjarvis.core.registry` | Vários (indireto) | Nenhuma | N/A |
| `openjarvis.engine._stubs` | `openjarvis.engine.ollama` (indireto) | Nenhuma | N/A |
| `openjarvis.engine._base` | `openjarvis.engine.ollama` (indireto) | Nenhuma | N/A |
| `openjarvis.engine._http_async` | `openjarvis.engine.ollama` (indireto) | `httpx` | Sim |
| `openjarvis.tools._stubs` | `backend/orchestrator.py` | Nenhuma | N/A |
| `openjarvis.core.config` | `openjarvis.agents._stubs` (indireto) | `tomllib` (Python 3.11+, built-in) | N/A |
| `openjarvis.core.paths` | `openjarvis.core.config` (indireto) | Nenhuma | N/A |
| `openjarvis.security.file_utils` | `openjarvis.core.config` (indireto) | Nenhuma | N/A |
| `openjarvis.speech._stubs` | `openjarvis.speech.faster_whisper` (indireto) | Nenhuma | N/A |
| `openjarvis.speech.tts` | `openjarvis.speech.elevenlabs_tts` (indireto) | Nenhuma | N/A |

### 3.2 Dependências externas usadas pelo OpenJarvis mas NÃO usadas pelo OROS

Os seguintes pacotes estão no `uv.lock` do OpenJarvis mas não são necessários para o código OpenJarvis que o OROS realmente usa:

| Pacote | Motivo da presença no OpenJarvis | Necessário para o OROS? | Pode ser removido do OpenJarvis uv.lock? |
|---|---|---|---|
| `aiohttp` | Usado por canais e servidor do OpenJarvis | Não — OROS usa `httpx` | Sim |
| `click` | CLI do OpenJarvis | Não | Sim |
| `croniter` | Agendamento do OpenJarvis | Não | Sim |
| `datasets` | Framework de avaliação (evals) | Não | Sim |
| `ddgs` | Pesquisa DuckDuckGo do OpenJarvis | Não | Sim |
| `filelock` | Trava de arquivos do OpenJarvis | Não | Sim |
| `fsspec` | Sistema de arquivos do OpenJarvis | Não | Sim |
| `lxml` | Parsing XML/HTML do OpenJarvis | Não | Sim |
| `multidict` | Dependência transitiva de aiohttp | Não | Sim |
| `openai` | API OpenAI do OpenJarvis | Não — OROS tem seu próprio `OpenAIModelProvider` | Sim |
| `nvidia-ml-py` | Monitoramento de GPU do OpenJarvis | Não | Sim |
| `posthog` | Analytics do OpenJarvis | Não | Sim |
| `psutil` | Informações de processo do OpenJarvis | Não | Sim |
| `python-telegram-bot` | Canal Telegram do OpenJarvis | Não | Sim |
| `rich` | CLI do OpenJarvis | Não | Sim |
| `pygments` | CLI do OpenJarvis | Não | Sim |
| `requests` | HTTP do OpenJarvis | Sim — OROS já declara `requests>=2` | Não (já no OROS) |
| `urllib3` | Dependência transitiva de requests | Sim — indireto via requests | Não |
| `tomlkit` | TOML do OpenJarvis | Não — OROS usa `tomllib` built-in (Python 3.12+) | Sim |
| `tzdata` | Timezone do OpenJarvis | Não | Sim |
| `websockets` | WebSocket do OpenJarvis | Não | Sim |

### 3.3 `ctranslate2` — Dependência Opcional do Faster-Whisper

O `openjarvis.speech.faster_whisper` importa `ctranslate2` opcionalmente (try/except ImportError). O `faster-whisper` Python package depende de `ctranslate2` como dependência própria, então se `faster-whisper` está instalado, `ctranslate2` provavelmente está também.

**Status:** `ctranslate2` não está declarado explicitamente no `pyproject.toml` do OROS, mas é uma dependência transitiva de `faster-whisper`. Não é exclusiva do OpenJarvis.

### 3.4 `openjarvis_rust` — Extensão Rust Compilada

O módulo `openjarvis.tools.storage.sqlite` (não usado pelo OROS, apenas checado em `runtime_info()`) depende de `openjarvis_rust`, uma extensão Rust compilada que **não está instalada** no ambiente.

**Status:** Não é uma dependência Python instalável via pip. É uma extensão compilada. Como o módulo `sqlite` não é usado pelo OROS, isso não é um bloqueio.

---

## 4. Pacotes que Poderão ser Removidos Futuramente (com evidências)

Estes pacotes estão no `uv.lock` do OpenJarvis (vendored) e não são usados por nenhum código OpenJarvis que o OROS efetivamente importa:

```
aiohttp, click, croniter, datasets, ddgs, filelock, fsspec,
lxml, multidict, openai, nvidia-ml-py, posthog, psutil,
python-telegram-bot, rich, pygments, tomlkit, tzdata, websockets
```

**Evidência:** Nenhum dos 15 módulos OpenJarvis importados pelo OROS importa qualquer um desses pacotes.

**Nota:** Estes pacotes estão no `uv.lock` dentro de `vendor/OpenJarvis/`, não no `uv.lock` principal do OROS. Eles só seriam instalados se alguém rodasse `uv sync` dentro de `vendor/OpenJarvis/`. O OROS principal não os instala.

---

## 5. Dependências Compartilhadas entre OROS e OpenJarvis

| Pacote | Usado pelo OROS | Usado pelo código OpenJarvis importado pelo OROS |
|---|---|---|
| `httpx` | Sim (múltiplos módulos) | Sim (`ollama.py`, `elevenlabs_tts.py`) |
| `requests` | Sim (`rag.py`, `orchestrator.py`) | Não diretamente (mas no uv.lock do OpenJarvis) |
| `faster-whisper` | Sim (`voice.py`, `speech/asr/whisper/engine.py`) | Sim (`faster_whisper.py`) |
| `pydantic` | Sim (config, contracts, voice_manager) | Não |
| `django` | Sim (views, urls, settings) | Não |
| `litellm` | Sim (`intelligence/gateway/litellm_client.py`) | Não |

---

## 6. Conclusão da Auditoria de Dependências Externas

1. **Nenhuma dependência externa é exclusiva do OpenJarvis no contexto do OROS.** Todos os pacotes externos usados pelo código OpenJarvis que o OROS efetivamente importa (`httpx`, `faster-whisper`) já estão declarados no `pyproject.toml` do OROS.

2. **O `uv.lock` dentro de `vendor/OpenJarvis/`** contém muitos pacotes que não são usados pelo OROS, mas eles não são instalados pelo OROS — só seriam instalados se alguém rodasse `uv sync` dentro do diretório vendor.

3. **A única dependência "especial"** é `openjarvis_rust` (extensão Rust compilada), necessária apenas por `openjarvis.tools.storage.sqlite`, que não é usado pelo OROS.

4. **Não há pacotes para remover do `pyproject.toml` do OROS** como consequência da remoção do OpenJarvis, pois todos os pacotes usados pelo código OpenJarvis importado já são usados por outras partes do OROS.

**Próximo documento:** `05-test-baseline.md` — Testes existentes e resultados de execução.
