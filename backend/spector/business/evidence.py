"""Deterministic evidence merging, confidence scoring, and license-safe persistence."""

from __future__ import annotations

import json
import unicodedata
from typing import TYPE_CHECKING, Any, Callable

from backend.contracts.common import utc_now

from .schemas import (
    BusinessDossierAttributes,
    FieldAttribute,
    FieldConflict,
    FieldEvidence,
    FieldStatus,
)

if TYPE_CHECKING:
    from backend.spector.models import Company

SOURCE_RELIABILITY: dict[str, float] = {
    "cnpj_local": 0.96,
    "bigquery_basedosdados": 0.96,
    "brasilapi": 0.95,
    "minha_receita": 0.95,
    "cnpja": 0.94,
    "cnpj_ws": 0.94,
    "receitaws": 0.92,
    "official_website": 0.92,
    "google_places": 0.88,
    "derived_intelligence": 0.88,
    "consumidor_gov": 0.86,
    "http_probe": 0.85,
    "browser_use_maps": 0.84,
    "reclame_aqui": 0.82,
    "openstreetmap": 0.78,
    "google_maps_places": 0.78,
    "linkedin": 0.78,
    "tripadvisor": 0.76,
    "app_store": 0.76,
    "trustpilot": 0.74,
    "instagram": 0.68,
    "facebook": 0.66,
    "searxng": 0.65,
    "web_search": 0.62,
    "google_maps_web": 0.62,
    "web_signals": 0.62,
    "directory": 0.50,
    "manual": 0.95,
}

METHOD_WEIGHTS: dict[str, float] = {
    "cnpj_registry": 1.0,
    "identity_match": 0.98,
    "json_ld": 0.95,
    "http_probe": 0.92,
    "deterministic_browser": 0.88,
    "derived_analysis": 0.85,
    "osm_tag": 0.85,
    "web_search": 0.75,
    "heuristic": 0.60,
    "manual_review": 1.0,
}

_NON_PERSISTABLE_SOURCES = frozenset({"google_places"})

# Multiple API mirrors sharing Receita Federal underlying data MUST NOT count as independent corroboration.
PROVENANCE_FAMILIES: dict[str, str] = {
    "cnpj_local": "receita_federal",
    "bigquery_basedosdados": "receita_federal",
    "brasilapi": "receita_federal",
    "minha_receita": "receita_federal",
    "cnpja": "receita_federal",
    "cnpj_ws": "receita_federal",
    "receitaws": "receita_federal",
}


def provenance_family_for(source: str, explicit_family: str | None = None) -> str:
    """Return canonical primary-origin family for a provider/source."""
    if explicit_family and explicit_family.strip():
        return explicit_family.strip().casefold()
    clean = (source or "").strip().casefold()
    return PROVENANCE_FAMILIES.get(clean, clean)


def summarize_evidence_provenance(evidence: list[FieldEvidence]) -> dict[str, Any]:
    """Distinguish consulted providers from independent primary origins."""
    providers = list(dict.fromkeys(e.source.strip().casefold() for e in evidence if e.source and e.source.strip()))
    origins = list(
        dict.fromkeys(
            provenance_family_for(e.source, e.provenance_family)
            for e in evidence
            if e.source and e.source.strip()
        )
    )
    rfb_providers = [p for p in providers if PROVENANCE_FAMILIES.get(p) == "receita_federal"]
    return {
        "providers_consulted": providers,
        "providers_count": len(providers),
        "independent_origins": origins,
        "independent_origins_count": len(origins),
        "registry_consistency_confirmed": len(rfb_providers) >= 2,
        "independent_corroboration": len(origins) >= 2,
    }


def _is_empty(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, (list, dict, tuple, set)):
        return len(value) == 0
    return False


def _default_normalizer(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True).casefold()
    text = str(value).strip()
    folded = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return " ".join(folded.casefold().split())


def is_source_persistable(source: str, field: str | None = None) -> bool:
    """Return False for license-restricted sources (e.g. Google Places fields except place_id)."""
    clean_source = (source or "").strip().casefold()
    if clean_source in _NON_PERSISTABLE_SOURCES:
        return field == "place_id"
    return True


def _reliability_for(evidence: FieldEvidence) -> float:
    base = SOURCE_RELIABILITY.get(evidence.source.strip().casefold())
    if base is not None:
        return base
    return evidence.source_reliability


