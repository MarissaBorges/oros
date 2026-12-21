import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'backend.settings')
os.environ.setdefault('DJANGO_SECRET_KEY', 'test-only-google')
import django
django.setup()
from django.test import RequestFactory
from backend.integrations import google_flows as flows
from backend.integrations.google_workspace import GoogleWorkspaceError
from backend.infrastructure.persistence.database import SQLiteDatabase, MigrationRunner
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.autonomy.permissions import ApprovalManager, PermissionManager
from backend.autonomy.proactivity import EvidenceTracker
from backend.config.config_manager import ConfigManager
from backend.core.policy_manager import PolicyManager
from backend.infrastructure.persistence.repositories.evidence import SQLiteEvidenceRepository
from backend.infrastructure.persistence.repositories.execution_logs import SQLiteExecutionLogRepository
from backend.security.execution_gateway import ExecutionGateway


def test_callback_atomic_session_expiration_and_replay(tmp_path, monkeypatch):
    states = flows.OAuthStates(SQLiteDatabase(tmp_path/'test.sqlite'))
    monkeypatch.setattr(flows, '_services', lambda: (None, states))
    accepted = []
    class Google:
        def exchange(self, code, state, redirect): accepted.append(code)
    monkeypatch.setattr(flows, 'service', lambda *args: Google())
    import hashlib
    binding = hashlib.sha256(b'cookie').hexdigest()
    state = states.put(binding, {'account':'a', 'verifier':'pkce', 'redirect':'http://localhost:8000/api/google/callback'})
    def invoke(cookie='cookie'):
        request = RequestFactory().get('/api/google/callback', {'state':state, 'code':'mock-code'})
        request.COOKIES['oros_google_session'] = cookie
        return flows.callback(request).status_code
    assert invoke('wrong') == 400
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: invoke(), range(2)))
    assert sorted(results) == [200,400] and accepted == ['mock-code']
    expired = states.put(binding, {})
    with states.db.transaction() as conn: conn.execute('UPDATE google_oauth_states SET expires=0')
    with pytest.raises(GoogleWorkspaceError): states.consume(binding, expired)


def test_real_gateway_binds_account_mime_and_attachments(tmp_path, monkeypatch):
    db = SQLiteDatabase(tmp_path/'gateway.sqlite'); MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    config = ConfigManager(legacy_json_path=None); config.load()
    logs = SQLiteExecutionLogRepository(db)
    approvals = ApprovalManager(db)
    gateway = ExecutionGateway(PermissionManager(PolicyManager(config)), approvals, EvidenceTracker(SQLiteEvidenceRepository(db), logs), logs)
    calls=[]
    monkeypatch.setattr(flows, 'service', lambda *args: SimpleNamespace(request=lambda *a, **k: calls.append(k) or {'id':'confirmed'}))
    flows.register_gmail_send(gateway, None)
    args = flows.prepare_send('account', to=['one@example.org'], subject='subject', body='body')
    result = gateway.execute('gmail_send', args, task_id='test')
    assert result.status == 'awaiting_approval' and not calls
    approvals.approve(result.approval_id, approved_by='human')
    changed = flows.prepare_send('account', to=['other@example.org'], subject='subject', body='body')
    assert gateway.execute('gmail_send', changed, task_id='test', approval_id=result.approval_id).status == 'awaiting_approval'
    changed_body = flows.prepare_send('account', to=['one@example.org'], subject='subject', body='changed')
    assert gateway.execute('gmail_send', changed_body, task_id='test', approval_id=result.approval_id).status == 'awaiting_approval'
    assert not calls
    result = gateway.execute('gmail_send', args, task_id='test', approval_id=result.approval_id)
    assert result.status == 'completed' and len(calls)==1
    assert gateway.execute('gmail_send', args, task_id='test', approval_id=result.approval_id).status == 'awaiting_approval'
    attachment = tmp_path / 'attachment.txt'
    attachment.write_text('approved bytes')
    attached = flows.prepare_send('account', to=['one@example.org'], subject='subject', body='body', attachments=[str(attachment)], allowed_roots=(tmp_path,))
    pending = gateway.execute('gmail_send', attached, task_id='attached')
    approvals.approve(pending.approval_id, approved_by='human')
    attachment.write_text('changed bytes')
    modified = flows.prepare_send('account', to=['one@example.org'], subject='subject', body='body', attachments=[str(attachment)], allowed_roots=(tmp_path,))
    assert gateway.execute('gmail_send', modified, task_id='attached', approval_id=pending.approval_id).status == 'awaiting_approval'
    import httpx
    def timeout(*a, **kw): raise httpx.ReadTimeout('private transport data')
    monkeypatch.setattr(flows, 'service', lambda *args: SimpleNamespace(request=timeout))
    unknown = gateway.execute('gmail_send', attached, task_id='attached', approval_id=pending.approval_id)
    assert unknown.verification_status == 'indeterminate'
    assert 'private transport data' not in str(unknown)


