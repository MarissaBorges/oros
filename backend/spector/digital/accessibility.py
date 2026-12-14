"""Deterministic HTML accessibility audit + optional axe-core runtime adapter."""

from __future__ import annotations

import re
from typing import Any, Callable, Literal

from bs4 import BeautifulSoup
from pydantic import Field

from backend.contracts.common import BaseContract


class AccessibilityViolation(BaseContract):
    rule_id: str
    impact: Literal["minor", "moderate", "serious", "critical"]
    description: str
    count: int = 1


class AccessibilityReport(BaseContract):
    url: str
    score: float
    violations: list[AccessibilityViolation] = Field(default_factory=list)
    used_axe_core: bool = False
    checked_rules: list[str] = Field(default_factory=list)


_IMPACT_PENALTY = {"minor": 4.0, "moderate": 8.0, "serious": 16.0, "critical": 25.0}


class AccessibilityAuditor:
    """Audit basic WCAG accessibility statically and optionally run axe-core."""

    def __init__(
        self,
        *,
        axe_runner_fn: Callable[[str], list[dict[str, Any]]] | None = None,
    ) -> None:
        self.axe_runner_fn = axe_runner_fn

    def audit(self, url: str, html: str = "") -> AccessibilityReport:
        violations: list[AccessibilityViolation] = []
        checked_rules = [
            "html-has-lang",
            "image-alt",
            "label",
            "heading-order",
            "meta-viewport",
            "link-name",
        ]

        if html:
            soup = BeautifulSoup(html, "html.parser")
            html_tag = soup.find("html")
            if html_tag is not None and not (html_tag.get("lang") or "").strip():
                violations.append(
                    AccessibilityViolation(
                        rule_id="html-has-lang",
                        impact="serious",
                        description="Elemento <html> sem atributo lang",
                    )
                )

            imgs_no_alt = [
                img for img in soup.find_all("img") if img.get("alt") is None
            ]
            if imgs_no_alt:
                violations.append(
                    AccessibilityViolation(
                        rule_id="image-alt",
                        impact="critical",
                        description="Imagens sem atributo alt",
                        count=len(imgs_no_alt),
                    )
                )

            label_for = {
                lbl.get("for") for lbl in soup.find_all("label") if lbl.get("for")
            }
            unlabeled_inputs = 0
            for inp in soup.find_all(["input", "select", "textarea"]):
                itype = (inp.get("type") or "").lower()
                if itype in ("hidden", "submit", "button", "reset"):
                    continue
                if inp.get("aria-label") or inp.get("aria-labelledby"):
                    continue
                if inp.get("id") and inp.get("id") in label_for:
                    continue
                if inp.find_parent("label") is not None:
                    continue
                unlabeled_inputs += 1
            if unlabeled_inputs:
                violations.append(
                    AccessibilityViolation(
                        rule_id="label",
                        impact="critical",
                        description="Campos de formulário sem label ou aria-label",
                        count=unlabeled_inputs,
                    )
                )

            viewport = soup.find("meta", attrs={"name": re.compile("^viewport$", re.I)})
            if viewport and "user-scalable=no" in str(viewport.get("content") or "").lower():
                violations.append(
                    AccessibilityViolation(
                        rule_id="meta-viewport",
                        impact="critical",
                        description="Viewport bloqueia zoom do usuário (user-scalable=no)",
                    )
                )

            headings = [int(tag.name[1]) for tag in soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6"])]
            for prev_lvl, curr_lvl in zip(headings, headings[1:]):
                if curr_lvl - prev_lvl > 1:
                    violations.append(
                        AccessibilityViolation(
                            rule_id="heading-order",
                            impact="moderate",
                            description=f"Salto hierárquico de headings (h{prev_lvl} -> h{curr_lvl})",
                        )
                    )
                    break

            empty_links = [
                a for a in soup.find_all("a", href=True)
                if not a.get_text(strip=True) and not a.get("aria-label") and not a.find("img", alt=True)
            ]
            if empty_links:
                violations.append(
                    AccessibilityViolation(
                        rule_id="link-name",
                        impact="serious",
                        description="Links sem texto acessível ou aria-label",
                        count=len(empty_links),
                    )
                )

        used_axe = False
        if self.axe_runner_fn is not None:
            axe_raw = self.axe_runner_fn(url)
            used_axe = True
            seen_ids = {v.rule_id for v in violations}
            for item in axe_raw or []:
                rid = str(item.get("id") or item.get("rule_id") or "axe_rule")
                if rid in seen_ids:
                    continue
                impact = str(item.get("impact") or "moderate").lower()
                if impact not in _IMPACT_PENALTY:
                    impact = "moderate"
                violations.append(
                    AccessibilityViolation(
                        rule_id=rid,
                        impact=impact,  # type: ignore[arg-type]
                        description=str(item.get("description") or item.get("help") or rid),
                        count=len(item.get("nodes") or [1]),
                    )
                )

        penalty = sum(_IMPACT_PENALTY[v.impact] for v in violations)
        score = max(0.0, round(100.0 - penalty, 1))
        return AccessibilityReport(
            url=url,
            score=score,
            violations=violations,
            used_axe_core=used_axe,
            checked_rules=checked_rules,
        )
