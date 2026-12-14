# 08 — Avaliação Final: Remoção do OpenJarvis

**Data da auditoria:** 11 de dezembro de 2026  
**Status:** Relatório final — nenhuma alteração de implementação foi realizada.

---

## Resumo Executivo

O OROS depende de uma cópia vendored do OpenJarvis em `vendor/OpenJarvis/src`, mas essa dependência está **concentrada em um subconjunto pequeno de módulos**. A camada própria de inteligência do OROS (`backend/core/model_router.py`, `backend/infrastructure/models/`, `backend/intelligence/`) é **totalmente independente** do OpenJarvis. A dependência real está no caminho legado de conversação (`/api/chat`, implementado em `backend/orchestrator.py`) e em partes pontuais do sistema de voz (`backend/voice.py`).

A remoção é viável sem perda de funcionalidades, pois o OROS já possui implementações próprias para todos os componentes críticos do OpenJarvis que ele usa (`CognitiveEngine`, `OllamaModelProvider`, `ToolRegistry`, `EventBus`, `FasterWhisperEngine`). O que falta é migrar o caminho legado para usar esses componentes próprios.

---

## 1. Tamanho Real da Dependência do OROS em Relação ao OpenJarvis

### 1.1 O que existe no diretório vendor/OpenJarvis/

| Componente | Tamanho aproximado | Usado pelo OROS? |
|---|---|---|
| `src/openjarvis/` (Python) | ~100+ módulos | ~15 módulos (~15%) |
| `frontend/` (React/Tauri SPA) | ~200+ arquivos | Não |
| `rust/` (crates Rust) | ~15 crates | Não |
| `configs/`, `examples/` | Configurações de exemplo | Não |
| `pyproject.toml`, `uv.lock` | Manifesto e lockfile | Não (não instalado pelo OROS) |

### 1.2 Módulos OpenJarvis efetivamente importados pelo OROS

Dos ~100+ módulos Python do OpenJarvis, apenas **15 são importados** pelo código do OROS:

**Críticos (caminho legado `/api/chat`):**
1. `openjarvis.agents.orchestrator.OrchestratorAgent`
2. `openjarvis.agents._stubs` (BaseAgent, ToolUsingAgent, AgentContext, AgentResult)
3. `openjarvis.engine.ollama.OllamaEngine`
4. `openjarvis.engine._stubs` (InferenceEngine, StreamChunk, ResponseFormat)
5. `openjarvis.engine._base` (EngineConnectionError)
6. `openjarvis.engine._http_async` (AsyncHTTPEngineMixin)
7. `openjarvis.tools._stubs` (BaseTool, ToolSpec)
8. `openjarvis.core.events` (EventBus, EventType, Event)
9. `openjarvis.core.types` (Conversation, Message, Role, ToolCall, ToolResult)

**Parciais (sistema de voz):**
10. `openjarvis.speech.faster_whisper.FasterWhisperBackend` (apenas como wrapper)
11. `openjarvis.speech.elevenlabs_tts._elevenlabs_synthesize` (apenas ElevenLabs TTS)

**Diagnóstico apenas (não usado em execução):**
12. `openjarvis.core.config.load_config` (side effect via BaseAgent.__init__)
13. `openjarvis.core.paths` (indireto via config.py)
14. `openjarvis.security.file_utils` (indireto via config.py)
15. `openjarvis.core.registry` (indireto via vários módulos)

**Não usado (apenas checado em `runtime_info()`):**
- `openjarvis.tools.storage.sqlite` (requer `openjarvis_rust` não instalado)
- `openjarvis._rust_bridge`

---

## 2. Partes Efetivamente Utilizadas

