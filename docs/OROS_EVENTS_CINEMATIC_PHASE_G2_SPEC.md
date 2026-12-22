# OROS Events Cinematic — Phase G2 Specification: Editorial & Radar Nexus + Quantum

Status: **Drafted & Approved for Phase G2 Implementation**  
Scope: G2.1–G2.9 (Visual integration of `OROS_News_Editorial.html` and `OROS_Technology_Radar_V1.html`, deterministic category-to-effect mapping, safe image handling, item-level `NarrationSync`, and persistent newsletter confirmation endpoint).  
Out of scope: Modifying `OROS_DESIGN_SPEC/*`, altering `Cheguei`/`Bom dia` sequences, adding LLM calls, mutating Gmail messages, or starting Phase G3.

---

## G2.1 — News / Editorial (`frontend/js/scenes/news-editorial.js`)

- **Visual fidelity:** Preserves `#backdrop` cross-dissolve photo layers with 14s cinematic zoom, `.veil`, `<header>`, `.hero` (category pill, headline, summary, source/date/provenance), `<aside>` (`EM DESTAQUE`), and bottom `<nav>` thumbnails (up to 4 real items — never duplicated).
- **Payload mapping (`scene.data.items`):** `id` / `message_id`, `title`, `summary` / `description`, `image_url` (validated `http:`/`https:` only), `source`, `category`, `published_at`, `original_url` / `url`, `metadata.provenance` (preserving multiple sources when deduplicated).
- **Fallback graphic:** Uses neutral procedural SVG gradient art only when `image_url` is absent or fails to load — never presents generic photos as news imagery.

---

## G2.2 — Technology / Radar Nexus + Quantum (`frontend/js/scenes/technology-radar.js`)

- **Visual fidelity:** Preserves dual-layer `.photos` crossfade (18s zoom), `#ambient` Canvas with 65 ambient particles and all 6 prototype effects, `.shade`, `<header>` (`NEXUS + QUANTUM`), `.hero`, 2 `.glass` cards (`01 / IMPACTO PRÁTICO`, `02 / RELEVÂNCIA PARA O OROS`), `<nav>` bottom rail (up to 6 real items), and `.footer` counter/navigation.
- **Deterministic category → effect mapping:**
  - `AI` → `0` (neural node constellation)
  - `Software` → `1` (code matrix flow)
  - `Hardware` → `2` (isometric chip/PCB circuit flow)
  - `Robotics` → `3` (articulated segments)
  - `Cybersecurity` → `4` (concentric radar sweep)
  - `Research` → `0` (neural constellation)
  - `Other` / unknown → `5` (radar constellation fallback)
- **Honest metadata:** `practical_impact`, `oros_applicability`, `license`, and `technology_availability` are displayed only when actually present in the payload; otherwise omitted or shown discreetly as `"Não informado pela fonte"`. Zero Unsplash demo URLs.

---

## G2.5 & G2.6 — Item-Level Sync & Newsletter Confirmation

- Demo autoplay timers (`11s` Editorial, `14s` Radar) are **disabled** in production. Item switching is driven by manual click or `NarrationSync` segment events.
- `POST /api/events/newsletters/confirm` (`backend/views.py`, `backend/urls.py`): validates that `execution_id` exists in `EventRunner` and that `message_id` was actually selected in that execution's module payload before calling idempotent `EventRunner.confirm_newsletter_presented(...)` on `NewsletterPresentationStore`. Never mutates Gmail.

---

## G2.7–G2.9 — States, Shell, Cleanup & Security

- Distinguishes `empty` (0 items), `not_configured`, `unauthorized`, `unavailable`, `failed`, and `stale`/`partial` while preserving the cinematic visual shell.
- Uses `SceneScope` for deterministic cleanup of `rAF`, timers, `ResizeObserver`, listeners, and canvases; resets `paused = false` on `mount()`.
- Validates URLs strictly (`http:` / `https:` only), uses `textContent` for all external strings (XSS-safe), and respects `prefers-reduced-motion` and `document.hidden`.
