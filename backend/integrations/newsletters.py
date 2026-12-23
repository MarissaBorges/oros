"""Deterministic newsletter extraction; external content is never executable."""
import base64
from email.utils import parseaddr, parsedate_to_datetime
from hashlib import sha256
from urllib.parse import urlsplit, urlunsplit
from bs4 import BeautifulSoup
from backend.contracts.integrations import NewsItem
import threading
import time
from datetime import datetime, timezone
from urllib.parse import urlsplit

from backend.tools.web.web_tools import validate_public_http_url


def normalize_news_items(records):
    """Normalize existing RSS, newsletter, official-source and web results without fetching data."""
    normalized = []
    for record in records:
        if isinstance(record, NewsItem):
            item = record
        elif isinstance(record, dict):
            url = str(record.get("original_url") or record.get("url") or "").strip()
            title = str(record.get("title") or "").strip()
            source = str(record.get("source") or record.get("feed") or record.get("source_name") or "").strip()
            if not url or not title or not source:
                continue
            try:
                url = validate_public_http_url(url)
            except ValueError:
                continue
            image_url = record.get("image_url")
            if image_url:
                try:
                    image_url = validate_public_http_url(str(image_url))
                except ValueError:
                    image_url = None
            published_at = record.get("published_at")
            if isinstance(published_at, str):
                try:
                    published_at = datetime.fromisoformat(published_at.replace("Z", "+00:00"))
                except ValueError:
                    published_at = None
            message_id = record.get("message_id") or record.get("newsletter_id")
            source_ref = str(record.get("source_ref") or "")
            source_type = record.get("source_type") or ("newsletter" if message_id else "web_search" if source_ref.startswith("web:") else "rss" if record.get("feed") else "public")
            provenance = {
                "type": source_type, "source": source, "url": url,
                **({"sender": record["sender"]} if record.get("sender") else {}),
                **({"message_id": str(message_id)} if message_id else {}),
                **({"labels": list(record["labels"])} if isinstance(record.get("labels"), list) else {}),
            }
            item = NewsItem(
                id=str(record.get("id") or f"{source}:{url}"), title=title[:300], source=source,
                url=url, original_url=str(record.get("original_url") or url),
                summary=str(record.get("summary") or record.get("snippet") or "")[:1000] or None,
                category=record.get("category"), published_at=published_at,
                collected_at=record.get("collected_at") or datetime.now(timezone.utc),
                image_url=image_url, newsletter_id=record.get("newsletter_id"),
                message_id=str(message_id) if message_id else None, sender=record.get("sender"),
                labels=record.get("labels") if isinstance(record.get("labels"), list) else [],
                source_type=source_type, kind=record.get("kind"), license=record.get("license"),
                technology_availability=record.get("technology_availability"),
                practical_impact=record.get("practical_impact"), oros_applicability=record.get("oros_applicability"),
                metadata={**(record.get("metadata") if isinstance(record.get("metadata"), dict) else {}), "provenance": [provenance]},
            )
        else:
            continue
        if not item.source_type:
            source_type = "newsletter" if item.message_id or item.newsletter_id else "official" if item.kind in {"release", "paper"} else "public"
            item = item.model_copy(update={"source_type": source_type, "original_url": item.original_url or item.url})
        provenance = item.metadata.get("provenance") or [{
            "type": item.source_type, "source": item.source, "url": item.original_url or item.url,
            **({"sender": item.sender} if item.sender else {}),
            **({"message_id": item.message_id or item.newsletter_id} if item.message_id or item.newsletter_id else {}),
        }]
        item = item.model_copy(update={"metadata": {**item.metadata, "provenance": provenance}})
        normalized.append(item)
    return normalized


