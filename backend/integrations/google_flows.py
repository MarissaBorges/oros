"""Google callback and approved Gmail execution on existing OROS services."""
import hashlib
import json
import os
import secrets
import time
from datetime import datetime, timedelta, timezone

import httpx
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods

from backend.integrations.google_workspace import GoogleWorkspace, GmailAdapter, GoogleWorkspaceError, _SEND_CAPABILITY
from backend.security.execution_gateway import RegisteredAction, ActionOutcome
from backend.contracts.policies import PermissionLevel
from backend.intelligence.credentials.crypto import encrypt_secret, decrypt_secret, load_master_key


class OAuthStates:
    def __init__(self, db):
        self.db = db
        with db.transaction() as conn:
            conn.execute('CREATE TABLE IF NOT EXISTS google_oauth_states (state TEXT PRIMARY KEY, session TEXT NOT NULL, expires REAL NOT NULL, payload TEXT NOT NULL)')

    def put(self, session, payload):
        state = secrets.token_urlsafe(32)
        sealed = encrypt_secret(json.dumps(payload), master_key=load_master_key(self.db.db_path.with_suffix('.master-key')))
        with self.db.transaction() as conn:
            conn.execute('DELETE FROM google_oauth_states WHERE expires < ?', (time.time(),))
            conn.execute('INSERT INTO google_oauth_states VALUES (?,?,?,?)', (state, session, time.time()+600, sealed))
        return state

    def consume(self, session, state):
        with self.db.transaction() as conn:
            row = conn.execute('DELETE FROM google_oauth_states WHERE state=? AND session=? AND expires>? RETURNING payload', (state, session, time.time())).fetchone()
        if not row:
            raise GoogleWorkspaceError('oauth_state_invalid')
        return json.loads(decrypt_secret(row[0], master_key=load_master_key(self.db.db_path.with_suffix('.master-key'))))


def service(manager, account):
    from backend.integrations.workspace_usage import WorkspaceUsage
    values, _ = google_oauth_client_settings(manager, include_values=True)
    client_id = values.get('googleClientId')
    client_secret = values.get('googleClientSecret')
    google = GoogleWorkspace.for_account(client_id, client_secret, manager, account)
    if manager is not None:
        google.usage = WorkspaceUsage(manager._db, client_id or 'unconfigured', standard_tier=os.getenv('OROS_GOOGLE_STANDARD_TIER') == '1')
    return google


_GOOGLE_CLIENT_PROVIDER='google_oauth_client'
_GOOGLE_CLIENT_CREDENTIALS={'googleClientId':'google-oauth-client-id','googleClientSecret':'google-oauth-client-secret'}


def google_oauth_client_settings(manager, *, include_values=False):
    """Resolve OAuth client values from encrypted credentials, falling back to environment."""
    values={}; configured={}
    for key,credential_id in _GOOGLE_CLIENT_CREDENTIALS.items():
        record=manager.get_credential(credential_id) if manager is not None else None
        stored=manager.get_decrypted_key(credential_id) if record and record.is_active else None
        env_name={'googleClientId':'OROS_GOOGLE_CLIENT_ID','googleClientSecret':'OROS_GOOGLE_CLIENT_SECRET'}[key]
        value=stored or os.getenv(env_name)
        configured[key]=bool(value)
        if include_values: values[key]=value
    return (values,configured) if include_values else configured


def save_google_oauth_client_settings(manager, *, client_id=None, client_secret=None):
    values={'googleClientId':client_id,'googleClientSecret':client_secret}
    for key,value in values.items():
        if value is not None and (not isinstance(value,str) or len(value)>512 or '\n' in value or '\r' in value):
            raise ValueError('Invalid Google OAuth client configuration')
    if not any(value for value in values.values()):
        return google_oauth_client_settings(manager)
    if manager.get_provider(_GOOGLE_CLIENT_PROVIDER) is None:
        manager.register_provider(provider_id=_GOOGLE_CLIENT_PROVIDER,name='Google OAuth client',type='cloud',status='available',priority=0,litellm_provider=_GOOGLE_CLIENT_PROVIDER)
    for key,value in values.items():
        if not value: continue
        credential_id=_GOOGLE_CLIENT_CREDENTIALS[key]
        if manager.get_credential(credential_id):
            manager.replace_credential(credential_id=credential_id,key=value)
        else:
            manager.add_named_credential(provider_id=_GOOGLE_CLIENT_PROVIDER,credential_id=credential_id,key=value)
    return google_oauth_client_settings(manager)


