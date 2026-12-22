"""Fast curl_cffi + BeautifulSoup4 structured collector and shared deterministic HTML parser."""

from __future__ import annotations

import hashlib
import json
import random
import re
import resource
import time
from typing import Any, Literal
from urllib.parse import urlsplit

from bs4 import BeautifulSoup
from curl_cffi import CurlError
from curl_cffi.requests import Session as CurlSession

from backend.spector.business.enrichment_engine import (
    _is_captcha_or_block,
    classify_page_access,
    extract_structured_page_data,
)
from backend.spector.business.normalization import (
    classify_digital_url,
    extract_cnpjs_from_text,
)
from backend.spector.security import UnsafeURLError, sanitize_untrusted_text, validate_public_url

from .schemas import (
    CollectedReport,
    CollectedSourceResult,
    CollectionBudget,
    FeatureState,
    default_unknown_features,
)

_BROWSER_PROFILES: tuple[str, ...] = (
    "chrome124",
    "chrome120",
    "safari17_0",
    "edge101",
)

_RE_MAPS_URL = re.compile(r"(?:^|\.)(?:google\.[a-z.]+/maps|maps\.google\.)", re.IGNORECASE)
_RE_SPA_ROOT = re.compile(
    r"""<(?:div|main|section)[^>]+(?:id=["'](?:root|app|__next|__nuxt)["']|ng-app)""",
    re.IGNORECASE,
)
_RE_JS_REQUIRED = re.compile(
    r"(?:enable javascript|javascript (?:is )?required|ative o javascript|habilite o javascript|"
    r"you need to enable javascript)",
    re.IGNORECASE,
)
_RE_NEGATIVE_TERMS = re.compile(
    r"\b(demor[aeou]|n[aã]o responde|ningu[eé]m responde|p[eé]ssim[oa]|horr[ií]vel|ruim|"
    r"atraso|atrasou|n[aã]o consigo|erro|trav[ao]|problema|reclama[cç][aã]o|sem retorno|"
    r"falta de retorno|errado|cancelar|remarcar|n[aã]o atende|descaso|mal educad)\b",
    re.IGNORECASE,
)
_RE_RESOLVED_MARKERS = re.compile(
    r"\b(resolvid[oa]|solucionad[oa]|problema resolvido|resposta da empresa|voltaria a fazer neg[oó]cio)\b",
    re.IGNORECASE,
)

_BOOKING_MARKERS = (
    "calendly.com",
    "doctoralia.com",
    "boaconsulta.com",
    "agendamento online",
    "agendar online",
    "marcar consulta",
    "marcar horario",
    "marcar horário",
    "agende sua consulta",
    "agende seu horario",
    "agende seu horário",
    "reservar online",
    "data-booking",
)
_AUTOMATED_SUPPORT_MARKERS = (
    "intercom",
    "zendesk",
    "tawk.to",
    "crisp.chat",
    "jivosite",
    "jivochat",
    "blip.ai",
    "manychat",
    "drift.com",
    "hubspot",
    "chatbot",
    "assistente virtual",
    "atendimento automatizado",
)
_CLIENT_PORTAL_MARKERS = (
    "area do cliente",
    "área do cliente",
    "portal do paciente",
    "portal do cliente",
    "minha conta",
    "acompanhar pedido",
    "acompanhe seu pedido",
    "rastreamento de pedido",
    "acesso do cliente",
)
_AUTO_REMINDER_MARKERS = (
    "lembrete automatico",
    "lembrete automático",
    "confirmacao automatica",
    "confirmação automática",
    "lembretes automaticos",
    "lembretes automáticos",
)

_CLOUDFLARE_CHALLENGE_MARKERS: tuple[str, ...] = (
    "um momento…",
    "um momento...",
    "verificando se você é humano",
    "verifique se você é humano",
    "aguarde enquanto verificamos",
    "cf-browser-verification",
    "challenge-platform",
)


def is_cloudflare_challenge(html: str) -> bool:
    """Detecta se o HTML exibe tela real de verificação/desafio do Cloudflare (sem falsos positivos em <script>)."""
    state, _ = classify_page_access(html)
    return state == "anti_bot_challenge"


