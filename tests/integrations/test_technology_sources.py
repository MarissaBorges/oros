import httpx
from backend.integrations.technology_sources import TechnologySources


def test_public_sources_cache_and_no_automatic_fetch(monkeypatch):
    from types import SimpleNamespace
    import backend.integrations.technology_sources as sources
    monkeypatch.setattr(sources,'time',SimpleNamespace(monotonic=lambda:1))
    calls=[]
    def transport(request):
        calls.append(request)
        if request.url.path.endswith('topstories.json'): return httpx.Response(200,json=[1])
        return httpx.Response(200,json={'title':'A verified fixture headline','url':'https://example.org/article','time':1800000000})
    source=TechnologySources(httpx.Client(transport=httpx.MockTransport(transport)))
    assert source.collect('off')==[] and not calls
    assert source.collect('hacker_news')[0].source=='Hacker News'
    assert source.collect('hacker_news') and len(calls)==2
