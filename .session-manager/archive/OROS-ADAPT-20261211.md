# Trilha OpenJarvis → OROS — tarefas concluídas

## Ativo — Trilha OpenJarvis → OROS (adaptador CognitiveEngine)

### OROS-ADAPT-01 — [Etapa OpenJarvis→OROS] Mapear contrato de run_orchestrator()
- Status: completed
- Created: 2026-12-11
- Updated: 2026-12-11
- Objective: Mapear o contrato real de entrada e saída de `run_orchestrator()`, identificar todos os consumidores e listar os tipos necessários para o adaptador sobre o CognitiveEngine.
- Acceptance criteria:
  - [x] Contrato de entrada de `run_orchestrator()` documentado (parâmetros, defaults, tipos)
  - [x] Contrato de saída (payload dict) completo: `ack`, `answer`, `steps`, `sources`, `tools_used`, `pending_approvals`, `model`, `runtime`, `turns`, `usage`, `latency_ms`, `error`
  - [x] Lista de consumidores do payload registrada
  - [x] Diferenças de comportamento identificadas entre OpenJarvis e CognitiveEngine
- Target files: `backend/orchestrator.py`, `backend/views.py`, `tests/test_orchestrator_voice_coder.py`
- Progress: Contrato maçado completamente. Consumidores: `views.py:_run_chat_turn` (linha 187), `views.py:chat_stream` (linha 1368, SSE), `wake_daemon.py` (linha 516, voz). Eventos SSE: `step`, `tool_start`, `tool_done`, `approval_required`, `done`. Frontend `chat.js` consome `ack`, `token`/`delta`/`chunk`, `done` (answer, sources, research_semantics, conversation_id), `error`.
- Evidence: Leituras de `backend/orchestrator.py:1122-1298`, `backend/views.py:187-264`, `backend/views.py:1368-1412`, `backend/wake_daemon.py:516-530`, `frontend/js/views/chat.js:299-356`.
- Blockers: nenhuma
- Next action: Iniciar OROS-ADAPT-02 (integrar CognitiveEngine)

### OROS-ADAPT-02 — [Etapa OpenJarvis→OROS] Integrar CognitiveEngine ao adaptador
- Status: completed
- Created: 2026-12-11
- Updated: 2026-12-11
- Objective: Adaptar histórico, ferramentas (ToolRegistry com as 14 ferramentas já migradas), inferência e resultado do `run_orchestrator()` para usar `CognitiveEngine` + `InferenceRuntime`/`LocalModelProvider` + `ContextEngine`, sem alterar ainda o comportamento dos endpoints.
- Acceptance criteria:
  - [x] Histórico `history` (dict) convertido para `list[ModelMessage]`
  - [x] 14 ferramentas registradas no `ToolRegistry` com `ToolDefinition` compatível
  - [x] `max_turns=5` mapeado para `max_tool_rounds` com comportamento equivalente
  - [x] Saída `CognitiveResult` convertida para payload compatível com `run_orchestrator()`
  - [x] Nenhuma alteração no `backend/cognition/engine.py`
- Target files: `backend/orchestrator.py`, `backend/cognition/engine.py` (leitura apenas), `backend/cognition/tool_use.py`, `backend/cognition/context_engine.py`, `backend/contracts/models.py`
- Progress: Adaptador local existente validado; histórico, registro, orçamento de 4 rodadas e payload cobertos.
- Evidence: `tests/test_orchestrator_adapter.py` e testes focados de registro/seleção: 4 passed; `git status` confirma `backend/cognition/engine.py` intacto.
- Blockers: nenhuma
- Next action: OROS-ADAPT-03 (Guardian Gate).

### OROS-ADAPT-03 — [Etapa OpenJarvis→OROS] Integrar Guardian Gate e aprovações
- Status: completed
- Created: 2026-12-11
- Updated: 2026-12-11
- Objective: Integrar o `_guardian_gate` existente ao ciclo de execução do adaptador, garantindo que nenhuma ferramenta de risco (`run_shell`, `code_with_antigravity`, `vault_write_note`, `open_or_focus`) execute sem passar pelo Guardian.
- Acceptance criteria:
  - [x] Guardian chamado antes da execução pelo gateway para ferramentas de risco
  - [x] Negação injeta `ToolObservation` em `awaiting_approval` e preenche `pending_approvals`
  - [x] Ferramentas não-arriscadas executam sem interrupção do Guardian
  - [x] Sem modificação no `backend/cognition/engine.py` (adaptador de ferramentas/intermediário)