def _method_weight_for(evidence: FieldEvidence) -> float:
    return METHOD_WEIGHTS.get(evidence.method.strip().casefold(), 0.70)


def compute_confidence(
    evidence: list[FieldEvidence],
    status: FieldStatus,
    *,
    checked_sources: list[str] | None = None,
) -> float:
    """Compute deterministic confidence from evidence quality and status (never LLM-invented)."""
    if status in (FieldStatus.NOT_SEARCHED, FieldStatus.UNAVAILABLE):
        return 0.0

    unique_checked_origins = {
        provenance_family_for(s) for s in (checked_sources or []) if s and s.strip()
    }
    if status == FieldStatus.NOT_FOUND:
        return round(min(0.45, 0.15 * max(1, len(unique_checked_origins))), 3)

    if status == FieldStatus.ABSENCE_CONFIRMED:
        if len(unique_checked_origins) < 2:
            return round(min(0.45, 0.15 * max(1, len(unique_checked_origins))), 3)
        return round(min(0.95, 0.70 + 0.08 * len(unique_checked_origins)), 3)

    best_by_origin: dict[str, float] = {}
    for ev in evidence:
        score = min(0.98, max(0.0, _reliability_for(ev) * ev.match_score * _method_weight_for(ev)))
        origin_key = provenance_family_for(ev.source, ev.provenance_family)
        if origin_key not in best_by_origin or score > best_by_origin[origin_key]:
            best_by_origin[origin_key] = score

    if not best_by_origin:
        return 0.0

    if status == FieldStatus.CONFLICTING:
        return round(max(best_by_origin.values()) * 0.4, 3)

    miss_prob = 1.0
    for score in best_by_origin.values():
        miss_prob *= 1.0 - score
    combined = 1.0 - miss_prob

    if status == FieldStatus.UNVERIFIED:
        return round(min(0.79, combined), 3)
    return round(min(0.99, combined), 3)


def _dedup_evidence(items: list[FieldEvidence]) -> list[FieldEvidence]:
    seen: set[tuple[str, str, str, str]] = set()
    result: list[FieldEvidence] = []
    for item in items:
        key = (
            item.source.strip().casefold(),
            str(item.source_url or ""),
            item.method.strip().casefold(),
            _default_normalizer(item.observed_value),
        )
        if key in seen:
            continue
        seen.add(key)
        result.append(item)
    return result


def _append_checked(checked: list[str], source: str) -> list[str]:
    clean = source.strip()
    if not clean:
        return list(checked)
    if clean in checked:
        return list(checked)
    return [*checked, clean]