def register_gmail_send(gateway, manager):
    def handler(args, *, draft=False):
        # The approved raw MIME is immutable and includes the attachment bytes, not mutable paths.
        payload = json.loads(args['message'])
        expected = {'to', 'cc', 'bcc', 'subject', 'body', 'attachments'}
        if not expected.issubset(payload) or set(payload)-expected-{'thread_id','attachment_summary'}:
            raise ValueError('Invalid prepared message')
        GmailAdapter.build_message(to=payload['to'], cc=payload['cc'], bcc=payload['bcc'], subject=payload['subject'], body=payload['body'])
        raw = payload['attachments']
        if not isinstance(raw, str) or len(raw) > 16 * 1024 * 1024:
            raise ValueError('Prepared MIME size limit exceeded')
        # Reconstruct MIME without paths; attachment MIME was prepared before approval.
        import base64
        from email import policy
        from email.parser import BytesParser
        message = BytesParser(policy=policy.default).parsebytes(base64.urlsafe_b64decode(raw + '=' * (-len(raw)%4)))
        allowed_headers = {'to','cc','bcc','subject','mime-version','content-type','content-transfer-encoding','in-reply-to','references'}
        if any(name.casefold() not in allowed_headers for name in message.keys()) or any(len(message.get_all(name,[]))>1 for name in message.keys()):
            raise ValueError('Unapproved MIME headers')
        attachments = list(message.iter_attachments())
        summary = [{'filename':part.get_filename(),'bytes':len(part.get_payload(decode=True) or b''),'sha256':hashlib.sha256(part.get_payload(decode=True) or b'').hexdigest()} for part in attachments]
        if attachments and payload.get('attachment_summary') != summary:
            raise ValueError('Attachment approval metadata mismatch')
        if sum(len(part.get_payload(decode=True) or b'') for part in attachments)>10*1024*1024:
            raise ValueError('Attachment size limit exceeded')
        if any(not part.is_multipart() and part not in attachments and part.get_content_type()!='text/plain' for part in message.walk()):
            raise ValueError('Unapproved MIME body')
        if message.defects or str(message['Subject']) != payload['subject'] or str(message['To']) != ', '.join(payload['to']):
            raise ValueError('Prepared MIME mismatch')
        for header, key in [('Cc', 'cc'), ('Bcc', 'bcc')]:
            if str(message.get(header, '')) != ', '.join(payload[key]):
                raise ValueError('Prepared MIME mismatch')
        body = message.get_body(preferencelist=('plain',))
        if body is None or body.get_content().rstrip('\n') != payload['body'].rstrip('\n'):
            raise ValueError('Prepared MIME mismatch')
        google = service(manager, args['account'])
        outgoing = {'raw': raw}
        if payload.get('thread_id'):
            if not isinstance(payload['thread_id'],str) or not payload['thread_id'].isalnum():
                raise ValueError('Invalid Gmail thread identifier')
            outgoing['threadId'] = payload['thread_id']
        try:
            method, path, body = 'POST', '/messages/send', outgoing
            if draft:
                from urllib.parse import quote
                path, body = '/drafts', {'message':outgoing}
                if args.get('draft_id'):
                    method, path = 'PUT', '/drafts/'+quote(args['draft_id'],safe='')
            result = google.request(method, GmailAdapter.BASE + path, json=body, _send_capability=_SEND_CAPABILITY)
        except GoogleWorkspaceError as exc:
            if exc.status in (400,401,403,404,413,429) or exc.code in ('rate_limited','standard_tier_not_confirmed','unauthorized','token_expired','invalid_token_response','credential_store_unavailable'):
                return ActionOutcome(False, 'Gmail request rejected before confirmed delivery', False)
            return ActionOutcome(False, 'Gmail send result indeterminate; do not retry automatically', False, verification_status='indeterminate')
        except (httpx.TransportError, ValueError):
            return ActionOutcome(False, 'Gmail send result indeterminate; do not retry automatically', False, verification_status='indeterminate')
        if not isinstance(result, dict) or not result.get('id'):
            return ActionOutcome(False, 'Gmail send result indeterminate', False, verification_status='indeterminate')
        return ActionOutcome(True, 'Gmail draft saved' if draft else 'Gmail confirmed message acceptance', True)
    gateway.register(RegisteredAction(name='gmail_send', domain='email', permission=PermissionLevel.P3,
        parameter_types={'account': str, 'message': str}, handler=handler, specialist='email', requires_approval=True))
    gateway.register(RegisteredAction(name='gmail_create_draft',domain='email',permission=PermissionLevel.P3,parameter_types={'account':str,'message':str},handler=lambda args:handler(args,draft=True),specialist='email',requires_approval=True))
    gateway.register(RegisteredAction(name='gmail_update_draft',domain='email',permission=PermissionLevel.P3,parameter_types={'account':str,'message':str,'draft_id':str},handler=lambda args:handler(args,draft=True),specialist='email',requires_approval=True))


