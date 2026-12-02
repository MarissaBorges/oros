# Session Snapshot

- Updated: 2026-12-01 (America/Sao_Paulo)
- Project: oros
- Branch: main
- Working tree: historical changes organized into local commits; `backend/guardian.py` remains uncommitted pending a security-policy decision.

## Current task
- ID: OROS-F13
- Goal: Local model provider, routed inference, and local benchmark.
- Status: completed; awaiting user approval before Phase 1.4.

## Progress and evidence
- Added provider boundary, Ollama local adapter, inference runtime, adaptive routing, and bootstrap wiring.
- Existing OpenJarvis path continues to use the same local Ollama service; new runtime is exposed via `OrosApplication.inference_runtime`.
- Benchmarked `qwen2.5:3b` and `qwen3:4b-instruct`: 6/6 smoke cases each; details in `notes/fase-1-3-benchmark.md`.
- Full regression suite passed after final additions, excluding the vault test that accesses a path outside the workspace.
- Local commits: Phase 1.3 (`6dfa27c`), foundation (`449ef5b`), runtime (`c38f5a7`), operational modules (`da1663c`), API (`0449b96`), frontend (`f3ed137`), docs (`7da3a9d`), prototype (`39dce8c`), Guardian SQLite (`178e58a`).

## Decisions and limitations
- Kept existing model defaults. Six smoke cases per model do not justify changing them.
- RAM/VRAM benchmark figures are snapshots; long-session stability remains for later integrated validation.
- The legacy vault API test depends on `/home/borges/minha-mente` and was excluded from the sandboxed regression suite.
- `backend/guardian.py` has a pre-existing local edit removing `pacman -s` from destructive-action classification. Its commit was rejected by automatic security review; the edit was preserved unstaged.
- Commits remain local; remote push was previously rejected because the user authorized commits but not export to the remote.

## Next actions
1. Receive user approval for Phase 1.4 (`OROS-F14`).
2. On approval, start prompt registry and context engineering.

## Read first next session
- `.session-manager/TASKS.md`
- `.session-manager/notes/fase-1-3-benchmark.md`
- `backend/infrastructure/models/`
