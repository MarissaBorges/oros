# 07 — Plano de Remoção Gradual do OpenJarvis

**Data da auditoria:** 11 de dezembro de 2026  
**Objetivo:** Tornar o OROS completamente independente da cópia vendored do OpenJarvis, preservando todas as funcionalidades úteis.  
**Restrição:** Nenhum arquivo de produção foi modificado nesta etapa. Este é um plano de implementação.

---

## Princípios do Plano

1. **Não reescrever o que já funciona.** Aproveitar componentes existentes do OROS (`CognitiveEngine`, `OllamaModelProvider`, `ToolRegistry`, `EventBus` próprio).
2. **Etapas pequenas e reversíveis.** Cada etapa deve ter critério de aceitação claro e procedimento de rollback.
3. **Validar a cada etapa.** O backend deve inicializar e os fluxos principais devem funcionar após cada etapa.
4. **Manter o Spector intocado.** Nenhuma modificação no módulo Spector.
5. **Manter a camada Intelligence.** Ela já é independente do OpenJarvis.

---

## Visão Geral das Etapas

> **Ordem aprovada:** começar pelo baseline de testes e pelas duas substituições de voz (escopo menor), adiando a migração do `OrchestratorAgent` (coração da conversação) para uma fase posterior. Isso permite eliminar dependências sem mexer imediatamente no fluxo principal de conversação.

| Etapa | Objetivo | Risco | Tempo estimado |
|---|---|---|---|
| 0 | Baseline de testes: executar suíte existente e registrar falhas preexistentes | Baixo | 1-2 dias |
| 1 | Eliminar imports residuais e `ensure_openjarvis_path()` de módulos não essenciais | Baixo | 1-2 dias |
| 2 | Migrar `FasterWhisperBackend` para implementação própria do OROS | Baixo | 1-2 dias |
| 3 | Substituir `_elevenlabs_synthesize` por chamada direta via `httpx` | Baixo | 1 dia |
| 4 | Migrar `BaseTool`/`ToolSpec` para `ToolDefinition`/`ToolRegistry` do OROS | Médio | 3-5 dias |
| 5 | Migrar `EventBus`/`EventType` do OpenJarvis para `EventBus` próprio do OROS | Médio | 2-3 dias |
| 6 | Migrar tipos `Message`/`Role`/`Conversation`/`ToolResult` para contratos do OROS | Médio | 2-3 dias |
| 7 | Migrar `OllamaEngine` para `OllamaModelProvider` existente | Médio | 2-3 dias |
| 8 | Migrar `OrchestratorAgent` loop para `CognitiveEngine` existente | Alto | 5-8 dias |
| 9 | Remover `load_config()` side effect do OpenJarvis | Baixo | 1 dia |
| 10 | Validar inicialização e fluxos principais sem OpenJarvis | Médio | 2-3 dias |
| 11 | Remover pasta `vendor/OpenJarvis/` | Baixo | 1 dia |
| 12 | Executar suíte completa de testes e comparar com baseline | Médio | 2-3 dias |

---

## Detalhes por Etapa

### Etapa 0 — Baseline de testes (prévia a qualquer remoção)

**Objetivo:** Executar a suíte de testes existente antes de qualquer alteração, registrando falhas preexistentes para que não sejam confundidas com regressões introduzidas pela remoção do OpenJarvis.

**Arquivos envolvidos:** Nenhuma alteração de código. Apenas execução de testes e leitura de resultados.

**Dependências afetadas:** Nenhuma

**Alterações necessárias:** Nenhuma (apenas observação/registro)

**Testes obrigatórios:**
- Executar `uv run pytest` (ou equivalente) e registrar:
  - Quantidade de testes descobertos
  - Quantidade executada
  - Quantidade aprovada / falha / ignorada
  - Erros de ambiente
  - Falhas preexistentes (ex: `test_vault_notes_endpoint` sem vault acessível)

**Critério de aceitação:** Existe um registro escrito (documento `05-test-baseline.md`) do estado dos testes antes de qualquer remoção.

**Risco:** Baixo — não modifica nenhum arquivo de produção.

**Rollback:** N/A (não há alteração para reverter).

