import json
import os
import pytest
os.environ.setdefault('DJANGO_SETTINGS_MODULE','backend.settings')
os.environ.setdefault('DJANGO_SECRET_KEY','test-only')
from django.test import RequestFactory
from backend.integrations import accounts


@pytest.fixture(autouse=True)
def isolated_provider_metadata(monkeypatch):
    monkeypatch.setattr(accounts,'_weather_budget',lambda:None)


def test_settings_validation_and_catalog(monkeypatch):
    saved=[]
    monkeypatch.setattr(accounts,'load_user_preferences',lambda:{'googleAccount':'old@example.org'})
    monkeypatch.setattr(accounts,'save_user_preferences',lambda p:saved.append(p))
    request=RequestFactory().patch('/api/accounts',data=json.dumps({'weatherLatitude':'-23','weatherLongitude':'-46'}),content_type='application/json',REMOTE_ADDR='127.0.0.1')
    request._dont_enforce_csrf_checks=True
    response=accounts.accounts(request)
    assert response.status_code==200 and saved==[{'weatherLatitude':'-23','weatherLongitude':'-46'}]
    request=RequestFactory().patch('/api/accounts',data=json.dumps({'weatherLatitude':'100'}),content_type='application/json',REMOTE_ADDR='127.0.0.1'); request._dont_enforce_csrf_checks=True
    assert accounts.accounts(request).status_code==400 and len(saved)==1


def test_invalid_curation_weights_are_not_saved(monkeypatch):
    saved=[]
    monkeypatch.setattr(accounts,'load_user_preferences',lambda:{})
    monkeypatch.setattr(accounts,'save_user_preferences',lambda p:saved.append(p))
    request=RequestFactory().patch('/api/accounts',data=json.dumps({'newsWeightPreferences':'100'}),content_type='application/json',REMOTE_ADDR='127.0.0.1'); request._dont_enforce_csrf_checks=True
    assert accounts.accounts(request).status_code==400 and not saved


def test_weather_last_sync_is_from_cache_not_fabricated(tmp_path,monkeypatch):
    monkeypatch.setattr(accounts,'WEATHER_CACHE',tmp_path)
    prefs={'weatherLatitude':'-23','weatherLongitude':'-46'}
    assert accounts._weather_metadata(prefs)['last_sync'] is None
    (tmp_path/'-23.0000_-46.0000.json').write_text(json.dumps({'current':{'temperature_2m':25},'collected_epoch':0,'collected_at':'2026-12-20T00:00:00Z'}))
    result=accounts._weather_metadata(prefs)
    assert result['last_sync']=='2026-12-20T00:00:00Z' and result['availability']=='stale'
