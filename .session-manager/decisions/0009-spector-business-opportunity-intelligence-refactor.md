# ADR-0009: SPECTOR refactor to Business Opportunity Intelligence (Google Places Free-Tier + Deterministic browser-use 0.13.11)

- Status: accepted
- Date: 2026-12-21
- Deciders: User / Session Manager
- Related tasks: OROS-20261221-002, OROS-20261221-003, OROS-20261221-004

## Context
Audit of `backend/spector/` (24,579 LOC across 59 Python modules, 2 standalone HTML templates, 1 SPA plugin, 17 migrations) showed the module mixes a solid Google Places Zero-Cost controller (`15 passed`), reusable CNPJ/evidence/entity-resolution/digital-scan foundations, and a large legacy outreach/WhatsApp/campaign layer (~5.5k LOC) plus redundant OSM/Overpass/Nominatim and SearXNG-coupled searchers (~4.6k LOC) oriented around generic website-only offers.

## Decision
1. **A1 — Business Opportunity Intelligence only:** Remove the legacy outreach, WhatsApp, campaigns, channels, conversations, approvals, handoff, and policies layer in Phase 2.
2. **A2 — Deterministic collection + restricted LLM:** Pin `browser-use==0.13.11` (no upgrades; local Chromium via `BrowserSession` + `BrowserProfile` + Playwright/CDP) as a 100% deterministic (zero-AI) collector for both Google Maps quota-fallback and complementary multi-source investigation. Restrict LLM usage strictly to `OpportunityEngine` and `CommercialStrategy` via `SpectorInference` → `InferenceRuntime`.
3. **A3 — Dual frontend restructuring:** Restructure both the OROS SPA plugin (`frontend/js/automations/plugins/spector.js`) and the standalone HTML templates (`backend/spector/dashboard.html`, `backend/spector/services.html`) in Phase 3, alongside cleanup of `frontend/js/views/config.js`, centering on Section 7 (Commercial Dossier) and Section 4 (Pain Intelligence).
4. **A4 — Phased execution gate:** Complete Phase 1 (full audit + `/session-manager` registration) with zero production code edits before starting Phase 2 (backend S1–S7, S9) and Phase 3 (frontend S8).

## Alternatives considered
- Keeping outreach/WhatsApp coupled to discovery: rejected because it inflates maintenance surface and distracts from evidence-grounded opportunity diagnosis.
- Using an LLM-driven browser agent per source: rejected for cost, latency, non-determinism, and unnecessary complexity; deterministic collection with bounded budgets keeps costs predictable and auditable.
- Refactoring only `spector.js` and retiring standalone HTML templates: rejected per user preference A3 to keep both surfaces aligned.

## Consequences
- Positive: Single primary API (Google Places free-tier with Zero-Cost controller) + single deterministic browser fallback/collector (`browser-use==0.13.11`), explicit separation of epistemic states (`UNKNOWN` vs `ABSENT`), structured Pain Intelligence & Opportunity Score, and ~10k LOC of legacy/redundant code removed.
- Negative: Requires extracting shared CNPJ/UF/URL helpers from `enrichment.py` before deletion, careful `v030` migration ordering (`ON DELETE RESTRICT` + immutability triggers), and installing `browser-use==0.13.11` in Phase 2 (S3).
- Follow-up: Do not touch `backend/research_runtime/*` or `backend/research.py` (shared with non-Spector Research Lab); coordinate edits on dirty files (`bootstrap.py`, `lifecycle.py`, `urls.py`, `config.js`, `store.js`, `migrations/__init__.py`) with active task `OROS-20261221-001`.

## Evidence and references
- [Phase 1 Audit Report](../../docs/spector/REFACTOR_PHASE1_AUDIT.md)

## Amendment (2026-12-21)
Per user instruction before Phase 2 execution, **A1 is revised**:
- The **WhatsApp stack is preserved intact** for future integration with the refactored SPECTOR (`services/spector-whatsapp-bridge/`, `scripts/start-spector-whatsapp.sh`, `data/spector-whatsapp-auth/`, `channels.py`, `conversations.py`, `policies.py`, `approvals.py`, `handoff.py`, `campaigns.py`, `whatsapp/*` routes, and `bootstrap.py`/`lifecycle.py` WhatsApp wiring).
- Phase 2 focuses exclusively on refactoring the **company collection and Business Opportunity Intelligence backend** (Google Places API New free-tier + deterministic `browser-use==0.13.11` + 4 intelligence dimensions + Pain Intelligence + Opportunity Engine/Score + Service Catalog + Pricing Engine + Commercial Strategy).
- Migration `v030_spector_opportunity_intelligence.py` is **purely additive** (no table or trigger drops).
- A checkpoint commit (`6bb2d56`) captured all prior uncommitted files before starting Phase 2.
