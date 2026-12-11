"""Provedores de busca independentes para o O.R.O.S. Research Runtime.

Cada provedor utiliza APIs oficiais (sem scraping não autorizado) e implementa:
- Timeout configurável
- Tratamento de erros próprio
- Normalização de resultados
- Health check
- Circuit breaker
- Retry com backoff exponencial
- Registro de latência e taxa de sucesso
"""

from .base import (
    SearchProvider,
    ProviderSearchResult,
    ProviderStatus,
    SearchResultSemantics,
    CircuitBreaker,
    RetryPolicy,
    ProviderMetrics,
)
from .openalex import OpenAlexProvider
from .semantic_scholar import SemanticScholarProvider
from .crossref import CrossrefProvider
from .arxiv import ArxivProvider
from .pubmed import PubMedProvider
from .wikipedia import WikipediaProvider
from .multi import MultiProvider

__all__ = [
    "SearchProvider",
    "ProviderSearchResult",
    "ProviderStatus",
    "SearchResultSemantics",
    "CircuitBreaker",
    "RetryPolicy",
    "ProviderMetrics",
    "OpenAlexProvider",
    "SemanticScholarProvider",
    "CrossrefProvider",
    "ArxivProvider",
    "PubMedProvider",
    "WikipediaProvider",
    "MultiProvider",
]