def _rss_mb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0


def _hash_author(name: str | None) -> str | None:
    clean = (name or "").strip()
    if not clean:
        return None
    return hashlib.sha256(clean.casefold().encode("utf-8")).hexdigest()[:12]


def is_google_maps_url(url: str) -> bool:
    parsed = urlsplit(url or "")
    target = f"{parsed.hostname or ''}{parsed.path or ''}"
    return bool(_RE_MAPS_URL.search(target))


def needs_browser_rendering(html: str, visible_text: str, url: str) -> bool:
    """Detect CSR/SPA shells or Google Maps pages that require JS execution."""
    if is_google_maps_url(url):
        return True
    compact_text = " ".join((visible_text or "").split())
    if _RE_SPA_ROOT.search(html) and len(compact_text) < 200:
        return True
    if _RE_JS_REQUIRED.search(html[:12_000]) and len(compact_text) < 240:
        return True
    return False


def _detect_features(
    *,
    source: str,
    url: str,
    title: str,
    visible_text: str,
    html_lower: str,
    whatsapp_links: list[str],
) -> dict[str, FeatureState]:
    features = default_unknown_features()
    if source != "official_website":
        return features
    text_lower = f"{title} {visible_text}".casefold()
    combined = f"{text_lower}\n{html_lower}"

    if url and classify_digital_url(url).is_own_institutional_site and bool(title.strip()) and len(visible_text.strip()) >= 80:
        features["professional_site"] = "verified"
    if any(marker in combined for marker in _BOOKING_MARKERS):
        features["online_booking"] = "verified"
    if any(marker in combined for marker in _AUTOMATED_SUPPORT_MARKERS):
        features["automated_support"] = "verified"
    if any(marker in combined for marker in _CLIENT_PORTAL_MARKERS):
        features["client_portal"] = "verified"
    if any(marker in combined for marker in _AUTO_REMINDER_MARKERS):
        features["auto_reminders"] = "verified"
    if whatsapp_links or "wa.me/" in html_lower or "api.whatsapp.com" in html_lower:
        features["business_whatsapp"] = "verified"
    return features


def _parse_rating(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value) if 0.0 <= float(value) <= 5.0 else None
    m = re.search(r"([0-5](?:[.,]\d{1,2})?)", str(value))
    if not m:
        return None
    try:
        parsed = float(m.group(1).replace(",", "."))
        return parsed if 0.0 <= parsed <= 5.0 else None
    except ValueError:
        return None


def _extract_json_ld_objects(soup: BeautifulSoup) -> list[dict[str, Any]]:
    objects: list[dict[str, Any]] = []
    for script in soup.find_all("script", attrs={"type": re.compile("ld\\+json", re.I)}):
        raw = (script.string or script.get_text() or "").strip()
        if not raw:
            continue
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            objects.append(parsed)
        elif isinstance(parsed, list):
            objects.extend(item for item in parsed if isinstance(item, dict))
    return objects


def _is_negative_report(text: str, rating: float | None) -> bool:
    if rating is not None and rating <= 3.0:
        return True
    return bool(_RE_NEGATIVE_TERMS.search(text))


