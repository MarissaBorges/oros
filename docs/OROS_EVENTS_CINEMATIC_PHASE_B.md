# OROS Events Cinematic — Phase B

Status: backend contract consolidation implemented; provider coverage and visual approval remain open. Phase C has not started.

## Scope and compatibility

This phase adds an additive, versioned module-result contract to the existing `PresentationPayload`/`PresentationController` flow. The envelope remains schema v1; each module result and scene carries `data_schema_version: 1`. Existing `Cheguei`, `Bom dia`, EventRunner ordering, payload fields, and the Presentation Controller remain compatible. Boot & Ignition belongs to the Presentation Shell and is not a content/data-collection module.

No provider, database, scheduler, LLM call, visual integration, prototype edit, or event-sequence change was introduced. Values described as future below are not implemented.

## Shared contract v1

Every module result/scene may carry:

| Field | Type | Meaning |
| --- | --- | --- |
| `availability` | enum or `null` | `available`, `empty`, `not_configured`, `unauthorized`, `unavailable`, `failed`, `stale`, `rate_limited` |
| `data_completeness` | `complete` or `partial` | Whether the returned snapshot has known collection gaps |
| `data_schema_version` | integer, currently `1` | Version of that module's data shape |

Existing `status`, `data`, `errors`, `started_at`, and `finished_at` stay in place. `availability` is additive and optional for old serialized payloads; the frontend falls back to the existing module status when it is absent. `stale` and `rate_limited` describe usable cached/limited data when present; `data_completeness=partial` is orthogonal. `failed` means collection did not produce a usable snapshot. Empty is a successful result with no records. `not_configured` means no source/account was selected. `unauthorized` means a configured source cannot be used due to authorization. `unavailable` means the source is not currently reachable or ready.

Example (illustrative contract shape, not production fixture/data):

```json
{
  "schema_version": 1,
  "modules": [{
    "module": "weather",
    "status": "completed",
    "availability": "stale",
    "data_completeness": "partial",
    "data_schema_version": 1,
    "data": {"provider": "open-meteo", "current": {}, "hourly": [], "daily": []},
    "errors": ["forecast section unavailable"]
  }],
  "scenes": [{"module": "weather", "availability": "stale", "data_completeness": "partial", "data_schema_version": 1, "data": {"provider": "open-meteo", "current": {}, "hourly": [], "daily": []}}]
}
```

## Module/source matrix