def merge_field_evidence(
    existing: FieldAttribute | None,
    field: str,
    incoming_value: Any,
    evidence: FieldEvidence,
    *,
    verified: bool = False,
    normalizer: Callable[[Any], str] | None = None,
) -> FieldAttribute:
    """Merge a newly observed value into a FieldAttribute without silent overwrites."""
    norm_fn = normalizer or _default_normalizer
    now = utc_now().isoformat()
    base = existing if existing is not None else FieldAttribute(field=field)
    checked = _append_checked(base.checked_sources, evidence.source)

    eff_ev = evidence.model_copy(
        update={
            "provenance_family": provenance_family_for(evidence.source, evidence.provenance_family),
            "observed_value": incoming_value if not _is_empty(incoming_value) else evidence.observed_value,
            "persistable": evidence.persistable and is_source_persistable(evidence.source, field),
            "source_reliability": SOURCE_RELIABILITY.get(
                evidence.source.strip().casefold(), evidence.source_reliability
            ),
        }
    )

    # Empty values must never overwrite existing facts or be misclassified as absence.
    if _is_empty(incoming_value):
        return base.model_copy(update={"checked_sources": checked, "updated_at": now})

    if _is_empty(base.value):
        ev_list = _dedup_evidence([*base.evidence, eff_ev])
        distinct_origins = {provenance_family_for(e.source, e.provenance_family) for e in ev_list}
        next_status = FieldStatus.VERIFIED if (verified or len(distinct_origins) >= 2) else FieldStatus.UNVERIFIED
        conf = compute_confidence(ev_list, next_status, checked_sources=checked)
        return FieldAttribute(
            field=field,
            value=incoming_value,
            status=next_status,
            confidence=conf,
            evidence=ev_list,
            conflicts=list(base.conflicts),
            checked_sources=checked,
            updated_at=now,
        )

    existing_norm = norm_fn(base.value)
    incoming_norm = norm_fn(incoming_value)

    if existing_norm == incoming_norm:
        ev_list = _dedup_evidence([*base.evidence, eff_ev])
        distinct_origins = {provenance_family_for(e.source, e.provenance_family) for e in ev_list}
        if base.status == FieldStatus.CONFLICTING:
            next_status = FieldStatus.CONFLICTING
        elif verified or base.status == FieldStatus.VERIFIED or len(distinct_origins) >= 2:
            next_status = FieldStatus.VERIFIED
        else:
            next_status = FieldStatus.UNVERIFIED
        conf = compute_confidence(ev_list, next_status, checked_sources=checked)
        return base.model_copy(
            update={
                "status": next_status,
                "confidence": conf,
                "evidence": ev_list,
                "checked_sources": checked,
                "updated_at": now,
            }
        )

    # Divergent non-empty values: never silently overwrite; surface conflict explicitly.
    conflicts = list(base.conflicts)
    if not conflicts:
        conflicts.append(
            FieldConflict(
                value=base.value,
                normalized_value=existing_norm,
                evidence=list(base.evidence),
            )
        )

    matched_conflict = False
    for idx, conflict in enumerate(conflicts):
        c_norm = conflict.normalized_value or norm_fn(conflict.value)
        if c_norm == incoming_norm:
            conflicts[idx] = conflict.model_copy(
                update={"evidence": _dedup_evidence([*conflict.evidence, eff_ev])}
            )
            matched_conflict = True
            break
    if not matched_conflict:
        conflicts.append(
            FieldConflict(
                value=incoming_value,
                normalized_value=incoming_norm,
                evidence=[eff_ev],
            )
        )

    ev_list = _dedup_evidence([*base.evidence, eff_ev])
    conf = compute_confidence(ev_list, FieldStatus.CONFLICTING, checked_sources=checked)
    return base.model_copy(
        update={
            "status": FieldStatus.CONFLICTING,
            "confidence": conf,
            "evidence": ev_list,
            "conflicts": conflicts,
            "checked_sources": checked,
            "updated_at": now,
        }
    )


def record_not_found(
    existing: FieldAttribute | None,
    field: str,
    *,
    source: str,
    method: str = "web_search",
    source_url: str | None = None,
    notes: str | None = None,
) -> FieldAttribute:
    """Record that a search in a single source returned no value without downgrading verified facts."""
    now = utc_now().isoformat()
    base = existing if existing is not None else FieldAttribute(field=field)
    checked = _append_checked(base.checked_sources, source)
    ev = FieldEvidence(
        source=source,
        source_url=source_url,
        method=method,
        observed_value=None,
        match_score=0.0,
        source_reliability=SOURCE_RELIABILITY.get(source.strip().casefold(), 0.6),
        persistable=is_source_persistable(source, field),
        notes=notes,
    )
    ev_list = _dedup_evidence([*base.evidence, ev])

    if not _is_empty(base.value) or base.status in (
        FieldStatus.VERIFIED,
        FieldStatus.UNVERIFIED,
        FieldStatus.CONFLICTING,
    ):
        return base.model_copy(
            update={"checked_sources": checked, "evidence": ev_list, "updated_at": now}
        )

    next_status = (
        FieldStatus.ABSENCE_CONFIRMED
        if base.status == FieldStatus.ABSENCE_CONFIRMED
        else FieldStatus.NOT_FOUND
    )
    conf = compute_confidence(ev_list, next_status, checked_sources=checked)
    return base.model_copy(
        update={
            "status": next_status,
            "confidence": conf,
            "evidence": ev_list,
            "checked_sources": checked,
            "updated_at": now,
        }
    )