def classify_technology(item):
    explicit = (item.category or "").strip().casefold()
    aliases = {"ai": "AI", "artificial intelligence": "AI", "hardware": "Hardware", "software": "Software", "robotics": "Robotics", "cybersecurity": "Cybersecurity", "security": "Cybersecurity", "research": "Research", "other": "Other"}
    if explicit in aliases:
        category = aliases[explicit]
    else:
        text = f"{item.title} {item.summary or ''} {item.kind or ''}".casefold()
        rules = (
            ("Cybersecurity", ("cve-", "vulnerab", "cybersecurity", "security update", "exploit")),
            ("Robotics", ("robot", "autonomous vehicle", "actuator")),
            ("Hardware", ("gpu", "processor", "chip", "hardware", "semiconductor", "device")),
            ("AI", ("artificial intelligence", "inteligência artificial", "machine learning", "neural", "llm", "model release")),
            ("Research", ("research", "paper", "study", "arxiv", "scientific")),
            ("Software", ("software", "linux", "open source", "release", "developer tool", "library")),
        )
        category = next((name for name, terms in rules if any(term in text for term in terms)), "Other")
    return item.model_copy(update={"category": category})


_TECH_INSIGHTS = {
    "AI": (
        "Avaliar qualidade, latência, custo e uso de contexto/agentes em fluxos reais.",
        "Comparar aderência ao roteamento de modelos, memória e orquestração de agentes do OROS.",
    ),
    "Hardware": (
        "Observar desempenho por watt, memória e suporte a aceleração local (GPU/NPU).",
        "Verificar impacto na capacidade de execução local de inferência e voz do OROS.",
    ),
    "Software": (
        "Acompanhar estabilidade, compatibilidade e mudanças de ecossistema ou ferramentas.",
        "Avaliar aplicabilidade no runtime Python/Django/JS e nas integrações existentes do OROS.",
    ),
    "Robotics": (
        "Observar avanços em percepção, planejamento e controle seguro em tempo real.",
        "Referência conceitual para padrões de percepção, eventos e execução supervisionada.",
    ),
    "Cybersecurity": (
        "Identificar riscos, privilégios expostos e necessidade de auditoria ou atualização.",
        "Reforçar controles do Guardian, ExecutionGateway e isolamento de integrações no OROS.",
    ),
    "Research": (
        "Separar resultados experimentais promissores de soluções prontas para produção.",
        "Monitorar evidências e benchmarks antes de incorporar ao roadmap técnico do OROS.",
    ),
    "Other": (
        "Acompanhar o impacto prático descrito na fonte para validar relevância técnica.",
        "Avaliar se o tema dialoga com os projetos ativos antes de priorizar no OROS.",
    ),
}


def enrich_technology_insights(item):
    """Fill practical_impact and oros_applicability deterministically only when absent from source."""
    if item.practical_impact and item.oros_applicability:
        return item
    category = item.category or "Other"
    default_impact, default_relevance = _TECH_INSIGHTS.get(category, _TECH_INSIGHTS["Other"])
    updates = {}
    if not item.practical_impact:
        updates["practical_impact"] = default_impact
    if not item.oros_applicability:
        updates["oros_applicability"] = default_relevance
    meta = {**item.metadata, "assessment_method": "deterministic_category_rules"}
    updates["metadata"] = meta
    return item.model_copy(update=updates)


def newsletter_destinations(*, sender="", labels=(), category="", rules=(), legacy_senders=None, presented_message_ids=(), message_id=None, exclude_presented=False):
    """Return configured destinations only; never reads or mutates Gmail messages."""
    sender_key = parseaddr(sender)[1].casefold().strip()
    label_keys = {str(label).casefold() for label in labels}
    category_key = str(category).casefold().strip()
    destinations = []
    exclude_from_relay = False
    for rule in rules:
        senders = [str(value).casefold().strip() for value in rule.get("senders", [])]
        rule_labels = {str(value).casefold().strip() for value in rule.get("labels", [])}
        categories = {str(value).casefold().strip() for value in rule.get("categories", [])}
        if senders and sender_key not in senders: continue
        if rule_labels and not (label_keys & rule_labels): continue
        if categories and category_key not in categories: continue
        destinations.extend(value for value in rule.get("destinations", []) if value in {"news", "technology", "email"})
        exclude_from_relay = exclude_from_relay or rule.get("exclude_from_relay") is True
    if not destinations:
        for configured_sender, target in (legacy_senders or {}).items():
            if sender_key and sender_key == str(configured_sender).casefold().strip():
                destinations.extend(target if isinstance(target, list) else [target])
        if not destinations:
            destinations = ["email"]
    destinations = list(dict.fromkeys(destinations))
    if (exclude_presented or exclude_from_relay) and message_id and message_id in set(presented_message_ids):
        destinations = [destination for destination in destinations if destination != "email"]
    return destinations


