"""Rule-driven Web Enrichment Engine with SSRF protection, Schema.org extraction, and parallel execution."""

from __future__ import annotations

import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Callable
from urllib.parse import urlsplit

import httpx
from bs4 import BeautifulSoup
from pydantic import Field

from backend.contracts.common import BaseContract
from backend.research_runtime.connectors import SearchConnector
from backend.spector.security import UnsafeURLError, sanitize_untrusted_text, validate_public_url

from .entity_resolution import EntityCandidate, ResolvedEntity
from .evidence import (
    SOURCE_RELIABILITY,
    merge_field_evidence,
    record_not_found,
    record_unavailable,
)
from .normalization import (
    _BLOCKED_WEB_DOMAINS,
    _DIRECTORY_DOMAINS,
    _RE_PHONE_BR,
    classify_digital_url,
    extract_cnpjs_from_text,
    is_corporate_domain,
    is_social_or_directory_url,
    normalize_address,
    normalize_category,
    normalize_company_name,
    normalize_domain,
    normalize_phone,
    normalize_text,
)
from .schemas import FieldAttribute, FieldEvidence, FieldStatus

try:
    from selectolax.parser import HTMLParser as _SelectolaxParser
except ImportError:  # pragma: no cover - optional dependency
    _SelectolaxParser = None

try:
    import trafilatura as _trafilatura
except ImportError:  # pragma: no cover - optional dependency
    _trafilatura = None

_RE_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_RE_WHATSAPP_URL = re.compile(
    r"https?://(?:wa\.me|api\.whatsapp\.com|whatsapp\.com/send)[^\s\"'<>]*",
    re.IGNORECASE,
)
_CATEGORY_PT_LABELS: dict[str, str] = {
    "architecture_design": "arquitetura",
    "dentistry": "odontologia",
    "food_service": "restaurante",
    "engineering": "engenharia",
    "fitness": "academia",
    "healthcare": "clinica",
    "legal": "advocacia",
    "accounting": "contabilidade",
    "beauty": "estetica",
    "retail": "comercio",
}
_CAPTCHA_MARKERS = (
    "cf-turnstile",
    "g-recaptcha",
    "hcaptcha",
    "verify you are human",
    "attention required! | cloudflare",
    "captcha",
)
_INTERACTIVE_CAPTCHA_TEXT_MARKERS = (
    "verify you are human",
    "verifique se você é humano",
    "attention required! | cloudflare",
    "i am not a robot",
    "não sou um robô",
    "complete the captcha",
    "captcha",
)
_ANTI_BOT_TITLE_MARKERS = (
    "um momento",
    "just a moment",
    "checking your browser",
    "attention required",
)
_ANTI_BOT_TEXT_MARKERS = (
    "executando verificação de segurança",
    "proteção contra bots maliciosos",
    "verificando se você é humano",
    "aguarde enquanto verificamos",
    "checking if the site connection is secure",
)
_ACCESS_DENIED_TEXT_MARKERS = (
    "access denied",
    "403 forbidden",
    "request blocked",
    "acesso negado",
)
_SOCIAL_LOGIN_WALL_MARKERS = (
    "log in to instagram",
    "entrar • instagram",
    "entrar no instagram",
    "log into facebook",
    "entre no facebook",
    "create new account",
    "faça login para continuar",
)


