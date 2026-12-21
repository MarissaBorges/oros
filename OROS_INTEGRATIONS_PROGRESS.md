# OROS Integrations Progress

## Current delivery — OAuth callback and approved Gmail send

Implemented in `backend/integrations/google_flows.py`, wired surgically through `backend/urls.py` and `backend/app/bootstrap.py`. Earlier partial-status notes below are historical; these two blockers are now implemented.

- `POST /api/google/connect`: CSRF-protected local initiation, HTTP redirect allowlist (`localhost:8000` or `127.0.0.1:8000`), unpredictable HttpOnly/SameSite browser-session cookie, 600-second state stored in the existing SQLite database. Client configuration remains environment-based (`OROS_GOOGLE_CLIENT_ID`, `OROS_GOOGLE_CLIENT_SECRET`). No secret is returned to frontend.
- `GET /api/google/callback`: consumes state with a single SQLite `DELETE ... RETURNING` statement bound to the cookie hash and expiry. Successful and denied callbacks consume the state; invalid sessions do not consume another session's state. PKCE verifier and account are retrieved server-side; Google exchange validates scopes and persists tokens using INT-01A. Callback responses use no-store and no-referrer headers. No OAuth tokens are returned.
- `gmail_send` registered on the application's existing ExecutionGateway. Added a default-off `requires_approval` flag to RegisteredAction; this action forces existing ApprovalManager consumption even when policy autonomy would otherwise allow it. Exact account and prepared message JSON are fingerprinted by the existing manager. `prepare_send` uses existing MIME helper and snapshots attachment bytes before approval. Changed recipient/content/attachment bytes cannot reuse approval. Public direct-send paths are blocked, including direct calls to the Google transport method without the internal send capability.
- Gateway handler checks prepared MIME and validated recipients/content, then makes one transport attempt. Timeout/provider ambiguity yields `indeterminate` and never retries. Approval is already consumed; automatic retries cannot reuse it. Success requires a Gmail message ID.
- No real Google account was connected. Full Config UI, other Gmail writes, Workspace usage controls and Email/Calendar EventRunner consumers remain outside this narrowed delivery and pending in INT-01.

Evidence: 49 tests passed across `tests/integrations/test_google_flows.py`, `tests/integrations/test_google_workspace.py`, `tests/contracts/test_integrations.py`, `tests/events`, and `tests/integration/test_autonomy_phase15.py`. New tests exercise connect-to-callback with mock HTTP exchange, PKCE, denial, CSRF, invalid/expired/replayed/concurrent callbacks, real gateway and persistent approval, mutation of recipients/body/attachments, single-use approvals, and indeterminate send. Existing central-file changes were preserved. No dependencies or separate databases were added.

## INT-00 — shared foundation (in progress)

| Capability | Existing path and contract | Consumers / reuse |
|---|---|---|
| HTTP | `httpx` dependency; short-lived clients, bounded timeouts and no redirect in `backend/events/rss_source.py`; public URL validation in `backend/tools/web/web_tools.py` | RSS and research providers. Reuse `httpx` with injected clients, explicit timeout/response bounds, and URL validation for public sources. |
| Data validation | Pydantic v2 via `backend/contracts/common.py` (`BaseContract`) | All OROS contracts. `backend/contracts/integrations.py` follows the same contract base. |
| HTML/XML parsing | `backend/events/rss_source.py` rejects XML entities, caps response size, strips description markup; `beautifulsoup4` already installed | RSS/event data. Reuse parser dependencies; HTML newsletter adapters must avoid active content and cap input size. |
| RSS cache | `RssSource` in `backend/events/rss_source.py`, in-memory 15 minute cache under a lock, returns selected items/cache flag/errors | `backend/events/event_runner.py` News/Technology. Reusable in-process; not persistent or cross-process and has no request coalescing across instances. |
| Quota | `backend/spector/billing/google_places/{zero_cost_gateway,quota_manager,quota_repository,rate_limiter}.py`; SQLite transaction reservation by SKU/endpoint and conservative uncertain accounting | Google Places only. Strong basis for its API; provider-specific catalog/licensing assumptions prevent direct generic reuse. Persistent atomic monthly/day reservations and minute limiting exist there. No demonstrated shared endpoint retry/pagination accounting contract for unrelated providers. |
| Preferences | `backend/user_prefs.py`, locked JSON read/update with allowlisted defaults | UI/runtime settings. Provider enablement and location can be allowlisted here; do not store OAuth secrets there. |
| Persistence | `backend/infrastructure/persistence/database.py` and repositories/migrations, SQLite transaction boundary | Event execution, quotas and application state. Reuse existing DB for durable provider metadata only when a concrete need exists; no new database. |
| Security | `backend/security/execution_gateway.py` approval/permission registered actions; `backend/tools/web/web_tools.py` URL validation; existing structured logger redaction | Tool writes and external URLs. Email/calendar writes must enter existing approval gateway; OAuth secret/token data must never enter logs. |
| Observability | `backend/observability/tracing/tracer.py` active execution tracer and structured logger | Gateway/tool execution spans. Provider operations can record provider/operation/state/duration and cache outcome without message contents or credentials. |