def _extract_reports(
    soup: BeautifulSoup,
    json_ld: list[dict[str, Any]],
    *,
    source: str,
    url: str,
) -> list[CollectedReport]:
    reports: list[CollectedReport] = []
    seen_texts: set[str] = set()

    def _add(
        text: str,
        *,
        author: str | None = None,
        rating: float | None = None,
        published_at: str | None = None,
        resolved: bool | None = None,
    ) -> None:
        clean = sanitize_untrusted_text(" ".join((text or "").split()), max_length=600)
        if len(clean) < 12:
            return
        sig = clean.casefold()[:180]
        if sig in seen_texts:
            return
        seen_texts.add(sig)
        if resolved is None and _RE_RESOLVED_MARKERS.search(clean):
            resolved = True
        reports.append(
            CollectedReport(
                source=source,
                source_url=url,
                author_hash=_hash_author(author),
                rating=rating,
                published_at=published_at,
                text=clean,
                is_negative=_is_negative_report(clean, rating),
                resolved_by_company=resolved,
            )
        )

    # 1. JSON-LD Review objects
    for obj in json_ld:
        nested_reviews = obj.get("review")
        items: list[dict[str, Any]] = []
        if isinstance(nested_reviews, list):
            items.extend(r for r in nested_reviews if isinstance(r, dict))
        elif isinstance(nested_reviews, dict):
            items.append(nested_reviews)
        if str(obj.get("@type") or "").casefold() == "review":
            items.append(obj)
        for rev in items:
            body = str(rev.get("reviewBody") or rev.get("description") or "").strip()
            author_obj = rev.get("author")
            author = author_obj.get("name") if isinstance(author_obj, dict) else (str(author_obj) if author_obj else None)
            rating_obj = rev.get("reviewRating")
            rating_val = _parse_rating(rating_obj.get("ratingValue") if isinstance(rating_obj, dict) else rating_obj)
            _add(
                body,
                author=author,
                rating=rating_val,
                published_at=str(rev.get("datePublished") or "").strip() or None,
            )

    # 2. Deterministic DOM review/complaint card selectors
    selectors = (
        '[itemtype*="Review"]',
        "[data-review-id]",
        ".review-card",
        ".complaint-card",
        "[data-testid*='review']",
        "[data-testid*='complaint']",
    )
    for selector in selectors:
        for card in soup.select(selector):
            body_el = card.select_one('[itemprop="reviewBody"], .review-text, .complaint-text, p')
            body = body_el.get_text(" ", strip=True) if body_el else card.get_text(" ", strip=True)
            author_el = card.select_one('[itemprop="author"], .review-author, .author')
            author = author_el.get_text(" ", strip=True) if author_el else None
            rating_el = card.select_one('[itemprop="ratingValue"], [data-rating], .rating')
            raw_rating = (
                rating_el.get("data-rating") or rating_el.get("content") or rating_el.get_text(" ", strip=True)
                if rating_el
                else None
            )
            date_el = card.select_one('[itemprop="datePublished"], time, .review-date')
            published_at = (
                (date_el.get("datetime") or date_el.get("content") or date_el.get_text(" ", strip=True))
                if date_el
                else None
            )
            card_text_lower = card.get_text(" ", strip=True).casefold()
            resolved: bool | None = None
            if card.select_one(".unresolved, [data-resolved='false']") or "não resolvid" in card_text_lower or "nao resolvid" in card_text_lower:
                resolved = False
            elif card.select_one(".resolved, [data-resolved='true']") or "resolvid" in card_text_lower:
                resolved = True
            _add(
                body,
                author=author,
                rating=_parse_rating(raw_rating),
                published_at=str(published_at).strip() if published_at else None,
                resolved=resolved,
            )

    # 3. Deterministic semantic <article> complaint cards (e.g. Reclame Aqui public pages)
    for article in soup.select("article"):
        title_el = article.select_one('[id^="complaint-title-"]')
        desc_el = article.select_one('[id^="complaint-desc-"]')
        if title_el is None and desc_el is None:
            continue
        t_txt = title_el.get_text(" ", strip=True) if title_el else ""
        d_txt = desc_el.get_text(" ", strip=True) if desc_el else ""
        combined = " — ".join(p for p in (t_txt, d_txt) if p)
        if len(combined) < 15:
            continue
        art_low = article.get_text(" ", strip=True).casefold()
        resolved_art: bool | None = None
        if "não resolvid" in art_low or "nao resolvid" in art_low:
            resolved_art = False
        elif "resolvid" in art_low:
            resolved_art = True
        _add(combined, author=None, rating=None, published_at=None, resolved=resolved_art)

    return reports


