"""Incremental Calendar synchronization in the existing application database."""
import json
import time
import hashlib
from datetime import datetime, timedelta, timezone
from backend.integrations.google_workspace import GoogleWorkspaceError
from urllib.parse import quote
from zoneinfo import ZoneInfo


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

    @staticmethod
    def summarize(events, start, end):
        """Normalize calendar records and merge occupied intervals before deriving free time."""
        normalized=[]; busy=[]
        for raw in events:
            if not isinstance(raw,dict) or raw.get('status')=='cancelled': continue
            left=raw.get('start') or {}; right=raw.get('end') or {}
            zone_name=raw.get('_oros_calendar_zone') or left.get('timeZone') or 'UTC'
            try:
                zone=ZoneInfo(zone_name)
                a=datetime.fromisoformat(left.get('dateTime',left.get('date','')).replace('Z','+00:00'))
                b=datetime.fromisoformat(right.get('dateTime',right.get('date','')).replace('Z','+00:00'))
                if a.tzinfo is None: a=a.replace(tzinfo=zone)
                if b.tzinfo is None: b=b.replace(tzinfo=zone)
                a=a.astimezone(timezone.utc); b=b.astimezone(timezone.utc)
            except (ValueError,TypeError,KeyError): continue
            if b<=a: continue
            all_day='date' in left
            normalized.append({'id':raw.get('id'),'calendar_id':raw.get('calendarId'),'title':raw.get('summary',''),'start':a.isoformat(),'end':b.isoformat(),'timezone':zone_name,'all_day':all_day,'location':raw.get('location'),'status':raw.get('status','confirmed'),'recurrence_id':raw.get('recurringEventId'),'updated_at':raw.get('updated')})
            lo=max(a,start.astimezone(timezone.utc)); hi=min(b,end.astimezone(timezone.utc))
            if lo<hi: busy.append((lo,hi))
        busy.sort(); merged=[]
        for a,b in busy:
            if merged and a<=merged[-1][1]: merged[-1]=(merged[-1][0],max(b,merged[-1][1]))
            else: merged.append((a,b))
        free=[]; cursor=start.astimezone(timezone.utc); limit=end.astimezone(timezone.utc)
        for a,b in merged:
            if cursor<a: free.append({'start':cursor.isoformat(),'end':a.isoformat()})
            cursor=max(cursor,b)
        if cursor<limit: free.append({'start':cursor.isoformat(),'end':limit.isoformat()})
        overlaps=[]
        for index,(a,b) in enumerate(busy):
            for c,d in busy[index+1:]:
                left,right=max(a,c),min(b,d)
                if left<right: overlaps.append((left,right))
        overlaps.sort(); conflicts=[]
        for a,b in overlaps:
            if conflicts and a<=conflicts[-1][1]: conflicts[-1]=(conflicts[-1][0],max(b,conflicts[-1][1]))
            else: conflicts.append((a,b))
        return {'events':normalized,'free_intervals':free,'busy_minutes':sum(int((b-a).total_seconds()/60) for a,b in merged),'conflicts':[{'start':a.isoformat(),'end':b.isoformat()} for a,b in conflicts]}
