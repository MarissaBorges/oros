# Session Snapshot

- Updated: 2026-12-02 (America/Sao_Paulo)
- Project: oros
- Branch: main
- Working tree: `OROS-F21`..`OROS-F24` completed locally on branch `main`; two unrelated staged renames under `frontend/assets/` preserved untouched in the index; no remote push.

## Current task
- Active: none (`OROS-F24` completed).
- Next backlog item: `OROS-F25` (Etapa 2.5 · `TerminalSpecialist` e `CommandExecutor` controlado via `ExecutionGateway`).

## Progress and evidence
- Implemented `backend/tools/web/web_tools.py` (`web_search`, `web_extract`) with strict Pydantic schemas, SSRF validation, `offline_mode="strict"` enforcement, `isolate_external(..., trust="untrusted")`, and mandatory `ExecutionGateway` mediation (`RuntimeError` if invoked without Gateway).
- Added atomic verifiable Markdown persistence in `backend/knowledge/session_files.py` covering `research_session/<session_id>/{objective,hypotheses,sources,findings,decisions,checkpoint}.md` with per-file SHA-256 hashes, manifest verification, tamper detection, and audited SQLite fallback (`IntegrityReport`, `RecoveredResearchState`, `CheckpointIntegrityError`).
- Evolved `ResearchMode`, `VaultManager` (`detect_outdated_notes`, `update_index` preserving backups/SHA-256/Evidence/restore), and `backend/app/bootstrap.py` (`knowledge_research` background handler with non-blocking conversation and idempotent checkpoint resume).
- Verified `tests/knowledge/` + `tests/integration/test_knowledge_phase18.py` (`25 passed in 2.02s`), full offline suite (`142 passed, 1 deselected in 13.55s`), and closed Decision #8 (`etapa-2-wbs.md`, `.session-manager/notes/fase-2-4-validation.md`).

## Decisions and limitations
- Continuing ADR-0001 (`backend/` in-place) and ADR-0003 (`qwen2.5:3b` resident + `qwen3:4b-instruct` `SPECIALIST` on-demand).
- Decision #8 (§17) closed: hybrid persistence combining atomic SHA-256-verified `research_session/*.md` snapshots, SQLite WAL state/history, TTL `KnowledgeRetriever`, and audited SQLite fallback.
- Live DuckDuckGo HTML scrape smoke test routed cleanly through `ExecutionGateway` (`action_ref`, `Evidence`, `integrity_valid=True`), returning `0` HTML matches (`partially_completed`) without fabricating sources.
- Commits are strictly local (`NO git push`).

## Next actions
1. Review `.session-manager/notes/fase-2-4-validation.md` and approve starting `OROS-F25` (Etapa 2.5 · Terminal Specialist).

## Read first next session
- `.session-manager/notes/fase-2-4-validation.md`
- `.session-manager/notes/etapa-2-wbs.md`
- `.session-manager/TASKS.md`
- `PROJECT_CONTEXT.md`
