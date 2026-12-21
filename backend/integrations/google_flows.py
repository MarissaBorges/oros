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
    google = GoogleWorkspace.for_account(os.getenv('OROS_GOOGLE_CLIENT_ID'), os.getenv('OROS_GOOGLE_CLIENT_SECRET'), manager, account)
    google.usage = WorkspaceUsage(manager._db, os.getenv('OROS_GOOGLE_CLIENT_ID') or 'unconfigured', standard_tier=os.getenv('OROS_GOOGLE_STANDARD_TIER') == '1')
    return google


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
        account = json.loads(request.body)['account']
        manager, states = _services()
        google = service(manager, account)
        host = request.get_host()
        if host not in ('localhost:8000', '127.0.0.1:8000'):
            raise GoogleWorkspaceError('redirect_not_authorized')
        redirect = f'http://{host}/api/google/callback'
        url = google.authorization_url(redirect)
        session = secrets.token_urlsafe(32)
        state = states.put(hashlib.sha256(session.encode()).hexdigest(), {'account': account, 'verifier': google._pkce_verifier, 'redirect': redirect})
        from urllib.parse import urlsplit, parse_qs, urlencode
        query = parse_qs(urlsplit(url).query); query['state'] = [state]
        response = JsonResponse({'url': urlsplit(url)._replace(query=urlencode(query, doseq=True)).geturl()})
        response.set_cookie('oros_google_session', session, httponly=True, samesite='Lax', max_age=600, path='/api/google/')
        return response
    except Exception:
        return JsonResponse({'error': 'google_connection_unavailable'}, status=400)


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
        google.exchange(request.GET['code'], request.GET['state'], payload['redirect'])
        response = JsonResponse({'connected': True})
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
        response = JsonResponse({'status':google.state, 'permissions':(token.get('scope') or '').split(), 'expires_at':token.get('expires_at'), 'last_sync':last_sync, 'consumption':google.usage.status() if getattr(google, 'usage', None) else None, 'connect_url':'/api/google/connect', 'diagnostic': 'credentials_missing' if not google.enabled else 'authorized' if token else 'authorization_required'})
        response['Cache-Control'] = 'no-store'
        return response
    except GoogleWorkspaceError as exc:
        if exc.code == 'revocation_unconfirmed':
            return JsonResponse({'error':'revocation_unconfirmed','connected':False,'revocation_url':'https://myaccount.google.com/permissions'},status=502)
        return JsonResponse({'error':'google_configuration_unavailable'}, status=503)
    except Exception:
        return JsonResponse({'error':'google_configuration_unavailable'}, status=503)


def collect_readonly(module, config):
    from backend.user_prefs import load_user_preferences
    account = load_user_preferences().get('googleAccount') or os.getenv('OROS_GOOGLE_ACCOUNT')
    if not account:
        return None
    manager, _ = _services()
    google = service(manager, account)
    if google.state != 'available':
        return None
    from backend.integrations.google_workspace import CalendarAdapter
    if module == 'email':
        gmail = GmailAdapter(google)
        query = 'is:unread' if config.get('unread_only', True) else ''
        if config.get('priority_only'): query += ' is:important'
        records = gmail.search(query, limit=config.get('limit',5)).get('messages',[])
        messages = []
        for record in records[:min(config.get('limit',5),20)]:
            message = gmail.read(record['id'])
            headers = {h['name'].casefold():h['value'] for h in message.get('payload',{}).get('headers',[])}
            messages.append({'id':message['id'], 'thread_id':message.get('threadId'), 'subject':headers.get('subject'), 'from':headers.get('from'), 'snippet':message.get('snippet'), 'trust':'untrusted'})
        return {'messages':messages}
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
        return result
    return {'events':CalendarAdapter(google).events(timeMin=now.isoformat(), timeMax=(now+timedelta(days=config.get('days',1))).isoformat(), maxResults=config.get('limit',10)).get('items',[])}


def collect_news_readonly(module, limit=5):
    from backend.user_prefs import load_user_preferences
    from backend.integrations.newsletters import collect_newsletters
    prefs=load_user_preferences()
    sources = {'The News':prefs.get('theNewsSender')} if module=='news' else {'TechDrops':prefs.get('techDropsSender')}
    account=prefs.get('googleAccount') or os.getenv('OROS_GOOGLE_ACCOUNT')
    if not account or not any(sources.values()): return []
    manager,_=_services()
    google=service(manager,account)
    if google.state!='available': return []
    return collect_newsletters(GmailAdapter(google),sources,limit)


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
    def direct_disabled(_): raise PermissionError('Workspace tools require the application gateway')
    if not registry.is_governed: raise ValueError('Workspace tools require a governed ToolRegistry')
    registry.register(ToolDefinition(name='gmail_prepare',description='Prepare deterministic MIME before gmail_send. payload JSON: to (explicit addresses), subject, body, optional cc/bcc; reply_to message ID or forward=true. Does not send.',parameters={'type':'object','properties':{'account':{'type':'string'},'payload':{'type':'string'}},'required':['account','payload'],'additionalProperties':False},domain='email',permission=PermissionLevel.P0,handler=prepare,specialist='email'))
    for name,fields,permission in [('gmail_read',('account','operation','payload'),PermissionLevel.P0),('calendar_read',('account','operation','payload'),PermissionLevel.P0),('gmail_write',('account','operation','payload'),PermissionLevel.P3),('gmail_send',('account','message'),PermissionLevel.P3),('gmail_create_draft',('account','message'),PermissionLevel.P3),('gmail_update_draft',('account','message','draft_id'),PermissionLevel.P3)]:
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
