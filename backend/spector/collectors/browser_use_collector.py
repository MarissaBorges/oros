"""100% deterministic (zero-AI) collector powered by pinned browser-use==0.13.11."""

from __future__ import annotations

import asyncio
import os
import re
import resource
import shutil
import tempfile
import time
from pathlib import Path
from typing import Any, Callable
from urllib.parse import quote_plus

from bs4 import BeautifulSoup

from backend.spector.business.enrichment_engine import _is_captcha_or_block, classify_page_access
from backend.spector.business.entity_resolution import EntityCandidate
from backend.spector.security import UnsafeURLError, validate_public_url

from .http_collector import is_cloudflare_challenge, needs_browser_rendering, parse_html_to_source_result
from .schemas import CollectedSourceResult, CollectionBudget

_CANDIDATE_CHROMIUM_PATHS = (
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
    "/usr/bin/google-chrome-stable",
    "/usr/bin/google-chrome",
)

_RE_RATING_TEXT = re.compile(r"([0-5](?:[.,]\d)?)\s*(?:estrelas?|stars?)?", re.IGNORECASE)
_RE_REVIEWS_PAREN = re.compile(r"\((\d{1,3}(?:[.,]\d{3})*|\d+)\)")

_MAPS_BLOCK_MARKERS = (
    "before you continue to google",
    "antes de ir para o google",
    "unusual traffic",
    "tráfego incomum",
    "recaptcha",
    "sorry/index",
)


def detect_chromium_path() -> str | None:
    env_path = os.getenv("SPECTOR_CHROMIUM_PATH", "").strip()
    if env_path and Path(env_path).is_file():
        return env_path
    for path in _CANDIDATE_CHROMIUM_PATHS:
        if Path(path).is_file():
            return path
    return shutil.which("chromium") or shutil.which("google-chrome-stable") or shutil.which("google-chrome")


def _rss_mb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0


def _ensure_browser_use_config_dir() -> None:
    # browser-use==0.13.11 writes profile defaults on import; redirect to a writable dir if needed.
    if os.environ.get("BROWSER_USE_CONFIG_DIR"):
        return
    default_dir = Path.home() / ".config" / "browseruse"
    try:
        default_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        fallback = Path(tempfile.gettempdir()) / "oros-browser-use-config"
        fallback.mkdir(parents=True, exist_ok=True)
        os.environ.setdefault("XDG_CONFIG_HOME", str(fallback))
        os.environ["BROWSER_USE_CONFIG_DIR"] = str(fallback)


def _run_async(coro: Any, timeout_seconds: float) -> Any:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(asyncio.wait_for(coro, timeout=timeout_seconds))
    # Called from an already-running event loop: run cleanly in a dedicated worker thread.
    import concurrent.futures

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(lambda: asyncio.run(asyncio.wait_for(coro, timeout=timeout_seconds)))
        return future.result(timeout=timeout_seconds + 2.0)


def parse_google_maps_feed_html(html: str, *, limit: int = 10) -> tuple[list[EntityCandidate], bool]:
    """Deterministically extract business cards from rendered Google Maps HTML.

    Returns (candidates, blocked_or_consent_wall).
    """
    lower = html[:40_000].casefold()
    if is_cloudflare_challenge(html) or _is_captcha_or_block(html) or any(marker in lower for marker in _MAPS_BLOCK_MARKERS):
        return [], True

    soup = BeautifulSoup(html, "html.parser")
    candidates: list[EntityCandidate] = []
    seen_names: set[str] = set()

    anchors = soup.select("a.hfpxzc")
    if not anchors:
        anchors = soup.select('[role="article"] a[href*="/maps/place/"]')

    for idx, anchor in enumerate(anchors):
        if len(candidates) >= limit:
            break
        name = str(anchor.get("aria-label") or anchor.get_text(" ", strip=True) or "").strip()
        if not name or name.casefold() in seen_names:
            continue
        seen_names.add(name.casefold())
        href = str(anchor.get("href") or "").strip()
        container = anchor.find_parent(attrs={"role": "article"}) or anchor.parent
        card_text = container.get_text(" ", strip=True) if container else ""

        rating: float | None = None
        reviews_count: int | None = None
        if container:
            star_el = container.select_one('[role="img"][aria-label]')
            if star_el:
                label = str(star_el.get("aria-label") or "")
                rm = _RE_RATING_TEXT.search(label)
                if rm:
                    try:
                        rating = float(rm.group(1).replace(",", "."))
                    except ValueError:
                        rating = None
            pm = _RE_REVIEWS_PAREN.search(card_text)
            if pm:
                try:
                    reviews_count = int(pm.group(1).replace(".", "").replace(",", ""))
                except ValueError:
                    reviews_count = None

        candidates.append(
            EntityCandidate(
                id=f"bu_maps_{idx}",
                source="browser_use_maps",
                source_url=href or None,
                name=name,
                extra={
                    "maps_url": href or None,
                    "maps_rating": rating,
                    "maps_reviews_count": reviews_count,
                    "snippet": card_text[:300],
                    "engine": "browser_use_deterministic",
                },
            )
        )
    return candidates, False


