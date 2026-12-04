"""Conservative, reproducible hypotheses from source-bound research evidence."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from backend.config.config_manager import ConfigManager
from backend.contracts.common import make_id, utc_now
from backend.security.input_validation import EXTERNAL_DATA_RULE, isolate_external

from .models import ProblemHypothesis
from .repository import SpectorRepository


RULESET_VERSION = "f08-v1"


@dataclass(frozen=True)
class ProblemRule:
    key: str
    title: str
    signal_type: str
    phrases: tuple[str, ...]
    impact_phrases: tuple[str, ...]
    counter_phrases: tuple[str, ...] = ()
    min_independent_sources: int = 2


DEFAULT_RULES = (
    ProblemRule("phone_only_scheduling", "Possível dependência de agendamento por telefone",
                "process_signal", ("agendamentos exclusivamente por telefone", "agendamento apenas por telefone"),
                ("agendamentos perdidos", "contatos perdidos fora do horario"),
                ("agendamento digital disponivel", "agendamento online disponivel")),
    ProblemRule("manual_order_entry", "Possível esforço manual no cadastro de pedidos",
                "process_signal", ("cadastro manual de pedidos", "pedidos registrados manualmente"),
                ("erros de cadastro", "atrasos no cadastro de pedidos"),
                ("pedidos cadastrados automaticamente",)),
)


def _normalize(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().casefold()
    return " ".join(ascii_text.split())


def _independent(rows: list[dict[str, Any]]) -> bool:
    return len({row["source_host"] for row in rows}) >= 2 and len({row["content_sha256"] for row in rows}) >= 2


class ProblemDetectionEngine:
    def __init__(self, repository: SpectorRepository, *, config: ConfigManager | None = None,
                 rules: tuple[ProblemRule, ...] = DEFAULT_RULES) -> None:
        self.repository = repository
        self.config = config
        if not rules or len({rule.key for rule in rules}) != len(rules):
            raise ValueError("Unique problem rules required")
        self.rules = rules

    def _require_enabled(self) -> None:
        if self.config is not None and not self.config.get().spector.enabled:
            raise RuntimeError("Spector is disabled")

    def detect(self, campaign_id: str, company_id: str, *, as_of: datetime | None = None) -> dict[str, Any]:
        """Return a persisted assessment, including a valid no-hypothesis outcome."""
        self._require_enabled()
        at = as_of or utc_now()
        if at.tzinfo is None:
            raise ValueError("Timezone-aware assessment time required")
        with self.repository.db.transaction() as conn:
            linked = conn.execute("SELECT 1 FROM spector_campaign_company WHERE campaign_id=? AND company_id=?",
                                  (campaign_id, company_id)).fetchone()
            if not linked:
                raise ValueError("Company must be linked to campaign")
            raw = conn.execute("""SELECT c.evidence_id,c.claim_type,c.claim_value,c.kind,c.source_url,
                c.source_host,c.content_sha256,e.verification_status,e.relevant_excerpt,e.expires_at
                FROM spector_research_claim c JOIN spector_evidence e ON e.id=c.evidence_id
                WHERE c.campaign_id=? AND c.company_id=? ORDER BY c.evidence_id""",
                (campaign_id, company_id)).fetchall()
            rows = [dict(row) for row in raw]
            for row in rows:
                expiry = datetime.fromisoformat(row["expires_at"].replace("Z", "+00:00"))
                row["effective_status"] = "outdated" if expiry <= at else row["verification_status"]
            signature = [(row["evidence_id"], row["effective_status"], row["claim_type"], row["content_sha256"])
                         for row in rows]
            rules_signature = [(rule.key, rule.title, rule.signal_type, rule.phrases, rule.impact_phrases,
                                rule.counter_phrases,
                                rule.min_independent_sources) for rule in self.rules]
            fingerprint = hashlib.sha256(json.dumps([RULESET_VERSION, rules_signature, signature],
                                                  ensure_ascii=False).encode()).hexdigest()
            previous = conn.execute("""SELECT id FROM spector_problem_assessment
                WHERE campaign_id=? AND company_id=? AND input_fingerprint=?""",
                (campaign_id, company_id, fingerprint)).fetchone()
            if previous:
                assessment_id = previous["id"]
            else:
                proposals, gaps, matched = self._evaluate(rows)
                status = "hypotheses" if proposals else ("insufficient_evidence" if matched else "no_supported_hypothesis")
                reason = {"hypotheses": "Sinais específicos sustentam hipóteses a confirmar.",
                          "insufficient_evidence": "Não foi possível identificar um problema com segurança.",
                          "no_supported_hypothesis": "Nenhum problema específico foi identificado com segurança."}[status]
                assessment_id, now = make_id("spa"), utc_now().isoformat()
                conn.execute("""INSERT INTO spector_problem_assessment
                    (id,campaign_id,company_id,status,reason,ruleset_version,input_fingerprint,
                     considered_evidence_json,missing_information_json,created_at)
                    VALUES (?,?,?,?,?,?,?,?,?,?)""",
                    (assessment_id, campaign_id, company_id, status, reason, RULESET_VERSION, fingerprint,
                     json.dumps([row["evidence_id"] for row in rows]), json.dumps(gaps, ensure_ascii=False), now))
                for rule, support, impact, confidence, basis in proposals:
                    hypothesis = ProblemHypothesis(company_id=company_id, campaign_id=campaign_id,
                        title=rule.title, description=("Hipótese baseada em sinais públicos específicos; "
                                                      "a existência e a dimensão do problema exigem confirmação."),
                        problem_category=rule.key, supporting_evidence=[row["evidence_id"] for row in support + impact],
                        impact_hypothesis=("Impacto potencial estimado qualitativamente com base nas evidências "
                                           "públicas vinculadas; magnitude e causalidade exigem confirmação.") if impact else None,
                        confidence=confidence, verification_status="hypothesis")
                    data = hypothesis.model_dump(mode="json")
                    columns = ("id", "company_id", "campaign_id", "title", "description", "problem_category",
                               "impact_hypothesis", "confidence", "verification_status", "suggested_solution",
                               "created_at", "updated_at")
                    conn.execute("INSERT INTO spector_problem_hypothesis (" + ",".join(columns) + ") VALUES (" +
                                 ",".join("?" for _ in columns) + ")", tuple(data[key] for key in columns))
                    conn.executemany("INSERT INTO spector_hypothesis_evidence (hypothesis_id,evidence_id) VALUES (?,?)",
                                     [(hypothesis.id, evidence_id) for evidence_id in dict.fromkeys(hypothesis.supporting_evidence)])
                    snapshot = self.repository._get_in_conn(conn, ProblemHypothesis, hypothesis.id)
                    conn.execute("INSERT INTO spector_record_history (entity_type,entity_id,action,snapshot_json,changed_at) VALUES (?,?,?,?,?)",
                                 ("ProblemHypothesis", hypothesis.id, "created", snapshot.model_dump_json(), now))
                    conn.execute("""INSERT INTO spector_assessment_hypothesis
                        (assessment_id,hypothesis_id,rule_key,confidence_basis_json,impact_evidence_json)
                        VALUES (?,?,?,?,?)""", (assessment_id, hypothesis.id, rule.key,
                         json.dumps(basis, ensure_ascii=False, sort_keys=True),
                         json.dumps([row["evidence_id"] for row in impact])))
        return self.explain(assessment_id, as_of=at)

    def _evaluate(self, rows: list[dict[str, Any]]) -> tuple[list, list[str], bool]:
        eligible = [row for row in rows if row["kind"] in ("fact", "signal") and
                    row["effective_status"] in ("observed", "verified")]
        proposals = []
        gaps = []
        matched_any = False
        for rule in self.rules:
            matched = [row for row in rows if row["claim_type"] == rule.signal_type and
                       row["kind"] in ("fact", "signal") and
                       any(_normalize(phrase) in _normalize(row["claim_value"]) for phrase in rule.phrases)]
            if not matched:
                continue
            matched_any = True
            counters = [row for row in eligible if row["claim_type"] == rule.signal_type and
                        any(_normalize(phrase) in _normalize(row["claim_value"]) for phrase in rule.counter_phrases)]
            if counters:
                gaps.append(f"{rule.key}: sinais públicos contraditórios exigem revisão humana")
                continue
            support = [row for row in eligible if row in matched]
            hosts = {row["source_host"] for row in support}
            if len(hosts) < rule.min_independent_sources or not _independent(support):
                gaps.append(f"{rule.key}: confirmar o sinal em fontes públicas independentes e atuais")
                continue
            impact_candidates = [row for row in eligible if row["claim_type"] == "impact_signal" and
                                 any(_normalize(phrase) in _normalize(row["claim_value"]) for phrase in rule.impact_phrases)]
            impact = impact_candidates if _independent(impact_candidates) else []
            if not impact:
                gaps.append(f"{rule.key}: impacto operacional ainda não sustentado por fontes independentes")
            verified_count = sum(row["effective_status"] == "verified" for row in support)
            confidence = min(0.8, round(0.25 + 0.15 * min(len(hosts), 3) + (0.1 if verified_count else 0), 2))
            basis = {"method": "deterministic_f08_v1", "model_confidence_used": False,
                     "signal_evidence_ids": [row["evidence_id"] for row in support],
                     "independent_domains": sorted(hosts), "distinct_content_hashes": len({row["content_sha256"] for row in support}),
                     "verified_evidence_count": verified_count, "confidence": confidence,
                     "status": "hypothesis_not_fact"}
            proposals.append((rule, support, impact, confidence, basis))
        if not matched_any:
            gaps.append("Nenhum sinal específico e atual corresponde às regras de problema disponíveis")
        return proposals, gaps, matched_any

    def explain(self, assessment_id: str, *, as_of: datetime | None = None) -> dict[str, Any]:
        at = as_of or utc_now()
        if at.tzinfo is None:
            raise ValueError("Timezone-aware explanation time required")
        with self.repository.db.connect() as conn:
            row = conn.execute("SELECT * FROM spector_problem_assessment WHERE id=?", (assessment_id,)).fetchone()
            if row is None:
                raise ValueError("Assessment not found")
            assessment = dict(row)
            considered = set(json.loads(assessment["considered_evidence_json"]))
            current_ids = {item["evidence_id"] for item in conn.execute("""SELECT evidence_id
                FROM spector_research_claim WHERE campaign_id=? AND company_id=?""",
                (assessment["campaign_id"], assessment["company_id"]))}
            new_evidence = bool(current_ids - considered)
            links = conn.execute("SELECT * FROM spector_assessment_hypothesis WHERE assessment_id=? ORDER BY rule_key",
                                 (assessment_id,)).fetchall()
            hypotheses = []
            for link in links:
                hypothesis = self.repository._get_in_conn(conn, ProblemHypothesis, link["hypothesis_id"])
                evidence_rows = conn.execute("""SELECT e.id,e.source_url,e.relevant_excerpt,e.verification_status,
                    e.observed_at,e.expires_at FROM spector_hypothesis_evidence l
                    JOIN spector_evidence e ON e.id=l.evidence_id WHERE l.hypothesis_id=? ORDER BY e.id""",
                    (hypothesis.id,)).fetchall()
                evidence = []
                for item in evidence_rows:
                    source = dict(item)
                    expiry = datetime.fromisoformat(source["expires_at"].replace("Z", "+00:00"))
                    source["effective_status"] = "outdated" if expiry <= at else source["verification_status"]
                    source["trust"] = "untrusted"
                    evidence.append(source)
                validity = ("outdated_support" if any(item["effective_status"] == "outdated" for item in evidence)
                            else "contested_support" if any(item["effective_status"] == "conflicting" for item in evidence)
                            else "new_evidence_requires_reassessment" if new_evidence else "current_snapshot")
                hypotheses.append({"hypothesis": hypothesis.model_dump(mode="json"),
                                   "confidence_band": "low" if hypothesis.confidence < .45 else (
                                       "medium" if hypothesis.confidence < .7 else "high"),
                                   "confidence_basis": json.loads(link["confidence_basis_json"]),
                                   "impact_evidence_ids": json.loads(link["impact_evidence_json"]),
                                   "current_validity": validity,
                                   "evidence": evidence})
            assessment["considered_evidence"] = json.loads(assessment.pop("considered_evidence_json"))
            assessment["missing_information"] = json.loads(assessment.pop("missing_information_json"))
            assessment["hypotheses"] = hypotheses
            return assessment

    def agent_context(self, assessment_id: str, *, as_of: datetime | None = None) -> dict[str, Any]:
        """Expose cautious hypothesis text and cited external snippets as isolated data."""
        assessment = self.explain(assessment_id, as_of=as_of)
        entries = []
        for item in assessment["hypotheses"]:
            if item["current_validity"] != "current_snapshot":
                continue
            hypothesis = item["hypothesis"]
            entries.append({
                "hypothesis_id": hypothesis["id"], "title": hypothesis["title"],
                "description": hypothesis["description"], "status": "hypothesis_not_fact",
                "confidence": hypothesis["confidence"], "confidence_basis": item["confidence_basis"],
                "impact_hypothesis": hypothesis["impact_hypothesis"],
                "evidence": [{"evidence_id": source["id"], "source_url": source["source_url"],
                              "data": isolate_external(f"spector:{source['id']}", source["relevant_excerpt"], max_chars=2000)}
                             for source in item["evidence"]],
            })
        return {"rule": EXTERNAL_DATA_RULE, "assessment_status": assessment["status"],
                "missing_information": assessment["missing_information"], "hypotheses": entries}
