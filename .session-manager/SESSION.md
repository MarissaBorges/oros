# Session Snapshot

- Updated: 2026-12-09 (America/Sao_Paulo); O.R.O.S. `main`.
- Active: Frontend Performance Optimization (Fase 1 + Fase 2) para GPUs integradas (Intel i5-13500T / UHD 770) concluída preservando todas as personalizações, 32 fundos, vidro/glow e Núcleo 3D.
- Changes:
  - CSS (`frontend/css/kinetic.css`, `frontend/css/shell.css`): removido `backdrop-filter` aninhado dentro de `.panel`, `.rt-voice-hud` unificada aos alvos globais de blur, pausados mini-previews fora de foco/seleção + `content-visibility: auto`, removidos `filter: blur(...)` de `.kinetic-orb`, `.optics-preview-orbs`, `.bg-mini-aurora` e `.tc-fx-aurora`, trocado `drop-shadow` animado em `.oba-o` por `opacity`/`scale`, e adicionado pause de `anim-level="off"` no mini-core.
  - Persistência & Shell (`frontend/js/store.js`, `frontend/js/main.js`, `frontend/js/shell.js`): debounce 250ms em `store.save()` + `flushSave()`, isolamento de `coverImage` em `oros_v2_cover_image`, e eliminação de redraw duplo em `applyPreferences()`.
  - Deduplicação (`frontend/js/views/config.js`, `frontend/js/views/dashboard.js`): `renderOpticsPanel` único em *Fundos & Atmosfera*, `textEffects` único em *Acessibilidade & Som*, atalhos leves em *Acervo de Animações*, e Modal Visual do Dashboard sincronizado com `VIEW_ENTRANCE_STYLES`/`CARD_HOVER_MODES`.
  - Motores & Views (`frontend/js/motion.js`, `frontend/js/backgrounds.js`, `frontend/js/immersion-fx.js`, `frontend/js/views/pulse.js`, `frontend/js/views/knowledge.js`): cache de `prefers-reduced-motion` e `getComputedStyle`, throttle rAF em `pointermove` com cache de `getBoundingClientRect()`, collapse de `#cursor-fx-canvas` fora de `comet-sparks`, DPR 1.0 + 32fps + lazy-seed + glow sprites/batching em `backgrounds.js`, layout cache + 36fps em `immersion-fx.js`, `visibilitychange` + 32fps em `pulse.js`, e sleep automático no grafo em `knowledge.js`.
  - Núcleo 3D Fase 2 (`frontend/js/core-engine.js`): migrado de SVG DOM + `feGaussianBlur` para Canvas 2D com sprites offscreen, batching de arestas/partículas, pausa por `IntersectionObserver`/`visibilitychange` e pacing adaptativo (45–60fps).
- Verification:
  - `node --check` passou em todos os 11 arquivos JS modificados (`NODE_CHECK_OK`).
  - `.venv/bin/pytest tests/test_orchestrator_voice_coder.py tests/speech/test_voice_ui_api_f09.py`: `26 passed in 7.64s`.
- Next: Validar visualmente e no DevTools FPS meter em um host com Intel UHD 770 (i5-13500T), ou prosseguir com `OROS-F27` / `SPECTOR-VAL-01`.
- Read first: `PROJECT_CONTEXT.md`, `.session-manager/SESSION.md`, `frontend/js/core-engine.js`, `frontend/css/kinetic.css`.