class DeterministicBrowserUseCollector:
    """Zero-AI BrowserSession collector pinned to browser-use==0.13.11 over local Chromium."""

    def __init__(
        self,
        *,
        chromium_path: str | None = None,
        headless: bool = True,
        resolve_dns: bool = True,
        allow_private_urls: bool = False,
        wait_settle_seconds: float = 1.2,
        page_ready_timeout_seconds: float = 15.0,
        challenge_timeout_seconds: float = 0.0,
        html_fetcher: Callable[[str, CollectionBudget], tuple[str, int | None]] | None = None,
        maps_fetcher: Callable[[str, int, CollectionBudget], list[EntityCandidate]] | None = None,
    ) -> None:
        self.chromium_path = chromium_path or detect_chromium_path()
        self.headless = headless
        self.resolve_dns = resolve_dns
        self.allow_private_urls = allow_private_urls
        self.wait_settle_seconds = wait_settle_seconds
        self.page_ready_timeout_seconds = max(0.0, float(page_ready_timeout_seconds))
        self.challenge_timeout_seconds = max(0.0, float(challenge_timeout_seconds))
        self._html_fetcher = html_fetcher
        self._maps_fetcher = maps_fetcher

    async def _read_page_html(self, session: Any, max_html_bytes: int) -> str:
        page = await session.get_current_page()
        if page is None:
            raise RuntimeError("browser_use_no_active_page")
        html = await page.evaluate("() => document.documentElement.outerHTML")
        return str(html or "")[:max_html_bytes]

    async def _fetch_rendered_html_async(self, url: str, budget: CollectionBudget) -> str:
        _ensure_browser_use_config_dir()
        from browser_use.browser.profile import BrowserProfile
        from browser_use.browser.session import BrowserSession

        profile = BrowserProfile(
            headless=self.headless,
            executable_path=self.chromium_path,
            chromium_sandbox=False,
            user_data_dir=None,
            keep_alive=False,
            enable_default_extensions=False,
            block_ip_addresses=not self.allow_private_urls,
        )
        session = BrowserSession(browser_profile=profile)
        try:
            await session.start()
            await session.navigate_to(url)
            if self.wait_settle_seconds > 0:
                await asyncio.sleep(min(self.wait_settle_seconds, max(0.2, budget.timeout_seconds * 0.25)))

            html = await self._read_page_html(session, budget.max_html_bytes)
            # Fail-closed immediately on confirmed anti-bot/CAPTCHA/access-denied gates (no waiting/evasion).
            state, _ = classify_page_access(html)
            if state != "ok":
                return html

            # Conditional readiness wait (up to 15s) ONLY for normal slow JS/SPA hydration, exiting immediately when ready.
            wait_cap = min(self.page_ready_timeout_seconds, max(0.0, budget.timeout_seconds - 2.0))
            deadline = time.monotonic() + wait_cap
            while time.monotonic() < deadline:
                visible_text = " ".join(BeautifulSoup(html, "html.parser").get_text(" ", strip=True).split())
                if not needs_browser_rendering(html, visible_text, url):
                    break
                await asyncio.sleep(0.5)
                html = await self._read_page_html(session, budget.max_html_bytes)
                state, _ = classify_page_access(html)
                if state != "ok":
                    break
            return html
        finally:
            await session.stop()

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
                    engine_used="browser_use_deterministic",
                    status="invalid_url",
                    notes=str(exc),
                )

        t0 = time.monotonic()
        rss_before = _rss_mb()
        try:
            if self._html_fetcher is not None:
                raw_html, status_code = self._html_fetcher(url, eff_budget)
            else:
                if not self.chromium_path:
                    return CollectedSourceResult(
                        source=source,
                        url=url,
                        engine_used="browser_use_deterministic",
                        status="unavailable",
                        notes="chromium_binary_not_found",
                    )
                effective_timeout = max(eff_budget.timeout_seconds, self.page_ready_timeout_seconds + 5.0)
                raw_html = _run_async(
                    self._fetch_rendered_html_async(url, eff_budget),
                    timeout_seconds=effective_timeout,
                )
                status_code = 200
            latency_ms = (time.monotonic() - t0) * 1000.0
            rss_delta = round(max(0.0, _rss_mb() - rss_before), 3)
            return parse_html_to_source_result(
                raw_html[: eff_budget.max_html_bytes],
                url=url,
                source=source,
                engine_used="browser_use_deterministic",
                http_status=status_code,
                latency_ms=latency_ms,
                rss_delta_mb=rss_delta,
            )
        except (TimeoutError, asyncio.TimeoutError):
            latency_ms = (time.monotonic() - t0) * 1000.0
            return CollectedSourceResult(
                source=source,
                url=url,
                engine_used="browser_use_deterministic",
                status="unavailable",
                latency_ms=round(latency_ms, 2),
                notes="timeout",
            )
        except Exception as exc:
            latency_ms = (time.monotonic() - t0) * 1000.0
            return CollectedSourceResult(
                source=source,
                url=url,
                engine_used="browser_use_deterministic",
                status="unavailable",
                latency_ms=round(latency_ms, 2),
                notes=f"{type(exc).__name__}: {str(exc)[:140]}",
            )

    def search_google_maps(
        self,
        query: str,
        *,
        limit: int = 10,
        budget: CollectionBudget | None = None,
    ) -> list[EntityCandidate]:
        """Deterministic Google Maps fallback when Google Places hits quota/circuit-breaker."""
        eff_budget = budget or CollectionBudget(max_steps=6, max_pages=1, timeout_seconds=25.0)
        if self._maps_fetcher is not None:
            return self._maps_fetcher(query, limit, eff_budget)[:limit]
        if not self.chromium_path or not query.strip():
            return []

        maps_url = f"https://www.google.com/maps/search/{quote_plus(query.strip())}?hl=pt-BR"
        try:
            effective_timeout = max(eff_budget.timeout_seconds, self.challenge_timeout_seconds + 5.0)
            raw_html = _run_async(
                self._fetch_rendered_html_async(maps_url, eff_budget),
                timeout_seconds=effective_timeout,
            )
        except Exception:
            return []
        candidates, blocked = parse_google_maps_feed_html(raw_html, limit=limit)
        if blocked:
            return []
        return candidates