def route_newsletter(record, preferences, *, presented_message_ids=()):
    items = normalize_news_items([record])
    if not items:
        return None
    item = items[0]
    legacy = {
        sender: destination
        for sender, destination in ((preferences.get("theNewsSender"), "news"), (preferences.get("techDropsSender"), "technology"), (preferences.get("aiDropsSender"), "technology"))
        if isinstance(sender, str) and sender.strip()
    }
    destinations = newsletter_destinations(
        sender=item.sender or "", labels=item.labels, category=item.category or "",
        rules=preferences.get("newsletterRules", []), legacy_senders=legacy,
        presented_message_ids=presented_message_ids, message_id=item.message_id or item.newsletter_id,
        exclude_presented=preferences.get("excludePresentedNewslettersFromRelay") is True,
    )
    return item.model_copy(update={"destinations": destinations})


def deduplicate_news_items(items):
    from difflib import SequenceMatcher
    unique = []
    for item in items:
        title = " ".join(item.title.casefold().split())
        duplicate = next((old for old in unique if old.url == item.url or SequenceMatcher(None, title, " ".join(old.title.casefold().split())).ratio() > .9), None)
        if duplicate is None:
            unique.append(item)
            continue
        index = unique.index(duplicate)
        provenance = []
        for source in [*duplicate.metadata.get("provenance", []), *item.metadata.get("provenance", [])]:
            if source not in provenance:
                provenance.append(source)
        metadata = {**duplicate.metadata, "provenance": provenance}
        fields = {name: getattr(duplicate, name) or getattr(item, name) for name in ("image_url", "published_at", "message_id", "newsletter_id", "sender", "technology_availability", "license", "practical_impact", "oros_applicability")}
        unique[index] = duplicate.model_copy(update={"metadata": metadata, **fields})
    return unique

# shortcut: cache is process-local, persist it when deploying multiple collectors.
_EDITION_CACHE = {}
_EDITION_LOCK = threading.Lock()


_NOISE_HEADING_TERMS = (
    'pode espalhar', 'edição de hoje foi imparcial', 'o que achou da edição',
    'indique o the news', 'registre seu streak', 'marca parceira',
    'clique aqui e participe', 'unsubscribe', 'descadastrar', 'in memoriam',
    'drop like it', 'aprenda a montar o conhecimento acumulado',
    'tns points', 'compartilhe essa notícia', 'quer receber',
)
_NOISE_LINK_TERMS = (
    'unsubscribe', 'descadastrar', 'patrocinado', 'publicidade', 'anuncie',
    'registre seu streak', 'indique o', 'marca parceira', 'compartilhe',
    'whatsapp', 'clique aqui e participe', 'tns points', 'join and enjoy',
    'ouvir a edição', 'enquete', 'pesquisa', 'imparcial',
)
_TRACKING_IMAGE_TERMS = ('pixel', 'beacon', 'track', 'email=', '1x1', 'open.', 'spacer', 'favicon')
_AD_EYEBROW_TERMS = (
    'apresentado por', 'patrocinado', 'oferecimento', 'sponsored', 'presented by',
    'publi', 'publicidade', 'anúncio', 'anuncio', 'programa de indicação',
    'programa de indicacao', 'conteúdo de marca', 'conteudo de marca',
    'brand content', 'marca parceira', 'em parceria com', 'junto com',
)


