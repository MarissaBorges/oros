"""Disabled-by-default Google Workspace OAuth and read/write API adapters."""

from __future__ import annotations

import secrets
import json
import hashlib
import threading
import time
import base64
import fcntl
import os
import email.utils
import mimetypes
from email.message import EmailMessage
from pathlib import Path
import re
from typing import Any
from urllib.parse import urlencode, urlsplit

import httpx
from backend.intelligence.credentials.manager import CredentialManager


GMAIL_READ = "https://www.googleapis.com/auth/gmail.readonly"
GMAIL_MODIFY = "https://www.googleapis.com/auth/gmail.modify"
GMAIL_SEND = "https://www.googleapis.com/auth/gmail.send"
CALENDAR_READ = "https://www.googleapis.com/auth/calendar.readonly"
CALENDAR_WRITE = "https://www.googleapis.com/auth/calendar.events"
SCOPES = (GMAIL_READ, CALENDAR_READ)
SERVICE_SCOPES = {"gmail": (GMAIL_READ,), "gmail_write": (GMAIL_MODIFY, GMAIL_SEND), "calendar": (CALENDAR_READ,), "calendar_write": (CALENDAR_WRITE,)}
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
_SEND_CAPABILITY = object()
_CALENDAR_WRITE_CAPABILITY = object()


