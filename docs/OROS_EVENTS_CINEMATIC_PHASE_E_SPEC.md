# OROS Events Cinematic — Phase E Specification: Project Intelligence & Continuity

Status: **Drafted & Approved for Phase E Implementation**  
Scope: E0–E6 (Backend contracts, shared context composition, deterministic rules, and E6 newsletter presentation persistence).  
Out of scope: Visual/cinematic prototype integration (Phase F+), automatic LLM calls, new databases/schedulers, or live Google OAuth consent.

---

## E0 — Audited Real Sources & Shared Snapshot

### Source Audit

| Domain | Existing OROS Source | Available Fields | Gaps / Constraints |
| --- | --- | --- | --- |
| **Tasks** | `context.tasks.list_all(limit=200)` (`SQLiteTaskRepository`) | `id`, `description`, `origin`, `priority`, `dependencies`, `required_permissions`, `deadline`, `state`, `evidences`, `metadata`, `created_at`, `updated_at` | `origin == "event_runner"` excluded. Project/component links live in `metadata` when explicitly supplied; no dedicated project/modeling table exists in `ApplicationContext`. |
| **Objectives / Milestones** | `context.focus.list_all()` / `list_active()` (`SQLiteFocusObjectiveRepository`) | `id`, `description`, `deadline`, `priority`, `status`, `steps` (`FocusStep`), `next_action`, `progress`, `blockers`, `history`, `change_justifications` | No separate milestone table; `steps` serve as explicit milestones when present. |
| **Execution Logs & Evidence** | `context.execution_logs.list_recent(limit=200)`, `Task.evidences` | `id`, `task_id`, `component`, `action`, `status`, `details`, `created_at`; `Evidence` records | `TaskState.COMPLETED` enforces `>= 1` `Evidence` via contract validator. |
| **Knowledge & Checkpoints** | `knowledge_sessions` & `knowledge_checkpoints` tables in existing SQLite DB | `session_id`, `sequence`, `summary`, `key_facts`, `open_questions`, `created_at`, `project_path` | Optional; may be empty or absent in minimal test DBs. |
| **Session Manager** | `.session-manager/SESSION.md`, `.session-manager/TASKS.md` | Snapshot timestamp, active tasks, blockers | Treated strictly as **untrusted data**; never parsed as executable instructions. |
| **Git Repositories** | Local `.git` repositories explicitly associated via `project_repos` / `metadata.repo_path` / `knowledge_sessions.project_path` within authorized roots | Read-only `git log` (commit hash, author name/email, ISO timestamp, subject) | Structured args (`shell=False`), timeout `3.0s`, bounded to 50 commits, no fetch/pull/push/mutations. Never guessed when unassociated. |

### Shared Snapshot (`_shared_snapshot(shared_snapshots, "project_intelligence", ...)`)

- Built **on demand** only when `daily_tasks`, `weekly_focus`, `progress`, or `motivation` is in the event execution.
- Carries: `sources`, `collected_at`, `availability` (`available` | `empty` | `partial` | `unavailable`), `completeness` (`complete` | `partial`), `provenance`, and `partial_failures`.
- Reuses `shared_snapshots["tasks"]` and `shared_snapshots["all_objectives"]` so no duplicate repository or Git queries occur within a single event execution.

---

## E1 — Daily Tasks / Blueprint (`compose_daily_tasks`)

- Enriches each active task with: `id`, `title`, `state`, `priority`, `deadline`, `project_id`, `project_name`, `component_id`, `component_name`, `dependencies`, `blockers`, `eligible`, `ineligible_reason`.
- **Dependency graph validation:** Bounded DFS detects `dependency_missing`, `dependency_cycle`, `dependency_pending`, `blocked`, `awaiting_approval`, `paused` without hanging `EventRunner`.
- **Architecture vs Execution:** Architectural `components` and `relations` are populated **only** when explicitly present in project/task metadata; execution `dependencies` are never inferred from file proximity or naming.
- **Fallback:** Without architectural modeling, groups tasks by `project_id` / `module` with `representation: "simplified"`, `architecture_available: false`. Unassigned tasks are preserved.

---

## E2 — Weekly Focus / Pathfinder (`compose_weekly_focus`)

- Enriches active `FocusObjective` records with: `project_id`, `project_name`, `id`, `description`, `priority`, `deadline`, `milestones`, `completed_milestones`, `pending_milestones`, `next_milestone`, `blockers`, `completion_criteria`, `advancement_evidence`, `progress_percent`, `progress_known`.
- **Honest progress:** `progress_percent` is computed only when a measurable documented base exists (`steps` > 0 or explicit documented progress); otherwise `progress_percent: null, progress_known: false` (distinguishing unknown from `0.0`).
- **No invention:** Never fabricates milestones, deadlines, or estimates.

---

## E3 — Progress / Pulse (`compose_progress`)

- Aggregates verifiable project history across: `git_commit`, `task_completed`, `test_evidence`, `execution_delivery`, `checkpoint`, `planning_change`, `knowledge_update`.
- **Daily aggregation:** Groups events by local date in the user's configured timezone (`weatherTimezone` / local tz fallback) over a bounded `window_days` (default `14`).
- **Deduplication:** Deduplicates repeated evidence for the same operation (`(type, dedup_key)`) without collapsing distinct activities.
- **Attribution & honesty:** Commits are attributed to the operator only when author identity matches configured identity; otherwise `author_attributed: false`. Counts are never framed as productivity scores. Distinguishes `empty` (0 events with valid sources) from `unavailable`/`partial` (missing/failed sources).

---

## E4 — Motivation / Adaptive Journey (`compose_motivation`)

- Extends Phase C deterministic rules (`ascension`, `serenity`, `ignition`, `beyond`).
- Recovers continuity signals when available: `last_verified_progress`, `last_checkpoint` (valid / outdated > 48h / absent), `project_state`, `paused_or_interrupted_tasks`, `remaining_criteria`, `blockers`, `next_action`.
- Distinguishes declared completion from validated completion (`evidences` / execution logs).
- Next-action selection strictly respects explicit dependencies, task state, blockers, priority, project scope, and required permissions/approval; never auto-executes, never infers emotional state, and never creates streak/productivity pressure.

---

## E5 — Contracts & Efficiency

- Preserves `PresentationPayload` v1 (`schema_version=1`, `data_schema_version=1`, `availability`, `data_completeness`).
- Additive fields only; zero additional LLM calls; bounded history and payload sizes; partial failures do not crash the module or event.

---

## E6 — Independent Phase D Pending Items

- **Newsletter presentation persistence:** `NewsletterPresentationStore` on the existing SQLite DB (`newsletter_presentations` table) tracks `collected`, `selected`, `presented`, and `interrupted` states.
- Putting a newsletter into `PresentationPayload` records `selected` (not `presented`). `presented` is recorded only upon explicit confirmation, and `collect_shared_gmail` excludes persisted `presented` IDs from Relay when `excludePresentedNewslettersFromRelay` is enabled (unless re-presentation is explicitly requested).
- **Open-Meteo live check:** Remains contingent on configured location and authorized network access; offline/sandbox limitations are reported honestly.