def test_pkce_exchange_scopes_and_no_direct_send():
    from backend.integrations.google_workspace import GoogleWorkspace, SCOPES
    import httpx
    from urllib.parse import parse_qs, urlsplit
    class Store:
        value=None
        def set(self, value): self.value=value
    store=Store(); requests=[]
    def transport(request):
        requests.append(request)
        return httpx.Response(200, json={'access_token':'mock-access','refresh_token':'mock-refresh','scope':' '.join(SCOPES),'expires_in':3600})
    google=GoogleWorkspace('id','secret',store,client=httpx.Client(transport=httpx.MockTransport(transport)))
    url=google.authorization_url('http://localhost:8000/api/google/callback')
    params=parse_qs(urlsplit(url).query)
    assert params['code_challenge_method']==['S256']
    google.exchange('mock-code', params['state'][0], 'http://localhost:8000/api/google/callback')
    assert b'code_verifier=' in requests[0].content and store.value['expires_at']>time.time()
    with pytest.raises(PermissionError): google.request('POST', 'https://gmail.googleapis.com/gmail/v1/users/me/messages/send')


def test_connect_csrf_and_denied_callback(tmp_path, monkeypatch):
    from django.test import Client
    client=Client(enforce_csrf_checks=True)
    response=client.post('/api/google/connect', data=json.dumps({'account':'a'}), content_type='application/json')
    assert response.status_code==403
    states=flows.OAuthStates(SQLiteDatabase(tmp_path/'states.sqlite'))
    monkeypatch.setattr(flows,'_services',lambda:(None,states))
    import hashlib
    state=states.put(hashlib.sha256(b'cookie').hexdigest(),{'account':'a'})
    request=RequestFactory().get('/api/google/callback',{'state':state,'error':'access_denied'})
    request.COOKIES['oros_google_session']='cookie'
    assert flows.callback(request).status_code==400
    with pytest.raises(GoogleWorkspaceError): states.consume(hashlib.sha256(b'cookie').hexdigest(),state)


def test_connect_callback_full_mocked_exchange(tmp_path, monkeypatch):
    import httpx
    from backend.integrations.google_workspace import GoogleWorkspace, SCOPES
    from urllib.parse import parse_qs, urlsplit
    states=flows.OAuthStates(SQLiteDatabase(tmp_path/'flow.sqlite'))
    monkeypatch.setattr(flows,'_services',lambda:(None,states))
    class Store:
        value=None
        def set(self,value): self.value=value
    store=Store(); exchanges=[]
    def transport(request):
        exchanges.append(request)
        return httpx.Response(200,json={'access_token':'fixture-access','refresh_token':'fixture-refresh','scope':' '.join(SCOPES),'expires_in':3600})
    monkeypatch.setattr(flows,'service',lambda *a:GoogleWorkspace('id','secret',store,client=httpx.Client(transport=httpx.MockTransport(transport))))
    request=RequestFactory().post('/api/google/connect',data=json.dumps({'account':'account'}),content_type='application/json',HTTP_HOST='localhost:8000',REMOTE_ADDR='127.0.0.1')
    request._dont_enforce_csrf_checks=True
    response=flows.connect(request)
    assert response.status_code==200
    params=parse_qs(urlsplit(json.loads(response.content)['url']).query)
    callback=RequestFactory().get('/api/google/callback',{'state':params['state'][0],'code':'fixture-code'})
    callback.COOKIES['oros_google_session']=response.cookies['oros_google_session'].value
    result=flows.callback(callback)
    assert result.status_code==200 and store.value['refresh_token']=='fixture-refresh'
    assert 'fixture-access' not in result.content.decode() and len(exchanges)==1
    assert flows.callback(callback).status_code==400


