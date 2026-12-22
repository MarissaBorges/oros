# OROS Events Cinematic — Phase C report

**State:** implementation and focused tests completed; full acceptance is **not** declared. Phase D has not started. No cinematic prototype files, visual shell, default event sequence, or other project front was edited.

## Phase B validation and C1–C6 plan

The Phase B implementation and focused evidence were checked: additive schema-v1 availability/completeness/version fields flow through EventRunner and PresentationPayload; existing EventRunner and Presentation Controller paths are covered. The Phase B baseline had a separate Spector import failure due to missing `curl_cffi`; it remains uninstalled. One earlier Phase B wording suggested newsletters could be collected during presentation; this report supersedes that claim: Gmail is not accessed in Phase C.

Implementation plan was consolidated before edits: C1 sync existing Dashboard operatorName into the backend preference file; C2/C3/C6 share NewsItem normalization, deterministic classification, provenance and dedup; C4/C5 use per-execution task/focus snapshots for deterministic Motivation; preserve event signatures, ordering, auth boundaries and visuals; use isolated fixtures for newsletter routing and never Gmail data.

## Implemented by scope

| Scope | Implementation | Limits |
| --- | --- | --- |
| C1 Welcome | `dashboardConfig.operatorName` is synchronized by the current preferences API. Welcome has event-specific Cheguei/Bom dia/custom title, local greeting/time, two narrative segments and neutral no-name fallback. | No LLM. Profile name is only sent to backend preferences through existing sync. |
| C2 News | Existing RSS cache/limits/freshness remain. RSS `category`, image enclosure and Media RSS metadata are read in-feed only; URLs use existing public URL validation. Shared normalization carries title, summary, source, original URL, publication, image, source type and provenance. Content remains `untrusted`. | Missing image/summary/date remain absent. No image fetching. Search and external RSS not accessed in the fixture run. |
| C3 Technology | Deterministic categories AI, Hardware, Software, Robotics, Cybersecurity, Research and Other. News normalization/curation is shared. Optional license/availability/impact/applicability fields are preserved only when supplied. | Current public sources do not establish all optional facts; no values are invented. No HTML/CSS/JS generated. |
| C4 Motivation | Deterministic rules: recent verified completion today → Ascension; local hour ≥18 or ≥8 active tasks → Serenity; running task → Ignition; active objective with next action → Ignition; otherwise Beyond. Next step uses first eligible active task, else first objective next action. Known unsatisfied `depends_on` excludes a task. | Current runtime does not expose a reliable checkpoint/project-resume snapshot or universal dependency contract; absent fields are not inferred. Ascension needs a completion timestamp. |
| C5 Efficiency | EventRunner keeps `_execute_module(module, activation, execution_id)` compatibility and shares tasks/active-objective snapshots with a per-execution ContextVar across parallel modules. Existing RSS/public-source caches, bounded runner timeout, cancellation and partial state remain. Motivation makes no LLM call. | Snapshot covers existing task/focus repositories only; not a new global cache. |
| C6 Newsletters | Added source/message/sender/label/destination metadata, deterministic rule routing using `newsletterRules`, existing `theNewsSender`/`techDropsSender`, and `excludePresentedNewslettersFromRelay`. Cross-source URL/title dedup retains provenance. The EventRunner no longer calls `collect_news_readonly`; Email returns unavailable with explicit Phase D reason. | Routing/dedup are tested only with fixtures. No Gmail account/config/auth/API request or real messages used. No persistent presented-message registry was added; caller supplies the already-presented ID set. |

## Payload examples (explicit fixtures)

Welcome fixture:

```json
{"title":"Bom dia","greeting":"Bom dia","operator_name":"Ada","local_datetime":"2026-12-21T08:30:00-03:00","segments":[{"id":"welcome_01","text":"Bom dia, Ada."},{"id":"welcome_02","text":"Bom dia, Ada."}]}
```

News fixture with an RSS metadata image:

```json
{"id":"fixture:story","title":"Fixture research story","source":"fixture","source_type":"rss","url":"https://example.org/story","original_url":"https://example.org/story","summary":"Fixture only","category":"Research","published_at":"2026-12-20T12:00:00Z","image_url":"https://example.org/cover.jpg","metadata":{"provenance":[{"type":"rss","source":"fixture","url":"https://example.org/story"}]}}
```

Technology fixture and Motivation fixture:

```json
{"id":"fixture:ai","title":"Fixture neural model update","source":"fixture","source_type":"public","url":"https://example.org/ai","category":"AI","metadata":{"provenance":[{"type":"public","source":"fixture","url":"https://example.org/ai"}]}}
```