def classify_page_access(html: str, *, status_code: int | None = None) -> tuple[str, str]:
    """Classify page access state without false positives from <script> config keys.

    Returns (state, reason) where state is one of:
    'ok', 'access_denied', 'captcha_interactive', 'anti_bot_challenge'.
    """
    sample = (html or "")[:60_000]
    raw_low = sample.casefold()

    # Extract <title> and visible text (scripts/styles stripped) to ignore JS config keys like PUBLIC_RECAPTCHA_KEY.
    title_low = ""
    visible_low = ""
    if sample.strip():
        soup = BeautifulSoup(sample, "html.parser")
        if soup.title and soup.title.string:
            title_low = " ".join(soup.title.string.split()).casefold()
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        visible_low = " ".join(soup.get_text(" ", strip=True).split()).casefold()
    visible_len = len(visible_low)

    if status_code in (401, 403, 429):
        if any(m in visible_low or m in title_low for m in _INTERACTIVE_CAPTCHA_TEXT_MARKERS) or any(
            m in raw_low for m in ("cf-turnstile", "g-recaptcha", "h-captcha", "hcaptcha")
        ):
            return "captcha_interactive", f"http_{status_code}_captcha"
        if any(m in title_low for m in _ANTI_BOT_TITLE_MARKERS) or any(
            m in visible_low for m in _ANTI_BOT_TEXT_MARKERS
        ):
            return "anti_bot_challenge", f"http_{status_code}_anti_bot"
        return "access_denied", f"http_{status_code}"

    # Short interstitial anti-bot challenge (Cloudflare / security check)
    if any(m in title_low for m in _ANTI_BOT_TITLE_MARKERS) or any(
        m in visible_low for m in _ANTI_BOT_TEXT_MARKERS
    ):
        return "anti_bot_challenge", "cloudflare_or_security_check"
    if visible_len < 800 and any(m in raw_low for m in ("cf-browser-verification", "challenge-platform")):
        return "anti_bot_challenge", "challenge_platform_interstitial"

    # Interactive CAPTCHA only on short interstitials or visible text/title (never <script> JSON on full HTTP 200 pages)
    if visible_len < 800 and (
        any(m in visible_low or m in title_low for m in _INTERACTIVE_CAPTCHA_TEXT_MARKERS)
        or any(m in raw_low for m in ("cf-turnstile", "g-recaptcha", "h-captcha", "hcaptcha"))
    ):
        return "captcha_interactive", "interactive_captcha_detected"

    if status_code == 503 and visible_len < 600:
        return "access_denied", "http_503"
    if visible_len < 600 and any(m in visible_low or m in title_low for m in _ACCESS_DENIED_TEXT_MARKERS):
        return "access_denied", "explicit_access_denied"
    if visible_len < 450 and any(m in visible_low or m in title_low for m in _SOCIAL_LOGIN_WALL_MARKERS):
        return "access_denied", "login_wall_required"

    return "ok", ""


def _is_captcha_or_block(html: str, status_code: int | None = None) -> bool:
    state, _ = classify_page_access(html, status_code=status_code)
    return state in {"access_denied", "captcha_interactive", "anti_bot_challenge"}
_MAX_HTML_BYTES = 1_048_576


class PageExtraction(BaseContract):
    """Structured commercial data extracted from an external web page (untrusted data)."""

    url: str
    title: str = ""
    description: str = ""
    text_excerpt: str = ""
    json_ld: list[dict[str, Any]] = Field(default_factory=list)
    emails: list[str] = Field(default_factory=list)
    phones: list[str] = Field(default_factory=list)
    whatsapp_links: list[str] = Field(default_factory=list)
    social_profiles: dict[str, str] = Field(default_factory=dict)
    cnpjs: list[str] = Field(default_factory=list)
    services: list[str] = Field(default_factory=list)
    opening_hours: list[str] = Field(default_factory=list)
    access_blocked: bool = False


class WebEnrichmentResult(BaseContract):
    entity_id: str
    website: str | None = None
    domain_identity_score: float = 0.0
    field_attributes: dict[str, FieldAttribute] = Field(default_factory=dict)
    checked_queries: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    used_playwright: bool = False


def build_enrichment_queries(candidate: EntityCandidate) -> list[str]:
    """Generate deterministic targeted queries without calling an LLM."""
    norm_name = normalize_company_name(candidate.name)
    brand_tokens = set(norm_name.tokens)
    brand_display = " ".join(
        w for w in candidate.name.strip().split() if normalize_text(w) in brand_tokens
    ) or norm_name.brand_core or candidate.name.strip()

    cat_family = normalize_category(candidate.category or candidate.name)
    cat_pt = _CATEGORY_PT_LABELS.get(cat_family or "", "")
    city = (candidate.city or "").strip()

    queries: list[str] = []
    if cat_pt or city:
        queries.append(" ".join(p for p in (f'"{brand_display}"', cat_pt, city) if p))
    if city:
        queries.append(f'"{brand_display}" {city} site oficial')
    else:
        queries.append(f'"{brand_display}" site oficial')
    queries.append(" ".join(p for p in (f'"{brand_display}"', cat_pt, "contato") if p))
    if city:
        queries.append(f'"{brand_display}" {city} CNPJ')
    else:
        queries.append(f'"{brand_display}" CNPJ')
    queries.append(" ".join(p for p in (f'"{brand_display}"', "Instagram", cat_pt) if p))
    if candidate.address:
        street = normalize_address(candidate.address).street
        if street:
            queries.append(f'"{brand_display}" "{street}"')

    return list(dict.fromkeys(queries))[:6]


