# OROS Events Cinematic — Phase G1 Report: Horizon V1.1 & Atmosphere V2.1

**Status:** Phase G1 implemented and verified (`128` Python tests passed, `11` Node tests passed). **Phase G2 has not started** (awaiting user visual approval of Horizon and Atmosphere).

---

## Integrated Renderers & Files

- **Welcome — Horizon V1.1 ([welcome-horizon.js](file:///home/borges/dev/oros/frontend/js/scenes/welcome-horizon.js)):** Preserves `#horizon` Canvas (3 radial glows, 30 horizontal energy waves, 100 ambient particles), typography, negative space, and `--accent-hex`/`--secondary-hex` dynamic colors. Maps `operator_name` (never hardcoded `"Borges"`), `greeting`, `title`, `event_id`, `local_datetime`, and `segments` from real `EventRunner` payloads.
- **Weather — Atmosphere V2.1 ([weather-atmosphere.js](file:///home/borges/dev/oros/frontend/js/scenes/weather-atmosphere.js)):** Preserves `#map` Canvas (Brazil border polygon, lon/lat zoom-in, crosshair & pulsing rings), `#sky` Canvas (8 cloud sprites, sun glow/rays, 240 raindrops), `.veil`, `#pin`, 3 translucent `.cards`, and SVG `#chart`. Maps Open-Meteo `current`, `hourly`, `daily`, `location`, and WMO codes (`sun`, `partly`, `cloud`, `rain`, `clear-night`). Distinguishes `0°C` from `null`, keeps precipitation probability separate from volume, and handles `not_configured`/`unavailable`/`failed` without simulated fallback data.
- **Presentation Shell & Scoped Styles ([event-presentation.js](file:///home/borges/dev/oros/frontend/js/event-presentation.js), [event-presentation.css](file:///home/borges/dev/oros/frontend/css/event-presentation.css)):** Registered `welcome` and `weather` in `EventSceneManager` with `SceneScope` cleanup (`rAF`, timers, `ResizeObserver`, listeners, canvases), `refreshTheme()`, and scoped `.evt-horizon`/`.evt-atmosphere` CSS.

---

## Verification Evidence

- `node --check frontend/js/scenes/welcome-horizon.js && node --check frontend/js/scenes/weather-atmosphere.js && node --check frontend/js/event-presentation.js`: **exit 0**.
- `node tests/frontend/test_event_presentation.mjs`: **11 passed**.
- `DJANGO_SECRET_KEY=phase_g1_verify timeout -k 10s -s INT 180s .venv/bin/python -m pytest tests/events/ tests/integrations/ tests/contracts/test_integrations.py -q --tb=short -o faulthandler_timeout=30`: **128 passed in 12s**.
- `git diff --name-only OROS_DESIGN_SPEC/`: empty (official prototypes untouched).

## Remaining / Manual Browser Validation

- Browser screenshots (`1920x1080`) could not be captured automatically because `playwright` is not installed in `.venv`.
- **Manual validation:** Hard-refresh (`Ctrl+Shift+R`) the OROS UI, click the floating **Eventos** button, and run `welcome` and `weather` individually to visually approve Horizon and Atmosphere before starting Phase G2.