**Condição para avançar:** Baseline de testes documentado.

---

### Etapa 2 — Eliminar `ensure_openjarvis_path()` de módulos não essenciais

**Objetivo:** Remover a chamada `ensure_openjarvis_path()` de `backend/speech/asr/whisper/engine.py`, que só adiciona o caminho mas não importa nenhum módulo OpenJarvis depois.

**Arquivos envolvidos:**
- `backend/speech/asr/whisper/engine.py` (linha 16, 233)

**Dependências afetadas:** Nenhuma

**Alterações necessárias:**
- Remover `from backend.openjarvis_bridge import ensure_openjarvis_path` (linha 16)
- Remover `ensure_openjarvis_path()` (linha 233)
- O `_build_default_model` já importa `faster_whisper` diretamente

**Testes obrigatórios:**
- `backend/speech/asr/whisper/engine.py` deve continuar funcionando (FasterWhisperEngine deve carregar modelo)

**Critério de aceitação:** O módulo `speech/asr/whisper/engine.py` importa e funciona sem `ensure_openjarvis_path()`.

**Risco:** Baixo — o módulo já usa `faster_whisper` diretamente.

**Rollback:** Restaurar a importação e chamada.

**Condição para avançar:** `FasterWhisperEngine.ensure_loaded()` funciona sem o OpenJarvis path.

---

### Etapa 3 — Migrar `FasterWhisperBackend` para implementação própria

**Objetivo:** Substituir o uso de `openjarvis.speech.faster_whisper.FasterWhisperBackend` em `backend/voice.py` pela implementação já existente do OROS (`backend/speech/pipeline/speech_pipeline.py` ou `backend/speech/asr/whisper/engine.py`).

**Arquivos envolvidos:**
- `backend/voice.py` (linha 534, 563-569)

**Dependências afetadas:** `openjarvis.speech.faster_whisper`

**Alterações necessárias:**
- Em `_get_stt_backend()`, remover `from openjarvis.speech.faster_whisper import FasterWhisperBackend`
- Substituir a instância `FasterWhisperBackend` por uma wrapper própria do OROS que expõe a mesma interface usada pelo restante do código
- Ou adaptar o código que consome `_STT_BACKEND` para usar `FasterWhisperEngine` diretamente

**Testes obrigatórios:**
- `backend/voice.py` `_get_stt_backend()` deve retornar um backend funcional
- Transcrição de áudio deve funcionar

**Critério de aceitação:** Nenhum import de `openjarvis.speech.faster_whisper` permanece no código.

**Risco:** Baixo — OROS já tem `FasterWhisperEngine` próprio.

**Rollback:** Restaurar a importação do OpenJarvis.

**Condição para avançar:** STT funciona sem importar `openjarvis.speech.faster_whisper`.

---

### Etapa 4 — Substituir `_elevenlabs_synthesize` por chamada direta via `httpx`

**Objetivo:** Substituir a chamada a `openjarvis.speech.elevenlabs_tts._elevenlabs_synthesize` por uma implementação direta usando `httpx` (já é dependência do OROS).

**Arquivos envolvidos:**
- `backend/voice.py` (linha 1081-1082, 1084-1090)

**Dependências afetadas:** `openjarvis.speech.elevenlabs_tts`

**Alterações necessárias:**
- Remover `from openjarvis.speech.elevenlabs_tts import _elevenlabs_synthesize`
- Implementar `_synthesize_elevenlabs_direto()` usando `httpx` para chamar `https://api.elevenlabs.io/v1/text-to-speech/{voice_id}`
- Manter a mesma assinatura e comportamento (api_key, text, voice_id, model, output_format)

**Testes obrigatórios:**
- `_synthesize_elevenlabs()` deve funcionar com uma API key válida
- Deve retornar áudio MP3

**Critério de aceitação:** Nenhum import de `openjarvis.speech.elevenlabs_tts` permanece no código.

**Risco:** Baixo — `httpx` já é dependência do OROS.

**Rollback:** Restaurar a importação do OpenJarvis.

**Condição para avançar:** TTS ElevenLabs funciona sem importar `openjarvis.speech.elevenlabs_tts`.

---