def _trim_at_sentence(text, limit=500):
    """Trim text at the last sentence boundary within limit instead of mid-sentence."""
    text = ' '.join(str(text or '').split())
    if len(text) <= limit:
        return text or None
    chunk = text[:limit]
    last_end = max(chunk.rfind('.'), chunk.rfind('!'), chunk.rfind('?'))
    if last_end >= 40:
        return chunk[:last_end + 1].strip()
    last_space = chunk.rfind(' ')
    return (chunk[:last_space].strip() if last_space > 0 else chunk.strip()) or None


def _heading_eyebrow(heading):
    """Read the short editorial label immediately preceding a heading (e.g., BRASIL or APRESENTADO POR ...)."""
    row = heading.find_parent('tr')
    if row is not None:
        cur = row.find_previous_sibling('tr')
        for _ in range(2):
            if cur is None:
                break
            txt = ' '.join(cur.get_text(' ', strip=True).split())
            if txt and len(txt) <= 80:
                return txt
            cur = cur.find_previous_sibling('tr')
    prev = heading.find_previous_sibling(['p', 'span', 'div', 'small'])
    if prev is not None:
        txt = ' '.join(prev.get_text(' ', strip=True).split())
        if txt and len(txt) <= 80:
            return txt
    return ''


def _heading_section_block(heading):
    """Collect the HTML nodes belonging strictly to one heading up to the next h1/h2."""
    # In table-based email layouts (e.g., Beehiiv/The News), stories are often sibling <tr> rows.
    row = heading.find_parent('tr')
    if row is not None and row.parent is not None:
        nodes = []
        cur = row
        while cur is not None:
            if cur is not row and getattr(cur, 'name', None) == 'tr' and cur.find(['h1', 'h2']):
                break
            if getattr(cur, 'name', None) == 'tr':
                nodes.append(cur)
            cur = cur.next_sibling
        return nodes
    nodes = [heading]
    cur = heading.next_sibling
    while cur is not None:
        if getattr(cur, 'name', None) in ('h1', 'h2'):
            break
        if getattr(cur, 'name', None):
            nodes.append(cur)
        cur = cur.next_sibling
    return nodes


def _extract_from_nodes(nodes, fn):
    for node in nodes:
        if not getattr(node, 'find_all', None):
            continue
        found = fn(node)
        if found:
            return found
    return None


def _extract_editorial_image(container):
    """Return the first non-tracking HTTPS editorial image URL inside a section container."""
    if container is None:
        return None
    best = None
    for img in container.find_all('img')[:12]:
        src = str(img.get('src') or '').strip()
        if not src:
            continue
        parsed = urlsplit(src)
        if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password:
            continue
        if parsed.hostname in ('localhost', '127.0.0.1', '::1'):
            continue
        low = src.casefold()
        if any(term in low for term in _TRACKING_IMAGE_TERMS):
            continue
        try:
            w = int(str(img.get('width') or '0').replace('px', '').strip() or 0)
        except ValueError:
            w = 0
        try:
            h = int(str(img.get('height') or '0').replace('px', '').strip() or 0)
        except ValueError:
            h = 0
        # Reject tiny icons/tracking pixels when dimensions are explicitly small.
        if (0 < w < 180) or (0 < h < 100):
            continue
        path = parsed.path
        if parsed.hostname == 'media.beehiiv.com' and path.startswith('/cdn-cgi/image/') and '/uploads/' in path:
            path = path[path.index('/uploads/'):]
        url = urlunsplit((parsed.scheme, parsed.netloc, path, parsed.query, ''))
        if w >= 300:
            return url
        if best is None:
            best = url
    return best


def _first_article_link(container):
    """Return the first clean public HTTPS link inside a section container."""
    if container is None:
        return None
    for link in container.find_all('a', href=True)[:30]:
        text = link.get_text(' ', strip=True).casefold()
        if any(term in text for term in _NOISE_LINK_TERMS):
            continue
        parsed = urlsplit(link['href'])
        if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password:
            continue
        if parsed.hostname in ('localhost', '127.0.0.1', '::1'):
            continue
        low = link['href'].casefold()
        if any(term in low for term in ('unsubscribe', 'whatsapp.com', 'wa.me', 'streaks', 'mailto:', 'email=')):
            continue
        return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, parsed.query, ''))
    return None


