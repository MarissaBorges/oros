"""Deterministic Pain Intelligence engine and EvidenceValidator (zero LLM tokens)."""

from __future__ import annotations

import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from pydantic import Field

from backend.contracts.common import BaseContract, make_id, utc_now
from backend.spector.business.evidence import SOURCE_RELIABILITY
from backend.spector.business.normalization import fuzzy_token_sort_ratio, normalize_text
from backend.spector.collectors.schemas import CollectedReport
from backend.spector.security import sanitize_untrusted_text

ResolutionStatus = Literal["unresolved", "partially_resolved", "resolved", "unknown"]

PLATFORM_BIAS_WEIGHTS: dict[str, float] = {
    # Complaint-only negative-bias platforms
    "reclame_aqui": 0.65,
    "consumidor_gov": 0.70,
    # Mixed review platforms
    "google_places": 1.0,
    "google_maps": 1.0,
    "browser_use_maps": 1.0,
    "tripadvisor": 0.95,
    "trustpilot": 0.90,
    "app_store": 0.90,
    # Social / institutional site
    "official_website": 0.85,
    "instagram": 0.85,
    "facebook": 0.85,
    "linkedin": 0.85,
}
_DEFAULT_PLATFORM_BIAS_WEIGHT = 0.80

_RE_SEVERITY_BOOST = re.compile(
    r"\b(procon|processo|nunca mais|desisti|prejuiz[oa]|cancelar|pior|absurd[oa])\b",
    re.IGNORECASE,
)
_RE_ISO_DATE = re.compile(r"(\d{4})-(\d{2})-(\d{2})(?:[T\s](\d{2}):(\d{2})(?::(\d{2}))?)?")
_RE_BR_DATE = re.compile(r"\b(\d{2})/(\d{2})/(\d{4})\b")
_RE_RELATIVE_PT = re.compile(
    r"\bh[aá]\s+(?:(\d+)|um|uma)\s*(dia|dias|semana|semanas|m[eê]s|meses|ano|anos)\b",
    re.IGNORECASE,
)
_RE_RELATIVE_EN = re.compile(
    r"\b(\d+|a|an)\s+(day|days|week|weeks|month|months|year|years)\s+ago\b",
    re.IGNORECASE,
)

_MIN_REPORT_CHARS = 12
_NEAR_DUP_MIN_LEN = 32
_NEAR_DUP_SORT_THRESHOLD = 92.0
_NEAR_DUP_LEN_RATIO = 0.85
_NEAR_DUP_MAX_DAYS = 14
_EXACT_DUP_DISTINCT_AUTHOR_MAX_DAYS = 7
_EXACT_DUP_SHORT_LEN = 40
_MIN_TECH_FEASIBILITY_FOR_PORTFOLIO = 35.0


class _PainTaxonomyEntry(BaseContract):
    pain_key: str
    title: str
    category: str
    tech_feasibility_score: float = Field(ge=0.0, le=100.0)
    default_solvable_by_portfolio: bool = True
    out_of_portfolio_reason: str | None = None
    keywords: tuple[str, ...] = ()
    strong_phrases: tuple[str, ...] = ()
    context_groups: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...] = ()
    exclude_terms: tuple[str, ...] = ()
    override_phrases: tuple[str, ...] = ()
    segment_boost_terms: dict[str, tuple[str, ...]] = Field(default_factory=dict)


