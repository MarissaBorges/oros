"""Quick Scan technical audit (availability, HTTPS, basic SEO, contacts, CTA, technologies)."""

from __future__ import annotations

import re
import time
from typing import Any, Literal
from urllib.parse import urlsplit

import httpx
from bs4 import BeautifulSoup
from pydantic import Field

from backend.contracts.common import BaseContract, utc_now
from backend.spector.business.enrichment_engine import (
    _is_captcha_or_block,
    extract_structured_page_data,
)
from backend.spector.security import UnsafeURLError, validate_public_url

from .technology_detection import detect_technologies

_MAX_SCAN_BYTES = 1_048_576
_RE_CTA_WORDS = re.compile(
    r"\b(fale\s+conosco|entre\s+em\s+contato|agende|solicite|or[çc]amento|whatsapp|saiba\s+mais|contato)\b",
    re.IGNORECASE,
)


class TechnicalIssue(BaseContract):
    code: str
    dimension: Literal[
        "availability",
        "security",
        "performance",
        "responsiveness",
        "seo",
        "accessibility",
        "technology",
        "conversion",
        "social",
        "visual",
    ]
    severity: Literal["low", "medium", "high"]
    summary: str
    evidence: dict[str, Any] = Field(default_factory=dict)


class QuickScanReport(BaseContract):
    url: str
    final_url: str | None = None
    status: Literal["ok", "unavailable", "blocked", "invalid_url"]
    http_status: int | None = None
    response_time_ms: float | None = None
    redirect_chain: list[str] = Field(default_factory=list)
    uses_https: bool = False
    ssl_valid: bool | None = None
    dns_resolved: bool | None = None
    title: str = ""
    meta_description: str = ""
    has_h1: bool = False
    h1_count: int = 0
    has_viewport_meta: bool = False
    has_canonical: bool = False
    has_robots_txt: bool | None = None
    has_sitemap_xml: bool | None = None
    has_json_ld: bool = False
    has_contact_form: bool = False
    has_cta: bool = False
    emails: list[str] = Field(default_factory=list)
    phones: list[str] = Field(default_factory=list)
    whatsapp_links: list[str] = Field(default_factory=list)
    social_profiles: dict[str, str] = Field(default_factory=dict)
    technologies: list[str] = Field(default_factory=list)
    seo_score: float = 0.0
    conversion_score: float = 0.0
    visual_audited: bool = False
    issues: list[TechnicalIssue] = Field(default_factory=list)
    scanned_at: str = Field(default_factory=lambda: utc_now().isoformat())


