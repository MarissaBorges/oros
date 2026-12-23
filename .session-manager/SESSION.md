# Session Snapshot

> Budget: <= 100 lines / 6 KB. Overwrite as a concise handoff baton pass — no full logs, code dumps, or project encyclopedia.

- Updated: 2026-12-22T11:19:00-03:00
- Project: oros
- Branch: main
- Working tree: uncommitted changes across SPECTOR S1–S9 and parallel fronts preserved
- Navigation: `rg` + targeted reads (`codegraph` CLI absent in `PATH`; `.codegraph/codegraph.db` untouched)

## Active tasks
- **OROS-20261221-003 (SPECTOR Fase 2):** **S9 homologada ao vivo + Guard de site próprio (SEO/QuickScan) + 4 buscas `--live` validadas!** BigQuery `oros-data` (**40.890** CNPJs Catalão–GO, `2026-06-01`) + Google Places (`943/950` disponíveis após +4 chamadas `--live`) + Browser Use `0.13.11` + `curl_cffi==0.17.1` + Pain/Opportunity/Zero-Cost (**0 tokens LLM**).
- **OROS-20261221-004 (SPECTOR Fase 3 — S8 SPA):** Validada visualmente em Chromium + 5 abas (`Descoberta`, `Oportunidades`, `Dossiê Comercial`, `Eventos`, `Configuração`) + `Via O.R.O.S.`. `test_spector_ui_s8.mjs`: `OK`.
- **Paralelas preservadas:** `OROS-20261221-001` (Google Workspace), `OROS-20261221-005` / `006` / `007` (OROS-EVT Phase B/C/D), `OROS-20261220-001` / `OROS-20261218-001..005`, `OROS-VAL-01` / `OROS-OBS-01` / `VOICE-VAL-01` / `OROS-F27`.

## Latest — Guard de site próprio, status real de provider & validação `--live`
- **Sem site próprio = sem SEO/QuickScan (`opportunity_intelligence.py`):** oportunidades de QuickScan (`https`, `seo_performance`, `web_development`, `responsiveness`, `lead_capture`) agora exigem `quick_is_own_site` (status `ok`, `digital.website` preenchido, classificação `official_website` e `final_url` institucional própria), citando a URL auditada nos fatos.
- **Redirecionamento para terceiros e `unknown_url` (`research_controller.py`):** se `final_url` do QuickScan redireciona para terceiro, registra em `third_party_presence`/`social_profiles`, rebaixa `website` para `NOT_FOUND`, zera `quick_rep` e grava `redirected_to_third_party:<cat>`. Sem `verified_site`, `website_classification` nunca sai como `official_website` (cai para `unknown_url`).
- **Diretórios e status real de discovery (`normalization.py`, `providers/google_places/provider.py`, `business/discovery.py`):** `tavily.com`, `zoominfo.com`, `crunchbase.com`, `rocketreach.co`, `apollo.io`, `opencorporates.com`, `glassdoor.com(.br)`, `indeed.com` adicionados a `_DIRECTORY_DOMAINS`; `GooglePlacesDiscoveryProvider` expõe `last_status`/`last_error` (`ok`/`fallback`/`unavailable`/`cancelled`) e o orquestrador emite `provider.unavailable`.
- **Validação `--live` (4 buscas em Catalão–GO, 12 dossiês):** **0 violações de invariantes**, `+4` chamadas Google Places (`943/950` disponíveis), `0` bytes BigQuery, `0` tokens LLM, `zero_cost` ativo, circuito fechado. Apenas `Narjara Closet` (site próprio, SEO 55) gerou oportunidades citando a URL.
- **Eventos/Via O.R.O.S.:** `backend/spector/autonomous.py`, `event_runner.py` (`spector_prospecting`), endpoints `/api/spector/{bi/dossiers,bi/sessions,delegate,outreach/pending*,events*}` e UI S8 preservados.

