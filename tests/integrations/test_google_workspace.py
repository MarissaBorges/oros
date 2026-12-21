import pytest

from backend.integrations.google_workspace import CalendarAdapter, CredentialManagerTokenStore, GmailAdapter, GoogleWorkspace, GoogleWorkspaceError
from backend.infrastructure.persistence.database import SQLiteDatabase
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.intelligence.credentials.manager import CredentialManager


class Store:
    def __init__(self, value=None): self.value = value
    def get(self): return self.value
    def set(self, value): self.value = value
    def clear(self): self.value = None


class Response:
    status_code = 200
    is_error = False
    content = b"{}"
    def json(self): return {"items": []}


class Client:
    def __init__(self): self.calls = []
    def request(self, *args, **kwargs): self.calls.append((args, kwargs)); return Response()
    def post(self, *args, **kwargs): self.calls.append((args, kwargs)); return Response()


def test_disabled_and_oauth_state_and_scopes():
    store, client = Store(), Client()
    google = GoogleWorkspace(None, None, store, client=client)
    assert google.state == "unavailable"
    with pytest.raises(GoogleWorkspaceError): google.authorization_url("http://localhost/callback")
    google = GoogleWorkspace("id", "secret", store, client=client)
    url = google.authorization_url("http://localhost/callback")
    assert "gmail.readonly" in url and "calendar.readonly" in url
    with pytest.raises(GoogleWorkspaceError): google.exchange("code", "wrong", "http://localhost/callback")


def test_gmail_calendar_adapter_and_send_guard():
    client = Client()
    google = GoogleWorkspace("id", "secret", Store({"access_token": "test", "expires_at": 9999999999}), client=client)
    assert GmailAdapter(google).search("is:unread")["items"] == []
    assert CalendarAdapter(google).events()["items"] == []
    with pytest.raises(PermissionError): GmailAdapter(google).send("raw")
    assert len(client.calls) == 2


def test_permission_and_rate_limit_errors():
    class ErrorClient(Client):
        def request(self, *args, **kwargs):
            response = Response(); response.status_code = 429; response.is_error = True
            return response
    google = GoogleWorkspace("id", "secret", Store({"access_token": "x", "expires_at": 9999999999}), client=ErrorClient())
    with pytest.raises(GoogleWorkspaceError, match="rate_limited"):
        google.request("GET", "https://gmail.googleapis.com/gmail/v1/users/me/messages")


def test_real_credential_manager_encrypts_isolates_updates_and_removes(tmp_path):
    db = SQLiteDatabase(tmp_path / "credentials.sqlite")
    for migration in ALL_MIGRATIONS:
        with db.transaction() as conn: migration.apply(conn)
    manager = CredentialManager(db, master_key=b"x" * 32)
    first = CredentialManagerTokenStore(manager, "one@example.org")
    second = CredentialManagerTokenStore(manager, "two@example.org")
    first.set({"access_token": "access-secret", "refresh_token": "refresh-secret", "scope": "mail.read", "expires_at": 12})
    second.set({"access_token": "other-access", "refresh_token": "other-refresh", "scope": "calendar.read", "expires_at": 34})
    record = manager.get_credential(first.credential_id)
    assert record and "access-secret" not in record.encrypted_key and "refresh-secret" not in record.encrypted_key
    assert first.get()["scope"] == "mail.read" and second.get()["scope"] == "calendar.read"
    first.set({"access_token": "rotated-access", "refresh_token": "refresh-secret", "scope": "mail.read", "expires_at": 56})
    assert first.get()["access_token"] == "rotated-access"
    first.clear()
    assert first.get() is None and second.get()["refresh_token"] == "other-refresh"


def test_store_fails_closed_and_refresh_preserves_refresh_token(tmp_path):
    db = SQLiteDatabase(tmp_path / "credentials.sqlite")
    for migration in ALL_MIGRATIONS:
        with db.transaction() as conn: migration.apply(conn)
    manager = CredentialManager(db, master_key=b"y" * 32)
    store = CredentialManagerTokenStore(manager, "refresh@example.org")
    store.set({"access_token": "old", "refresh_token": "keep", "expires_at": 0, "scope": "scope"})
    class RefreshClient(Client):
        def post(self, url, data):
            response = Response(); response.json = lambda: {"access_token": "new", "expires_in": 3600}; return response
    google = GoogleWorkspace("id", "secret", store, client=RefreshClient())
    assert google.access_token() == "new" and store.get()["refresh_token"] == "keep"
    broken = CredentialManagerTokenStore(CredentialManager(db, master_key=b"z" * 32), "refresh@example.org")
    with pytest.raises(GoogleWorkspaceError, match="credential_store_unavailable"):
        broken.get()


