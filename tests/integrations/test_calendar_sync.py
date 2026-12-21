import json
from types import SimpleNamespace
from backend.integrations.calendar_sync import CalendarSync
from backend.infrastructure.persistence.database import SQLiteDatabase


def test_incremental_and_cache(tmp_path):
    db=SQLiteDatabase(tmp_path/'test.sqlite'); sync=CalendarSync(db)
    calls=[]
    def request(*a,**kw): calls.append(kw); return {'items':[{'id':'one','start':{'date':'2026-12-21'}}],'nextSyncToken':'sync1'}
    google=SimpleNamespace(request=request)
    assert not sync.collect(google,'account')['cached']
    assert sync.collect(google,'account')['cached'] and len(calls)==1
    with db.transaction() as c: c.execute('UPDATE google_calendar_cache SET updated=0')
    def update(*a,**kw):
        assert kw['params']['syncToken']=='sync1'
        return {'items':[{'id':'one','status':'cancelled'},{'id':'two'}],'nextSyncToken':'sync2'}
    google.request=update
    assert sync.collect(google,'account')['events']==[{'id':'two'}]


def test_expired_sync_token_full_sync_and_auth_failure(tmp_path):
    from backend.integrations.google_workspace import GoogleWorkspaceError
    import pytest
    db=SQLiteDatabase(tmp_path/'test.sqlite'); sync=CalendarSync(db)
    google=SimpleNamespace(request=lambda *a,**kw:{'items':[{'id':'one'}],'nextSyncToken':'old'})
    sync.collect(google,'account')
    with db.transaction() as c: c.execute('UPDATE google_calendar_cache SET updated=0')
    calls=[]
    def expired(*a,**kw):
        calls.append(kw)
        if kw['params'].get('syncToken'): raise GoogleWorkspaceError('gone',410)
        return {'items':[{'id':'two'}],'nextSyncToken':'new'}
    google.request=expired
    assert sync.collect(google,'account')['events']==[{'id':'two'}] and len(calls)==2
    with db.transaction() as c: c.execute('UPDATE google_calendar_cache SET updated=0')
    def denied(*a,**kw): raise GoogleWorkspaceError('denied',403)
    google.request=denied
    with pytest.raises(GoogleWorkspaceError): sync.collect(google,'account')