## Verification
- Suíte consolidada (`task-1536`, 19 arquivos `tests/spector/` + `tests/spector/google_places` + `tests/events/test_event_{contracts,triggers}.py`): **150/150 passed** (`100%`, `1m0s`); `test_autonomous_event_crud_and_runner_skips_presentation_window` também passou 6/6 em execução isolada (`task-1516`).
- `node tests/frontend/test_spector_ui_s8.mjs`: **OK**; `git diff --check`: exit `0`.
- **Falhas pré-existentes/fora do escopo (não alteradas):** `test_foundation.py::test_spector_disabled_by_default` (`spector.enabled: true` no `default.yaml`), `test_event_runner.py::test_real_manual_and_text_activations_produce_ordered_eventbus_payloads` (`pending`, sandbox sem rede), `test_operational_api.py` (3), drift de contagem de migrations (`f02`–`f20`), `test_spector_free_providers.py` (`LiteLLMAdapter.unload`).

## Remaining items
1. Reiniciar `oros-server.service` no host e fazer hard-refresh no navegador para carregar código/config atualizados.
2. Decidir se `digiadv.com.br/...?utm_source=googleempresas` (página hospedada por fornecedor) deve ser rebaixada a terceiro ou mantida como site próprio.
3. Configurar `spector.pricing` (`hourly_cost_brl`, `target_margin_rate`, `proportional_tax_rate`) para sair de `pending_configuration`.

## Read first next session
- `.session-manager/TASKS.md`
- `backend/spector/business/normalization.py`
- `tests/spector/test_s9_post_homologation_quality.py`

### Parallel OROS Events Cinematic Phase B — 2026-12-21

Task `OROS-20261221-005` adds a backward-compatible v1 module-data contract to the existing EventRunner/PresentationPayload path. It inventories the 12 approved content modules and their prototype APIs in `docs/OROS_EVENTS_CINEMATIC_PHASE_B.md`, classifies Boot & Ignition as Presentation Shell, and corrects Phase A provider claims with a Cortex/source audit. Event order, prototypes, providers and visual integration are untouched; Phase C has not started. Focused validation passed: 37 Python tests and the Node Presentation Controller test; one unrelated CSRF callback test was excluded due to missing `curl_cffi`. Music/Cortex provider gaps remain explicit. The baseline has an unrelated Spector URL import blocker (`curl_cffi` missing); no install or workaround was made. Preserve the Spector primary session and other parallel changes above this append.

### OROS Events Cinematic Phase C — 2026-12-21

Task `OROS-20261221-006` implements C1–C6 from `docs/OROS_EVENTS_CINEMATIC_PHASE_C_SPEC.md`. Changes cover Welcome/operatorName sync, shared News normalization/provenance/dedup and RSS metadata, Technology taxonomy, deterministic Motivation with per-execution snapshot reuse, and fixture-only newsletter routing/exclusion. EventRunner performs no Gmail access for Relay/News/Technology in C; real collection remains Phase D. Default event sequences and approved prototype files were preserved. Focused validation: 45 Python passed/1 excluded and 2 Node passed; diff check passed. The excluded Spector CSRF test still lacks `curl_cffi`. Motivation cannot use checkpoint/project-resumption evidence absent from current providers; visual approval remains open. Phase D was not started. Keep the Spector primary task and all other parallel changes intact.


### OROS Events Cinematic Phase D — 2026-12-21

Task `OROS-20261221-007` implements the initial D1–D5 tranche. Weather adds configured city/country, coordinate precedence, timezone/units and Open-Meteo geocoding cache. Google OAuth requests selected least-privilege scopes using existing PKCE/state and encrypted CredentialManager storage. A shared read-only Gmail collector is memoized by the existing EventRunner execution snapshots and feeds configured News/Technology destinations plus bounded Relay messages. Calendar records now have normalized intervals/free-time/conflicts; P3 gateway writes require approval, event IDs, and recurring master protection. Reports: `docs/OROS_EVENTS_CINEMATIC_PHASE_D_SPEC.md` and `docs/OROS_EVENTS_CINEMATIC_PHASE_D.md`. Real providers and human consent are not exercised; persistent previously-presented newsletter IDs remain absent. Focused test command excludes `test_connect_csrf_and_denied_callback` because importing Spector still fails on missing `curl_cffi`. Phase D and Phase C remain open. Preserve Spector's preceding SESSION content.


