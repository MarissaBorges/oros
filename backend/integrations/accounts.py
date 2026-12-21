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
            allowed={'googleAccount','weatherLatitude','weatherLongitude','theNewsSender','techDropsSender','technologyPublicSource','newsPublicSource','newsWeightPreferences','newsWeightContext','newsWeightFreshness','newsWeightSource','newsWeightNovelty'}
            if not isinstance(patch,dict) or set(patch)-allowed: raise ValueError()
            for key,value in patch.items():
                if not isinstance(value,str) or len(value)>254: raise ValueError()
                if key.startswith('newsWeight') and (not value.isdigit() or not 0<=int(value)<=100): raise ValueError()
                if key=='technologyPublicSource' and value not in ('off','hacker_news','github_releases'): raise ValueError()
                if key=='newsPublicSource' and value not in ('bbc_news','agencia_brasil','agencia_brasil_economia'): raise ValueError()
                if key in ('googleAccount','theNewsSender','techDropsSender') and value:
                    import re
                    if not re.fullmatch(r'[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+',value): raise ValueError()
                if key.startswith('weather') and value:
                    bound=90 if key=='weatherLatitude' else 180
                    if not -bound<=float(value)<=bound: raise ValueError()
            if any(key.startswith('newsWeight') for key in patch):
                current=load_user_preferences()
                keys=('newsWeightPreferences','newsWeightContext','newsWeightFreshness','newsWeightSource','newsWeightNovelty')
                if sum(int(patch.get(key,current.get(key,default))) for key,default in zip(keys,(30,25,20,15,10)))!=100: raise ValueError()
            save_user_preferences(patch)
        except (ValueError,TypeError): return JsonResponse({'error':'invalid_integration_settings'},status=400)
    prefs=load_user_preferences()
    if not prefs.get('googleAccount') and os.getenv('OROS_GOOGLE_ACCOUNT'):
        prefs={**prefs,'googleAccount':os.environ['OROS_GOOGLE_ACCOUNT']}
    response=JsonResponse({'settings':{k:prefs.get(k,'') for k in ('googleAccount','weatherLatitude','weatherLongitude','theNewsSender','techDropsSender','technologyPublicSource','newsPublicSource','newsWeightPreferences','newsWeightContext','newsWeightFreshness','newsWeightSource','newsWeightNovelty')},'providers':[
        {'id':'google_workspace','name':'Google Workspace — Gmail / Calendar','auth':'oauth','configuration':'/api/google/config'},
        {'id':'spotify','name':'Spotify','status':'unavailable','diagnostic':'API permissions and policy approval required'},
        {'id':'open_meteo','name':'Open-Meteo','auth':'none','status':'configured' if prefs.get('weatherLatitude') and prefs.get('weatherLongitude') else 'not_configured','limits':'Personal non-commercial use; cache 15 minutes; 30/min, 300/hour, 1000/day; no paid endpoint','consumption':_weather_budget(),**_weather_metadata(prefs)},
        {'id':'ibge','name':'IBGE','auth':'none','status':'not_checked','configuration':'/api/accounts/geometry','limits':'Geometry downloaded on demand and cached locally'},
        {'id':'newsletters','name':'The News / TechDrops','auth':'gmail','status':'configured' if prefs.get('theNewsSender') or prefs.get('techDropsSender') else 'not_configured'},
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
