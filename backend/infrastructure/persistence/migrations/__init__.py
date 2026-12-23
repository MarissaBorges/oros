"""Ordered SQLite migrations registry."""

from __future__ import annotations

from .v001_initial_foundation import MIGRATION_V001
from .v002_approvals import MIGRATION_V002
from .v003_evolution_changes import MIGRATION_V003
from .v004_knowledge_foundation import MIGRATION_V004
from .v005_model_usage import MIGRATION_V005
from .v006_spector_foundation import MIGRATION_V006
from .v007_spector_discovery import MIGRATION_V007
from .v008_spector_research import MIGRATION_V008
from .v009_spector_problem_assessment import MIGRATION_V009
from .v010_spector_matching_qualification import MIGRATION_V010
from .v011_spector_sales_strategy import MIGRATION_V011
from .v012_spector_opportunity_workflow import MIGRATION_V012
from .v013_spector_send_approvals import MIGRATION_V013
from .v014_spector_channels import MIGRATION_V014
from .v015_spector_conversations import MIGRATION_V015
from .v016_spector_outreach_policies import MIGRATION_V016
from .v017_spector_observability import MIGRATION_V017
from .v018_spector_security_privacy import MIGRATION_V018
from .v019_credentials import MIGRATION_V019
from .v020_intelligence_providers import MIGRATION_V020
from .v021_added_providers import MIGRATION_V021
from .v022_provider_instances import MIGRATION_V022
from .v023_spector_company_enrichment import MIGRATION_V023
from .v024_spector_website_reviews import MIGRATION_V024
from .v025_spector_business_evidence import MIGRATION_V025
from .v026_spector_google_places_quota import MIGRATION_V026
from .v027_observability_traces import MIGRATION_V027
from .v028_event_triggers import MIGRATION_V028
from .v029_event_execution import MIGRATION_V029
from .v030_spector_opportunity_intelligence import MIGRATION_V030

ALL_MIGRATIONS = [
    MIGRATION_V001,
    MIGRATION_V002,
    MIGRATION_V003,
    MIGRATION_V004,
    MIGRATION_V005,
    MIGRATION_V006,
    MIGRATION_V007,
    MIGRATION_V008,
    MIGRATION_V009,
    MIGRATION_V010,
    MIGRATION_V011,
    MIGRATION_V012,
    MIGRATION_V013,
    MIGRATION_V014,
    MIGRATION_V015,
    MIGRATION_V016,
    MIGRATION_V017,
    MIGRATION_V018,
    MIGRATION_V019,
    MIGRATION_V020,
    MIGRATION_V021,
    MIGRATION_V022,
    MIGRATION_V023,
    MIGRATION_V024,
    MIGRATION_V025,
    MIGRATION_V026,
    MIGRATION_V027,
    MIGRATION_V028,
    MIGRATION_V029,
    MIGRATION_V030,
]

__all__ = [
    "ALL_MIGRATIONS",
    "MIGRATION_V001",
    "MIGRATION_V002",
    "MIGRATION_V003",
    "MIGRATION_V004",
    "MIGRATION_V005",
    "MIGRATION_V006",
    "MIGRATION_V007",
    "MIGRATION_V008",
    "MIGRATION_V009",
    "MIGRATION_V010",
    "MIGRATION_V011",
    "MIGRATION_V012",
    "MIGRATION_V013",
    "MIGRATION_V014",
    "MIGRATION_V015",
    "MIGRATION_V016",
    "MIGRATION_V017",
    "MIGRATION_V018",
    "MIGRATION_V019",
    "MIGRATION_V020",
    "MIGRATION_V021",
    "MIGRATION_V022",
    "MIGRATION_V023",
    "MIGRATION_V024",
    "MIGRATION_V025",
    "MIGRATION_V026",
    "MIGRATION_V030",
]