### OROS Events Cinematic Phase D — verification update

Final focused suite: **74 passed, 1 deselected** (`test_connect_csrf_and_denied_callback`); Node Presentation test **1 passed**; Python compile, JS syntax and `git diff --check` passed. The excluded view test imports Spector and needs `curl_cffi`, which is recorded in `pyproject.toml`/`uv.lock` but missing from the active interpreter. No real provider calls/consent or Calendar writes ran (external requests 0; additional LLM calls 0). Phase D remains in progress pending real Weather/Google acceptance and authorization; Phase C remains open for checkpoint evidence and visual acceptance.


### Config → Contas Google OAuth fields — 2026-12-21

Added Client ID and password-style Client Secret inputs labeled with their `OROS_GOOGLE_*` variable names. Existing Google account field represents `OROS_GOOGLE_ACCOUNT`/`googleAccount`. Non-empty ID/secret values are encrypted through the existing CredentialManager; values are never returned by `/api/accounts`, empty fields preserve saved values, and secure-store values override environment fallback. Focused account/OAuth tests: 31 passed, 1 deselected; syntax/compile/diff checks passed. Playwright account smoke was attempted but Chromium could not launch because sandboxed crashpad `setsockopt` was denied; no visual browser verification.


### Config Google Workspace styles follow-up — 2026-12-21

Cause: `mountGoogleConfig` rendered native inputs, fieldset and buttons without OROS `.field`/`.btn` classes or component layout rules. Added existing design-system classes plus scoped responsive layout in `frontend/css/modules.css`. JS syntax and diff checks passed. Visual browser inspection is still blocked by Chromium sandbox/crashpad launch permissions.


### Config Contas styling/save feedback follow-up — 2026-12-21

Applied OROS component classes and responsive card/grid styling to both the Google Workspace and integration/provider settings areas. Save now visibly announces progress, success, or API error and disables the button while in flight. Focused account/Phase D tests: 11 passed; JavaScript syntax and diff checks passed. Browser host is unavailable in this session, so visual inspection was not possible.


### Config credential-save validation follow-up — 2026-12-21

Addressed `invalid_integration_settings`: Config now sends only changed values, reducing unrelated stale-field rejection. Backend returns an allowlisted invalid field identifier without echoing submitted values; UI maps it to the field label. Account/Phase D tests: 11 passed; JS syntax, Python compile and diff checks pass.

### OROS D-HOTFIX-01 — Google Workspace unblock — 2026-12-22

Fixed `google_flows.service()` unpacking `google_oauth_client_settings(..., include_values=True)` as 2-tuple `(values, configured)` instead of 3, and passed the resolved `client_id` to `WorkspaceUsage`. Fixed `connect()` service limit (`<= 4` so all 4 checkboxes work), added `gmail_write` status to `configuration()`, returned `not_configured` when client credentials are absent, and added approval-gated `trash`/`untrash` to `register_gmail_writes` (no permanent delete; newsletter collection stays GET-only). Isolated `USER_PREFS_FILE` in `test_event_runner.py`. Validation in `.venv`: **115 passed** (`tests/events/`, `tests/integrations/`, `tests/contracts/test_integrations.py`), `test_event_presentation.mjs` **7 passed**, `node --check`, `git diff --check` passed. Waiting for human OAuth consent in Config → Contas.

### OROS Events Cinematic Phase E — 2026-12-22

Implemented E0–E6 (`backend/events/project_intelligence.py`, `event_runner.py`, `NewsletterPresentationStore` in `newsletters.py`/`google_flows.py`). Diagnosed and fixed an initial `_shared_snapshot` deadlock (non-reentrant `threading.Lock()` on nested snapshot lookup) plus `EventRunner.__new__` / `SimpleNamespace` compatibility. Validation in `.venv`: `tests/events/` **46 passed (7.47s)**; `tests/events/ tests/integrations/ tests/contracts/test_integrations.py` **121 passed (11s)**; `test_event_presentation.mjs` **7 passed**; `git diff --check` passed; `0` LLM calls. Reports: `docs/OROS_EVENTS_CINEMATIC_PHASE_E_SPEC.md`, `docs/OROS_EVENTS_CINEMATIC_PHASE_E.md`. Phases C/D remain open; Phase F not started.

