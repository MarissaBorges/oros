"""O.R.O.S. Research Runtime — motor de respostas compartilhado (Answer Engine).

Fornece busca paralela, extração seletiva, recuperação híbrida, Evidence Graph
e síntese fundamentada, reutilizado por Research Lab, Spector, Vault e demais
módulos sem duplicar lógica de pesquisa.
"""

from .connectors import SearchConnector, SearchResult
from .evidence import EvidenceVerifier, EvidenceClaim, Contradiction
from .extractor import ContentExtractor
from .hybrid_retriever import HybridRetriever, SemanticRanker, RankedPassage
from .knowledge_memory import KnowledgeMemory, ResearchRecord
from .runtime import OROSResearchRuntime, ResearchSession, PlannedQuery, ExtractedSource

__all__ = [
    "OROSResearchRuntime",
    "ResearchSession",
    "PlannedQuery",
    "ExtractedSource",
    "SearchConnector",
    "SearchResult",
    "ContentExtractor",
    "HybridRetriever",
    "SemanticRanker",
    "RankedPassage",
    "EvidenceVerifier",
    "EvidenceClaim",
    "Contradiction",
    "KnowledgeMemory",
    "ResearchRecord",
]
