# Session Snapshot

- Updated: 2026-12-02 (America/Sao_Paulo)
- Project: oros
- Branch: main
- Working tree: `main` synced with `origin/main` at `852b7f0`; two unrelated staged renames under `frontend/assets/` preserved untouched in the index.

## Current task
- Active: none (Etapa 1 `OROS-F11`..`OROS-F19` completed).
- Planned backlog: Etapa 2 (`OROS-F21`..`OROS-F29`) registered in `.session-manager/TASKS.md`, awaiting user confirmation before starting `OROS-F21`.

## Progress and evidence
- Saved authoritative Etapa 2 specification v2.0 in `etapa_2_oros.md`.
- Created Etapa 2 WBS, hardware/gap analysis, 17-ID matrix (`E2-01`..`E2-17`), 12-metric tracker (§13.1), and 8 open benchmark decisions (§17) in `.session-manager/notes/etapa-2-wbs.md`.
- Populated `OROS-F21`..`OROS-F29` (`Status: backlog`) in `.session-manager/TASKS.md`.
- Verified local hardware baseline on 2026-12-02: Intel Core i5-11320H (4C/8T), 15 GiB RAM (~11 GiB available), NVIDIA GeForce GTX 1650 (4096 MiB VRAM, driver `620.73.04`, CUDA `13.5`); `/usr/bin/ollama` and `/usr/bin/agy` (`1.5.17`) installed; `llama-server`/`llama-cli` not installed; `backend/voice.py` already runs `faster-whisper` with `small` default, Silero VAD, and PT-BR prompt/hotwords.

## Decisions and limitations
- Architecture continues under ADR-0001 (in-place modular evolution inside `backend/`), mapping `etapa_2_oros.md` §11 modules onto `backend/`.
- No application code modified, no packages installed, and no `git commit`/`git push` executed during planning registration.

## Next actions
1. Confirm keeping ADR-0001 (`backend/` in-place structure) and how to provision `llama.cpp` with CUDA (`sm_75` for GTX 1650).
2. Decide whether to commit the Etapa 2 specification/planning files, and approve starting `OROS-F21` (Etapa 2.1).

## Read first next session
- `.session-manager/TASKS.md`
- `.session-manager/notes/etapa-2-wbs.md`
- `etapa_2_oros.md`
- `PROJECT_CONTEXT.md`