def _classify_social_link(url: str) -> str | None:
    lower = url.lower()
    if "instagram.com" in lower:
        return "instagram"
    if "facebook.com" in lower or "fb.com" in lower:
        return "facebook"
    if "linkedin.com" in lower:
        return "linkedin"
    if "youtube.com" in lower or "youtu.be" in lower:
        return "youtube"
    return None


def extract_structured_page_data(
    html: str,
    url: str,
    *,
    status_code: int | None = None,
) -> PageExtraction:
    """Extract metadata, JSON-LD, contacts, social links, and sanitized text from HTML."""
    blocked = _is_captcha_or_block(html, status_code=status_code)
    if blocked:
        return PageExtraction(url=url, access_blocked=True)

    title = ""
    description = ""
    raw_json_ld: list[str] = []
    links: list[str] = []
    services: list[str] = []

    if _SelectolaxParser is not None:
        tree = _SelectolaxParser(html)
        t_node = tree.css_first("title")
        if t_node:
            title = t_node.text(strip=True)
        for meta in tree.css("meta"):
            if meta.attributes.get("name", "").lower() == "description":
                description = meta.attributes.get("content", "") or ""
                break
        for script in tree.css('script[type="application/ld+json"]'):
            raw_json_ld.append(script.text() or "")
        for anchor in tree.css("a[href]"):
            href = (anchor.attributes.get("href") or "").strip()
            if href:
                links.append(href)
        for heading in tree.css("h2, h3"):
            txt = sanitize_untrusted_text(heading.text(strip=True), max_length=100)
            if 3 <= len(txt) <= 80:
                services.append(txt)
        fallback_text = tree.body.text(separator=" ", strip=True) if tree.body else ""
    else:
        soup = BeautifulSoup(html, "html.parser")
        if soup.title and soup.title.string:
            title = soup.title.string.strip()
        meta_desc = soup.find("meta", attrs={"name": re.compile("^description$", re.I)})
        if meta_desc and meta_desc.get("content"):
            description = str(meta_desc["content"]).strip()
        for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
            raw_json_ld.append(script.string or script.get_text() or "")
        for anchor in soup.find_all("a", href=True):
            links.append(str(anchor["href"]).strip())
        for heading in soup.find_all(["h2", "h3"]):
            txt = sanitize_untrusted_text(heading.get_text(" ", strip=True), max_length=100)
            if 3 <= len(txt) <= 80:
                services.append(txt)
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        fallback_text = soup.get_text(" ", strip=True)

    main_text = ""
    if _trafilatura is not None:
        try:
            main_text = _trafilatura.extract(html) or ""
        except Exception:
            main_text = ""
    if not main_text:
        main_text = fallback_text

    safe_title = sanitize_untrusted_text(title, max_length=240)
    safe_desc = sanitize_untrusted_text(description, max_length=500)
    safe_excerpt = sanitize_untrusted_text(main_text, max_length=2500)

    json_ld_items: list[dict[str, Any]] = []
    emails: list[str] = []
    phones: list[str] = []
    whatsapp_links: list[str] = []
    social_profiles: dict[str, str] = {}
    opening_hours: list[str] = []

    def _ingest_ld_node(node: Any) -> None:
        if isinstance(node, list):
            for sub in node:
                _ingest_ld_node(sub)
            return
        if not isinstance(node, dict):
            return
        if "@graph" in node and isinstance(node["@graph"], list):
            _ingest_ld_node(node["@graph"])
        json_ld_items.append(node)
        if node.get("email"):
            emails.append(str(node["email"]).replace("mailto:", "").strip())
        if node.get("telephone"):
            phones.append(str(node["telephone"]).strip())
        same_as = node.get("sameAs")
        if isinstance(same_as, str):
            same_as = [same_as]
        if isinstance(same_as, list):
            for s_url in same_as:
                if isinstance(s_url, str) and s_url.startswith(("http://", "https://")):
                    links.append(s_url)
        oh = node.get("openingHours")
        if isinstance(oh, str):
            opening_hours.append(oh)
        elif isinstance(oh, list):
            opening_hours.extend(str(x) for x in oh if x)

    for raw_block in raw_json_ld:
        try:
            parsed = json.loads(raw_block)
            _ingest_ld_node(parsed)
        except Exception:
            continue

    corpus = f"{safe_title}\n{safe_desc}\n{safe_excerpt}"
    emails.extend(_RE_EMAIL.findall(corpus))
    for match in _RE_PHONE_BR.findall(corpus):
        phones.append(match.strip())

    for href in links:
        lower_href = href.lower()
        if lower_href.startswith("mailto:"):
            emails.append(href[7:].split("?", 1)[0].strip())
            continue
        if lower_href.startswith("tel:"):
            phones.append(href[4:].strip())
            continue
        if _RE_WHATSAPP_URL.match(href):
            whatsapp_links.append(href)
            social_profiles.setdefault("whatsapp", href)
            continue
        if href.startswith(("http://", "https://")):
            s_key = _classify_social_link(href)
            if s_key and s_key not in social_profiles:
                social_profiles[s_key] = href

    whatsapp_links.extend(_RE_WHATSAPP_URL.findall(corpus))
    if whatsapp_links and "whatsapp" not in social_profiles:
        social_profiles["whatsapp"] = whatsapp_links[0]

    # Normalize & deduplicate phones/emails
    norm_phones: list[str] = []
    seen_p: set[str] = set()
    for p in phones:
        np = normalize_phone(p)
        key = np.digits if np else re.sub(r"\D+", "", p)
        if key and key not in seen_p:
            seen_p.add(key)
            norm_phones.append(p)

    clean_emails = list(dict.fromkeys(e.lower() for e in emails if "@" in e and not e.endswith((".png", ".jpg"))))
    cnpjs = extract_cnpjs_from_text(corpus)

    return PageExtraction(
        url=url,
        title=safe_title,
        description=safe_desc,
        text_excerpt=safe_excerpt,
        json_ld=json_ld_items,
        emails=clean_emails,
        phones=norm_phones,
        whatsapp_links=list(dict.fromkeys(whatsapp_links)),
        social_profiles=social_profiles,
        cnpjs=cnpjs,
        services=list(dict.fromkeys(services))[:12],
        opening_hours=list(dict.fromkeys(opening_hours)),
        access_blocked=False,
    )