class QuickScanner:
    """Fast, SSRF-safe non-browser audit executed automatically during search/enrichment."""

    def __init__(
        self,
        *,
        http_client: httpx.Client | None = None,
        resolve_dns: bool = False,
        timeout: float = 6.0,
        probe_robots_sitemap: bool = True,
    ) -> None:
        self.http_client = http_client
        self.resolve_dns = resolve_dns
        self.timeout = timeout
        self.probe_robots_sitemap = probe_robots_sitemap

    def scan(self, url: str) -> QuickScanReport:
        try:
            current_url = validate_public_url(url, resolve_dns=self.resolve_dns)
        except (UnsafeURLError, ValueError) as exc:
            return QuickScanReport(
                url=url,
                status="invalid_url",
                issues=[
                    TechnicalIssue(
                        code="invalid_or_unsafe_url",
                        dimension="security",
                        severity="high",
                        summary=f"URL rejeitada por validação de segurança: {exc}",
                        evidence={"url": url},
                    )
                ],
            )

        own_client = self.http_client is None
        client = self.http_client or httpx.Client(
            timeout=self.timeout,
            headers={"User-Agent": "OROS-Spector-Scanner/1.0"},
        )
        redirects: list[str] = []
        started = time.perf_counter()
        try:
            resp: httpx.Response | None = None
            for _ in range(5):
                resp = client.get(current_url, follow_redirects=False)
                if resp.is_redirect and resp.headers.get("location"):
                    nxt = resp.headers["location"]
                    if nxt.startswith("/"):
                        p = urlsplit(current_url)
                        nxt = f"{p.scheme}://{p.netloc}{nxt}"
                    current_url = validate_public_url(nxt, resolve_dns=self.resolve_dns)
                    redirects.append(current_url)
                    continue
                break

            elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
            assert resp is not None
            body = resp.content[:_MAX_SCAN_BYTES].decode(resp.encoding or "utf-8", errors="replace")

            if resp.status_code >= 500 or resp.status_code == 408:
                return QuickScanReport(
                    url=url,
                    final_url=current_url,
                    status="unavailable",
                    http_status=resp.status_code,
                    response_time_ms=elapsed_ms,
                    redirect_chain=redirects,
                    uses_https=current_url.startswith("https://"),
                    ssl_valid=current_url.startswith("https://"),
                    dns_resolved=True,
                    issues=[
                        TechnicalIssue(
                            code="site_unavailable_http_error",
                            dimension="availability",
                            severity="high",
                            summary=f"Site respondeu HTTP {resp.status_code} (temporariamente indisponível)",
                            evidence={"http_status": resp.status_code, "url": current_url},
                        )
                    ],
                )

            if _is_captcha_or_block(body, status_code=resp.status_code) or resp.status_code in (401, 403, 429):
                return QuickScanReport(
                    url=url,
                    final_url=current_url,
                    status="blocked",
                    http_status=resp.status_code,
                    response_time_ms=elapsed_ms,
                    redirect_chain=redirects,
                    uses_https=current_url.startswith("https://"),
                    ssl_valid=current_url.startswith("https://"),
                    dns_resolved=True,
                    issues=[
                        TechnicalIssue(
                            code="bot_protection_or_captcha",
                            dimension="availability",
                            severity="low",
                            summary=f"Acesso protegido por anti-bot/HTTP {resp.status_code}",
                            evidence={"http_status": resp.status_code, "url": current_url},
                        )
                    ],
                )

            if resp.status_code >= 400:
                return QuickScanReport(
                    url=url,
                    final_url=current_url,
                    status="unavailable",
                    http_status=resp.status_code,
                    response_time_ms=elapsed_ms,
                    redirect_chain=redirects,
                    uses_https=current_url.startswith("https://"),
                    dns_resolved=True,
                    issues=[
                        TechnicalIssue(
                            code="http_client_error",
                            dimension="availability",
                            severity="high",
                            summary=f"Página retornou erro HTTP {resp.status_code}",
                            evidence={"http_status": resp.status_code, "url": current_url},
                        )
                    ],
                )

            uses_https = current_url.startswith("https://")
            extracted = extract_structured_page_data(body, current_url, status_code=resp.status_code)
            soup = BeautifulSoup(body, "html.parser")
            h1_tags = soup.find_all("h1")
            viewport = soup.find("meta", attrs={"name": re.compile("^viewport$", re.I)})
            canonical = soup.find("link", attrs={"rel": re.compile("canonical", re.I)})
            has_form = bool(soup.find("form"))
            has_cta = bool(
                _RE_CTA_WORDS.search(extracted.text_excerpt)
                or extracted.whatsapp_links
                or has_form
            )

            technologies = detect_technologies(body, dict(resp.headers))
            has_robots: bool | None = None
            has_sitemap: bool | None = None
            if self.probe_robots_sitemap:
                parsed = urlsplit(current_url)
                origin = f"{parsed.scheme}://{parsed.netloc}"
                has_robots = self._probe_exists(client, f"{origin}/robots.txt")
                has_sitemap = self._probe_exists(client, f"{origin}/sitemap.xml")

            issues: list[TechnicalIssue] = []
            if not uses_https:
                issues.append(
                    TechnicalIssue(
                        code="missing_https",
                        dimension="security",
                        severity="high",
                        summary="Site não redireciona para HTTPS",
                        evidence={"final_url": current_url},
                    )
                )
            if not extracted.title:
                issues.append(
                    TechnicalIssue(
                        code="missing_title",
                        dimension="seo",
                        severity="medium",
                        summary="Tag <title> ausente",
                        evidence={"url": current_url},
                    )
                )
            if not extracted.description:
                issues.append(
                    TechnicalIssue(
                        code="missing_meta_description",
                        dimension="seo",
                        severity="medium",
                        summary="Meta description ausente",
                        evidence={"url": current_url},
                    )
                )
            if not h1_tags:
                issues.append(
                    TechnicalIssue(
                        code="missing_h1",
                        dimension="seo",
                        severity="medium",
                        summary="Heading principal <h1> ausente",
                        evidence={"url": current_url},
                    )
                )
            if viewport is None:
                issues.append(
                    TechnicalIssue(
                        code="missing_viewport_meta",
                        dimension="responsiveness",
                        severity="medium",
                        summary="Meta viewport ausente (possível falta de responsividade móvel)",
                        evidence={"url": current_url},
                    )
                )
            if has_sitemap is False:
                issues.append(
                    TechnicalIssue(
                        code="missing_sitemap",
                        dimension="seo",
                        severity="low",
                        summary="sitemap.xml não encontrado na raiz",
                        evidence={"url": current_url},
                    )
                )
            if not has_form and not extracted.whatsapp_links and not extracted.emails and not extracted.phones:
                issues.append(
                    TechnicalIssue(
                        code="missing_conversion_channels",
                        dimension="conversion",
                        severity="medium",
                        summary="Nenhum formulário, telefone, e-mail ou WhatsApp identificado na página",
                        evidence={"url": current_url},
                    )
                )
            if elapsed_ms >= 2500.0:
                issues.append(
                    TechnicalIssue(
                        code="slow_initial_response",
                        dimension="performance",
                        severity="medium",
                        summary=f"Tempo de resposta elevado ({elapsed_ms:.0f} ms)",
                        evidence={"response_time_ms": elapsed_ms},
                    )
                )

            seo_points = (
                (25.0 if extracted.title else 0.0)
                + (20.0 if extracted.description else 0.0)
                + (20.0 if len(h1_tags) >= 1 else 0.0)
                + (15.0 if canonical is not None else 0.0)
                + (10.0 if extracted.json_ld else 0.0)
                + (10.0 if has_sitemap is True else (5.0 if has_sitemap is None else 0.0))
            )
            conv_points = (
                (35.0 if has_form else 0.0)
                + (25.0 if has_cta else 0.0)
                + (20.0 if (extracted.phones or extracted.whatsapp_links) else 0.0)
                + (20.0 if extracted.emails else 0.0)
            )

            return QuickScanReport(
                url=url,
                final_url=current_url,
                status="ok",
                http_status=resp.status_code,
                response_time_ms=elapsed_ms,
                redirect_chain=redirects,
                uses_https=uses_https,
                ssl_valid=uses_https,
                dns_resolved=True,
                title=extracted.title,
                meta_description=extracted.description,
                has_h1=bool(h1_tags),
                h1_count=len(h1_tags),
                has_viewport_meta=viewport is not None,
                has_canonical=canonical is not None,
                has_robots_txt=has_robots,
                has_sitemap_xml=has_sitemap,
                has_json_ld=bool(extracted.json_ld),
                has_contact_form=has_form,
                has_cta=has_cta,
                emails=extracted.emails,
                phones=extracted.phones,
                whatsapp_links=extracted.whatsapp_links,
                social_profiles=extracted.social_profiles,
                technologies=technologies,
                seo_score=round(seo_points, 1),
                conversion_score=round(conv_points, 1),
                visual_audited=False,
                issues=issues,
            )
        except (UnsafeURLError, ValueError) as exc:
            return QuickScanReport(
                url=url,
                status="invalid_url",
                issues=[
                    TechnicalIssue(
                        code="redirect_ssrf_blocked",
                        dimension="security",
                        severity="high",
                        summary=f"Redirecionamento inseguro bloqueado: {exc}",
                        evidence={"url": url},
                    )
                ],
            )
        except Exception as exc:
            return QuickScanReport(
                url=url,
                status="unavailable",
                issues=[
                    TechnicalIssue(
                        code="network_unavailable",
                        dimension="availability",
                        severity="medium",
                        summary=f"Falha de rede/timeout ao acessar site: {type(exc).__name__}",
                        evidence={"url": url, "error": type(exc).__name__},
                    )
                ],
            )
        finally:
            if own_client:
                client.close()

    def _probe_exists(self, client: httpx.Client, url: str) -> bool | None:
        try:
            safe = validate_public_url(url, resolve_dns=self.resolve_dns)
            resp = client.get(safe, follow_redirects=False)
            return resp.status_code < 400
        except Exception:
            return None
