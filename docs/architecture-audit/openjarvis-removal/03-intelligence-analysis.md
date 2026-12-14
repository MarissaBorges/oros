# 03 — Análise da Camada Intelligence

**Data da auditoria:** 11 de dezembro de 2026  
**Objetivo:** Separar o que pertence ao OpenJarvis daquilo que já constitui infraestrutura própria do OROS.

---

## 1. Visão Geral da Camada Intelligence no OROS

O OROS possui duas camadas de inteligência/modelo coexistindo:

### 1.1 Camada Própria do OROS (`backend/core/model_router.py` + `backend/infrastructure/models/`)

Esta é a camada ativa no fluxo de inferência do OROS.

| Componente | Arquivo | Responsabilidade | Usado no fluxo principal? |
|---|---|---|---|
| `DefaultModelRouter` | `backend/core/model_router.py` | Roteamento adaptativo por perfil, VRAM, latência, ferramentas | **Sim** — via `InferenceRuntime` |
| `ModelProfile` | `backend/contracts/models.py` | Enum: knowledge, general, specialist, deep_reasoning | **Sim** |
| `ModelRequest` / `ModelResponse` | `backend/contracts/models.py` | Contratos de requisição/resposta | **Sim** |
| `RoutingDecision` | `backend/contracts/models.py` | Decisão de roteamento | **Sim** |
| `InferenceRuntime` | `backend/infrastructure/models/inference_runtime.py` | Entry point provider-independent | **Sim** |
| `InferenceManager` | `backend/infrastructure/models/inference_manager.py` | Lease prioritário, idle unload | **Sim** |
| `OllamaModelProvider` | `backend/infrastructure/models/local_provider.py` | Provedor local Ollama | **Sim** (via `provider_pool`) |
| `LlamaCppModelProvider` | `backend/infrastructure/models/llama_cpp_provider.py` | Provedor llama.cpp | Sim (no pool) |
| `OpenAIModelProvider` | `backend/infrastructure/models/openai_provider.py` | Provedor OpenAI | Sim (no pool) |
| `ConsumptionManager` | `backend/infrastructure/models/consumption.py` | Rastreamento de custo/orçamento cloud | Sim (no runtime) |
| `provider_pool` | `backend/app/bootstrap.py` | {openai, local, llama_cpp} montado no bootstrap | **Sim** |

### 1.2 Camada Intelligence Paralela (`backend/intelligence/`)

Esta camada existe no repositório mas tem uso limitado no fluxo principal.

| Componente | Arquivo | Responsabilidade | Usado no fluxo principal? |
|---|---|---|---|
| `ModelSelector` | `backend/intelligence/orchestrator/selector.py` | Pontuação por health/circuit/quota | **Não** (docstring diz ser subordinado) |
| `ExecutionAdapter` | `backend/intelligence/providers/adapter.py` | Despacha adaptador por provider_id | Não (apenas registrado) |
| `LiteLLMAdapter` | `backend/intelligence/gateway/litellm_client.py` | Gateway cloud via LiteLLM | Não (registrado mas não usado no chat) |
| `CircuitBreaker` | `backend/intelligence/orchestrator/circuit_breaker.py` | Disjuntor por provedor | Não (instanciado no bootstrap, não usado) |
| `HealthMonitor` | `backend/intelligence/orchestrator/health.py` | Saúde de provedores | Não (instanciado, não usado) |
| `QuotaManager` | `backend/intelligence/orchestrator/quotas.py` | Quota/rate limit | Não (instanciado, não usado) |
| `CredentialManager` | `backend/intelligence/credentials/manager.py` | Armazenar credenciais | Não (instanciado, não usado no chat) |
| `ProviderRegistryRepository` | `backend/intelligence/providers/registry.py` | Provedores/modelos/grupos em SQLite | Não (tabelas criadas, uso não confirmado) |

---

## 2. Relação com o OpenJarvis

### 2.1 Componentes de Intelligence que vieram do OpenJarvis

Nenhum componente dentro de `backend/intelligence/` importa código do OpenJarvis. A camada intelligence do OROS é totalmente independente.

Verificado por busca de `openjarvis` em todos os arquivos de `backend/intelligence/`:
- Zero resultados.

### 2.2 Componentes que usam código OpenJarvis indiretamente

O `OpenJarvis OllamaEngine` (usado por `backend/orchestrator.py`) tem seu próprio sistema de roteamento interno baseado em `EngineRegistry`, mas o OROS não usa esse sistema — o OROS instancia `OllamaEngine` diretamente e chama seus métodos `generate()` e `stream()`.

O `DefaultModelRouter` do OROS é uma implementação própria que não herda de nenhuma classe do OpenJarvis.

### 2.3 Relação entre DefaultModelRouter, ModelSelector, ExecutionAdapter e ProviderRegistryRepository