def record_unavailable(
    existing: FieldAttribute | None,
    field: str,
    *,
    source: str,
    method: str = "provider_error",
    notes: str | None = None,
) -> FieldAttribute:
    """Record source unavailability (never misclassified as NOT_FOUND or ABSENCE_CONFIRMED)."""
    now = utc_now().isoformat()
    base = existing if existing is not None else FieldAttribute(field=field)
    checked = _append_checked(base.checked_sources, source)
    ev = FieldEvidence(
        source=source,
        method=method,
        observed_value=None,
        match_score=0.0,
        source_reliability=SOURCE_RELIABILITY.get(source.strip().casefold(), 0.5),
        persistable=is_source_persistable(source, field),
        notes=notes or "source_unavailable",
    )
    ev_list = _dedup_evidence([*base.evidence, ev])

    if base.status in (FieldStatus.VERIFIED, FieldStatus.CONFLICTING) or (
        method != "http_probe" and (not _is_empty(base.value) or base.status == FieldStatus.UNVERIFIED)
    ):
        return base.model_copy(
            update={"checked_sources": checked, "evidence": ev_list, "updated_at": now}
        )

    return base.model_copy(
        update={
            "status": FieldStatus.UNAVAILABLE,
            "confidence": 0.0,
            "evidence": ev_list,
            "checked_sources": checked,
            "updated_at": now,
        }
    )


def confirm_absence(
    existing: FieldAttribute | None,
    field: str,
    *,
    checked_sources: list[str],
    evidence_list: list[FieldEvidence],
) -> FieldAttribute:
    """Confirm absence only when >= 2 independent sources ran without unavailability."""
    now = utc_now().isoformat()
    base = existing if existing is not None else FieldAttribute(field=field)
    merged_checked = list(base.checked_sources)
    for src in checked_sources:
        merged_checked = _append_checked(merged_checked, src)
    merged_ev = _dedup_evidence([*base.evidence, *evidence_list])

    if not _is_empty(base.value) or base.status in (
        FieldStatus.VERIFIED,
        FieldStatus.UNVERIFIED,
        FieldStatus.CONFLICTING,
    ):
        return base.model_copy(
            update={"checked_sources": merged_checked, "evidence": merged_ev, "updated_at": now}
        )

    has_unavailable = any(
        (ev.notes or "").lower().find("unavailable") >= 0 or ev.method == "provider_error"
        for ev in merged_ev
    )
    unique_origins = {provenance_family_for(s) for s in merged_checked if s and s.strip()}

    if has_unavailable:
        return base.model_copy(
            update={
                "status": FieldStatus.UNAVAILABLE,
                "confidence": 0.0,
                "evidence": merged_ev,
                "checked_sources": merged_checked,
                "updated_at": now,
            }
        )

    next_status = FieldStatus.ABSENCE_CONFIRMED if len(unique_origins) >= 2 else FieldStatus.NOT_FOUND
    conf = compute_confidence(merged_ev, next_status, checked_sources=merged_checked)
    return base.model_copy(
        update={
            "status": next_status,
            "confidence": conf,
            "evidence": merged_ev,
            "checked_sources": merged_checked,
            "updated_at": now,
        }
    )


def filter_persistable_attributes(raw_attrs: dict[str, Any]) -> dict[str, Any]:
    """Strip non-persistable licensed source values/evidence before database persistence."""
    if not isinstance(raw_attrs, dict):
        return {}
    cleaned: dict[str, Any] = {}
    for field_name, raw_attr in raw_attrs.items():
        if not isinstance(raw_attr, dict):
            continue
        attr = FieldAttribute.model_validate({"field": field_name, **raw_attr})
        kept_evidence = [
            ev for ev in attr.evidence
            if ev.persistable and is_source_persistable(ev.source, field_name)
        ]
        had_non_persistable = len(kept_evidence) < len(attr.evidence)

        kept_conflicts: list[FieldConflict] = []
        for conflict in attr.conflicts:
            c_ev = [
                ev for ev in conflict.evidence
                if ev.persistable and is_source_persistable(ev.source, field_name)
            ]
            if c_ev:
                kept_conflicts.append(conflict.model_copy(update={"evidence": c_ev}))

        if had_non_persistable and not kept_evidence:
            reset_attr = FieldAttribute(
                field=field_name,
                value=None,
                status=FieldStatus.NOT_SEARCHED,
                confidence=0.0,
                evidence=[],
                conflicts=[],
                checked_sources=[s for s in attr.checked_sources if is_source_persistable(s, field_name)],
                updated_at=attr.updated_at,
            )
            cleaned[field_name] = reset_attr.model_dump(mode="json")
            continue

        if had_non_persistable:
            # Reconcile value and status from remaining persistable evidence.
            rebuilt = FieldAttribute(
                field=field_name,
                checked_sources=[s for s in attr.checked_sources if is_source_persistable(s, field_name)],
            )
            for ev in kept_evidence:
                if not _is_empty(ev.observed_value):
                    rebuilt = merge_field_evidence(
                        rebuilt,
                        field_name,
                        ev.observed_value,
                        ev,
                        verified=(attr.status == FieldStatus.VERIFIED and len(kept_evidence) > 0),
                    )
            if _is_empty(rebuilt.value):
                rebuilt = rebuilt.model_copy(update={"status": FieldStatus.NOT_SEARCHED, "confidence": 0.0})
            cleaned[field_name] = rebuilt.model_dump(mode="json")
        else:
            cleaned[field_name] = attr.model_copy(
                update={"evidence": kept_evidence, "conflicts": kept_conflicts}
            ).model_dump(mode="json")
    return cleaned


