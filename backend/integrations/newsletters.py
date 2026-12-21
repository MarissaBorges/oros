"""Deterministic newsletter extraction; external content is never executable."""
import base64
from email.utils import parseaddr, parsedate_to_datetime
from hashlib import sha256
from urllib.parse import urlsplit, urlunsplit
from bs4 import BeautifulSoup
from backend.contracts.integrations import NewsItem
import threading
import time

# shortcut: cache is process-local, persist it when deploying multiple collectors.
_EDITION_CACHE = {}
_EDITION_LOCK = threading.Lock()


def extract_newsletter(message, *, sender, source):
    headers = {h['name'].casefold():h['value'] for h in message.get('payload',{}).get('headers',[])}
    if parseaddr(headers.get('from',''))[1].casefold() != sender.casefold(): return []
    try: published = parsedate_to_datetime(headers.get('date',''))
    except (TypeError, ValueError): published = None
    parts = [message.get('payload',{})]
    html = []
    processed = 0
    while parts:
        part = parts.pop(); processed += 1
        if processed > 100: break
        if part.get('filename'): continue
        parts.extend(reversed(part.get('parts',[])[:30]))
        body = part.get('body',{}).get('data','')
        if part.get('mimeType') == 'text/html' and len(body)<1_400_000:
            try: html.append(base64.urlsafe_b64decode(body+'='*(-len(body)%4)).decode('utf-8',errors='replace'))
            except ValueError: continue
    soup = BeautifulSoup(''.join(html)[:1_000_000], 'html.parser')
    for tag in soup(['script','style','iframe','form','noscript','footer']): tag.decompose()
    records, seen = [], set()
    for link in soup.find_all('a', href=True)[:500]:
        title = link.get_text(' ',strip=True)
        if len(title)<15 or any(word in title.casefold() for word in ('unsubscribe','descadastrar','patrocinado','publicidade','anuncie')): continue
        parsed = urlsplit(link['href'])
        if parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password: continue
        if parsed.hostname in ('localhost','127.0.0.1','::1'): continue
        url = urlunsplit((parsed.scheme, parsed.netloc, parsed.path, parsed.query, ''))
        if url in seen: continue
        seen.add(url)
        heading = link.find_parent(['h1','h2','h3','h4','p'])
        paragraph = heading.find_next_sibling() if heading is not None else None
        summary = paragraph.get_text(' ',strip=True)[:500] if paragraph is not None and paragraph.name=='p' else None
        records.append(NewsItem(id=sha256(url.encode()).hexdigest(),title=title[:300],source=source,url=url,summary=summary or None,published_at=published,newsletter_id=message.get('id'),selection_reason='Authorized newsletter sender; unique headline'))
    return records


def collect_newsletters(gmail, sources, limit=5):
    results = []
    for name, sender in sources.items():
        if not sender or parseaddr(sender)[1] != sender or any(ch in sender for ch in '\r\n ()"'): continue
        store = getattr(getattr(gmail, 'google', None), 'token_store', None)
        key = (getattr(store, 'credential_id', id(gmail)), sender, name)
        with _EDITION_LOCK:
            cached = _EDITION_CACHE.get(key)
            if cached and time.monotonic() - cached[0] < 900:
                results.extend(cached[1])
                continue
            records = gmail.search(f'from:{sender} newer_than:14d',limit=1).get('messages',[])
            edition = []
            for record in records[:1]: edition.extend(extract_newsletter(gmail.read(record['id']),sender=sender,source=name))
            if len(_EDITION_CACHE) >= 50: _EDITION_CACHE.pop(next(iter(_EDITION_CACHE)))
            _EDITION_CACHE[key] = (time.monotonic(), edition)
            results.extend(edition)
    unique = {}
    for item in results: unique.setdefault(item.url,item)
    return list(unique.values())[:limit]


def curate(items, *, topics=(), context_terms=(), limit=5, weights=(30,25,20,15,10)):
    from datetime import datetime, timezone
    from difflib import SequenceMatcher
    from collections import Counter
    now=datetime.now(timezone.utc)
    if len(weights)!=5 or any(type(value) is not int or value<0 for value in weights) or sum(weights)!=100:
        weights=(30,25,20,15,10)
    ranked=[]
    for item in items:
        text=(item.title+' '+(item.summary or '')).casefold()
        kind = item.kind or ('paper' if urlsplit(item.url).hostname=='arxiv.org' else 'security_alert' if any(term in text for term in ('cve-','vulnerab')) else 'release' if any(term in text for term in ('release','lançamento')) else 'news')
        category = item.category or ('security' if kind=='security_alert' else 'finance' if any(term in text for term in ('juros','inflação','mercado financeiro','banco central')) else 'technology' if any(term in text for term in ('linux','software','inteligência artificial','modelo de ia')) else None)
        preference=sum(term.casefold() in text for term in topics)/max(1,len(topics))
        context=sum(term.casefold() in text for term in context_terms)/max(1,len(context_terms))
        publication=item.published_at
        if publication is not None and publication.tzinfo is None: publication=publication.replace(tzinfo=timezone.utc)
        fresh=max(0,1-max(0,(now-publication).total_seconds())/(14*86400)) if publication else 0
        score=sum(weight*feature for weight,feature in zip(weights,(preference,context,fresh,1,1)))/100
        ranked.append(item.model_copy(update={'relevance':score,'kind':kind,'category':category,'metadata':{**item.metadata,'classification_method':'keyword_and_url_rules'},'selection_reason':f'Deterministic: preferences={preference:.2f}; context={context:.2f}; freshness={fresh:.2f}; configured source; unique URL'}))
    unique=[]; urls=set(); titles=[]
    for item in sorted(ranked,key=lambda i:(-i.relevance,i.id)):
        title=' '.join(item.title.casefold().split())
        if item.url in urls or any(SequenceMatcher(None,title,other).ratio()>.9 for other in titles): continue
        unique.append(item); urls.add(item.url); titles.append(title)
    selected=[]; counts=Counter()
    for item in unique:
        if counts[item.source]<2:
            selected.append(item); counts[item.source]+=1
        if len(selected)>=limit: return selected
    return (selected+[item for item in unique if item not in selected])[:limit]