```json
{"environment":"ignition","context":{"event_id":"bom_dia","basis":"objective_next_action","objectives":[{"id":"obj-1","progress":0.4,"next_action":"Review the open issue"}],"eligible_task_ids":[]},"segments":[{"id":"motivation_01","text":"Retome com um passo concreto: Review the open issue."}],"next_step":"Review the open issue","task_id":null,"objective_id":"obj-1","method":"deterministic_context_rules"}
```

These examples are explicit fixtures and illustrate shapes only. They do not represent current production records.

Newsletter fixture routed from existing `techDropsSender`:

```json
{
  "id": "m-1",
  "title": "Fixture technology newsletter headline",
  "source": "Tech Letter",
  "source_type": "newsletter",
  "url": "https://example.org/story",
  "original_url": "https://example.org/story",
  "message_id": "m-1",
  "sender": "tech@example.org",
  "destinations": ["technology"]
}
```

The cross-source test fixture uses the same story via RSS, newsletter and web search. Dedup produces one NewsItem with the three entries retained in `metadata.provenance`. This is test data, not production content.

## Field/source matrix

| Field | Available from current sources | Optional or future |
| --- | --- | --- |
| News title/source/URL | RSS, public technology source, authorized existing web search | Newsletter fixture in C; real Gmail in D |
| Summary/date | RSS descriptions/publication date; newsletter header/adjacent paragraph; web snippet | Missing values stay `null` |
| Image URL | RSS enclosure/Media RSS metadata | Other sources only if returned as metadata; never fetched |
| Category | RSS category, deterministic Technology rules | Neutral `Other` when Technology evidence is insufficient |
| Newsletter sender/message ID/labels | `extract_newsletter` contract and fixture route | No real messages in C |
| License/technology availability/impact/OROS applicability | Retained if a source provides it | Not inferred or generated |
| Motivation objectives/tasks/next step | Existing focus/task repositories, task state and `next_action` | Checkpoint, project interruption and general dependency schema unavailable |

## Validation run

- Python focused regressions: `tests/events/test_cinematic_phase_c.py`, `test_event_contracts.py`, `test_event_runner.py`, `test_newsletters.py`, `test_technology_sources.py`, and `test_google_flows.py` excluding `test_connect_csrf_and_denied_callback`.
- Node regressions: operator-name preference sync and existing Presentation Controller.
- `git diff --check` is included in the focused command.
- C6 tests use explicit fixture headlines, URLs, labels, sender IDs and message IDs. RSS image test uses an in-process fixture HTTP response. No live Google/Gmail access or external news fetch is claimed.
- The existing excluded CSRF callback test imports Spector URL configuration and remains blocked because this environment lacks `curl_cffi`; that unrelated dependency was not installed.
- No LLM calls were added. Motivation deterministic unit tests exercise repository fixtures; no token-consuming path is called.
- Impact on LLM token use: **zero additional calls and zero additional tokens**; EventRunner module results continue reporting `tokens_used=0`.

## Acceptance status and remaining work

- **Satisfied in code/tests:** Welcome name/fallback and event distinctions; normalized News fields and optional image; Technology taxonomy; deterministic Motivation environments and eligible next step; snapshot reuse; source/destination contracts; fixture dedup with provenance; configured Relay exclusion predicate; no Gmail access/mutation in Phase C; Phase B field compatibility; default event sequences; no LLM requirement; prototype preservation.
- **Partially satisfied / open:** real-source RSS metadata coverage and external-source failure behavior are limited by deterministic fixtures and existing focused tests. Calendar/project/checkpoint context is not expanded. Presentation Controller and visual prototype aesthetics are not redesigned or visually reviewed.
- **Deferred to Phase D:** authorized shared Gmail collection, cache across module consumers, real newsletter classification/distribution, persisted presented-message tracking, Relay filtering against actual messages, OAuth and request limits.
- **Other known blocker:** `curl_cffi` prevents the excluded Spector CSRF test. No unrelated dependency change.

No Phase D work was started. Physical display validation and prior EVT-03 visual review remain separate.
# Phase D follow-up — 2026-12-21

Phase D has implemented a shared read-only Gmail collector and per-run EventRunner snapshot reuse, with News/Technology/Relay routing. The authorized real Gmail connection and persistent filtering of previously presented message IDs remain unvalidated/pending. Phase C is still open: checkpoint/project-resumption evidence and the visual acceptance remain unresolved. See `OROS_EVENTS_CINEMATIC_PHASE_D.md`.