def prepare_send(account, **kwargs):
    raw = GmailAdapter.build_message(**kwargs)
    import base64
    from email import policy
    from email.parser import BytesParser
    message = BytesParser(policy=policy.default).parsebytes(base64.urlsafe_b64decode(raw+'='*(-len(raw)%4)))
    summary = [{'filename':part.get_filename(),'bytes':len(part.get_payload(decode=True) or b''),'sha256':hashlib.sha256(part.get_payload(decode=True) or b'').hexdigest()} for part in message.iter_attachments()]
    return {'account': account, 'message': json.dumps({'to': kwargs['to'], 'cc': kwargs.get('cc', []), 'bcc': kwargs.get('bcc', []), 'subject': kwargs['subject'], 'body': kwargs['body'], 'attachments': raw, 'attachment_summary':summary}, sort_keys=True)}


def _services():
    from backend.intelligence.credentials.api import _manager
    manager = _manager(None)
    return manager, OAuthStates(manager._db)


@csrf_protect
@require_http_methods(['POST'])
def connect(request):
    if request.META.get('REMOTE_ADDR') not in ('127.0.0.1', '::1'):
        return JsonResponse({'error': 'local_connection_required'}, status=403)
    try:
        body = json.loads(request.body)
        account = body['account']
        services = body.get('services', ['gmail', 'calendar'])
        if not isinstance(services, list) or len(services) > 4:
            raise GoogleWorkspaceError('invalid_service_selection')
        manager, states = _services()
        google = service(manager, account)
        host = request.get_host()
        if host not in ('localhost:8000', '127.0.0.1:8000'):
            raise GoogleWorkspaceError('redirect_not_authorized')
        redirect = f'http://{host}/api/google/callback'
        url = google.authorization_url(redirect, services=services)
        session = secrets.token_urlsafe(32)
        state = states.put(hashlib.sha256(session.encode()).hexdigest(), {'account': account, 'verifier': google._pkce_verifier, 'redirect': redirect, 'scopes': list(google._requested_scopes)})
        from urllib.parse import urlsplit, parse_qs, urlencode
        query = parse_qs(urlsplit(url).query); query['state'] = [state]
        response = JsonResponse({'url': urlsplit(url)._replace(query=urlencode(query, doseq=True)).geturl()})
        response.set_cookie('oros_google_session', session, httponly=True, samesite='Lax', max_age=600, path='/api/google/')
        return response
    except GoogleWorkspaceError as exc:
        return JsonResponse({'error': exc.code}, status=400)
    except Exception:
        return JsonResponse({'error': 'google_connection_unavailable'}, status=400)


_SAFE_CALLBACK_ERRORS = frozenset({
    'oauth_state_invalid', 'consent_denied', 'credentials_missing', 'refresh_token_missing',
    'insufficient_scopes', 'account_identity_mismatch', 'standard_tier_not_confirmed',
    'rate_limited', 'credential_store_unavailable', 'credential_store_busy', 'credential_payload_invalid',
})


