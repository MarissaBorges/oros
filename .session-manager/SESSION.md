# Session Snapshot

- Updated: 2026-12-02 (America/Sao_Paulo)
- Project: oros
- Branch: main
- Working tree: `OROS-F21`..`OROS-F26` completed locally on branch `main`; two unrelated staged renames under `frontend/assets/` preserved untouched in the index; no remote push.

## Current task
- Active: none (`OROS-F26` completed).
- Next backlog item: `OROS-F27` (Etapa 2.7 · Modularização `backend/speech/`, Whisper Small, VAD, vocabulário configurável, pós-correção não-alucinatória e benchmark WER).

## Progress and evidence
- Inspected `/usr/bin/agy 1.5.17` (`--version`, `--help`, `acp`, `models`, `agent`) and closed Decision #7: controlled subprocess execution (`shell=False`, `--print --output-format json --sandbox --add-dir ...`) behind replaceable `ExternalAgentAdapter`/`AntigravityAdapter`.
- Implemented `backend/tools/antigravity/` (`adapter.py`, `antigravity_tools.py`, `__init__.py`) with dynamic capability probing, directory/symlink allowlist enforcement, forbidden-flag rejection (`--dangerously-skip-permissions`, `--remote-*`), atomic `sessions.json` + `.log` persistence with `--conversation` resume, `os.killpg` timeout/cancellation, `ExecutionGateway` tools (`antigravity_inspect` P0, `antigravity_plan` P1, `antigravity_execute` P2), and background handler `antigravity_task` in `backend/app/bootstrap.py` / `backend/app/lifecycle.py`.
- Verified `tests/tools/` + `tests/integration/test_fnd_foundation.py` (`31 passed in 3.78s`) and full offline suite (`170 passed, 1 deselected in 19.32s`), closing `E2-06` and `E2-15` (`verified`) in `.session-manager/notes/fase-2-6-validation.md`.

## Decisions and limitations
- Continuing ADR-0001 (`backend/` in-place) and ADR-0003 (`qwen2.5:3b` resident + `qwen3:4b-instruct` `SPECIALIST` on-demand).
- Decision #7 (§17) closed: `AntigravityAdapter` subprocess runtime behind `ExecutionGateway`; legacy `backend/coder.py` (`live_terminal.py`) preserved untouched for optional visible interactive terminals.
- Commits are strictly local (`NO git push`).

## Next actions
1. Review `.session-manager/notes/fase-2-6-validation.md` and approve starting `OROS-F27` (Etapa 2.7 · Whisper & Pipeline de Voz).

## Read first next session
- `.session-manager/notes/fase-2-6-validation.md`
- `.session-manager/notes/etapa-2-wbs.md`
- `.session-manager/TASKS.md`
- `PROJECT_CONTEXT.md`