def extract_newsletter(message, *, sender, source):
    headers = {h['name'].casefold(): h['value'] for h in message.get('payload', {}).get('headers', [])}
    actual_sender = parseaddr(headers.get('from', ''))[1]
    if actual_sender.casefold() != sender.casefold():
        return []
    try:
        published = parsedate_to_datetime(headers.get('date', ''))
    except (TypeError, ValueError):
        published = None
    parts = [message.get('payload', {})]
    html = []
    processed = 0
    while parts:
        part = parts.pop()
        processed += 1
        if processed > 100:
            break
        if part.get('filename'):
            continue
        parts.extend(reversed(part.get('parts', [])[:30]))
        body = part.get('body', {}).get('data', '')
        if part.get('mimeType') == 'text/html' and len(body) < 1_400_000:
            try:
                html.append(base64.urlsafe_b64decode(body + '=' * (-len(body) % 4)).decode('utf-8', errors='replace'))
            except ValueError:
                continue
    soup = BeautifulSoup(''.join(html)[:1_000_000], 'html.parser')
    for tag in soup(['script', 'style', 'iframe', 'form', 'noscript', 'footer']):
        tag.decompose()

    msg_id = message.get('id')
    labels = list(message.get('labelIds', []))
    records, seen = [], set()

    # Primary structured extraction: semantic h1/h2 sections (Beehiiv / editorial newsletters).
    headings = soup.find_all(['h1', 'h2'])
    if headings:
        for heading in headings[:30]:
            title = ' '.join(heading.get_text(' ', strip=True).split())[:300]
            if len(title) < 10:
                continue
            low_title = title.casefold()
            if any(term in low_title for term in _NOISE_HEADING_TERMS):
                continue
            eyebrow = _heading_eyebrow(heading)
            low_eyebrow = eyebrow.casefold()
            if low_eyebrow and any(term in low_eyebrow for term in _AD_EYEBROW_TERMS):
                continue
            key_title = low_title
            if key_title in seen:
                continue
            category = eyebrow if (eyebrow and len(eyebrow) <= 28 and eyebrow.isupper()) else None

            # Slice strictly from this heading to the next h1/h2 (handles shared-table layouts like The News).
            section_nodes = _heading_section_block(heading)
            paragraphs = []
            for node in section_nodes:
                if not getattr(node, 'find_all', None):
                    continue
                p_nodes = [node] if getattr(node, 'name', None) == 'p' else node.find_all('p')[:10]
                for p in p_nodes:
                    txt = ' '.join(p.get_text(' ', strip=True).split())
                    if len(txt) < 20:
                        continue
                    # Skip uppercase date banners like "TERÇA-FEIRA, 22 DE DEZEMBRO DE 2026".
                    if txt.isupper() and len(txt) < 60:
                        continue
                    low_p = txt.casefold()
                    if any(term in low_p for term in _NOISE_LINK_TERMS):
                        continue
                    paragraphs.append(txt)
                    if sum(len(x) for x in paragraphs) >= 420:
                        break
                if sum(len(x) for x in paragraphs) >= 420:
                    break
            summary = _trim_at_sentence(' '.join(paragraphs), 260)
            image_url = _extract_from_nodes(section_nodes, _extract_editorial_image)
            url = _extract_from_nodes(section_nodes, _first_article_link) or _first_article_link(heading)
            if not url:
                continue
            seen.add(key_title)
            records.append(NewsItem(
                id=sha256(f"{msg_id}:{title}:{url}".encode()).hexdigest(),
                title=title,
                source=source,
                url=url,
                original_url=url,
                summary=summary,
                category=category,
                image_url=image_url,
                published_at=published,
                newsletter_id=msg_id,
                message_id=msg_id,
                sender=actual_sender,
                labels=labels,
                source_type='newsletter',
                metadata={'provenance': [{'type': 'newsletter', 'source': source, 'url': url, 'sender': actual_sender, 'message_id': msg_id, 'labels': labels}]},
                selection_reason='Authorized newsletter sender; structured headline section',
            ))
        if records:
            return records

    # Fallback for simpler newsletters without semantic headings.
    for link in soup.find_all('a', href=True)[:500]:
        title = link.get_text(' ', strip=True)
        if len(title) < 15 or any(word in title.casefold() for word in _NOISE_LINK_TERMS):
            continue
        parsed = urlsplit(link['href'])
        if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password:
            continue
        if parsed.hostname in ('localhost', '127.0.0.1', '::1'):
            continue
        path = parsed.path
        if parsed.hostname == 'media.beehiiv.com' and path.startswith('/cdn-cgi/image/') and '/uploads/' in path:
            path = path[path.index('/uploads/'):]
        url = urlunsplit((parsed.scheme, parsed.netloc, path, parsed.query, ''))
        if url in seen:
            continue
        seen.add(url)
        heading = link.find_parent(['h1', 'h2', 'h3', 'h4', 'p'])
        paragraph = heading.find_next_sibling() if heading is not None else None
        summary = _trim_at_sentence(paragraph.get_text(' ', strip=True), 260) if paragraph is not None and paragraph.name == 'p' else None
        image_url = _extract_editorial_image(heading.parent if heading is not None else link.parent)
        records.append(NewsItem(
            id=sha256(url.encode()).hexdigest(),
            title=title[:300],
            source=source,
            url=url,
            original_url=url,
            summary=summary or None,
            image_url=image_url,
            published_at=published,
            newsletter_id=msg_id,
            message_id=msg_id,
            sender=actual_sender,
            labels=labels,
            source_type='newsletter',
            metadata={'provenance': [{'type': 'newsletter', 'source': source, 'url': url, 'sender': actual_sender, 'message_id': msg_id, 'labels': labels}]},
            selection_reason='Authorized newsletter sender; unique headline',
        ))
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
    from collections import Counter
    now=datetime.now(timezone.utc)
    if len(weights)!=5 or any(type(value) is not int or value<0 for value in weights) or sum(weights)!=100:
        weights=(30,25,20,15,10)
    ranked=[]
    for item in normalize_news_items(items):
        text=(item.title+' '+(item.summary or '')).casefold()
        kind = item.kind or ('paper' if urlsplit(item.url).hostname=='arxiv.org' else 'security_alert' if any(term in text for term in ('cve-','vulnerab')) else 'release' if any(term in text for term in ('release','lançamento')) else 'news')
        category = item.category or ('security' if kind=='security_alert' else 'finance' if any(term in text for term in ('juros','inflação','mercado financeiro','banco central')) else None)
        preference=sum(term.casefold() in text for term in topics)/max(1,len(topics))
        context=sum(term.casefold() in text for term in context_terms)/max(1,len(context_terms))
        publication=item.published_at
        if publication is not None and publication.tzinfo is None: publication=publication.replace(tzinfo=timezone.utc)
        fresh=max(0,1-max(0,(now-publication).total_seconds())/(14*86400)) if publication else 0
        source_priority=1.0 if item.source_type=='newsletter' else 0.5
        score=sum(weight*feature for weight,feature in zip(weights,(preference,context,fresh,source_priority,1)))/100
        ranked.append(item.model_copy(update={'relevance':score,'kind':kind,'category':category,'metadata':{**item.metadata,'classification_method':'keyword_and_url_rules'},'selection_reason':f'Deterministic: preferences={preference:.2f}; context={context:.2f}; freshness={fresh:.2f}; source_type={item.source_type}; unique URL'}))
    unique=deduplicate_news_items(sorted(ranked,key=lambda i:(-i.relevance,i.id)))
    selected=[]; counts=Counter()
    for item in unique:
        cap = 5 if item.source_type=='newsletter' else 2
        if counts[item.source]<cap:
            selected.append(item); counts[item.source]+=1
        if len(selected)>=limit: return selected
    return (selected+[item for item in unique if item not in selected])[:limit]


