"""Knowledge Mode, context economy, selective retrieval, session checkpoints, and verifiable vault operations."""

from .context_manager import (
    CitedFact,
    ContextBundle,
    KnowledgeContextManager,
    sanitize_source_id,
)
from .research_mode import (
    ResearchMode,
    ResearchStepResult,
    ResearchSynthesis,
    SynthesisClaim,
)
from .retrieval import (
    KnowledgeRetriever,
    RetrievedChunk,
    SourceRecord,
    extract_snippet,
    tokenize,
)
from .session_files import (
    REQUIRED_SESSION_FILES,
    CheckpointIntegrityError,
    IntegrityReport,
    RecoveredResearchState,
    ResearchDecision,
    ResearchFinding,
    ResearchHypothesis,
    ResearchSessionFiles,
    ResearchSource,
)
from .vault_manager import VaultManager, VaultOperationResult

__all__ = [
    "CheckpointIntegrityError",
    "CitedFact",
    "ContextBundle",
    "IntegrityReport",
    "KnowledgeContextManager",
    "KnowledgeRetriever",
    "REQUIRED_SESSION_FILES",
    "RecoveredResearchState",
    "ResearchDecision",
    "ResearchFinding",
    "ResearchHypothesis",
    "ResearchMode",
    "ResearchSessionFiles",
    "ResearchSource",
    "ResearchStepResult",
    "ResearchSynthesis",
    "RetrievedChunk",
    "SourceRecord",
    "SynthesisClaim",
    "VaultManager",
    "VaultOperationResult",
    "extract_snippet",
    "sanitize_source_id",
    "tokenize",
]