PAIN_TAXONOMY: tuple[_PainTaxonomyEntry, ...] = (
    # Portfolio-solvable pains
    _PainTaxonomyEntry(
        pain_key="slow_response_support",
        title="Demora no atendimento e falta de retorno",
        category="customer_support",
        tech_feasibility_score=90.0,
        default_solvable_by_portfolio=True,
        strong_phrases=(
            "nao responde",
            "ninguem responde",
            "sem retorno",
            "falta de retorno",
            "fila de espera",
            "nao atende",
            "demorou para responder",
            "demorou pra responder",
            "demora no atendimento",
            "atraso no atendimento",
            "atraso de atendimento",
            "atendimento demorado",
            "suporte nao resolve",
            "ia nao resolve",
            "sem resposta",
            "nao retornam",
        ),
        context_groups=(
            (
                ("atendimento", "suporte", "whatsapp", "telefone", "chat", "recepcao", "sac", "contato", "mensagem", "atendente"),
                ("demora", "demorou", "demorando", "atraso", "atrasou", "lento", "horas", "dias", "esperando", "ignora", "ignorando", "nao retorna", "nao respondeu", "dificil falar"),
            ),
        ),
    ),
    _PainTaxonomyEntry(
        pain_key="no_online_booking",
        title="Dificuldade de agendamento e remarcação",
        category="scheduling",
        tech_feasibility_score=95.0,
        default_solvable_by_portfolio=True,
        strong_phrases=(
            "agendamento online",
            "marcar consulta",
            "marcar horario",
            "marcar exame",
            "agendar consulta",
            "agendar horario",
            "agendar exame",
            "remarcar consulta",
            "remarcar horario",
            "remarcar exame",
            "cancelar consulta",
            "cancelamento de consulta",
            "cancelamento da consulta",
            "horario disponivel",
            "so por telefone",
            "dificuldade para agendar",
            "dificuldade de agendamento",
            "nao consigo agendar",
            "nao consegui agendar",
            "sem horario disponivel",
            "sem vaga na agenda",
        ),
        context_groups=(
            (
                ("agendar", "agendamento", "remarcar", "remarcacao", "agenda", "cancelar", "cancelamento"),
                ("consulta", "exame", "horario", "horarios", "sessao", "clinica", "dentista", "medico", "salao", "barbearia", "online", "telefone", "recepcao"),
            ),
        ),
        exclude_terms=(
            "entrega",
            "entregador",
            "transportadora",
            "frete",
            "pedido",
            "pedidos",
            "encomenda",
            "pacote",
            "compra",
            "produto",
            "devolver",
            "devolucao",
            "reembolso",
            "estorno",
        ),
        override_phrases=(
            "marcar consulta",
            "agendar consulta",
            "remarcar consulta",
            "cancelar consulta",
            "cancelamento de consulta",
            "cancelamento da consulta",
            "marcar horario",
            "agendamento online",
            "remarcar horario",
            "agendar exame",
        ),
        segment_boost_terms={
            "healthcare_dental": ("consulta", "exame", "retorno", "dentista"),
            "beauty_wellness": ("horario", "sessao", "atendimento"),
        },
    ),
    _PainTaxonomyEntry(
        pain_key="poor_communication_followup",
        title="Falhas de comunicação, confirmação e acompanhamento",
        category="communication",
        tech_feasibility_score=85.0,
        default_solvable_by_portfolio=True,
        strong_phrases=(
            "esqueceram",
            "nao avisaram",
            "sem aviso",
            "sem aviso previo",
            "falta de comunicacao",
            "perdeu o cadastro",
            "sem confirmacao",
            "nao confirmaram",
            "nao enviaram lembrete",
            "sem explicacao",
            "desorganizado",
            "desorganizada",
        ),
        context_groups=(
            (
                ("lembrete", "confirmacao", "aviso", "cadastro", "comunicacao"),
                ("nao", "sem", "falta", "esquec", "esqueceram", "perdeu", "errad", "falha"),
            ),
        ),
    ),
    _PainTaxonomyEntry(
        pain_key="order_delivery_tracking",
        title="Falta de rastreamento e atrasos na entrega",
        category="logistics_orders",
        tech_feasibility_score=88.0,
        default_solvable_by_portfolio=True,
        strong_phrases=(
            "rastreamento",
            "codigo de rastreio",
            "status do pedido",
            "atraso na entrega",
            "entrega atrasada",
            "atrasa entrega",
            "atrasou a entrega",
            "pedido atrasou",
            "pedido atrasado",
            "atraso no pedido",
            "atraso de pedido",
            "nao chegou",
            "nao recebi",
            "nao entrega",
            "nao entregou",
            "nao entregaram",
            "produto nao chega",
            "acompanhar pedido",
            "acompanhar servico",
            "cancelamento de entrega",
            "cancelamento da entrega",
            "entrega cancelada",
            "prazo de entrega",
            "data prometida",
            "entregou para um vizinho",
            "endereco errado",
        ),
        context_groups=(
            (
                ("pedido", "pedidos", "entrega", "entregas", "encomenda", "frete", "transportadora", "entregador", "envio", "pacote", "produto", "compra"),
                ("atraso", "atrasou", "atrasado", "atrasada", "atrasa", "demora", "demorou", "prazo", "extraviado", "extravio", "sumiu", "nao chegou", "nao veio", "nao recebi", "nao entregou", "vizinho", "errado", "cancelada", "cancelamento"),
            ),
        ),
    ),
    _PainTaxonomyEntry(
        pain_key="billing_payment_friction",
        title="Atritos em orçamento, cobrança e pagamento",
        category="payments_billing",
        tech_feasibility_score=82.0,
        default_solvable_by_portfolio=True,
        strong_phrases=(
            "cobranca indevida",
            "cobraram a mais",
            "cobranca duplicada",
            "erro no pagamento",
            "problema no pagamento",
            "nao consigo pagar",
            "falha no pagamento",
            "boleto errado",
            "fatura errada",
            "problema com nota fiscal",
            "sem nota fiscal",
            "nao emitem nota fiscal",
            "demora no orcamento",
            "nao enviam orcamento",
            "erro na cobranca",
        ),
        context_groups=(
            (
                ("orcamento", "cobranca", "nota fiscal", "boleto", "pix", "pagamento", "fatura", "cartao"),
                ("erro", "problema", "indevida", "indevido", "duplicada", "duplicado", "recusado", "bloqueado", "errado", "errada", "falha", "nao consigo", "nao enviam", "demora", "dificuldade", "atrito", "atraso"),
            ),
        ),
    ),
    _PainTaxonomyEntry(
        pain_key="broken_digital_experience",
        title="Experiência digital quebrada ou instável",
        category="digital_experience",
        tech_feasibility_score=92.0,
        default_solvable_by_portfolio=True,
        strong_phrases=(
            "site fora",
            "site lento",
            "site nao funciona",
            "link quebrado",
            "erro no site",
            "aplicativo travando",
            "app travando",
            "app nao abre",
            "portal nao abre",
            "erro no login",
            "nao consigo fazer login",
            "nao consigo acessar o site",
            "sistema fora do ar",
            "pagina nao carrega",
        ),
        context_groups=(
            (
                ("site", "aplicativo", "app", "portal", "sistema", "login", "pagina"),
                ("fora do ar", "lento", "travando", "trava", "erro", "quebrado", "nao funciona", "nao abre", "nao carrega", "bug", "caiu", "falha", "nao consigo"),
            ),
        ),
    ),
    # Operational/financial dispute categories separated from software recommendations
    _PainTaxonomyEntry(
        pain_key="refund_reimbursement_dispute",
        title="Disputa de reembolso, estorno ou retenção de valor",
        category="refunds",
        tech_feasibility_score=55.0,
        default_solvable_by_portfolio=False,
        out_of_portfolio_reason="Disputa de reembolso/estorno exige validação de política financeira antes de recomendar software",
        strong_phrases=(
            "retem meu dinheiro",
            "dinheiro retido",
            "sem reembolso",
            "nao recebi o reembolso",
            "nao devolveram meu dinheiro",
            "nao devolvem meu dinheiro",
            "nao estornaram",
            "estorno pendente",
            "aguardando reembolso",
            "aguardando estorno",
            "atraso no reembolso",
            "atraso no estorno",
            "problema com reembolso",
            "problema com estorno",
            "negaram o reembolso",
        ),
        context_groups=(
            (
                ("reembolso", "estorno", "ressarcimento", "dinheiro"),
                ("nao", "sem", "atraso", "atrasado", "demora", "pendente", "retido", "retem", "indevidamente", "aguardando", "recusado", "negado", "problema", "dificuldade", "devolve", "devolveram"),
            ),
        ),
    ),
    _PainTaxonomyEntry(
        pain_key="post_sales_returns_cancellation",
        title="Pós-venda, troca, devolução e cancelamento de pedido",
        category="post_sales",
        tech_feasibility_score=55.0,
        default_solvable_by_portfolio=False,
        out_of_portfolio_reason="Fluxo de pós-venda, troca ou devolução exige validação operacional antes de recomendar software",
        strong_phrases=(
            "cancelar minha compra",
            "cancelar o pedido",
            "cancelar pedido",
            "cancelamento de pedido",
            "cancelamento do pedido",
            "cancelamento da compra",
            "codigo de devolucao",
            "codigo para devolver",
            "nao consigo devolver",
            "nao consigo cancelar",
            "dificuldade na troca",
            "problema na troca",
            "pos venda",
            "pos-venda",
            "garantia negada",
            "recusaram a troca",
            "recusaram a devolucao",
        ),
        context_groups=(
            (
                ("devolucao", "devolver", "troca", "trocar", "garantia", "pos venda"),
                ("produto", "compra", "pedido", "item", "codigo", "nao consigo", "recusaram", "dificuldade", "problema", "nao corresponde", "defeito", "cancelar"),
            ),
        ),
    ),
    # Out-of-portfolio pains
    _PainTaxonomyEntry(
        pain_key="service_quality_human",
        title="Qualidade de atendimento ou execução humana",
        category="out_of_portfolio_human",
        tech_feasibility_score=15.0,
        default_solvable_by_portfolio=False,
        out_of_portfolio_reason="Problema de execução humana/técnica fora do escopo de software",
        strong_phrases=(
            "mal educado",
            "mal educada",
            "grosseria",
            "comida fria",
            "servico mal feito",
            "produto estragado",
            "qualidade pessima",
            "descaso presencial",
        ),
    ),
    _PainTaxonomyEntry(
        pain_key="pricing_complaint",
        title="Reclamação sobre preço ou política comercial",
        category="out_of_portfolio_pricing",
        tech_feasibility_score=10.0,
        default_solvable_by_portfolio=False,
        out_of_portfolio_reason="Política comercial/preço fora do portfólio tecnológico",
        strong_phrases=(
            "caro demais",
            "preco abusivo",
            "muito caro",
            "valor absurdo",
        ),
    ),
    _PainTaxonomyEntry(
        pain_key="physical_infrastructure",
        title="Problemas de infraestrutura física",
        category="out_of_portfolio_physical",
        tech_feasibility_score=5.0,
        default_solvable_by_portfolio=False,
        out_of_portfolio_reason="Infraestrutura física fora do escopo tecnológico",
        strong_phrases=(
            "estacionamento",
            "ar condicionado",
            "sujeira",
            "sujo",
            "banheiro",
            "espaco apertado",
            "barulho",
        ),
    ),
)