| Componente | Responsabilidade | Relacionamento |
|---|---|---|
| `DefaultModelRouter` | Decide qual modelo usar (perfil, VRAM, capacidades) | É o único a tomar decisão final no fluxo atual |
| `ModelSelector` | Pontua provedores por health/circuit/quota | Docstring diz ser "subordinado" ao `model_router.py`. Não é chamado no fluxo principal |
| `ExecutionAdapter` | Despacha chamada para adaptador registrado | Registrado no bootstrap (`LiteLLMAdapter`), mas não usado no caminho de chat |
| `ProviderRegistryRepository` | Persiste provedores/modelos/grupos em SQLite | Tabelas criadas (migrações v019, v020), mas uso em runtime não confirmado |

**Conclusão:** `ModelSelector`, `ExecutionAdapter` e `ProviderRegistryRepository` formam uma camada paralela que coexiste com o `DefaultModelRouter` mas não afeta a decisão de modelo no fluxo atual de conversação.

---

## 3. O que é Próprio do OROS vs. Herança do OpenJarvis

### 3.1 Próprio do OROS (não depende do OpenJarvis)

| Componente | Arquivo | Evidência |
|---|---|---|
| `DefaultModelRouter` | `backend/core/model_router.py` | Zero imports de `openjarvis.*` |
| `ModelSelector` | `backend/intelligence/orchestrator/selector.py` | Zero imports de `openjarvis.*` |
| `ExecutionAdapter` | `backend/intelligence/providers/adapter.py` | Zero imports de `openjarvis.*` |
| `LiteLLMAdapter` | `backend/intelligence/gateway/litellm_client.py` | Zero imports de `openjarvis.*` |
| `CircuitBreaker` | `backend/intelligence/orchestrator/circuit_breaker.py` | Zero imports de `openjarvis.*` |
| `HealthMonitor` | `backend/intelligence/orchestrator/health.py` | Zero imports de `openjarvis.*` |
| `QuotaManager` | `backend/intelligence/orchestrator/quotas.py` | Zero imports de `openjarvis.*` |
| `CredentialManager` | `backend/intelligence/credentials/*` | Zero imports de `openjarvis.*` |
| `ProviderRegistryRepository` | `backend/intelligence/providers/registry.py` | Zero imports de `openjarvis.*` |
| `InferenceRuntime` | `backend/infrastructure/models/inference_runtime.py` | Zero imports de `openjarvis.*` |
| `InferenceManager` | `backend/infrastructure/models/inference_manager.py` | Zero imports de `openjarvis.*` |
| Provedores (Ollama, llama.cpp, OpenAI) | `backend/infrastructure/models/*_provider.py` | Zero imports de `openjarvis.*` |
| `ConsumptionManager` | `backend/infrastructure/models/consumption.py` | Zero imports de `openjarvis.*` |
| `ModelRequest/Response`, `ModelProfile`, `RoutingDecision` | `backend/contracts/models.py` | Zero imports de `openjarvis.*` |
| `CognitiveEngine` | `backend/cognition/engine.py` | Zero imports de `openjarvis.*` |
| `ContextEngine` | `backend/cognition/context_engine.py` | Zero imports de `openjarvis.*` |

### 3.2 Depende do OpenJarvis (apenas no caminho legado `/api/chat`)

| Componente | Arquivo | O que usa do OpenJarvis |
|---|---|---|
| `run_orchestrator` | `backend/orchestrator.py` | `OllamaEngine`, `OrchestratorAgent`, `AgentContext`, `EventBus`, `Message`, `Role`, `ToolResult`, `BaseTool`, `ToolSpec` |
| `select_best_chat_model` | `backend/rag.py` | Não usa OpenJarvis (usa Ollama HTTP API diretamente) |
| `build_oros_tools` | `backend/orchestrator.py` | Classes herdam de `openjarvis.tools._stubs.BaseTool` |

---

## 4. Funcionalidades Utilizadas por InferenceRuntime

O `InferenceRuntime` do OROS usa exclusivamente componentes próprios:

| Funcionalidade | Componente | Arquivo | Depende do OpenJarvis? |
|---|---|---|---|
| Roteamento de modelo | `DefaultModelRouter.route()` | `backend/core/model_router.py` | Não |
| Execução de inferência | `provedor.infer()` | `backend/infrastructure/models/*_provider.py` | Não |
| Lease prioritário | `InferenceManager.lease()` | `backend/infrastructure/models/inference_manager.py` | Não |
| Fallback de modelo | `_prepare_and_route()` + retry | `backend/inference/models/inference_runtime.py` | Não |
| Gerenciamento de ciclo de vida (unload) | `provider.unload()` | `backend/infrastructure/models/*_provider.py` | Não |
| Rastreamento de consumo | `ConsumptionManager` | `backend/infrastructure/models/consumption.py` | Não |
| Métricas de inferência | `MetricsCollector.record_inference()` | `backend/observability/metrics/collector.py` | Não |

---

## 5. Componentes do OpenJarvis que Podem ser Eliminados sem Perder Funcionalidade

