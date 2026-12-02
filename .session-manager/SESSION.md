# Session Snapshot

- Updated: 2026-12-01 (America/Sao_Paulo)
- Project: oros
- Branch: main
- Working tree: Phase 1.6 code committed locally as `6e135cd` and `2bda605`; documentation updated in this snapshot.

## Current task
- ID: OROS-F16
- Goal: Contextual personality and persistent, advisory focus tracking.
- Status: completed; awaiting user approval before Phase 1.7.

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
1. Await user approval for Phase 1.7 (`OROS-F17`).

## Read first next session
- `.session-manager/TASKS.md`
- `backend/personality/`
- `backend/focus/`