def test_configuration_does_not_return_tokens_and_disconnects(monkeypatch):
    monkeypatch.setattr(flows,'_services',lambda:(None,None))
    cleared=[]
    google=SimpleNamespace(state='available',enabled=True,token_store=SimpleNamespace(get=lambda:{'access_token':'private','scope':'scope','expires_at':123}),revoke=lambda:cleared.append(True))
    monkeypatch.setattr(flows,'service',lambda *a:google)
    request=RequestFactory().get('/api/google/config',{'account':'test'},REMOTE_ADDR='127.0.0.1')
    result=flows.configuration(request)
    assert result.status_code==200 and b'private' not in result.content
    request=RequestFactory().delete('/api/google/config?account=test',REMOTE_ADDR='127.0.0.1')
    request._dont_enforce_csrf_checks=True
    assert flows.configuration(request).status_code==200 and cleared==[True]


def test_event_runner_google_readonly_payload(tmp_path, monkeypatch):
    from backend.app.bootstrap import create_application
    from backend.contracts.event_execution import EventModule
    from backend.contracts.event_triggers import EventActivation
    monkeypatch.setenv('OROS_GOOGLE_ACCOUNT','test@example.org')
    monkeypatch.setattr(flows,'_services',lambda:(None,None))
    requests=[]
    def request(method,url,**kw):
        requests.append((method,url,kw))
        if url.endswith('/messages'): return {'messages':[{'id':'m'}]}
        if url.endswith('/messages/m'): return {'id':'m','payload':{'headers':[{'name':'Subject','value':'fixture'}]}}
        return {'items':[{'id':'event','start':{'date':'2026-12-21'}}]}
    monkeypatch.setattr(flows,'service',lambda *args:SimpleNamespace(state='available',request=request))
    app=create_application(db_path=tmp_path/'app.sqlite', log_dir=tmp_path/'logs',legacy_json_path=None,auto_start=False)
    activation=EventActivation(activation_id='fixture',event_id='cheguei',trigger_id='fixture',source='manual',conditions={'passed':True,'checks':{}},trace_id='fixture')
    for name,key in [('email','messages'),('calendar','events')]:
        result=app.event_runner._execute_module(EventModule(id=name),activation,'fixture')
        assert result.status=='completed' and result.data[key] and result.sources[0]['type']=='google_workspace'
    assert all(method=='GET' for method,_,_ in requests)


@pytest.mark.parametrize('operation,payload',[
    ('mark_read',{'id':'m'}),('mark_unread',{'id':'m'}),('archive',{'id':'m'}),
    ('create_label',{'name':'Project'}),('update_label',{'id':'label','name':'Updated'}),('delete_label',{'id':'label'}),
    ('create_draft',{'message':{'to':['user@example.org'],'subject':'fixture','body':'fixture'}}),
    ('update_draft',{'id':'draft','message':{'to':['user@example.org'],'subject':'fixture','body':'fixture'}})])
