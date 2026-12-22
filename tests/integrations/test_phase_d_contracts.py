"""D-phase provider contracts exercised only with explicit HTTP fixtures/mocks."""
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from backend.integrations.calendar_sync import CalendarSync
from backend.integrations.google_workspace import CalendarAdapter, GoogleWorkspace
from backend.integrations.weather import WeatherSource


def test_open_meteo_geocoding_cache_and_units_are_fixture_backed(tmp_path):
    requests = []

    def fixture(request):
        requests.append(request)
        if request.url.host.startswith('geocoding-'):
            return httpx.Response(200, json={'results':[{'name':'Campinas','country':'Brazil','latitude':-22.9,'longitude':-47.1,'timezone':'America/Sao_Paulo'}]})
        return httpx.Response(200, json={'current':{'temperature_2m':70,'weather_code':0},'hourly':{'time':[],'temperature_2m':[],'precipitation_probability':[],'weather_code':[]},'daily':{'temperature_2m_min':[],'temperature_2m_max':[],'sunrise':[],'sunset':[]}})

    source=WeatherSource(tmp_path,httpx.Client(transport=httpx.MockTransport(fixture)))
    location=source.resolve_location('Campinas','Brazil')
    assert source.resolve_location('Campinas','Brazil') == location
    assert WeatherSource(tmp_path,httpx.Client(transport=httpx.MockTransport(fixture))).resolve_location('Campinas','Brazil')==location
    result=source.forecast(location['latitude'],location['longitude'],timezone_name=location['timezone'],units='imperial',location=location)
    assert result['current']['temperature_2m']==70 and result['location']['city']=='Campinas'
    assert len(requests)==2 and requests[-1].url.params['temperature_unit']=='fahrenheit'


def test_oauth_requests_only_selected_read_scopes_and_calendar_write_is_opt_in():
    google=GoogleWorkspace('client','secret',object())
    url=google.authorization_url('http://localhost:8000/api/google/callback',services=['gmail'])
    scopes=set(parse_qs(urlsplit(url).query)['scope'][0].split())
    assert scopes=={'https://www.googleapis.com/auth/gmail.readonly'}
    assert parse_qs(urlsplit(url).query)['include_granted_scopes']==['true']
    write_url=google.authorization_url('http://localhost:8000/api/google/callback',services=['calendar','calendar_write'])
    assert 'https://www.googleapis.com/auth/calendar.events' in parse_qs(urlsplit(write_url).query)['scope'][0]
    assert 'gmail.send' not in parse_qs(urlsplit(write_url).query)['scope'][0]


def test_incremental_oauth_preserves_existing_refresh_token():
    from backend.integrations.google_workspace import SCOPES

    class Store:
        value={'refresh_token':'fixture-old-refresh'}
        def get(self): return self.value
        def set(self,value): self.value=value

    def fixture(request):
        return httpx.Response(200,json={'access_token':'fixture-access','scope':' '.join(SCOPES),'expires_in':3600})

    store=Store()
    google=GoogleWorkspace('client','secret',store,client=httpx.Client(transport=httpx.MockTransport(fixture)))
    url=google.authorization_url('http://localhost:8000/api/google/callback',services=['gmail'])
    state=parse_qs(urlsplit(url).query)['state'][0]
    google.exchange('fixture-code',state,'http://localhost:8000/api/google/callback')
    assert store.value['refresh_token']=='fixture-old-refresh'


def test_calendar_only_oauth_verifies_identity_without_gmail_scope():
    from backend.integrations.google_workspace import CALENDAR_READ

    class Store:
        value=None
        def get(self): return self.value
        def set(self,value): self.value=value

    def fixture(request):
        if request.url.path.endswith('/token'):
            return httpx.Response(200,json={'access_token':'fixture-access','refresh_token':'fixture-refresh','scope':CALENDAR_READ,'expires_in':3600})
        return httpx.Response(200,json={'items':[{'id':'user@example.com','primary':True}]})

    google=GoogleWorkspace('client','secret',Store(),client=httpx.Client(transport=httpx.MockTransport(fixture)))
    google.expected_account='user@example.com'
    url=google.authorization_url('http://localhost:8000/api/google/callback',services=['calendar'])
    google.exchange('fixture-code',parse_qs(urlsplit(url).query)['state'][0],'http://localhost:8000/api/google/callback')
    assert google.token_store.get()['scope']==CALENDAR_READ


def test_google_client_settings_use_encrypted_credential_store(tmp_path):
    from backend.infrastructure.persistence.database import SQLiteDatabase, MigrationRunner
    from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
    from backend.intelligence.credentials.manager import CredentialManager
    from backend.integrations.google_flows import google_oauth_client_settings, save_google_oauth_client_settings

    db=SQLiteDatabase(tmp_path/'credentials.sqlite3')
    MigrationRunner(db,ALL_MIGRATIONS).apply_pending()
    manager=CredentialManager(db)
    saved=save_google_oauth_client_settings(manager,client_id='fixture-client-id',client_secret='fixture-client-secret')
    assert saved=={'googleClientId':True,'googleClientSecret':True}
    values,_=google_oauth_client_settings(manager,include_values=True)
    assert values=={'googleClientId':'fixture-client-id','googleClientSecret':'fixture-client-secret'}
    with db.connect() as connection:
        raw=connection.execute("SELECT encrypted_key FROM intelligence_credentials WHERE credential_id='google-oauth-client-secret'").fetchone()[0]
    assert raw!='fixture-client-secret' and 'fixture-client-secret' not in raw


def test_calendar_summary_merges_overlapping_time_and_marks_conflicts():
    start=datetime(2026,12,21,9,tzinfo=timezone.utc); end=datetime(2026,12,21,12,tzinfo=timezone.utc)
    events=[
        {'id':'a','summary':'A','start':{'dateTime':'2026-12-21T09:30:00Z'},'end':{'dateTime':'2026-12-21T10:30:00Z'}},
        {'id':'b','summary':'B','start':{'dateTime':'2026-12-21T10:00:00Z'},'end':{'dateTime':'2026-12-21T11:00:00Z'}},
    ]
    result=CalendarSync.summarize(events,start,end)
    assert result['busy_minutes']==90
    assert result['free_intervals']==[{'start':start.isoformat(),'end':'2026-12-21T09:30:00+00:00'},{'start':'2026-12-21T11:00:00+00:00','end':end.isoformat()}]
    assert result['conflicts']==[{'start':'2026-12-21T10:00:00+00:00','end':'2026-12-21T10:30:00+00:00'}]


def test_calendar_write_adapter_refuses_recurring_master_mutation():
    class FixtureGoogle:
        def request(self, method, url, **kwargs):
            if method=='GET': return {'id':'series','recurrence':['RRULE:FREQ=WEEKLY']}
            raise AssertionError('write must not happen')
    with pytest.raises(PermissionError,match='Recurring series'):
        CalendarAdapter(FixtureGoogle()).delete_event('series')