class _AccountLock:
    """Serialize credential changes across local threads and runtime processes."""
    def __init__(self, path):
        self.path, self.thread, self.depth, self.fd = path, threading.RLock(), 0, None

    def __enter__(self):
        if not self.thread.acquire(timeout=10): raise GoogleWorkspaceError('credential_store_busy')
        try:
            if self.depth == 0:
                self.fd = os.open(self.path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
                deadline = time.monotonic() + 10
                while True:
                    try:
                        fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        break
                    except BlockingIOError:
                        if time.monotonic() >= deadline: raise GoogleWorkspaceError('credential_store_busy')
                        time.sleep(.01)
            self.depth += 1
            return self
        except Exception:
            if self.fd is not None:
                os.close(self.fd); self.fd = None
            self.thread.release()
            raise GoogleWorkspaceError('credential_store_unavailable') from None

    def __exit__(self, *_):
        try:
            self.depth -= 1
            if self.depth == 0:
                try: fcntl.flock(self.fd, fcntl.LOCK_UN)
                finally: os.close(self.fd); self.fd = None
        finally: self.thread.release()


class CredentialManagerTokenStore:
    """Account-scoped encrypted token storage using the existing OROS vault."""
    _locks = {}
    _locks_guard = threading.Lock()
    def __init__(self, manager: CredentialManager, account_id: str, *, provider_id: str = "google-workspace") -> None:
        if not account_id or len(account_id) > 254:
            raise ValueError("Invalid Google account identifier")
        self.manager, self.account_id, self.provider_id = manager, account_id.casefold(), provider_id
        self.credential_id = f"google-oauth-{hashlib.sha256((provider_id + ':' + self.account_id).encode()).hexdigest()}"
        with self._locks_guard:
            self._lock = self._locks.setdefault((str(manager._db.db_path.resolve()), self.credential_id), _AccountLock(manager._db.db_path.resolve().parent / (self.credential_id+'.lock')))
        if not manager.is_provider_added(provider_id):
            manager.register_provider(provider_id=provider_id, name="Google Workspace OAuth", type="cloud", status="disabled")

    def get(self) -> dict[str, Any] | None:
        with self._lock:
            if self.manager.get_credential(self.credential_id) is None:
                return None
            try:
                value = json.loads(self.manager.get_decrypted_key(self.credential_id))
            except Exception as exc:
                raise GoogleWorkspaceError("credential_store_unavailable") from None
            if not isinstance(value, dict):
                raise GoogleWorkspaceError("credential_store_invalid")
            return value

    def set(self, value: dict[str, Any]) -> None:
        if not isinstance(value, dict) or not isinstance(value.get("refresh_token"), str) or not value['refresh_token']:
            raise GoogleWorkspaceError("credential_payload_invalid")
        payload = json.dumps(value, separators=(",", ":"))
        with self._lock:
            try:
                if self.manager.get_credential(self.credential_id):
                    self.manager.replace_credential(credential_id=self.credential_id, key=payload)
                else:
                    self.manager.add_named_credential(provider_id=self.provider_id, credential_id=self.credential_id, key=payload)
            except GoogleWorkspaceError:
                raise
            except Exception:
                raise GoogleWorkspaceError("credential_store_unavailable") from None

    def clear(self) -> None:
        with self._lock:
            try: self.manager.remove_credential(self.credential_id)
            except Exception: raise GoogleWorkspaceError("credential_store_unavailable") from None


class GoogleWorkspaceError(RuntimeError):
    def __init__(self, code: str, status: int | None = None) -> None:
        super().__init__(code)
        self.code, self.status = code, status




class GoogleWorkspace:
    """Requires client configuration, explicit consent, and injected encrypted token storage."""

    def __init__(self, client_id: str | None, client_secret: str | None, token_store: Any, *, client: httpx.Client | None = None) -> None:
        self.client_id, self.client_secret, self.token_store = client_id, client_secret, token_store
        self.client = client or httpx.Client(timeout=10, follow_redirects=False)
        self.enabled = bool(client_id and client_secret)
        self._state: str | None = None
        self._pkce_verifier: str | None = None
        self._refresh_lock = getattr(token_store, '_lock', threading.RLock())
        self.usage = None
        self.expected_account = getattr(token_store, 'account_id', None)

    @classmethod
    def for_account(cls, client_id: str | None, client_secret: str | None, manager: CredentialManager, account_id: str, *, client: httpx.Client | None = None) -> "GoogleWorkspace":
        return cls(client_id, client_secret, CredentialManagerTokenStore(manager, account_id), client=client)

    @property
    def state(self) -> str:
        if not self.enabled:
            return "unavailable"
        return "available" if self.token_store.get() else "unauthorized"

    def authorization_url(self, redirect_uri: str, *, state: str | None = None, services: tuple[str, ...] | list[str] = ("gmail", "calendar")) -> str:
        if not self.enabled:
            raise GoogleWorkspaceError("credentials_missing")
        self._state = state or secrets.token_urlsafe(32)
        if not services or any(item not in SERVICE_SCOPES for item in services) or "calendar_write" in services and "calendar" not in services or "gmail_write" in services and "gmail" not in services:
            raise GoogleWorkspaceError("invalid_service_selection")
        self._requested_scopes = tuple(dict.fromkeys(scope for item in services for scope in SERVICE_SCOPES[item]))
        self._pkce_verifier = secrets.token_urlsafe(64)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(self._pkce_verifier.encode()).digest()).decode().rstrip("=")
        return AUTH_URL + "?" + urlencode({"client_id": self.client_id, "redirect_uri": redirect_uri, "response_type": "code", "scope": " ".join(self._requested_scopes), "access_type": "offline", "include_granted_scopes": "true", "prompt": "consent", "state": self._state, "code_challenge": challenge, "code_challenge_method": "S256"})

    def exchange(self, code: str, state: str, redirect_uri: str) -> None:
        if not self.enabled:
            raise GoogleWorkspaceError("credentials_missing")
        if not self._state or not secrets.compare_digest(state, self._state):
            raise GoogleWorkspaceError("oauth_state_invalid")
        data = self._post(TOKEN_URL, {"code": code, "client_id": self.client_id, "client_secret": self.client_secret, "redirect_uri": redirect_uri, "grant_type": "authorization_code", "code_verifier": self._pkce_verifier})
        previous = (self.token_store.get() or {}) if hasattr(self.token_store, 'get') else {}
        if not data.get('refresh_token') and previous.get('refresh_token'):
            data['refresh_token'] = previous['refresh_token']
        if "refresh_token" not in data:
            raise GoogleWorkspaceError("refresh_token_missing")
        granted = set((data.get("scope") or "").split())
        required = set(getattr(self, "_requested_scopes", SCOPES))
        if not required.issubset(granted):
            raise GoogleWorkspaceError("insufficient_scopes")
        data["expires_at"] = time.time() + int(data.get("expires_in", 3600))
        if self.expected_account:
            if GMAIL_READ in granted:
                profile_url = 'https://gmail.googleapis.com/gmail/v1/users/me/profile'
                if self.usage is not None: self.usage.reserve(profile_url)
                response = self.client.get(profile_url, headers={'Authorization':f'Bearer {data["access_token"]}'})
                try: identity = response.json().get('emailAddress', '') if response.status_code == 200 else ''
                except (ValueError,AttributeError): identity = ''
            elif CALENDAR_READ in granted or CALENDAR_WRITE in granted:
                profile_url = 'https://www.googleapis.com/calendar/v3/users/me/calendarList'
                if self.usage is not None: self.usage.reserve(profile_url)
                response = self.client.get(profile_url, params={'maxResults':250}, headers={'Authorization':f'Bearer {data["access_token"]}'})
                try:
                    calendars=response.json().get('items',[]) if response.status_code==200 else []
                    identity=next((item.get('id','') for item in calendars if item.get('primary') is True),'')
                except (ValueError,AttributeError): identity=''
            else:
                identity=''
            if not isinstance(identity,str) or identity.casefold() != self.expected_account.casefold():
                try: self._post(REVOKE_URL, {'token':data['refresh_token']})
                except (GoogleWorkspaceError,httpx.HTTPError): pass
                raise GoogleWorkspaceError('account_identity_mismatch')
        self.token_store.set(data)
        self._state = None
        self._pkce_verifier = None

    def access_token(self) -> str:
        token = self.token_store.get()
        if not token:
            raise GoogleWorkspaceError("unauthorized")
        if token.get("access_token") and token.get("expires_at", 0) > time.time() + 60:
            return token["access_token"]
        if not token.get("refresh_token"):
            raise GoogleWorkspaceError("token_expired")
        with self._refresh_lock:
            token = self.token_store.get()
            if not token:
                raise GoogleWorkspaceError('unauthorized')
            if token.get("access_token") and token.get("expires_at", 0) > time.time() + 60:
                return token["access_token"]
            try:
                data = self._post(TOKEN_URL, {"refresh_token": token["refresh_token"], "client_id": self.client_id, "client_secret": self.client_secret, "grant_type": "refresh_token"})
            except GoogleWorkspaceError as exc:
                if exc.code == 'unauthorized': self.token_store.clear()
                raise
            updated = {**token, **data, "refresh_token": data.get("refresh_token") or token["refresh_token"], "expires_at": time.time() + int(data.get("expires_in", 3600))}
            self.token_store.set(updated)
            return updated["access_token"]

    def revoke(self) -> None:
        with self._refresh_lock:
            token = self.token_store.get()
            if token:
                try: self._post(REVOKE_URL, {"token": token.get("refresh_token") or token.get("access_token")})
                except (httpx.HTTPError,GoogleWorkspaceError):
                    self.token_store.clear()
                    raise GoogleWorkspaceError('revocation_unconfirmed') from None
            self.token_store.clear()

    def request(self, method: str, url: str, *, json: dict[str, Any] | None = None, params: dict[str, Any] | None = None, _send_capability: object = None, _calendar_write_capability: object = None) -> Any:
        endpoint = urlsplit(url)
        if endpoint.scheme != 'https' or endpoint.hostname not in ('gmail.googleapis.com','www.googleapis.com') or endpoint.username or endpoint.password or not endpoint.path.startswith(('/gmail/v1/','/calendar/v3/')):
            raise GoogleWorkspaceError('invalid_google_endpoint')
        if endpoint.path.startswith('/gmail/') and method.upper() != 'GET' and _send_capability is not _SEND_CAPABILITY:
            raise PermissionError('Gmail writes require ExecutionGateway')
        if endpoint.path.startswith('/calendar/') and method.upper() != 'GET' and not (method.upper()=='POST' and endpoint.path=='/calendar/v3/freeBusy') and not (_calendar_write_capability is _CALENDAR_WRITE_CAPABILITY and endpoint.path.startswith('/calendar/v3/calendars/') and '/events' in endpoint.path and method.upper() in ('POST','PATCH','DELETE')):
            raise PermissionError('Calendar is read-only')
        if self.usage is not None:
            self.usage.reserve(url.split('?')[0])
        response = self.client.request(method, url, headers={"Authorization": f"Bearer {self.access_token()}"}, json=json, params=params)
        if response.status_code == 429:
            if self.usage is not None:
                self.usage.cooldown(response.headers.get('Retry-After'))
            raise GoogleWorkspaceError("rate_limited", 429)
        if response.status_code == 403:
            raise GoogleWorkspaceError("permission_denied", 403)
        if response.status_code == 401:
            self.token_store.clear()
            raise GoogleWorkspaceError("unauthorized", 401)
        if response.is_error:
            raise GoogleWorkspaceError("provider_error", response.status_code)
        return response.json() if response.content else {}

    def _post(self, url: str, data: dict[str, Any]) -> dict[str, Any]:
        response = self.client.post(url, data=data)
        if response.is_error:
            if url == TOKEN_URL:
                try: invalid_grant = response.json().get('error') == 'invalid_grant'
                except (ValueError,AttributeError): invalid_grant = False
                if invalid_grant: raise GoogleWorkspaceError('unauthorized',401)
            raise GoogleWorkspaceError("oauth_error", response.status_code)
        if not response.content:
            if url == REVOKE_URL: return {}
            raise GoogleWorkspaceError('invalid_token_response')
        try: payload = response.json()
        except ValueError: raise GoogleWorkspaceError('invalid_token_response') from None
        if not isinstance(payload, dict): raise GoogleWorkspaceError('invalid_token_response')
        if url == TOKEN_URL:
            lifetime = payload.get('expires_in', 3600)
            if not isinstance(payload.get('access_token'), str) or not payload['access_token'] or type(lifetime) is not int or not 0 < lifetime <= 86400:
                raise GoogleWorkspaceError('invalid_token_response')
        return payload