| Funcionalidade | Componente OpenJarvis | Usado em | Pode ser substituído por? |
|---|---|---|---|
| Loop multi-turno com tool calling | `OrchestratorAgent` | `backend/orchestrator.py` `run_orchestrator()` | `CognitiveEngine` (`backend/cognition/engine.py`) |
| Inferência via Ollama | `OllamaEngine` | `backend/orchestrator.py` `_get_ollama_engine()` | `OllamaModelProvider` (`backend/infrastructure/models/local_provider.py`) |
| Classes base de ferramenta | `BaseTool`, `ToolSpec` | `backend/orchestrator.py` 13 classes | `ToolDefinition`, `ToolRegistry` (`backend/cognition/tool_use.py`) |
| Barramento de eventos | `EventBus`, `EventType` | `backend/orchestrator.py` tool call events | `EventBus`, `StandardEventType` (`backend/core/event_bus.py`) |
| Tipos de mensagem | `Message`, `Role`, `Conversation` | `backend/orchestrator.py` | `ModelMessage` (`backend/contracts/models.py`) |
| Resultado de ferramenta | `ToolResult` | `backend/orchestrator.py` | `ToolResult` (`backend/contracts/tools.py`) |
| STT backend wrapper | `FasterWhisperBackend` | `backend/voice.py` `_get_stt_backend()` | `FasterWhisperEngine` (`backend/speech/asr/whisper/engine.py`) |
| TTS ElevenLabs | `_elevenlabs_synthesize` | `backend/voice.py` `_synthesize_elevenlabs()` | Chamada direta via `httpx` |

---

## 3. Funcionalidades Já Incorporadas ao OROS

O OROS já possui implementações próprias que espelham a funcionalidade do OpenJarvis:

| Funcionalidade | Implementação OpenJarvis | Implementação própria do OROS | Arquivo |
|---|---|---|---|
| Roteamento de modelo | `DefaultModelRouter` (OpenJarvis não tem equivalente direto) | `DefaultModelRouter` | `backend/core/model_router.py` |
| Execução de inferência | `OllamaEngine` | `OllamaModelProvider` | `backend/infrastructure/models/local_provider.py` |
| Gerenciamento de ciclo de vida | `InferenceEngine` + `EngineRegistry` | `InferenceManager` + `provider.unload()` | `backend/infrastructure/models/inference_manager.py` |
| Registro de ferramentas | `ToolRegistry` (OpenJarvis) | `ToolRegistry` (OROS) | `backend/cognition/tool_use.py` |
| Execução de ferramentas com aprovação | `ToolExecutor` | `ExecutionGateway` + `PermissionManager` | `backend/security/execution_gateway.py` |
| Barramento de eventos | `EventBus` (OpenJarvis) | `EventBus` (OROS) | `backend/core/event_bus.py` |
| Loop multi-turno com tools | `OrchestratorAgent` | `CognitiveEngine.answer()` | `backend/cognition/engine.py` |
| STT engine | `FasterWhisperBackend` | `FasterWhisperEngine` | `backend/speech/asr/whisper/engine.py` |
| TTS engine | Vários backends (Edge, Piper, ElevenLabs) | `VoiceManager` + adaptadores | `backend/voice_manager/` |
| Contratos de modelo | `ModelRequest/Response` (OpenJarvis) | `ModelRequest/Response` (OROS) | `backend/contracts/models.py` |

---

## 4. Funcionalidades que Ainda Precisam Ser Migradas

| Funcionalidade | Componente OpenJarvis | O que precisa ser feito | Complexidade |
|---|---|---|---|
| Loop de conversação `/api/chat` | `OrchestratorAgent` | Adaptar `run_orchestrator()` para usar `CognitiveEngine` | Alta |
| Classes de ferramenta (13 itens) | `BaseTool` subclasses | Migrar para `ToolDefinition` + `ToolRegistry` | Média |
| Eventos de tool call | `openjarvis.core.events.EventBus` | Usar `backend/core.event_bus.EventBus` | Média |
| Tipos de mensagem para LLM | `openjarvis.core.types.Message/Role` | Usar `backend/contracts.models.ModelMessage/Role` | Média |
| Inferência via Ollama | `OllamaEngine` | Usar `OllamaModelProvider` existente | Média |
| STT backend wrapper | `FasterWhisperBackend` | Usar `FasterWhisperEngine` existente | Baixa |
| TTS ElevenLabs | `_elevenlabs_synthesize` | Chamada direta via `httpx` | Baixa |
| `load_config()` side effect | `openjarvis.core.config` | Remover (não usado explicitamente pelo OROS) | Baixa |

---

## 5. O que Pode ser Removido Imediatamente (após validação)

Após a validação da Etapa 10 do plano de remoção, os seguintes componentes podem ser removidos sem impacto funcional:

