"""Central configuration of integrations; credentials remain in CredentialManager."""
import json
import os
import time
from pathlib import Path
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from backend.user_prefs import load_user_preferences, save_user_preferences
WEATHER_CACHE = Path(__file__).resolve().parents[2]/'data'/'weather'


def _weather_metadata(prefs):
    try:
        path=WEATHER_CACHE/f"{float(prefs['weatherLatitude']):.4f}_{float(prefs['weatherLongitude']):.4f}.json"
        data=json.loads(path.read_text())
        if not isinstance(data,dict) or not isinstance(data.get('current'),dict): raise ValueError()
        return {'last_sync':data.get('collected_at'),'availability':'stale' if time.time()-data['collected_epoch']>=900 else 'available'}
    except (OSError,ValueError,TypeError,KeyError):
        return {'last_sync':None,'availability':'unavailable','diagnostic':'No cached forecast for the configured location'}


def _weather_budget():
    try:
        from backend.intelligence.credentials.api import _manager
        from backend.integrations.weather import WeatherSource
        return WeatherSource.budget_status(_manager(None)._db)
    except Exception:
        return None


@csrf_protect
@require_http_methods(['GET','PATCH'])
def accounts(request):
    if request.META.get('REMOTE_ADDR') not in ('127.0.0.1','::1'):
        return JsonResponse({'error':'local_configuration_required'},status=403)
    if request.method=='PATCH':
        try:
            patch=json.loads(request.body)
            allowed={'googleAccount','googleClientId','googleClientSecret','weatherLatitude','weatherLongitude','weatherCity','weatherCountry','weatherTimezone','weatherUnits','theNewsSender','techDropsSender','aiDropsSender','technologyPublicSource','newsPublicSource','newsWeightPreferences','newsWeightContext','newsWeightFreshness','newsWeightSource','newsWeightNovelty'}
            if not isinstance(patch,dict) or set(patch)-allowed: raise ValueError('request')
            for key,value in patch.items():
                if not isinstance(value,str) or len(value)>(512 if key in ('googleClientId','googleClientSecret') else 254): raise ValueError(key)
                if key in ('googleClientId','googleClientSecret') and ('\n' in value or '\r' in value): raise ValueError(key)
                if key.startswith('newsWeight') and (not value.isdigit() or not 0<=int(value)<=100): raise ValueError(key)
                if key=='technologyPublicSource' and value not in ('off','hacker_news','github_releases'): raise ValueError(key)
                if key=='newsPublicSource' and value not in ('bbc_news','agencia_brasil','agencia_brasil_economia'): raise ValueError(key)
                if key in ('googleAccount','theNewsSender','techDropsSender','aiDropsSender') and value:
                    import re
                    if not re.fullmatch(r'[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+',value): raise ValueError(key)
                if key in ('weatherLatitude','weatherLongitude') and value:
                    bound=90 if key=='weatherLatitude' else 180
                    try: coordinate=float(value)
                    except ValueError: raise ValueError(key) from None
                    if not -bound<=coordinate<=bound: raise ValueError(key)
                if key=='weatherUnits' and value not in ('metric','imperial'): raise ValueError(key)
                if key=='weatherTimezone' and value and value!='auto':
                    from zoneinfo import ZoneInfo
                    try: ZoneInfo(value)
                    except (KeyError,ValueError): raise ValueError(key) from None
            if any(key.startswith('newsWeight') for key in patch):
                current=load_user_preferences()
                keys=('newsWeightPreferences','newsWeightContext','newsWeightFreshness','newsWeightSource','newsWeightNovelty')
                if sum(int(patch.get(key,current.get(key,default))) for key,default in zip(keys,(30,25,20,15,10)))!=100: raise ValueError('newsWeights')
            client_id=patch.pop('googleClientId',None)
            client_secret=patch.pop('googleClientSecret',None)
            if client_id or client_secret:
                try:
                    from backend.integrations.google_flows import _services, save_google_oauth_client_settings
                    manager,_=_services()
                    save_google_oauth_client_settings(manager,client_id=client_id,client_secret=client_secret)
                except Exception:
                    return JsonResponse({'error':'google_credential_store_unavailable'},status=503)
            if patch: save_user_preferences(patch)
        except (ValueError,TypeError) as exc:
            field=str(exc) if str(exc) in allowed or str(exc) in ('request','newsWeights') else 'request'
            return JsonResponse({'error':'invalid_integration_settings','field':field},status=400)
    prefs=load_user_preferences()
    if not prefs.get('googleAccount') and os.getenv('OROS_GOOGLE_ACCOUNT'):
        prefs={**prefs,'googleAccount':os.environ['OROS_GOOGLE_ACCOUNT']}
    try:
        from backend.integrations.google_flows import _services, google_oauth_client_settings
        manager,_=_services()
        google_oauth=google_oauth_client_settings(manager)
    except Exception:
        google_oauth={'googleClientId':False,'googleClientSecret':False}
    response=JsonResponse({'settings':{k:prefs.get(k,'') for k in ('googleAccount','weatherLatitude','weatherLongitude','weatherCity','weatherCountry','weatherTimezone','weatherUnits','theNewsSender','techDropsSender','aiDropsSender','technologyPublicSource','newsPublicSource','newsWeightPreferences','newsWeightContext','newsWeightFreshness','newsWeightSource','newsWeightNovelty')},'google_oauth':google_oauth,'providers':[
        {'id':'google_workspace','name':'Google Workspace — Gmail / Calendar','auth':'oauth','configuration':'/api/google/config'},
        {'id':'spotify','name':'Spotify','status':'unavailable','diagnostic':'API permissions and policy approval required'},
        {'id':'open_meteo','name':'Open-Meteo','auth':'none','status':'configured' if (prefs.get('weatherLatitude') and prefs.get('weatherLongitude')) or prefs.get('weatherCity') else 'not_configured','limits':'Personal non-commercial use; cache 15 minutes; 30/min, 300/hour, 1000/day; no paid endpoint','consumption':_weather_budget(),**_weather_metadata(prefs)},
        {'id':'ibge','name':'IBGE','auth':'none','status':'not_checked','configuration':'/api/accounts/geometry','limits':'Geometry downloaded on demand and cached locally'},
        {'id':'newsletters','name':'The News / TechDrops / AI Drops','auth':'gmail','status':'configured' if prefs.get('theNewsSender') or prefs.get('techDropsSender') or prefs.get('aiDropsSender') else 'not_configured'},
        {'id':'rss','name':'Agência Brasil / BBC / OpenAI RSS','auth':'none','status':'not_checked','limits':'15 minute cache; availability checked during collection'},
        {'id':'technology_public','name':'Hacker News / GitHub Releases','auth':'none','status':'configured' if prefs.get('technologyPublicSource','off')!='off' else 'disabled','limits':'Opt-in; 15 minute cache; queried only to complement insufficient RSS'},
        {'id':'investidor10','name':'Investidor10 PRO','status':'unauthorized','diagnostic':'Programmatic access authorization required'}]})
    response['Cache-Control']='no-store'
    return response


@require_http_methods(['GET'])
def geometry(request):
    from pathlib import Path
    from backend.integrations.weather import WeatherSource
    try:
        return JsonResponse(WeatherSource(Path(__file__).resolve().parents[2]/'data'/'weather').geometry())
    except Exception:
        return JsonResponse({'error':'ibge_unavailable'},status=503)
