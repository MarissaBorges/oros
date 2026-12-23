"""Small, bounded RSS fallback for public event information."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
import re
from threading import Lock
from xml.etree import ElementTree

import httpx

from backend.tools.web.web_tools import validate_public_http_url


# Only feeds verified as public HTTPS endpoints are selectable by event configuration.
FEEDS = {
    "agencia_brasil": "https://agenciabrasil.ebc.com.br/rss/ultimasnoticias/feed.xml",
    "agencia_brasil_economia": "https://agenciabrasil.ebc.com.br/rss/economia/feed.xml",
    "bbc_news": "https://feeds.bbci.co.uk/news/rss.xml",
    "openai_news": "https://openai.com/news/rss.xml",
}


class RssSource:
    def __init__(self) -> None:
        self._lock = Lock()
        self._cache: dict[str, tuple[datetime, list[dict[str, str]]]] = {}

    def collect(self, keys: list[str], *, limit: int, topics: list[str] | None = None) -> tuple[list[dict[str, str]], bool, list[str]]:
        now = datetime.now(timezone.utc)
        records: list[dict[str, str]] = []
        errors: list[str] = []
        cached = True
        for key in keys:
            url = FEEDS.get(key)
            if url is None:
                errors.append(f"Unknown RSS source: {key}")
                continue
            with self._lock:
                entry = self._cache.get(key)
                if entry and now - entry[0] < timedelta(minutes=15):
                    items = entry[1]
                else:
                    cached = False
                    try:
                        items = self._fetch(key, url, now)
                    except (httpx.HTTPError, ValueError, ElementTree.ParseError) as exc:
                        errors.append(f"{key}: {type(exc).__name__}")
                        continue
                    self._cache[key] = (now, items)
            records.extend(items)
        seen: set[str] = set()
        selected = []
        topic_words = [word.casefold() for word in (topics or []) if word.strip()]
        for item in sorted(records, key=lambda row: row["published_at"], reverse=True):
            if item["url"] in seen:
                continue
            seen.add(item["url"])
            if topic_words and not any(word in (item["title"] + " " + item["snippet"]).casefold() for word in topic_words):
                continue
            selected.append(item)
            if len(selected) >= limit:
                break
        return selected, cached, errors

    @staticmethod
    def _fetch(key: str, url: str, now: datetime) -> list[dict[str, str]]:
        validate_public_http_url(url)
        with httpx.Client(timeout=8, follow_redirects=False) as client:
            with client.stream("GET", url, headers={"User-Agent": "OROS-Events/1.0"}) as response:
                response.raise_for_status()
                if response.status_code in {301, 302, 303, 307, 308}:
                    raise ValueError("Feed redirect refused")
                chunks = []
                size = 0
                for chunk in response.iter_bytes():
                    size += len(chunk)
                    if size > 1_000_000:
                        raise ValueError("Feed exceeds 1 MB")
                    chunks.append(chunk)
        body = b"".join(chunks)
        if b"<!DOCTYPE" in body.upper() or b"<!ENTITY" in body.upper():
            raise ValueError("XML entities refused")
        root = ElementTree.fromstring(body)
        result = []
        for item in root.findall(".//item")[:80]:
            title = (item.findtext("title") or "").strip()[:300]
            link = (item.findtext("link") or "").strip()
            if not title:
                continue
            try:
                link = validate_public_http_url(link)
            except ValueError:
                continue
            try:
                published = parsedate_to_datetime(item.findtext("pubDate") or "").astimezone(timezone.utc)
            except (TypeError, ValueError):
                continue
            if not now - timedelta(days=14) <= published <= now + timedelta(days=1):
                continue
            raw_desc = " ".join(unescape(re.sub(r"<[^>]+>", " ", item.findtext("description") or "")).split())
            from backend.integrations.newsletters import _trim_at_sentence
            description = _trim_at_sentence(raw_desc, 320) or ""
            image_url = None
            enclosure = item.find("enclosure")
            for candidate in (
                enclosure if enclosure is not None and (enclosure.get("type") or "").startswith("image/") else None,
                item.find("{http://search.yahoo.com/mrss/}content"),
                item.find("{http://search.yahoo.com/mrss/}thumbnail"),
            ):
                if candidate is None:
                    continue
                raw_image = candidate.get("url")
                if raw_image:
                    try:
                        image_url = validate_public_http_url(raw_image)
                    except ValueError:
                        image_url = None
                    if image_url:
                        break
            category = next((value.text.strip() for value in item.findall("category") if value.text and value.text.strip()), None)
            result.append({"title": title, "url": link, "original_url": link, "snippet": description, "category": category, "published_at": published.isoformat(), "collected_at": now.isoformat(), "feed": key, "source_type": "rss", **({"image_url": image_url} if image_url else {})})
        return result
