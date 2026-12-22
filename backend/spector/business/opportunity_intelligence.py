"""S6 deterministic Opportunity Intelligence engine over ResearchController & PainIntelligence."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Literal

from pydantic import Field, model_validator

from backend.contracts.common import BaseContract, make_id
from backend.spector.business.normalization import classify_digital_url
from backend.spector.business.research_controller import FourDimensionResearchResult
from backend.spector.business.schemas import FieldStatus
from backend.spector.business.service_catalog import DeclarativeServiceSpec, ServiceCatalogRegistry

if TYPE_CHECKING:
    from backend.spector.digital.deep_scan import DeepScanReport

_CLOSED_REGISTRATION_MARKERS = ("BAIXADA", "INAPTA", "SUSPENSA", "NULA", "EXTINTA")
_CONSOLIDATION_OVERLAP_THRESHOLD = 0.60
_CALIBRATION_NOTE = (
    "Score determinístico de priorização relativa (0–100); não representa probabilidade estatisticamente calibrada."
)

OpportunityPriority = Literal["high", "medium", "low", "insufficient_evidence"]
CommercialReadiness = Literal[
    "ready",
    "partial_economic_unknown",
    "insufficient_evidence",
    "blocked_registration",
]


class ObservedFact(BaseContract):
    """Directly observed fact backed by an explicit source/evidence reference."""

    source: str
    statement: str
    evidence_ids: list[str] = Field(default_factory=list)


class CommercialHypothesis(BaseContract):
    """Commercial interpretation or expected effect requiring operational confirmation."""

    statement: str
    requires_confirmation: bool = True
    basis: str = ""


class OpportunityScoreWeights(BaseContract):
    """Configurable Opportunity Score weights summing to 1.0 (default 20/20/10/20/20/10)."""

    frequency: float = Field(default=0.20, ge=0.0, le=1.0)
    severity: float = Field(default=0.20, ge=0.0, le=1.0)
    recency: float = Field(default=0.10, ge=0.0, le=1.0)
    confidence: float = Field(default=0.20, ge=0.0, le=1.0)
    portfolio_fit: float = Field(default=0.20, ge=0.0, le=1.0)
    feasibility: float = Field(default=0.10, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _validate_sum(self) -> "OpportunityScoreWeights":
        total = (
            self.frequency
            + self.severity
            + self.recency
            + self.confidence
            + self.portfolio_fit
            + self.feasibility
        )
        if abs(total - 1.0) > 1e-6:
            raise ValueError("OpportunityScoreWeights must sum to 1.0")
        return self


class OpportunityScoreBreakdown(BaseContract):
    """Explainable breakdown of the deterministic Opportunity Score."""

    frequency: float = Field(ge=0.0, le=100.0)
    severity: float = Field(ge=0.0, le=100.0)
    recency: float = Field(ge=0.0, le=100.0)
    confidence: float = Field(ge=0.0, le=100.0)
    portfolio_fit: float = Field(ge=0.0, le=100.0)
    feasibility: float = Field(ge=0.0, le=100.0)
    raw_weighted_score: float = Field(ge=0.0, le=100.0)
    final_score: float = Field(ge=0.0, le=100.0)
    confidence_cap_applied: bool = False
    weights: dict[str, float] = Field(default_factory=dict)
    calibration_note: str = _CALIBRATION_NOTE


class QualifiedOpportunity(BaseContract):
    """Evidence-grounded commercial opportunity tied to a declarative catalog service."""

    opportunity_id: str = Field(default_factory=lambda: make_id("qop"))
    service_id: str
    service_name: str
    category: str
    related_problems: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    observed_facts: list[ObservedFact] = Field(default_factory=list)
    commercial_hypotheses: list[CommercialHypothesis] = Field(default_factory=list)
    justification: str
    potential_impact: str
    portfolio_fit_score: float = Field(ge=0.0, le=100.0)
    confidence_score: float = Field(ge=0.0, le=100.0)
    opportunity_score: float = Field(ge=0.0, le=100.0)
    score_breakdown: OpportunityScoreBreakdown
    priority: OpportunityPriority
    requirements_to_confirm: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    consolidated_from_services: list[str] = Field(default_factory=list)


class QualifiedOpportunityReport(BaseContract):
    """Ranked portfolio-aligned opportunities plus explicit out-of-portfolio exclusions."""

    entity_id: str
    session_id: str | None = None
    opportunities: list[QualifiedOpportunity] = Field(default_factory=list)
    out_of_portfolio_ignored: list[dict[str, str]] = Field(default_factory=list)
    primary_opportunity_score: float = Field(default=0.0, ge=0.0, le=100.0)
    commercial_readiness: CommercialReadiness = "insufficient_evidence"
    calibration_note: str = _CALIBRATION_NOTE
    llm_tokens_used: int = 0


class _CandidateAccumulator:
    """Internal mutable collector before scoring and consolidation."""

    def __init__(self, spec: DeclarativeServiceSpec) -> None:
        self.spec = spec
        self.related_problems: list[str] = []
        self.evidence_ids: list[str] = []
        self.observed_facts: list[ObservedFact] = []
        self.commercial_hypotheses: list[CommercialHypothesis] = []
        self.freq_scores: list[float] = []
        self.sev_scores: list[float] = []
        self.rec_scores: list[float] = []
        self.conf_scores: list[float] = []
        self.feas_scores: list[float] = []
        self.fit_scores: list[float] = []
        self.consolidated_from: list[str] = []

    def add_signal(
        self,
        *,
        problem_label: str,
        evidence_ids: list[str],
        fact: ObservedFact,
        hypothesis: CommercialHypothesis,
        frequency: float,
        severity: float,
        recency: float,
        confidence: float,
        portfolio_fit: float,
        feasibility: float,
    ) -> None:
        if problem_label not in self.related_problems:
            self.related_problems.append(problem_label)
        for eid in evidence_ids:
            if eid and eid not in self.evidence_ids:
                self.evidence_ids.append(eid)
        self.observed_facts.append(fact)
        self.commercial_hypotheses.append(hypothesis)
        self.freq_scores.append(frequency)
        self.sev_scores.append(severity)
        self.rec_scores.append(recency)
        self.conf_scores.append(confidence)
        self.feas_scores.append(feasibility)
        self.fit_scores.append(portfolio_fit)

    def merge_from(self, other: "_CandidateAccumulator") -> None:
        for p in other.related_problems:
            if p not in self.related_problems:
                self.related_problems.append(p)
        for eid in other.evidence_ids:
            if eid not in self.evidence_ids:
                self.evidence_ids.append(eid)
        self.observed_facts.extend(other.observed_facts)
        self.commercial_hypotheses.extend(other.commercial_hypotheses)
        self.freq_scores.extend(other.freq_scores)
        self.sev_scores.extend(other.sev_scores)
        self.rec_scores.extend(other.rec_scores)
        self.conf_scores.extend(other.conf_scores)
        self.feas_scores.extend(other.feas_scores)
        self.fit_scores.extend(other.fit_scores)
        if other.spec.service_id not in self.consolidated_from:
            self.consolidated_from.append(other.spec.service_id)
        for cid in other.consolidated_from:
            if cid not in self.consolidated_from:
                self.consolidated_from.append(cid)


def _avg(values: list[float], default: float = 0.0) -> float:
    return round(sum(values) / len(values), 1) if values else default


def _clamp(value: float) -> float:
    return round(max(0.0, min(100.0, float(value))), 1)


def _score_candidate(
    acc: _CandidateAccumulator,
    weights: OpportunityScoreWeights,
) -> tuple[OpportunityScoreBreakdown, OpportunityPriority]:
    # Frequency/severity/feasibility/fit reflect observed signals; confidence caps prevent masking weak evidence.
    freq = _clamp(max(acc.freq_scores, default=0.0))
    sev = _clamp(max(acc.sev_scores, default=0.0))
    rec = _clamp(max(acc.rec_scores, default=50.0))
    conf = _clamp(_avg(acc.conf_scores, 0.0))
    fit = _clamp(max(acc.fit_scores, default=0.0))
    feas = _clamp(_avg(acc.feas_scores, 70.0))

    raw = round(
        weights.frequency * freq
        + weights.severity * sev
        + weights.recency * rec
        + weights.confidence * conf
        + weights.portfolio_fit * fit
        + weights.feasibility * feas,
        1,
    )

    cap_applied = False
    final = raw
    if conf < 40.0:
        capped = _clamp(conf + 10.0)
        if capped < final:
            final = capped
            cap_applied = True
        priority: OpportunityPriority = "insufficient_evidence"
    elif conf < 55.0:
        capped = _clamp(conf + 15.0)
        if capped < final:
            final = capped
            cap_applied = True
        priority = "medium" if final >= 50.0 else "low"
    else:
        if final >= 75.0:
            priority = "high"
        elif final >= 50.0:
            priority = "medium"
        else:
            priority = "low"

    breakdown = OpportunityScoreBreakdown(
        frequency=freq,
        severity=sev,
        recency=rec,
        confidence=conf,
        portfolio_fit=fit,
        feasibility=feas,
        raw_weighted_score=raw,
        final_score=final,
        confidence_cap_applied=cap_applied,
        weights=weights.model_dump(mode="json"),
    )
    return breakdown, priority


def _overlap_ratio(ids_a: list[str], ids_b: list[str]) -> float:
    sa, sb = set(ids_a), set(ids_b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / min(len(sa), len(sb))


class QualifiedOpportunityEngine:
    """Deterministic S6 Opportunity Intelligence engine (zero LLM tokens)."""

    def __init__(
        self,
        *,
        catalog: ServiceCatalogRegistry | None = None,
        weights: OpportunityScoreWeights | None = None,
    ) -> None:
        self.catalog = catalog or ServiceCatalogRegistry()
        self.weights = weights or OpportunityScoreWeights()

    def _get_or_create(
        self,
        buckets: dict[str, _CandidateAccumulator],
        spec: DeclarativeServiceSpec,
    ) -> _CandidateAccumulator:
        acc = buckets.get(spec.service_id)
        if acc is None:
            acc = _CandidateAccumulator(spec)
            buckets[spec.service_id] = acc
        return acc

    def evaluate(
        self,
        research: FourDimensionResearchResult,
        *,
        deep_scan: DeepScanReport | None = None,
    ) -> QualifiedOpportunityReport:
        reg_status = (research.economic.registration_status or "").strip().upper()
        if reg_status and any(m in reg_status for m in _CLOSED_REGISTRATION_MARKERS):
            return QualifiedOpportunityReport(
                entity_id=research.entity_id,
                session_id=research.session_id,
                opportunities=[],
                out_of_portfolio_ignored=[],
                primary_opportunity_score=0.0,
                commercial_readiness="blocked_registration",
                llm_tokens_used=0,
            )

        buckets: dict[str, _CandidateAccumulator] = {}
        out_of_portfolio: list[dict[str, str]] = []

        # 1. Map validated PainClusters (strictly excluding out-of-portfolio pains)
        for cluster in research.customer.pain_report.clusters:
            if not cluster.solvable_by_portfolio:
                out_of_portfolio.append(
                    {
                        "pain_key": cluster.pain_key,
                        "title": cluster.title,
                        "reason": cluster.out_of_portfolio_reason or "Fora do portfólio de serviços",
                    }
                )
                continue
            matched_specs = self.catalog.match_by_pain_key(cluster.pain_key)
            if not matched_specs:
                out_of_portfolio.append(
                    {
                        "pain_key": cluster.pain_key,
                        "title": cluster.title,
                        "reason": "Nenhum serviço do catálogo cobre esta dor",
                    }
                )
                continue
            # Prefer the service whose primary pain_key (index 0) matches this cluster directly.
            primary_spec = next(
                (spec for spec in matched_specs if spec.pain_keys and spec.pain_keys[0] == cluster.pain_key),
                matched_specs[0],
            )
            fit_score = 92.0 if (primary_spec.pain_keys and cluster.pain_key == primary_spec.pain_keys[0]) else 80.0
            acc = self._get_or_create(buckets, primary_spec)
            src_list = ", ".join(sorted(cluster.sources.keys())) or "fontes analisadas"
            acc.add_signal(
                problem_label=f"{cluster.title} ({cluster.report_count} relato(s))",
                evidence_ids=list(cluster.evidence_ids),
                fact=ObservedFact(
                    source=src_list,
                    statement=f"{cluster.report_count} relato(s) único(s) classificados em '{cluster.title}' (resolução: {cluster.resolution_status}).",
                    evidence_ids=list(cluster.evidence_ids),
                ),
                hypothesis=CommercialHypothesis(
                    statement=f"Adoção de '{primary_spec.name}' pode reduzir o atrito operacional associado a '{cluster.title}'.",
                    requires_confirmation=True,
                    basis="Correspondência entre dor recorrente relatada e escopo do catálogo; confirmar causa raiz em reunião.",
                ),
                frequency=cluster.frequency_score,
                severity=cluster.severity_score,
                recency=cluster.recency_score,
                confidence=cluster.confidence_score,
                portfolio_fit=fit_score,
                feasibility=cluster.tech_feasibility_score,
            )

        # 2. Map verified digital signals from QuickScan / DeepScan / Competitive Benchmark
        eff_quick = deep_scan.quick_scan if deep_scan is not None else research.quick_scan
        website_attr = research.field_attributes.get("website")
        website_checked = list(website_attr.checked_sources) if website_attr is not None else []

        def _add_digital(
            trigger: str,
            *,
            problem_label: str,
            evidence_id: str,
            source: str,
            fact_text: str,
            hyp_text: str,
            requires_confirmation: bool,
            severity: float,
            confidence: float,
            portfolio_fit: float = 88.0,
            feasibility: float = 88.0,
        ) -> None:
            specs = self.catalog.match_by_digital_trigger(trigger)
            if not specs:
                return
            acc = self._get_or_create(buckets, specs[0])
            acc.add_signal(
                problem_label=problem_label,
                evidence_ids=[evidence_id],
                fact=ObservedFact(source=source, statement=fact_text, evidence_ids=[evidence_id]),
                hypothesis=CommercialHypothesis(
                    statement=hyp_text,
                    requires_confirmation=requires_confirmation,
                    basis="Diagnóstico técnico determinístico",
                ),
                frequency=60.0,
                severity=severity,
                recency=85.0,
                confidence=confidence,
                portfolio_fit=portfolio_fit,
                feasibility=feasibility,
            )

        # Website creation ONLY when ABSENCE_CONFIRMED across >= 2 independent sources
        if (
            research.digital.website_status == FieldStatus.ABSENCE_CONFIRMED
            and len({s.strip().casefold() for s in website_checked if s and s.strip()}) >= 2
        ):
            _add_digital(
                "missing_website",
                problem_label="Ausência confirmada de site oficial",
                evidence_id=f"dig:{research.entity_id}:missing_website",
                source=",".join(sorted(set(website_checked))),
                fact_text="Site oficial confirmado ausente em múltiplas fontes independentes.",
                hyp_text="Site próprio pode ampliar visibilidade orgânica e centralizar captação digital.",
                requires_confirmation=False,
                severity=85.0,
                confidence=88.0,
                portfolio_fit=95.0,
                feasibility=95.0,
            )

        audited_url = (eff_quick.final_url or eff_quick.url) if eff_quick is not None else ""
        quick_is_own_site = bool(
            eff_quick is not None
            and eff_quick.status == "ok"
            and research.digital.website
            and research.digital.website_classification == "official_website"
            and audited_url
            and classify_digital_url(audited_url).is_own_institutional_site
        )
        if quick_is_own_site and eff_quick is not None:
            if not eff_quick.uses_https:
                _add_digital(
                    "missing_https",
                    problem_label="Site sem HTTPS",
                    evidence_id=f"dig:{research.entity_id}:missing_https",
                    source="quick_scan",
                    fact_text=f"Site {audited_url} não utiliza HTTPS.",
                    hyp_text="Migração para HTTPS reduz alertas de insegurança no navegador e melhora SEO.",
                    requires_confirmation=False,
                    severity=82.0,
                    confidence=92.0,
                )
            eff_seo = deep_scan.seo_score if deep_scan is not None else eff_quick.seo_score
            seo_issues = [i for i in eff_quick.issues if i.dimension == "seo"]
            if eff_seo < 65.0 or len(seo_issues) >= 2:
                _add_digital(
                    "low_seo",
                    problem_label=f"SEO técnico abaixo do ideal ({eff_seo}/100)",
                    evidence_id=f"dig:{research.entity_id}:low_seo",
                    source="quick_scan",
                    fact_text=f"Auditoria técnica de {audited_url} registrou SEO score {eff_seo}/100 e {len(seo_issues)} problema(s) de SEO.",
                    hyp_text="Otimizações técnicas de SEO podem melhorar indexação e tráfego orgânico local.",
                    requires_confirmation=True,
                    severity=68.0,
                    confidence=85.0,
                )
            if (
                (deep_scan is not None and deep_scan.performance_score is not None and deep_scan.performance_score < 65.0)
                or (eff_quick.response_time_ms is not None and eff_quick.response_time_ms >= 2500.0)
            ):
                _add_digital(
                    "slow_performance",
                    problem_label="Performance web lenta",
                    evidence_id=f"dig:{research.entity_id}:slow_performance",
                    source="deep_scan" if deep_scan is not None else "quick_scan",
                    fact_text=f"Auditoria de {audited_url} apontou tempo de resposta elevado ou score de performance abaixo de 65/100.",
                    hyp_text="Otimização de carregamento tende a reduzir abandono em dispositivos móveis.",
                    requires_confirmation=True,
                    severity=72.0,
                    confidence=86.0,
                )
            resp_issues = [i for i in eff_quick.issues if i.dimension == "responsiveness"]
            if resp_issues or not eff_quick.has_viewport_meta:
                _add_digital(
                    "poor_responsiveness",
                    problem_label="Problemas de responsividade móvel",
                    evidence_id=f"dig:{research.entity_id}:poor_responsiveness",
                    source="quick_scan",
                    fact_text=f"Site {audited_url} sem viewport adequado ou com falhas de responsividade detectadas.",
                    hyp_text="Adequação UX/UI mobile pode melhorar conversão de visitantes em celulares.",
                    requires_confirmation=True,
                    severity=70.0,
                    confidence=82.0,
                )
            if not eff_quick.has_contact_form and not eff_quick.whatsapp_links:
                _add_digital(
                    "missing_digital_capture",
                    problem_label="Sem captação digital detectada no site",
                    evidence_id=f"dig:{research.entity_id}:missing_digital_capture",
                    source="quick_scan",
                    fact_text=f"Formulário de contato e links WhatsApp não foram detectados na página analisada ({audited_url}).",
                    hyp_text="Incluir canal automatizado de captação pode evitar perda de leads fora do horário comercial.",
                    requires_confirmation=True,
                    severity=62.0,
                    confidence=65.0,
                )

        # Competitive gaps (verified = absent; probable = not_detected, requires confirmation!)
        gap_map = (
            ("online_booking", "missing_online_booking", "Agendamento online"),
            ("automated_support", "missing_automated_support", "Atendimento automatizado"),
            ("client_portal", "missing_client_portal", "Portal do cliente"),
        )
        for feat_key, trigger, label in gap_map:
            if feat_key in research.competitive.verified_gaps:
                _add_digital(
                    trigger,
                    problem_label=f"Lacuna competitiva verificada: {label}",
                    evidence_id=f"cmp:{research.entity_id}:verified:{feat_key}",
                    source="competitive_benchmark",
                    fact_text=f"Concorrente(s) analisado(s) exibem '{label}', ausente de forma confirmada no alvo.",
                    hyp_text=f"Implementar '{label}' pode equiparar a proposta digital ao segmento local.",
                    requires_confirmation=True,
                    severity=74.0,
                    confidence=80.0,
                )
            elif feat_key in research.competitive.probable_gaps:
                _add_digital(
                    trigger,
                    problem_label=f"Lacuna competitiva provável (não detectada): {label}",
                    evidence_id=f"cmp:{research.entity_id}:probable:{feat_key}",
                    source="competitive_benchmark",
                    fact_text=f"Concorrente(s) exibem '{label}'; funcionalidade não detectada no HTML do alvo (não comprova ausência).",
                    hyp_text=f"Confirmar em abordagem se '{label}' existe fora do site; caso contrário, avaliar implantação.",
                    requires_confirmation=True,
                    severity=58.0,
                    confidence=50.0,
                )

        # 3. Consolidate overlapping companion services sharing >= 60% evidence IDs
        scored_order = sorted(
            buckets.values(),
            key=lambda acc: _score_candidate(acc, self.weights)[0].final_score,
            reverse=True,
        )
        removed: set[str] = set()
        for primary in scored_order:
            if primary.spec.service_id in removed:
                continue
            for companion_id in primary.spec.consolidates_with:
                if companion_id in removed or companion_id not in buckets:
                    continue
                companion = buckets[companion_id]
                if _overlap_ratio(primary.evidence_ids, companion.evidence_ids) >= _CONSOLIDATION_OVERLAP_THRESHOLD:
                    primary.merge_from(companion)
                    removed.add(companion_id)

        # 4. Build final ranked QualifiedOpportunity list (unknown economic info never lowers score)
        opportunities: list[QualifiedOpportunity] = []
        for service_id, acc in buckets.items():
            if service_id in removed:
                continue
            breakdown, priority = _score_candidate(acc, self.weights)
            problems_txt = "; ".join(acc.related_problems[:3])
            justification = (
                f"Recomendação de '{acc.spec.name}' sustentada por {len(acc.evidence_ids)} evidência(s): {problems_txt}."
            )
            opportunities.append(
                QualifiedOpportunity(
                    service_id=acc.spec.service_id,
                    service_name=acc.spec.name,
                    category=acc.spec.category,
                    related_problems=acc.related_problems,
                    evidence_ids=acc.evidence_ids,
                    observed_facts=acc.observed_facts,
                    commercial_hypotheses=acc.commercial_hypotheses,
                    justification=justification,
                    potential_impact=acc.spec.description,
                    portfolio_fit_score=breakdown.portfolio_fit,
                    confidence_score=breakdown.confidence,
                    opportunity_score=breakdown.final_score,
                    score_breakdown=breakdown,
                    priority=priority,
                    requirements_to_confirm=list(acc.spec.requirements),
                    limitations=list(acc.spec.limitations),
                    consolidated_from_services=acc.consolidated_from,
                )
            )

        opportunities.sort(key=lambda o: (o.opportunity_score, o.confidence_score), reverse=True)
        primary_score = opportunities[0].opportunity_score if opportunities else 0.0

        # Commercial readiness separates commercial sufficiency from unknown economic profile
        actionable = [o for o in opportunities if o.priority != "insufficient_evidence"]
        if not actionable:
            readiness: CommercialReadiness = "insufficient_evidence"
        elif research.sufficiency.economic_sufficient:
            readiness = "ready"
        else:
            readiness = "partial_economic_unknown"

        return QualifiedOpportunityReport(
            entity_id=research.entity_id,
            session_id=research.session_id,
            opportunities=opportunities,
            out_of_portfolio_ignored=out_of_portfolio,
            primary_opportunity_score=primary_score,
            commercial_readiness=readiness,
            llm_tokens_used=0,
        )