| Componente | Justificativa |
|---|---|
| Todo o diretório `vendor/OpenJarvis/` | Nenhum código do OROS importará mais dele |
| `backend/openjarvis_bridge.py` | Pode ser removido ou mantido como stub vazio (apenas `runtime_info()` era usado por diagnóstico) |
| Referências a `~/.openjarvis/` em `views.py` (linha 1130-1131) | Apenas para diagnóstico de conectores Google do Spector — pode ser mantido se o Spector usa |
| Referência à string "openjarvis" em `voice.py` (linha 916, 925) | Apenas mapas de fonética para texto — não é dependência de código |
| Referência à string "openjarvis" em `post_corrector.py` (linha 236) | Apenas padrão de regex para filtragem de nomes de arquivo |

---

## 6. O que Precisa Ser Preservado

| Componente | Por que preservar |
|---|---|
| `CognitiveEngine` (`backend/cognition/engine.py`) | Substituto do `OrchestratorAgent` — loop multi-turno com tool calling |
| `OllamaModelProvider` (`backend/infrastructure/models/local_provider.py`) | Substituto do `OllamaEngine` — inferência via Ollama |
| `ToolRegistry` + `ExecutionGateway` (`backend/cognition/tool_use.py`, `backend/security/execution_gateway.py`) | Substituto de `BaseTool` + `ToolExecutor` |
| `EventBus` (`backend/core/event_bus.py`) | Substituto de `openjarvis.core.events.EventBus` |
| `FasterWhisperEngine` (`backend/speech/asr/whisper/engine.py`) | Substituto do `FasterWhisperBackend` wrapper |
| `ModelRequest/Response`, `ModelProfile` (`backend/contracts/models.py`) | Substituto de `openjarvis.core.types` |
| `InferenceRuntime` (`backend/infrastructure/models/inference_runtime.py`) | Orquestração de inferência própria do OROS |
| Camada `backend/intelligence/` | Totalmente independente do OpenJarvis — deve ser preservada |
| Módulo `spector/` | Não modificado nesta auditoria |

---

## 7. Papel Real da Camada Intelligence

A camada `backend/intelligence/` do OROS é **totalmente própria** e não tem relação com o OpenJarvis:

- **Zero imports** de `openjarvis.*` em qualquer arquivo de `backend/intelligence/`
- **Zero imports** de `openjarvis.*` em `backend/core/model_router.py`
- **Zero imports** de `openjarvis.*` em `backend/infrastructure/models/`

Seus componentes (`ModelSelector`, `ExecutionAdapter`, `LiteLLMAdapter`, `ProviderRegistryRepository`, `CircuitBreaker`, `HealthMonitor`, `QuotaManager`, `CredentialManager`) formam uma camada paralela ao `DefaultModelRouter` do core. Não são usados no fluxo principal de chat atual, mas constituem infraestrutura própria do OROS para expansão futura (provedores cloud, quotas, circuit breaker).

**Conclusão:** A camada Intelligence deve ser preservada integralmente. Não depende do OpenJarvis e não precisa ser removida.

---

## 8. Testes Executados e Resultados

| Teste | Arquivo | Relacionado ao OpenJarvis? | Resultado |
|---|---|---|---|
| `test_openjarvis_bridge_available` | `tests/test_orchestrator_voice_coder.py:34` | Sim | **Não executado** (requer Ollama, modelos, ambiente completo) |
| `test_orchestrator_tools_registered` | `tests/test_orchestrator_voice_coder.py:42` | Indireto (usa `build_oros_tools` que herda de `BaseTool`) | **Não executado** |
| `test_select_tools_for_query_routes_efficiently` | `tests/test_orchestrator_voice_coder.py:55` | Indireto | **Não executado** |
| Outros ~69 testes | Diversos | Não | **Não executados** (ambiente não possui Ollama/modelos externos) |

**Falhas preexistentes conhecidas (não relacionadas ao OpenJarvis):**
- `tests/test_api.py::test_vault_notes_endpoint` — falha quando `/home/borges/minha-mente` é inalcançável
- Validações externas pendentes: `OROS-F27`, `SPECTOR-VAL-01`, `OROS-UI-V2-01`

**Nenhum teste foi executado nesta auditoria** devido à falta de dependências de ambiente (Ollama, modelos, vault). A baseline foi registrada estaticamente.

---

## 9. Maiores Riscos da Remoção

