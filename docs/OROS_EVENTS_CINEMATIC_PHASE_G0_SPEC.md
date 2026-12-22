# OROS Events Cinematic — Phase G0 Specification: Presentation Shell & Cinematic Foundation

Status: **Drafted & Approved for Phase G0 Implementation**  
Scope: G0.1–G0.9 (14-file prototype audit, Scene Registry & cleanup lifecycle, Presentation Shell, Global Scene Indicator, dynamic theme propagation, boot/transition preservation, audiovisual sync contract, secure individual module execution, and real-time subscription hooks).  
Out of scope: Visual integration of the 12 prototypes (Phases G1–G5), modifying `OROS_DESIGN_SPEC/*`, or altering `Cheguei`/`Bom dia` sequences.

---

## G0.1 — Audit of the 14 `OROS_DESIGN_SPEC/` Reference Files

| Module / Role | File | Render / Loops | Exposed JS API | Expected vs Available Fields (Phases B–F) | Adaptation Needed (G1–G5) |
| --- | --- | --- | --- | --- | --- |
| **Boot Core** | `carregamento_nucleo_oros.html` | Canvas + SVG, `rAF`, timers | `setMode`, `setProgress`, `setPhaseLabel`, `replay`, `destroy` | Already adapted in `event-intro.js` + `event-motion-reference.js` | Preserve; remove standalone CDN refs (already local). |
| **Horizontal Loaders** | `motion_brandbook_load.html` | Canvas + SVG, `rAF`, timers | `setLoaders`, `setType`, `setPaused`, `destroy` | Already adapted (`stream`, `lattice`, `flux`, `harmonic`) | Preserve; pending human visual sign-off. |
| **G1: Welcome** | `OROS_Welcome_Horizon.html` | Canvas, `rAF`, `setInterval` | `window.OROSHorizon` (`setWelcome`, `setScenes`, `refreshTheme`, `replay`, `setPaused`) | `title`, `greeting`, `operator_name`, `local_datetime`, `segments` | Scope styles; hook `setInterval` & `rAF` into lifecycle cleanup. |
| **G1: Weather** | `OROS_Weather_Atmosphere_V21.html` | Canvas + SVG, `rAF`, `setTimeout` | `window.OROSAtmosphere` (`setWeather`, `setScenes`, `replay`) | `location`, `current`, `hourly`, `daily`, `units`, `timezone` | Scope styles; clear `setTimeout` & `rAF` on `exit`/`destroy`. |
| **G2: News** | `OROS_News_Editorial.html` | SVG, `rAF`, `setTimeout` | `window.OROSEditorial` (`setNews`, `setScenes`, `setPlaying`, `showNews`) | `items` (`title`, `source`, `url`, `summary`, `image_url`, `published_at`) | Handle null `image_url`/`summary`; replace demo timer with TTS sync. |
| **G2: Technology** | `OROS_Technology_Radar_V1.html` | Canvas, `rAF` | `window.OROSTechnologyRadar` (`setStories`, `setActive`, `setScenes`, `setPlaying`, `replay`, `refreshTheme`) | `items` (`category`, `title`, `source`, `url`, `summary`, `kind`) | Strip demo `images.unsplash.com` URLs; bind `refreshTheme`. |
| **G3: Email** | `OROS_Email_Relay_V3.html` | Canvas + SVG, `rAF` | `window.OROSRelay` (`setCommunications`, `setScenes`, `select`, `advance`, `finish`, `replay`, `refreshTheme`) | `messages` (`id`, `subject`, `from`, `date`, `snippet`, `priority`, `trust`) | Confirm presented newsletters only on explicit item presentation. |
| **G3: Calendar** | `OROS_Calendar_Chronos_V11.html` | Canvas, `rAF` | `window.OROSChronos` (`setEvents`, `setState`, `focus`, `finish`, `setScenes`, `replay`, `refreshTheme`) | `events`, `free_windows`, `conflicts`, `timezone` | Preserve all-day/timezone normalization; handle `not_authorized`/`empty`. |
| **G4: Daily Tasks** | `OROS_Daily_Tasks_Blueprint_V3.html` | Canvas, `rAF` | `setProjects`, `selectProject`, `selectTask`, `selectNode`, `advance`, `setAutomatic`, `setPlaying`, `finish`, `setScenes`, `replay`, `refreshTheme` | Phase E `tasks`, `representation`, `components`, `relations`, `groups`, `dependency_cycles` | Map `"simplified"` grouping when `architecture_available: false`. |
| **G4: Weekly Focus** | `OROS_Weekly_Focus_Pathfinder_V11.html` | Canvas, `rAF` | `window.OROSPathfinder` (`setGoals`, `focus`, `advance`, `setPhase`, `setBlueprintTransition`, `setAutomatic`, `setPlaying`, `finish`, `setScenes`, `replay`, `refreshTheme`) | Phase E `objectives`, `milestones`, `next_milestone`, `progress_percent`, `progress_known` | Render unknown progress without inventing percentages. |
| **G4: Progress** | `OROS_Progress_Pulse_V11.html` | Canvas, `rAF` | `window.OROSPulse` (`setProjects`, `setDate`, `setHours`, `setMode`, `focus`, `celebrate`, `finish`, `setPlaying`, `setScenes`, `replay`, `refreshTheme`) | Phase E `daily`, `counts_by_type`, `activities_count`, `tasks` | Distinguish `empty` vs `unavailable`; no productivity framing. |
| **G4: Motivation** | `OROS_Motivation_Adaptive_V1.html` | Canvas, `rAF` | `setContext`, `setEnvironment`, `setNarrative`, `onTTSSegment`, `onTTSEnd`, `setAmbient`, `select`, `finish`, `destroy`, `setPlaying`, `setScenes`, `replay`, `refreshTheme` | Phase E `environment`, `context`, `segments`, `next_step` | Wire `NarrationSync` TTS events to `onTTSSegment`/`onTTSEnd`. |
| **G5: Music** | `OROS_Music_Harmonic_V11.html` | Canvas, `rAF` | `window.OROSMusic` (`setTrack`, `setPlayback`, `setSpectrum`, `setMeta`, `setExternalControls`, `setMotivationTransition`, `setMode`, `finish`, `setScenes`, `replay`, `refreshTheme`) | Phase F `MprisMediaBridge` + 6-band `compute_spectrum_frame` | **Divergence:** V1.1 includes `Orbit` in `setMode`; final G5 integration must enforce **V1.2 without Orbit**. |
| **G5: Cortex** | `OROS_Cortex_Living_Mind_V11.html` | Canvas, `rAF` | `window.OROSCortex` (`setSnapshot`, `pushEvent`, `setMode`, `focus`, `finish`, `setScenes`, `replay`, `refreshTheme`) | Phase F `CortexProjectionService` (`regions`, `components`, `operations`, `revision`) | Connect incremental `revision`/`resync_required` subscription. |