_TAXONOMY_BY_KEY: dict[str, _PainTaxonomyEntry] = {entry.pain_key: entry for entry in PAIN_TAXONOMY}


class NormalizedPainReport(BaseContract):
    """Normalized report aligned with v030 spector_pain_report plus dedup metadata."""

    id: str = Field(default_factory=lambda: make_id("spr"))
    company_id: str
    session_id: str | None = None
    source: str
    source_url: str | None = None
    author_hash: str | None = None
    rating: float | None = None
    published_at: str | None = None
    raw_text_excerpt: str
    content_hash: str
    is_negative: bool = False
    dedup_group_id: str = Field(default_factory=lambda: make_id("sdg"))
    platform_bias_weight: float = Field(default=1.0, ge=0.0, le=1.0)
    resolved_by_company: bool | None = None
    is_duplicate: bool = False
    duplicate_of_id: str | None = None
    created_at: str = Field(default_factory=lambda: utc_now().isoformat())


class PainCluster(BaseContract):
    """Cluster of related negative reports scored across the 8 Pain Intelligence criteria."""

    id: str = Field(default_factory=lambda: make_id("spc"))
    company_id: str
    session_id: str | None = None
    pain_key: str
    title: str
    category: str
    report_count: int = 0
    negative_count: int = 0
    frequency_score: float = Field(default=0.0, ge=0.0, le=100.0)
    recency_score: float = Field(default=0.0, ge=0.0, le=100.0)
    severity_score: float = Field(default=0.0, ge=0.0, le=100.0)
    temporal_recurrence_score: float = Field(default=0.0, ge=0.0, le=100.0)
    corroboration_score: float = Field(default=0.0, ge=0.0, le=100.0)
    resolution_status: ResolutionStatus = "unknown"
    tech_feasibility_score: float = Field(default=0.0, ge=0.0, le=100.0)
    confidence_score: float = Field(default=0.0, ge=0.0, le=100.0)
    solvable_by_portfolio: bool = True
    out_of_portfolio_reason: str | None = None
    sources: dict[str, int] = Field(default_factory=dict)
    evidence_ids: list[str] = Field(default_factory=list)
    sample_excerpts: list[str] = Field(default_factory=list)
    created_at: str = Field(default_factory=lambda: utc_now().isoformat())