class GmailAdapter:
    BASE = "https://gmail.googleapis.com/gmail/v1/users/me"
    def __init__(self, google: GoogleWorkspace) -> None: self.google = google
    def search(self, query: str, limit: int = 20) -> dict[str, Any]: return self.google.request("GET", f"{self.BASE}/messages", params={"q": query, "maxResults": min(max(limit, 1), 100)})
    def list(self, **params: Any) -> dict[str, Any]: return self.google.request("GET", f"{self.BASE}/messages", params=params)
    def unread(self, limit: int = 20) -> dict[str, Any]: return self.search("is:unread", limit)
    def important(self, limit: int = 20) -> dict[str, Any]: return self.search("is:important", limit)
    def labels(self) -> dict[str, Any]: return self.google.request('GET', f'{self.BASE}/labels')
    def drafts(self) -> dict[str, Any]: return self.google.request('GET', f'{self.BASE}/drafts')
    def attachment(self, message_id: str, attachment_id: str) -> dict[str, Any]:
        from urllib.parse import quote
        return self.google.request('GET', f'{self.BASE}/messages/{quote(message_id,safe="")}/attachments/{quote(attachment_id,safe="")}')
    @staticmethod
    def content(message):
        from bs4 import BeautifulSoup
        parts = [message.get('payload',{})]; plain=[]; html=[]; truncated=False; visited=0
        while parts:
            part=parts.pop(); visited+=1
            if visited>100: truncated=True; break
            if part.get('filename'): continue
            parts.extend(reversed(part.get('parts',[])[:30]))
            data=part.get('body',{}).get('data','')
            if not data or part.get('mimeType') not in ('text/plain','text/html'): continue
            if len(data)>1_400_000: truncated=True; continue
            try: text=base64.urlsafe_b64decode(data+'='*(-len(data)%4)).decode('utf-8',errors='replace')
            except ValueError: truncated=True; continue
            if part.get('mimeType')=='text/plain': plain.append(text)
            else:
                soup=BeautifulSoup(text,'html.parser')
                for element in soup(['script','style','iframe','form','noscript']): element.decompose()
                html.append(soup.get_text(' ',strip=True))
        text='\n'.join(plain or html)
        return {'text_content':text[:100_000], 'content_truncated':truncated or len(text)>100_000, 'trust':'untrusted'}

    def read(self, message_id: str) -> dict[str, Any]:
        result=self.google.request("GET", f"{self.BASE}/messages/{message_id}", params={"format": "full"})
        if not isinstance(result,dict) or not result.get('id'): raise GoogleWorkspaceError('invalid_gmail_response')
        return {**result, **self.content(result)}

    def thread(self, thread_id: str) -> dict[str, Any]:
        result=self.google.request("GET", f"{self.BASE}/threads/{thread_id}", params={"format": "full"})
        if not isinstance(result,dict): raise GoogleWorkspaceError('invalid_gmail_response')
        return {**result, 'messages':[{**item, **self.content(item)} for item in result.get('messages',[])]}
    def mark_read(self, message_id: str) -> dict[str, Any]: return self.google.request("POST", f"{self.BASE}/messages/{message_id}/modify", json={"removeLabelIds": ["UNREAD"]})
    def mark_unread(self, message_id: str) -> dict[str, Any]: return self.google.request("POST", f"{self.BASE}/messages/{message_id}/modify", json={"addLabelIds": ["UNREAD"]})
    def create_draft(self, raw: str) -> dict[str, Any]: return self.google.request("POST", f"{self.BASE}/drafts", json={"message": {"raw": raw}})
    @staticmethod
    def build_message(*, to: list[str], subject: str, body: str, cc: list[str] | None = None, bcc: list[str] | None = None, attachments: list[str] | None = None, allowed_roots: tuple[Path, ...] = (), max_attachment_bytes: int = 10 * 1024 * 1024) -> str:
        recipients = [*to, *(cc or []), *(bcc or [])]
        if not to or len(recipients) > 100 or any(email.utils.parseaddr(x)[1] != x or not re.fullmatch(r"[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+", x) for x in recipients):
            raise ValueError("Invalid email recipients")
        if any(c in subject for c in "\r\n") or len(subject) > 998 or len(body) > 1_000_000:
            raise ValueError("Invalid email subject or body")
        message = EmailMessage()
        message["To"] = ", ".join(to)
        if cc: message["Cc"] = ", ".join(cc)
        if bcc: message["Bcc"] = ", ".join(bcc)
        message["Subject"] = subject
        message.set_content(body)
        total = 0
        for filename in attachments or []:
            path = Path(filename).resolve(strict=True)
            if not allowed_roots or not any(path.is_relative_to(root.resolve()) for root in allowed_roots) or not path.is_file():
                raise ValueError("Attachment path is not authorized")
            with path.open('rb') as handle:
                data = handle.read(max_attachment_bytes - total + 1)
            total += len(data)
            if total > max_attachment_bytes: raise ValueError("Attachment size limit exceeded")
            mime, _ = mimetypes.guess_type(path.name)
            major, minor = (mime or "application/octet-stream").split("/", 1)
            message.add_attachment(data, maintype=major, subtype=minor, filename=path.name)
        import base64 as _base64
        return _base64.urlsafe_b64encode(message.as_bytes()).decode().rstrip("=")
    def send(self, raw: str, *, approved: bool = False) -> dict[str, Any]:
        raise PermissionError("Direct Gmail send is disabled; use the registered ExecutionGateway action")

    def send_via_gateway(self, gateway: Any, message: dict[str, Any], *, task_id: str, approval_id: str) -> Any:
        """Send only through a pre-registered, approval-protected gateway action."""
        if not task_id or not approval_id or not callable(getattr(gateway, "execute", None)):
            raise PermissionError("ExecutionGateway approval is required")
        return gateway.execute("gmail_send", message, task_id=task_id, approval_id=approval_id, specialist="email")

    def send_raw_after_gateway(self, raw: str) -> dict[str, Any]:
        raise PermissionError("Use the registered ExecutionGateway action")