### Shared contracts

`backend/contracts/integrations.py` defines provider status (`available`, `stale`, `unavailable`, `unauthorized`, `rate_limited`, `error`) with source, collection/validity timestamps, cache indication, sanitized error code and authorization requirement. `NewsItem` keeps optional data absent instead of fabricating it. Provider operations remain outside this module.

### Zero Cost assessment

Google Places uses a durable atomic reservation before transport and fails closed when its catalog, licensing, credentials or quota checks fail. The minute limiter is separate from SQLite accounting. The gateway accounts each call through reservations; retry/pagination callers must make a new call/reservation. This policy is specific to metered Google Places and does not establish a universal no-billing guarantee for other providers. Public RSS has a TTL cache but no persistent usage counters or shared concurrency control. Google Workspace OAuth APIs are user-authorized; keep integrations disabled until consent and never enable billing. No automatic paid fallback is present in this foundation.

## INT-01 — security consolidation status (2026-12-21)

`backend/integrations/google_workspace.py` remains a mock-tested HTTP/OAuth prototype. It is **not ready for real authorization**: the injected token store is not wired to `CredentialManager`; OAuth state is held only in process memory and is not session-bound/expiring/one-use across callbacks; PKCE is absent; granted scopes are not checked; no Django callback/config routes exist; Gmail `send(approved=True)` is an inadequate boolean gate and bypasses `ExecutionGateway`; MIME construction/attachment constraints and result-unknown send state are absent. Do not connect a real account.

### INT-01A encrypted token storage

Implemented `CredentialManagerTokenStore` in `backend/integrations/google_workspace.py`, backed by the existing encrypted credential manager. Stable credential identifiers are derived from provider plus normalized account ID; token JSON preserves scope, expiration and refresh fields. `GoogleWorkspace.for_account(...)` wires the store into service construction. Refresh is serialized by a lock, merges returned values, and preserves the old refresh token when Google omits a replacement. Storage failures become sanitized provider errors; there is no plaintext fallback. `CredentialManager.add_named_credential` adds only the stable-ID insertion operation while using the existing encryption and repository.

Evidence: `tests/integrations/test_google_workspace.py` creates an isolated SQLite database, runs existing migrations, stores access/refresh tokens, inspects ciphertext for absence of token strings, reads them back, updates tokens, isolates two accounts, removes one account, and checks fail-closed behavior. This proves persistence encryption locally; it does not make the full OAuth flow safe for real authorization. INT-01A complete for the encrypted token-store slice; INT-01 remains open.

## INT-01B–D continuation (partial; not homologated)

- Added PKCE S256 parameters and verifier to the existing authorization-code exchange; exchange now requires returned scopes to cover the requested set. Refresh and revoked-store behavior retain the INT-01A implementation.
- Direct Gmail send with `approved=True` is disabled. A gateway entry method now requires task and approval IDs and invokes the `gmail_send` action name.
- Added MIME construction with header-injection checks, recipient syntax/count validation, and authorized-root plus aggregate-size attachment checks. MIME remains a helper; the send action is not registered and therefore cannot send.
- Added specific tests for MIME parsing/validation. Combined contracts/integrations/events suite now passes 31 tests.
- **Concrete remaining blockers:** `gmail_send` is not registered in `backend/app/bootstrap.py`, and the existing gateway registry is the only enforceable authorization boundary. `send_raw_after_gateway` is an internal handler target but no action currently binds it to validated/approved message arguments. The only OAuth state remains service-instance memory; no session-bound callback route, TTL/one-use state store or CSRF callback exists. Config routes, EventRunner Gmail/Calendar consumers, MIME/recipient/attachment validation, indeterminate-send tracking and provider usage limiter are not implemented. Do not connect accounts or use send.
- Existing event/contract/integration suite after this continuation: 30 passed. This does not test OAuth callback or gateway action registration, which are absent.

The existing secure primitive is `backend/intelligence/credentials/manager.py` + `crypto.py`: Fernet encryption at rest and internal-only decryption. Repository records have generated credential IDs; account-keyed token lifecycle needs a small purpose-built extension to this existing repository/manager rather than a second vault. This wiring remains pending because OAuth and operational approval must be designed together to avoid a token-bearing or send bypass route.

## Google official policy check

Checked 2026-12-21:

- Gmail quotas and tier/billing rules: https://developers.google.com/workspace/gmail/api/guides/quotas
- Calendar quotas: https://developers.google.com/workspace/calendar/api/guides/quotas
- Workspace quota tiers: https://developers.google.com/workspace/guides/quota-usage-tiers
- Gmail scope classifications: https://developers.google.com/workspace/gmail/api/auth/scopes
- OAuth refresh token / test mode: https://developers.google.com/identity/protocols/oauth2
- Sensitive/restricted scope verification: https://developers.google.com/identity/protocols/oauth2/production-readiness/sensitive-scope-verification

