# Session Snapshot

- Updated: 2026-12-01 (America/Sao_Paulo)
- Project: oros
- Branch: main
- Working tree: clean after local Phase 1.4 commit `cc77a3a`; commits remain local.

## Current task
- ID: OROS-F14
- Goal: Versioned prompts, selective context, cognitive strategies, safe tool use, evaluation, and external-content isolation.
- Status: completed; awaiting user approval before Phase 1.5.

## Progress and evidence
- Guardian policy edit explicitly approved by user and committed as `53060f7`.
- Cognitive Core committed as `cc77a3a`.
- Added `backend/cognition/`, modular `backend/prompts/`, and `backend/security/input_validation.py`.
- Bootstrap exposes `OrosApplication.cognitive_engine` and one registered read-only time tool.
- `tests/behavioral/test_cog_phase14.py`: 6 passed; full regression: 72 passed excluding the vault test dependent on an external path.
- Live Ollama checks: cognitive answer returned `OK`; structured task decomposition returned a valid two-step plan.

## Decisions and limitations
- External material is serialized and labeled untrusted. Tool execution remains controlled by registered handlers and `PolicyManager`, not model instructions.
- Evaluator uses explicit criterion matching; it is not a semantic proof of correctness.
- The legacy Django chat path is unchanged; the new cognitive engine is available through the application object.
- The local commits have not been pushed; prior automatic review rejected remote export without explicit authorization.

## Next actions
1. Obtain user approval for Phase 1.5 (`OROS-F15`).
2. On approval, implement proactivity, evidence tracking and execution gateway.

## Read first next session
- `.session-manager/TASKS.md`
- `backend/cognition/`
- `backend/security/input_validation.py`
