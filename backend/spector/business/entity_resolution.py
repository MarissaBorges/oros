"""Deterministic-first Entity Resolution Engine for cross-source deduplication."""

from __future__ import annotations

import json
from enum import Enum
from typing import Any, Callable

from pydantic import Field

from backend.contracts.common import BaseContract, make_id, utc_now
from backend.infrastructure.persistence.database import SQLiteDatabase

from .evidence import SOURCE_RELIABILITY, merge_field_evidence
from .normalization import (
    fuzzy_token_set_ratio,
    fuzzy_token_sort_ratio,
    haversine_meters,
    is_corporate_domain,
    normalize_address,
    normalize_category,
    normalize_cnpj_parts,
    normalize_company_name,
    normalize_coordinates,
    normalize_domain,
    normalize_phone,
    normalize_text,
)
from .schemas import BusinessDossierAttributes, FieldAttribute, FieldEvidence


class MatchDecision(str, Enum):
    EXACT_MATCH = "EXACT_MATCH"
    STRONG_MATCH = "STRONG_MATCH"
    AMBIGUOUS = "AMBIGUOUS"
    RELATED_BRANCH = "RELATED_BRANCH"
    DISTINCT = "DISTINCT"


class EntityCandidate(BaseContract):
    """Normalized candidate input from any discovery/enrichment source."""

    id: str = Field(default_factory=lambda: make_id("entc"))
    source: str = Field(min_length=1, max_length=120)
    source_entity_id: str | None = None
    source_url: str | None = None
    name: str = Field(min_length=1, max_length=300)
    legal_name: str | None = None
    trade_name: str | None = None
    cnpj: str | None = None
    website: str | None = None
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    city: str | None = None
    state: str | None = None
    lat: float | None = None
    lon: float | None = None
    category: str | None = None
    social_profiles: dict[str, str] = Field(default_factory=dict)
    extra: dict[str, Any] = Field(default_factory=dict)


class ResolutionMatchResult(BaseContract):
    decision: MatchDecision
    score: float = Field(ge=0.0, le=1.0)
    signals: dict[str, float] = Field(default_factory=dict)
    reasons: list[str] = Field(default_factory=list)
    disqualifiers: list[str] = Field(default_factory=list)


class ResolvedEntity(BaseContract):
    entity_id: str
    canonical_name: str
    aliases: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    members: list[EntityCandidate] = Field(default_factory=list)
    field_attributes: dict[str, FieldAttribute] = Field(default_factory=dict)
    match_decisions: list[dict[str, Any]] = Field(default_factory=list)


class AmbiguousMatch(BaseContract):
    candidate_a_id: str
    candidate_b_id: str
    candidate_a_name: str
    candidate_b_name: str
    score: float
    reasons: list[str] = Field(default_factory=list)


class BranchRelation(BaseContract):
    candidate_a_id: str
    candidate_b_id: str
    candidate_a_name: str
    candidate_b_name: str
    root_cnpj: str | None = None
    reasons: list[str] = Field(default_factory=list)


class EntityResolutionReport(BaseContract):
    entities: list[ResolvedEntity] = Field(default_factory=list)
    ambiguous_pairs: list[AmbiguousMatch] = Field(default_factory=list)
    branch_links: list[BranchRelation] = Field(default_factory=list)


AmbiguityResolverFn = Callable[[EntityCandidate, EntityCandidate, ResolutionMatchResult], str | None]


