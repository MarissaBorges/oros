# OROS Events Cinematic — Phase G0 Report: Presentation Shell & Cinematic Foundation

**Status:** Phase G0 completed and verified (`128` Python tests passed, `9` Node tests passed). **Phase G1 has not started** (awaiting user approval).

---

## Deliverables & Implemented Changes

1. **14-File Prototype Audit ([OROS_EVENTS_CINEMATIC_PHASE_G0_SPEC.md](file:///home/borges/dev/oros/docs/OROS_EVENTS_CINEMATIC_PHASE_G0_SPEC.md)):**
   - Inventoried all 14 HTML references in `OROS_DESIGN_SPEC/` (renderers, CSS tokens `--accent-hex`/`--secondary-hex`, exposed JS APIs, `rAF`/timers, external CDN/demo URLs, and compatibility with Phases B–F).
   - Recorded divergence: `OROS_Music_Harmonic_V11.html` includes `Orbit` in `setMode`; G5 must enforce approved **V1.2 without Orbit**.
   - Confirmed `git diff --name-only OROS_DESIGN_SPEC/` is empty (zero modifications to official prototypes).
2. **Scene Registry & Deterministic Lifecycle ([event-scene-manager.js](file:///home/borges/dev/oros/frontend/js/event-scene-manager.js)):**
   - Registered all 12 `CINEMATIC_MODULE_IDS` preserving existing fallback renderers until G1–G5.
   - Added `SceneScope` (`trackRaf`, `trackTimer`, `trackListener`, `trackObserver`, `trackSubscription`, `trackCanvas`, `cleanup()`) and guaranteed cleanup on scene switch/`exit()`/`destroy()`, plus `refreshTheme` / `updateTheme` propagation.
3. **Presentation Shell, Indicator, Boot & Audiovisual Sync ([event-presentation.js](file:///home/borges/dev/oros/frontend/js/event-presentation.js)):**
   - Added `NarrationSync` distinguishing `collected` -> `available` -> `displayed` -> `narration_started` -> `narration_completed` -> `scene_completed` | `scene_interrupted`, guarding duplicate/delayed TTS events and providing `onNewsletterPresented` without marking presentation on collection alone.
   - Preserved `.evt-scene-indicator` (`right: 6%`, `bottom: 7%`, `4px` height, `19px`/`40px`, `8px` gap, `350ms`), `mountEventIntro` boot/Dissolve+Expansion, and dynamic theme `MutationObserver`.
4. **Individual Module Execution Security ([views.py](file:///home/borges/dev/oros/backend/views.py)):**
   - Hardened `POST /api/events/modules/<module_id>/run` to reject arbitrary `project_repos` overrides from HTTP payloads and unknown module IDs, preserving no-blackout individual execution.

---

## Verification Evidence

- `DJANGO_SECRET_KEY=phase_g0_verify timeout -k 10s -s INT 180s .venv/bin/python -m pytest tests/events/ tests/integrations/ tests/contracts/test_integrations.py -q --tb=short -o faulthandler_timeout=30`: **128 passed in 12s** (includes `tests/events/test_cinematic_phase_g0.py`).
- `node tests/frontend/test_event_presentation.mjs`: **9 passed**.
- `node --check frontend/js/event-presentation.js && node --check frontend/js/event-scene-manager.js && git diff --check`: **exit 0**.

## Remaining / Unverified

- **Browser visual check:** `playwright` is not installed in `.venv` (and live server is not running); visual inspection in Chromium remains pending.
- **Streaming wiring (G5):** `MusicStreamSession` and `CortexProjectionService` incremental updates are ready in backend and have `SceneScope.trackSubscription` hooks in frontend; live WebSocket/SSE adapter wiring belongs to G5.
- **Phases C, D, E, F real-world validations:** Remain open (Google OAuth via Tailscale, live Open-Meteo, physical MPRIS/PipeWire).
