# Session Snapshot

- Updated: 2026-12-01 (America/Sao_Paulo)
- Project: oros
- Branch: main
- Working tree: Phase 1.6 completed locally; Phase 1.7 approved and started.

## Current task
- ID: OROS-F17
- Goal: Supervised self-evolution with auditable proposals, validation, approval barriers and rollback.
- Status: active; Phase 1.7 approved.

## Progress and evidence
- `backend/personality/` provides stable identity, safe expression by context, configurable style, and reviewable feedback proposals; `ContextEngine` injects guidance into the trusted prompt.
- `backend/focus/` manages persisted goals, milestones, priority justifications, idea parking, non-coercive deviation advice and explicit consent for sensitive profile fields. Etapa 1 conversations capture explicit time-bound commitments and offer non-blocking focus advice.
- `tests/integration/test_personality_focus_phase16.py`: 6 passed; full regression 84 passed, with the external vault test excluded. One transient resource-release failure occurred in the first regression run; the isolated test and subsequent full runs passed.
- `git diff --check` and `compileall` passed.

## Decisions and limitations
- Personality changes proposed from feedback are not automatically persisted; a trusted caller must apply the reviewed configuration change.
- User profile values are local and in memory only; consented sensitive values are not persisted across restarts.
- Focus advice is connected to Etapa 1 conversations; the legacy Django/OpenJarvis conversation path is not yet connected to it.
- Sensitive time-bound commitments are omitted from conversation history and are not registered automatically; explicit consent flow for later capture is not yet implemented.
- Push remains blocked by prior automatic approval review; commits are local.

## Next actions
1. Implement deterministic feedback classification and component planning.
2. Implement versioned, tested activation with approval gates and rollback.
3. Validate EVO-01..08 and commit completed work locally.

## Read first next session
- `.session-manager/TASKS.md`
- `.session-manager/TASKS.md`
- `backend/contracts/evolution.py`
- `backend/cognition/prompt_registry.py`