class EntityResolver:
    """Resolve and deduplicate business candidates across sources with strict safety guards."""

    def __init__(self, *, ambiguity_resolver: AmbiguityResolverFn | None = None) -> None:
        self.ambiguity_resolver = ambiguity_resolver

    def compare(self, a: EntityCandidate, b: EntityCandidate) -> ResolutionMatchResult:
        """Compare two candidates deterministically; reserve optional LLM hook for AMBIGUOUS only."""
        reasons: list[str] = []
        disqualifiers: list[str] = []
        signals: dict[str, float] = {}

        # 1. Strong CNPJ validation & HQ/Branch separation
        cnpj_a = normalize_cnpj_parts(a.cnpj)
        cnpj_b = normalize_cnpj_parts(b.cnpj)
        if cnpj_a and cnpj_b:
            if cnpj_a.cnpj14 == cnpj_b.cnpj14:
                return ResolutionMatchResult(
                    decision=MatchDecision.EXACT_MATCH,
                    score=1.0,
                    signals={"cnpj_exact": 1.0},
                    reasons=["cnpj_exact_match"],
                )
            if cnpj_a.root8 == cnpj_b.root8:
                return ResolutionMatchResult(
                    decision=MatchDecision.RELATED_BRANCH,
                    score=0.85,
                    signals={"cnpj_root": 1.0},
                    reasons=["cnpj_same_root_different_branch"],
                )
            return ResolutionMatchResult(
                decision=MatchDecision.DISTINCT,
                score=0.0,
                signals={"cnpj_exact": 0.0},
                disqualifiers=["different_cnpj_root"],
            )

        # 2. Location, address, and coordinate checks
        city_a, city_b = normalize_text(a.city), normalize_text(b.city)
        state_a, state_b = normalize_text(a.state), normalize_text(b.state)
        different_state = bool(state_a and state_b and state_a != state_b)
        different_city = bool(city_a and city_b and city_a != city_b)

        addr_a = normalize_address(a.address)
        addr_b = normalize_address(b.address)
        has_addr_both = bool(addr_a.street and addr_b.street)
        street_sim = (
            fuzzy_token_sort_ratio(addr_a.street, addr_b.street) / 100.0
            if has_addr_both
            else 0.0
        )
        same_number = (
            not addr_a.number
            or not addr_b.number
            or addr_a.number == addr_b.number
        )
        address_match = bool(has_addr_both and street_sim >= 0.85 and same_number)
        address_conflict = bool(
            has_addr_both
            and (
                street_sim < 0.60
                or (addr_a.number and addr_b.number and addr_a.number != addr_b.number)
            )
        )
        if has_addr_both:
            signals["address_similarity"] = round(street_sim if same_number else 0.0, 3)

        coords_a = normalize_coordinates(a.lat, a.lon)
        coords_b = normalize_coordinates(b.lat, b.lon)
        geo_match = False
        geo_far = False
        geo_score = 0.0
        if coords_a and coords_b:
            dist_m = haversine_meters(coords_a[0], coords_a[1], coords_b[0], coords_b[1])
            if dist_m <= 150.0:
                geo_match = True
                geo_score = 1.0 if dist_m <= 100.0 else 0.85
                signals["geo_proximity"] = geo_score
            elif dist_m > 1000.0:
                geo_far = True
                signals["geo_proximity"] = 0.0

        # 3. Corporate domain match (never merge HQ and branch across different locations)
        dom_a = normalize_domain(a.website) if is_corporate_domain(a.website) else None
        dom_b = normalize_domain(b.website) if is_corporate_domain(b.website) else None
        if dom_a and dom_b and dom_a == dom_b:
            signals["domain_match"] = 1.0
            if different_city or different_state or address_conflict or geo_far:
                return ResolutionMatchResult(
                    decision=MatchDecision.RELATED_BRANCH,
                    score=0.82,
                    signals=signals,
                    reasons=["same_corporate_domain_different_location"],
                )
            return ResolutionMatchResult(
                decision=MatchDecision.EXACT_MATCH,
                score=0.95,
                signals=signals,
                reasons=["corporate_domain_match"],
            )

        # 4. Name & category normalization
        name_a = normalize_company_name(a.name)
        name_b = normalize_company_name(b.name)
        brand_sim = (
            max(
                fuzzy_token_sort_ratio(name_a.brand_core, name_b.brand_core),
                fuzzy_token_set_ratio(name_a.brand_core, name_b.brand_core),
            )
            / 100.0
        )
        core_sim = (
            max(
                fuzzy_token_sort_ratio(name_a.core, name_b.core),
                fuzzy_token_set_ratio(name_a.core, name_b.core),
            )
            / 100.0
        )
        name_sim = max(brand_sim, core_sim)
        signals["name_similarity"] = round(name_sim, 3)
        signals["brand_similarity"] = round(brand_sim, 3)

        cat_a = normalize_category(a.category or a.name)
        cat_b = normalize_category(b.category or b.name)
        same_category = bool(cat_a and cat_b and cat_a == cat_b)
        different_category = bool(cat_a and cat_b and cat_a != cat_b)
        if cat_a and cat_b:
            signals["category_match"] = 1.0 if same_category else 0.0

        # 5. Contact & social signals
        phone_a = normalize_phone(a.phone)
        phone_b = normalize_phone(b.phone)
        same_phone = bool(phone_a and phone_b and phone_a.digits == phone_b.digits)
        different_phone = bool(phone_a and phone_b and phone_a.digits != phone_b.digits)
        same_email = bool(a.email and b.email and a.email.strip().casefold() == b.email.strip().casefold())
        soc_a = {v.rstrip("/").casefold() for v in a.social_profiles.values() if v}
        soc_b = {v.rstrip("/").casefold() for v in b.social_profiles.values() if v}
        same_social = bool(soc_a & soc_b)
        has_contact_match = same_phone or same_email or same_social
        if has_contact_match:
            signals["contact_match"] = 1.0

        # 6. Hard disqualifiers for homonyms and distinct entities
        if different_state or different_city:
            disqualifiers.append("different_city_or_state")
            return ResolutionMatchResult(
                decision=MatchDecision.DISTINCT,
                score=round(min(0.35, name_sim * 0.35), 3),
                signals=signals,
                disqualifiers=disqualifiers,
            )

        if address_conflict or geo_far:
            if brand_sim >= 0.85 and has_contact_match:
                reasons.append("same_brand_contact_different_address")
                return ResolutionMatchResult(
                    decision=MatchDecision.RELATED_BRANCH,
                    score=0.78,
                    signals=signals,
                    reasons=reasons,
                )
            disqualifiers.append("different_address_or_coordinates")
            return ResolutionMatchResult(
                decision=MatchDecision.DISTINCT,
                score=round(min(0.40, name_sim * 0.40), 3),
                signals=signals,
                disqualifiers=disqualifiers,
            )

        if different_phone and not address_match and not geo_match and not same_email and not same_social:
            disqualifiers.append("different_phone_without_address_match")
            return ResolutionMatchResult(
                decision=MatchDecision.DISTINCT,
                score=round(min(0.45, name_sim * 0.45), 3),
                signals=signals,
                disqualifiers=disqualifiers,
            )

        if different_category and not has_contact_match and not address_match:
            disqualifiers.append("different_category")
            return ResolutionMatchResult(
                decision=MatchDecision.DISTINCT,
                score=round(min(0.40, name_sim * 0.40), 3),
                signals=signals,
                disqualifiers=disqualifiers,
            )

        # 7. Corroborated strong match
        corroborators = sum(1 for flag in (address_match, geo_match, has_contact_match) if flag)
        if name_sim >= 0.78 and corroborators >= 1:
            if address_match:
                reasons.append("address_match")
            if geo_match:
                reasons.append("geo_proximity_match")
            if has_contact_match:
                reasons.append("contact_match")
            if same_category:
                reasons.append("category_match")
            if brand_sim >= 0.85:
                reasons.append("brand_name_match")

            loc_score = max(1.0 if address_match else 0.0, geo_score)
            cat_score = 1.0 if same_category else (0.5 if not (cat_a and cat_b) else 0.0)
            contact_score = 1.0 if has_contact_match else 0.5
            score = round(
                min(0.98, 0.45 * name_sim + 0.35 * max(loc_score, 0.85 if has_contact_match else 0.0) + 0.12 * cat_score + 0.08 * contact_score),
                3,
            )
            if score >= 0.85:
                return ResolutionMatchResult(
                    decision=MatchDecision.STRONG_MATCH,
                    score=score,
                    signals=signals,
                    reasons=reasons,
                )

        # 8. Ambiguous matches (similar name in same city without corroborators)
        if name_sim >= 0.80:
            reasons.append("name_match_missing_corroboration")
            base_res = ResolutionMatchResult(
                decision=MatchDecision.AMBIGUOUS,
                score=round(min(0.60, name_sim * 0.60), 3),
                signals=signals,
                reasons=reasons,
            )
            if self.ambiguity_resolver is not None:
                llm_decision = self.ambiguity_resolver(a, b, base_res)
                if llm_decision == MatchDecision.STRONG_MATCH.value:
                    return ResolutionMatchResult(
                        decision=MatchDecision.STRONG_MATCH,
                        score=0.84,
                        signals=signals,
                        reasons=[*reasons, "ambiguity_resolver_confirmed"],
                    )
            return base_res

        return ResolutionMatchResult(
            decision=MatchDecision.DISTINCT,
            score=round(name_sim * 0.4, 3),
            signals=signals,
            disqualifiers=["insufficient_name_similarity"],
        )

    def _consolidate_group(
        self, members: list[EntityCandidate], decisions: list[dict[str, Any]]
    ) -> ResolvedEntity:
        canonical = max(
            members,
            key=lambda m: (
                1 if m.cnpj else 0,
                1 if is_corporate_domain(m.website) else 0,
                1 if m.address else 0,
                len(m.name),
            ),
        )
        aliases = list(dict.fromkeys(m.name for m in members if m.name))
        sources = list(dict.fromkeys(m.source for m in members if m.source))

        attrs: dict[str, FieldAttribute] = {}
        for m in members:
            method = "osm_tag" if m.source in ("openstreetmap", "google_maps_places") else "web_search"
            rel = SOURCE_RELIABILITY.get(m.source.casefold(), 0.7)
            field_map: tuple[tuple[str, Any, bool], ...] = (
                ("legal_name", m.legal_name or m.name, bool(m.legal_name and m.cnpj)),
                ("trade_name", m.trade_name or m.name, False),
                ("cnpj", m.cnpj, False),
                ("website", m.website, False),
                ("phone", m.phone, False),
                ("email", m.email, False),
                ("address", m.address, False),
                ("city", m.city, False),
                ("state", m.state, False),
                ("category", m.category, False),
                ("social_profiles", m.social_profiles or None, False),
            )
            for field_name, val, verified in field_map:
                if val is None or val == "" or val == {}:
                    continue
                ev = FieldEvidence(
                    source=m.source,
                    source_url=m.source_url,
                    method=method,
                    observed_value=val,
                    source_reliability=rel,
                )
                attrs[field_name] = merge_field_evidence(
                    attrs.get(field_name), field_name, val, ev, verified=verified
                )
            coords = normalize_coordinates(m.lat, m.lon)
            if coords is not None:
                ev = FieldEvidence(
                    source=m.source,
                    source_url=m.source_url,
                    method=method,
                    observed_value=list(coords),
                    source_reliability=rel,
                )
                attrs["coordinates"] = merge_field_evidence(
                    attrs.get("coordinates"), "coordinates", list(coords), ev
                )

        dossier = BusinessDossierAttributes(attributes=attrs).ensure_standard_fields()
        return ResolvedEntity(
            entity_id=make_id("ent"),
            canonical_name=canonical.legal_name or canonical.trade_name or canonical.name,
            aliases=aliases,
            sources=sources,
            members=members,
            field_attributes=dossier.attributes,
            match_decisions=decisions,
        )

    def resolve_batch(self, candidates: list[EntityCandidate]) -> EntityResolutionReport:
        """Group matching candidates into deduplicated entities while surfacing ambiguity and branches."""
        groups: list[tuple[list[EntityCandidate], list[dict[str, Any]]]] = []
        ambiguous_pairs: list[AmbiguousMatch] = []
        branch_links: list[BranchRelation] = []
        seen_ambiguous: set[tuple[str, str]] = set()
        seen_branches: set[tuple[str, str]] = set()

        for cand in candidates:
            matched_group_idx: int | None = None
            matched_result: ResolutionMatchResult | None = None

            for idx, (members, _) in enumerate(groups):
                best_in_group: ResolutionMatchResult | None = None
                for member in members:
                    res = self.compare(member, cand)
                    if res.decision in (MatchDecision.EXACT_MATCH, MatchDecision.STRONG_MATCH):
                        if best_in_group is None or res.score > best_in_group.score:
                            best_in_group = res
                    elif res.decision == MatchDecision.RELATED_BRANCH:
                        pair_key = tuple(sorted((member.id, cand.id)))
                        if pair_key not in seen_branches:
                            seen_branches.add(pair_key)
                            c_a = normalize_cnpj_parts(member.cnpj)
                            branch_links.append(
                                BranchRelation(
                                    candidate_a_id=member.id,
                                    candidate_b_id=cand.id,
                                    candidate_a_name=member.name,
                                    candidate_b_name=cand.name,
                                    root_cnpj=c_a.root8 if c_a else None,
                                    reasons=res.reasons,
                                )
                            )
                    elif res.decision == MatchDecision.AMBIGUOUS:
                        pair_key = tuple(sorted((member.id, cand.id)))
                        if pair_key not in seen_ambiguous:
                            seen_ambiguous.add(pair_key)
                            ambiguous_pairs.append(
                                AmbiguousMatch(
                                    candidate_a_id=member.id,
                                    candidate_b_id=cand.id,
                                    candidate_a_name=member.name,
                                    candidate_b_name=cand.name,
                                    score=res.score,
                                    reasons=res.reasons,
                                )
                            )
                if best_in_group is not None:
                    matched_group_idx = idx
                    matched_result = best_in_group
                    break

            if matched_group_idx is not None and matched_result is not None:
                groups[matched_group_idx][0].append(cand)
                groups[matched_group_idx][1].append(
                    {
                        "candidate_id": cand.id,
                        "source": cand.source,
                        "decision": matched_result.decision.value,
                        "score": matched_result.score,
                        "reasons": matched_result.reasons,
                    }
                )
            else:
                groups.append(([cand], []))

        entities = [self._consolidate_group(members, decs) for members, decs in groups]
        return EntityResolutionReport(
            entities=entities,
            ambiguous_pairs=ambiguous_pairs,
            branch_links=branch_links,
        )

    def persist_resolution(
        self,
        db: SQLiteDatabase,
        report: EntityResolutionReport,
        *,
        company_id_map: dict[str, str] | None = None,
    ) -> None:
        """Persist entity aliases and ambiguous/branch review records into SQLite."""
        now = utc_now().isoformat()
        with db.transaction() as conn:
            for entity in report.entities:
                target_company_id = (company_id_map or {}).get(entity.entity_id, entity.entity_id)
                dec_by_cand = {d["candidate_id"]: d for d in entity.match_decisions}
                for member in entity.members:
                    dec_info = dec_by_cand.get(member.id)
                    decision = dec_info["decision"] if dec_info else MatchDecision.EXACT_MATCH.value
                    score = float(dec_info["score"]) if dec_info else 1.0
                    conn.execute(
                        """INSERT INTO spector_entity_alias
                           (id, company_id, source_name, source_entity_id, alias_name, normalized_name,
                            match_decision, match_score, signals_json, created_at)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (
                            make_id("sea"),
                            target_company_id,
                            member.source,
                            member.source_entity_id,
                            member.name,
                            normalize_company_name(member.name).brand_core,
                            decision,
                            score,
                            json.dumps(dec_info or {}, ensure_ascii=False),
                            now,
                        ),
                    )
            for amb in report.ambiguous_pairs:
                conn.execute(
                    """INSERT INTO spector_entity_review
                       (id, candidate_a_json, candidate_b_json, decision, score, reasons_json, status, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, 'pending', ?)""",
                    (
                        make_id("ser"),
                        json.dumps({"id": amb.candidate_a_id, "name": amb.candidate_a_name}, ensure_ascii=False),
                        json.dumps({"id": amb.candidate_b_id, "name": amb.candidate_b_name}, ensure_ascii=False),
                        MatchDecision.AMBIGUOUS.value,
                        amb.score,
                        json.dumps(amb.reasons, ensure_ascii=False),
                        now,
                    ),
                )
            for branch in report.branch_links:
                conn.execute(
                    """INSERT INTO spector_entity_review
                       (id, candidate_a_json, candidate_b_json, decision, score, reasons_json, status, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, 'pending', ?)""",
                    (
                        make_id("ser"),
                        json.dumps({"id": branch.candidate_a_id, "name": branch.candidate_a_name, "root_cnpj": branch.root_cnpj}, ensure_ascii=False),
                        json.dumps({"id": branch.candidate_b_id, "name": branch.candidate_b_name, "root_cnpj": branch.root_cnpj}, ensure_ascii=False),
                        MatchDecision.RELATED_BRANCH.value,
                        0.85,
                        json.dumps(branch.reasons, ensure_ascii=False),
                        now,
                    ),
                )