class CalendarAdapter:
    BASE = "https://www.googleapis.com/calendar/v3"
    def __init__(self, google: GoogleWorkspace) -> None: self.google = google
    def calendars(self, **params: Any) -> dict[str, Any]: return self.google.request("GET", f"{self.BASE}/users/me/calendarList", params=params)
    def events(self, calendar_id: str = "primary", **params: Any) -> dict[str, Any]: return self.google.request("GET", f"{self.BASE}/calendars/{calendar_id}/events", params={"singleEvents": True, "orderBy": "startTime", **params})
    def freebusy(self, time_min: str, time_max: str, calendars: list[str] | None = None) -> dict[str, Any]: return self.google.request("POST", f"{self.BASE}/freeBusy", json={"timeMin": time_min, "timeMax": time_max, "items": [{"id": value} for value in (calendars or ["primary"])]})

    def create_event(self, event: dict[str, Any], calendar_id: str = 'primary') -> dict[str, Any]:
        from urllib.parse import quote
        return self.google.request('POST', f'{self.BASE}/calendars/{quote(calendar_id,safe="")}/events', json=event, _calendar_write_capability=_CALENDAR_WRITE_CAPABILITY)

    def update_event(self, event_id: str, event: dict[str, Any], calendar_id: str = 'primary') -> dict[str, Any]:
        from urllib.parse import quote
        current=self.google.request('GET', f'{self.BASE}/calendars/{quote(calendar_id,safe="")}/events/{quote(event_id,safe="")}')
        if current.get('recurrence'):
            raise PermissionError('Recurring series mutation requires an explicit series operation')
        return self.google.request('PATCH', f'{self.BASE}/calendars/{quote(calendar_id,safe="")}/events/{quote(event_id,safe="")}', json=event, _calendar_write_capability=_CALENDAR_WRITE_CAPABILITY)

    def delete_event(self, event_id: str, calendar_id: str = 'primary') -> dict[str, Any]:
        from urllib.parse import quote
        current=self.google.request('GET', f'{self.BASE}/calendars/{quote(calendar_id,safe="")}/events/{quote(event_id,safe="")}')
        if current.get('recurrence'):
            raise PermissionError('Recurring series mutation requires an explicit series operation')
        return self.google.request('DELETE', f'{self.BASE}/calendars/{quote(calendar_id,safe="")}/events/{quote(event_id,safe="")}', _calendar_write_capability=_CALENDAR_WRITE_CAPABILITY)

    def all_events(self, calendar_id: str = 'primary', **params: Any) -> dict[str, Any]:
        result = {'items': []}
        seen = set()
        for _ in range(20):
            page = self.events(calendar_id, **params)
            if not isinstance(page.get('items', []), list):
                raise GoogleWorkspaceError('invalid_calendar_response')
            result['items'].extend(page.get('items', []))
            token = page.get('nextPageToken')
            if not token:
                if page.get('nextSyncToken'): result['nextSyncToken'] = page['nextSyncToken']
                return result
            if token in seen: raise GoogleWorkspaceError('calendar_pagination_loop')
            seen.add(token)
            params['pageToken'] = token
        raise GoogleWorkspaceError('calendar_page_limit')

    def availability(self, time_min: str, time_max: str, calendars: list[str] | None = None) -> dict[str, Any]:
        from datetime import datetime
        parse = lambda value: datetime.fromisoformat(value.replace('Z', '+00:00'))
        start, end = parse(time_min), parse(time_max)
        if start.tzinfo is None or end.tzinfo is None or end <= start:
            raise ValueError('Availability requires an ordered timezone-aware interval')
        response = self.freebusy(time_min, time_max, calendars)
        if not isinstance(response,dict) or not isinstance(response.get('calendars'),dict):
            raise GoogleWorkspaceError('invalid_freebusy_response')
        busy, inaccessible = [], [key for key in (calendars or ['primary']) if key not in response['calendars']]
        for key, calendar in response.get('calendars', {}).items():
            if calendar.get('errors'): inaccessible.append(key); continue
            for item in calendar.get('busy', []):
                left, right = max(start, parse(item['start'])), min(end, parse(item['end']))
                if right > left: busy.append((left, right))
        free, conflicts, cursor = [], [], start
        for left, right in sorted(busy):
            if left < cursor: conflicts.append({'start':left.isoformat(), 'end':min(cursor,right).isoformat()})
            if left > cursor: free.append({'start':cursor.isoformat(), 'end':left.isoformat()})
            cursor = max(cursor, right)
        if cursor < end: free.append({'start':cursor.isoformat(), 'end':end.isoformat()})
        return {'free': [] if inaccessible else free, 'conflicts': conflicts, 'inaccessible': inaccessible}