def validate_domain_identity(
    url: str, page: PageExtraction, candidate: EntityCandidate
) -> float:
    """Compute deterministic domain-to-company identity confidence (0.0..1.0)."""
    if page.access_blocked or not is_corporate_domain(url):
        return 0.0

    norm_name = normalize_company_name(candidate.name)
    brand_tokens = [t for t in norm_name.tokens if len(t) >= 3]
    compact_brand = "".join(norm_name.tokens)

    host = normalize_domain(url) or ""
    compact_host = re.sub(r"[^a-z0-9]", "", host.split(".")[0])

    ld_names = " ".join(str(item.get("name") or "") for item in page.json_ld)
    haystack = normalize_text(f"{page.title} {page.description} {ld_names} {page.text_excerpt}")

    score = 0.0
    if compact_brand and len(compact_brand) >= 5 and compact_brand in compact_host:
        score += 0.55
    elif brand_tokens:
        hits = sum(1 for tok in brand_tokens if tok in host or tok in haystack)
        score += 0.50 * (hits / len(brand_tokens))

    if candidate.city and normalize_text(candidate.city) in haystack:
        score += 0.20

    if candidate.cnpj:
        clean_cnpj = re.sub(r"\D+", "", candidate.cnpj)
        if clean_cnpj in page.cnpjs:
            score += 0.35

    if candidate.phone:
        cand_phone = normalize_phone(candidate.phone)
        if cand_phone:
            for p in page.phones:
                np = normalize_phone(p)
                if np and np.digits == cand_phone.digits:
                    score += 0.25
                    break

    if candidate.address:
        street = normalize_address(candidate.address).street
        if street and street in haystack:
            score += 0.20

    return round(min(1.0, score), 3)