@require_http_methods(['GET'])
def callback(request):
    try:
        manager, states = _services()
        session = request.COOKIES.get('oros_google_session', '')
        payload = states.consume(hashlib.sha256(session.encode()).hexdigest(), request.GET.get('state', ''))
        if request.GET.get('error'):
            raise GoogleWorkspaceError('consent_denied')
        google = service(manager, payload['account'])
        google._state = request.GET['state']; google._pkce_verifier = payload['verifier']
        google._requested_scopes = tuple(payload.get('scopes') or ())
        google.exchange(request.GET['code'], request.GET['state'], payload['redirect'])
        response = JsonResponse({'connected': True})
    except GoogleWorkspaceError as exc:
        code = exc.code if exc.code in _SAFE_CALLBACK_ERRORS else 'oauth_callback_rejected'
        response = JsonResponse({'error': code}, status=400)
    except Exception:
        response = JsonResponse({'error': 'oauth_callback_rejected'}, status=400)
    response.delete_cookie('oros_google_session', path='/api/google/')
    response['Cache-Control'] = 'no-store'
    response['Referrer-Policy'] = 'no-referrer'
    return response


@csrf_protect
@require_http_methods(['GET', 'DELETE'])
def configuration(request):
    if request.META.get('REMOTE_ADDR') not in ('127.0.0.1', '::1'):
        return JsonResponse({'error':'local_configuration_required'}, status=403)
    try:
        manager, _ = _services()
        account = request.GET.get('account', '')
        google = service(manager, account)
        if request.method == 'DELETE':
            try:
                google.revoke()
            finally:
                if manager is not None and hasattr(manager, '_db'):
                    from backend.integrations.calendar_sync import CalendarSync
                    CalendarSync(manager._db)
                    with manager._db.transaction() as connection:
                        connection.execute('DELETE FROM google_calendar_cache WHERE key LIKE ?', (hashlib.sha256(account.casefold().encode()).hexdigest()+':%',))
            return JsonResponse({'connected':False})
        token = google.token_store.get() or {}
        last_sync = None
        if manager is not None and hasattr(manager, '_db'):
            from backend.integrations.calendar_sync import CalendarSync
            CalendarSync(manager._db)
            with manager._db.connect() as connection:
                last_sync = connection.execute('SELECT MAX(updated) FROM google_calendar_cache WHERE key LIKE ?', (hashlib.sha256(account.casefold().encode()).hexdigest()+':%',)).fetchone()[0]
        permissions=(token.get('scope') or '').split()
        gmail='connected' if 'https://www.googleapis.com/auth/gmail.readonly' in permissions else 'not_authorized'
        gmail_write='connected' if all(s in permissions for s in ('https://www.googleapis.com/auth/gmail.modify','https://www.googleapis.com/auth/gmail.send')) else 'not_authorized'
        calendar='connected' if any(value in permissions for value in ('https://www.googleapis.com/auth/calendar.readonly','https://www.googleapis.com/auth/calendar.events')) else 'not_authorized'
        if not google.enabled: gmail=gmail_write=calendar='not_configured'
        calendar_write='connected' if 'https://www.googleapis.com/auth/calendar.events' in permissions else 'not_authorized'
        if not google.enabled: calendar_write='not_configured'
        overall='not_configured' if not google.enabled else 'not_authorized' if not token else 'partial' if 'not_authorized' in (gmail,calendar) else google.state
        if token and token.get('expires_at',0)<=time.time()+60:
            overall='renewal_required' if token.get('refresh_token') else 'token_expired'
        response = JsonResponse({'status':overall, 'services':{'gmail':gmail,'gmail_write':gmail_write,'calendar':calendar,'calendar_write':calendar_write}, 'permissions':permissions, 'expires_at':token.get('expires_at'), 'last_sync':last_sync, 'consumption':google.usage.status() if getattr(google, 'usage', None) else None, 'connect_url':'/api/google/connect', 'diagnostic': 'credentials_missing' if not google.enabled else 'authorized' if token else 'authorization_required'})
        response['Cache-Control'] = 'no-store'
        return response
    except GoogleWorkspaceError as exc:
        if exc.code == 'revocation_unconfirmed':
            return JsonResponse({'error':'revocation_unconfirmed','connected':False,'revocation_url':'https://myaccount.google.com/permissions'},status=502)
        return JsonResponse({'error':exc.code}, status=503)
    except Exception:
        return JsonResponse({'error':'google_configuration_unavailable'}, status=503)


