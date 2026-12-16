# Session Handoff — Encerramento OROS-TASK-LIFECYCLE & VAL-01 (2026-12-16)

- Projeto O.R.O.S.; branch `main`. `OROS-TASK-LIFECYCLE-01` e `OROS-TASK-LIFECYCLE-VAL-01` **concluídas com ressalvas documentadas**, prontas como base para os adaptadores CLI do OROS 3.0.
- Commits desta entrega (preservando alterações concorrentes em `knowledge_core/`, `spector/`, `speech/`):
  - `61b1c4c`, `6b02494`, `76dbacd`, `e7b30c2`, `a69876e`, `92a24f`, `9c70f14`, mais commit de encerramento documental.
- Estado final da arquitetura:
  - **1 único `PolicyManager`** (`backend/app/bootstrap.py:689`) e **1 único `ExecutionGateway`** (`backend/app/bootstrap.py:743`): `backend/tools/web/web_tools.py` (`WEB_SEARCH_PARAMETERS` / `WebSearchInput` normalizado com `query`, `max_results`, `save_to_vault` e `_CONTEXT_SEARCH_CALLBACK`) e `_gateway_get_current_time` permitiram eliminar a 2ª instância em `backend/orchestrator.py`.
  - **Ciclo único pré-aprovação**: canal operacional → `Task(AWAITING_APPROVAL)` (`oros.sqlite3`) ↔ `guardian_audit` (`guardian.sqlite3`) vinculados por `(task_id, tool_name, args_sha256)` → `/api/guardian/<id>/approve` (`execute: true`) revalida Gateway e dispara worker → `Evidence` → retorno à conversa original (Opção 2A) e `#tasks`.
  - **Modelo multi-processo (`start-oros.sh` + `start-wake-daemon.sh`)**: `_schema_lock` + captura de `"duplicate column name"` protegem DDL cross-process; `_REQUEST_LOCK` (`threading.Lock`) serializa deduplicação apenas no processo servidor principal (`manage.py runserver --noreload`), sendo esta a restrição documentada caso `wake_daemon` despache pendências idênticas em paralelo no mesmo instante (a endereçar no OROS 3.0 via despacho HTTP ao servidor único ou índice SQLite por coluna `dedup_key`).
- Insumo `OROS-LEAN-02` (`61b1c4c~1..9c70f14` por arquivo alterado):
  - Complexidade essencial nova: `backend/security/command_policy.py` (`496 LOC`, `87` branches — motor único de regras/segurança), `backend/runtime/background/task_approval_lifecycle.py` (`465 LOC`, `66` branches — orquestração pré-aprovação/Gateway/retorno), `backend/guardian.py` (`161→624`, `+463 LOC`, `+46` branches — TTL/reconciliação/digest).
  - Pontos com oportunidade de simplificação futura em `OROS-LEAN-02`: `backend/views.py` (`1995→2440`, `+445 LOC`, `+49` branches — ainda mistura handlers HTTP legados com runtime), `backend/orchestrator.py` (`1725→2015`, `+290 LOC`, `+38` branches — wrappers `_OrosTool` legados sobre o `ToolRegistry` único) e `frontend/js/views/tasks.js` (`497→721`, `+224 LOC`).
- Verificação e classificação das 4 falhas:
  - Pós-edição final (`9c70f14`): `223 passed in 66.17s` (24 arquivos, incluindo `tests/integration/test_voice_e2e_f10.py` `3/3` e `tests/integration/test_task_approval_e2e.py` + `tests/integration/test_lifecycle_acceptance_val01.py`).
  - `tests/frontend/test_remote_voice.mjs`: **preexistente/concorrente** (`git diff 6e72c9c` em `frontend/js/remote-voice.js`; não mexida nesta atividade).
  - `tests/integration/test_phase19_e2e_observability.py::test_etapa1_integrated_offline_e2e_pyramid`: **preexistente** (`assert list(range(1, 19)) == health["migrations"]` contra 26 migrações `v001..v026`).
  - `tests/test_api.py::test_vault_notes_endpoint`: **restrição do sandbox** (`/home/borges/minha-mente` fora do sandbox; passa `3 passed in 3.46s` fora do sandbox).
  - `tests/integration/test_voice_e2e_f10.py::test_e2e_scenario_a_local_offline_real_asr_tts_barge_in_and_stability`: **era regressão nossa** (`status\s+do\s+sistema` no `_VOICE_OPERATIONAL_RE`), corrigida em `9c70f14` e passando (`3/3`).