### Etapa 5 — Migrar `BaseTool`/`ToolSpec` para `ToolDefinition`/`ToolRegistry` do OROS

**Objetivo:** As 13 classes de ferramenta em `backend/orchestrator.py` (`GetCurrentTimeTool`, `ListProjectsTool`, etc.) herdam de `openjarvis.tools._stubs.BaseTool`. Precisam ser migradas para usar `ToolDefinition` do `backend/cognition/tool_use.py` e registradas no `ToolRegistry`.

**Arquivos envolvidos:**
- `backend/orchestrator.py` (linhas 216-773 — todas as classes de ferramenta e `build_oros_tools()`)
- `backend/cognition/tool_use.py` (ToolDefinition, ToolRegistry — já existem)

**Dependências afetadas:** `openjarvis.tools._stubs`

**Alterações necessárias:**
- Para cada classe de ferramenta: substituir herança de `BaseTool` por uso de `ToolDefinition`
- Substituir `spec` property por instância de `ToolDefinition`
- Substituir `execute()` por handler compatível com `ToolRegistry.execute()`
- Atualizar `build_oros_tools()` para retornar lista de `ToolDefinition` ou registrar diretamente no `ToolRegistry`

**Testes obrigatórios:**
- `build_oros_tools()` deve retornar ferramentas funcionais
- Cada ferramenta deve executar corretamente via `ToolRegistry`
- `test_orchestrator_tools_registered` deve continuar passando

**Critério de aceitação:** Nenhuma classe de ferramenta herda de `openjarvis.tools._stubs.BaseTool`.

**Risco:** Médio — as 13 ferramentas são usadas no loop de conversação principal. Qualquer erro quebra a execução de ferramentas.

**Rollback:** Restaurar herança de `BaseTool`.

**Condição para avançar:** Todas as 13 ferramentas funcionam via `ToolRegistry` do OROS.

---

### Etapa 6 — Migrar `EventBus`/`EventType` do OpenJarvis para `EventBus` próprio do OROS

**Objetivo:** `backend/orchestrator.py` usa `openjarvis.core.events.Event`, `EventBus`, `EventType` para publicar eventos de tool call. Precisa migrar para `backend/core/event_bus.py` (`EventBus`, `StandardEventType`, `Event`).

**Arquivos envolvidos:**
- `backend/orchestrator.py` (linhas 166-182, imports na linha 42)
- `backend/core/event_bus.py` (já existe, pode precisar de extensão)

**Dependências afetadas:** `openjarvis.core.events`

**Alterações necessárias:**
- Substituir import de `openjarvis.core.events` por `backend.core.event_bus`
- Mapear `EventType.TOOL_CALL_START` → `StandardEventType.TOOL_CALL_START` (verificar se existe)
- Mapear `EventType.TOOL_CALL_END` → `StandardEventType.TOOL_CALL_END` (verificar se existe)
- Ajustar assinatura de `publish()` se necessário

**Testes obrigatórios:**
- Eventos de tool call devem ser publicados no `EventBus` próprio do OROS
- Subscribidores existentes devem continuar recebendo eventos

**Critério de aceitação:** Nenhum import de `openjarvis.core.events` permanece no código de produção.

**Risco:** Médio — o `event_bus` do OROS pode ter API ligeiramente diferente.

**Rollback:** Restaurar import do OpenJarvis.

**Condição para avançar:** Eventos de tool call funcionam com `EventBus` próprio do OROS.

---

### Etapa 7 — Migrar tipos `Message`/`Role`/`Conversation`/`ToolResult` para contratos do OROS

**Objetivo:** `backend/orchestrator.py` usa `openjarvis.core.types.Conversation`, `Message`, `Role`, `ToolResult` para construir mensagens para o LLM e resultados de ferramenta. Precisa migrar para `backend/contracts/models.py` (`ModelMessage`, `ModelResponse`, etc.) e `backend/contracts/tools.py` (`ToolCall`, `ToolResult`).

**Arquivos envolvidos:**
- `backend/orchestrator.py` (linha 43, 239, 253, e uso em `_history_to_messages`, `run_orchestrator`)
- `backend/contracts/models.py` (já existe)
- `backend/contracts/tools.py` (já existe)

