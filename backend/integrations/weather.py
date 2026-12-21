"""Personal-use Open-Meteo forecast with bounded cache and explicit stale data."""
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import threading
import time
import httpx


class WeatherSource:
    @staticmethod
    def budget_status(db):
        now=time.time()
        windows=[('minute',f'm:{int(now//60)}'),('hour',f'h:{int(now//3600)}'),('day',f'd:{int(now//86400)}')]
        with db.connect() as connection:
            exists=connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='weather_usage'").fetchone()
            counts={}
            for name,bucket in windows:
                row=connection.execute('SELECT count FROM weather_usage WHERE bucket=?',(bucket,)).fetchone() if exists else None
                counts[name]=row[0] if row else 0
        return {'scope':'oros_local','limits':{'minute':30,'hour':300,'day':1000},'usage':counts}

    def __init__(self, cache_dir: Path, client=None, db=None):
        self.cache_dir = cache_dir
        self.client = client or httpx.Client(timeout=10, follow_redirects=False)
        self.lock = threading.Lock()
        self.last_request = 0.0
        self.blocked_until = 0.0
        self.db = db
        if db is not None:
            with db.transaction() as connection:
                connection.execute('CREATE TABLE IF NOT EXISTS weather_usage (bucket TEXT PRIMARY KEY, count INTEGER NOT NULL)')

    def forecast(self, latitude, longitude):
        latitude, longitude = float(latitude), float(longitude)
        if not math.isfinite(latitude) or not math.isfinite(longitude) or not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
            raise ValueError('Invalid location')
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        path = self.cache_dir / f'{latitude:.4f}_{longitude:.4f}.json'
        with self.lock:
            cached = None
            if path.exists():
                try: cached = json.loads(path.read_text())
                except (ValueError, OSError): pass
            if cached is not None and (not isinstance(cached,dict) or type(cached.get('collected_epoch')) not in (int,float) or not math.isfinite(cached['collected_epoch']) or not isinstance(cached.get('current'),dict)):
                cached = None
            if cached and time.time() - cached['collected_epoch'] < 900:
                return {**cached, 'cached':True, 'state':'available'}
            try:
                if time.monotonic() - self.last_request < 2 or time.monotonic() < self.blocked_until: raise ValueError('Weather request throttled')
                if self.db is not None:
                    now = time.time()
                    buckets = [(f'm:{int(now//60)}',30),(f'h:{int(now//3600)}',300),(f'd:{int(now//86400)}',1000)]
                    with self.db.transaction() as connection:
                        connection.execute('BEGIN IMMEDIATE')
                        retry = connection.execute("SELECT count FROM weather_usage WHERE bucket='retry_until'").fetchone()
                        if retry and retry[0] > now: raise ValueError('Weather request throttled')
                        for bucket, limit in buckets:
                            row = connection.execute('SELECT count FROM weather_usage WHERE bucket=?',(bucket,)).fetchone()
                            if row and row[0] >= limit: raise ValueError('Weather request budget exhausted')
                        for bucket, _ in buckets:
                            connection.execute('INSERT INTO weather_usage VALUES (?,1) ON CONFLICT(bucket) DO UPDATE SET count=count+1',(bucket,))
                self.last_request = time.monotonic()
                response = self.client.get('https://api.open-meteo.com/v1/forecast', params={
                    'latitude':latitude,'longitude':longitude,'timezone':'auto','forecast_days':7,
                    'current':'temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,weather_code,cloud_cover,wind_speed_10m',
                    'hourly':'temperature_2m,precipitation_probability,precipitation,weather_code',
                    'daily':'temperature_2m_max,temperature_2m_min,sunrise,sunset,precipitation_probability_max'})
                if response.status_code == 429 or response.status_code >= 500:
                    retry_after = response.headers.get('Retry-After', '60')
                    try: delay = float(retry_after)
                    except ValueError:
                        from email.utils import parsedate_to_datetime
                        try: delay = parsedate_to_datetime(retry_after).timestamp() - time.time()
                        except (TypeError,ValueError,OverflowError): delay = 60
                    delay = max(60,delay) if math.isfinite(delay) else 60
                    self.blocked_until = time.monotonic() + delay
                    if self.db is not None:
                        with self.db.transaction() as connection:
                            connection.execute("INSERT INTO weather_usage VALUES ('retry_until',?) ON CONFLICT(bucket) DO UPDATE SET count=MAX(count,excluded.count)",(int(time.time()+delay),))
                response.raise_for_status()
                if len(response.content)>2_000_000: raise ValueError('Weather response too large')
                data = response.json()
                if not isinstance(data,dict) or not isinstance(data.get('current'),dict): raise ValueError('Invalid weather response')
                if type(data['current'].get('temperature_2m')) not in (int,float) or not math.isfinite(data['current']['temperature_2m']): raise ValueError('Missing current temperature')
                code = data['current'].get('weather_code')
                condition = 'clear' if code==0 else 'cloudy' if code in (1,2,3) else 'fog' if code in (45,48) else 'thunderstorm' if code in (95,96,99) else 'snow' if code in (71,73,75,77,85,86) else 'rain' if code in (51,53,55,56,57,61,63,65,66,67,80,81,82) else 'unknown'
                result = {'provider':'open_meteo','attribution':'Weather data by Open-Meteo (CC BY 4.0)', 'state':'available','cached':False,'condition':condition,'collected_at':datetime.now(timezone.utc).isoformat(),'collected_epoch':time.time(),**data}
                temporary = path.with_suffix('.tmp'); temporary.write_text(json.dumps(result)); temporary.replace(path)
                return result
            except (httpx.HTTPError, ValueError, OSError) as exc:
                if cached: return {**cached, 'cached':True,'state':'stale'}
                if str(exc) in ('Weather request throttled','Weather request budget exhausted') or isinstance(exc,httpx.HTTPStatusError) and exc.response.status_code==429:
                    return {'provider':'open_meteo','state':'rate_limited','cached':False}
                return {'provider':'open_meteo','state':'unavailable','cached':False}

    def geometry(self):
        self.cache_dir.mkdir(parents=True,exist_ok=True)
        path=self.cache_dir/'brazil.geojson'
        with self.lock:
            if path.exists():
                try: return json.loads(path.read_text())
                except (OSError,ValueError): pass
            response=self.client.get('https://servicodados.ibge.gov.br/api/v3/malhas/paises/BR',params={'formato':'application/vnd.geo+json','qualidade':'minima'})
            response.raise_for_status()
            if len(response.content)>10_000_000: raise ValueError('Geometry response exceeds limit')
            geometry=response.json()
            if geometry.get('type') not in ('FeatureCollection','Feature','MultiPolygon','Polygon'): raise ValueError('Invalid Brazil geometry')
            temporary=path.with_suffix('.tmp'); temporary.write_text(json.dumps(geometry)); temporary.replace(path)
            return geometry


def register_weather_tool(registry, db):
    from backend.cognition.tool_use import ToolDefinition
    from backend.contracts.policies import PermissionLevel
    from backend.user_prefs import load_user_preferences
    def read(_):
        prefs=load_user_preferences()
        if not prefs.get('weatherLatitude') or not prefs.get('weatherLongitude'):
            return json.dumps({'state':'unavailable','reason':'location_not_configured'})
        with httpx.Client(timeout=10,follow_redirects=False) as client:
            return json.dumps(WeatherSource(Path(__file__).resolve().parents[2]/'data'/'weather',client=client,db=db).forecast(prefs['weatherLatitude'],prefs['weatherLongitude']))
    registry.register(ToolDefinition(name='weather_read',description='Read configured-location weather with cache and free-use budgets',parameters={'type':'object','properties':{},'additionalProperties':False},domain='research',permission=PermissionLevel.P0,handler=read,specialist='knowledge'))
