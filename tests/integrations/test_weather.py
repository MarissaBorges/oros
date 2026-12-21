import httpx
from backend.integrations.weather import WeatherSource


def test_forecast_cache_stale_and_invalid_location(tmp_path):
    count=[]
    def handler(request):
        count.append(request)
        return httpx.Response(200,json={'current':{'temperature_2m':25,'weather_code':0},'hourly':{},'daily':{}})
    source=WeatherSource(tmp_path,httpx.Client(transport=httpx.MockTransport(handler)))
    assert source.forecast(-23,-46)['condition']=='clear'
    assert source.forecast(-23,-46)['cached'] and len(count)==1
    import json
    path=next(tmp_path.glob('*.json')); cached=json.loads(path.read_text()); cached['collected_epoch']=0; path.write_text(json.dumps(cached))
    assert source.forecast(-23,-46)['state']=='stale'
    import pytest
    with pytest.raises(ValueError): source.forecast(float('nan'),0)


def test_ibge_geometry_cached(tmp_path):
    calls=[]
    def handler(request):
        calls.append(request)
        return httpx.Response(200,json={'type':'FeatureCollection','features':[]})
    source=WeatherSource(tmp_path,httpx.Client(transport=httpx.MockTransport(handler)))
    assert source.geometry()['type']=='FeatureCollection'
    assert source.geometry()['features']==[] and len(calls)==1


def test_weather_persistent_daily_limit_blocks_transport(tmp_path):
    import time
    from backend.infrastructure.persistence.database import SQLiteDatabase
    db=SQLiteDatabase(tmp_path/'app.sqlite')
    calls=[]
    source=WeatherSource(tmp_path/'cache',httpx.Client(transport=httpx.MockTransport(lambda request:calls.append(request) or httpx.Response(200,json={'current':{}}))),db=db)
    with db.transaction() as connection:
        connection.execute('INSERT INTO weather_usage VALUES (?,1000)',(f'd:{int(time.time()//86400)}',))
    assert source.forecast(-23,-46)['state']=='rate_limited' and not calls


def test_weather_retry_after_persists_across_instances(tmp_path):
    from backend.infrastructure.persistence.database import SQLiteDatabase
    db=SQLiteDatabase(tmp_path/'app.sqlite'); calls=[]
    client=httpx.Client(transport=httpx.MockTransport(lambda request:calls.append(request) or httpx.Response(429,headers={'Retry-After':'120'})))
    source=WeatherSource(tmp_path/'cache',client,db=db)
    assert source.forecast(-23,-46)['state']=='rate_limited'
    second=WeatherSource(tmp_path/'cache',client,db=db)
    assert second.forecast(-24,-47)['state']=='rate_limited' and len(calls)==1


def test_budget_metadata_is_measured_locally(tmp_path):
    from backend.infrastructure.persistence.database import SQLiteDatabase
    db=SQLiteDatabase(tmp_path/'budget.sqlite')
    assert WeatherSource.budget_status(db)['usage']=={'minute':0,'hour':0,'day':0}
    source=WeatherSource(tmp_path/'cache',httpx.Client(transport=httpx.MockTransport(lambda request:httpx.Response(200,json={'current':{'temperature_2m':25}}))),db=db)
    source.forecast(-23,-46)
    assert WeatherSource.budget_status(db)['usage']=={'minute':1,'hour':1,'day':1}


def test_malformed_weather_cache_is_not_presented_as_data(tmp_path):
    (tmp_path/'-23.0000_-46.0000.json').write_text('{"unexpected":true}')
    client=httpx.Client(transport=httpx.MockTransport(lambda request:httpx.Response(200,json={'current':{'temperature_2m':25}})))
    result=WeatherSource(tmp_path,client).forecast(-23,-46)
    assert result['state']=='available' and result['current']['temperature_2m']==25 and not result['cached']
