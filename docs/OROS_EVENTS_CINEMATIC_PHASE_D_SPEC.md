# OROS Events Cinematic — Phase D specification

**Status:** implementation in progress; real Google authorization and provider acceptance remain open.

## Scope and constraints

This phase implements external data services for Weather — Atmosphere, News — Editorial, Technology Radar, Email — Relay, and Calendar — Chronos. It reuses the current EventRunner, `PresentationPayload`, Google Workspace credential storage, CalendarSync, RSS/newsletter normalization, EventGateway and observability. It does not change approved visual prototypes, event order, or add required LLM calls.

Google consent is a human action. Tests must use mocks/fixtures; no test may send, mutate or delete real Gmail messages or write real Calendar events. Secrets/tokens and private content must not appear in frontend data, Activity records or logs. Services fail independently. Phase C stays open for its original missing checkpoint evidence and later visual validation.

## D1 — Weather and location

Use the existing Open-Meteo `WeatherSource`, without paid endpoints. Add city/country, coordinates, IANA timezone and Celsius/Fahrenheit configuration. Explicit coordinates take precedence. If absent, resolve a configured city through Open-Meteo Geocoding and cache that resolution for one day; do not use IP geolocation. Weather responses retain provider/source, location, coordinates, timezone, collection time, cache state, raw current/hourly/daily values and normalized WMO condition. Preserve precipitation probability separately from precipitation volume. Missing fields remain absent. Existing 15-minute forecast cache and internal budgets (30/minute, 300/hour, 1000/day) remain in force.

## D2 — Google authentication

Reuse `/api/google/connect`, `/api/google/callback`, `/api/google/config` and the encrypted `CredentialManager` token store. Config → Contas must accept Client ID, Client Secret and account; save the first two encrypted, never return their values, and preserve the existing environment-variable fallback. Consent is granular: Gmail read-only, Calendar read-only, and optional Calendar event management. Optional Gmail modify/send permissions remain available only for existing user-authorized Gmail operations; the collector never uses them. Request only selected scopes and enable incremental grants. Keep PKCE, one-use persisted state, local redirect allow-list and secure HttpOnly session cookie. Report per-service authorization. Never return token values. Disconnect revokes the account token and clears that account's Calendar cache.

The implementation's redirect URI is `http://localhost:8000/api/google/callback` or `http://127.0.0.1:8000/api/google/callback`, exactly matching the local host used by the application. Google Cloud setup requires enabling Gmail API and Google Calendar API, configuring the OAuth consent screen and adding a Web application OAuth client with both exact redirect URIs. Set `OROS_GOOGLE_CLIENT_ID`, `OROS_GOOGLE_CLIENT_SECRET`, and optionally `OROS_GOOGLE_ACCOUNT` in the existing local secret/config mechanism. In the consent screen, use the minimum service scopes selected in OROS and configure the appropriate testing/publishing/verification state for the account. Do not put credentials in this document or request an account password.

## D3 — Gmail Intelligence

One `collect_shared_gmail` service uses the currently configured Google account, explicit newsletter senders/rules and a bounded Relay query. EventRunner shares the result within an event execution. Newsletter HTML is parsed as untrusted data, scripts and remote resources are not executed/fetched, attachments are skipped, URLs are validated, and no Gmail write endpoint is called. Items with enough evidence become normalized NewsItems with message ID, sender, labels, date, URL and provenance. Messages that cannot be split remain newsletter records. Sender/rule destinations are honored for News, Technology and Email. Relay count is selected messages only. No read state, label, archive, delete or send mutation is performed.

Persisted history of previously presented message IDs is not present in the audited data model. Therefore cross-event exclusion of already-presented newsletters remains a tracked Phase C/Phase D follow-up; current routing honors explicit destinations and does not claim persistent presented-message filtering.

## D4 — Calendar

Reuse Google read-only collection and incremental `CalendarSync` cache. Normalize IDs, title, bounds, time zone, all-day state, location, status, recurrence instance and update time. Remove cancelled items and merge overlapping busy intervals before deriving free time and conflicts. Calendar mutations are exposed only as P3 `calendar_write` actions with `requires_approval=True`, routed by the existing ExecutionGateway. Update/delete require an event ID and refuse a recurring series master; writes invalidate that account's Calendar cache. No real write is performed by tests.

## D5 — limits, cache and observability

Open-Meteo request limits remain local at 30/minute, 300/hour and 1000/day, with 15-minute forecast cache, timeout and bounded retry-after cooldown. Gmail collection has a bounded 14-day query, max 20 Relay messages and at most one current edition for each explicitly configured newsletter sender; Gmail attachments are not downloaded. CalendarSync retains its 5-minute per-account/calendar/day cache and 20-page cap. Provider exceptions become module-local unavailable/partial states. Existing Google Workspace usage accounting is used; content and credentials are excluded from operational logging.

## Acceptance still requiring real-provider validation

- Open-Meteo query with an actual configured location and real response.
- Google Cloud client/redirect setup, human consent, service scope status and token renewal/revocation against a real account.
- Shared Gmail routing and Gmail content handling against user-authorized messages.
- Calendar read, recurrence and free/busy results against a real account.
- Calendar write behavior after explicit authorization and user approval.
- Confirm external provider quotas and policies still fit the chosen personal, non-commercial use.

## Validation matrix and safety constraints

| Area | Mock/fixture validation required | Real-provider validation pending |
| --- | --- | --- |
| Weather | configured coordinates; city resolution; WMO normalization; hourly probability vs precipitation amount; missing optionals; cache and stale state; timeout/rate limit/unavailability | one configured location, only after it is supplied by the user |
| OAuth | no client configuration; no consent; one service selected; partial scopes; state mismatch/replay; callback denial; token renewal and missing refresh token; revoked/invalid token; no token serialization | actual Cloud client, exact redirect, human consent, renewal and disconnect/revoke |
| Gmail | shared collection across Email/News/Technology; bounded query/page; configured sender and newsletter routing; multiple destinations; URL/provenance dedup fixtures; untrusted HTML; no write requests; unconfigured Gmail | real Gmail only after user authorizes it |
| Calendar | normal/all-day/time-zone records; recurrence instances/cancelled events; overlapping intervals; free time; ambiguous/missing ID refusal; P3 approval path; recurring master refusal; cache invalidation using mocks | read and separately approved write only after consent |
| Regression | Phase B/C contract, serialization, EventRunner and Presentation Controller tests; cache, timeout/cancel, schema versions and event ordering; no new required LLM request | not applicable |

Mandatory runtime restrictions: Gmail collection never marks read, archives, deletes, changes labels or sends. It does not download attachments, load remote pixels, follow source links, execute message instructions, or send full message content to an external model. A Gmail or Calendar failure does not block the other providers, RSS or Weather. There is no provider polling loop. Calendar writes require the existing Gateway/Guardian approval boundary; event triggers do not gain privileges. No physical display or approved cinematic assets are touched.

Acceptance remains incomplete if any provider lacks configured credentials/consent or if its real-provider evidence has not been collected. Tests with mocks do not count as provider acceptance. The earlier Phase C context and visual blockers remain open; no Phase E work is in scope.

Official references: [Open-Meteo terms](https://open-meteo.com/en/terms), [Open-Meteo geocoding](https://open-meteo.com/en/docs/geocoding-api), [Gmail API scopes](https://developers.google.com/workspace/gmail/api/auth/scopes), [Calendar API authorization](https://developers.google.com/workspace/calendar/api/auth), [Google granular permissions](https://developers.google.com/identity/protocols/oauth2/resources/granular-permissions).