def parse_html_to_source_result(
    html: str,
    *,
    url: str,
    source: str,
    engine_used: Literal["httpx_bs4", "browser_use_deterministic"],
    http_status: int | None = None,
    latency_ms: float = 0.0,
    rss_delta_mb: float | None = None,
) -> CollectedSourceResult:
    """Shared deterministic BS4 + JSON-LD parser used by HTTP and browser collectors."""
    access_state, _access_reason = classify_page_access(html, status_code=http_status)
    if access_state != "ok":
        return CollectedSourceResult(
            source=source,
            url=url,
            engine_used=engine_used,
            status="blocked",
            http_status=http_status,
            latency_ms=round(latency_ms, 2),
            rss_delta_mb=rss_delta_mb,
            notes=access_state,
        )

    extraction = extract_structured_page_data(html, url, status_code=http_status)
    if extraction.access_blocked:
        return CollectedSourceResult(
            source=source,
            url=url,
            engine_used=engine_used,
            status="blocked",
            http_status=http_status,
            latency_ms=round(latency_ms, 2),
            rss_delta_mb=rss_delta_mb,
            notes="access_blocked",
        )

    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        if tag.name == "script" and "ld+json" in str(tag.get("type") or "").lower():
            continue
        tag.decompose()
    visible_soup = BeautifulSoup(html, "html.parser")
    for tag in visible_soup(["script", "style", "noscript"]):
        tag.decompose()
    visible_text = " ".join(visible_soup.get_text(" ", strip=True).split())

    json_ld = _extract_json_ld_objects(soup)
    cnpjs = list(dict.fromkeys([*extraction.cnpjs, *extract_cnpjs_from_text(visible_text)]))
    whatsapp_links = list(extraction.whatsapp_links)
    for a in visible_soup.find_all("a", href=True):
        href = str(a["href"]).strip()
        if ("wa.me/" in href.lower() or "api.whatsapp.com" in href.lower()) and href not in whatsapp_links:
            whatsapp_links.append(href)

    reports = _extract_reports(soup, json_ld, source=source, url=url)
    # Use stripped DOM (no scripts/styles/review cards) so complaints never trigger false feature positives.
    feature_soup = BeautifulSoup(str(visible_soup), "html.parser")
    for card in feature_soup.select(
        '[itemtype*="Review"], [data-review-id], .review-card, .complaint-card, '
        "[data-testid*='review'], [data-testid*='complaint']"
    ):
        card.decompose()
    feature_text = " ".join(feature_soup.get_text(" ", strip=True).split())
    feature_html_lower = str(feature_soup).casefold()
    features = _detect_features(
        source=source,
        url=url,
        title=extraction.title,
        visible_text=feature_text,
        html_lower=feature_html_lower,
        whatsapp_links=whatsapp_links,
    )

    if engine_used == "httpx_bs4" and needs_browser_rendering(html, visible_text, url):
        return CollectedSourceResult(
            source=source,
            url=url,
            engine_used=engine_used,
            status="js_required",
            http_status=http_status,
            latency_ms=round(latency_ms, 2),
            rss_delta_mb=rss_delta_mb,
            title=extraction.title,
            description=extraction.description,
            text_excerpt=sanitize_untrusted_text(visible_text, max_length=1500),
            json_ld=json_ld,
            emails=list(extraction.emails),
            phones=list(extraction.phones),
            whatsapp_links=whatsapp_links,
            social_profiles=dict(extraction.social_profiles),
            cnpjs=cnpjs,
            feature_signals=features,
            reports=reports,
            notes="spa_or_js_shell_detected",
        )

    return CollectedSourceResult(
        source=source,
        url=url,
        engine_used=engine_used,
        status="ok",
        http_status=http_status,
        latency_ms=round(latency_ms, 2),
        rss_delta_mb=rss_delta_mb,
        title=extraction.title,
        description=extraction.description,
        text_excerpt=sanitize_untrusted_text(visible_text, max_length=1500),
        json_ld=json_ld,
        emails=list(extraction.emails),
        phones=list(extraction.phones),
        whatsapp_links=whatsapp_links,
        social_profiles=dict(extraction.social_profiles),
        cnpjs=cnpjs,
        feature_signals=features,
        reports=reports,
    )