| Module | Existing backend source and currently available fields | Required/optional contract and source of truth | Gaps / update / unavailable behavior | Prototype public JS API |
| --- | --- | --- | --- | --- |
| Welcome — Horizon | EventRunner; `title`, narration; operator name exists in dashboard preferences but is not currently passed | Required: title/message string. Optional: name, greeting/context, date/time, signature; profile/preferences and runtime clock are authoritative | Name/context fields need payload wiring. Snapshot at presentation start; unavailable preference falls back to generic existing title, not fabricated profile data | `setWelcome`, `setScenes`, `refreshTheme`, `replay`, `setPaused` |
| Weather — Atmosphere | `WeatherSource` / Open-Meteo; preference coordinates, current/hourly/daily forecast, condition, provider/state/cache timestamp | Required: location and current condition when available. Optional: humidity, rain probability, hourly series/icons; weather provider snapshot is authoritative | Forecast provider exists. Snapshot/cache; stale/rate-limited states retained; provider failure/unconfigured location distinct; partial sections flagged | `setWeather`, `setScenes`, `replay` |
| News — Editorial | EventRunner `NewsItem` from configured public RSS (`newsPublicSource`, BBC default); optional authorized Google newsletter collection | Required: item id/title/source/url. Optional: summary/image/date/trust; feed item is authoritative | No guaranteed image or summary; avoid invented values. Snapshot. Empty feeds => empty; errors => failed/partial; optional newsletters may be absent | `setNews`, `setScenes`, `showNews`, `setPlaying` |
| Technology — Radar | `TechnologySources`: configured Hacker News/GitHub Releases; OpenAI RSS default; optional authorized web search | Required: id/title/source/url. Optional: category, summary, date, relevance; source item is authoritative | Category/relevance/image enrichments may need deterministic mapping/wiring. Snapshot. Search/feed failures are reported, mixed results partial | `setStories`, `setActive`, `setScenes`, `setPlaying`, `replay`, `refreshTheme` |
| Email — Relay | `GoogleWorkspace.collect_readonly` via GmailAdapter; `messages` with id/thread_id/subject/from/snippet/trust | Required: stable message/thread id, subject, sender. Optional: snippet, trust/relevance, actions; Gmail provider is authoritative | Account preference/env must exist and auth be ready. Snapshot, no mutation/read-state changes. Empty inbox, not configured, unauthorized, unavailable, partial/errors distinguished. Actions need later authorized implementation | `setCommunications`, `setScenes`, `refreshTheme`, `replay`, `select` |
| Calendar — Chronos | `GoogleWorkspace` / CalendarSync cached/delta records; events include start/end/summary and calendar timezone metadata | Required: event id/start/end/title. Optional: location/status/timezone/conflict/free windows; calendar provider is authoritative | Free windows/conflict derivation and all-day normalization need explicit contract work. Snapshot with cached/stale state. No invented events/free time | `setScenes`, `setEvents`, `setState`, `replay`, `finish`, `refreshTheme` |
| Daily Tasks — Blueprint | `context.tasks.list_all`; excludes EventRunner-owned records and filters active states. id/title/state/priority/deadline | Required: task id/title/state. Optional: priority/deadline/project/dependencies; task repository is authoritative | Project/dependency associations not in current result. Snapshot. Empty is explicit; repository error is failed; do not synthesize architecture | `setProjects`, `setScenes`, `refreshTheme`, `replay`, `selectProject`, `selectTask`, `advance`, `finish`, `setPlaying`, `setAutomatic` |
| Weekly Focus — Pathfinder | `context.focus.list_active`; objectives id/description/progress/next_action/deadline | Required: objective id/description. Optional: progress/next action/deadline/obstacles/alternate paths; focus repository is authoritative | Obstacles and paths need real source fields. Snapshot. Empty objectives => empty; repository failure => failed | `setGoals`, `setScenes`, `focus`, `replay`, `finish`, `setPlaying`, `setAutomatic`, `setBlueprintTransition`, `refreshTheme` |
| Progress — Pulse | `context.focus.list_all` plus task completed/total counts | Required: project/objective id and actual activity counts. Optional: dated activity, commit/task provenance, completion state; task/focus repositories authoritative | No per-project commit/history timeline in current EventRunner fields. Snapshot. Never pad graph with fake activity; distinguish commit from task counts; unavailable history is partial/unavailable | `setProjects`, `setScenes`, `refreshTheme`, `replay`, `focus`, `setPlaying`, `celebrate`, `finish` |
| Motivation — Adaptive Journey | Existing deterministic EventRunner message/template; no additional LLM | Required: message string. Optional: goals/progress/next action and TTS segments; focus/task data and existing voice runtime authoritative | Current context is limited; richer grounding/segment sync needs wiring. Snapshot plus existing TTS events if available. Missing context retains deterministic message; no clinical inference | `setContext`, `setEnvironment`, `setScenes`, `refreshTheme`, `replay`, `finish`, `setPlaying`, `setVoiceLevel`, `setNarrative`, `onTTSSegment`, `onTTSEnd`, `setAmbient`, `destroy` |
| Music — Harmonic Universe V1.2 (no Orbit) | No EventRunner music module. Prototype supports local WebAudio/playback/external spectrum hooks; no verified OROS MPRIS/PipeWire bridge in this contract audit | Required only when active: real playback state/source; optional track metadata and real six-band spectrum. Audio runtime/provider must be authoritative | Provider integration future. Do not simulate production frequencies. Prototype `setMode` exposes Orbit in the lab: integration must filter/reject it; prototype unchanged. Snapshot metadata + streaming audio samples/events | `setScenes`, `refreshTheme`, `setTrack`, `setPlayback`, `setSpectrum`, `setExternalControls`, `setMotivationTransition`, `setMode`, `replay`, `finish` |
| Cortex — Living Mind | No EventRunner snapshot. Existing sources: frontend automation registry; CLI job/status in `backend/coder.py`; project scan/cache/git/task progress in `backend/orchestrator`; research runtime/knowledge research; service/system telemetry, foundation health and Sentinel; BackgroundRuntime/TaskSupervisor and local task repository | Required only for represented items: stable id/type/status/source. Optional: project/research/service/operation summary, timestamps, progress, health; each existing subsystem is authoritative for its own domain | No unified normalized snapshot; cross-source contract and privacy filtering future. Snapshot of available subsystem state with event streaming only if existing event source supports it. Missing subsystems marked unavailable; no fabricated operations | `setSnapshot`, `pushEvent`, `setMode`, `focus`, `setScenes`, `refreshTheme`, `replay`, `finish` |