def test_remaining_gmail_mutations_require_exact_approval(tmp_path,monkeypatch,operation,payload):
    db=SQLiteDatabase(tmp_path/'test.sqlite'); MigrationRunner(db,ALL_MIGRATIONS).apply_pending()
    config=ConfigManager(legacy_json_path=None); config.load()
    logs=SQLiteExecutionLogRepository(db); approvals=ApprovalManager(db)
    gateway=ExecutionGateway(PermissionManager(PolicyManager(config)),approvals,EvidenceTracker(SQLiteEvidenceRepository(db),logs),logs)
    calls=[]
    monkeypatch.setattr(flows,'service',lambda *a:SimpleNamespace(request=lambda *a,**kw:calls.append((a,kw)) or {'id':'ok'}))
    flows.register_gmail_writes(gateway,None)
    args={'account':'test','operation':operation,'payload':json.dumps(payload)}
    pending=gateway.execute('gmail_write',args,task_id='fixture')
    assert pending.status=='awaiting_approval' and not calls
    approvals.approve(pending.approval_id,approved_by='human')
    assert gateway.execute('gmail_write',args,task_id='fixture',approval_id=pending.approval_id).status=='completed'
    assert len(calls)==1


def test_reply_and_forward_preparation():
    original={'threadId':'abc123','payload':{'headers':[{'name':'Subject','value':'Original'},{'name':'Message-ID','value':'<id@example.org>'}]}}
    prepared=flows.prepare_reply('account',original,to=['recipient@example.org'],body='Explicit reply')
    payload=json.loads(prepared['message'])
    assert payload['thread_id']=='abc123' and payload['subject']=='Re: Original'
    forwarded=flows.prepare_forward('account',to=['recipient@example.org'],subject='Original',body='Explicit forward')
    assert json.loads(forwarded['message'])['subject']=='Fwd: Original'


def test_event_runner_newsletter_and_weather_contracts(tmp_path,monkeypatch):
    from backend.app.bootstrap import create_application
    from backend.contracts.event_execution import EventModule
    from backend.contracts.event_triggers import EventActivation
    from backend.contracts.integrations import NewsItem
    import backend.user_prefs as prefs
    monkeypatch.setattr(prefs,'load_user_preferences',lambda:{'weatherLatitude':'-23','weatherLongitude':'-46'})
    app=create_application(db_path=tmp_path/'app.sqlite',log_dir=tmp_path/'logs',legacy_json_path=None,auto_start=False)
    activation=EventActivation(activation_id='fixture',event_id='cheguei',trigger_id='fixture',source='manual',conditions={'passed':True,'checks':{}},trace_id='fixture')
    app.event_runner.rss_source=SimpleNamespace(collect=lambda *a,**kw:([],True,[]))
    monkeypatch.setattr(flows,'collect_news_readonly',lambda *a:[NewsItem(id='edition',title='Newsletter fixture headline',source='The News',url='https://example.org/story',newsletter_id='email1')])
    result=app.event_runner._execute_module(EventModule(id='news'),activation,'fixture')
    assert result.status=='completed' and result.data['items'][0]['newsletter_id']=='email1'
    assert 'published_at' not in result.data['items'][0]
    app.event_runner.weather_source=SimpleNamespace(forecast=lambda *a:{'state':'stale','cached':True,'collected_at':'2026-12-21T10:00:00Z','current':{'temperature_2m':24}})
    result=app.event_runner._execute_module(EventModule(id='weather'),activation,'fixture')
    assert result.cache_hit and result.availability=='stale' and result.data['current']['temperature_2m']==24


