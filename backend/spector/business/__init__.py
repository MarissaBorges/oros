"""Unified evidence semantics, normalization, and entity resolution for SPECTOR BI."""

from .entity_resolution import (
    AmbiguousMatch,
    BranchRelation,
    EntityCandidate,
    EntityResolutionReport,
    EntityResolver,
    MatchDecision,
    ResolutionMatchResult,
    ResolvedEntity,
)
from .evidence import (
    METHOD_WEIGHTS,
    SOURCE_RELIABILITY,
    build_attributes_from_company,
    compute_confidence,
    confirm_absence,
    filter_persistable_attributes,
    is_source_persistable,
    merge_field_evidence,
    record_not_found,
    record_unavailable,
)
from .opportunity import (
    CommercialOpportunity,
    OpportunityAssessment,
    OpportunityEngine,
    OpportunityType,
    apply_semantic_safety_rules,
)
from .schemas import (
    STANDARD_COMPANY_FIELDS,
    BusinessDossierAttributes,
    FieldAttribute,
    FieldConflict,
    FieldEvidence,
    FieldStatus,
)

from .scoring import (
    LeadScoreResult,
    LeadScoringEngine,
    LeadScoringWeights,
    ScoreFactorBreakdown,
)

__all__ = [
    "METHOD_WEIGHTS",
    "SOURCE_RELIABILITY",
    "STANDARD_COMPANY_FIELDS",
    "AmbiguousMatch",
    "BranchRelation",
    "BusinessDossierAttributes",
    "CommercialOpportunity",
    "EntityCandidate",
    "EntityResolutionReport",
    "EntityResolver",
    "FieldAttribute",
    "FieldConflict",
    "FieldEvidence",
    "FieldStatus",
    "LeadScoreResult",
    "LeadScoringEngine",
    "LeadScoringWeights",
    "MatchDecision",
    "OpportunityAssessment",
    "OpportunityEngine",
    "OpportunityType",
    "ResolutionMatchResult",
    "ResolvedEntity",
    "ScoreFactorBreakdown",
    "apply_semantic_safety_rules",
    "build_attributes_from_company",
    "compute_confidence",
    "confirm_absence",
    "filter_persistable_attributes",
    "is_source_persistable",
    "merge_field_evidence",
    "record_not_found",
    "record_unavailable",
]
