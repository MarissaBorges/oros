# Session Snapshot

- Updated: 2026-12-02 (America/Sao_Paulo)
- Project: oros
- Branch: main
- Working tree: Phase 1.8 (`OROS-F18`) completed locally; two unrelated staged renames under `frontend/assets/` left untouched in the index.

## Current task
- ID: OROS-F18 (completed); next backlog item: OROS-F19 (Phase 1.9 · Validação Integrada).
- Goal: Knowledge Mode with selective retrieval, incremental checkpoints, context economy, source-grounded synthesis, and verifiable vault operations.
- Status: completed locally; awaiting user approval to start `OROS-F19`.

## Progress and evidence
- `backend/knowledge/` implements `VaultManager`, `KnowledgeRetriever` (TTL cache + overlap scoring), `KnowledgeContextManager` (checkpoints, turn compression, bounded packing, `sanitize_source_id`), and `ResearchMode` (session lifecycle, `ModelProfile.KNOWLEDGE` routing, verified synthesis).
- `v004_knowledge_foundation` and `SQLiteKnowledgeRepository` persist `knowledge_sessions`, `knowledge_checkpoints`, and `vault_edit_history` using `ON CONFLICT(id) DO UPDATE`.
- `VaultManager` resolves `Vault` lazily, writes pre-edit backups to `.oros_backups/`, verifies SHA-256 on disk, records `Evidence(FILE_MODIFICATION)`, detects duplicate notes, updates frontmatter/links, and supports `restore(edit_id)`.
- `tests/integration/test_knowledge_phase18.py`: 6 passed (`KNOW-01..05`); full regression `.venv/bin/pytest -q --ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint`: 106 passed.
- `.venv/bin/python -m compileall -q backend tests` and `git diff --check` passed.

## Decisions and limitations
- `VaultManager` lazily opens the vault path so application startup works in isolated sandboxes without `/home/borges/minha-mente`.
- `sanitize_source_id` normalizes vault paths with spaces or diacritics to match `input_validation._SOURCE` while keeping exact `source_ref` provenance in the isolated content payload.
- `tests/test_api.py::test_vault_notes_endpoint` remains excluded in sandboxed runs because `/home/borges/minha-mente` is outside the workspace.
- Commits are local only (no remote push executed).

## Next actions
1. Request user approval to start `OROS-F19` (Phase 1.9 · Validação Integrada).
2. Implement `backend/observability/tracing/`, `metrics/`, and `evidence/` (`1.9.1`).
3. Run the full E2E and non-functional validation pyramid (`1.9.2`), close the traceability matrix (`1.9.3`), and verify §21 criteria (`1.9.4`).

## Read first next session
- `.session-manager/TASKS.md`
- `PROJECT_CONTEXT.md`
- `.session-manager/notes/etapa-1-wbs.md`
- `etapa_1_oros.md`