class PainIntelligenceReport(BaseContract):
    """Aggregated Pain Intelligence output after deterministic validation."""

    company_id: str
    session_id: str | None = None
    total_reports_analyzed: int = 0
    unique_reports_count: int = 0
    duplicates_removed: int = 0
    negative_reports_count: int = 0
    pains_identified_count: int = 0
    portfolio_pains_count: int = 0
    out_of_portfolio_pains_count: int = 0
    unclassified_reports_count: int = 0
    unclassified_evidence_ids: list[str] = Field(default_factory=list)
    sources_breakdown: dict[str, int] = Field(default_factory=dict)
    reports: list[NormalizedPainReport] = Field(default_factory=list)
    clusters: list[PainCluster] = Field(default_factory=list)
    validation_warnings: list[str] = Field(default_factory=list)
    validated: bool = True


def _clamp_score(value: float) -> float:
    return round(max(0.0, min(100.0, float(value))), 1)


def _ephemeral_author_key(raw_value: str | None, salt: str) -> str | None:
    clean = (raw_value or "").strip()
    if not clean:
        return None
    return hashlib.sha256(f"{salt}:{clean.casefold()}".encode("utf-8")).hexdigest()[:12]


def _content_hash(norm_text: str) -> str:
    return hashlib.sha256(norm_text.encode("utf-8")).hexdigest()[:16]


def _platform_bias_weight(source: str) -> float:
    return PLATFORM_BIAS_WEIGHTS.get((source or "").strip().casefold(), _DEFAULT_PLATFORM_BIAS_WEIGHT)


def _source_reliability(source: str) -> float:
    return SOURCE_RELIABILITY.get((source or "").strip().casefold(), 0.65)


def _parse_rating(value: Any) -> float | None:
    if value is None:
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    if 0.0 <= parsed <= 5.0:
        return parsed
    return None


def _unit_to_days(unit: str) -> int:
    folded = normalize_text(unit)
    if folded.startswith(("dia", "day")):
        return 1
    if folded.startswith(("semana", "week")):
        return 7
    if folded.startswith(("mes", "month")):
        return 30
    if folded.startswith(("ano", "year")):
        return 365
    return 30


def _parse_report_datetime(
    published_at: str | None,
    relative_publish_time: str | None = None,
    *,
    reference_now: datetime | None = None,
) -> datetime | None:
    """Parse ISO-8601, BR DD/MM/YYYY, or PT-BR/EN relative date strings."""
    now = reference_now or utc_now()
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    for candidate in (published_at, relative_publish_time):
        raw = (candidate or "").strip()
        if not raw:
            continue

        m_iso = _RE_ISO_DATE.search(raw)
        if m_iso:
            try:
                y, mo, d = int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))
                hh = int(m_iso.group(4) or 0)
                mm = int(m_iso.group(5) or 0)
                ss = int(m_iso.group(6) or 0)
                return datetime(y, mo, d, hh, mm, ss, tzinfo=timezone.utc)
            except ValueError:
                pass

        m_br = _RE_BR_DATE.search(raw)
        if m_br:
            try:
                d, mo, y = int(m_br.group(1)), int(m_br.group(2)), int(m_br.group(3))
                return datetime(y, mo, d, tzinfo=timezone.utc)
            except ValueError:
                pass

        m_pt = _RE_RELATIVE_PT.search(raw)
        if m_pt:
            count = int(m_pt.group(1)) if m_pt.group(1) else 1
            return now - timedelta(days=count * _unit_to_days(m_pt.group(2)))

        m_en = _RE_RELATIVE_EN.search(raw)
        if m_en:
            raw_count = m_en.group(1).casefold()
            count = 1 if raw_count in ("a", "an") else int(raw_count)
            return now - timedelta(days=count * _unit_to_days(m_en.group(2)))

    return None