def test_prepared_draft_with_attachment_uses_approval(tmp_path,monkeypatch):
    db=SQLiteDatabase(tmp_path/'test.sqlite'); MigrationRunner(db,ALL_MIGRATIONS).apply_pending()
    config=ConfigManager(legacy_json_path=None); config.load(); logs=SQLiteExecutionLogRepository(db); approvals=ApprovalManager(db)
    gateway=ExecutionGateway(PermissionManager(PolicyManager(config)),approvals,EvidenceTracker(SQLiteEvidenceRepository(db),logs),logs)
    calls=[]
    monkeypatch.setattr(flows,'service',lambda *a:SimpleNamespace(request=lambda *a,**kw:calls.append((a,kw)) or {'id':'draft'}))
    flows.register_gmail_send(gateway,None)
    attachment=tmp_path/'fixture.txt'; attachment.write_text('approved bytes')
    args=flows.prepare_send('account',to=['recipient@example.org'],subject='Draft',body='Body',attachments=[str(attachment)],allowed_roots=(tmp_path,))
    result=gateway.execute('gmail_create_draft',args,task_id='draft')
    assert result.status=='awaiting_approval' and not calls
    approvals.approve(result.approval_id,approved_by='human')
    assert gateway.execute('gmail_create_draft',args,task_id='draft',approval_id=result.approval_id).status=='completed'
    assert calls[0][0][1].endswith('/drafts') and 'message' in calls[0][1]['json']


def test_callback_real_vault_status_and_disconnect_with_google_mock(tmp_path,monkeypatch):
    monkeypatch.delenv('OROS_MASTER_KEY',raising=False)
    import httpx
    import hashlib
    from backend.intelligence.credentials.manager import CredentialManager
    from backend.integrations.google_workspace import GoogleWorkspace,SCOPES
    db=SQLiteDatabase(tmp_path/'oauth.sqlite'); MigrationRunner(db,ALL_MIGRATIONS).apply_pending()
    manager=CredentialManager(db); states=flows.OAuthStates(db)
    monkeypatch.setattr(flows,'_services',lambda:(manager,states))
    account='fixture@example.org'; calls=[]
    def transport(request):
        calls.append(request.url.path)
        if request.url.path.endswith('/token'): return httpx.Response(200,json={'access_token':'fixture-access','refresh_token':'fixture-refresh','scope':' '.join(SCOPES),'expires_in':3600})
        if request.url.path.endswith('/profile'): return httpx.Response(200,json={'emailAddress':account})
        return httpx.Response(200)
    client=httpx.Client(transport=httpx.MockTransport(transport))
    monkeypatch.setattr(flows,'service',lambda mgr,acc:GoogleWorkspace.for_account('fixture-client','fixture-secret',mgr,acc,client=client))
    state=states.put(hashlib.sha256(b'cookie').hexdigest(),{'account':account,'verifier':'fixture-pkce','redirect':'http://localhost:8000/api/google/callback'})
    callback=RequestFactory().get('/api/google/callback',{'state':state,'code':'fixture-code'}); callback.COOKIES['oros_google_session']='cookie'
    assert flows.callback(callback).status_code==200
    google=flows.service(manager,account)
    assert google.token_store.get()['refresh_token']=='fixture-refresh'
    record=manager.get_credential(google.token_store.credential_id)
    assert 'fixture-refresh' not in record.encrypted_key
    assert db.db_path.with_suffix('.master-key').stat().st_mode & 0o077 == 0
    request=RequestFactory().get('/api/google/config',{'account':account},REMOTE_ADDR='127.0.0.1')
    response=flows.configuration(request)
    assert response.status_code==200 and 'fixture-refresh' not in response.content.decode()
    request=RequestFactory().delete('/api/google/config?account='+account,REMOTE_ADDR='127.0.0.1'); request._dont_enforce_csrf_checks=True
    assert flows.configuration(request).status_code==200 and google.token_store.get() is None
    assert calls==['/token','/gmail/v1/users/me/profile','/revoke']


def test_pkce_state_payload_not_persisted_in_plaintext(tmp_path):
    db=SQLiteDatabase(tmp_path/'states.sqlite'); states=flows.OAuthStates(db)
    state=states.put('session',{'verifier':'private-pkce-fixture','account':'fixture@example.org'})
    with db.connect() as connection:
        stored=connection.execute('SELECT payload FROM google_oauth_states WHERE state=?',(state,)).fetchone()[0]
    assert 'private-pkce-fixture' not in stored and 'fixture@example.org' not in stored
    assert states.consume('session',state)['verifier']=='private-pkce-fixture'
