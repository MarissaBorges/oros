"""Reproducible Lead Scoring Engine separating information coverage from commercial score."""

from __future__ import annotations

from typing import Any, Iterable, Literal

from pydantic import Field, model_validator

from backend.contracts.common import BaseContract

from .opportunity import OpportunityAssessment, OpportunityType
from .schemas import FieldAttribute, FieldStatus

_CORE_COVERAGE_FIELDS: tuple[str, ...] = (
    "legal_name",
    "cnpj",
    "website",
    "phone",
    "email",
    "address",
    "city",
    "category",
    "registration_status",
    "social_profiles",
)
_KNOWN_STATUSES = frozenset(
    {FieldStatus.VERIFIED, FieldStatus.UNVERIFIED, FieldStatus.ABSENCE_CONFIRMED}
)
_CLOSED_MARKERS = ("BAIXADA", "INAPTA", "SUSPENSA", "NULA", "EXTINTA")


class LeadScoringWeights(BaseContract):
    """Configurable factor weights summing to 1.0."""

    commercial_need: float = Field(default=0.30, ge=0.0, le=1.0)
    evidence_confidence: float = Field(default=0.25, ge=0.0, le=1.0)
    service_fit: float = Field(default=0.20, ge=0.0, le=1.0)
    contact_availability: float = Field(default=0.15, ge=0.0, le=1.0)
    confirmed_activity: float = Field(default=0.10, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _validate_sum(self) -> "LeadScoringWeights":
        total = (
            self.commercial_need
            + self.evidence_confidence
            + self.service_fit
            + self.contact_availability
            + self.confirmed_activity
        )
        if abs(total - 1.0) > 1e-6:
            raise ValueError("LeadScoringWeights must sum to 1.0")
        return self


class ScoreFactorBreakdown(BaseContract):
    factor: str
    label: str
    score: float | None = None
    weight: float
    weighted_contribution: float
    status: Literal["known", "partial", "unknown"]
    reasons: list[str] = Field(default_factory=list)


class LeadScoreResult(BaseContract):
    entity_id: str
    commercial_score: float
    information_coverage: float
    priority: Literal["high", "medium", "low", "insufficient_evidence"]
    definitive: bool
    breakdown: list[ScoreFactorBreakdown] = Field(default_factory=list)
    top_reasons: list[str] = Field(default_factory=list)


def _attr(raw_map: dict[str, FieldAttribute | dict[str, Any]], key: str) -> FieldAttribute:
    raw = raw_map.get(key)
    if isinstance(raw, FieldAttribute):
        return raw
    if isinstance(raw, dict):
        return FieldAttribute.model_validate({"field": key, **raw})
    return FieldAttribute(field=key, status=FieldStatus.NOT_SEARCHED)


class LeadScoringEngine:
    """Rank commercial opportunities transparently without conflating unknown data with zero."""

    def __init__(
        self,
        *,
        weights: LeadScoringWeights | None = None,
        min_coverage_for_definitive: float = 30.0,
        min_evidence_for_definitive: float = 45.0,
    ) -> None:
        self.weights = weights or LeadScoringWeights()
        self.min_coverage_for_definitive = min_coverage_for_definitive
        self.min_evidence_for_definitive = min_evidence_for_definitive

    def score(
        self,
        entity_id: str,
        field_attributes: dict[str, FieldAttribute | dict[str, Any]],
        assessment: OpportunityAssessment,
        *,
        offered_service_tags: Iterable[str] | None = None,
    ) -> LeadScoreResult:
        attrs = {k: _attr(field_attributes, k) for k in set(_CORE_COVERAGE_FIELDS) | set(field_attributes)}

        # 1. Information coverage computed independently from commercial score
        known_count = sum(
            1 for f in _CORE_COVERAGE_FIELDS if attrs[f].status in _KNOWN_STATUSES
        )
        information_coverage = round((known_count / len(_CORE_COVERAGE_FIELDS)) * 100.0, 1)

        actionable = [
            o
            for o in assessment.opportunities
            if o.opportunity_type not in (OpportunityType.MANUAL_REVIEW, OpportunityType.NO_OPPORTUNITY)
        ]

        # Factor 1: Commercial Need (30%)
        if actionable:
            sev_map = {"high": 95.0, "medium": 78.0, "low": 55.0}
            best_need = max(sev_map[o.severity] * max(0.65, o.confidence) for o in actionable)
            bonus = min(10.0, max(0, len(actionable) - 1) * 4.0)
            need_score: float | None = round(min(100.0, best_need + bonus), 1)
            need_status: Literal["known", "partial", "unknown"] = "known"
            need_reasons = [f"{o.opportunity_type.value}: {o.title}" for o in actionable[:2]]
        elif assessment.primary_opportunity == OpportunityType.NO_OPPORTUNITY:
            need_score = 0.0
            need_status = "known"
            need_reasons = ["Nenhuma oportunidade comercial identificada pela auditoria"]
        else:
            need_score = None
            need_status = "unknown"
            need_reasons = ["Necessidade comercial pendente de verificação adicional"]

        # Factor 2: Evidence Confidence (25%)
        known_attrs = [attrs[f] for f in _CORE_COVERAGE_FIELDS if attrs[f].status in _KNOWN_STATUSES]
        if known_attrs:
            avg_attr_conf = sum(a.confidence for a in known_attrs) / len(known_attrs)
            opp_conf = (sum(o.confidence for o in actionable) / len(actionable)) if actionable else avg_attr_conf
            ev_score: float | None = round(min(100.0, ((avg_attr_conf * 0.5) + (opp_conf * 0.5)) * 100.0), 1)
            ev_status: Literal["known", "partial", "unknown"] = "known" if len(known_attrs) >= 3 else "partial"
            ev_reasons = [f"Confiança média das evidências: {ev_score:.1f}% ({len(known_attrs)} atributos conhecidos)"]
        else:
            ev_score = None
            ev_status = "unknown"
            ev_reasons = ["Sem evidências verificadas suficientes"]

        # Factor 3: Service Fit (20%)
        offered_set = {t.strip().casefold() for t in (offered_service_tags or []) if t and t.strip()}
        if actionable:
            rec_tags = {
                t.strip().casefold()
                for o in actionable
                for t in o.recommended_service_tags
                if t and t.strip()
            }
            if offered_set and rec_tags:
                overlap = offered_set & rec_tags
                fit_score: float | None = round(min(100.0, 40.0 + (len(overlap) / max(1, len(rec_tags))) * 60.0), 1)
                fit_status: Literal["known", "partial", "unknown"] = "known"
                fit_reasons = [f"Compatibilidade com tags: {', '.join(sorted(overlap)) or 'parcial'}"]
            else:
                fit_score = 75.0
                fit_status = "partial"
                fit_reasons = ["Oportunidade compatível com portfólio digital padrão"]
        elif assessment.primary_opportunity == OpportunityType.NO_OPPORTUNITY:
            fit_score = 0.0
            fit_status = "known"
            fit_reasons = ["Sem demanda compatível identificada"]
        else:
            fit_score = None
            fit_status = "unknown"
            fit_reasons = ["Compatibilidade indefinida até conclusão da verificação"]

        # Factor 4: Contact Availability (15%)
        phone_a = attrs["phone"]
        wa_a = attrs["whatsapp"] if "whatsapp" in attrs else FieldAttribute(field="whatsapp")
        email_a = attrs["email"]
        social_a = attrs["social_profiles"]
        contact_attrs = [phone_a, wa_a, email_a, social_a]
        if any(a.status in (FieldStatus.VERIFIED, FieldStatus.UNVERIFIED) and a.value for a in contact_attrs):
            c_pts = 0.0
            c_reasons: list[str] = []
            if phone_a.value:
                c_pts += 45.0
                c_reasons.append("Telefone disponível")
            if email_a.value:
                c_pts += 30.0
                c_reasons.append("E-mail disponível")
            if wa_a.value or (isinstance(social_a.value, dict) and social_a.value.get("whatsapp")):
                c_pts += 25.0
                c_reasons.append("WhatsApp verificado")
            elif social_a.value:
                c_pts += 15.0
                c_reasons.append("Perfil social identificado")
            contact_score: float | None = min(100.0, c_pts)
            contact_status: Literal["known", "partial", "unknown"] = "known"
            contact_reasons = c_reasons
        elif all(a.status == FieldStatus.ABSENCE_CONFIRMED for a in (phone_a, email_a)):
            contact_score = 0.0
            contact_status = "known"
            contact_reasons = ["Nenhum canal de contato encontrado após verificação múltipla"]
        else:
            contact_score = None
            contact_status = "unknown"
            contact_reasons = ["Disponibilidade de contato ainda não verificada"]

        # Factor 5: Confirmed Activity (10%)
        reg_a = attrs["registration_status"]
        web_a = attrs["website"]
        cnpj_a = attrs["cnpj"]
        reg_val = str(reg_a.value or "").strip().upper()
        if reg_val and any(m in reg_val for m in _CLOSED_MARKERS):
            act_score: float | None = 0.0
            act_status: Literal["known", "partial", "unknown"] = "known"
            act_reasons = [f"Situação cadastral inativa: {reg_val}"]
        elif reg_val == "ATIVA" or (cnpj_a.status == FieldStatus.VERIFIED) or (web_a.status == FieldStatus.VERIFIED):
            act_score = 100.0
            act_status = "known"
            act_reasons = ["Atividade empresarial confirmada"]
        elif any(a.status == FieldStatus.UNVERIFIED and a.value for a in (attrs["legal_name"], attrs["address"])):
            act_score = 70.0
            act_status = "partial"
            act_reasons = ["Sinais públicos de atividade observados"]
        else:
            act_score = None
            act_status = "unknown"
            act_reasons = ["Atividade empresarial não verificada"]

        factors = [
            ("commercial_need", "Necessidade comercial identificada", need_score, self.weights.commercial_need, need_status, need_reasons),
            ("evidence_confidence", "Confiabilidade das evidências", ev_score, self.weights.evidence_confidence, ev_status, ev_reasons),
            ("service_fit", "Compatibilidade com serviço ofertado", fit_score, self.weights.service_fit, fit_status, fit_reasons),
            ("contact_availability", "Disponibilidade de contato comercial", contact_score, self.weights.contact_availability, contact_status, contact_reasons),
            ("confirmed_activity", "Atividade empresarial confirmada", act_score, self.weights.confirmed_activity, act_status, act_reasons),
        ]

        known_weight_sum = sum(w for _, _, sc, w, _, _ in factors if sc is not None)
        breakdown: list[ScoreFactorBreakdown] = []
        weighted_sum = 0.0
        top_reasons: list[str] = []

        for key, label, sc, weight, st, reasons in factors:
            contrib = round((sc * weight / known_weight_sum), 2) if (sc is not None and known_weight_sum > 0) else 0.0
            if sc is not None:
                weighted_sum += contrib
            breakdown.append(
                ScoreFactorBreakdown(
                    factor=key,
                    label=label,
                    score=sc,
                    weight=weight,
                    weighted_contribution=contrib,
                    status=st,
                    reasons=reasons,
                )
            )
            top_reasons.extend(reasons[:1])

        commercial_score = round(min(100.0, weighted_sum), 1)
        insufficient = (
            information_coverage < self.min_coverage_for_definitive
            or ev_score is None
            or ev_score < self.min_evidence_for_definitive
            or (not actionable and assessment.primary_opportunity == OpportunityType.MANUAL_REVIEW)
        )

        if insufficient:
            priority: Literal["high", "medium", "low", "insufficient_evidence"] = "insufficient_evidence"
            definitive = False
        elif commercial_score >= 75.0:
            priority = "high"
            definitive = True
        elif commercial_score >= 50.0:
            priority = "medium"
            definitive = True
        else:
            priority = "low"
            definitive = True

        return LeadScoreResult(
            entity_id=entity_id,
            commercial_score=commercial_score,
            information_coverage=information_coverage,
            priority=priority,
            definitive=definitive,
            breakdown=breakdown,
            top_reasons=list(dict.fromkeys(top_reasons))[:5],
        )

    @staticmethod
    def rank(results: list[LeadScoreResult]) -> list[LeadScoreResult]:
        """Sort leads deterministically putting definitive high-value opportunities first."""
        return sorted(
            results,
            key=lambda r: (
                1 if r.definitive else 0,
                r.commercial_score,
                r.information_coverage,
                r.entity_id,
            ),
            reverse=True,
        )