def build_attributes_from_company(company: Company) -> BusinessDossierAttributes:
    """Build backward-compatible FieldAttribute map from legacy flat Company records."""
    existing_raw = getattr(company, "field_attributes", None) or {}
    attrs: dict[str, FieldAttribute] = {}
    for key, val in existing_raw.items():
        if isinstance(val, dict):
            attrs[key] = FieldAttribute.model_validate({"field": key, **val})
        elif isinstance(val, FieldAttribute):
            attrs[key] = val

    legacy_verified = company.source_status == "verified" and bool(company.document_number)
    primary_source = (company.enrichment_sources[0] if company.enrichment_sources else "legacy_record")
    field_values: dict[str, tuple[Any, str]] = {
        "legal_name": (company.legal_name, "heuristic"),
        "trade_name": (company.trade_name, "heuristic"),
        "cnpj": (company.document_number, "cnpj_registry" if legacy_verified else "heuristic"),
        "website": (company.website, "http_probe" if company.website_status == "has_website" else "heuristic"),
        "phone": (company.phone, "heuristic"),
        "email": (company.email, "heuristic"),
        "address": (company.address, "heuristic"),
        "city": (company.city, "heuristic"),
        "state": (company.state, "heuristic"),
        "category": (company.maps_category or company.industry, "heuristic"),
        "cnae_main": (company.cnae_main, "cnpj_registry" if legacy_verified else "heuristic"),
        "company_size": (company.company_size, "cnpj_registry" if legacy_verified else "heuristic"),
        "legal_nature": (company.legal_nature, "cnpj_registry" if legacy_verified else "heuristic"),
        "tax_regime": (company.tax_regime, "cnpj_registry" if legacy_verified else "heuristic"),
        "share_capital": (company.share_capital, "cnpj_registry" if legacy_verified else "heuristic"),
        "registration_status": (company.registration_status, "cnpj_registry" if legacy_verified else "heuristic"),
        "founded_at": (company.founded_at, "cnpj_registry" if legacy_verified else "heuristic"),
        "partners": (company.partners, "cnpj_registry" if legacy_verified else "heuristic"),
        "social_profiles": (company.social_profiles, "heuristic"),
        "rating": (company.maps_rating, "heuristic"),
        "reviews_count": (company.maps_reviews_count, "heuristic"),
    }

    for field_name, (val, method) in field_values.items():
        if field_name in attrs:
            continue
        if _is_empty(val):
            attrs[field_name] = FieldAttribute(field=field_name, status=FieldStatus.NOT_SEARCHED, confidence=0.0)
        else:
            ev = FieldEvidence(
                source=primary_source,
                method=method,
                observed_value=val,
                source_reliability=SOURCE_RELIABILITY.get(primary_source.casefold(), 0.7),
                persistable=is_source_persistable(primary_source, field_name),
            )
            status = FieldStatus.VERIFIED if (legacy_verified or (field_name == "website" and company.website_status == "has_website")) else FieldStatus.UNVERIFIED
            attrs[field_name] = FieldAttribute(
                field=field_name,
                value=val,
                status=status,
                confidence=compute_confidence([ev], status, checked_sources=[primary_source]),
                evidence=[ev],
                checked_sources=[primary_source],
            )

    return BusinessDossierAttributes(attributes=attrs).ensure_standard_fields()