class WebEnrichmentEngine:
    """Discover and verify official sites, contacts, social links, and CNPJ hints via web search & HTTP."""

    def __init__(
        self,
        *,
        search_connector: SearchConnector | None = None,
        search_fn: Callable[[str, int], list[dict[str, Any]]] | None = None,
        http_client: httpx.Client | None = None,
        playwright_fetcher: Callable[[str], str] | None = None,
        allow_playwright_fallback: bool = False,
        resolve_dns: bool = False,
        timeout: float = 6.0,
        entity_budget_seconds: float = 12.0,
    ) -> None:
        self.search_connector = search_connector
        self.search_fn = search_fn
        self.http_client = http_client
        self.playwright_fetcher = playwright_fetcher
        self.allow_playwright_fallback = allow_playwright_fallback
        self.resolve_dns = resolve_dns
        self.timeout = timeout
        self.entity_budget_seconds = max(1.0, float(entity_budget_seconds))
        self._search_cache: dict[tuple[str, int], list[dict[str, Any]]] = {}
        self._search_cache_lock = threading.Lock()

    def _run_search(self, query: str, limit: int = 5) -> tuple[list[dict[str, Any]], bool, str]:
        cache_key = (query.strip().casefold(), int(limit))
        with self._search_cache_lock:
            cached = self._search_cache.get(cache_key)
            if cached is not None:
                return list(cached), False, ""

        items: list[dict[str, Any]] = []
        if self.search_fn is not None:
            try:
                items = list(self.search_fn(query, limit) or [])
            except Exception as exc:
                return [], True, f"{type(exc).__name__}: {exc}"
        elif self.search_connector is not None:
            try:
                results = self.search_connector.search(query, limit=limit)
                items = [r.to_dict() for r in results]
            except Exception as exc:
                return [], True, f"{type(exc).__name__}: {exc}"
        else:
            return [], True, "no_search_provider"

        if items:
            with self._search_cache_lock:
                if len(self._search_cache) >= 256:
                    self._search_cache.pop(next(iter(self._search_cache)))
                self._search_cache[cache_key] = list(items)
        return items, False, ""

    def _fetch_page(self, url: str) -> tuple[str | None, int | None, str | None, bool]:
        """Fetch URL safely with SSRF validation (including redirect hops) and byte cap."""
        try:
            safe_url = validate_public_url(url, resolve_dns=self.resolve_dns)
        except (UnsafeURLError, ValueError) as exc:
            return None, None, f"ssrf_blocked:{exc}", False

        own_client = self.http_client is None
        client = self.http_client or httpx.Client(
            timeout=self.timeout,
            headers={"User-Agent": "OROS-Spector/1.0"},
        )
        try:
            current_url = safe_url
            for _ in range(4):
                resp = client.get(current_url, follow_redirects=False)
                if resp.is_redirect and resp.headers.get("location"):
                    next_raw = resp.headers["location"]
                    if next_raw.startswith("/"):
                        parts = urlsplit(current_url)
                        next_raw = f"{parts.scheme}://{parts.netloc}{next_raw}"
                    current_url = validate_public_url(next_raw, resolve_dns=self.resolve_dns)
                    continue
                body = resp.content[:_MAX_HTML_BYTES].decode(resp.encoding or "utf-8", errors="replace")
                used_pw = False
                if (
                    self.allow_playwright_fallback
                    and self.playwright_fetcher is not None
                    and resp.status_code < 400
                    and len(body.strip()) < 250
                ):
                    try:
                        pw_html = self.playwright_fetcher(current_url)
                        if pw_html and len(pw_html) > len(body):
                            body = pw_html[:_MAX_HTML_BYTES]
                            used_pw = True
                    except Exception:
                        pass
                return body, resp.status_code, None, used_pw
            return None, None, "too_many_redirects", False
        except (UnsafeURLError, ValueError) as exc:
            return None, None, f"ssrf_redirect_blocked:{exc}", False
        except Exception as exc:
            return None, None, f"fetch_error:{type(exc).__name__}", False
        finally:
            if own_client:
                client.close()

    def enrich_entity(
        self,
        entity: ResolvedEntity | EntityCandidate,
        *,
        existing_attributes: dict[str, FieldAttribute] | None = None,
    ) -> WebEnrichmentResult:
        """Enrich one entity via rule-generated queries and structured web extraction."""
        if isinstance(entity, ResolvedEntity):
            source_attrs = existing_attributes if existing_attributes is not None else entity.field_attributes
            candidate = entity.members[0].model_copy(
                update={
                    "name": entity.canonical_name,
                    "website": source_attrs.get("website", FieldAttribute(field="website")).value or entity.members[0].website,
                    "address": source_attrs.get("address", FieldAttribute(field="address")).value or entity.members[0].address,
                    "city": source_attrs.get("city", FieldAttribute(field="city")).value or entity.members[0].city,
                    "state": source_attrs.get("state", FieldAttribute(field="state")).value or entity.members[0].state,
                    "phone": source_attrs.get("phone", FieldAttribute(field="phone")).value or entity.members[0].phone,
                    "cnpj": source_attrs.get("cnpj", FieldAttribute(field="cnpj")).value or entity.members[0].cnpj,
                }
            )
            attrs: dict[str, FieldAttribute] = dict(source_attrs)
            entity_id = entity.entity_id
        else:
            candidate = entity
            attrs = dict(existing_attributes or {})
            entity_id = entity.id

        queries = build_enrichment_queries(candidate)
        checked_queries: list[str] = []
        errors: list[str] = []
        candidate_urls: list[str] = []
        social_hits: dict[str, str] = {}
        any_search_ok = False
        used_pw = False

        if candidate.website and classify_digital_url(candidate.website).is_own_institutional_site:
            try:
                safe_cand_url = validate_public_url(candidate.website, resolve_dns=self.resolve_dns)
                candidate_urls.append(safe_cand_url)
            except (UnsafeURLError, ValueError):
                pass

        deadline = time.monotonic() + self.entity_budget_seconds
        for q in queries:
            if time.monotonic() >= deadline:
                errors.append("entity_budget_exhausted")
                break
            checked_queries.append(q)
            items, unavail, err = self._run_search(q, limit=5)
            if unavail:
                if err:
                    errors.append(err)
                continue
            any_search_ok = True
            for item in items:
                raw_url = str(item.get("url") or "").strip()
                if not raw_url:
                    continue
                try:
                    safe_url = validate_public_url(raw_url, resolve_dns=self.resolve_dns)
                except (UnsafeURLError, ValueError):
                    continue
                url_cls = classify_digital_url(safe_url)
                if not url_cls.is_own_institutional_site:
                    if url_cls.category == "social_network":
                        s_key = url_cls.platform or _classify_social_link(safe_url)
                        if s_key and s_key not in social_hits:
                            social_hits[s_key] = safe_url
                    continue
                if safe_url not in candidate_urls:
                    candidate_urls.append(safe_url)
            if candidate_urls and len(checked_queries) >= 2:
                break

        best_url: str | None = None
        best_page: PageExtraction | None = None
        best_score = 0.0
        saw_fetch_failure = False

        for url in candidate_urls[:4]:
            if time.monotonic() >= deadline:
                errors.append("entity_budget_exhausted")
                break
            html, status_code, fetch_err, pw_flag = self._fetch_page(url)
            used_pw = used_pw or pw_flag
            if fetch_err or html is None or (status_code is not None and status_code >= 500):
                saw_fetch_failure = True
                if fetch_err:
                    errors.append(fetch_err)
                elif status_code is not None and status_code >= 500:
                    errors.append(f"http_{status_code}")
                continue
            page = extract_structured_page_data(html, url, status_code=status_code)
            if page.access_blocked:
                saw_fetch_failure = True
                errors.append("access_blocked")
                continue
            score = validate_domain_identity(url, page, candidate)
            if score > best_score:
                best_score = score
                best_url = url
                best_page = page

        if best_url and best_page and best_score >= 0.55:
            attrs["website"] = merge_field_evidence(
                attrs.get("website"),
                "website",
                best_url,
                FieldEvidence(
                    source="official_website",
                    source_url=best_url,
                    method="identity_match",
                    observed_value=best_url,
                    match_score=best_score,
                    source_reliability=SOURCE_RELIABILITY["official_website"],
                ),
                verified=True,
            )
            for email in best_page.emails[:1]:
                attrs["email"] = merge_field_evidence(
                    attrs.get("email"),
                    "email",
                    email,
                    FieldEvidence(
                        source="official_website",
                        source_url=best_url,
                        method="json_ld" if best_page.json_ld else "identity_match",
                        observed_value=email,
                    ),
                )
            for phone in best_page.phones[:1]:
                attrs["phone"] = merge_field_evidence(
                    attrs.get("phone"),
                    "phone",
                    phone,
                    FieldEvidence(
                        source="official_website",
                        source_url=best_url,
                        method="json_ld" if best_page.json_ld else "identity_match",
                        observed_value=phone,
                    ),
                )
            if best_page.whatsapp_links:
                attrs["whatsapp"] = merge_field_evidence(
                    attrs.get("whatsapp"),
                    "whatsapp",
                    best_page.whatsapp_links[0],
                    FieldEvidence(
                        source="official_website",
                        source_url=best_url,
                        method="identity_match",
                        observed_value=best_page.whatsapp_links[0],
                    ),
                )
            merged_social = {**social_hits, **best_page.social_profiles}
            if merged_social:
                attrs["social_profiles"] = merge_field_evidence(
                    attrs.get("social_profiles"),
                    "social_profiles",
                    merged_social,
                    FieldEvidence(
                        source="official_website",
                        source_url=best_url,
                        method="identity_match",
                        observed_value=merged_social,
                    ),
                )
            if best_page.cnpjs:
                attrs["cnpj"] = merge_field_evidence(
                    attrs.get("cnpj"),
                    "cnpj",
                    best_page.cnpjs[0],
                    FieldEvidence(
                        source="official_website",
                        source_url=best_url,
                        method="identity_match",
                        observed_value=best_page.cnpjs[0],
                    ),
                )
            if best_page.opening_hours:
                attrs["opening_hours"] = merge_field_evidence(
                    attrs.get("opening_hours"),
                    "opening_hours",
                    best_page.opening_hours,
                    FieldEvidence(
                        source="official_website",
                        source_url=best_url,
                        method="json_ld",
                        observed_value=best_page.opening_hours,
                    ),
                )
        else:
            if social_hits:
                attrs["social_profiles"] = merge_field_evidence(
                    attrs.get("social_profiles"),
                    "social_profiles",
                    social_hits,
                    FieldEvidence(
                        source="searxng",
                        method="web_search",
                        observed_value=social_hits,
                    ),
                )
            if not any_search_ok or saw_fetch_failure:
                attrs["website"] = record_unavailable(
                    attrs.get("website"),
                    "website",
                    source="http_probe" if saw_fetch_failure else "searxng",
                    method="http_probe" if saw_fetch_failure else "provider_error",
                    notes="; ".join(errors[:2]) or "navigation_unavailable",
                )
            else:
                attrs["website"] = record_not_found(
                    attrs.get("website"),
                    "website",
                    source="searxng",
                    method="web_search",
                    notes="no_identity_matched_website",
                )

        return WebEnrichmentResult(
            entity_id=entity_id,
            website=best_url if (best_url and best_score >= 0.55) else None,
            domain_identity_score=best_score,
            field_attributes=attrs,
            checked_queries=checked_queries,
            errors=errors,
            used_playwright=used_pw,
        )

    def enrich_batch_parallel(
        self,
        entities: list[ResolvedEntity | EntityCandidate],
        *,
        max_workers: int = 6,
        cancel_event: threading.Event | None = None,
        on_update: Callable[[WebEnrichmentResult], None] | None = None,
    ) -> list[WebEnrichmentResult]:
        """Enrich entities concurrently with bounded workers and progressive updates."""
        if not entities or (cancel_event and cancel_event.is_set()):
            return []
        results: list[WebEnrichmentResult] = []
        with ThreadPoolExecutor(max_workers=max(1, min(max_workers, 12))) as pool:
            futures = {}
            for ent in entities:
                if cancel_event and cancel_event.is_set():
                    break
                futures[pool.submit(self.enrich_entity, ent)] = ent
            for future in as_completed(futures):
                if cancel_event and cancel_event.is_set():
                    break
                res = future.result()
                results.append(res)
                if on_update:
                    on_update(res)
        return results
