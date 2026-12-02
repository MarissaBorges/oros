# ADR-0001: In-place modular evolution inside backend package

- Status: accepted
- Date: 2026-11-27
- Deciders: User, Session Manager
- Related tasks: OROS-F11

## Context
The repository already contains an active Django + OpenJarvis application under `backend/` and `frontend/` with uncommitted local changes, while `etapa_1_oros.md` specifies a clean modular directory hierarchy (`app/`, `core/`, `runtime/`, `contracts/`, `config/`, `infrastructure/`, `cognition/`, `knowledge/`, `autonomy/`, `personality/`, `focus/`, `evolution/`, `security/`, `observability/`, `prompts/`). Creating a disconnected top-level package would fragment configuration, tests, and Django integration.

## Decision
Implement the new O.R.O.S. Etapa 1 architectural layers directly within the existing `backend/` directory (`app/`, `core/`, `contracts/`, `config/`, `infrastructure/`, `observability/`, etc.) instead of creating a parallel top-level package, keeping legacy Django endpoints and uncommitted workspace modifications intact.

## Alternatives considered
- Parallel top-level `oros/` package:
  - Pros: Exact literal match with the illustrative tree in `etapa_1_oros.md` §15.
  - Cons: Duplicates runtime wiring, requires adapter shims to bridge Django `backend/`, and postpones integration with existing services.

## Consequences
- Positive: Immediate incremental integration with Django (`backend/views.py`, `backend/urls.py`), single Python package namespace, and zero disruption to uncommitted work.
- Negative: Legacy modules (`backend/orchestrator.py`, `backend/shell.py`, `backend/guardian.py`) coexist with new Etapa 1 modules (`backend/core/`, `backend/infrastructure/`) until Phases 1.2–1.5 complete consolidation.
- Follow-up: Enforce strict architectural boundary tests verifying `backend/core/` never imports `sqlite3` or `backend.infrastructure.*`.

## Evidence and references
- [etapa_1_oros.md](etapa_1_oros.md)
- [backend/urls.py](backend/urls.py)
