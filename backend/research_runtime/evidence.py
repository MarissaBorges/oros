"""Evidence Verifier — cruzamento de fontes, detecção de contradições e proveniência.

Implementa o Evidence Engine do O.R.O.S. Research Runtime:
- Agrupa afirmações por tipo de claim (fact/signal/source_observation).
- Detecta contradições entre fontes para claims single-valued.
- Atribui score de confiança baseado em independência de fontes.
- Mantém proveniência (URL, título, trecho) para cada afirmação.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any


@dataclass
class EvidenceClaim:
    """Uma afirmação extraída de uma fonte."""

    claim_type: str
    value: str
    excerpt: str
    source_url: str
    source_title: str
    kind: str = "source_observation"  # fact | signal | source_observation
    confidence: float = 0.4
    verification_status: str = "observed"  # observed | verified | conflicting | outdated


@dataclass
class Contradiction:
    """Contradição detectada entre duas ou mais fontes."""

    claim_type: str
    values: list[str]
    sources: list[str]
    severity: str = "medium"  # low | medium | high


class EvidenceVerifier:
    """Verifica evidências, detecta contradições e calcula confiança."""

    def __init__(self) -> None:
        self.claims: list[EvidenceClaim] = []
        self.contradictions: list[Contradiction] = []

    def add_claim(
        self,
        *,
        claim_type: str,
        value: str,
        excerpt: str,
        source_url: str,
        source_title: str,
        kind: str = "source_observation",
        confidence: float = 0.4,
    ) -> EvidenceClaim:
        claim = EvidenceClaim(
            claim_type=claim_type,
            value=value,
            excerpt=excerpt,
            source_url=source_url,
            source_title=source_title,
            kind=kind,
            confidence=confidence,
        )
        self.claims.append(claim)
        return claim

    def _normalize(self, text: str) -> str:
        return re.sub(r"\s+", " ", text.strip().lower())

    def detect_contradictions(self) -> list[Contradiction]:
        """Detecta contradições entre claims single-valued do mesmo tipo."""
        by_type: dict[str, list[EvidenceClaim]] = {}
        for claim in self.claims:
            if claim.kind == "fact":
                by_type.setdefault(claim.claim_type, []).append(claim)

        contradictions: list[Contradiction] = []
        for claim_type, claims in by_type.items():
            # Agrupa por valor normalizado
            by_value: dict[str, list[EvidenceClaim]] = {}
            for c in claims:
                by_value.setdefault(self._normalize(c.value), []).append(c)

            values = list(by_value.keys())
            if len(values) > 1:
                # Há múltiplos valores distintos para o mesmo tipo de fato → contradição
                all_sources = [c.source_url for c in claims]
                contradictions.append(
                    Contradiction(
                        claim_type=claim_type,
                        values=[list(g[0].value for g in [g]) for g in by_value.values()],
                        sources=all_sources,
                        severity="high" if len(values) > 2 else "medium",
                    )
                )
                # Marca os claims envolvidos como conflicting
                for c in claims:
                    c.verification_status = "conflicting"
                    c.confidence = min(c.confidence, 0.2)

        self.contradictions = contradictions
        return contradictions

    def verify_independent(self) -> None:
        """Marca claims como 'verified' quando confirmados por >= 2 fontes independentes."""
        by_type: dict[str, list[EvidenceClaim]] = {}
        for claim in self.claims:
            if claim.kind == "fact":
                by_type.setdefault(claim.claim_type, []).append(claim)

        for claim_type, claims in by_type.items():
            by_value: dict[str, list[EvidenceClaim]] = {}
            for c in claims:
                by_value.setdefault(self._normalize(c.value), []).append(c)

            for norm_value, group in by_value.items():
                hosts = {self._host(c.source_url) for c in group}
                if len(group) >= 2 and len(hosts) >= 2:
                    for c in group:
                        c.verification_status = "verified"
                        c.confidence = max(c.confidence, 0.9)

    @staticmethod
    def _host(url: str) -> str:
        try:
            from urllib.parse import urlparse

            return urlparse(url).hostname or ""
        except Exception:
            return ""

    def to_graph(self) -> dict[str, Any]:
        """Exporta o Evidence Graph serializável."""
        return {
            "rule": "EXTERNAL_DATA_RULE",
            "claims": [
                {
                    "claim_type": c.claim_type,
                    "value": c.value,
                    "excerpt": c.excerpt,
                    "source_url": c.source_url,
                    "source_title": c.source_title,
                    "kind": c.kind,
                    "confidence": c.confidence,
                    "verification_status": c.verification_status,
                }
                for c in self.claims
            ],
            "contradictions": [
                {
                    "claim_type": c.claim_type,
                    "values": c.values,
                    "sources": c.sources,
                    "severity": c.severity,
                }
                for c in self.contradictions
            ],
        }


__all__ = ["EvidenceVerifier", "EvidenceClaim", "Contradiction"]
