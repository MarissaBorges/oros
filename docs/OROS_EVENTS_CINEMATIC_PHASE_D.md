# OROS Events Cinematic — Phase D report

**Status: implementation partial; Phase D remains open.** No Google account was authorized, no real Gmail was read, and no Calendar write was performed.

## D1 — Weather

- Extended existing Open-Meteo WeatherSource with city geocoding (24-hour local file cache), coordinate precedence, timezone and Celsius/Fahrenheit request selection, and location metadata. Forecast keeps native hourly/daily fields, including precipitation probability separate from volume.
- Added account settings and Config controls for city, country, coordinates, timezone and units. Existing forecast TTL and request budget stay unchanged.
- Validation is fixture-backed. A real provider call was not made because user location is not configured/confirmed for this run.

## D2 — Google authentication

- Kept the existing OAuth endpoints, PKCE/state/cookie checks, local redirect allow-list and encrypted CredentialManager storage.
- Config → Contas now has fields for `OROS_GOOGLE_CLIENT_ID`, `OROS_GOOGLE_CLIENT_SECRET` and the existing Google account preference. Client ID/secret use encrypted CredentialManager records; GET responses disclose booleans only. Environment values remain supported as fallback.
- Removed automatic Gmail modify/send scope request. Consent now carries selected Gmail read, Calendar read and optional Calendar event scopes with incremental-grant support. Status output adds service-level grant states and still excludes token material.
- Config now exposes service choices. The exact callback URI is `http://localhost:8000/api/google/callback` or `http://127.0.0.1:8000/api/google/callback`, depending on the local application host.
- Real configuration, human consent, refresh/revoke against Google, Google Cloud verification state, and why a user observed a prior 404 remain unverified. The source routes exist; no evidence attributes that 404 to their absence.

## D3 — Gmail Intelligence

- Added one shared read-only collector; EventRunner memoizes it in the existing per-execution snapshot so Email, News and Technology do not independently collect Gmail in one run.
- Uses the user's configured account, newsletter sender/rules and bounded Relay query. Keeps message IDs, sender, labels, dates, safe extracted links and provenance. Relay returns its selected count, not account-wide unread count. No Gmail mutation, sending, attachment download, tracking-pixel request or model call was added.
- The existing Phase C process-local newsletter cache is reused. Persisted IDs of already-presented newsletters do not exist, so exclusion across separate presentations remains pending; routing destinations are honored in the meantime. Real Gmail acceptance is pending consent.

## D4 — Calendar

- Normalizes calendar records, removes cancelled events, merges overlapping occupied intervals and derives free windows/conflicts.
- Added calendar create/update/delete methods behind a private adapter capability and a P3 `calendar_write` gateway action requiring approval. Updates/deletes require an ID, refuse recurring series masters and invalidate the account's existing Calendar cache.
- No live write was run. Read/recurrence/DST and authorization semantics still need a human-authorized real account check.

## D5 — limits and observability

- Preserved Open-Meteo local limits of 30/minute, 300/hour and 1000/day; forecast cache 15 minutes; CalendarSync cache 5 minutes, 20-page cap; Gmail Relay query max 20 and one current edition per explicitly configured sender.
- Gmail collection is shared by EventRunner's existing snapshot mechanism. Existing provider usage accounting and module external-call results are reused. No new LLM calls or continuous polling were added.

## Tests and evidence

- Added explicit mock/fixture tests for geocoding/cache/units, minimum OAuth scopes, incremental consent, Calendar overlap/free windows and recurring-master mutation refusal.
- `pytest -o addopts='' -q` on the focused Weather, Google Workspace, CalendarSync, newsletter, Phase D contract, Google flow, EventRunner, event contract and Phase C suites: **74 passed, 1 deselected**. The deselected OAuth view test cannot import the app because `curl_cffi` is absent from the active interpreter. The package is present in `pyproject.toml`/`uv.lock`, but it belongs to the concurrent Spector front; this task did not synchronize/install that environment or change its dependency files. Rerun after the project environment is synchronized with `uv sync --frozen`.
- `node --test tests/frontend/test_event_presentation.mjs`: **1 passed**.
- Python compile, `node --check frontend/js/google-config.js` and `git diff --check` passed after the final changes.
- Earlier focused runs exposed outdated Phase C email expectations, a weather fixture signature mismatch, one date-dependent Calendar fixture and a test indentation error; these were corrected before the passing run.
- The excluded OAuth view test still cannot import the app because the unrelated Spector collector requires missing `curl_cffi`. No package was installed. This is an environment blocker, not evidence that OAuth routes are missing.
- No external provider was queried, so provider request consumption is **zero**. Fixture/mock request counts are test-local only. LLM calls added: **zero**.

## Pending acceptance

- Real Open-Meteo weather response after user-configured location.
- Google Cloud setup and explicit human consent; real Gmail and Calendar read, token renewal and revocation.
- Real newsletter classification/duplication and persistent previously-presented-message exclusion.
- Real Calendar timezone/recurrence behavior and authorized write confirmation.
- Full backend regression and `curl_cffi` environment issue.
- Phase C remains open for missing project/checkpoint source data and later user visual validation. Physical EVT-03 validation remains Phase H.

## Components reused and changed

Reused `WeatherSource`, `/api/accounts`, user preferences, `GoogleWorkspace`, existing OAuth endpoints and encrypted CredentialManager, `GmailAdapter`, `newsletters.py` normalization/rules/cache, EventRunner ContextVar snapshots, `CalendarSync`, ExecutionGateway and Activities/external-call payloads. No visual prototype or default event sequence was changed.

Manual Google Cloud and local setup steps are in `docs/OROS_GOOGLE_OAUTH_SETUP.md`.

### Config → Contas follow-up

The new form fields submit non-empty credentials to the local `/api/accounts` endpoint. Blank credential fields preserve stored values. The server stores both values through CredentialManager and exposes only configured booleans on subsequent GETs; values saved in this store take precedence over environment values. Focused account/OAuth tests: **31 passed, 1 deselected**. The existing Playwright account UI smoke script could not launch Chromium in this environment (`crashpad setsockopt: Operation not permitted`), so the browser rendering was not visually inspected.

The integration form now PATCHes only changed controls instead of resending all saved settings. `invalid_integration_settings` includes the failing field key (never its value), so Config can identify a validation failure without exposing OAuth secrets.

### D-HOTFIX-01 (2026-12-22)

- Fixed `google_flows.service()` unpacking `google_oauth_client_settings(manager, include_values=True)` as a 2-tuple `(values, configured)` and wired the resolved `client_id` into `WorkspaceUsage`.
- Fixed `connect()` accepting up to 4 selected services (`gmail`, `gmail_write`, `calendar`, `calendar_write`) and added `gmail_write` status to `/api/google/config`.
- Returned `not_configured` from `collect_shared_gmail` / `collect_readonly` when OAuth client credentials are absent, preserving `unauthorized` when consent is missing and keeping real errors unmasked.
- Added approval-gated `trash` and `untrash` operations to `register_gmail_writes` (no permanent delete; newsletter collection remains strictly `GET`-only).
- Validation (`.venv`): `.venv/bin/python -m pytest tests/events/ tests/integrations/ tests/contracts/test_integrations.py -q` (**115 passed**), `node tests/frontend/test_event_presentation.mjs` (**7 passed**), `node --check frontend/js/google-config.js`, `git diff --check` passed. Real Google OAuth consent remains pending human interaction.