| Componente OpenJarvis | Usado pelo OROS? | Pode ser removido? | Justificativa |
|---|---|---|---|
| `openjarvis.agents.orchestrator.OrchestratorAgent` | Sim (caminho legacy) | **Não imediatamente** | É o core do loop de conversação `/api/chat`. Requereria reimplementação do loop de tool calling |
| `openjarvis.engine.ollama.OllamaEngine` | Sim (caminho legacy) | **Não imediatamente** | É o engine que fala com Ollama. O `InferenceRuntime` próprio do OROS tem provedores próprios mas não são usados pelo caminho legacy |
| `openjarvis.tools._stubs.BaseTool` | Sim (caminho legacy) | **Não imediatamente** | As 13 ferramentas do OROS herdam de `BaseTool`. Requereria reimplementação das ferramentas |
| `openjarvis.core.events.EventBus` | Sim (caminho legacy) | **Não imediatamente** | OROS assina eventos `TOOL_CALL_START/END` no `run_orchestrator`. O OROS tem seu próprio `EventBus` em `backend/core/event_bus.py` mas o caminho legacy usa o do OpenJarvis |
| `openjarvis.core.types.Message, Role, Conversation, ToolResult` | Sim (caminho legacy) | **Não imediatamente** | Usados para construir mensagens para o LLM. O OROS tem contratos próprios em `backend/contracts/` mas o caminho legacy usa os do OpenJarvis |
| `openjarvis.speech.faster_whisper.FasterWhisperBackend` | Parcial (apenas como wrapper) | **Sim** | OROS cria seu próprio `WhisperModel` e apenas atribui a `backend._model`. A classe wrapper pode ser substituída |
| `openjarvis.speech.elevenlabs_tts._elevenlabs_synthesize` | Sim (apenas ElevenLabs TTS) | **Sim** | Pode ser substituído por chamada direta via `httpx` (já é dependência do OROS) |
| `openjarvis.core.config.load_config()` | Sim (side effect via BaseAgent.__init__) | **Sim** | Só lê `~/.openjarvis/config.toml` para `temperature` e `max_tokens`. OROS passa esses valores explicitamente |
| `openjarvis.tools.storage.sqlite` | Não (apenas checado em diagnóstico) | **Sim** | Não usado por nenhum código do OROS. Tem dependência hard de `openjarvis_rust` (extensão Rust não instalada) |
| `openjarvis._rust_bridge` | Não | **Sim** | Só usado por `sqlite.py` que não é usado |

---

## 6. É Possível Remover o OpenJarvis Preservando a Camada Intelligence Integralmente?

**Sim.** A camada `backend/intelligence/` e `backend/core/model_router.py` + `backend/infrastructure/models/` são totalmente independentes do OpenJarvis. Zero imports de `openjarvis.*` em qualquer arquivo dessas camadas.

A remoção do OpenJarvis afetaria apenas o caminho legado `/api/chat` (`backend/orchestrator.py`) e partes do sistema de voz (`backend/voice.py`), não a camada Intelligence própria do OROS.

---

## 7. Responsabilidades Duplicadas

| Responsabilidade | Implementação 1 | Implementação 2 | Qual é usada no fluxo principal? |
|---|---|---|---|
| Roteamento de modelo | `DefaultModelRouter` (`core/model_router.py`) | `ModelSelector` (`intelligence/orchestrator/selector.py`) | `DefaultModelRouter` — `ModelSelector` não é chamado no fluxo de chat |
| Gateway de execução de modelo | `InferenceRuntime` (`infrastructure/models/`) | `ExecutionAdapter` (`intelligence/providers/adapter.py`) | `InferenceRuntime` — `ExecutionAdapter` registrado mas não usado no chat |
| Registro de provedores/modelos | `provider_pool` (bootstrap.py) | `ProviderRegistryRepository` (intelligence/providers/registry.py) | `provider_pool` — `ProviderRegistryRepository` não usado em runtime |
| Gerenciamento de ciclo de vida de modelo | `InferenceManager` + `provider.unload()` | Nenhuma duplicação | — |
| Rastreamento de consumo/custo | `ConsumptionManager` | Nenhuma duplicação | — |
| EventBus para tool calls | `openjarvis.core.events.EventBus` (legacy) | `backend/core/event_bus.py` (modular) | Legacy usa o do OpenJarvis; modular usa o próprio |

---

## 8. Conclusão da Análise Intelligence

A camada Intelligence do OROS (`backend/intelligence/`, `backend/core/model_router.py`, `backend/infrastructure/models/`) é **totalmente própria** e não depende do OpenJarvis. Ela pode ser preservada integralmente após a remoção da cópia vendored.

O que depende do OpenJarvis é apenas o caminho legado de conversação (`backend/orchestrator.py`), que usa `OrchestratorAgent`, `OllamaEngine`, `BaseTool`, `EventBus` e tipos de dados do OpenJarvis. Esses componentes precisariam ser migrados para implementações próprias do OROS antes que o OpenJarvis possa ser removido.

**Próximo documento:** `04-dependency-audit.md` — Auditoria de dependências externas.
