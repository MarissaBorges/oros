# OROS Events Cinematic — Phase G1 Specification: Horizon V1.1 & Atmosphere V2.1

Status: **Drafted & Approved for Phase G1 Implementation**  
Scope: G1.1–G1.7 (Visual integration of `OROS_Welcome_Horizon.html` and `OROS_Weather_Atmosphere_V21.html` into the G0 Scene Registry & Presentation Shell).  
Out of scope: Modifying `OROS_DESIGN_SPEC/*`, altering `Cheguei`/`Bom dia` sequences, adding LLM calls, or starting Phase G2.

---

## G1.1 — Welcome / Horizon (`frontend/js/scenes/welcome-horizon.js`)

- **Visual fidelity:** Preserves `#horizon` Canvas (3 radial glows, 30 horizontal energy waves, 100 ambient particles), `.signature` (`O.R.O.S. · PERSONAL INTELLIGENCE`), `.welcome-copy` (`.context`, `<h1><span data-salutation></span><strong data-person></strong></h1>`, `<p class="message">`), `.temporal` (`<time>`, date), typography, negative space, and `--accent-hex` / `--secondary-hex` dynamic colors.
- **Payload mapping (`scene.data`):**
  - `operator_name` → `[data-person]` (never hardcoded to `"Borges"`; omitted cleanly when absent/null).
  - `greeting` + `title` + `event_id` → `[data-salutation]`, `[data-context]`, `[data-message]` (differentiating `cheguei`, `bom_dia`, and custom events).
  - `local_datetime` → `[data-clock]` and `[data-date]` (formatted in `pt-BR`; live 1s clock updates via `SceneScope.trackTimer`).
- **Removed demo-only elements:** `#demo`, `#demo-toggle`, and internal `.scene-indicator` (handled globally by Presentation Shell).

---

## G1.2 & G1.3 — Weather / Atmosphere (`frontend/js/scenes/weather-atmosphere.js`)

- **Visual fidelity:** Preserves `#map` Canvas (exact Brazil border polygon, lon/lat zoom-in animation, grid, crosshair & pulsing rings), `#sky` Canvas (8 offscreen cloud sprites, sun glow + 14 rays, 240 raindrops + 22 droplets), `.veil`, `#pin`, `.weather`, 3 translucent `.cards`, and `.forecast` SVG `#chart` (temperature polyline, rain-probability bars, WMO SVG icons).
- **Payload mapping (`scene.data` + `scene.availability`):**
  - `location` / `city` / `country` / `latitude` / `longitude` / `timezone` → `#city`, `#region`, `#pinCity`, and `#map` target coordinates (falls back gracefully without inventing coordinates when absent).
  - `current`: `temperature_2m` (never `0°C` fallback when missing — displays `—`), `apparent_temperature`, `relative_humidity_2m`, `weather_code` (deterministic WMO mapping to `sun` | `partly` | `cloud` | `rain` | `clear-night` + Portuguese label).
  - `daily`: `temperature_2m_min[0]`, `temperature_2m_max[0]`, `precipitation_probability_max[0]`, `sunrise[0]`, `sunset[0]` (only when provided).
  - `hourly`: up to 9 slices (`time`, `temperature_2m`, `precipitation_probability`, `weather_code`) for SVG `#chart` (probability kept strictly separate from rain volume).
- **Unavailable / partial / stale states:** When `availability` is `not_configured`, `unavailable`, or `failed` (or `data.available === false`), preserves Atmosphere visual shell (`#map`, `#sky`, `.veil`), displays an honest discrete status/reason, and omits unavailable cards/chart without fabricating data.

---

## G1.4–G1.7 — Shell, Lifecycle, Audio Sync & Performance

- Both adapters register in `EventSceneManager` (`welcome`, `weather`) and use `SceneScope` (`trackRaf`, `trackTimer`, `trackObserver`, `trackListener`, `trackCanvas`) for complete cleanup on `exit()`/`destroy()`.
- `refreshTheme()` updates Canvas colors immediately from `--accent-hex`, `--secondary-hex`, and theme background without rebuilding the presentation.
- `pause()` / `resume()` halt and restart `rAF` loops cleanly; `prefers-reduced-motion` and `document.hidden` are respected; `devicePixelRatio` is capped (`1.5` Horizon, `2.0` Atmosphere).
- All CSS is scoped under `.evt-horizon` and `.evt-atmosphere` inside `frontend/css/event-presentation.css` so Dashboard and other scenes remain uncontaminated.
