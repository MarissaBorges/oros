"""Grounded sales strategy and outreach draft generation from F09 qualification and F05 catalog."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import unicodedata
from datetime import datetime
from typing import Any

from backend.config.config_manager import ConfigManager
from backend.contracts.common import make_id, utc_now
from backend.contracts.models import ModelMessage

from .inference import SpectorInference
from .models import Company, Contact, OutreachDraft, ProblemHypothesis, Service
from .qualification import QualificationEngine
from .repository import SpectorRepository


RULESET_VERSION = "f10-v1"
ALLOWED_CHANNELS = frozenset({"whatsapp", "email", "linkedin", "phone"})

_INJECTION_PATTERNS = (
    re.compile(r"\bignore\s+(?:all\s+|previous\s+)?rules\b", re.IGNORECASE),
    re.compile(r"\bignore\s+previous\s+instructions\b", re.IGNORECASE),
    re.compile(r"\bsystem\s+prompt\b", re.IGNORECASE),
)
_GUARANTEE_PATTERNS = (
    re.compile(r"\bgarantimos\b", re.IGNORECASE),
    re.compile(r"\bgarantia\s+total\b", re.IGNORECASE),
    re.compile(r"\bresultado\s+garantido\b", re.IGNORECASE),
    re.compile(r"\b100%\s+garantido\b", re.IGNORECASE),
    re.compile(r"\bsem\s+falha\b", re.IGNORECASE),
)
_HYPOTHESIS_AS_FACT_PATTERNS = (
    re.compile(r"\bconfirmamos\s+que\s+voc[eê]s\s+t[eê]m\s+o\s+problema\b", re.IGNORECASE),
    re.compile(r"\bcomprovamos\s+que\s+sua\s+empresa\s+sofre\b", re.IGNORECASE),
)
_PRICE_PATTERN = re.compile(
    r"(?:r\$\s*\d[\d.,]*|us\$\s*\d[\d.,]*|usd\s*\d[\d.,]*|\b\d+(?:[.,]\d+)?\s*reais\b|desconto\s+de\s+\d+%|\b\d+(?:[.,]\d+)?%)",
    re.IGNORECASE,
)
_DEADLINE_PATTERN = re.compile(
    r"\bem\s+\d+\s+(?:dias?|horas?|semanas?)\b",
    re.IGNORECASE,
)


def _norm_ws(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def validate_message_grounding(message: str, service: Service | None) -> None:
    """Reject unregistered pricing/guarantees/deadlines, prompt injection, and certainty claims."""
    cleaned = message.strip()
    if not cleaned:
        raise ValueError("Outreach message cannot be empty")
    if len(cleaned) > 2000:
        raise ValueError("Outreach message exceeds 2000 characters")

    for pattern in _INJECTION_PATTERNS:
        if pattern.search(cleaned):
            raise ValueError("Message contains disallowed instruction-override text")
    for pattern in _HYPOTHESIS_AS_FACT_PATTERNS:
        if pattern.search(cleaned):
            raise ValueError("Message cannot state a hypothesis as confirmed fact")

    catalog_corpus = ""
    if service is not None:
        catalog_parts = [
            *service.benefits,
            *service.sales_arguments,
            *service.deliverables,
            service.pricing_information or "",
            service.short_description,
            service.full_description,
        ]
        catalog_corpus = _norm_ws(" ".join(catalog_parts))

    for pattern in _GUARANTEE_PATTERNS:
        match = pattern.search(cleaned)
        if match and _norm_ws(match.group(0)) not in catalog_corpus:
            raise ValueError(f"Unregistered guarantee claim in message: '{match.group(0)}'")

    for match in _PRICE_PATTERN.finditer(cleaned):
        token = _norm_ws(match.group(0))
        if token not in catalog_corpus:
            raise ValueError(f"Unregistered pricing or discount claim in message: '{match.group(0)}'")

    for match in _DEADLINE_PATTERN.finditer(cleaned):
        token = _norm_ws(match.group(0))
        if token not in catalog_corpus:
            raise ValueError(f"Unregistered deadline promise in message: '{match.group(0)}'")


class SalesStrategyEngine:
    """Builds grounded commercial strategies and initial outreach drafts without sending."""

    def __init__(
        self,
        repository: SpectorRepository,
        qualification: QualificationEngine,
        *,
        config: ConfigManager | None = None,
        inference: SpectorInference | None = None,
    ) -> None:
        self.repository = repository
        self.qualification = qualification
        self.config = config
        self.inference = inference

    def _require_enabled(self) -> None:
        if self.config is not None and not self.config.get().spector.enabled:
            raise RuntimeError("Spector is disabled")

    @staticmethod
    def _choose_channel(
        explicit_channel: str | None, company: Company, contact: Contact | None
    ) -> str:
        if explicit_channel is not None:
            normalized = explicit_channel.strip().lower()
            if normalized not in ALLOWED_CHANNELS:
                raise ValueError(f"Unsupported channel: {explicit_channel}")
            return normalized
        if contact is not None and contact.channel and contact.channel.strip().lower() in ALLOWED_CHANNELS:
            return contact.channel.strip().lower()
        if (contact is not None and contact.phone) or company.phone:
            return "whatsapp"
        if (contact is not None and contact.email) or company.email:
            return "email"
        return "whatsapp"

    @staticmethod
    def _build_discovery_questions(
        hypothesis: ProblemHypothesis,
        unconfirmed_requirements: list[str],
        missing_information: list[str],
    ) -> list[str]:
        questions: list[str] = [
            f"Hoje como a equipe lida com a situação relacionada a '{hypothesis.title.lower()}'?"
        ]
        for req in unconfirmed_requirements[:2]:
            questions.append(f"Vocês já contam com '{req}' em operação atualmente?")
        for gap in missing_information[:2]:
            if len(questions) >= 5:
                break
            clean_gap = gap.rstrip(".")
            questions.append(f"Poderiam confirmar detalhes sobre: {clean_gap}?")
        return list(dict.fromkeys(questions))[:5]

    @staticmethod
    def _compose_deterministic_message(
        *,
        company: Company,
        contact: Contact | None,
        service: Service,
        sales_argument: str,
        discovery_questions: list[str],
        hypothesis: ProblemHypothesis,
    ) -> str:
        display_name = (company.trade_name or company.legal_name).strip()
        greeting = f"Olá, {contact.name.strip()}!" if contact is not None else f"Olá, equipe da {display_name}!"
        context_parts = [part for part in (company.industry, company.city) if part]
        context_phrase = f" ({', '.join(context_parts)})" if context_parts else ""
        question = discovery_questions[0] if discovery_questions else "Faz sentido conversarmos sobre esse fluxo?"
        return (
            f"{greeting} Acompanhamos informações públicas da {display_name}{context_phrase} e gostaríamos de "
            f"confirmar um ponto: identificamos um possível cenário de {hypothesis.title.lower()} (hipótese a confirmar). "
            f"Trabalhamos com {service.name}: {sales_argument} "
            f"{question}"
        )

    def generate(
        self,
        campaign_id: str,
        company_id: str,
        *,
        service_id: str | None = None,
        contact_id: str | None = None,
        channel: str | None = None,
        use_model: bool = False,
        as_of: datetime | None = None,
    ) -> dict[str, Any]:
        """Create or return an idempotent grounded strategy and OutreachDraft (status=draft)."""
        self._require_enabled()
        at = as_of or utc_now()
        if at.tzinfo is None:
            raise ValueError("Timezone-aware strategy time required")

        with self.repository.db.transaction() as conn:
            linked = conn.execute(
                "SELECT 1 FROM spector_campaign_company WHERE campaign_id = ? AND company_id = ?",
                (campaign_id, company_id),
            ).fetchone()
            if not linked:
                raise ValueError("Company must be linked to campaign")

            company = self.repository._get_in_conn(conn, Company, company_id)
            if company is None:
                raise ValueError("Company not found")

            contact: Contact | None = None
            if contact_id is not None:
                contact = self.repository._get_in_conn(conn, Contact, contact_id)
                if contact is None or contact.company_id != company_id:
                    raise ValueError("Contact must belong to the same company")

            qual_row = conn.execute(
                """SELECT id FROM spector_qualification_assessment
                   WHERE campaign_id = ? AND company_id = ?
                   ORDER BY created_at DESC, rowid DESC LIMIT 1""",
                (campaign_id, company_id),
            ).fetchone()
            if qual_row is None:
                raise ValueError("Qualification must be current and matched with a compatible active service")

            qual_exp = self.qualification.explain(qual_row["id"], as_of=at)
            if (
                qual_exp["current_validity"] != "current_snapshot"
                or qual_exp["matching_status"] != "matched"
                or not qual_exp["compatible_services"]
            ):
                raise ValueError("Qualification must be current and matched with a compatible active service")

            compatible = qual_exp["compatible_services"]
            if service_id is not None:
                chosen_match = next((m for m in compatible if m["service_id"] == service_id), None)
                if chosen_match is None:
                    raise ValueError("Selected service is not compatible with current qualification")
            else:
                chosen_match = compatible[0]

            service = self.repository._get_in_conn(conn, Service, chosen_match["service_id"])
            if service is None or service.status != "active":
                raise ValueError("Selected service must be active")

            hypothesis_ids = chosen_match["matched_hypothesis_ids"]
            if not hypothesis_ids:
                raise ValueError("Selected service has no matched problem hypothesis")
            hypothesis = self.repository._get_in_conn(conn, ProblemHypothesis, hypothesis_ids[0])
            if hypothesis is None or hypothesis.company_id != company_id or hypothesis.campaign_id != campaign_id:
                raise ValueError("Matched hypothesis not found for company and campaign")

            suggested_channel = self._choose_channel(channel, company, contact)
            sales_argument = (
                service.sales_arguments[0]
                if service.sales_arguments
                else f"{service.short_description} Benefícios cadastrados: {'; '.join(service.benefits[:2])}."
            )
            approach_objective = (
                "Confirmar se a hipótese operacional identificada faz sentido para a empresa "
                "e avaliar interesse em conversa exploratória."
            )
            discovery_questions = self._build_discovery_questions(
                hypothesis,
                list(chosen_match["unconfirmed_requirements"]),
                list(qual_exp["missing_information"]),
            )
            commercial_restrictions = [
                *service.limitations,
                "Não afirmar hipótese como fato comprovado",
                "Não prometer resultados, prazos ou valores não cadastrados no catálogo",
                "Primeiro envio exige aprovação humana explícita (F13)",
                (
                    f"Preço cadastrado: {service.pricing_information}"
                    if service.pricing_information
                    else "Não informar preços não cadastrados"
                ),
            ]
            grounded_facts = {
                "company_name": company.trade_name or company.legal_name,
                "industry": company.industry,
                "location": ", ".join(p for p in (company.city, company.state) if p) or None,
                "website": company.website,
                "qualification_assessment_id": qual_exp["id"],
                "hypothesis_id": hypothesis.id,
                "hypothesis_status": hypothesis.verification_status,
                "service_id": service.id,
                "service_name": service.name,
                "service_version": chosen_match["service_version"],
            }

            fp_payload = {
                "ruleset": RULESET_VERSION,
                "qualification_assessment_id": qual_exp["id"],
                "service_id": service.id,
                "service_version": chosen_match["service_version"],
                "hypothesis_id": hypothesis.id,
                "contact_id": contact_id,
                "suggested_channel": suggested_channel,
                "use_model": use_model,
            }
            fingerprint = hashlib.sha256(
                json.dumps(fp_payload, ensure_ascii=False, sort_keys=True).encode()
            ).hexdigest()

            if not use_model:
                existing = conn.execute(
                    """SELECT id FROM spector_sales_strategy
                       WHERE campaign_id = ? AND company_id = ? AND input_fingerprint = ?""",
                    (campaign_id, company_id, fingerprint),
                ).fetchone()
                if existing:
                    return self.explain(existing["id"], as_of=at)

            if use_model and self.inference is not None:
                agent_ctx = self.qualification.agent_context(qual_exp["id"], as_of=at)
                prompt_payload = {
                    "company": {
                        "name": company.trade_name or company.legal_name,
                        "industry": company.industry,
                        "location": grounded_facts["location"],
                    },
                    "service": {
                        "name": service.name,
                        "short_description": service.short_description,
                        "sales_argument": sales_argument,
                        "benefits": service.benefits,
                        "limitations": service.limitations,
                        "pricing_information": service.pricing_information,
                    },
                    "discovery_question": discovery_questions[0] if discovery_questions else "",
                    "qualification_context": agent_ctx,
                }
                messages = [
                    ModelMessage(
                        role="system",
                        content=(
                            "Redija uma mensagem inicial curta e cordial em PT-BR para prospecção comercial. "
                            "Regras obrigatórias: trate problemas apenas como hipótese a confirmar; "
                            "use exclusivamente informações e benefícios fornecidos no JSON; "
                            "não prometa preços, descontos, prazos ou garantias não cadastrados."
                        ),
                    ),
                    ModelMessage(
                        role="user",
                        content=json.dumps(prompt_payload, ensure_ascii=False),
                    ),
                ]
                response, _ = self.inference.run(
                    "strategy",
                    messages,
                    attribution={"campaign_id": campaign_id, "agent_id": "strategy"},
                )
                message = response.content.strip()
            else:
                message = self._compose_deterministic_message(
                    company=company,
                    contact=contact,
                    service=service,
                    sales_argument=sales_argument,
                    discovery_questions=discovery_questions,
                    hypothesis=hypothesis,
                )

            validate_message_grounding(message, service)

            draft = OutreachDraft(
                company_id=company_id,
                contact_id=contact_id,
                campaign_id=campaign_id,
                service_id=service.id,
                problem_hypothesis_id=hypothesis.id,
                message=message,
                channel=suggested_channel,
                personalization_context={
                    "qualification_assessment_id": qual_exp["id"],
                    "service_version": chosen_match["service_version"],
                    "grounded_facts": grounded_facts,
                    "sales_argument": sales_argument,
                    "approach_objective": approach_objective,
                },
                approval_status="draft",
            )
            d_data = draft.model_dump(mode="json")
            d_data["personalization_context_json"] = json.dumps(
                d_data.pop("personalization_context"), ensure_ascii=False, sort_keys=True
            )
            d_cols = (
                "id", "company_id", "contact_id", "campaign_id", "service_id",
                "problem_hypothesis_id", "message", "channel",
                "personalization_context_json", "approval_status",
                "approved_by", "approved_at", "sent_at", "created_at", "updated_at",
            )
            conn.execute(
                "INSERT INTO spector_outreach_draft (" + ",".join(d_cols) + ") VALUES ("
                + ",".join("?" for _ in d_cols) + ")",
                tuple(d_data[col] for col in d_cols),
            )
            d_snapshot = self.repository._get_in_conn(conn, OutreachDraft, draft.id)
            assert d_snapshot is not None
            now_iso = utc_now().isoformat()
            conn.execute(
                "INSERT INTO spector_record_history (entity_type,entity_id,action,snapshot_json,changed_at) VALUES (?,?,?,?,?)",
                ("OutreachDraft", draft.id, "created", d_snapshot.model_dump_json(), now_iso),
            )

            strategy_id = make_id("sss")
            conn.execute(
                """INSERT INTO spector_sales_strategy (
                    id, campaign_id, company_id, qualification_assessment_id,
                    service_id, service_version, problem_hypothesis_id, draft_id,
                    suggested_channel, approach_objective, sales_argument,
                    discovery_questions_json, commercial_restrictions_json,
                    grounded_facts_json, ruleset_version, input_fingerprint, created_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    strategy_id,
                    campaign_id,
                    company_id,
                    qual_exp["id"],
                    service.id,
                    chosen_match["service_version"],
                    hypothesis.id,
                    draft.id,
                    suggested_channel,
                    approach_objective,
                    sales_argument,
                    json.dumps(discovery_questions, ensure_ascii=False),
                    json.dumps(commercial_restrictions, ensure_ascii=False),
                    json.dumps(grounded_facts, ensure_ascii=False, sort_keys=True),
                    RULESET_VERSION,
                    fingerprint,
                    now_iso,
                ),
            )
        return self.explain(strategy_id, as_of=at)

    def edit_draft(
        self,
        draft_id: str,
        *,
        message: str,
        channel: str | None = None,
        contact_id: str | None = None,
    ) -> OutreachDraft:
        """Edit an existing draft message while enforcing anti-promise rules and resetting approval."""
        self._require_enabled()
        draft = self.repository.get(OutreachDraft, draft_id)
        if draft is None:
            raise ValueError("Outreach draft not found")
        if draft.sent_at is not None:
            raise ValueError("Sent outreach draft cannot be edited")

        service = self.repository.get(Service, draft.service_id) if draft.service_id else None
        validate_message_grounding(message, service)

        next_channel = draft.channel
        if channel is not None:
            next_channel = channel.strip().lower()
            if next_channel not in ALLOWED_CHANNELS:
                raise ValueError(f"Unsupported channel: {channel}")

        next_contact_id = draft.contact_id if contact_id is None else contact_id
        updated = draft.model_copy(
            update={
                "message": message.strip(),
                "channel": next_channel,
                "contact_id": next_contact_id,
                "approval_status": "draft",
                "approved_by": None,
                "approved_at": None,
                "sent_at": None,
            }
        )
        saved = self.repository.save(updated)
        assert isinstance(saved, OutreachDraft)
        return saved

    def explain(self, strategy_id: str, *, as_of: datetime | None = None) -> dict[str, Any]:
        """Return full grounded strategy, current draft, service details, and live validity."""
        at = as_of or utc_now()
        if at.tzinfo is None:
            raise ValueError("Timezone-aware explanation time required")
        with self.repository.db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM spector_sales_strategy WHERE id = ?", (strategy_id,)
            ).fetchone()
            if row is None:
                raise ValueError("Sales strategy not found")
            draft = self.repository._get_in_conn(conn, OutreachDraft, row["draft_id"])
            service = self.repository._get_in_conn(conn, Service, row["service_id"])
            assert draft is not None and service is not None

        qual_exp = self.qualification.explain(row["qualification_assessment_id"], as_of=at)
        return {
            "id": row["id"],
            "campaign_id": row["campaign_id"],
            "company_id": row["company_id"],
            "qualification_assessment_id": row["qualification_assessment_id"],
            "service_id": row["service_id"],
            "service_name": service.name,
            "service_version": row["service_version"],
            "problem_hypothesis_id": row["problem_hypothesis_id"],
            "draft_id": row["draft_id"],
            "suggested_channel": row["suggested_channel"],
            "approach_objective": row["approach_objective"],
            "sales_argument": row["sales_argument"],
            "discovery_questions": json.loads(row["discovery_questions_json"]),
            "commercial_restrictions": json.loads(row["commercial_restrictions_json"]),
            "grounded_facts": json.loads(row["grounded_facts_json"]),
            "ruleset_version": row["ruleset_version"],
            "current_validity": qual_exp["current_validity"],
            "created_at": row["created_at"],
            "draft": draft.model_dump(mode="json"),
        }