**Dependências afetadas:** `openjarvis.core.types`

**Alterações necessárias:**
- Substituir `openjarvis.core.types.Message` por `backend.contracts.models.ModelMessage`
- Substituir `openjarvis.core.types.Role` por `backend.contracts.models.ModelRole` (ou similar)
- Substituir `openjarvis.core.types.Conversation` por estrutura própria do OROS
- Substituir `openjarvis.core.types.ToolResult` por `backend.contracts.tools.ToolResult`
- Atualizar `_history_to_messages()` e construção de mensagens em `run_orchestrator()`

**Testes obrigatórios:**
- Construção de mensagens para o LLM deve funcionar
- Resultados de ferramenta devem ser tipados corretamente
- Histórico de conversação deve ser preservado

**Critério de aceitação:** Nenhum import de `openjarvis.core.types` permanece no código de produção.

**Risco:** Médio — os tipos de dados são usados extensivamente no loop de conversação.

**Rollback:** Restaurar import do OpenJarvis.

**Condição para avançar:** Mensagens e resultados de ferramenta usam contratos próprios do OROS.

---

### Etapa 8 — Migrar `OllamaEngine` para `OllamaModelProvider` existente

**Objetivo:** `backend/orchestrator.py` usa `openjarvis.engine.ollama.OllamaEngine` para falar com Ollama. O OROS já tem `backend/infrastructure/models/local_provider.py` (`OllamaModelProvider`) que faz a mesma coisa.

**Arquivos envolvidos:**
- `backend/orchestrator.py` (linha 44, 1221 via `_get_ollama_engine()`)
- `backend/infrastructure/models/local_provider.py` (já existe)

**Dependências afetadas:** `openjarvis.engine.ollama`

**Alterações necessárias:**
- Substituir `OllamaEngine` por `OllamaModelProvider`
- Adaptar chamada `agent.run()` para usar `provider.infer()` ou `provider.generate_with_tools()`
- Ajustar parâmetros (temperature, max_tokens, etc.)

**Testes obrigatórios:**
- Inferência via Ollama deve funcionar
- Tool calling deve funcionar com o provedor próprio
- Fallback de modelo deve funcionar

**Critério de aceitação:** Nenhum import de `openjarvis.engine.ollama` permanece no código de produção.

**Risco:** Médio — a API de `OllamaModelProvider` pode diferir de `OllamaEngine`.

**Rollback:** Restaurar import do OpenJarvis.

**Condição para avançar:** Inferência e tool calling funcionam com `OllamaModelProvider`.

---

### Etapa 9 — Migrar `OrchestratorAgent` loop para `CognitiveEngine` existente

**Objetivo:** O `OrchestratorAgent` do OpenJarvis implementa o loop multi-turno com tool calling. O OROS já tem `backend/cognition/engine.py` (`CognitiveEngine`) que faz o mesmo. Esta é a migração mais complexa.

**Arquivos envolvidos:**
- `backend/orchestrator.py` (função `run_orchestrator`, linhas 1080-1298)
- `backend/cognition/engine.py` (`CognitiveEngine.answer()` — já existe)

**Dependências afetadas:** `openjarvis.agents.orchestrator`, `openjarvis.agents._stubs`

**Alterações necessárias:**
- Substituir a instância de `OrchestratorAgent` por `CognitiveEngine`
- Adaptar a construção de `system_prompt` para usar `PromptRegistry` do OROS
- Adaptar o loop de tool calling para usar `CognitiveEngine.answer()` com `max_tool_rounds`
- Adaptar o Guardian gate (`_guardian_gate`) para usar `ExecutionGateway` do OROS
- Adaptar emissão de eventos para usar `EventBus` próprio do OROS

**Testes obrigatórios:**
- Conversação completa via `/api/chat` deve funcionar
- Tool calling deve funcionar com aprovação do Guardian
- Streaming SSE deve funcionar
- Fallback quando Ollama está indisponível deve funcionar

**Critério de aceitação:** Nenhum import de `openjarvis.agents.orchestrator` ou `openjarvis.agents._stubs` permanece no código de produção.