def test_mime_builder_validates_headers_recipients_and_attachment_roots(tmp_path):
    from backend.integrations.google_workspace import GmailAdapter
    from email import message_from_bytes
    import base64
    attachment = tmp_path / "safe.txt"
    attachment.write_text("fixture")
    raw = GmailAdapter.build_message(to=["user@example.org"], cc=["copy@example.org"], subject="Hello", body="Body", attachments=[str(attachment)], allowed_roots=(tmp_path,))
    msg = message_from_bytes(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
    assert msg["To"] == "user@example.org" and msg["Subject"] == "Hello"
    with pytest.raises(ValueError): GmailAdapter.build_message(to=["bad"], subject="x", body="y")
    with pytest.raises(ValueError): GmailAdapter.build_message(to=["user@example.org"], subject="bad\r\nBcc:x@y.z", body="y")
    with pytest.raises(ValueError): GmailAdapter.build_message(to=["user@example.org"], subject="x", body="y", attachments=[str(attachment)])


def test_calendar_pagination_and_availability():
    from types import SimpleNamespace
    pages=iter([{'items':[{'id':'all-day','start':{'date':'2026-12-21'}}],'nextPageToken':'page2'},{'items':[{'id':'recurring','recurringEventId':'series'}],'nextSyncToken':'sync'}])
    calendar=CalendarAdapter(SimpleNamespace(request=lambda *a,**kw:next(pages)))
    result=calendar.all_events(timeMin='2026-12-21T00:00:00Z')
    assert len(result['items'])==2 and result['nextSyncToken']=='sync'
    calendar=CalendarAdapter(SimpleNamespace(request=lambda *a,**kw:{'calendars':{'a':{'busy':[{'start':'2026-12-21T10:00:00Z','end':'2026-12-21T11:00:00Z'}]}}}))
    availability=calendar.availability('2026-12-21T09:00:00Z','2026-12-21T12:00:00Z',calendars=['a'])
    assert len(availability['free'])==2


def test_refresh_shared_between_instances_and_empty_revocation_response(tmp_path):
    import httpx
    import time
    from concurrent.futures import ThreadPoolExecutor
    db=SQLiteDatabase(tmp_path/'test.sqlite')
    for migration in ALL_MIGRATIONS:
        with db.transaction() as c: migration.apply(c)
    manager=CredentialManager(db,master_key=b't'*32)
    store=CredentialManagerTokenStore(manager,'thread@example.org')
    store.set({'access_token':'old','refresh_token':'retained','expires_at':0,'scope':'scope'})
    calls=[]
    def transport(request):
        calls.append(request.url.path)
        if request.url.path.endswith('/revoke'): return httpx.Response(200)
        time.sleep(.02)
        return httpx.Response(200,json={'access_token':'new','expires_in':3600})
    client=httpx.Client(transport=httpx.MockTransport(transport))
    services=[GoogleWorkspace.for_account('id','secret',manager,'thread@example.org',client=client) for _ in range(8)]
    with ThreadPoolExecutor(8) as pool: assert list(pool.map(lambda service:service.access_token(),services))==['new']*8
    assert calls==['/token'] and store.get()['refresh_token']=='retained'
    services[0].revoke()
    assert store.get() is None and calls==['/token','/revoke']


def test_oauth_account_identity_verified_before_persistence(tmp_path):
    import httpx
    from urllib.parse import parse_qs,urlsplit
    db=SQLiteDatabase(tmp_path/'test.sqlite')
    for migration in ALL_MIGRATIONS:
        with db.transaction() as c: migration.apply(c)
    manager=CredentialManager(db,master_key=b'i'*32)
    def transport(request):
        if request.url.path.endswith('/token'): return httpx.Response(200,json={'access_token':'a','refresh_token':'r','scope':' '.join(__import__('backend.integrations.google_workspace',fromlist=['SCOPES']).SCOPES),'expires_in':3600})
        if request.url.path.endswith('/profile'): return httpx.Response(200,json={'emailAddress':'other@example.org'})
        return httpx.Response(200)
    google=GoogleWorkspace.for_account('id','secret',manager,'expected@example.org',client=httpx.Client(transport=httpx.MockTransport(transport)))
    params=parse_qs(urlsplit(google.authorization_url('http://localhost/callback')).query)
    with pytest.raises(GoogleWorkspaceError,match='account_identity_mismatch'): google.exchange('code',params['state'][0],'http://localhost/callback')
    assert google.token_store.get() is None


def test_bearer_tokens_never_sent_to_unapproved_hosts():
    client=Client(); google=GoogleWorkspace('id','secret',Store({'access_token':'private','expires_at':9999999999}),client=client)
    with pytest.raises(GoogleWorkspaceError,match='invalid_google_endpoint'): google.request('GET','https://example.org/')
    with pytest.raises(PermissionError): google.request('POST','https://www.googleapis.com/calendar/v3/calendars/primary/events')
    assert not client.calls


def test_missing_calendar_never_claims_free_time():
    from types import SimpleNamespace
    calendar=CalendarAdapter(SimpleNamespace(request=lambda *a,**kw:{'calendars':{}}))
    result=calendar.availability('2026-12-21T09:00:00Z','2026-12-21T12:00:00Z')
    assert result['free']==[] and result['inaccessible']==['primary']


def test_invalid_grant_and_failed_remote_revocation_remove_local_tokens():
    import httpx
    store=Store({'access_token':'expired','refresh_token':'fixture-refresh','expires_at':0})
    client=httpx.Client(transport=httpx.MockTransport(lambda request:httpx.Response(400,json={'error':'invalid_grant'})))
    google=GoogleWorkspace('id','secret',store,client=client)
    with pytest.raises(GoogleWorkspaceError,match='unauthorized'): google.access_token()
    assert store.get() is None
    store.set({'access_token':'fixture','refresh_token':'fixture-refresh'})
    with pytest.raises(GoogleWorkspaceError,match='revocation_unconfirmed'): google.revoke()
    assert store.get() is None


def test_insufficient_oauth_scopes_do_not_persist_tokens():
    import httpx
    from urllib.parse import parse_qs,urlsplit
    store=Store()
    client=httpx.Client(transport=httpx.MockTransport(lambda request:httpx.Response(200,json={'access_token':'fixture','refresh_token':'fixture-refresh','scope':'scope','expires_in':3600})))
    google=GoogleWorkspace('id','secret',store,client=client)
    state=parse_qs(urlsplit(google.authorization_url('http://localhost/callback')).query)['state'][0]
    with pytest.raises(GoogleWorkspaceError,match='insufficient_scopes'): google.exchange('code',state,'http://localhost/callback')
    assert store.get() is None


def _refresh_process(database, count, results):
    import httpx
    import time
    manager=CredentialManager(SQLiteDatabase(database),master_key=b'p'*32)
    def transport(request):
        with count.get_lock(): count.value+=1
        time.sleep(.05)
        return httpx.Response(200,json={'access_token':'process-fixture','expires_in':3600})
    service=GoogleWorkspace.for_account('id','secret',manager,'process@example.org',client=httpx.Client(transport=httpx.MockTransport(transport)))
    results.put(service.access_token())


def test_refresh_serializes_across_local_processes(tmp_path):
    import multiprocessing
    db=SQLiteDatabase(tmp_path/'process.sqlite')
    for migration in ALL_MIGRATIONS:
        with db.transaction() as connection: migration.apply(connection)
    store=CredentialManagerTokenStore(CredentialManager(db,master_key=b'p'*32),'process@example.org')
    store.set({'access_token':'old','refresh_token':'refresh','expires_at':0})
    context=multiprocessing.get_context('fork'); count=context.Value('i',0); results=context.Queue()
    processes=[context.Process(target=_refresh_process,args=(db.db_path,count,results)) for _ in range(3)]
    for process in processes: process.start()
    for process in processes: process.join(10); assert process.exitcode==0
    assert [results.get(timeout=1) for _ in processes]==['process-fixture']*3 and count.value==1


def test_oauth_bundle_is_not_resolved_as_an_inference_api_key(tmp_path):
    db=SQLiteDatabase(tmp_path/'test.sqlite')
    for migration in ALL_MIGRATIONS:
        with db.transaction() as c: migration.apply(c)
    manager=CredentialManager(db,master_key=b'a'*32)
    store=CredentialManagerTokenStore(manager,'isolation@example.org')
    store.set({'access_token':'fixture-private','refresh_token':'fixture-refresh'})
    assert manager.active_keys_for_provider('google-workspace')==[]
    assert store.get()['refresh_token']=='fixture-refresh'


def test_email_body_decoding_is_deterministic_and_does_not_process_attachments():
    import base64
    payload={'parts':[{'mimeType':'text/html','body':{'data':base64.urlsafe_b64encode(b'<script>bad()</script><p>Visible text</p><img src="https://tracker.invalid/pixel">').decode()}},{'mimeType':'text/plain','filename':'untrusted.txt','body':{'data':base64.urlsafe_b64encode(b'Attachment must not be processed').decode()}}]}
    content=GmailAdapter.content({'payload':payload})
    assert content['text_content']=='Visible text' and content['trust']=='untrusted' and not content['content_truncated']
