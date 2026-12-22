# OROS Events Cinematic — Phase G2 Report: Editorial & Radar Nexus + Quantum

**Status:** Phase G2 implemented and verified (`130` Python tests passed, `13` Node tests passed). **Phase G3 has not started** (awaiting user visual approval of Editorial and Radar Nexus).

---

## Integrated Renderers & Files

- **News — Editorial ([news-editorial.js](file:///home/borges/dev/oros/frontend/js/scenes/news-editorial.js)):** Preserves `#backdrop` cross-dissolve photo layers (14s zoom), `.veil`, `<header>`, `.hero` (category pill, Georgia serif headline, summary, source/author/date/multiple provenance), `<aside>` (`EM DESTAQUE`), and bottom `<nav>` thumbnails (up to 4 real items, never duplicated). Demo autoplay disabled; safe URL filtering (`http:`/`https:` only) with neutral procedural SVG fallback art when images are absent/fail.
- **Technology — Radar Nexus + Quantum ([technology-radar.js](file:///home/borges/dev/oros/frontend/js/scenes/technology-radar.js)):** Preserves dual-layer `.photos` crossfade (18s zoom), `#ambient` Canvas (65 ambient particles + all 6 prototype effects mapped deterministically by category: `AI`/`Research`→`0`, `Software`→`1`, `Hardware`→`2`, `Robotics`→`3`, `Cybersecurity`→`4`, `Other`→`5`), `.shade`, `<header>` (`NEXUS + QUANTUM`), `.hero`, 2 `.glass` cards (`01 / IMPACTO PRÁTICO`, `02 / RELEVÂNCIA PARA O OROS` with honest `"Não informado pela fonte."` fallback), bottom `<nav>` rail, and `.footer` navigation. Zero Unsplash URLs; demo autoplay disabled.
- **Shell, CSS & Newsletter Confirmation ([event-presentation.js](file:///home/borges/dev/oros/frontend/js/event-presentation.js), [event-presentation.css](file:///home/borges/dev/oros/frontend/css/event-presentation.css), [views.py](file:///home/borges/dev/oros/backend/views.py), [urls.py](file:///home/borges/dev/oros/backend/urls.py)):**
  - Registered `news` and `technology` in `EventSceneManager` with `SceneScope` cleanup and scoped `.evt-editorial`/`.evt-radar` CSS.
  - Added `POST /api/events/newsletters/confirm` validating `execution_id` and that `message_id` was actually selected in that execution before calling idempotent `EventRunner.confirm_newsletter_presented(...)` (zero Gmail mutations).

---

## Verification Evidence

- `node --check frontend/js/scenes/news-editorial.js && node --check frontend/js/scenes/technology-radar.js && node --check frontend/js/event-presentation.js`: **exit 0**.
- `node tests/frontend/test_event_presentation.mjs`: **13 passed**.
- `DJANGO_SECRET_KEY=phase_g2_verify timeout -k 10s -s INT 180s .venv/bin/python -m pytest tests/events/ tests/integrations/ tests/contracts/test_integrations.py -q --tb=short -o faulthandler_timeout=30`: **130 passed**.
- `git diff --check` and `git diff --name-only OROS_DESIGN_SPEC/`: **exit 0** (prototypes untouched).

## Remaining / Manual Browser Validation

- `playwright` is not installed in `.venv` for automatic `1920x1080` captures. Hard-refresh (`Ctrl+Shift+R`) the OROS UI, open **Eventos**, and execute `news` and `technology` individually to visually approve Editorial and Radar Nexus before starting **Phase G3**.
