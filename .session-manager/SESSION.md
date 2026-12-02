# Session Snapshot

- Updated: 2026-12-02 (America/Sao_Paulo)
- Project: oros
- Branch: main
- Working tree: `OROS-F21`, `OROS-F22`, and `OROS-F23` completed locally on branch `main`; two unrelated staged renames under `frontend/assets/` preserved untouched in the index; no remote push.

## Current task
- Active: none (`OROS-F23` completed).
- Next backlog item: `OROS-F24` (Etapa 2.4 · Knowledge Mode, Busca Web Controlada, Checkpoints Markdown e `VaultManager`).

## Progress and evidence
- Added strict Pydantic v2 tool/structured contracts (`ToolCallRequest`, `ToolExecutionResult`, `StructuredOutputValidation`, `ToolSpecSummary`, `validate_json_schema`, `validate_structured_output`) in `backend/contracts/tools.py` and schema enforcement in `LocalModelProvider`, `LlamaCppModelProvider`, and `OpenAIModelProvider`.
- Unified `ToolRegistry`, `CognitiveEngine`, and `bootstrap.py` through thread-safe `ExecutionGateway` (`RLock`, `parameter_schema`, `specialist`, audited pre-execution rejections, and `awaiting_approval` tool loop protection); added `backend/prompts/modes/specialist.md`.
- Verified offline (`tests/integration/test_tool_calling_f23.py` security/P0/P3/P4/injection/failure/8-thread concurrency/bootstrap) and live (`tests/benchmarks/validate_tool_calling_f23.py`) on Ollama and `llama.cpp` `qwen3:4b-instruct` (recorded in `.session-manager/notes/fase-2-3-validation.md`).

## Decisions and limitations
- Continuing ADR-0001 (`backend/` in-place) and ADR-0003 (`qwen2.5:3b` resident + `qwen3:4b-instruct` `SPECIALIST` on-demand).
- Live E2E confirmed `qwen2.5:3b` dropped a P0 tool call under the full `ContextEngine` prompt while `qwen3:4b-instruct` succeeded 100% on both Ollama and `llama.cpp`, matching ADR-0003's specialist routing assignment.
- Commits are strictly local (`NO git push`).

## Next actions
1. Review `.session-manager/notes/fase-2-3-validation.md` and approve starting `OROS-F24` (Etapa 2.4).

## Read first next session
- `.session-manager/notes/fase-2-3-validation.md`
- `.session-manager/notes/etapa-2-wbs.md`
- `.session-manager/TASKS.md`
- `PROJECT_CONTEXT.md`
