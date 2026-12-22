# Google OAuth setup for OROS

This guide configures the existing Google Workspace integration. OROS does not create credentials or automate account consent.

## Google Cloud Console

1. Select or create the project that will own the OROS OAuth client.
2. Enable **Gmail API** only if Gmail is needed and **Google Calendar API** only if Calendar is needed.
3. Configure the OAuth consent screen and add the account as a test user while the app remains in testing, if applicable. Follow Google's review/publishing requirements for the app's user-data scopes.
4. Create an OAuth client ID with application type **Web application**.
5. Add these exact authorized redirect URIs:
   - `http://localhost:8000/api/google/callback`
   - `http://127.0.0.1:8000/api/google/callback`
6. Keep the generated client ID and client secret out of source control, UI fields, logs and Activity payloads.

## Existing OROS configuration

In Config → Contas, enter the OAuth Client ID, Client Secret, and Google account. The ID and secret are encrypted in the existing CredentialManager store; Config only reports whether each is set and does not display either value again. Alternatively, set `OROS_GOOGLE_CLIENT_ID`, `OROS_GOOGLE_CLIENT_SECRET`, and optionally `OROS_GOOGLE_ACCOUNT` through the deployment's existing secret/environment mechanism. Values saved in Config take precedence over the corresponding environment values; the account field uses the existing Google account preference with `OROS_GOOGLE_ACCOUNT` as fallback. Do not enter a Google password into OROS.

In Config, select only the permissions needed before pressing **Conectar**:

| Selection | OAuth scopes requested | Purpose |
| --- | --- | --- |
| Gmail read | `https://www.googleapis.com/auth/gmail.readonly` | Shared newsletter and Relay reads |
| Gmail management | `https://www.googleapis.com/auth/gmail.modify` and `https://www.googleapis.com/auth/gmail.send` | Approval-gated send, reply, forward, drafts, mark read/unread, archive, trash/untrash, and labels; never used by the event collector |
| Calendar read | `https://www.googleapis.com/auth/calendar.readonly` | Agenda and availability reads |
| Calendar management | `https://www.googleapis.com/auth/calendar.events` in addition to Calendar read | Calendar event writes through the approved ExecutionGateway action |

Google incremental authorization is requested. Gmail and Calendar authorization state is shown separately. Tokens remain in the encrypted OROS credential store and are not returned to the browser. Disconnection uses the existing local revoke endpoint; if remote revocation cannot be confirmed, manually revoke OROS at <https://myaccount.google.com/permissions>.

The app's local callback route and host allow-list must remain matched. In Config → Contas, fill in **Conta Google ativa**, **Google OAuth Client ID**, and **Google OAuth Client Secret**, click **Salvar integrações**, select the desired permissions, and click **Conectar** to complete consent in Google's authorization screen. Use **Verificar** to inspect connection/scope status and **Desconectar** to revoke local/remote authorization. Do not use real Calendar writes or Gmail sends as a setup check.

References: [Gmail scopes](https://developers.google.com/workspace/gmail/api/auth/scopes), [Calendar auth](https://developers.google.com/workspace/calendar/api/auth), [OAuth granular permissions](https://developers.google.com/identity/protocols/oauth2/resources/granular-permissions).
