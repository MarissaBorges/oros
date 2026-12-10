"""Local research extraction and report generation."""

from __future__ import annotations

import html
import json
import re
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote_plus, urljoin
from urllib.request import Request, urlopen


class _TextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.text = []
        self.links = []

    def handle_data(self, data: str) -> None:
        if data.strip():
            self.text.append(data.strip())

    def handle_starttag(self, tag: str, attrs):
        if tag.lower() == "a":
            href = dict(attrs).get("href")
            if href:
                self.links.append(href)


class _DuckDuckGoResultsParser(HTMLParser):
    """Parse result anchors by class, independent of HTML attribute order."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.results: list[dict[str, str]] = []
        self._capture: str | None = None
        self._depth = 0
        self._parts: list[str] = []
        self._href = ""

    def handle_starttag(self, tag: str, attrs) -> None:
        attributes = dict(attrs)
        classes = set((attributes.get("class") or "").split())
        if self._capture:
            self._depth += 1
            return
        if tag.lower() == "a" and classes.intersection({"result__a", "result__title"}):
            self._capture = "title"
            self._depth = 1
            self._parts = []
            self._href = attributes.get("href") or ""
        elif classes.intersection({"result__snippet", "result-snippet"}):
            self._capture = "snippet"
            self._depth = 1
            self._parts = []

    def handle_endtag(self, tag: str) -> None:
        if not self._capture:
            return
        self._depth -= 1
        if self._depth > 0:
            return
        value = " ".join(" ".join(self._parts).split())
        if self._capture == "title" and value and self._href:
            self.results.append({"title": value, "url": html.unescape(self._href), "snippet": ""})
        elif self._capture == "snippet" and value and self.results:
            self.results[-1]["snippet"] = value
        self._capture = None
        self._parts = []
        self._href = ""

    def handle_data(self, data: str) -> None:
        if self._capture and data.strip():
            self._parts.append(data.strip())


def search(query: str, max_results: int = 8) -> list[dict]:
    url = f"https://html.duckduckgo.com/html/?q={quote_plus(query)}"
    request = Request(url, headers={"User-Agent": "Mozilla/5.0 OROSResearch/1.0"})
    with urlopen(request, timeout=30) as response:
        raw = response.read().decode("utf-8", errors="replace")
    parser = _DuckDuckGoResultsParser()
    parser.feed(raw)
    if not parser.results and re.search(r"anomaly\.js|captcha|unfortunately, bots|automated requests", raw, re.IGNORECASE):
        raise RuntimeError("DuckDuckGo bloqueou a consulta com uma verificação anti-bot.")
    results = []
    for item in parser.results:
        target = item["url"]
        if target.startswith("//duckduckgo.com/l/?"):
            from urllib.parse import parse_qs, urlparse
            target = parse_qs(urlparse(target).query).get("uddg", [target])[0]
        if not target.startswith(("https://", "http://")):
            continue
        results.append({"title": item["title"], "url": target, "snippet": item["snippet"]})
        if len(results) >= max_results:
            break
    return results


def extract(url: str, max_chars: int = 15000) -> dict:
    request = Request(url, headers={"User-Agent": "Mozilla/5.0 OROSResearch/1.0"})
    with urlopen(request, timeout=30) as response:
        content_type = response.headers.get_content_type()
        raw = response.read().decode("utf-8", errors="replace")
    if content_type not in {"text/html", "text/plain"}:
        return {"ok": False, "error": f"Unsupported content type: {content_type}"}
    parser = _TextParser()
    parser.feed(raw)
    text = "\n".join(parser.text)
    title = re.search(r"<title[^>]*>(.*?)</title>", raw, re.I | re.S)
    title_text = re.sub(r"<[^>]+>", "", html.unescape(title.group(1))).strip() if title else url
    return {"ok": True, "url": url, "title": title_text, "text": text[:max_chars]}


def create_report(query: str, results: list[dict], vault_root: Path) -> dict:
    now = datetime.now()
    folder = vault_root / "05 Recursos" / "OROS" / "Pesquisas"
    folder.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^A-Za-z0-9À-ÿ]+", "-", query).strip("-")[:80] or "Pesquisa"
    path = folder / f"{now.strftime('%Y-%m-%d')}-{safe_name}.md"
    lines = [
        f"# Pesquisa: {query}",
        "",
        f"Gerado pelo OROS em {now.isoformat(timespec='minutes')}",
        "",
        "## Fontes",
        "",
    ]
    for result in results:
        lines.extend([
            f"### {result['title']}",
            f"- URL: {result['url']}",
            f"- Resumo: {result.get('snippet', '')}",
            "",
        ])
    path.write_text("\n".join(lines), encoding="utf-8")
    return {"ok": True, "path": str(path.relative_to(vault_root)), "absolute_path": str(path)}