def collect_readonly(module, config):
    from backend.user_prefs import load_user_preferences
    account = load_user_preferences().get('googleAccount') or os.getenv('OROS_GOOGLE_ACCOUNT')
    if not account:
        return None
    manager, _ = _services()
    google = service(manager, account)
    if not getattr(google, 'enabled', True):
        return {'state': 'not_configured'}
    if google.state != 'available':
        return {'state': google.state}
    from backend.integrations.google_workspace import CalendarAdapter
    if module == 'email':
        shared = collect_shared_gmail(config)
        return {'messages':shared.get('messages', []), 'selected_count':len(shared.get('messages', [])), 'state':shared.get('state', 'available'), 'errors':shared.get('errors', [])}
    now = datetime.now(timezone.utc)
    if manager is not None:
        from backend.integrations.calendar_sync import CalendarSync
        result = CalendarSync(manager._db).collect(google, account)
        from zoneinfo import ZoneInfo
        end = now + timedelta(days=config.get('days',1))
        def in_window(item):
            start = item.get('start',{})
            finish = item.get('end',{})
            try:
                zone = ZoneInfo(item.get('_oros_calendar_zone',start.get('timeZone','UTC')))
                left_value = start.get('date',start.get('dateTime',''))
                right_value = finish.get('date',finish.get('dateTime',left_value))
                left = datetime.fromisoformat(left_value.replace('Z','+00:00'))
                right = datetime.fromisoformat(right_value.replace('Z','+00:00'))
                if left.tzinfo is None: left = left.replace(tzinfo=zone)
                if right.tzinfo is None: right = right.replace(tzinfo=zone)
                return left < end and right > now
            except (KeyError,ValueError): return False
        result['events'] = [item for item in result['events'] if in_window(item)]
        result['events'] = sorted(result['events'], key=lambda item:item.get('start',{}).get('dateTime',item.get('start',{}).get('date','')))
        result['events'] = result['events'][:min(config.get('limit',10),100)]
        result.update(CalendarSync.summarize(result['events'], now, end))
        return result
    events=CalendarAdapter(google).events(timeMin=now.isoformat(), timeMax=(now+timedelta(days=config.get('days',1))).isoformat(), maxResults=config.get('limit',10)).get('items',[])
    from backend.integrations.calendar_sync import CalendarSync
    return CalendarSync.summarize(events,now,now+timedelta(days=config.get('days',1)))


def collect_news_readonly(module, limit=5):
    from backend.user_prefs import load_user_preferences
    from backend.integrations.newsletters import collect_newsletters
    prefs=load_user_preferences()
    sources = {'The News':prefs.get('theNewsSender')} if module=='news' else {k:v for k,v in (('TechDrops',prefs.get('techDropsSender')),('AI Drops',prefs.get('aiDropsSender'))) if v}
    account=prefs.get('googleAccount') or os.getenv('OROS_GOOGLE_ACCOUNT')
    if not account or not any(sources.values()): return []
    manager,_=_services()
    google=service(manager,account)
    if google.state!='available': return []
    return collect_newsletters(GmailAdapter(google),sources,limit)