**Risco:** Alto — esta é a funcionalidade central do produto. Requer testes extensivos.

**Rollback:** Restaurar uso de `OrchestratorAgent`.

**Condição para avançar:** Conversação completa via `/api/chat` funciona com `CognitiveEngine`.

---

### Etapa 10 — Remover `load_config()` side effect do OpenJarvis

**Objetivo:** `openjarvis.core.config.load_config()` é chamado por `BaseAgent.__init__` (indireto via `OrchestratorAgent`). Após a Etapa 8, isso não é mais necessário. Mas se alguma outra referência permanecer, remover.

**Arquivos envolvidos:**
- Qualquer arquivo que ainda importe `openjarvis.core.config`

**Dependências afetadas:** `openjarvis.core.config`, `openjarvis.core.paths`, `openjarvis.security.file_utils`

**Alterações necessárias:**
- Remover qualquer referência restante a `openjarvis.core.config`

**Testes obrigatórios:**
- Nenhum módulo do OROS importa `openjarvis.core.config`

**Critério de aceitação:** Nenhum import de `openjarvis.core.config` permanece no código.

**Risco:** Baixo — após a Etapa 8, isso já deve estar removido.

**Rollback:** N/A (não há substituição, apenas remoção).

**Condição para avançar:** Nenhum código do OROS importa `openjarvis.core.config`.

---

### Etapa 11 — Validar Inicialização e Fluxos Principais sem OpenJarvis

**Objetivo:** Comprovar que o OROS inicializa e funciona sem a pasta `vendor/OpenJarvis/src` no `sys.path`.

**Arquivos envolvidos:** Nenhuma alteração de código. Apenas validação.

**Dependências afetadas:** Nenhuma

**Alterações necessárias:**
- Renomear temporariamente `vendor/OpenJarvis/src` para `vendor/OpenJarvis/src_disabled`
- Executar `backend/manage.py` ou `backend/app/bootstrap.py` para verificar inicialização
- Testar endpoints principais: `/api/chat`, `/api/voice/transcribe`, `/api/voice/speak`, `/api/runtime/message`
- Executar testes que não dependem do OpenJarvis

**Testes obrigatórios:**
- `backend/app/bootstrap.py` `create_application()` deve funcionar
- `views.chat()` deve responder
- `views.voice_transcribe()` deve responder
- `views.voice_speak()` deve responder
- Testes unitários devem passar

**Critério de aceitação:** O backend inicializa e responde a requisições sem `vendor/OpenJarvis/src` no `sys.path`.

**Risco:** Médio — se algum import indireto foi esquecido, a inicialização falha.

**Rollback:** Restaurar `vendor/OpenJarvis/src` para o nome original.

**Condição para avançar:** Todos os fluxos principais funcionam sem o OpenJarvis no path.

---

### Etapa 12 — Remover pasta `vendor/OpenJarvis/`

**Objetivo:** Remover completamente a cópia vendored do OpenJarvis.

**Arquivos envolvidos:**
- `vendor/OpenJarvis/` (todo o diretório)

**Dependências afetadas:** Nenhuma (após a Etapa 10 validar independência)

**Alterações necessárias:**
- `rm -rf vendor/OpenJarvis/`
- Verificar que nenhum arquivo de configuração aponta para caminhos do OpenJarvis
- Verificar que `docs/` não referencia caminhos inexistentes

**Testes obrigatórios:**
- `find . -name "*.py" -exec grep -l openjarvis {} \;` deve retornar zero resultados (exceto `openjarvis_bridge.py` que pode ser removido ou mantido como stub)
- Backend inicializa normalmente

**Critério de aceitação:** O diretório `vendor/OpenJarvis/` não existe mais e o OROS funciona.

**Risco:** Baixo — a Etapa 10 já validou a independência.

**Rollback:** Não há rollback fácil (pasta removida). Backup recomendado antes da remoção.

**Condição para avançar:** Pasta removida e OROS funciona.

---

### Etapa 13 — Executar Suíte Completa de Testes e Comparar com Baseline

**Objetivo:** Confirmar que não há regressões após a remoção.

**Arquivos envolvidos:** Nenhuma alteração de código.