def _is_negative(norm_text: str, rating: float | None, explicit_flag: bool | None) -> bool:
    if rating is not None and rating <= 3.0:
        return True
    if explicit_flag is True:
        return True
    if rating is not None and rating >= 4.0 and explicit_flag is None:
        return False
    return bool(
        re.search(
            r"\b(demor\w*|nao responde|ninguem responde|pessim\w*|horrivel|ruim|atras\w*|"
            r"nao consigo|erro|trav\w*|problema|reclamacao|sem retorno|falta de retorno|"
            r"cancelar|cancelamento|remarcar|nao atende|descaso|mal educad\w*|caro demais|suj\w*|"
            r"nao entrega|nao entregou|nao entregaram|nao recebi|nao chegou|retem|dinheiro retido|"
            r"devolver|devolucao|reembolso|estorno|cobranca indevida|extravio|extraviad\w*|"
            r"recusaram|negaram|nao corresponde|mente)\b",
            norm_text,
        )
    )


def _has_phrase(norm_text: str, phrase: str) -> bool:
    clean = normalize_text(phrase)
    if not clean:
        return False
    return bool(re.search(rf"(?<!\w){re.escape(clean)}(?!\w)", norm_text))


def _match_pain_entries(
    norm_text: str,
    *,
    business_segment: str | None = None,
) -> list[_PainTaxonomyEntry]:
    seg = (business_segment or "").strip().casefold()
    matched: list[_PainTaxonomyEntry] = []
    for entry in PAIN_TAXONOMY:
        has_override = any(_has_phrase(norm_text, ph) for ph in entry.override_phrases)
        excluded = (not has_override) and any(_has_phrase(norm_text, ex) for ex in entry.exclude_terms)
        if excluded:
            continue

        hit = has_override or any(_has_phrase(norm_text, ph) for ph in entry.strong_phrases)
        if not hit and entry.context_groups:
            for domain_terms, signal_terms in entry.context_groups:
                extra_domain = entry.segment_boost_terms.get(seg, ()) if seg else ()
                dom_hit = any(_has_phrase(norm_text, t) for t in domain_terms) or any(
                    _has_phrase(norm_text, t) for t in extra_domain
                )
                sig_hit = any(_has_phrase(norm_text, t) for t in signal_terms)
                if dom_hit and sig_hit:
                    hit = True
                    break
        if not hit and entry.keywords:
            hit = any(_has_phrase(norm_text, kw) for kw in entry.keywords)
        if hit:
            matched.append(entry)
    return matched


def classify_pain_text(text: str, *, business_segment: str | None = None) -> list[str]:
    """Deterministically classify raw text into pain keys (returns [] when context is insufficient)."""
    norm = normalize_text(sanitize_untrusted_text(" ".join((text or "").split()), max_length=600))
    if not norm:
        return []
    return [entry.pain_key for entry in _match_pain_entries(norm, business_segment=business_segment)]


def _cluster_sort_key(cluster: PainCluster) -> tuple[int, float]:
    rank_score = (
        cluster.confidence_score * 0.5
        + cluster.frequency_score * 0.3
        + cluster.severity_score * 0.2
    )
    return (1 if cluster.solvable_by_portfolio else 0, round(rank_score, 3))