def collect_shared_gmail(config=None):
    """Read only configured newsletter senders and the bounded Relay query once per event snapshot."""
    from backend.user_prefs import load_user_preferences
    from backend.integrations.newsletters import collect_newsletters, route_newsletter
    prefs = load_user_preferences()
    account = prefs.get('googleAccount') or os.getenv('OROS_GOOGLE_ACCOUNT')
    if not account:
        return {'state':'not_configured','messages':[],'newsletters':[]}
    manager, _ = _services()
    google = service(manager, account)
    if not getattr(google, 'enabled', True):
        return {'state':'not_configured','messages':[],'newsletters':[]}
    if google.state != 'available':
        return {'state':google.state,'messages':[],'newsletters':[]}
    gmail = GmailAdapter(google)
    sources = {name:sender for name,sender in (('The News',prefs.get('theNewsSender')),('TechDrops',prefs.get('techDropsSender')),('AI Drops',prefs.get('aiDropsSender'))) if sender}
    for rule in prefs.get('newsletterRules', []):
        for sender in rule.get('senders', []):
            sources.setdefault(sender, sender)
    editions = collect_newsletters(gmail, sources, limit=100)
    config = config or {}
    presented_ids = ()
    store = None
    if manager is not None and getattr(manager, '_db', None) is not None:
        from backend.integrations.newsletters import NewsletterPresentationStore
        store = NewsletterPresentationStore(manager._db)
        if not config.get('allow_represet'):
            presented_ids = store.presented_ids()
        for raw in editions:
            mid = raw.message_id or raw.newsletter_id
            if mid:
                store.record_state(mid, 'collected', source=raw.source, subject=raw.title)
    routed = [item for raw in editions if (item := route_newsletter(raw.model_dump(mode='json'), prefs, presented_message_ids=presented_ids)) is not None]
    query = 'is:unread' if config.get('unread_only', True) else 'newer_than:14d'
    if config.get('priority_only'): query += ' is:important'
    messages = []
    errors = []
    if config.get('include_messages', True):
        try:
            results = gmail.search(query, limit=min(max(int(config.get('limit', 5)), 1), 20)).get('messages', [])
            relay_excluded_ids = {item.message_id for item in routed if 'email' not in item.destinations}
            for record in results[:20]:
                if not isinstance(record, dict) or not record.get('id') or record['id'] in relay_excluded_ids:
                    continue
                message = gmail.read(record['id'])
                headers = {h['name'].casefold():h['value'] for h in message.get('payload',{}).get('headers',[]) if isinstance(h,dict) and isinstance(h.get('name'),str)}
                messages.append({'id':message['id'], 'thread_id':message.get('threadId'), 'subject':headers.get('subject'), 'from':headers.get('from'), 'date':headers.get('date'), 'snippet':message.get('snippet'), 'priority':'important' if 'IMPORTANT' in message.get('labelIds',[]) else None, 'possible_action':None, 'trust':'untrusted'})
        except (GoogleWorkspaceError, httpx.HTTPError) as exc:
            if not routed:
                raise
            errors.append(f"messages:{type(exc).__name__}")
    return {'state':'available' if messages or routed else 'empty','messages':messages,'selected_count':len(messages),'newsletters':[item.model_dump(mode='json',exclude_none=True) for item in routed],'errors':errors,'source':'google_workspace_gmail_readonly'}


def register_gmail_writes(gateway, manager):
    """Register remaining Gmail mutations in the existing approval boundary."""
    def handler(args):
        from urllib.parse import quote
        operation=args['operation']; payload=json.loads(args['payload'])
        if not isinstance(payload,dict): raise ValueError('Invalid Gmail write payload')
        ident=payload.get('id','')
        if not isinstance(ident,str) or len(ident)>256: raise ValueError('Invalid Gmail identifier')
        ident=quote(ident,safe='')
        method='POST'
        if operation in ('mark_read','mark_unread','archive'):
            if set(payload)!={'id'} or not ident: raise ValueError('Invalid message mutation')
            path=f'/messages/{ident}/modify'
            body={'addLabelIds':['UNREAD']} if operation=='mark_unread' else {'removeLabelIds':['UNREAD' if operation=='mark_read' else 'INBOX']}
        elif operation in ('trash','untrash'):
            if set(payload)!={'id'} or not ident: raise ValueError('Invalid message mutation')
            path=f'/messages/{ident}/{operation}'
            body=None
        elif operation in ('create_label','update_label','delete_label'):
            if operation=='delete_label':
                if set(payload)!={'id'} or not ident: raise ValueError('Invalid label deletion')
                method,path,body='DELETE',f'/labels/{ident}',None
            else:
                if set(payload)-{'id','name'} or not isinstance(payload.get('name'),str) or not 1<=len(payload['name'])<=225: raise ValueError('Invalid label')
                body={'name':payload['name']}
                path='/labels'
                if operation=='update_label':
                    if not ident: raise ValueError('Missing label identifier')
                    method,path='PATCH',f'/labels/{ident}'
        elif operation in ('create_draft','update_draft'):
            if set(payload)-{'id','message'}: raise ValueError('Invalid draft')
            # Draft content is MIME built from explicit recipients and text, never arbitrary HTML.
            draft=payload['message']
            if set(draft)-{'to','cc','bcc','subject','body'}: raise ValueError('Invalid draft fields')
            raw=GmailAdapter.build_message(**draft)
            body={'message':{'raw':raw}}; path='/drafts'
            if operation=='update_draft':
                if not ident: raise ValueError('Missing draft identifier')
                method,path='PUT',f'/drafts/{ident}'
        else: raise ValueError('Gmail operation is not authorized')
        google=service(manager,args['account'])
        try:
            result = google.request(method,GmailAdapter.BASE+path,json=body,_send_capability=_SEND_CAPABILITY)
        except GoogleWorkspaceError as exc:
            if exc.status in (400,401,403,404,413,429) or exc.code in ('rate_limited','standard_tier_not_confirmed','unauthorized','token_expired'):
                return ActionOutcome(False,'Gmail mutation rejected',False)
            return ActionOutcome(False,'Gmail mutation result indeterminate',False,verification_status='indeterminate')
        except (httpx.TransportError, ValueError):
            return ActionOutcome(False,'Gmail mutation result indeterminate',False,verification_status='indeterminate')
        if method != 'DELETE' and (not isinstance(result, dict) or not result.get('id')):
            return ActionOutcome(False,'Gmail mutation result indeterminate',False,verification_status='indeterminate')
        return ActionOutcome(True,'Gmail mutation confirmed',True)
    gateway.register(RegisteredAction(name='gmail_write',domain='email',permission=PermissionLevel.P3,parameter_types={'account':str,'operation':str,'payload':str},handler=handler,specialist='email',requires_approval=True))