- Target files: `backend/orchestrator.py`, `backend/guardian.py`
- Progress: Registro legado agora intercepta chamadas de risco antes do gateway OROS; Gateway continua mediando todas as execuções.
- Evidence: `tests/test_orchestrator_adapter.py`: 4 passed, incluindo recusa Guardian e execução segura via gateway.
- Blockers: nenhuma
- Next action: OROS-ADAPT-04 (eventos).

### OROS-ADAPT-04 — [Etapa OpenJarvis→OROS] Integrar EventBus e eventos de turno/ferramenta
- Status: completed
- Created: 2026-12-11
- Updated: 2026-12-11
- Objective: Publicar eventos de turno e de ferramenta via `EventBus` do OROS e `StandardEventType`, preservando o contrato SSE consumido pelo frontend.
- Acceptance criteria:
  - [x] Eventos de tool start/end emitidos para cada `tools.execute()`
  - [x] Eventos de turno (start/end) emitidos por iteração do CognitiveEngine
  - [x] Payload SSE compatível com o consumido atualmente (`tools_used`, `steps`, `pending_approvals`)
  - [x] Nenhum novo sistema de eventos criado (reutilizar `backend/core/event_bus.py`)
- Target files: `backend/orchestrator.py`, `backend/core/event_bus.py`, `backend/contracts/events.py`
- Progress: Eventos tipados de turno/ferramenta publicados no EventBus existente; SSE mantém tool_start/tool_done, step e approval_required.
- Evidence: `tests/test_orchestrator_adapter.py`: 5 passed, incluindo sequência tipada no EventBus e SSE de aprovação.
- Blockers: nenhuma
- Next action: OROS-ADAPT-05 (validação de ponta a ponta).

### OROS-ADAPT-05 — [Etapa OpenJarvis→OROS] Validação de ponta a ponta
- Status: completed
- Created: 2026-12-11
- Updated: 2026-12-11
- Objective: Executar testes de ferramentas, múltiplas chamadas, falhas, aprovações e fallback, comparando com o baseline da suíte selecionada.
- Acceptance criteria:
  - [x] `build_oros_tools()` registra exatamente 14 ferramentas no `ToolRegistry`
  - [x] `test_orchestrator_tools_registered` e `test_select_tools_for_query_routes_efficiently` aprovados
  - [x] Teste: `run_orchestrator("Que horas são?")` retorna `answer` com data/hora e `tools_used` com `get_current_time`
  - [x] Teste: ferramenta de risco sem aprovação → `pending_approvals` preenchido, ferramenta não executada
  - [x] Teste: falha de ferramenta → `tools_used[].ok == False`, `answer` com erro, sem exceção inesperada
  - [x] Teste: múltiplas tool calls em um turno executam (sequencialmente) e retornam `answer` final
  - [x] Suíte selecionada de `tests/test_orchestrator_voice_coder.py` sem novas falhas
- Target files: `tests/test_orchestrator_voice_coder.py`, `backend/orchestrator.py`
- Progress: Checagens de integração e falha concluídas; grounding de horário passou a registrar `get_current_time`.
- Evidence: `tests/test_orchestrator_adapter.py tests/test_orchestrator_voice_coder.py`: 31 passed; Ollama local real retornou horário e `tools_used=[get_current_time]` sem erro.
- Blockers: nenhuma
- Next action: OROS-ADAPT-06 (remover import legado restante).

### OROS-ADAPT-06 — [Etapa OpenJarvis→OROS] Remover imports OpenJarvis do caminho legado
- Status: completed
- Created: 2026-12-11
- Updated: 2026-12-11
- Objective: Somente após validação, remover os imports remanescentes do OpenJarvis em `backend/orchestrator.py` (`AgentContext`, `OrchestratorAgent`, `EventBus`/`Event`/`EventType`, `Conversation`/`Message`/`Role`/`ToolResult`, `OllamaEngine`).
- Acceptance criteria:
  - [x] `backend/orchestrator.py` não importa mais `openjarvis.agents.orchestrator`, `openjarvis.core.events`, `openjarvis.core.types`, `openjarvis.engine.ollama`
  - [x] `run_orchestrator()` mantém o mesmo contrato de entrada/saída
  - [x] Nenhum teste regressa
  - [x] `vendor/OpenJarvis/` mantido (não removido nesta etapa)
  - [x] Módulos protegidos não modificados
- Target files: `backend/orchestrator.py`
- Progress: `ToolResult` local substitui o último tipo OpenJarvis; importação e setup de caminho removidos.
- Evidence: `rg` sem imports OpenJarvis no arquivo; suíte selecionada: 31 passed na repetição; `git diff --check` passou. Uma execução anterior teve falha intermitente no ASR real, que passou isoladamente e na repetição.
- Blockers: nenhuma
- Next action: nenhuma.