class EvidenceValidator:
    """Deterministic guardrails enforcing evidence grounding, bias caps, and score bounds."""

    def validate(self, report: PainIntelligenceReport) -> PainIntelligenceReport:
        warnings: list[str] = list(report.validation_warnings)
        valid_report_ids = {r.id for r in report.reports}
        reports_by_id = {r.id: r for r in report.reports}

        validated_clusters: list[PainCluster] = []
        for cluster in report.clusters:
            # 1. Strip dangling evidence references; drop empty clusters
            clean_ids = [eid for eid in cluster.evidence_ids if eid in valid_report_ids]
            if len(clean_ids) != len(cluster.evidence_ids):
                warnings.append(
                    f"cluster:{cluster.pain_key}: removed {len(cluster.evidence_ids) - len(clean_ids)} dangling evidence IDs"
                )
            if not clean_ids:
                warnings.append(f"cluster:{cluster.pain_key}: dropped due to zero valid evidence IDs")
                continue

            linked_reports = [reports_by_id[eid] for eid in clean_ids]
            report_count = len(clean_ids)
            negative_count = sum(1 for r in linked_reports if r.is_negative)
            sources_map: dict[str, int] = {}
            for r in linked_reports:
                sources_map[r.source] = sources_map.get(r.source, 0) + 1

            conf = _clamp_score(cluster.confidence_score)

            # 2. Cap confidence for single-report clusters
            if report_count == 1 and conf > 40.0:
                conf = 40.0
                warnings.append(
                    f"cluster:{cluster.pain_key}: confidence capped at 40.0 (single report)"
                )

            # 3. Cap confidence for single-source negative-bias platforms without external corroboration
            if len(sources_map) == 1:
                only_source = next(iter(sources_map))
                if _platform_bias_weight(only_source) < 0.75 and conf > 55.0:
                    conf = 55.0
                    warnings.append(
                        f"cluster:{cluster.pain_key}: confidence capped at 55.0 (uncorroborated biased platform '{only_source}')"
                    )

            # 4. Discount confidence for already-resolved historical issues
            if cluster.resolution_status == "resolved":
                discounted = _clamp_score(conf * 0.80)
                if discounted != conf:
                    conf = discounted
                    warnings.append(
                        f"cluster:{cluster.pain_key}: confidence discounted by 0.80x (resolved issue)"
                    )

            # 5. Enforce out-of-portfolio flag when tech feasibility is below threshold
            tech = _clamp_score(cluster.tech_feasibility_score)
            solvable = cluster.solvable_by_portfolio
            out_reason = cluster.out_of_portfolio_reason
            if tech < _MIN_TECH_FEASIBILITY_FOR_PORTFOLIO and solvable:
                solvable = False
                entry = _TAXONOMY_BY_KEY.get(cluster.pain_key)
                out_reason = out_reason or (
                    entry.out_of_portfolio_reason
                    if entry and entry.out_of_portfolio_reason
                    else "Baixa viabilidade tecnológica para resolução por software"
                )
                warnings.append(
                    f"cluster:{cluster.pain_key}: marked out-of-portfolio (tech_feasibility={tech})"
                )

            validated_clusters.append(
                cluster.model_copy(
                    update={
                        "evidence_ids": clean_ids,
                        "report_count": report_count,
                        "negative_count": negative_count,
                        "sources": sources_map,
                        "frequency_score": _clamp_score(cluster.frequency_score),
                        "recency_score": _clamp_score(cluster.recency_score),
                        "severity_score": _clamp_score(cluster.severity_score),
                        "temporal_recurrence_score": _clamp_score(cluster.temporal_recurrence_score),
                        "corroboration_score": _clamp_score(cluster.corroboration_score),
                        "tech_feasibility_score": tech,
                        "confidence_score": conf,
                        "solvable_by_portfolio": solvable,
                        "out_of_portfolio_reason": out_reason,
                    }
                )
            )

        validated_clusters.sort(key=_cluster_sort_key, reverse=True)

        total = len(report.reports)
        duplicates = sum(1 for r in report.reports if r.is_duplicate)
        unique_reports = [r for r in report.reports if not r.is_duplicate]
        unique_count = len(unique_reports)
        negative_count = sum(1 for r in unique_reports if r.is_negative)
        sources_breakdown: dict[str, int] = {}
        for r in unique_reports:
            sources_breakdown[r.source] = sources_breakdown.get(r.source, 0) + 1

        portfolio_count = sum(1 for c in validated_clusters if c.solvable_by_portfolio)
        out_count = len(validated_clusters) - portfolio_count

        return report.model_copy(
            update={
                "total_reports_analyzed": total,
                "unique_reports_count": unique_count,
                "duplicates_removed": duplicates,
                "negative_reports_count": negative_count,
                "pains_identified_count": len(validated_clusters),
                "portfolio_pains_count": portfolio_count,
                "out_of_portfolio_pains_count": out_count,
                "sources_breakdown": sources_breakdown,
                "clusters": validated_clusters,
                "validation_warnings": warnings,
                "validated": True,
            }
        )


