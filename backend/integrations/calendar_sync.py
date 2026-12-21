"""Incremental Calendar synchronization in the existing application database."""
import json
import time
import hashlib
from datetime import datetime, timedelta, timezone
from backend.integrations.google_workspace import GoogleWorkspaceError
from urllib.parse import quote


class CalendarSync:
    def __init__(self, db):
        self.db = db
        with db.transaction() as c:
            c.execute('CREATE TABLE IF NOT EXISTS google_calendar_cache (key TEXT PRIMARY KEY, updated REAL NOT NULL, token TEXT, events TEXT NOT NULL)')

    def collect(self, google, account, calendar='primary'):
        now = datetime.now(timezone.utc)
        key=hashlib.sha256(account.casefold().encode()).hexdigest()+':'+hashlib.sha256((calendar+':'+now.date().isoformat()).encode()).hexdigest()
        with self.db.connect() as c: cached=c.execute('SELECT * FROM google_calendar_cache WHERE key=?',(key,)).fetchone()
        if cached and time.time()-cached['updated']<300:
            return {'events':json.loads(cached['events']),'cached':True,'state':'available','updated_at':cached['updated']}
        events={item['id']:item for item in json.loads(cached['events'])} if cached else {}
        token=cached['token'] if cached else None
        try:
            for attempt in range(2):
                params={'singleEvents':True,'maxResults':250}
                if token: params['syncToken']=token
                else:
                    events={}
                    params['timeMin']=(now-timedelta(days=1)).isoformat()
                    params['timeMax']=(now+timedelta(days=31)).isoformat()
                seen=set()
                try:
                    for _ in range(20):
                        page=google.request('GET',f'https://www.googleapis.com/calendar/v3/calendars/{quote(calendar,safe="")}/events',params=params)
                        for item in page.get('items',[]):
                            if page.get('timeZone'):
                                item = {**item, '_oros_calendar_zone':page['timeZone']}
                            if item.get('status')=='cancelled': events.pop(item['id'],None)
                            else: events[item['id']]=item
                        next_page=page.get('nextPageToken')
                        if not next_page:
                            token=page.get('nextSyncToken')
                            if not token: raise GoogleWorkspaceError('invalid_calendar_sync_response')
                            break
                        if next_page in seen: raise GoogleWorkspaceError('calendar_pagination_loop')
                        seen.add(next_page); params['pageToken']=next_page
                    else: raise GoogleWorkspaceError('calendar_page_limit')
                    break
                except GoogleWorkspaceError as exc:
                    if exc.status==410 and attempt==0:
                        with self.db.transaction() as c: c.execute('DELETE FROM google_calendar_cache WHERE key=?',(key,))
                        token=None; cached=None; events={}
                        continue
                    raise
            updated=time.time()
            with self.db.transaction() as c:
                c.execute('DELETE FROM google_calendar_cache WHERE updated<?',(time.time()-7*86400,))
                c.execute('INSERT INTO google_calendar_cache VALUES (?,?,?,?) ON CONFLICT(key) DO UPDATE SET updated=excluded.updated,token=excluded.token,events=excluded.events',(key,updated,token,json.dumps(list(events.values()))))
            return {'events':list(events.values()),'cached':False,'state':'available','updated_at':updated}
        except Exception as exc:
            if isinstance(exc, GoogleWorkspaceError) and exc.status in (401,403):
                raise
            if cached: return {'events':json.loads(cached['events']),'cached':True,'state':'stale','updated_at':cached['updated']}
            raise