### OROS Events Cinematic Phase F — 2026-12-22

Updated floating `Eventos` button (`frontend/js/event-presentation.js`, `POST /api/events/modules/<id>/run`, `EventRunner.run_single_module`) to run modules individually without secondary-monitor blackout. Implemented `backend/integrations/music_mpris.py` (MPRIS2 bridge, `ExecutionGateway` controls, PipeWire 6-band `numpy` FFT with bounded drop-oldest lifecycle), `backend/observability/cortex_projection.py` (read-only 9-region projection, revision/resync, secret redaction), endpoints `/api/events/{music/status,cortex/snapshot}`, and F5 checkpoint classification (`valid`/`age_exceeded`/`state_divergent`/`unverified`/`absent`). Validation in `.venv`: **126 passed (12s)**, `test_event_presentation.mjs` **7 passed**, `node --check`, `git diff --check` passed. Physical D-Bus/PipeWire validation pending local desktop session; Phases C/D remain open; Phase G not started.

### OROS Events Cinematic Phase G0 — 2026-12-22

Audited all 14 `OROS_DESIGN_SPEC/` files (0 edits; V1.1 Music Orbit divergence noted for G5). Extended `EventSceneManager` (`CINEMATIC_MODULE_IDS`, `SceneScope` cleanup, `refreshTheme` propagation), added `NarrationSync` in `event-presentation.js`, and hardened `event_module_run` against arbitrary `project_repos` overrides. Validation in `.venv`: **128 passed (12s)**, `test_event_presentation.mjs` **9 passed**, `node --check`, `git diff --check` passed. Browser visual check skipped (`playwright` missing in `.venv`); G1 awaiting user approval.

### OROS Events Cinematic Phase G1 — 2026-12-22 — **A CONFIRMAR**

Integrated `OROS_Welcome_Horizon.html` (`frontend/js/scenes/welcome-horizon.js`) and `OROS_Weather_Atmosphere_V21.html` (`frontend/js/scenes/weather-atmosphere.js`) into `EventSceneManager` with scoped CSS (`.evt-horizon`, `.evt-atmosphere`), `SceneScope` cleanup, real payload mapping (no hardcoded `"Borges"` or `0°C` fallback), and WMO day/night mapping. Validation: `test_event_presentation.mjs` **11 passed**, Python suites **128 passed (12s)**, `node --check` & `git diff --check` passed; `OROS_DESIGN_SPEC/` untouched. Status: **A CONFIRMAR** (aguardando homologação visual em navegador `1920x1080`).

### OROS Events Cinematic Phase G2 — 2026-12-22 — **A CONFIRMAR**

Integrated `OROS_News_Editorial.html` (`frontend/js/scenes/news-editorial.js`) and `OROS_Technology_Radar_V1.html` (`frontend/js/scenes/technology-radar.js`) into `EventSceneManager` with scoped CSS (`.evt-editorial`, `.evt-radar`), deterministic category→effect mapping (6 canvas effects), safe URL filtering, no Unsplash/autoplay demos, and `POST /api/events/newsletters/confirm` (idempotent, execution-bound, zero Gmail mutations). Validation: `test_event_presentation.mjs` **13 passed**, Python suites **130 passed**, `node --check` & `git diff --check` passed; `OROS_DESIGN_SPEC/` untouched. Status: **A CONFIRMAR** (aguardando homologação visual em navegador `1920x1080`).

### OROS Events Cinematic Phase G3 — 2026-12-22 — **A CONFIRMAR**

