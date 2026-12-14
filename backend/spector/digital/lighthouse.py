"""Lighthouse CLI adapter with graceful degradation when not installed."""

from __future__ import annotations

import json
import shutil
import subprocess
from typing import Any, Callable

from pydantic import Field

from backend.contracts.common import BaseContract
from backend.spector.security import UnsafeURLError, validate_public_url


class LighthouseReport(BaseContract):
    available: bool
    url: str
    performance_score: float | None = None
    seo_score: float | None = None
    accessibility_score: float | None = None
    best_practices_score: float | None = None
    metrics: dict[str, float] = Field(default_factory=dict)
    reason: str | None = None


class LighthouseAdapter:
    """Run headless Lighthouse audits safely when installed, or accept injected test runners."""

    def __init__(
        self,
        *,
        runner_fn: Callable[[str], dict[str, Any]] | None = None,
        timeout_seconds: float = 45.0,
    ) -> None:
        self.runner_fn = runner_fn
        self.timeout_seconds = timeout_seconds

    def run(self, url: str) -> LighthouseReport:
        try:
            safe_url = validate_public_url(url)
        except (UnsafeURLError, ValueError) as exc:
            return LighthouseReport(available=False, url=url, reason=f"invalid_url:{exc}")

        if self.runner_fn is not None:
            raw = self.runner_fn(safe_url)
            return self._parse_payload(safe_url, raw)

        binary = shutil.which("lighthouse")
        if not binary:
            return LighthouseReport(available=False, url=safe_url, reason="lighthouse_not_installed")

        cmd = [
            binary,
            safe_url,
            "--output=json",
            "--output-path=stdout",
            "--quiet",
            "--chrome-flags=--headless --no-sandbox",
        ]
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=self.timeout_seconds,
                check=False,
            )
            if proc.returncode != 0 or not proc.stdout.strip():
                return LighthouseReport(
                    available=False,
                    url=safe_url,
                    reason=f"lighthouse_exit_{proc.returncode}",
                )
            return self._parse_payload(safe_url, json.loads(proc.stdout))
        except Exception as exc:
            return LighthouseReport(
                available=False,
                url=safe_url,
                reason=f"lighthouse_error:{type(exc).__name__}",
            )

    @staticmethod
    def _parse_payload(url: str, data: dict[str, Any]) -> LighthouseReport:
        cats = data.get("categories") or {}
        audits = data.get("audits") or {}

        def _cat_score(key: str) -> float | None:
            raw = (cats.get(key) or {}).get("score")
            return round(float(raw) * 100.0, 1) if raw is not None else None

        metrics: dict[str, float] = {}
        for audit_key, metric_key in (
            ("largest-contentful-paint", "lcp_ms"),
            ("cumulative-layout-shift", "cls"),
            ("total-blocking-time", "tbt_ms"),
            ("first-contentful-paint", "fcp_ms"),
        ):
            val = (audits.get(audit_key) or {}).get("numericValue")
            if val is not None:
                metrics[metric_key] = round(float(val), 2)

        return LighthouseReport(
            available=True,
            url=url,
            performance_score=_cat_score("performance"),
            seo_score=_cat_score("seo"),
            accessibility_score=_cat_score("accessibility"),
            best_practices_score=_cat_score("best-practices"),
            metrics=metrics,
        )