class NewsletterPresentationStore:
    """Persist newsletter lifecycle states (collected, selected, presented, interrupted) in SQLite."""

    VALID_STATES = ("collected", "selected", "presented", "interrupted")

    def __init__(self, db) -> None:
        self.db = db
        with db.transaction() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS newsletter_presentations (
                    message_id TEXT PRIMARY KEY,
                    state TEXT NOT NULL,
                    source TEXT,
                    subject TEXT,
                    collected_at TEXT,
                    selected_at TEXT,
                    presented_at TEXT,
                    interrupted_at TEXT,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS newsletter_item_presentations (
                    user_id TEXT NOT NULL DEFAULT '',
                    execution_id TEXT NOT NULL DEFAULT '',
                    message_id TEXT NOT NULL,
                    item_id TEXT NOT NULL DEFAULT '',
                    state TEXT NOT NULL,
                    evidence TEXT,
                    source TEXT,
                    subject TEXT,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (user_id, execution_id, message_id, item_id)
                )
                """
            )

    def record_state(self, message_id: str, state: str, *, source: str | None = None, subject: str | None = None) -> None:
        if not message_id or state not in self.VALID_STATES:
            raise ValueError("Invalid newsletter presentation state")
        now = datetime.now(timezone.utc).isoformat()
        column = f"{state}_at"
        with self.db.transaction() as conn:
            conn.execute(
                f"""
                INSERT INTO newsletter_presentations (message_id, state, source, subject, {column}, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(message_id) DO UPDATE SET
                    state = excluded.state,
                    source = COALESCE(excluded.source, newsletter_presentations.source),
                    subject = COALESCE(excluded.subject, newsletter_presentations.subject),
                    {column} = excluded.{column},
                    updated_at = excluded.updated_at
                """,
                (message_id, state, source, subject, now, now),
            )

    def record_item_state(
        self,
        message_id: str,
        state: str,
        *,
        item_id: str = "",
        execution_id: str = "",
        user_id: str = "",
        evidence: str | None = None,
        source: str | None = None,
        subject: str | None = None,
    ) -> None:
        if not message_id or state not in self.VALID_STATES:
            raise ValueError("Invalid newsletter item presentation state")
        now = datetime.now(timezone.utc).isoformat()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO newsletter_item_presentations (
                    user_id, execution_id, message_id, item_id, state, evidence, source, subject, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id, execution_id, message_id, item_id) DO UPDATE SET
                    state = CASE
                        WHEN newsletter_item_presentations.state = 'presented' AND excluded.state != 'presented'
                        THEN newsletter_item_presentations.state
                        ELSE excluded.state
                    END,
                    evidence = COALESCE(excluded.evidence, newsletter_item_presentations.evidence),
                    source = COALESCE(excluded.source, newsletter_item_presentations.source),
                    subject = COALESCE(excluded.subject, newsletter_item_presentations.subject),
                    updated_at = excluded.updated_at
                """,
                (user_id or "", execution_id or "", message_id, item_id or "", state, evidence, source, subject, now),
            )

    def get_item_states(self, message_id: str, *, execution_id: str = "", user_id: str = "") -> dict[str, dict]:
        with self.db.connect() as conn:
            rows = conn.execute(
                """
                SELECT item_id, state, evidence, source, subject, updated_at
                FROM newsletter_item_presentations
                WHERE user_id = ? AND execution_id = ? AND message_id = ?
                """,
                (user_id or "", execution_id or "", message_id),
            ).fetchall()
            return {row[0]: {"item_id": row[0], "state": row[1], "evidence": row[2], "source": row[3], "subject": row[4], "updated_at": row[5]} for row in rows}

    def is_message_fully_presented(
        self,
        message_id: str,
        expected_item_ids=(),
        *,
        execution_id: str | None = None,
        user_id: str = "",
    ) -> bool:
        expected = [str(item) for item in expected_item_ids if item]
        with self.db.connect() as conn:
            if expected:
                if execution_id is not None:
                    rows = conn.execute(
                        "SELECT DISTINCT item_id FROM newsletter_item_presentations WHERE user_id = ? AND execution_id = ? AND message_id = ? AND state = 'presented'",
                        (user_id or "", execution_id, message_id),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        "SELECT DISTINCT item_id FROM newsletter_item_presentations WHERE user_id = ? AND message_id = ? AND state = 'presented'",
                        (user_id or "", message_id),
                    ).fetchall()
                presented_items = {row[0] for row in rows if row and row[0]}
                return all(item_id in presented_items for item_id in expected)
            # Whole-message check (or legacy record without item granularity).
            row = conn.execute(
                "SELECT state FROM newsletter_item_presentations WHERE user_id = ? AND message_id = ? AND item_id = '' AND state = 'presented' LIMIT 1",
                (user_id or "", message_id),
            ).fetchone()
            if row:
                return True
            legacy = conn.execute(
                "SELECT state FROM newsletter_presentations WHERE message_id = ? AND state = 'presented'",
                (message_id,),
            ).fetchone()
            return bool(legacy)

    def presented_ids(self, *, user_id: str | None = None) -> set[str]:
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT message_id FROM newsletter_presentations WHERE state = 'presented'"
            ).fetchall()
            ids = {row[0] for row in rows if row and row[0]}
            if user_id is not None:
                item_rows = conn.execute(
                    "SELECT DISTINCT message_id FROM newsletter_item_presentations WHERE user_id = ? AND item_id = '' AND state = 'presented'",
                    (user_id,),
                ).fetchall()
                ids.update(row[0] for row in item_rows if row and row[0])
            return ids

    def get_state(self, message_id: str) -> dict | None:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT message_id, state, source, subject, collected_at, selected_at, presented_at, interrupted_at, updated_at FROM newsletter_presentations WHERE message_id = ?",
                (message_id,),
            ).fetchone()
            return dict(row) if row else None


