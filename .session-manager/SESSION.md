# Session Snapshot

- Updated: 2026-12-02 (America/Sao_Paulo)
- Project: oros
- Branch: main
- Working tree: `OROS-F21`..`OROS-F25` completed locally on branch `main`; two unrelated staged renames under `frontend/assets/` preserved untouched in the index; no remote push.

## Current task
- Active: none (`OROS-F25` completed).
- Next backlog item: `OROS-F26` (Etapa 2.6 · Inspeção de `agy 1.5.17` e `AntigravityAdapter` independente via `ExecutionGateway`).

## Progress and evidence
- Implemented controlled `CommandExecutor` (`backend/tools/terminal/command_executor.py`) using `shell=False` and `start_new_session=True`, strict allowlist across `P0`..`P3` tiers, dangerous command/flag/metacharacter rejection, symlink/directory confinement to `permissions.allowed_shell_dirs`, process-group timeout (`os.killpg`), bounded `stdout`/`stderr` capture, and active `CancellationToken` integration.
- Registered `terminal_read`, `terminal_workspace`, `terminal_execute`, and `terminal_sensitive` in `backend/tools/terminal/terminal_tools.py` through `ExecutionGateway`, plus `TerminalSpecialist` (`backend/tools/terminal/specialist.py`) and background handler `terminal_command` in `backend/app/bootstrap.py` / `backend/app/lifecycle.py`.
- Verified `tests/tools/test_terminal_specialist_e2.py` + `test_tool_calling_f23.py` + `test_fnd_foundation.py` (`29 passed in 2.87s`) and full offline repository suite (`163 passed, 1 deselected in 17.86s`), closing `E2-05` (`verified`) and `E2-15` (`partial_verified`) in `.session-manager/notes/fase-2-5-validation.md`.

## Decisions and limitations
- Continuing ADR-0001 (`backend/` in-place) and ADR-0003 (`qwen2.5:3b` resident + `qwen3:4b-instruct` `SPECIALIST` on-demand).
- Legacy `backend/shell.py` remains preserved untouched for backward compatibility with legacy paths; new runtime/agent terminal operations route strictly through `TerminalSpecialist` -> `ExecutionGateway` -> `CommandExecutor`.
- Commits are strictly local (`NO git push`).

## Next actions
1. Review `.session-manager/notes/fase-2-5-validation.md` and approve starting `OROS-F26` (Etapa 2.6 · Antigravity CLI Adapter).

## Read first next session
- `.session-manager/notes/fase-2-5-validation.md`
- `.session-manager/notes/etapa-2-wbs.md`
- `.session-manager/TASKS.md`
- `PROJECT_CONTEXT.md`