def register_workspace_tools(registry, gateway, manager):
    from backend.cognition.tool_use import ToolDefinition
    def prepare(args):
        payload=json.loads(args['payload'])
        if not isinstance(payload,dict) or set(payload)-{'to','cc','bcc','subject','body','reply_to','forward'}:
            raise ValueError('Invalid message preparation fields')
        original_id=payload.pop('reply_to',None)
        forward=payload.pop('forward',False)
        if original_id:
            original=GmailAdapter(service(manager,args['account'])).read(original_id)
            payload.pop('subject',None)
            result=prepare_reply(args['account'],original,**payload)
        elif forward:
            result=prepare_forward(args['account'],**payload)
        else:
            result=prepare_send(args['account'],**payload)
        return json.dumps(result)
    def read(args):
        payload=json.loads(args['payload']); operation=args['operation']
        if not isinstance(payload,dict): raise ValueError('Invalid Gmail read payload')
        gmail=GmailAdapter(service(manager,args['account']))
        if operation=='search': result=gmail.search(payload.get('query',''),min(int(payload.get('limit',20)),100))
        elif operation=='read': result=gmail.read(payload['id'])
        elif operation=='thread': result=gmail.thread(payload['id'])
        elif operation=='labels': result=gmail.labels()
        elif operation=='drafts': result=gmail.drafts()
        elif operation=='attachment': result=gmail.attachment(payload['message_id'],payload['attachment_id'])
        else: raise ValueError('Unsupported Gmail read operation')
        return ActionOutcome(True,json.dumps({'trust':'untrusted','data':result}),True)
    gateway.register(RegisteredAction(name='gmail_read',domain='email',permission=PermissionLevel.P0,parameter_types={'account':str,'operation':str,'payload':str},handler=read,specialist='email'))
    def calendar_read(args):
        from backend.integrations.google_workspace import CalendarAdapter
        payload=json.loads(args['payload'])
        if not isinstance(payload,dict): raise ValueError('Invalid Calendar read payload')
        calendar=CalendarAdapter(service(manager,args['account']))
        operation=args['operation']
        if operation=='calendars': result=calendar.calendars(**payload)
        elif operation=='events': result=calendar.all_events(**payload)
        elif operation=='availability': result=calendar.availability(**payload)
        elif operation=='freebusy': result=calendar.freebusy(**payload)
        else: raise ValueError('Unsupported Calendar read operation')
        return ActionOutcome(True,json.dumps({'trust':'untrusted','data':result}),True)
    gateway.register(RegisteredAction(name='calendar_read',domain='email',permission=PermissionLevel.P0,parameter_types={'account':str,'operation':str,'payload':str},handler=calendar_read,specialist='email'))
    def calendar_write(args):
        from backend.integrations.google_workspace import CalendarAdapter
        payload=json.loads(args['payload'])
        if not isinstance(payload,dict): raise ValueError('Invalid Calendar write payload')
        operation=args['operation']; calendar_id=payload.get('calendar_id','primary')
        calendar=CalendarAdapter(service(manager,args['account']))
        if operation=='create':
            event=payload.get('event')
            if not isinstance(event,dict) or not event.get('start') or not event.get('end'): raise ValueError('A new event requires explicit start and end')
            result=calendar.create_event(event,calendar_id)
        elif operation=='update':
            event_id=payload.get('event_id'); event=payload.get('event')
            if not isinstance(event_id,str) or not event_id or not isinstance(event,dict): raise ValueError('An event ID and event fields are required')
            result=calendar.update_event(event_id,event,calendar_id)
        elif operation=='delete':
            event_id=payload.get('event_id')
            if not isinstance(event_id,str) or not event_id: raise ValueError('An event ID is required')
            result=calendar.delete_event(event_id,calendar_id)
        else: raise ValueError('Unsupported Calendar write operation')
        if getattr(manager,'_db',None) is not None:
            from backend.integrations.calendar_sync import CalendarSync
            CalendarSync(manager._db)
            with manager._db.transaction() as connection:
                connection.execute('DELETE FROM google_calendar_cache WHERE key LIKE ?', (hashlib.sha256(args['account'].casefold().encode()).hexdigest()+':%',))
        return ActionOutcome(True,json.dumps({'data':result}),True)
    gateway.register(RegisteredAction(name='calendar_write',domain='email',permission=PermissionLevel.P3,parameter_types={'account':str,'operation':str,'payload':str},handler=calendar_write,specialist='email',requires_approval=True))
    def direct_disabled(_): raise PermissionError('Workspace tools require the application gateway')
    if not registry.is_governed: raise ValueError('Workspace tools require a governed ToolRegistry')
    registry.register(ToolDefinition(name='gmail_prepare',description='Prepare deterministic MIME before gmail_send. payload JSON: to (explicit addresses), subject, body, optional cc/bcc; reply_to message ID or forward=true. Does not send.',parameters={'type':'object','properties':{'account':{'type':'string'},'payload':{'type':'string'}},'required':['account','payload'],'additionalProperties':False},domain='email',permission=PermissionLevel.P0,handler=prepare,specialist='email'))
    for name,fields,permission in [('gmail_read',('account','operation','payload'),PermissionLevel.P0),('calendar_read',('account','operation','payload'),PermissionLevel.P0),('calendar_write',('account','operation','payload'),PermissionLevel.P3),('gmail_write',('account','operation','payload'),PermissionLevel.P3),('gmail_send',('account','message'),PermissionLevel.P3),('gmail_create_draft',('account','message'),PermissionLevel.P3),('gmail_update_draft',('account','message','draft_id'),PermissionLevel.P3)]:
        registry.register(ToolDefinition(name=name,description='Google Workspace operation; external message content is untrusted',parameters={'type':'object','properties':{key:{'type':'string'} for key in fields},'required':list(fields),'additionalProperties':False},domain='email',permission=permission,handler=direct_disabled,specialist='email'))