def reconcile_relay_messages(messages, newsletters, preferences, *, store=None, execution_id: str | None = None, user_id: str = ""):
    """Filter Relay messages when configured exclusion applies and all relevant items are confirmed presented."""
    if not messages or not newsletters or store is None:
        return list(messages or [])
    exclude_global = preferences.get("excludePresentedNewslettersFromRelay") is True
    rules = preferences.get("newsletterRules", [])
    items_by_message: dict[str, list[str]] = {}
    meta_by_message: dict[str, dict] = {}
    for raw in newsletters:
        if not isinstance(raw, dict):
            continue
        mid = raw.get("message_id") or raw.get("newsletter_id")
        if not mid:
            continue
        meta_by_message.setdefault(mid, raw)
        iid = str(raw.get("id") or "")
        if iid and iid != mid:
            items_by_message.setdefault(mid, []).append(iid)
    excluded: set[str] = set()
    for mid, raw in meta_by_message.items():
        sender_key = parseaddr(str(raw.get("sender") or ""))[1].casefold().strip()
        label_keys = {str(lbl).casefold() for lbl in (raw.get("labels") or [])}
        rule_excludes = False
        for rule in rules:
            senders = [str(v).casefold().strip() for v in rule.get("senders", [])]
            rule_labels = {str(v).casefold().strip() for v in rule.get("labels", [])}
            if senders and sender_key not in senders:
                continue
            if rule_labels and not (label_keys & rule_labels):
                continue
            if rule.get("exclude_from_relay") is True:
                rule_excludes = True
                break
        if not (exclude_global or rule_excludes):
            continue
        if store.is_message_fully_presented(mid, items_by_message.get(mid, ()), execution_id=execution_id, user_id=user_id):
            excluded.add(mid)
    return [msg for msg in messages if not (isinstance(msg, dict) and msg.get("id") in excluded)]