class PainIntelligenceEngine:
    """Deterministic multi-source Pain Intelligence analyzer (0 LLM tokens)."""

    def __init__(self, *, validator: EvidenceValidator | None = None) -> None:
        self.validator = validator or EvidenceValidator()

    def analyze(
        self,
        company_id: str,
        raw_reports: list[CollectedReport | dict[str, Any]],
        *,
        session_id: str | None = None,
        portfolio_pain_keys: set[str] | frozenset[str] | None = None,
        business_segment: str | None = None,
        reference_now: datetime | None = None,
    ) -> PainIntelligenceReport:
        now = reference_now or utc_now()
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)

        # Ephemeral per-call salt for in-memory dedup/corroboration; never persisted or emitted as PII.
        call_salt = secrets.token_hex(8)
        staged: list[dict[str, Any]] = []
        for item in raw_reports or []:
            if isinstance(item, CollectedReport):
                source = (item.source or "unknown").strip().casefold()
                source_url = item.source_url
                raw_author = item.author_hash
                rating = _parse_rating(item.rating)
                published_at = item.published_at
                relative_time = None
                raw_text = item.text
                explicit_neg = item.is_negative
                resolved = item.resolved_by_company
            elif isinstance(item, dict):
                source = str(item.get("source") or "google_places").strip().casefold()
                source_url = item.get("source_url")
                raw_author = item.get("author_hash") or item.get("author_name")
                rating = _parse_rating(item.get("rating"))
                published_at = item.get("published_at") or item.get("publish_time")
                relative_time = item.get("relative_publish_time")
                raw_text = str(item.get("text") or item.get("raw_text_excerpt") or "")
                explicit_neg = item.get("is_negative") if isinstance(item.get("is_negative"), bool) else None
                resolved = (
                    item.get("resolved_by_company")
                    if isinstance(item.get("resolved_by_company"), bool)
                    else None
                )
            else:
                continue

            clean_text = sanitize_untrusted_text(" ".join(raw_text.split()), max_length=600)
            if len(clean_text) < _MIN_REPORT_CHARS:
                continue
            norm = normalize_text(clean_text)
            if not norm:
                continue

            parsed_dt = _parse_report_datetime(
                str(published_at) if published_at else None,
                str(relative_time) if relative_time else None,
                reference_now=now,
            )
            effective_published = (
                parsed_dt.date().isoformat()
                if parsed_dt is not None and not published_at
                else (str(published_at).strip() if published_at else None)
            )
            staged.append(
                {
                    "source": source,
                    "source_url": str(source_url).strip() if source_url else None,
                    "author_key": _ephemeral_author_key(str(raw_author) if raw_author else None, call_salt),
                    "rating": rating,
                    "published_at": effective_published,
                    "parsed_dt": parsed_dt,
                    "raw_text_excerpt": clean_text,
                    "norm_text": norm,
                    "content_hash": _content_hash(norm),
                    "is_negative": _is_negative(norm, rating, explicit_neg),
                    "platform_bias_weight": _platform_bias_weight(source),
                    "reliability": _source_reliability(source),
                    "resolved_by_company": resolved,
                }
            )

        # Deterministic ordering: highest source reliability first so canonical copy is most reliable
        staged.sort(key=lambda r: (-r["reliability"], r["content_hash"]))

        normalized_reports: list[NormalizedPainReport] = []
        norm_by_id: dict[str, str] = {}
        dt_by_id: dict[str, datetime | None] = {}
        author_key_by_id: dict[str, str | None] = {}
        canonicals_by_hash: dict[str, list[NormalizedPainReport]] = {}
        canonicals: list[NormalizedPainReport] = []

        for entry in staged:
            c_hash = entry["content_hash"]
            norm = entry["norm_text"]
            entry_dt = entry["parsed_dt"]
            entry_author = entry["author_key"]
            matched_canonical: NormalizedPainReport | None = None

            # 1. Exact content_hash match (do not merge distinct known authors with distant dates or very short texts)
            for cand in canonicals_by_hash.get(c_hash, ()):
                cand_author = author_key_by_id[cand.id]
                cand_dt = dt_by_id[cand.id]
                distinct_authors = bool(entry_author and cand_author and entry_author != cand_author)
                if distinct_authors:
                    if len(norm) < _EXACT_DUP_SHORT_LEN:
                        continue
                    if entry_dt is not None and cand_dt is not None and abs((entry_dt - cand_dt).days) > _EXACT_DUP_DISTINCT_AUTHOR_MAX_DAYS:
                        continue
                matched_canonical = cand
                break

            # 2. Conservative near-duplicate match (strict guards to protect independent customer complaints)
            if matched_canonical is None and len(norm) >= _NEAR_DUP_MIN_LEN:
                for cand in canonicals:
                    cand_author = author_key_by_id[cand.id]
                    if entry_author and cand_author and entry_author != cand_author:
                        continue
                    cand_dt = dt_by_id[cand.id]
                    if entry_dt is not None and cand_dt is not None and abs((entry_dt - cand_dt).days) > _NEAR_DUP_MAX_DAYS:
                        continue
                    cand_norm = norm_by_id[cand.id]
                    if len(cand_norm) < _NEAR_DUP_MIN_LEN:
                        continue
                    len_ratio = min(len(norm), len(cand_norm)) / max(len(norm), len(cand_norm))
                    if len_ratio < _NEAR_DUP_LEN_RATIO:
                        continue
                    if fuzzy_token_sort_ratio(norm, cand_norm) >= _NEAR_DUP_SORT_THRESHOLD:
                        matched_canonical = cand
                        break

            report_id = make_id("spr")
            if matched_canonical is not None:
                model = NormalizedPainReport(
                    id=report_id,
                    company_id=company_id,
                    session_id=session_id,
                    source=entry["source"],
                    source_url=entry["source_url"],
                    author_hash=None,  # PII minimization: never persist or expose linkable author IDs
                    rating=entry["rating"],
                    published_at=entry["published_at"],
                    raw_text_excerpt=entry["raw_text_excerpt"],
                    content_hash=c_hash,
                    is_negative=entry["is_negative"],
                    dedup_group_id=matched_canonical.dedup_group_id,
                    platform_bias_weight=entry["platform_bias_weight"],
                    resolved_by_company=entry["resolved_by_company"],
                    is_duplicate=True,
                    duplicate_of_id=matched_canonical.id,
                )
            else:
                model = NormalizedPainReport(
                    id=report_id,
                    company_id=company_id,
                    session_id=session_id,
                    source=entry["source"],
                    source_url=entry["source_url"],
                    author_hash=None,  # PII minimization: never persist or expose linkable author IDs
                    rating=entry["rating"],
                    published_at=entry["published_at"],
                    raw_text_excerpt=entry["raw_text_excerpt"],
                    content_hash=c_hash,
                    is_negative=entry["is_negative"],
                    dedup_group_id=make_id("sdg"),
                    platform_bias_weight=entry["platform_bias_weight"],
                    resolved_by_company=entry["resolved_by_company"],
                    is_duplicate=False,
                    duplicate_of_id=None,
                )
                canonicals_by_hash.setdefault(c_hash, []).append(model)
                canonicals.append(model)

            normalized_reports.append(model)
            norm_by_id[model.id] = norm
            dt_by_id[model.id] = entry_dt
            author_key_by_id[model.id] = entry_author

        # Group unique negative reports by taxonomy pain_key; preserve unclassified reports as unknown
        grouped: dict[str, list[NormalizedPainReport]] = {}
        unclassified_ids: list[str] = []
        for rep in canonicals:
            if not rep.is_negative:
                continue
            matches = _match_pain_entries(norm_by_id[rep.id], business_segment=business_segment)
            if not matches:
                unclassified_ids.append(rep.id)
                continue
            for tax in matches:
                grouped.setdefault(tax.pain_key, []).append(rep)

        clusters: list[PainCluster] = []
        for pain_key, reps in grouped.items():
            tax = _TAXONOMY_BY_KEY[pain_key]
            # 1. Frequency (bias-weighted)
            effective_count = sum(r.platform_bias_weight for r in reps)
            frequency_score = _clamp_score(effective_count * 22.0)

            # 2. Recency
            parsed_dates = [dt_by_id[r.id] for r in reps if dt_by_id[r.id] is not None]
            if parsed_dates:
                most_recent = max(parsed_dates)
                age_days = max(0, (now - most_recent).days)
                if age_days <= 30:
                    recency_score = 95.0
                elif age_days <= 90:
                    recency_score = 80.0
                elif age_days <= 180:
                    recency_score = 65.0
                elif age_days <= 365:
                    recency_score = 45.0
                else:
                    recency_score = 25.0
            else:
                recency_score = 50.0  # neutral when unparseable/absent

            # 3. Severity
            sev_values: list[float] = []
            for r in reps:
                if r.rating is not None:
                    if r.rating <= 1.5:
                        base_sev = 95.0
                    elif r.rating <= 2.5:
                        base_sev = 80.0
                    elif r.rating <= 3.5:
                        base_sev = 60.0
                    else:
                        base_sev = 45.0
                else:
                    base_sev = 65.0
                if _RE_SEVERITY_BOOST.search(r.raw_text_excerpt):
                    base_sev = min(100.0, base_sev + 15.0)
                sev_values.append(base_sev)
            severity_score = _clamp_score(sum(sev_values) / len(sev_values))

            # 4. Temporal recurrence
            month_buckets = {(dt.year, dt.month) for dt in parsed_dates}
            if len(month_buckets) >= 3:
                temporal_recurrence_score = 90.0
            elif len(month_buckets) == 2:
                temporal_recurrence_score = 65.0
            elif len(month_buckets) == 1 and len(reps) >= 2:
                temporal_recurrence_score = 40.0
            elif not month_buckets and len(reps) >= 3:
                temporal_recurrence_score = 35.0
            else:
                temporal_recurrence_score = 25.0

            # 5. Corroboration (uses ephemeral in-memory author keys)
            distinct_sources = {r.source for r in reps}
            distinct_authors = {author_key_by_id[r.id] for r in reps if author_key_by_id[r.id]}
            if len(distinct_sources) >= 3:
                corroboration_score = 95.0
            elif len(distinct_sources) == 2:
                corroboration_score = 75.0
            elif len(reps) >= 3 or len(distinct_authors) >= 3:
                corroboration_score = 55.0
            elif len(reps) == 2:
                corroboration_score = 40.0
            else:
                corroboration_score = 20.0

            # 6. Resolution status
            flags = [r.resolved_by_company for r in reps if r.resolved_by_company is not None]
            if not flags:
                resolution_status: ResolutionStatus = "unknown"
            elif all(not f for f in flags):
                resolution_status = "unresolved"
            elif all(flags):
                resolution_status = "resolved"
            else:
                resolution_status = "partially_resolved"

            # 7. Tech feasibility
            tech_feasibility = tax.tech_feasibility_score

            # 8. Confidence
            avg_reliability = sum(_source_reliability(r.source) for r in reps) / len(reps)
            avg_bias = sum(r.platform_bias_weight for r in reps) / len(reps)
            confidence_score = _clamp_score(
                corroboration_score * 0.35
                + frequency_score * 0.25
                + recency_score * 0.15
                + (avg_reliability * 100.0) * 0.15
                + (avg_bias * 100.0) * 0.10
            )

            if portfolio_pain_keys is not None:
                solvable = (pain_key in portfolio_pain_keys) and (
                    tech_feasibility >= _MIN_TECH_FEASIBILITY_FOR_PORTFOLIO
                )
                out_reason = None if solvable else (
                    tax.out_of_portfolio_reason or "Dor fora do portfólio de serviços configurado"
                )
            else:
                solvable = tax.default_solvable_by_portfolio
                out_reason = None if solvable else tax.out_of_portfolio_reason

            sources_map: dict[str, int] = {}
            for r in reps:
                sources_map[r.source] = sources_map.get(r.source, 0) + 1

            clusters.append(
                PainCluster(
                    company_id=company_id,
                    session_id=session_id,
                    pain_key=pain_key,
                    title=tax.title,
                    category=tax.category,
                    report_count=len(reps),
                    negative_count=len(reps),
                    frequency_score=frequency_score,
                    recency_score=recency_score,
                    severity_score=severity_score,
                    temporal_recurrence_score=temporal_recurrence_score,
                    corroboration_score=corroboration_score,
                    resolution_status=resolution_status,
                    tech_feasibility_score=tech_feasibility,
                    confidence_score=confidence_score,
                    solvable_by_portfolio=solvable,
                    out_of_portfolio_reason=out_reason,
                    sources=sources_map,
                    evidence_ids=[r.id for r in reps],
                    sample_excerpts=[r.raw_text_excerpt for r in reps[:3]],
                )
            )

        raw_report = PainIntelligenceReport(
            company_id=company_id,
            session_id=session_id,
            reports=normalized_reports,
            clusters=clusters,
            unclassified_reports_count=len(unclassified_ids),
            unclassified_evidence_ids=unclassified_ids,
        )
        return self.validator.validate(raw_report)