class HttpBs4Collector:
    """Zero-AI HTTP + BeautifulSoup4 collector with TLS impersonation, SSRF protection, and JS-shell detection."""

    def __init__(
        self,
        *,
        http_client: Any | None = None,
        resolve_dns: bool = True,
        allow_private_urls: bool = False,
        user_agent: str | None = None,
        impersonate_profiles: tuple[str, ...] = _BROWSER_PROFILES,
    ) -> None:
        self._external_client = http_client
        self.resolve_dns = resolve_dns
        self.allow_private_urls = allow_private_urls
        self.user_agent = user_agent
        self.impersonate_profiles = impersonate_profiles

    def _build_session(self) -> CurlSession:
        profile = random.choice(self.impersonate_profiles)
        headers: dict[str, str] = {
            "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
        }
        if self.user_agent:
            headers["User-Agent"] = self.user_agent
        return CurlSession(
            impersonate=profile,
            allow_redirects=True,
            headers=headers,
        )

    def collect_url(
        self,
        url: str,
        *,
        source: str = "official_website",
        budget: CollectionBudget | None = None,
    ) -> CollectedSourceResult:
        eff_budget = budget or CollectionBudget()
        if not self.allow_private_urls:
            try:
                validate_public_url(url, resolve_dns=self.resolve_dns)
            except UnsafeURLError as exc:
                return CollectedSourceResult(
                    source=source,
                    url=url,
                    engine_used="httpx_bs4",
                    status="invalid_url",
                    notes=str(exc),
                )

        if is_google_maps_url(url):
            return CollectedSourceResult(
                source=source,
                url=url,
                engine_used="httpx_bs4",
                status="js_required",
                notes="google_maps_requires_js_rendering",
            )

        t0 = time.monotonic()
        rss_before = _rss_mb()
        client = self._external_client or self._build_session()
        owns_client = self._external_client is None
        try:
            resp = client.get(url, timeout=eff_budget.timeout_seconds)
            latency_ms = (time.monotonic() - t0) * 1000.0
            rss_delta = round(max(0.0, _rss_mb() - rss_before), 3)
            raw_html = resp.text[: eff_budget.max_html_bytes]
            if resp.status_code in (401, 403, 429):
                return CollectedSourceResult(
                    source=source,
                    url=str(resp.url),
                    engine_used="httpx_bs4",
                    status="blocked",
                    http_status=resp.status_code,
                    latency_ms=round(latency_ms, 2),
                    rss_delta_mb=rss_delta,
                    notes=f"http_{resp.status_code}",
                )
            if resp.status_code >= 500:
                return CollectedSourceResult(
                    source=source,
                    url=str(resp.url),
                    engine_used="httpx_bs4",
                    status="unavailable",
                    http_status=resp.status_code,
                    latency_ms=round(latency_ms, 2),
                    rss_delta_mb=rss_delta,
                    notes=f"http_{resp.status_code}",
                )
            if resp.status_code >= 400:
                return CollectedSourceResult(
                    source=source,
                    url=str(resp.url),
                    engine_used="httpx_bs4",
                    status="unavailable",
                    http_status=resp.status_code,
                    latency_ms=round(latency_ms, 2),
                    rss_delta_mb=rss_delta,
                    notes=f"http_{resp.status_code}",
                )
            return parse_html_to_source_result(
                raw_html,
                url=str(resp.url),
                source=source,
                engine_used="httpx_bs4",
                http_status=resp.status_code,
                latency_ms=latency_ms,
                rss_delta_mb=rss_delta,
            )
        except Exception as exc:
            if not isinstance(exc, CurlError) and type(exc).__module__.split(".")[0] != "httpx":
                raise
            latency_ms = (time.monotonic() - t0) * 1000.0
            return CollectedSourceResult(
                source=source,
                url=url,
                engine_used="httpx_bs4",
                status="unavailable",
                latency_ms=round(latency_ms, 2),
                notes=f"{type(exc).__name__}: {str(exc)[:120]}",
            )
        finally:
            if owns_client:
                client.close()

