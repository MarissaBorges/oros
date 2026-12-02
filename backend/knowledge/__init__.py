"""Knowledge Mode, context economy, selective retrieval, and verifiable vault operations."""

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
from .vault_manager import VaultManager, VaultOperationResult

__all__ = [
    "CitedFact",
    "ContextBundle",
    "KnowledgeContextManager",
    "KnowledgeRetriever",
    "ResearchMode",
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
