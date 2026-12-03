# Session Snapshot

- Updated: 2026-12-03 (America/Sao_Paulo)
- Project: oros; branch: main (14 commits ahead of origin/main; no push per prior session instruction).
- Working tree: OROS-F27 in progress with uncommitted code; two staged frontend asset renames belong to earlier user work and were preserved.

## Current task
- Active: OROS-F28 (inference concurrency). F27 real-voice acceptance was deferred by the user and remains in backlog.
- Backlog: OROS-F27 (real speech acceptance) and OROS-F29 (integrated evaluation). Legacy Django/OpenJarvis path unification remains a known integration issue.

## Progress and evidence
- Connected `backend/voice.py::transcribe_audio` to `backend/speech/` pipeline. Browser asks for confirmation on uncertain transcript; wake daemon requests repetition and holds execution.
- Verified `.venv/bin/pytest --ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint --disable-warnings`: 180 passed, 1 deselected in 14.52 s.
- Offline Piper synthetic benchmark (18 phrases, CPU/int8): corrected WER base 0.2426, small 0.1541; key-term recall 14/22 vs 19/22; mean latency 461 vs 1277 ms. See `.session-manager/notes/fase-2-7-validation.md`.
- `git diff --check` and compileall passed before the final documentation changes.

## F28 progress and next actions
- Added `InferenceManager` priority admission and safe idle unload; integrated with `InferenceRuntime`. New concurrency tests pass; full offline suite: 182 passed, 1 deselected in 14.33 s.
1. Coordinate Whisper with shared admission and wire automatic idle unload.
2. Measure ack, inference TTFT and total latency separately and test recovery under load.
3. Return to F27 real voice benchmark when the user supplies authorized recordings and references.

## Read first
- `.session-manager/TASKS.md`
- `.session-manager/notes/fase-2-7-validation.md`
- `.session-manager/TASKS.md`
- `PROJECT_CONTEXT.md`
