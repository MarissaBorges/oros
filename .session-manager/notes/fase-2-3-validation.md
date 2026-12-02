# Fase 2.3 — Validação de Contratos Estritos de Tool Calling, Structured Output e `ExecutionGateway`

- **Data:** 2026-12-02
- **Tarefa:** `OROS-F23` (Etapa 2.3)
- **Testes offline:** [test_tool_calling_f23.py](../../tests/integration/test_tool_calling_f23.py)
- **Validação ao vivo:** [validate_tool_calling_f23.py](../../tests/benchmarks/validate_tool_calling_f23.py)

## 1. Contratos, Validação e Arquitetura Entregues

- **Contratos Pydantic estritos (`extra="forbid"`, `validate_assignment=True`) em [tools.py](../../backend/contracts/tools.py):**
  - `ToolCallRequest` (`from_provider_call`, `tool_name` identificador válido, `arguments: dict`, `specialist`, `task_id`, `approval_id`).
  - `ToolExecutionResult` (`ToolCallStatus`: `completed`, `partially_completed`, `awaiting_approval`, `blocked`, `failed`; invariante exigindo `allowed=True` e `evidence_id` + `observed_result` quando há `action_ref` concluído).
  - `StructuredOutputValidation` e `ToolSpecSummary`.
  - `validate_json_schema` (tipos estritos rejeitando `bool` como `integer`/`number`, `enum`, `required`, `additionalProperties`, `minLength`/`maxLength`, `minimum`/`maximum`, `minItems`/`maxItems`, `items` recursivo) e `validate_structured_output` (JSON Schema ou Pydantic `BaseModel`).
- **Validação nos provedores ([provider.py](../../backend/infrastructure/models/provider.py), `local_provider.py`, `llama_cpp_provider.py`, `openai_provider.py`):**
  - `parse_structured_content(content, request.response_schema)` rejeita qualquer saída JSON fora do schema pedido.
- **Mediação exclusiva pelo `ExecutionGateway` ([execution_gateway.py](../../backend/security/execution_gateway.py), [tool_use.py](../../backend/cognition/tool_use.py), [engine.py](../../backend/cognition/engine.py), [bootstrap.py](../../backend/app/bootstrap.py)):**
  - `ExecutionGateway` thread-safe (`RLock`), com `parameter_schema`, `specialist`, `has_action`, `list_actions`, `record_rejected_call` e `execute_tool_request`.
  - `ToolRegistry(..., gateway=execution_gateway)` conectado no `bootstrap.py`: o modelo apenas propõe `ToolCallRequest`; **todas** as ações (`P0`–`P4`) e rejeições prévias passam por validação de schema, política por domínio, aprovação humana vinculada/uso único e registro em `execution_logs` + `evidences`.
  - `CognitiveEngine.answer(...)` propaga `task_id`, `specialist` e `approvals`, e limpa `request.tools` quando ocorre `awaiting_approval` para evitar reenvio repetido de ação não aprovada na mesma rodada.

## 2. Cobertura Offline (Segurança, Falhas, Concorrência e Múltiplos Especialistas)

- `test_f23_strict_contracts_and_pydantic_structured_validation`: `extra="forbid"`, identificadores inválidos, rejeição de `ToolExecutionResult` sem evidência e validação via `BaseModel`.
- `test_f23_providers_enforce_strict_json_schema_on_structured_output`: `LocalModelProvider` (Ollama) e `LlamaCppModelProvider` rejeitam `bool` como `integer` e campos extras (`additionalProperties: false`).
- `test_f23_gateway_governs_p0_p3_p4_security_failures_and_injection`: `P0` gera `Evidence` + `ExecutionLog`; `P3` retém em `awaiting_approval` com zero execução até aprovação humana (rejeitando auto-aprovação do modelo); `P4`, ferramenta desabilitada, padrão bloqueado (`rm -rf /`), argumentos inválidos e prompt injection são sempre bloqueados e auditados; falha interna do handler é registrada como `failed`.
- `test_f23_concurrent_gateway_tool_calls_and_multispecialist_filtering`: 8 threads simultâneas executando 12 chamadas mistas (`P0`, `P3`, inválida) no mesmo SQLite WAL sem falhas de concorrência (`4 completed`, `4 awaiting_approval`, `4 blocked`) e filtragem por `specialist` (`terminal`, `knowledge`).
- `test_f23_bootstrap_wires_cognitive_tools_through_execution_gateway`: `create_application()` roteia `get_current_time` via `ExecutionGateway` com `Evidence` e `ExecutionLog` persistidos e carrega `backend/prompts/modes/specialist.md`.

## 3. Validação E2E ao Vivo (Ollama e `llama.cpp`)

Executada com `OrosApplication` temporário + 3 ferramentas multi-especialista (`consultar_status_sistema` P0/`terminal`, `ler_nota_simulada` P0/`knowledge`, `instalar_pacote_simulado` P3/`terminal`):

| Runtime / Modelo | Structured Output Válido | Latência Struct | P0 via `ExecutionGateway` | P3 via `ExecutionGateway` | Observação |
|---|---|---:|---|---|---|
| **Ollama** `qwen3:4b-instruct` | `True` | 5639.43 ms | `completed` (`ev_475447cc307f4b89`, `log=1`, `10002.53 ms`) | `awaiting_approval` (`approval_id=422b9cffa495440a81b1192b4a277f26`, `executed=False`, `log=1`) | Fluxo E2E completo em PT-BR |
| **`llama.cpp`** `qwen3:4b-instruct` (Q8_0 KV) | `True` | 1654.43 ms | `completed` (`ev_10dc36f07be64463`, `log=1`, `9132.88 ms`) | `awaiting_approval` (`approval_id=ba68be92439c456894f632f62d934e45`, `executed=False`, `log=1`) | Idle VRAM pós-stop `59 MiB` |
| **Ollama** `qwen2.5:3b` | `True` | 4003.85 ms | `observations=[]` sob prompt completo do `ContextEngine` | `awaiting_approval` (`approval_id=73d5ee9978d84e90bc92d527a24473d2`, `executed=False`, `log=1`) | Reforça [ADR-0003](../decisions/0003-local-model-selection-and-resource-aware-routing.md): `qwen3:4b-instruct` é o modelo indicado para `SPECIALIST` |

**Correções identificadas durante a validação ao vivo:**
1. Adicionado [specialist.md](../../backend/prompts/modes/specialist.md), ausente em `backend/prompts/modes/`.
2. `ContextEngine.build_request` agora anexa `EXTERNAL_DATA_RULE` quando há registros externos selecionados, preservando isolamento de dados não confiáveis sem poluir turnos limpos.
3. `CognitiveEngine.answer` limpa `request.tools` após `awaiting_approval` para o modelo informar a pendência ao usuário em vez de repetir a chamada bloqueada.