Google documents a Standard Tier with no Cloud billing charges under its published usage limits. The current quota guide says scaled-tier billing begins April 1, 2027; Gmail REST has daily no-charge allowances after tier enrollment, while Calendar is priced in a tier bucket. Therefore billing must not be enabled or Scaled Tier selected. Quota numbers/limits vary by project and must be read from Cloud Console before activation. Gmail scopes that read or modify message content are classified restricted by Workspace user-data policy; `gmail.readonly` and `gmail.modify` are also listed among restricted scopes. External apps in Testing generally have a 100-user cap and refresh tokens expire after 7 days (except basic identity-only scopes). Personal-use exceptions may apply, but do not remove warning/cap or policy obligations automatically.

## Validation

Prior accepted event/contract suites passed 28 tests with `DJANGO_SECRET_KEY=integration-test-only`. No new security claim or real-account validation is made in this continuation. INT-00 RSS vertical flow remains intact; provider-wide usage controls are still documented per category rather than represented as a universal guarantee.

## Evidence and blockers

- Contract tests: `tests/contracts/test_integrations.py`.
- Existing EventRunner RSS contract and v1 payload remain unchanged; compatibility is covered by the existing event runner tests (run pending in this continuation).
- OAuth connection, secure token storage, Gmail/Calendar adapters, real consent, and visual homologation remain pending.

## INT-01D partial continuation
Added GET/DELETE `/api/google/config` with local-only access, CSRF on disconnect, permissions/status/expiry/diagnostic without tokens; disconnect calls existing revocation. Added read-only email/calendar EventRunner dispatch using existing adapters, with sanitized unavailable handling. Configuration mock covers status secrecy and disconnect. Workspace persistent consumption controls and Config frontend are still pending; do not activate real accounts.

## Latest implementation — Workspace consumption, Config and presentation

Added `backend/integrations/workspace_usage.py` using existing SQLite: atomic request reservations, persistent project-wide 30/minute and 1000/day conservative caps, per-endpoint counters, persistent Retry-After cooldown, and fail-closed unless `OROS_GOOGLE_STANDARD_TIER=1`. No billing API or paid fallback is called. Confirmation is an operator attestation about the Cloud project; OROS does not have permission to inspect or change its billing tier. Each paginated request reserves independently; no automatic send retry exists. These controls are Workspace-specific and do not alter Google Places.

Config now mounts `frontend/js/google-config.js` inside the existing Studio, with account input, connect/status/permissions/consumption diagnostics and disconnect. Secrets stay in backend environment/credential storage. EventRunner Gmail collection reads bounded message lists/details, preserves untrusted provenance and never marks messages read. Calendar read collection bounds the requested time horizon and preserves all-day/timezone data. CalendarAdapter also supports bounded pagination with repeated-token detection and availability/conflict/free-window computation; inaccessible calendars suppress unsupported claims of free time.

New evidence: persistent/concurrent quota tests, Retry-After tests, and a real EventRunner with mocked Google GET transport. Config frontend passed `node --check`; no browser visual homologation was performed. Full original INT-01 scope is not yet complete: additional Gmail write operations are not all registered as gateway actions; account-wide cached/incremental Calendar synchronization is not implemented. Do not treat this as full original-plan acceptance.

### Real-account setup when technical acceptance is complete

Create a personal Google Cloud project without billing/Scaled Tier, enable Gmail API and Calendar API, configure OAuth consent with your test account and necessary scopes. Create Web OAuth client credentials and authorize the exact local redirect used: `http://localhost:8000/api/google/callback` or `http://127.0.0.1:8000/api/google/callback`. Set `OROS_GOOGLE_CLIENT_ID`, `OROS_GOOGLE_CLIENT_SECRET` privately in the backend environment, confirm Standard Tier using `OROS_GOOGLE_STANDARD_TIER=1`, and set `OROS_GOOGLE_ACCOUNT` for EventRunner collection. Use the Config Google section from that same loopback host. Do not paste credentials into repository files. Disconnect via Config revokes remote authorization and deletes local token records. Refresh tokens in OAuth Testing generally expire in seven days; real consent, billing-tier verification and account behavior remain untested.

## Config Contas — partial batch integration
Created the Contas Studio section and moved the existing Google account UI exclusively into it; it no longer mounts in every Config tab. Existing saved credentials/preferences unchanged. Used session-manager recover and CodeGraph config dependency/source exploration. INT-01–03 batch remains incomplete: broader account migration/catalog, remaining Gmail operations, Calendar sync/cache, newsletter intelligence/complementary sources, Open-Meteo/IBGE and their tests remain pending. No external blocker was demonstrated.