**Testes obrigatórios:**
- Todos os testes em `tests/` (exceto os que requerem Ollama/vault externos)
- `test_openjarvis_bridge_available` — este teste deve ser removido ou adaptado (testa funcionalidade do OpenJarvis que não existe mais)

**Critério de aceitação:** Todos os testes passam (exceto falhas preexistentes documentadas na seção 05).

**Risco:** Médio — algumas falhas podem surgir.

**Rollback:** Restaurar backup do `vendor/OpenJarvis/`.

**Condição para avançar:** Suíte de testes passa (com falhas preexistentes documentadas).

---

## 8. Sequência Recomendada e Dependências entre Etapas

```
Etapa 0 → Etapa 1 → Etapa 2 → Etapa 3 → Etapa 4 → Etapa 5 → Etapa 6 → Etapa 7 → Etapa 8 → Etapa 9 → Etapa 10 → Etapa 11 → Etapa 12 → Etapa 13
```

**Dependências críticas:**
- Etapa 0 (baseline) deve preceder qualquer outra etapa — registra falhas preexistentes antes de alterações
- Etapa 5 (BaseTool) deve preceder Etapa 9 (CognitiveEngine) — as ferramentas precisam estar no `ToolRegistry` antes que o `CognitiveEngine` as use
- Etapa 6 (EventBus) deve preceder Etapa 9 — o `CognitiveEngine` usa o `EventBus` próprio
- Etapa 7 (tipos) deve preceder Etapa 9 — o `CognitiveEngine` usa `ModelMessage`
- Etapa 8 (OllamaModelProvider) deve preceder Etapa 9 — o `CognitiveEngine` usa `InferenceRuntime`
- Etapa 11 deve preceder Etapa 12 — validar antes de remover

**Etapas que podem ser feitas em paralelo:**
- Etapa 2 e Etapa 3 (duas substituições de voz) — independentes, ambas de baixo risco
- Etapa 5 (BaseTool) e Etapa 6 (EventBus) — independentes

---

## 9. Riscos e Procedimentos de Rollback

| Risco | Probabilidade | Impacto | Mitigação | Rollback |
|---|---|---|---|---|
| Import indireto esquecido | Média | Alto (backend não inicia) | Etapa 11 valida inicialização | Restaurar `vendor/OpenJarvis/src` |
| API de `CognitiveEngine` diferente de `OrchestratorAgent` | Alta | Alto (conversação quebra) | Testes extensivos na Etapa 9 | Restaurar `OrchestratorAgent` |
| `OllamaModelProvider` não suporta tool calling igual ao `OllamaEngine` | Média | Alto (ferramentas quebram) | Testar tool calling na Etapa 8 | Restaurar `OllamaEngine` |
| `test_openjarvis_bridge_available` falha | Certa | Baixo (apenas teste) | Remover ou adaptar o teste | N/A |
| Alguma referência a `~/.openjarvis/` permanece | Baixa | Médio | Buscar por `.openjarvis` no código | Remover referência |

---

## 10. Critérios de Aceitação para Remoção Completa

O OpenJarvis só pode ser removido quando:

1. [ ] Nenhum módulo do OROS importa `openjarvis.*`
2. [ ] `backend/openjarvis_bridge.py` não é mais necessário (ou é um stub vazio)
3. [ ] `backend/orchestrator.py` não importa nada do OpenJarvis
4. [ ] `backend/voice.py` não importa nada do OpenJarvis
5. [ ] `backend/speech/asr/whisper/engine.py` não chama `ensure_openjarvis_path()`
6. [ ] `backend/views.py` não chama `runtime_info()` (ou usa um substituto)
7. [ ] Backend inicializa com `vendor/OpenJarvis/src` removido do `sys.path`
8. [ ] `/api/chat` funciona (conversação completa com tool calling)
9. [ ] `/api/voice/transcribe` funciona
10. [ ] `/api/voice/speak` funciona (incluindo ElevenLabs)
11. [ ] Testes unitários passam
12. [ ] Não há referências a caminhos inexistentes do OpenJarvis em docs/scripts

---

**Próximo documento:** `08-final-assessment.md` — Diagnóstico geral e resumo executivo.