`setScenes` receives the shared presentation scene sequence; module-specific methods receive the corresponding `data` object. These APIs are the approved prototype interfaces; no visual code was changed in this phase.

## Backend / prototype compatibility

| Status | Modules | Notes |
| --- | --- | --- |
| Directly backed enough for current snapshots | Weather, News, Technology, Email, Calendar, Daily Tasks, Weekly Focus, Progress, Motivation | Current fields support partial functional data; this does not mean complete cinematic content is implemented |
| Shell-provided | Welcome | Existing title/narration; personalized fields need wiring |
| No verified provider-backed module | Music, Cortex | Prototype contracts inventoried; production sources/snapshot remain future work |
| Shell, not collection | Boot & Ignition | Existing presentation-shell animation, not a thirteenth module |

Refresh strategy is snapshot for all current EventRunner data. Existing provider refresh/caches remain responsible for collection. Streaming is only justified for future live audio (Music), Cortex events, and existing TTS segment callbacks; no new stream manager was added.

## Validation and limits

Contract serialization, backward-compatible defaults, payload propagation, EventRunner mapping, Google account/authorization distinction, and frontend fallback are covered by focused tests. Phase B does not validate visuals, monitor behavior, module rendering, future provider integration, or the physical presentation environment. The baseline integration run had one unrelated collection blocker: `curl_cffi` is missing, which prevents Spector URL import in `test_connect_csrf_and_denied_callback`; it is not changed or worked around here.

## Remaining work (not Phase C)

- Wire optional profile fields and complete source-specific shapes only when supported by existing services.
- Define explicit normalized shapes for all-day/timezone/free-window calendar data, task/project dependencies, dated progress provenance, and Cortex snapshots.
- Implement or locate existing authorized Music/MPRIS/PipeWire integration before claiming music data availability.
- Keep visual/provider work and EVT-03 validations separate; visual review remains user-owned.

## Phase C C6 correction — newsletter lifecycle

Phase C adds metadata fields and fixture-only normalization/routing for future RSS, newsletter, web search and official-source content. The earlier optional-newsletter wording in the module matrix describes the legacy read-only capability, not Phase C runtime behavior: EventRunner does not call `collect_news_readonly` or `collect_readonly` for Email while C is active. No real Gmail messages are accessed. Relay returns unavailable with an explicit Phase D reason. `theNewsSender` and `techDropsSender` remain the sender preference inputs for prepared routing rules. Live shared Gmail collection, cache and Relay filtering are deferred to Phase D.
# Phase D update — newsletter/provider integrations

Phase C added fixture-only newsletter routing. Phase D now connects that contract to one bounded read-only Gmail collector shared by the EventRunner's News, Technology and Relay paths. This does not mark Gmail operational: Google Cloud setup and user consent remain pending. See `OROS_EVENTS_CINEMATIC_PHASE_D.md` for limits and outstanding acceptance.