| Risco | Probabilidade | Impacto | Mitigação |
|---|---|---|---|
| `CognitiveEngine.answer()` tem API diferente de `OrchestratorAgent.run()` | Alta | Alto — `/api/chat` quebra | Testes extensivos na Etapa 9; manter `OrchestratorAgent` como fallback durante transição |
| `OllamaModelProvider` não suporta tool calling igual ao `OllamaEngine` | Média | Alto — ferramentas quebram | Testar tool calling na Etapa 8; comparar comportamento |
| Import indireto esquecido (algum módulo ainda importa OpenJarvis) | Média | Alto — backend não inicia | Etapa 11 valida inicialização completa |
| `test_openjarvis_bridge_available` falha após remoção | Certa | Baixo — apenas um teste | Remover ou adaptar o teste para não testar OpenJarvis |
| Algum código referencia `~/.openjarvis/` e quebra | Baixa | Médio | Buscar por `.openjarvis` no código antes da remoção |

---

## 10. Menor Sequência de Alterações para Eliminar a Dependência

> **Ordem aprovada:** começar pelo baseline de testes e pelas duas substituições de voz (escopo menor), adiando a migração do `OrchestratorAgent` (coração da conversação) para uma fase posterior. Isso permite eliminar dependências sem mexer imediatamente no fluxo principal de conversação.

As 6 fases mínimas e essenciais (das 14 planejadas) que devem ser feitas em sequência:

1. **Etapa 0 (Baseline de testes):** Executar suíte existente e registrar falhas preexistentes (baixo risco, 1-2 dias)
2. **Etapa 1 (Limpeza de imports):** Eliminar `ensure_openjarvis_path()` de módulos não essenciais (baixo risco, 1-2 dias)
3. **Etapa 2 + 3 (Voz — substituir imediatamente):** Substituir `FasterWhisperBackend` por `FasterWhisperEngine` próprio do OROS e substituir `_elevenlabs_synthesize` por chamada direta via `httpx` (baixo risco, 2-3 dias)
4. **Etapa 4 + 5 + 6 (Ferramentas, eventos e tipos — médio risco):** Migrar 13 classes `BaseTool` para `ToolRegistry`, migrar `EventBus` do OpenJarvis para o próprio do OROS, migrar tipos `Message`/`Role` para contratos do OROS (médio risco, 6-8 dias)
5. **Etapa 7 + 8 (Inferência — médio/alto risco):** Migrar `OllamaEngine` para `OllamaModelProvider` existente, depois migrar `OrchestratorAgent` para `CognitiveEngine` (alto risco, 7-11 dias) ← **ponto crítico, adiado deliberadamente**
6. **Etapa 9 + 10 + 11 + 12 + 13 (Limpeza e validação — baixo risco):** Remover `load_config()` side effect, validar inicialização sem OpenJarvis, remover pasta `vendor/OpenJarvis/`, executar suíte completa e comparar com baseline (baixo risco, 6-9 dias)

**Tempo estimado total:** 23-34 dias de desenvolvimento, distribuídos em 6 fases.

**Não há atalho:** a migração do `OrchestratorAgent` para `CognitiveEngine` é o ponto de não-retorno. Sem ela, o OpenJarvis não pode ser removido porque o caminho legado `/api/chat` depende diretamente dele. Esta migração é deliberadamente adiada para depois das substituições de voz e do baseline de testes, permitindo eliminar dependências de escopo menor primeiro sem riscos ao fluxo principal de conversação.

---

## Diagnóstico Geral

O OROS tem uma dependência real mas **limitada** do OpenJarvis. Aproximadamente 15 de 100+ módulos Python do OpenJarvis são importados, e todos têm equivalentes próprios já implementados no OROS. A remoção é viável sem perda de funcionalidades, requerendo principalmente a migração do caminho legado de conversação (`backend/orchestrator.py`) para usar os componentes próprios do OROS (`CognitiveEngine`, `OllamaModelProvider`, `ToolRegistry`, etc.).

A camada Intelligence do OROS é totalmente independente e deve ser preservada. O módulo Spector não é afetado. Nenhuma dependência externa exclusiva do OpenJarvis precisa ser mantida no `pyproject.toml` do OROS.

**O OpenJarvis pode ser removido.** O caminho para isso é claro, as implementações substitutivas já existem no OROS, e o plano de 12 etapas fornece uma sequência segura e reversível.
