"""Deterministic service matching and lead qualification from verified F07/F08 records."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import unicodedata
from datetime import datetime
from typing import Any

from pydantic import Field, model_validator

from backend.config.config_manager import ConfigManager
from backend.contracts.common import BaseContract, make_id, utc_now
from backend.security.input_validation import EXTERNAL_DATA_RULE

from .models import Campaign, Company, Contact, LeadQualification, Service
from .problem_detection import ProblemDetectionEngine
from .repository import SpectorRepository


RULESET_VERSION = "f09-v1"

PROBLEM_CATEGORY_PHRASES: dict[str, tuple[str, ...]] = {
    "phone_only_scheduling": (
        "phone_only_scheduling",
        "agendamento por telefone",
        "agendamentos por telefone",
        "agendamento telefonico",
        "atendimento telefonico",
        "automacao de agendamento",
        "agendamento",
        "agendamentos",
    ),
    "manual_order_entry": (
        "manual_order_entry",
        "cadastro manual de pedidos",
        "cadastro de pedidos",
        "pedidos manuais",
        "automacao de pedidos",
        "digitacao de pedidos",
        "gestao de pedidos",
        "pedidos registrados manualmente",
    ),
}

_STOPWORDS = frozenset({
    "a", "ao", "aos", "as", "com", "como", "da", "das", "de", "do", "dos", "e",
    "em", "entre", "na", "nas", "no", "nos", "o", "os", "ou", "para", "pela",
    "pelas", "pelo", "pelos", "por", "que", "se", "sem", "sob", "sobre", "um",
    "uma", "umas", "uns", "and", "for", "from", "in", "of", "on", "or", "the",
    "to", "with", "empresa", "empresas", "servico", "servicos", "sistema",
    "sistemas", "tecnologia", "solucao", "solucoes", "processo", "processos",
    "cliente", "clientes", "negocio", "negocios", "atendimento", "area",
})

_EXCLUSION_MARKERS = ("nao atende", "incompativel com", "exceto", "proibido para")
_EXCLUSION_FILLER = frozenset({"nao", "atende", "incompativel", "exceto", "proibido"})


class QualificationWeights(BaseContract):
    """Configurable deterministic weights for overall lead score calculation."""

    fit: float = Field(default=0.40, ge=0.0, le=1.0)
    need: float = Field(default=0.40, ge=0.0, le=1.0)
    timing: float = Field(default=0.20, ge=0.0, le=1.0)
    evidence: float = Field(default=0.0, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _validate_sum(self) -> "QualificationWeights":
        total = self.fit + self.need + self.timing + self.evidence
        if abs(total - 1.0) > 1e-6:
            raise ValueError("Qualification weights must sum to 1.0")
        return self


class PriorityThresholds(BaseContract):
    """Configurable score thresholds and minimum evidence bar."""

    high_min: float = Field(default=75.0, ge=0.0, le=100.0)
    medium_min: float = Field(default=55.0, ge=0.0, le=100.0)
    low_min: float = Field(default=35.0, ge=0.0, le=100.0)
    min_evidence_score: float = Field(default=40.0, ge=0.0, le=100.0)

    @model_validator(mode="after")
    def _validate_order(self) -> "PriorityThresholds":
        if not (self.low_min <= self.medium_min <= self.high_min):
            raise ValueError("Priority thresholds must satisfy low_min <= medium_min <= high_min")
        return self


def _normalize(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().casefold()
    return " ".join(ascii_text.split())


def _stem(token: str) -> str:
    return token[:5] if len(token) >= 6 else token


def _meaningful_tokens(text: str) -> set[str]:
    norm = _normalize(text)
    words = re.findall(r"[a-z0-9]+", norm)
    return {_stem(word) for word in words if len(word) >= 3 and word not in _STOPWORDS}


def _dedup_preserve(items: list[str]) -> list[str]:
    return list(dict.fromkeys(item for item in items if item))


class QualificationEngine:
    """Matches verified problem hypotheses against active catalog services and qualifies leads deterministically."""

    def __init__(
        self,
        repository: SpectorRepository,
        problem_detection: ProblemDetectionEngine,
        *,
        config: ConfigManager | None = None,
        default_weights: QualificationWeights | None = None,
        default_thresholds: PriorityThresholds | None = None,
    ) -> None:
        self.repository = repository
        self.problem_detection = problem_detection
        self.config = config
        self.default_weights = default_weights or QualificationWeights()
        self.default_thresholds = default_thresholds or PriorityThresholds()

    def _require_enabled(self) -> None:
        if self.config is not None and not self.config.get().spector.enabled:
            raise RuntimeError("Spector is disabled")

    def _resolve_weights(
        self, campaign: Campaign, explicit: QualificationWeights | None
    ) -> QualificationWeights:
        if explicit is not None:
            return explicit
        configured = campaign.configuration.get("qualification_weights")
        if configured is not None:
            return QualificationWeights.model_validate(configured)
        return self.default_weights

    def _resolve_thresholds(
        self, campaign: Campaign, explicit: PriorityThresholds | None
    ) -> PriorityThresholds:
        if explicit is not None:
            return explicit
        configured = campaign.configuration.get("qualification_thresholds")
        if configured is not None:
            return PriorityThresholds.model_validate(configured)
        return self.default_thresholds

    def _load_research_claims(
        self, conn: sqlite3.Connection, campaign_id: str, company_id: str, at: datetime
    ) -> list[dict[str, Any]]:
        raw = conn.execute(
            """SELECT c.evidence_id, c.claim_type, c.claim_value, c.kind, c.source_url,
                      c.source_host, c.content_sha256, e.verification_status, e.expires_at
               FROM spector_research_claim c
               JOIN spector_evidence e ON e.id = c.evidence_id
               WHERE c.campaign_id = ? AND c.company_id = ?
               ORDER BY c.evidence_id""",
            (campaign_id, company_id),
        ).fetchall()
        rows = [dict(row) for row in raw]
        for row in rows:
            expiry = datetime.fromisoformat(row["expires_at"].replace("Z", "+00:00"))
            row["effective_status"] = "outdated" if expiry <= at else row["verification_status"]
        return rows

    def _load_candidate_services(
        self, conn: sqlite3.Connection, campaign: Campaign
    ) -> tuple[list[tuple[Service, int]], list[str]]:
        missing_notes: list[str] = []
        candidates: list[tuple[Service, int]] = []
        if campaign.service_ids:
            service_ids = sorted(dict.fromkeys(campaign.service_ids))
        else:
            rows = conn.execute(
                "SELECT id FROM spector_service WHERE status = 'active' ORDER BY id"
            ).fetchall()
            service_ids = [row["id"] for row in rows]
        for service_id in service_ids:
            service = self.repository._get_in_conn(conn, Service, service_id)
            if service is None:
                missing_notes.append(f"Serviço vinculado {service_id} não encontrado no catálogo")
                continue
            if service.status != "active":
                missing_notes.append(
                    f"Serviço '{service.name}' ({service.id}) está com status '{service.status}' e não pode ser recomendado"
                )
                continue
            version_row = conn.execute(
                "SELECT COALESCE(MAX(version), 1) AS ver FROM spector_service_version WHERE service_id = ?",
                (service.id,),
            ).fetchone()
            version = int(version_row["ver"]) if version_row else 1
            candidates.append((service, version))
        return candidates, missing_notes

    @staticmethod
    def _match_hypothesis_to_service(
        hypothesis: dict[str, Any], service: Service
    ) -> list[str]:
        if not service.problems_solved:
            return []
        category = (hypothesis.get("problem_category") or "").strip()
        title = hypothesis.get("title") or ""
        matched: list[str] = []
        phrases = PROBLEM_CATEGORY_PHRASES.get(category)
        if phrases:
            for item in service.problems_solved:
                norm_item = _normalize(item)
                if any(phrase in norm_item for phrase in phrases):
                    matched.append(item)
            return matched

        norm_cat = _normalize(category)
        hyp_tokens = _meaningful_tokens(f"{category} {title}")
        for item in service.problems_solved:
            norm_item = _normalize(item)
            if norm_cat and norm_cat in norm_item:
                matched.append(item)
                continue
            item_tokens = _meaningful_tokens(item)
            if len(hyp_tokens & item_tokens) >= 2:
                matched.append(item)
        return matched

    @staticmethod
    def _company_profile_context(
        company: Company, current_claims: list[dict[str, Any]]
    ) -> tuple[str, set[str], str, set[str]]:
        profile_parts = [company.industry or "", company.description or ""]
        for row in current_claims:
            if row["claim_type"] in ("company_activity", "segment", "business_type"):
                profile_parts.append(row["claim_value"])
        profile_text = " ".join(part.strip() for part in profile_parts if part and part.strip())
        profile_tokens = _meaningful_tokens(profile_text)

        region_parts = [company.city or "", company.state or "", company.country or ""]
        for row in current_claims:
            if row["claim_type"] in ("location", "region"):
                region_parts.append(row["claim_value"])
        region_text = " ".join(part.strip() for part in region_parts if part and part.strip())
        region_tokens = _meaningful_tokens(region_text)
        return profile_text, profile_tokens, region_text, region_tokens

    @staticmethod
    def _check_limitations(
        service: Service, company_all_tokens: set[str]
    ) -> list[str]:
        conflicts: list[str] = []
        for limitation in service.limitations:
            norm_lim = _normalize(limitation)
            marker_hit = next((marker for marker in _EXCLUSION_MARKERS if marker in norm_lim), None)
            if marker_hit is None:
                continue
            after_marker = norm_lim.split(marker_hit, 1)[1]
            lim_tokens = _meaningful_tokens(after_marker) - _EXCLUSION_FILLER
            if not lim_tokens:
                lim_tokens = _meaningful_tokens(norm_lim) - _EXCLUSION_FILLER
            if lim_tokens & company_all_tokens:
                conflicts.append(limitation)
        return conflicts

    @staticmethod
    def _check_requirements(
        service: Service,
        company: Company,
        current_claims: list[dict[str, Any]],
    ) -> tuple[list[str], list[str]]:
        confirmed: list[str] = []
        unconfirmed: list[str] = []
        req_claims = [
            _meaningful_tokens(row["claim_value"])
            for row in current_claims
            if row["claim_type"] in ("requirement_met", "infrastructure", "company_activity")
        ]
        for req in service.requirements:
            norm_req = _normalize(req)
            req_tokens = _meaningful_tokens(req)
            satisfied = False
            if ("site" in norm_req or "website" in norm_req) and company.website:
                satisfied = True
            elif ("telefone" in norm_req or "phone" in norm_req) and company.phone:
                satisfied = True
            elif "email" in norm_req and company.email:
                satisfied = True
            elif req_tokens and any(req_tokens <= claim_tokens or len(req_tokens & claim_tokens) >= 2 for claim_tokens in req_claims):
                satisfied = True
            if satisfied:
                confirmed.append(req)
            else:
                unconfirmed.append(req)
        return confirmed, unconfirmed

    def _evaluate_service_match(
        self,
        service: Service,
        service_version: int,
        valid_hypotheses: list[dict[str, Any]],
        company: Company,
        current_claims: list[dict[str, Any]],
    ) -> dict[str, Any]:
        matched_hyp_ids: list[str] = []
        matched_problems: list[str] = []
        max_hyp_conf = 0.0
        matched_titles: list[str] = []
        for entry in valid_hypotheses:
            hyp = entry["hypothesis"]
            hits = self._match_hypothesis_to_service(hyp, service)
            if hits:
                matched_hyp_ids.append(hyp["id"])
                matched_problems.extend(hits)
                matched_titles.append(hyp["title"])
                max_hyp_conf = max(max_hyp_conf, float(hyp["confidence"]))
        matched_problems = _dedup_preserve(matched_problems)

        _, profile_tokens, _, region_tokens = self._company_profile_context(company, current_claims)
        company_all_tokens = profile_tokens | region_tokens

        if not matched_hyp_ids:
            return {
                "service_id": service.id,
                "service_name": service.name,
                "service_version": service_version,
                "compatibility_status": "no_problem_match",
                "commercial_fit_score": 0.0,
                "matched_hypothesis_ids": [],
                "matched_problems": [],
                "benefits": [],
                "limitations": list(service.limitations),
                "unconfirmed_requirements": list(service.requirements),
                "missing_information": [],
                "rationale": (
                    f"Serviço '{service.name}' não corresponde às hipóteses de problema identificadas."
                ),
            }

        target_tokens = _meaningful_tokens(service.target_market or "")
        icp_tokens = _meaningful_tokens(service.ideal_customer_profile or "")
        audience_tokens = target_tokens | icp_tokens
        if target_tokens:
            if not profile_tokens:
                profile_fit = "insufficient_information"
            elif profile_tokens & audience_tokens:
                profile_fit = "compatible"
            else:
                profile_fit = "incompatible"
        else:
            profile_fit = "compatible"

        limitation_conflicts = self._check_limitations(service, company_all_tokens)
        confirmed_reqs, unconfirmed_reqs = self._check_requirements(service, company, current_claims)

        missing_info: list[str] = []
        if profile_fit == "insufficient_information":
            missing_info.append(
                f"Perfil/segmento da empresa insuficiente para validar adequação ao serviço '{service.name}'"
            )
        for req in unconfirmed_reqs:
            missing_info.append(f"Requisito do serviço '{service.name}' não confirmado: {req}")

        hyp_desc = "; ".join(f"hipótese '{title}' (a confirmar)" for title in matched_titles)

        if limitation_conflicts or profile_fit == "incompatible":
            reasons = []
            if limitation_conflicts:
                reasons.append(f"conflito com limitação cadastrada ({'; '.join(limitation_conflicts)})")
            if profile_fit == "incompatible":
                reasons.append(f"perfil da empresa incompatível com público-alvo '{service.target_market}'")
            return {
                "service_id": service.id,
                "service_name": service.name,
                "service_version": service_version,
                "compatibility_status": "incompatible",
                "commercial_fit_score": 0.0,
                "matched_hypothesis_ids": matched_hyp_ids,
                "matched_problems": matched_problems,
                "benefits": [],
                "limitations": list(service.limitations),
                "unconfirmed_requirements": unconfirmed_reqs,
                "missing_information": _dedup_preserve(missing_info),
                "rationale": (
                    f"Serviço '{service.name}' incompatível apesar da relação com {hyp_desc}: "
                    + "; ".join(reasons) + "."
                ),
            }

        if profile_fit == "insufficient_information":
            return {
                "service_id": service.id,
                "service_name": service.name,
                "service_version": service_version,
                "compatibility_status": "insufficient_information",
                "commercial_fit_score": 0.0,
                "matched_hypothesis_ids": matched_hyp_ids,
                "matched_problems": matched_problems,
                "benefits": [],
                "limitations": list(service.limitations),
                "unconfirmed_requirements": unconfirmed_reqs,
                "missing_information": _dedup_preserve(missing_info),
                "rationale": (
                    f"Serviço '{service.name}' relaciona-se à {hyp_desc}, mas requer confirmação do segmento da empresa."
                ),
            }

        total_reqs = len(service.requirements)
        req_bonus = 10.0 if total_reqs == 0 else 10.0 * (len(confirmed_reqs) / total_reqs)
        audience_bonus = 15.0 if target_tokens else 10.0
        commercial_fit_score = round(min(100.0, 50.0 + max_hyp_conf * 25.0 + audience_bonus + req_bonus), 2)
        return {
            "service_id": service.id,
            "service_name": service.name,
            "service_version": service_version,
            "compatibility_status": "compatible",
            "commercial_fit_score": commercial_fit_score,
            "matched_hypothesis_ids": matched_hyp_ids,
            "matched_problems": matched_problems,
            "benefits": list(service.benefits),
            "limitations": list(service.limitations),
            "unconfirmed_requirements": unconfirmed_reqs,
            "missing_information": _dedup_preserve(missing_info),
            "rationale": (
                f"Serviço '{service.name}' compatível com {hyp_desc}; "
                f"benefícios e limitações extraídos exclusivamente do catálogo (v{service_version})."
            ),
        }

    def _compute_scores(
        self,
        *,
        campaign: Campaign,
        company: Company,
        contacts: list[Contact],
        claims: list[dict[str, Any]],
        current_claims: list[dict[str, Any]],
        valid_hypotheses: list[dict[str, Any]],
        compatible_matches: list[dict[str, Any]],
        weights: QualificationWeights,
    ) -> tuple[dict[str, float], dict[str, Any], list[str], list[str], list[str]]:
        positives: list[str] = []
        risks: list[str] = []
        gaps: list[str] = []

        profile_text, profile_tokens, region_text, region_tokens = self._company_profile_context(
            company, current_claims
        )

        # 1. Fit score (0..100)
        campaign_target_text = " ".join(
            [campaign.target_market or "", *campaign.target_business_types]
        ).strip()
        campaign_target_tokens = _meaningful_tokens(campaign_target_text)
        if campaign_target_tokens:
            if not profile_tokens:
                segment_points = 0.0
                gaps.append("Segmento da empresa não identificado para verificar aderência à campanha")
            elif profile_tokens & campaign_target_tokens:
                segment_points = 50.0
                positives.append("Perfil da empresa compatível com segmento-alvo da campanha")
            else:
                segment_points = 0.0
                risks.append("Segmento observado diverge do público-alvo configurado na campanha")
        elif any(m["compatibility_status"] == "compatible" for m in compatible_matches):
            segment_points = 50.0
            positives.append("Perfil compatível com serviço aplicável do catálogo")
        else:
            segment_points = 35.0

        campaign_region_tokens = _meaningful_tokens(campaign.target_region or "")
        if campaign_region_tokens:
            if not region_tokens:
                region_points = 0.0
                gaps.append("Localização da empresa não confirmada para validar região-alvo")
            elif region_tokens & campaign_region_tokens:
                region_points = 25.0
                positives.append("Localização compatível com a região-alvo da campanha")
            else:
                region_points = 0.0
                risks.append("Localização observada fora da região-alvo da campanha")
        else:
            region_points = 20.0

        profile_points = 10.0 if profile_text else 0.0
        if not profile_text:
            gaps.append("Descrição/segmento da empresa ausente")
        has_public_channel = bool(company.website or company.phone or company.email or contacts)
        contact_points = 15.0 if has_public_channel else 0.0
        if has_public_channel:
            positives.append("Canal público observado para eventual abordagem (não implica consentimento)")
        else:
            gaps.append("Nenhum canal público de contato identificado")

        fit_score = round(min(100.0, segment_points + region_points + profile_points + contact_points), 2)

        # 2. Need score (0..100)
        if valid_hypotheses:
            max_conf = max(float(item["hypothesis"]["confidence"]) for item in valid_hypotheses)
            any_impact = any(bool(item["impact_evidence_ids"]) for item in valid_hypotheses)
            has_compatible = bool(compatible_matches)
            need_score = round(
                min(100.0, max_conf * 60.0 + (20.0 if any_impact else 0.0) + (20.0 if has_compatible else 0.0)),
                2,
            )
            positives.append(
                f"Necessidade sugerida por {len(valid_hypotheses)} hipótese(s) a confirmar"
            )
            if not any_impact:
                gaps.append("Impacto operacional não corroborado por fontes independentes")
        else:
            need_score = 0.0
            gaps.append("Nenhuma hipótese de problema atual e sustentada")

        # 3. Timing score (0..100)
        timing_claims = [
            row
            for row in current_claims
            if row["claim_type"] in ("timing_signal", "growth_signal", "hiring_signal", "expansion_signal")
        ]
        timing_domains = {row["source_host"] for row in timing_claims}
        timing_hashes = {row["content_sha256"] for row in timing_claims}
        timing_points = 0.0
        if len(timing_domains) >= 2 and len(timing_hashes) >= 2:
            timing_points = 70.0
            positives.append("Sinais públicos de momento/crescimento em fontes independentes")
        elif len(timing_domains) == 1:
            timing_points = 40.0
            positives.append("Sinal preliminar de momento/crescimento observado em fonte pública")
        impact_bonus = 30.0 if any(bool(item["impact_evidence_ids"]) for item in valid_hypotheses) else 0.0
        timing_score = round(min(100.0, timing_points + impact_bonus), 2)
        if timing_score == 0.0:
            gaps.append("Momento comercial e urgência não confirmados por evidências públicas")

        # 4. Evidence score (0..100)
        ev_claims = [row for row in claims if row["kind"] in ("fact", "signal")]
        ev_current = [row for row in ev_claims if row["effective_status"] in ("observed", "verified")]
        distinct_domains = {row["source_host"] for row in ev_current}
        distinct_hashes = {row["content_sha256"] for row in ev_current}
        has_verified = any(row["effective_status"] == "verified" for row in ev_current)
        has_conflict = any(row["effective_status"] == "conflicting" for row in ev_claims)
        has_outdated = any(row["effective_status"] == "outdated" for row in ev_claims)

        ev_raw = (
            min(len(distinct_domains), 3) * 20.0
            + (15.0 if len(distinct_hashes) >= 2 else 0.0)
            + (15.0 if has_verified else (5.0 if len(ev_current) >= 2 else 0.0))
            + (10.0 if valid_hypotheses else 0.0)
        )
        if has_conflict:
            ev_raw -= 25.0
            risks.append("Há evidências conflitantes pendentes de resolução")
        if has_outdated and not ev_current:
            ev_raw -= 15.0
            risks.append("Evidências anteriores expiradas sem revalidação atual")
        evidence_score = round(max(0.0, min(100.0, ev_raw)), 2)

        overall_score = round(
            weights.fit * fit_score
            + weights.need * need_score
            + weights.timing * timing_score
            + weights.evidence * evidence_score,
            2,
        )

        scores = {
            "fit_score": fit_score,
            "need_score": need_score,
            "timing_score": timing_score,
            "evidence_score": evidence_score,
            "overall_score": overall_score,
        }
        breakdown = {
            "method": "deterministic_f09_v1",
            "model_score_used": False,
            "weights": weights.model_dump(mode="json"),
            "components": {
                "fit": {
                    "segment_points": segment_points,
                    "region_points": region_points,
                    "profile_points": profile_points,
                    "contact_points": contact_points,
                },
                "need": {
                    "valid_hypotheses_count": len(valid_hypotheses),
                    "compatible_services_count": len(compatible_matches),
                },
                "timing": {
                    "timing_domains": sorted(timing_domains),
                    "corroborated_impact_bonus": impact_bonus,
                },
                "evidence": {
                    "current_domains": sorted(distinct_domains),
                    "distinct_hashes": len(distinct_hashes),
                    "has_verified": has_verified,
                    "has_conflict": has_conflict,
                    "has_outdated": has_outdated,
                },
            },
        }
        return scores, breakdown, _dedup_preserve(positives), _dedup_preserve(risks), _dedup_preserve(gaps)

    def evaluate(
        self,
        campaign_id: str,
        company_id: str,
        *,
        weights: QualificationWeights | None = None,
        thresholds: PriorityThresholds | None = None,
        as_of: datetime | None = None,
    ) -> dict[str, Any]:
        """Deterministically match active catalog services and qualify a company for a campaign."""
        self._require_enabled()
        at = as_of or utc_now()
        if at.tzinfo is None:
            raise ValueError("Timezone-aware evaluation time required")

        with self.repository.db.transaction() as conn:
            linked = conn.execute(
                "SELECT 1 FROM spector_campaign_company WHERE campaign_id = ? AND company_id = ?",
                (campaign_id, company_id),
            ).fetchone()
            if not linked:
                raise ValueError("Company must be linked to campaign")

            campaign = self.repository._get_in_conn(conn, Campaign, campaign_id)
            company = self.repository._get_in_conn(conn, Company, company_id)
            if campaign is None or company is None:
                raise ValueError("Campaign or company not found")

            resolved_weights = self._resolve_weights(campaign, weights)
            resolved_thresholds = self._resolve_thresholds(campaign, thresholds)

            contact_rows = conn.execute(
                "SELECT id FROM spector_contact WHERE company_id = ? ORDER BY id",
                (company_id,),
            ).fetchall()
            contacts = [
                c for r in contact_rows
                if (c := self.repository._get_in_conn(conn, Contact, r["id"])) is not None
            ]

            claims = self._load_research_claims(conn, campaign_id, company_id, at)
            current_claims = [
                row
                for row in claims
                if row["kind"] in ("fact", "signal") and row["effective_status"] in ("observed", "verified")
            ]

            prob_row = conn.execute(
                """SELECT id FROM spector_problem_assessment
                   WHERE campaign_id = ? AND company_id = ?
                   ORDER BY created_at DESC, rowid DESC LIMIT 1""",
                (campaign_id, company_id),
            ).fetchone()
            prob_assessment_id = prob_row["id"] if prob_row else None

            prob_explanation: dict[str, Any] | None = None
            if prob_assessment_id:
                prob_explanation = self.problem_detection.explain(prob_assessment_id, as_of=at)

            candidates, service_notes = self._load_candidate_services(conn, campaign)

            considered_services_sig = [
                {"service_id": svc.id, "version": ver, "status": svc.status}
                for svc, ver in candidates
            ]
            hypotheses_sig = (
                [
                    {
                        "hypothesis_id": item["hypothesis"]["id"],
                        "current_validity": item["current_validity"],
                        "confidence": item["hypothesis"]["confidence"],
                        "impact_count": len(item["impact_evidence_ids"]),
                    }
                    for item in prob_explanation["hypotheses"]
                ]
                if prob_explanation
                else []
            )
            claims_sig = [
                (
                    row["evidence_id"],
                    row["effective_status"],
                    row["claim_type"],
                    row["kind"],
                    row["content_sha256"],
                )
                for row in claims
            ]
            fingerprint_payload = {
                "ruleset": RULESET_VERSION,
                "weights": resolved_weights.model_dump(mode="json"),
                "thresholds": resolved_thresholds.model_dump(mode="json"),
                "campaign_targeting": {
                    "target_market": campaign.target_market,
                    "target_region": campaign.target_region,
                    "target_business_types": campaign.target_business_types,
                    "service_ids": sorted(dict.fromkeys(campaign.service_ids)),
                },
                "company_profile": {
                    "industry": company.industry,
                    "description": company.description,
                    "city": company.city,
                    "state": company.state,
                    "country": company.country,
                    "website": company.website,
                    "phone": company.phone,
                    "email": company.email,
                    "contact_count": len(contacts),
                },
                "services": considered_services_sig,
                "problem_assessment": {
                    "id": prob_assessment_id,
                    "status": prob_explanation["status"] if prob_explanation else None,
                    "hypotheses": hypotheses_sig,
                },
                "claims": claims_sig,
            }
            fingerprint = hashlib.sha256(
                json.dumps(fingerprint_payload, ensure_ascii=False, sort_keys=True).encode()
            ).hexdigest()

            previous = conn.execute(
                """SELECT id FROM spector_qualification_assessment
                   WHERE campaign_id = ? AND company_id = ? AND input_fingerprint = ?""",
                (campaign_id, company_id, fingerprint),
            ).fetchone()
            if previous:
                assessment_id = previous["id"]
            else:
                all_hypotheses = prob_explanation["hypotheses"] if prob_explanation else []
                valid_hypotheses = [
                    item for item in all_hypotheses if item["current_validity"] == "current_snapshot"
                ]

                matches = [
                    self._evaluate_service_match(svc, ver, valid_hypotheses, company, current_claims)
                    for svc, ver in candidates
                ]
                compatible_matches = [m for m in matches if m["compatibility_status"] == "compatible"]

                scores, breakdown, positives, risks, score_gaps = self._compute_scores(
                    campaign=campaign,
                    company=company,
                    contacts=contacts,
                    claims=claims,
                    current_claims=current_claims,
                    valid_hypotheses=valid_hypotheses,
                    compatible_matches=compatible_matches,
                    weights=resolved_weights,
                )

                all_missing: list[str] = list(service_notes)
                if prob_explanation:
                    all_missing.extend(prob_explanation["missing_information"])
                else:
                    all_missing.append("Avaliação de detecção de problemas (F08) ainda não executada")
                all_missing.extend(score_gaps)
                for match in matches:
                    if match["compatibility_status"] in ("compatible", "insufficient_information"):
                        all_missing.extend(match["missing_information"])
                if not candidates:
                    all_missing.append("Nenhum serviço ativo disponível no catálogo para esta campanha")

                # Deterministic matching_status, priority, and qualification_status
                if (
                    prob_explanation is None
                    or prob_explanation["status"] == "insufficient_evidence"
                    or (all_hypotheses and not valid_hypotheses)
                ):
                    matching_status = "insufficient_evidence"
                    priority = "needs_more_research"
                    qualification_status = "review"
                    summary = "Evidências ou diagnóstico insuficientes; necessita de mais pesquisa antes de qualificar."
                elif prob_explanation["status"] == "no_supported_hypothesis":
                    if scores["evidence_score"] < resolved_thresholds.min_evidence_score:
                        matching_status = "insufficient_evidence"
                        priority = "needs_more_research"
                        qualification_status = "review"
                        summary = "Sem problema identificado e evidências insuficientes; necessita de mais pesquisa."
                    else:
                        matching_status = "no_suitable_service"
                        priority = "unqualified"
                        qualification_status = "unqualified"
                        summary = "Nenhum problema específico identificado; oportunidade não qualificada para oferta."
                else:
                    if compatible_matches:
                        matching_status = "matched"
                        if scores["evidence_score"] < resolved_thresholds.min_evidence_score:
                            priority = "needs_more_research"
                            qualification_status = "review"
                            summary = (
                                "Serviço compatível identificado para hipótese a confirmar, "
                                "mas evidência total abaixo do mínimo configurado."
                            )
                        elif scores["overall_score"] >= resolved_thresholds.high_min:
                            priority = "high"
                            qualification_status = "qualified"
                            summary = "Prioridade alta: perfil, hipóteses a confirmar e evidências sustentam abordagem."
                        elif scores["overall_score"] >= resolved_thresholds.medium_min:
                            priority = "medium"
                            qualification_status = "qualified"
                            summary = "Prioridade média: serviço compatível encontrado para hipótese a confirmar."
                        elif scores["overall_score"] >= resolved_thresholds.low_min:
                            priority = "low"
                            qualification_status = "qualified"
                            summary = "Prioridade baixa: serviço compatível, porém com lacunas ou aderência limitada."
                        else:
                            priority = "unqualified"
                            qualification_status = "unqualified"
                            summary = "Score geral abaixo do limite mínimo de qualificação."
                    elif any(m["compatibility_status"] == "insufficient_information" for m in matches):
                        matching_status = "insufficient_evidence"
                        priority = "needs_more_research"
                        qualification_status = "review"
                        summary = "Há serviço relacionado à hipótese, mas faltam dados da empresa para validar compatibilidade."
                    else:
                        matching_status = "no_suitable_service"
                        priority = "unqualified"
                        qualification_status = "unqualified"
                        summary = "Nenhum serviço ativo do catálogo é compatível com o perfil e hipóteses atuais."

                all_missing = _dedup_preserve(all_missing)
                rationale = f"{summary} Prioridade: {priority}. Score geral: {scores['overall_score']:.2f}."

                qualification = LeadQualification(
                    company_id=company_id,
                    campaign_id=campaign_id,
                    fit_score=scores["fit_score"],
                    need_score=scores["need_score"],
                    timing_score=scores["timing_score"],
                    evidence_score=scores["evidence_score"],
                    overall_score=scores["overall_score"],
                    qualification_status=qualification_status,
                    rationale=rationale,
                    missing_information=all_missing,
                )
                q_data = qualification.model_dump(mode="json")
                q_data["missing_information_json"] = json.dumps(
                    q_data.pop("missing_information"), ensure_ascii=False, sort_keys=True
                )
                q_cols = (
                    "id", "company_id", "campaign_id", "fit_score", "need_score",
                    "timing_score", "evidence_score", "overall_score",
                    "qualification_status", "rationale", "missing_information_json",
                    "created_at", "updated_at",
                )
                conn.execute(
                    "INSERT INTO spector_lead_qualification (" + ",".join(q_cols) + ") VALUES ("
                    + ",".join("?" for _ in q_cols) + ")",
                    tuple(q_data[col] for col in q_cols),
                )
                q_snapshot = self.repository._get_in_conn(conn, LeadQualification, qualification.id)
                assert q_snapshot is not None
                now_iso = utc_now().isoformat()
                conn.execute(
                    "INSERT INTO spector_record_history (entity_type,entity_id,action,snapshot_json,changed_at) VALUES (?,?,?,?,?)",
                    ("LeadQualification", qualification.id, "created", q_snapshot.model_dump_json(), now_iso),
                )

                assessment_id = make_id("sqa")
                explanation_payload = {
                    "summary": summary,
                    "positives": positives,
                    "risks": risks,
                    "thresholds": resolved_thresholds.model_dump(mode="json"),
                }
                conn.execute(
                    """INSERT INTO spector_qualification_assessment (
                        id, campaign_id, company_id, qualification_id, problem_assessment_id,
                        matching_status, priority, ruleset_version, input_fingerprint,
                        weights_json, score_breakdown_json, considered_services_json,
                        considered_hypotheses_json, missing_information_json, explanation_json, created_at
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        assessment_id,
                        campaign_id,
                        company_id,
                        qualification.id,
                        prob_assessment_id,
                        matching_status,
                        priority,
                        RULESET_VERSION,
                        fingerprint,
                        json.dumps(resolved_weights.model_dump(mode="json"), sort_keys=True),
                        json.dumps(breakdown, ensure_ascii=False, sort_keys=True),
                        json.dumps(considered_services_sig, ensure_ascii=False, sort_keys=True),
                        json.dumps(hypotheses_sig, ensure_ascii=False, sort_keys=True),
                        json.dumps(all_missing, ensure_ascii=False),
                        json.dumps(explanation_payload, ensure_ascii=False, sort_keys=True),
                        now_iso,
                    ),
                )
                for match in matches:
                    conn.execute(
                        """INSERT INTO spector_service_match (
                            id, assessment_id, service_id, service_version, compatibility_status,
                            commercial_fit_score, matched_hypothesis_ids_json, matched_problems_json,
                            benefits_json, limitations_json, unconfirmed_requirements_json,
                            missing_information_json, rationale, created_at
                        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (
                            make_id("ssm"),
                            assessment_id,
                            match["service_id"],
                            match["service_version"],
                            match["compatibility_status"],
                            match["commercial_fit_score"],
                            json.dumps(match["matched_hypothesis_ids"]),
                            json.dumps(match["matched_problems"], ensure_ascii=False),
                            json.dumps(match["benefits"], ensure_ascii=False),
                            json.dumps(match["limitations"], ensure_ascii=False),
                            json.dumps(match["unconfirmed_requirements"], ensure_ascii=False),
                            json.dumps(match["missing_information"], ensure_ascii=False),
                            match["rationale"],
                            now_iso,
                        ),
                    )
        return self.explain(assessment_id, as_of=at)

    def _compute_validity(
        self,
        conn: sqlite3.Connection,
        row: sqlite3.Row,
        considered_services: list[dict[str, Any]],
        at: datetime,
    ) -> str:
        campaign_id = row["campaign_id"]
        company_id = row["company_id"]
        prob_assessment_id = row["problem_assessment_id"]

        if prob_assessment_id:
            prob_exp = self.problem_detection.explain(prob_assessment_id, as_of=at)
            validities = [h["current_validity"] for h in prob_exp["hypotheses"]]
            if any(v == "outdated_support" for v in validities):
                return "outdated_support"
            if any(v == "contested_support" for v in validities):
                return "contested_support"
            if any(v == "new_evidence_requires_reassessment" for v in validities):
                return "new_evidence_requires_reassessment"

        latest_prob = conn.execute(
            """SELECT id FROM spector_problem_assessment
               WHERE campaign_id = ? AND company_id = ?
               ORDER BY created_at DESC, rowid DESC LIMIT 1""",
            (campaign_id, company_id),
        ).fetchone()
        if (latest_prob["id"] if latest_prob else None) != prob_assessment_id:
            return "new_evidence_requires_reassessment"

        claims = self._load_research_claims(conn, campaign_id, company_id, at)
        if any(c["effective_status"] == "outdated" for c in claims):
            return "outdated_support"
        if any(c["effective_status"] == "conflicting" for c in claims):
            return "contested_support"

        campaign = self.repository._get_in_conn(conn, Campaign, campaign_id)
        if campaign is not None:
            current_candidates, _ = self._load_candidate_services(conn, campaign)
            current_sig = [
                {"service_id": svc.id, "version": ver, "status": svc.status}
                for svc, ver in current_candidates
            ]
            if current_sig != considered_services:
                return "service_catalog_changed"

        return "current_snapshot"

    def explain(self, assessment_id: str, *, as_of: datetime | None = None) -> dict[str, Any]:
        """Return full qualification explanation, matched services, and live validity state."""
        at = as_of or utc_now()
        if at.tzinfo is None:
            raise ValueError("Timezone-aware explanation time required")
        with self.repository.db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM spector_qualification_assessment WHERE id = ?",
                (assessment_id,),
            ).fetchone()
            if row is None:
                raise ValueError("Qualification assessment not found")
            qualification = self.repository._get_in_conn(
                conn, LeadQualification, row["qualification_id"]
            )
            assert qualification is not None
            considered_services = json.loads(row["considered_services_json"])
            validity = self._compute_validity(conn, row, considered_services, at)

            match_rows = conn.execute(
                """SELECT m.*, s.name AS service_name, s.slug AS service_slug
                   FROM spector_service_match m
                   JOIN spector_service s ON s.id = m.service_id
                   WHERE m.assessment_id = ?
                   ORDER BY m.commercial_fit_score DESC, m.service_id""",
                (assessment_id,),
            ).fetchall()
            service_matches = [
                {
                    "id": m["id"],
                    "service_id": m["service_id"],
                    "service_name": m["service_name"],
                    "service_slug": m["service_slug"],
                    "service_version": m["service_version"],
                    "compatibility_status": m["compatibility_status"],
                    "commercial_fit_score": m["commercial_fit_score"],
                    "matched_hypothesis_ids": json.loads(m["matched_hypothesis_ids_json"]),
                    "matched_problems": json.loads(m["matched_problems_json"]),
                    "benefits": json.loads(m["benefits_json"]),
                    "limitations": json.loads(m["limitations_json"]),
                    "unconfirmed_requirements": json.loads(m["unconfirmed_requirements_json"]),
                    "missing_information": json.loads(m["missing_information_json"]),
                    "rationale": m["rationale"],
                }
                for m in match_rows
            ]
            compatible_services = [
                m for m in service_matches if m["compatibility_status"] == "compatible"
            ]
            return {
                "id": row["id"],
                "campaign_id": row["campaign_id"],
                "company_id": row["company_id"],
                "qualification_id": row["qualification_id"],
                "problem_assessment_id": row["problem_assessment_id"],
                "matching_status": row["matching_status"],
                "priority": row["priority"],
                "current_validity": validity,
                "ruleset_version": row["ruleset_version"],
                "created_at": row["created_at"],
                "qualification": qualification.model_dump(mode="json"),
                "weights": json.loads(row["weights_json"]),
                "score_breakdown": json.loads(row["score_breakdown_json"]),
                "explanation": json.loads(row["explanation_json"]),
                "missing_information": json.loads(row["missing_information_json"]),
                "compatible_services": compatible_services,
                "service_matches": service_matches,
            }

    def agent_context(self, assessment_id: str, *, as_of: datetime | None = None) -> dict[str, Any]:
        """Expose catalog-backed services and isolated hypothesis context for downstream agents."""
        at = as_of or utc_now()
        result = self.explain(assessment_id, as_of=at)
        validity = result["current_validity"]
        if validity != "current_snapshot":
            return {
                "rule": EXTERNAL_DATA_RULE,
                "no_unregistered_promises": True,
                "current_validity": validity,
                "matching_status": result["matching_status"],
                "priority": result["priority"],
                "overall_score": result["qualification"]["overall_score"],
                "missing_information": result["missing_information"],
                "compatible_services": [],
                "hypotheses": [],
            }

        hypotheses: list[dict[str, Any]] = []
        if result["problem_assessment_id"]:
            prob_ctx = self.problem_detection.agent_context(
                result["problem_assessment_id"], as_of=at
            )
            hypotheses = prob_ctx["hypotheses"]

        compatible_services = [
            {
                "service_id": item["service_id"],
                "service_name": item["service_name"],
                "service_version": item["service_version"],
                "matched_hypothesis_ids": item["matched_hypothesis_ids"],
                "matched_problems": item["matched_problems"],
                "benefits": item["benefits"],
                "limitations": item["limitations"],
                "unconfirmed_requirements": item["unconfirmed_requirements"],
                "rationale": item["rationale"],
            }
            for item in result["compatible_services"]
        ]
        return {
            "rule": EXTERNAL_DATA_RULE,
            "no_unregistered_promises": True,
            "current_validity": validity,
            "matching_status": result["matching_status"],
            "priority": result["priority"],
            "overall_score": result["qualification"]["overall_score"],
            "missing_information": result["missing_information"],
            "compatible_services": compatible_services,
            "hypotheses": hypotheses,
        }