Integrated `OROS_Email_Relay_V3.html` (`frontend/js/scenes/email-relay.js`) and `OROS_Calendar_Chronos_V11.html` (`frontend/js/scenes/calendar-chronos.js`) into `EventSceneManager` with scoped CSS (`.evt-relay`, `.evt-chronos`), `SceneScope` WAAPI/rAF/listener cleanup, zero Gmail/Calendar mutations, and honest unavailable/partial handling. Consolidated newsletter granularity (`newsletter_item_presentations` additive table, `is_message_fully_presented`, `reconcile_relay_messages` without second Gmail fetch, `item_id`/`evidence`/`state` in `/api/events/newsletters/confirm`). Validation: Python suites **134 passed (12s)**, `test_event_presentation.mjs` **15 passed**, `node --check` & `git diff --check` passed; `OROS_DESIGN_SPEC/` untouched. G1, G2 and G3 remain **A CONFIRMAR**; G4 not started.

### OROS Events Cinematic Phase G4 — 2026-12-22 — **A CONFIRMAR**

Integrated `OROS_Daily_Tasks_Blueprint_V3.html` (`daily-tasks-blueprint.js`), `OROS_Weekly_Focus_Pathfinder_V11.html` (`weekly-focus-pathfinder.js`), `OROS_Progress_Pulse_V11.html` (`progress-pulse.js`), and `OROS_Motivation_Adaptive_V1.html` (`motivation-adaptive.js`) into `EventSceneManager` with scoped CSS, `SceneScope` cleanup, read-only rendering, and full reuse of Phase E shared `project_intelligence` contracts. Validation: `test_event_presentation.mjs` **19 passed**, `node --check` & `git diff --check` passed; `OROS_DESIGN_SPEC/` untouched. G1–G4 remain **A CONFIRMAR**.

### OROS Events Cinematic Phase G5 — 2026-12-22 — **A CONFIRMAR**

Integrated `music-harmonic.js` (Harmonic Universe V1.2 without `Orbit`, SSE `/api/events/music/stream`, controls via `/api/events/music/control` → `ExecutionGateway`, real MPRIS2 metadata, no fake spectrum, no autoplay, never stops playback on close) and `cortex-living-mind.js` (Cortex V1.1 Living Mind, 3D brain, 9 real `CortexProjectionService` regions, SSE `/api/observability/events/stream`, dedup/resync, strictly read-only). Wired into `EventSceneManager`/`event-presentation.css` and preserved Google OAuth diagnostics (`_SAFE_CALLBACK_ERRORS`, `standard_tier_not_confirmed`). Validation in `.venv`: **137 passed (14s)** (`tests/events/ tests/integrations/ tests/contracts/test_integrations.py`), `test_event_presentation.mjs` **21 passed (54ms)**, `node --check`, `git diff --check`, and `git diff --name-only OROS_DESIGN_SPEC/` (empty). Docs: `docs/OROS_EVENTS_CINEMATIC_PHASE_G5_SPEC.md`, `docs/OROS_EVENTS_CINEMATIC_PHASE_G5.md`. ### OROS Events Cinematic Phase G5.1 — 2026-12-22 — **A CONFIRMAR**

Integrated `spector_prospecting` as the 13th cinematic module using `OROS_DESIGN_SPEC/OROS_Spector_Opportunity_V2.html` (untouched). Added read-only `backend/spector/briefing.py` (`build_spector_briefing`, deterministic 4-stage `build_spector_narration`, zero LLM, zero external/Google Places calls, zero mutations), wired as default in `event_runner.py` (preserving `execute_live=True` and `spector_prospecting_runner`). Added `frontend/js/scenes/spector-opportunity.js` (Radar Genesis 4.2s ring tracing, 120 ticks, wavy clipped grid, conic sweep, `demo: false`, no autoplay, `SceneScope` cleanup, `toNumOrNull` so unknown stays `null`/`—`). Also completed live PipeWire isolated `pw-record` capture for Music (default `frequency`, original smooth `resonance`) and real Cortex topology (`71` nodes, `46` subsystems, `25` gateway capabilities, `92` relations). Docs: `docs/OROS_EVENTS_CINEMATIC_PHASE_G5_1_SPEC.md`, `docs/OROS_EVENTS_CINEMATIC_PHASE_G5_1.md`. G1–G5 and G5.1 remain **A CONFIRMAR**; G6 not started.
