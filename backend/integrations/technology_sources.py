"""Opt-in public technology sources, bounded to a fifteen-minute cache."""
from datetime import datetime, timezone
import threading
import time
import httpx
from backend.contracts.integrations import NewsItem


class TechnologySources:
    def __init__(self, client=None):
        self.client=client or httpx.Client(timeout=8,follow_redirects=False)
        self.lock=threading.Lock(); self.cache={}; self.last_attempt={}

    def _get(self,url):
        response=self.client.get(url,headers={'Accept':'application/vnd.github+json','User-Agent':'OROS/1.0'})
        response.raise_for_status()
        if len(response.content)>1_000_000: raise ValueError('Public source response too large')
        return response.json()

    def collect(self, source):
        if source not in ('hacker_news','github_releases'): return []
        with self.lock:
            if source in self.cache and time.monotonic()-self.cache[source][0]<900: return self.cache[source][1]
            if source in self.last_attempt and time.monotonic()-self.last_attempt[source]<900: return []
            self.last_attempt[source]=time.monotonic()
            try:
                results=[]
                if source=='hacker_news':
                    ids=self._get('https://hacker-news.firebaseio.com/v0/topstories.json')
                    for ident in ids[:4]:
                        if not isinstance(ident,int): continue
                        item=self._get(f'https://hacker-news.firebaseio.com/v0/item/{ident}.json')
                        if not isinstance(item,dict) or not item.get('title') or not isinstance(item.get('url'),str) or not item['url'].startswith('https://'): continue
                        results.append(NewsItem(id=f'hn:{ident}',title=item['title'],source='Hacker News',url=item['url'],published_at=datetime.fromtimestamp(item['time'],timezone.utc) if item.get('time') else None,kind='news'))
                else:
                    items=self._get('https://api.github.com/repos/langchain-ai/langchain/releases?per_page=4')
                    for item in items[:4]:
                        if not isinstance(item,dict): continue
                        if item.get('draft'): continue
                        results.append(NewsItem(id=f'github:{item["id"]}',title=item.get('name') or item['tag_name'],source='GitHub Releases — LangChain',url=item['html_url'],summary=(item.get('body') or '')[:500] or None,published_at=datetime.fromisoformat(item['published_at'].replace('Z','+00:00')) if item.get('published_at') else None,kind='release'))
                self.cache[source]=(time.monotonic(),results)
                return results
            except (httpx.HTTPError,ValueError,KeyError,TypeError): return []