---

## G0.2 — Scene Registry & Lifecycle (`frontend/js/event-scene-manager.js`)

- All 12 canonical module IDs (`MODULE_IDS`) are registered in `EventSceneManager` using existing fallback renderers until G1–G5 replace each slot with its prototype adapter.
- Consistent lifecycle contract per scene adapter:
  - `mount(container, context)` (initialization + payload)
  - `update(scene, context)` (incremental update)
  - `enter(transition)`
  - `pause()` / `resume()`
  - `exit(transition)`
  - `updateTheme(theme)` / `refreshTheme(theme)`
  - `destroy()`
- Deterministic cleanup via `SceneScope` passed in `context.scope`: `trackRaf`, `trackTimer`, `trackListener`, `trackObserver`, `trackSubscription`, `trackCanvas` — automatically cancelled/disconnected/cleared on `exit()` or `destroy()`, releasing invisible renderers and DOM references.

---

## G0.3–G0.6 — Presentation Shell, Global Scene Indicator, Theme & Boot

- **Global Scene Indicator:** `.evt-scene-indicator` remains positioned at `right: 6%; bottom: 7%` with `4px` height, `19px` inactive / `40px` active segment width, `8px` gap, `350ms` transition, `40%` accent opacity for done, `--accent-hex` for active, discrete neutral for future, and zero panel/frame. Single-module runs preserve 1-scene semantics; boot is never counted as a content scene.
- **Theme:** `EventSceneManager.updateTheme(theme)` propagates `--accent-hex`, `--secondary-hex`, and computed tokens to the active scene without rebuilding the presentation.
- **Boot & Transitions:** `mountEventIntro` (`carregamento_nucleo_oros.html`, `motion_brandbook_load.html`, Luminous Orb, Dissolve + Expansion) is preserved untouched for full events and skipped on individual module runs.

---

## G0.7–G0.9 — Audiovisual Sync, Secure Individual Runs & Real-time Subscriptions

- **`NarrationSync` (`frontend/js/event-presentation.js`):** Tracks `narration_started`, `segment_started`, `segment_ended`, `paused`, `resumed`, `interrupted`, `synthesis_failed`, `ended`. Distinguishes `collected` -> `available` -> `displayed` -> `narration_started` -> `narration_completed` -> `scene_completed` | `scene_interrupted`. Never marks a scene/newsletter presented merely on collection or fixed demo timers.
- **Security on `POST /api/events/modules/<module_id>/run` (`backend/views.py`):** Requires local loopback (`127.0.0.1` / `::1`) or authenticated session via existing `RemoteAccessMiddleware` boundary, validates `module_id` against `EventRunner.MODULES`, and rejects untrusted `project_repos` overrides from HTTP request bodies so arbitrary paths cannot be queried.
- **Real-time Subscriptions (Music & Cortex):** `EventSceneManager` / `PresentationController` provides `subscribeRealtime` / `unsubscribe` hooks via `SceneScope.trackSubscription`, ensuring subscriptions close on scene exit or modal close and never start PipeWire capture without an active consumer.
