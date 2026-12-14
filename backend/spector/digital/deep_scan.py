"""On-demand Deep Scan orchestrating Quick Scan, Lighthouse, axe-core, and optional visual audit."""

from __future__ import annotations

from typing import Any, Callable

from pydantic import Field

from backend.contracts.common import BaseContract, utc_now

from .accessibility import AccessibilityAuditor, AccessibilityReport
from .lighthouse import LighthouseAdapter, LighthouseReport
from .quick_scan import QuickScanner, QuickScanReport, TechnicalIssue


class DeepScanReport(BaseContract):
    url: str
    quick_scan: QuickScanReport
    lighthouse: LighthouseReport
    accessibility: AccessibilityReport
    responsiveness_score: float = 0.0
    visual_audited: bool = False
    visual_score: float | None = None
    visual_notes: list[str] = Field(default_factory=list)
    performance_score: float | None = None
    seo_score: float = 0.0
    accessibility_score: float = 0.0
    conversion_score: float = 0.0
    issues: list[TechnicalIssue] = Field(default_factory=list)
    scanned_at: str = Field(default_factory=lambda: utc_now().isoformat())


class DeepScanner:
    """On-demand technical audit; never claims visual issues without explicit visual analysis."""

    def __init__(
        self,
        *,
        quick_scanner: QuickScanner | None = None,
        lighthouse_adapter: LighthouseAdapter | None = None,
        accessibility_auditor: AccessibilityAuditor | None = None,
        html_fetcher: Callable[[str], str] | None = None,
        visual_auditor_fn: Callable[[str], dict[str, Any]] | None = None,
    ) -> None:
        self.quick_scanner = quick_scanner or QuickScanner()
        self.lighthouse_adapter = lighthouse_adapter or LighthouseAdapter()
        self.accessibility_auditor = accessibility_auditor or AccessibilityAuditor()
        self.html_fetcher = html_fetcher
        self.visual_auditor_fn = visual_auditor_fn

    def scan(self, url: str) -> DeepScanReport:
        quick = self.quick_scanner.scan(url)
        issues = list(quick.issues)

        if quick.status in ("invalid_url", "unavailable"):
            return DeepScanReport(
                url=url,
                quick_scan=quick,
                lighthouse=LighthouseReport(available=False, url=url, reason=f"quick_scan_{quick.status}"),
                accessibility=AccessibilityReport(url=url, score=0.0),
                responsiveness_score=0.0,
                visual_audited=False,
                seo_score=quick.seo_score,
                accessibility_score=0.0,
                conversion_score=quick.conversion_score,
                issues=issues,
            )

        target_url = quick.final_url or url
        html = ""
        if self.html_fetcher is not None:
            try:
                html = self.html_fetcher(target_url) or ""
            except Exception:
                html = ""
        elif self.quick_scanner.http_client is not None:
            try:
                resp = self.quick_scanner.http_client.get(target_url)
                html = resp.text[:500_000]
            except Exception:
                html = ""

        lh = self.lighthouse_adapter.run(target_url)
        a11y = self.accessibility_auditor.audit(target_url, html=html)

        if lh.available and lh.performance_score is not None and lh.performance_score < 65.0:
            issues.append(
                TechnicalIssue(
                    code="low_lighthouse_performance",
                    dimension="performance",
                    severity="high" if lh.performance_score < 45.0 else "medium",
                    summary=f"Lighthouse performance baixa ({lh.performance_score}/100)",
                    evidence={"performance_score": lh.performance_score, "metrics": lh.metrics},
                )
            )

        if a11y.violations:
            issues.append(
                TechnicalIssue(
                    code="accessibility_violations",
                    dimension="accessibility",
                    severity="high" if any(v.impact in ("serious", "critical") for v in a11y.violations) else "medium",
                    summary=f"{len(a11y.violations)} violação(ões) de acessibilidade detectadas",
                    evidence={"score": a11y.score, "rules": [v.rule_id for v in a11y.violations]},
                )
            )

        responsiveness = 100.0 if quick.has_viewport_meta else 40.0
        eff_seo = lh.seo_score if (lh.available and lh.seo_score is not None) else quick.seo_score
        eff_a11y = (
            min(a11y.score, lh.accessibility_score)
            if (lh.available and lh.accessibility_score is not None)
            else a11y.score
        )

        visual_audited = False
        visual_score: float | None = None
        visual_notes: list[str] = []
        if self.visual_auditor_fn is not None:
            v_out = self.visual_auditor_fn(target_url)
            if isinstance(v_out, dict) and v_out.get("score") is not None:
                visual_audited = True
                visual_score = float(v_out["score"])
                visual_notes = [str(n) for n in (v_out.get("notes") or [])]
                if visual_score < 60.0:
                    issues.append(
                        TechnicalIssue(
                            code="visual_usability_deficiency",
                            dimension="visual",
                            severity="medium",
                            summary=f"Auditoria visual apontou pontuação baixa ({visual_score}/100)",
                            evidence={"visual_score": visual_score, "notes": visual_notes},
                        )
                    )

        return DeepScanReport(
            url=url,
            quick_scan=quick,
            lighthouse=lh,
            accessibility=a11y,
            responsiveness_score=responsiveness,
            visual_audited=visual_audited,
            visual_score=visual_score,
            visual_notes=visual_notes,
            performance_score=lh.performance_score,
            seo_score=eff_seo,
            accessibility_score=eff_a11y,
            conversion_score=quick.conversion_score,
            issues=issues,
        )
