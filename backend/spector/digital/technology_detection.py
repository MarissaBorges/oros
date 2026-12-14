"""Deterministic website technology stack fingerprinting from HTML and HTTP headers."""

from __future__ import annotations

import re

_HTML_SIGNATURES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("WordPress", re.compile(r"wp-content/|wp-includes/|name=[\"']generator[\"'][^>]*WordPress", re.I)),
    ("Wix", re.compile(r"wixstatic\.com|wix-warmup-data|X-Wix-", re.I)),
    ("Squarespace", re.compile(r"squarespace\.com|static1\.squarespace", re.I)),
    ("Shopify", re.compile(r"cdn\.shopify\.com|Shopify\.theme", re.I)),
    ("Webflow", re.compile(r"website-files\.com|data-wf-site|Webflow", re.I)),
    ("Next.js", re.compile(r"__NEXT_DATA__|/_next/static/", re.I)),
    ("Nuxt", re.compile(r"__NUXT__|/_nuxt/", re.I)),
    ("React", re.compile(r"data-reactroot|react-dom|__react", re.I)),
    ("Vue", re.compile(r"data-v-[a-f0-9]+|vue\.runtime", re.I)),
    ("Angular", re.compile(r"ng-version=|ng-app=", re.I)),
    ("Bootstrap", re.compile(r"bootstrap(?:\.min)?\.(?:css|js)", re.I)),
    ("Tailwind CSS", re.compile(r"tailwindcss|tailwind(?:\.min)?\.css", re.I)),
    ("jQuery", re.compile(r"jquery(?:-\d[\d.]*)?(?:\.min)?\.js", re.I)),
    ("Google Tag Manager", re.compile(r"googletagmanager\.com/gtm\.js|GTM-[A-Z0-9]+", re.I)),
    ("Google Analytics", re.compile(r"google-analytics\.com|gtag\(|G-[A-Z0-9]+", re.I)),
    ("Meta Pixel", re.compile(r"connect\.facebook\.net/.*/fbevents\.js|fbq\(", re.I)),
    ("RD Station", re.compile(r"d335luupugsy2\.cloudfront\.net|rdstation", re.I)),
)

_HEADER_SIGNATURES: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    ("Cloudflare", "server", re.compile(r"cloudflare", re.I)),
    ("Nginx", "server", re.compile(r"nginx", re.I)),
    ("Apache", "server", re.compile(r"apache", re.I)),
    ("WordPress", "x-powered-by", re.compile(r"wordpress", re.I)),
    ("PHP", "x-powered-by", re.compile(r"php", re.I)),
    ("Next.js", "x-powered-by", re.compile(r"next\.js", re.I)),
    ("Express", "x-powered-by", re.compile(r"express", re.I)),
)


def detect_technologies(html: str, headers: dict[str, str] | None = None) -> list[str]:
    """Identify CMS, JS frameworks, analytics, and server stack deterministically."""
    found: list[str] = []
    sample = (html or "")[:200_000]
    for tech, pattern in _HTML_SIGNATURES:
        if pattern.search(sample):
            found.append(tech)

    lower_headers = {k.lower(): str(v) for k, v in (headers or {}).items()}
    for tech, header_name, pattern in _HEADER_SIGNATURES:
        val = lower_headers.get(header_name, "")
        if val and pattern.search(val) and tech not in found:
            found.append(tech)
    if lower_headers.get("cf-ray") and "Cloudflare" not in found:
        found.append("Cloudflare")
    x_gen = lower_headers.get("x-generator", "")
    if x_gen and "wordpress" in x_gen.lower() and "WordPress" not in found:
        found.append("WordPress")
    return found
