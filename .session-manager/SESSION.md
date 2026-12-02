# Session Snapshot

- Updated: 2026-12-02 (America/Sao_Paulo)
- Project: oros
- Branch: main
- Working tree: Phase 1.7 (`OROS-F17`) completed locally; two unrelated staged renames under `frontend/assets/` left untouched in the index.

## Current task
- ID: OROS-F17 (completed); next backlog item: OROS-F18 (Phase 1.8 · Knowledge Foundation).
- Goal: Supervised self-evolution with auditable proposals, isolated test validation, single-use human approval barriers, and rollback.
- Status: completed locally; awaiting user approval to start `OROS-F18`.

## Progress and evidence
- `backend/evolution/` implements the full supervised evolution pipeline: `FeedbackInterpreter`, `BehaviorAnalyzer`, `ComponentMapper`, `ChangePlanner`, `PatchGenerator`, `TestRunner`, `VersionManager`, and `RollbackManager`, wired in `backend/app/bootstrap.py` and `OrosApplication`.
- `v003_evolution_changes` and `SQLiteEvolutionChangeSetRepository` persist immutable staged `EvolutionChangeSet` baselines/candidates; `SQLiteEvolutionProposalRepository.save` uses `ON CONFLICT(id) DO UPDATE` to preserve foreign-key integrity, and `EvolutionChangeSet` disables `str_strip_whitespace` so exact text hashes match.
- `PromptRegistry.restore_bundled` and `deactivate_all` enable clean rollback to bundled prompts alongside rollback to prior validated prompt versions, config overrides, and atomic file restoration.
- `tests/integration/test_evolution_planning_phase17.py` + `tests/integration/test_evolution_phase17.py`: 16 passed; full regression `.venv/bin/pytest -q --ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint`: 100 passed.
- `.venv/bin/python -m compileall -q backend tests` and `git diff --check` passed.

## Decisions and limitations
- Critical targets (`backend/core/`, `backend/security/`, `backend/prompts/core/`, `backend/autonomy/permissions/`, and all Python file targets) always require a trusted human approval consumed once via `ApprovalManager`; model/LLM/assistant actors are rejected.
- `TestRunner` sets `OROS_EVOLUTION_ISOLATED_RUN=1` inside the copied workspace subprocess to avoid recursive self-invocation during isolated test runs.
- `tests/test_api.py::test_vault_notes_endpoint` remains excluded in sandboxed runs because `/home/borges/minha-mente` is outside the workspace.
- Commits are local only (no remote push executed).

## Next actions
1. Request user approval to start `OROS-F18` (Phase 1.8 · Knowledge Foundation).
2. Implement `backend/knowledge/` (`research_mode.py`, `context_manager.py`, `retrieval/`, `vault_manager.py`) upon approval.
3. Validate `KNOW-01..05`.

## Read first next session
- `.session-manager/TASKS.md`
- `PROJECT_CONTEXT.md`
- `etapa_1_oros.md`
- `backend/vault.py`