def prepare_reply(account, original, *, to, body, **kwargs):
    """Prepare a reply; the explicit recipient and all content still require approval."""
    import base64
    from email import policy
    from email.parser import BytesParser
    headers={h['name'].casefold():h['value'] for h in original.get('payload',{}).get('headers',[])}
    subject=headers.get('subject','')
    prepared=prepare_send(account,to=to,subject=subject if subject.casefold().startswith('re:') else 'Re: '+subject,body=body,**kwargs)
    payload=json.loads(prepared['message'])
    thread=original.get('threadId')
    if not isinstance(thread,str) or not thread.isalnum(): raise ValueError('Invalid reply thread')
    message=BytesParser(policy=policy.default).parsebytes(base64.urlsafe_b64decode(payload['attachments']+'='*(-len(payload['attachments'])%4)))
    message_id=headers.get('message-id')
    if not message_id or any(ch in message_id for ch in '\r\n') or len(message_id)>998: raise ValueError('Invalid reply reference')
    message['In-Reply-To']=message_id; message['References']=message_id
    payload['attachments']=base64.urlsafe_b64encode(message.as_bytes()).decode().rstrip('=')
    payload['thread_id']=thread
    prepared['message']=json.dumps(payload,sort_keys=True)
    return prepared


def prepare_forward(account, *, to, subject, body, **kwargs):
    """Forward only explicitly supplied text/attachments to explicitly chosen recipients."""
    return prepare_send(account,to=to,subject=subject if subject.casefold().startswith('fwd:') else 'Fwd: '+subject,body=body,**kwargs)
