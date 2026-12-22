# OROS Events Cinematic — Phase E Report: Project Intelligence & Continuity

**Status:** Phase E backend implementation and focused/regression verification completed (`121 passed`). Visual/cinematic prototype integration (Phase F) has **not** started. Phases C and D remain open for their respective external/visual acceptance items.

---

## Root Cause & Resolution of Earlier Test Hang

During initial verification, `test_event_runner.py` and `test_cinematic_phase_c.py` hung (`faulthandler` confirmed deadlock at `event_runner.py:_shared_snapshot` → `project_intelligence.py:build_project_snapshot` → `_shared_snapshot`):
1. **Deadlock:** `build_project_snapshot` invoked `self._shared_snapshot(...)` from inside the outer `_shared_snapshot(..., "project_intelligence", ...)` callback while holding a non-reentrant `threading.Lock()`.
2. **Mock compatibility:** `test_cinematic_phase_c.py` constructs `EventRunner` via `object.__new__(EventRunner)` (no `self.repository`) and uses `SimpleNamespace` task/focus mocks without `metadata`/`list_all`, and `test_six_event_activation_paths_persist_and_replay` expects `progress` to be `empty` when no user/project tasks or objectives exist (ignoring internal `background_runtime`/`event_runner` logs).
3. **Fix:** Removed nested `_shared_snapshot` calls completely (pre-fetching `tasks` and `objectives` outside `build_project_snapshot`), switched `EventRunner._run`'s snapshot lock to `threading.RLock()`, guarded `getattr(getattr(self, "repository", None), "db", None)`, made `project_intelligence.py` `getattr`-safe for lightweight mocks, and scoped `compose_progress` execution-log activities to user/project tasks (`task_id in task_ids` or `details.project_id`).

---

## Source Matrix, Fields & Limitations

| Module | Real Internal Sources | Key Fields Produced | Limitations / Explicit Gaps |
| --- | --- | --- | --- |
| **Daily Tasks — Blueprint** | `context.tasks.list_all` | `tasks` (`id`, `title`, `state`, `priority`, `deadline`, `project_id`, `project_name`, `component_id`, `component_name`, `dependencies`, `blockers`, `eligible`, `ineligible_reason`), `components`, `relations`, `architecture_available`, `representation`, `groups`, `dependency_cycles` | OROS has no dedicated modeling repository; `representation` is `"simplified"` unless `metadata.architecture` is explicitly provided. |
| **Weekly Focus — Pathfinder** | `context.focus.list_active`, `context.tasks` (completed) | `objectives` (`id`, `project_id`, `project_name`, `description`, `priority`, `deadline`, `next_action`, `milestones`, `completed_milestones`, `pending_milestones`, `next_milestone`, `blockers`, `completion_criteria`, `advancement_evidence`, `progress_percent`, `progress_known`) | `progress_percent` is `null` (`progress_known: false`) when no `steps` or documented progress history exists. |
| **Progress — Pulse** | `context.focus.list_all`, `context.tasks`, `context.execution_logs`, `knowledge_checkpoints`, read-only `git log` | `timezone`, `window_days`, `daily` (`date`, `counts_by_type`, `items`), `activities_count`, `associated_repos`, `objectives`, `tasks` | Git history is collected only for explicitly associated repos within authorized roots; unassociated repos are never guessed. |
| **Motivation — Adaptive Journey** | `context.tasks`, `context.focus.list_active`, `knowledge_checkpoints` | `environment` (`ascension`, `serenity`, `ignition`, `beyond`), `context` (`basis`, `eligible_task_ids`, `last_verified_progress`, `last_checkpoint`, `paused_or_interrupted_tasks`, `blockers`, `insufficient_information`), `segments`, `next_step`, `task_id`, `objective_id` | Checkpoints older than 48h are marked `outdated`. Session Markdown files are treated strictly as untrusted data. |
| **E6 — Newsletter Persistence** | Existing SQLite (`newsletter_presentations` table) | States: `collected`, `selected`, `presented`, `interrupted` | Inclusion in `PresentationPayload` records `selected` only; `presented` requires explicit confirmation (`EventRunner.confirm_newsletter_presented`). |

---

## Example Payloads (Illustrative Shapes)

- **Daily Tasks:** `{"tasks": [{"id": "t-ready", "title": "Build API", "state": "created", "priority": 1, "project_id": "oros", "component_id": "api", "dependencies": ["t-done"], "blockers": [], "eligible": true, "ineligible_reason": null}], "architecture_available": false, "representation": "simplified", "groups": [{"project_id": "oros", "project_name": "OROS", "task_ids": ["t-ready"]}], "dependency_cycles": []}`
- **Weekly Focus:** `{"objectives": [{"id": "foc-1", "project_id": "oros", "description": "Phase E", "progress_percent": 50.0, "progress_known": true, "completed_milestones": ["Audit"], "pending_milestones": ["Tests"], "next_milestone": "Tests"}]}`
- **Progress:** `{"timezone": "America/Sao_Paulo", "window_days": 14, "daily": [{"date": "2026-12-21", "counts_by_type": {"git_commit": 1}, "items": [{"type": "git_commit", "project_id": "demo", "author_attributed": true}]}], "activities_count": 1}`
- **Motivation:** `{"environment": "ignition", "context": {"basis": "active_task_or_checkpoint_continuity", "last_checkpoint": {"id": "chk-1", "status": "valid"}, "blockers": [], "insufficient_information": false}, "next_step": "Build API"}`

---

## Query Efficiency & Verification

- **Snapshot reuse:** Within a single `EventRunner` execution across `daily_tasks`, `weekly_focus`, `progress`, and `motivation`, `tasks.list_all` is queried **1 time** and `focus` (`list_active` / `list_all`) **1 time**, with `0` additional LLM calls (`tokens_used == 0`).
- **Tests executed (`.venv/bin/python`):**
  - `DJANGO_SECRET_KEY=phase_e_diag timeout 180 .venv/bin/python -m pytest tests/events/ -vv -x --tb=short -o faulthandler_timeout=30`: **46 passed in 7.47s** (includes all 6 new tests in `tests/events/test_cinematic_phase_e.py`, plus Phases B/C/EVT-03).
  - `DJANGO_SECRET_KEY=phase_e_final timeout 180 .venv/bin/python -m pytest tests/events/ tests/integrations/ tests/contracts/test_integrations.py -q --tb=short -o faulthandler_timeout=30`: **121 passed in 11s**.
  - `node tests/frontend/test_event_presentation.mjs`: **7 passed**.
  - `git diff --check`: **exit 0**.

## Remaining / Unverified Items

- **Phase D (Open):** Real Google OAuth consent (blocked by Tailscale access) and live Open-Meteo call (sandbox has no external network).
- **Phase C (Open):** Visual prototype acceptance.
- **Phase F:** Visual/cinematic prototype integration not started.
