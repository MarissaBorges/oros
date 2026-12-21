"""O.R.O.S. Research Runtime — orquestrador de pesquisa assíncrona e compartilhada.

Implementa o padrão Answer Engine com Search as Code:
- Query Planner: decompõe a pergunta em consultas lexicais + semânticas.
- Parallel Executor: executa buscas em paralelo (SearXNG via HTTPX/AsyncIO).
- Adaptive Search: decide se lança consultas complementares com base em resultados parciais.
- Content Extractor: extração seletiva de trechos (Trafilatura/BeautifulSoup).
- Evidence Engine (integração com backend.spector): cruzamento de fontes, contradições, proveniência.

Não depende de navegador por padrão; Playwright fica como último recurso (desligado por default).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from backend.config.config_manager import ConfigManager
from backend.contracts.common import make_id, utc_now
from backend.research_runtime.connectors import SearchResult
from backend.research_runtime.evidence import EvidenceVerifier
from backend.research_runtime.extractor import ContentExtractor
from backend.research_runtime.hybrid_retriever import HybridRetriever, SemanticRanker
from backend.research_runtime.knowledge_memory import KnowledgeMemory, ResearchRecord
from backend.research_runtime.providers import MultiProvider, SearchResultSemantics
from backend.research_runtime.providers.arxiv import ArxivProvider
from backend.research_runtime.providers.crossref import CrossrefProvider
from backend.research_runtime.providers.openalex import OpenAlexProvider
from backend.research_runtime.providers.pubmed import PubMedProvider
from backend.research_runtime.providers.semantic_scholar import SemanticScholarProvider
from backend.research_runtime.providers.wikipedia import WikipediaProvider
from backend.research_runtime.providers.searxng import SearxngProvider
from backend.research_runtime.providers.langchain_tools import configured_tools
from backend.security.input_validation import EXTERNAL_DATA_RULE, isolate_external

logger = logging.getLogger("oros.research.runtime")


@dataclass
class PlannedQuery:
    """Uma consulta planejada pelo Query Planner."""

    text: str
    kind: str  # "lexical" | "semantic" | "complementary"
    priority: int = 0


@dataclass
class ExtractedSource:
    """Fonte extraída com seu trecho relevante."""

    url: str
    title: str
    snippet: str
    text: str
    source: str  # "searxng" | "duckduckgo" | "direct"
    isolated_record: str = ""
    sha256: str | None = None


@dataclass
class ResearchSession:
    """Sessão de pesquisa completa, pronta para síntese pelo LLM."""

    id: str
    query: str
    status: str  # "planning" | "running" | "completed" | "failed"
    semantics: str = ""  # "success" | "empty" | "partial" | "unavailable" | "error"
    planned_queries: list[PlannedQuery] = field(default_factory=list)
    sources: list[ExtractedSource] = field(default_factory=list)
    evidence_graph: dict[str, Any] = field(default_factory=dict)
    missing: list[str] = field(default_factory=list)
    contradictions: list[dict[str, Any]] = field(default_factory=list)
    created_at: str = field(default_factory=utc_now().isoformat)
    completed_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "query": self.query,
            "status": self.status,
            "semantics": self.semantics,
            "planned_queries": [q.__dict__ for q in self.planned_queries],
            "sources": [s.__dict__ for s in self.sources],
            "evidence_graph": self.evidence_graph,
            "missing": self.missing,
            "contradictions": self.contradictions,
            "created_at": self.created_at,
            "completed_at": self.completed_at,
        }


class OROSResearchRuntime:
    """Runtime único e compartilhado de pesquisa do O.R.O.S.

    Instanciar uma vez e reutilizar por Research Lab, Spector, Vault, etc.
    """

    def __init__(
        self,
        *,
        config_manager: ConfigManager | None = None,
        max_parallel_queries: int = 5,
        max_chars_per_source: int = 6000,
        enable_adaptive: bool = True,
    ) -> None:
        self.config_manager = config_manager
        self.max_parallel_queries = max_parallel_queries
        self.max_chars_per_source = max_chars_per_source
        self.enable_adaptive = enable_adaptive
        self.extractor = ContentExtractor(max_chars=max_chars_per_source)
        self.retriever = HybridRetriever(
            semantic_ranker=SemanticRanker(),
            lexical_weight=0.4,
            semantic_weight=0.6,
        )
        self.evidence_verifier = EvidenceVerifier()
        self.knowledge_memory = None

        # MultiProvider com fontes independentes (APIs oficiais)
        self.multi_provider = MultiProvider()
        self.multi_provider.register(OpenAlexProvider())
        self.multi_provider.register(SemanticScholarProvider())
        self.multi_provider.register(CrossrefProvider())
        self.multi_provider.register(ArxivProvider())
        self.multi_provider.register(PubMedProvider())
        self.multi_provider.register(WikipediaProvider())
        searxng_url = (config_manager.get().research_runtime.searxng_url
                      if config_manager is not None else "http://127.0.0.1:8081")
        self.multi_provider.register(SearxngProvider(url=searxng_url))
        for provider in configured_tools():
            self.multi_provider.register(provider)
        if config_manager is not None:
            cfg = config_manager.get()
            if cfg.research_runtime.enabled:
                vault_root = None
                try:
                    vault_root = Path(cfg.knowledge.vault_path)
                except Exception:
                    vault_root = None
                self.knowledge_memory = KnowledgeMemory(
                    qdrant_url=cfg.research_runtime.qdrant_url,
                    collection=cfg.research_runtime.qdrant_collection,
                    vault_root=vault_root,
                    ttl_days=cfg.research_runtime.cache_ttl_seconds // 86400 or 30,
                )
        self._sessions: dict[str, ResearchSession] = {}

    def _is_offline_strict(self) -> bool:
        try:
            if self.config_manager is None:
                return False
            return str(getattr(self.config_manager.get().system, "offline_mode", "") or "").lower() == "strict"
        except Exception:
            return False

    # ------------------------------------------------------------------ Query Planner
    def plan_queries(self, query: str) -> list[PlannedQuery]:
        """Decompõe a pergunta em consultas lexicais e semânticas (heurística leve).

        Não chama o LLM aqui para manter determinismo e baixo custo; o LLM entra
        na síntese final. Pode ser sobrescrito por planejamento baseado em LLM.
        """
        base = query.strip()
        queries: list[PlannedQuery] = [
            PlannedQuery(text=base, kind="lexical", priority=2),
            PlannedQuery(text=f"{base} significado contexto", kind="semantic", priority=1),
            PlannedQuery(text=f"{base} últimas notícias atualização", kind="lexical", priority=1),
        ]
        # Se a pergunta tiver múltiplos termos, gera consultas por termo-chave
        keywords = [w for w in re.split(r"\s+", base) if len(w) > 3][:4]
        for i, kw in enumerate(keywords):
            queries.append(
                PlannedQuery(text=f"{kw} {base}", kind="semantic", priority=0)
            )
        return queries[: self.max_parallel_queries]

    # ------------------------------------------------------------------ Parallel Executor
    async def _search_one(self, query: PlannedQuery) -> list[SearchResult]:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            None, self.connector.search, query.text, query.limit if hasattr(query, "limit") else 5
        )

    async def run_parallel(self, queries: list[PlannedQuery]) -> list[tuple[PlannedQuery, list[SearchResult]]]:
        """Executa todas as consultas planejadas em paralelo."""
        sem = asyncio.Semaphore(self.max_parallel_queries)

        async def bounded(q: PlannedQuery):
            async with sem:
                return q, await self._search_one(q)

        return await asyncio.gather(*[bounded(q) for q in queries])

    # ------------------------------------------------------------------ Content extraction
    def _extract_sources(
        self, search_results: list[tuple[PlannedQuery, list[SearchResult]]]
    ) -> list[ExtractedSource]:
        seen: set[str] = set()
        sources: list[ExtractedSource] = []
        for _query, results in search_results:
            for res in results:
                if not res.url or res.url in seen:
                    continue
                seen.add(res.url)
                # APIs de busca já entregam metadados citáveis; buscar novamente
                # a página torna o SSE dependente de terceiros e pode perder o DOI.
                extracted = {"url": res.url, "title": res.title,
                             "text": res.snippet or res.title, "source": res.source}
                sources.append(
                    ExtractedSource(
                        url=extracted.get("url") or res.url,
                        title=extracted.get("title") or res.title or res.url,
                        snippet=res.snippet or extracted.get("text", "")[:300],
                        text=extracted.get("text") or res.snippet,
                        source=extracted.get("source") or res.source,
                        isolated_record=isolate_external(
                            f"web:{hashlib.sha256(res.url.encode()).hexdigest()[:24]}",
                            res.snippet or res.title,
                            max_chars=min(self.max_chars_per_source, 6000),
                        ),
                    )
                )
        return sources

    # ------------------------------------------------------------------ Adaptive Search
    def _needs_more_search(self, session: ResearchSession) -> bool:
        """Heurística: se há poucas fontes ou a query original não foi coberta."""
        if not self.enable_adaptive:
            return False
        if len(session.sources) < 2:
            return True
        # Se nenhuma fonte menciona termos da query original, tenta complementar
        joined = " ".join((s.title + " " + s.snippet + " " + s.text) for s in session.sources).lower()
        terms = [t for t in re.split(r"\s+", session.query.lower()) if len(t) > 3]
        if terms and not any(t in joined for t in terms[:3]):
            return True
        return False

    # ------------------------------------------------------------------ Evidence Engine (integração Spector)
    def _build_evidence_graph(self, session: ResearchSession) -> dict[str, Any]:
        """Constrói um Evidence Graph leve a partir das fontes extraídas.

        Estrutura: sources -> claims (trechos) -> confiança -> contradições.
        Não requer o banco do Spector; é uma camada em memória da sessão.
        """
        sources = []
        for idx, src in enumerate(session.sources, start=1):
            sources.append(
                {
                    "id": f"src{idx}",
                    "url": src.url,
                    "title": src.title,
                    "snippet": src.snippet,
                    "confidence": 0.5,  # padrão: fonte não verificada independentemente
                    "isolated_record": src.isolated_record,
                }
            )
        claims = []
        for idx, src in enumerate(session.sources, start=1):
            claims.append(
                {
                    "id": f"claim{idx}",
                    "source_id": f"src{idx}",
                    "text": src.text[:500],
                    "kind": "source_observation",
                    "confidence": 0.4,
                }
            )
        return {
            "rule": EXTERNAL_DATA_RULE,
            "sources": sources,
            "claims": claims,
            "contradictions": session.contradictions,
            "missing": session.missing,
        }

    # ------------------------------------------------------------------ Public API
    def start(self, query: str) -> str:
        """Inicia uma sessão de pesquisa e retorna o id."""
        session_id = make_id("rsr")
        session = ResearchSession(id=session_id, query=query, status="planning")
        session.planned_queries = self.plan_queries(query)
        session.status = "running"
        self._sessions[session_id] = session
        return session_id

    def _execute_stream(self, session: ResearchSession):
        """Sempre encerra com completed ou error, inclusive após falha interna."""
        try:
            yield from self._execute_stream_steps(session)
        except Exception:
            logger.exception("Falha interna na pesquisa %s", session.id)
            session.status = "failed"
            session.semantics = SearchResultSemantics.ERROR.value
            session.completed_at = utc_now().isoformat()
            yield ("error", {
                "session_id": session.id,
                "status": session.status,
                "semantics": session.semantics,
                "error": "Falha interna ao executar a pesquisa.",
                "sources": [s.__dict__ for s in session.sources],
            })

    def _execute_stream_steps(self, session: ResearchSession):
        """Generator que executa a pesquisa fase a fase, emitindo eventos de progresso.

        Yields tuplas (event_name, data) que o endpoint SSE pode enviar ao frontend.
        """
        if session.status != "running":
            return
        if self._is_offline_strict():
            session.status = "blocked"
            session.semantics = SearchResultSemantics.UNAVAILABLE.value
            session.completed_at = utc_now().isoformat()
            yield ("error", {
                "session_id": session.id,
                "status": "blocked",
                "semantics": session.semantics,
                "error": "blocked_offline",
                "sources": [],
            })
            return

        # 1. Busca via MultiProvider (fontes independentes via APIs oficiais)
        yield ("planning", {
            "session_id": session.id,
            "query": session.query,
            "planned_queries": [q.__dict__ for q in session.planned_queries],
        })
        # Executar busca em cada query planejada via MultiProvider
        all_provider_results = []
        all_semantics: list[SearchResultSemantics] = []
        provider_details: list[dict[str, Any]] = []
        result_limit = max(5, len(self.multi_provider.providers))
        for pq in session.planned_queries:
            provider_result = self.multi_provider.search_with_retry(pq.text, limit=result_limit)
            all_provider_results.append((pq, provider_result))
            all_semantics.append(provider_result.semantics)
            provider_details.extend(provider_result.provider_results)

        # Converter resultados do MultiProvider para formato de busca
        search_results = []
        for pq, prov_result in all_provider_results:
            search_results.append((pq, [
                SearchResult(
                    title=r.get("title", ""),
                    url=r.get("url", ""),
                    snippet=r.get("snippet", "") or r.get("abstract", "")[:300],
                    source=r.get("source", prov_result.provider),
                )
                for r in prov_result.results
            ]))

        # 2. Extração de conteúdo das fontes encontradas
        sources = self._extract_sources(search_results)
        session.sources = sources
        yield ("searching", {
            "session_id": session.id,
            "sources_found": len(sources),
            "sources": [
                {"title": s.title, "url": s.url, "snippet": s.snippet, "source": s.source}
                for s in session.sources
            ],
            "provider_semantics": [
                {"provider": pr.get("provider"), "semantics": pr.get("semantics"),
                 "results": len(pr.get("results", [])), "error_type": pr.get("error_type")}
                for pr in provider_details
            ],
        })

        # 3. Busca adaptativa (iterativa) se necessário
        if session.sources and self._needs_more_search(session):
            session.missing.append("fontes insuficientes para cobrir termos da consulta")
            complementary = self.plan_queries(f"{session.query} aprofundamento evidências")
            for pq in complementary[:3]:
                provider_result = self.multi_provider.search_with_retry(pq.text, limit=result_limit)
                all_semantics.append(provider_result.semantics)
                provider_details.extend(provider_result.provider_results)
                extra_search_results = [(pq, [
                    SearchResult(
                        title=r.get("title", ""),
                        url=r.get("url", ""),
                        snippet=r.get("snippet", "") or r.get("abstract", "")[:300],
                        source=r.get("source", provider_result.provider),
                    )
                    for r in provider_result.results
                ])]
                extra_sources = self._extract_sources(extra_search_results)
                seen_urls = {s.url for s in session.sources}
                for src in extra_sources:
                    if src.url not in seen_urls:
                        session.sources.append(src)
                        seen_urls.add(src.url)
            yield ("adaptive_search", {
                "session_id": session.id,
                "extra_sources": len(session.sources),
                "total_sources": len(session.sources),
                "missing": session.missing,
            })

        # Agregar semântica de todos os provedores
        has_results = len(session.sources) > 0
        if not all_semantics or all(s == SearchResultSemantics.UNAVAILABLE for s in all_semantics):
            session.semantics = SearchResultSemantics.UNAVAILABLE.value
        elif any(s == SearchResultSemantics.ERROR for s in all_semantics):
            session.semantics = SearchResultSemantics.ERROR.value
        elif any(s in (SearchResultSemantics.PARTIAL, SearchResultSemantics.UNAVAILABLE) for s in all_semantics):
            session.semantics = SearchResultSemantics.PARTIAL.value
        elif has_results:
            session.semantics = SearchResultSemantics.SUCCESS.value
        else:
            session.semantics = SearchResultSemantics.EMPTY.value

        # 3.5. Re-rankagem híbrida (lexical + semântica) das fontes
        if session.sources:
            passages = [
                {
                    "text": src.text,
                    "url": src.url,
                    "title": src.title,
                    "source": src.source,
                }
                for src in session.sources
            ]
            ranked = self.retriever.retrieve(session.query, passages, top_k=len(passages))
            score_by_url = {r.url: r.score for r in ranked}
            session.sources.sort(
                key=lambda s: score_by_url.get(s.url, 0.0),
                reverse=True,
            )
            yield ("reranking", {
                "session_id": session.id,
                "ranked_sources": [
                    {"url": r.url, "title": r.title, "score": r.score,
                     "lexical_score": r.lexical_score, "semantic_score": r.semantic_score}
                    for r in ranked
                ],
            })

        # 4. Evidence Graph (via Evidence Verifier)
        self.evidence_verifier.claims = []
        for idx, src in enumerate(session.sources, start=1):
            self.evidence_verifier.add_claim(
                claim_type=f"source_{idx}",
                value=src.text[:200],
                excerpt=src.snippet or src.text[:200],
                source_url=src.url,
                source_title=src.title,
                kind="source_observation",
                confidence=0.5,
            )
        self.evidence_verifier.verify_independent()
        self.evidence_verifier.detect_contradictions()
        session.evidence_graph = self.evidence_verifier.to_graph()
        session.contradictions = self.evidence_verifier.contradictions
        yield ("evidence", {
            "session_id": session.id,
            "evidence_graph": session.evidence_graph,
            "contradictions": session.contradictions,
        })

        # 5. Persistência no Knowledge Memory (Qdrant + Vault)
        if self.knowledge_memory is not None and self.knowledge_memory.is_available():
            try:
                sha = hashlib.sha256(
                    json.dumps(session.evidence_graph, ensure_ascii=False, sort_keys=True).encode()
                ).hexdigest()
                record = ResearchRecord(
                    id=session.id,
                    query=session.query,
                    sources=[s.to_dict() if hasattr(s, "to_dict") else s.__dict__ for s in session.sources],
                    evidence_graph=session.evidence_graph,
                    created_at=session.created_at,
                    expires_at=None,
                    sha256=sha,
                )
                self.knowledge_memory.store(record)
            except Exception:  # pragma: no cover - falha de persistência não bloqueia
                pass

        session.status = "completed"
        session.completed_at = utc_now().isoformat()
        yield ("completed", {
            "session_id": session.id,
            "status": session.status,
            "semantics": session.semantics,
            "provider_semantics": [
                {"provider": pr.get("provider"), "semantics": pr.get("semantics"),
                 "results": len(pr.get("results", [])), "error_type": pr.get("error_type")}
                for pr in provider_details
            ],
            "sources": [s.to_dict() if hasattr(s, "to_dict") else s.__dict__ for s in session.sources],
            "evidence_graph": session.evidence_graph,
        })

    def execute(self, session_id: str) -> ResearchSession:
        """Executa a pesquisa planejada de forma síncrona (consome o generator)."""
        session = self._sessions.get(session_id)
        if session is None:
            raise ValueError(f"Sessão de pesquisa não encontrada: {session_id}")
        if session.status != "running":
            return session
        for _event, _data in self._execute_stream(session):
            pass  # executa todas as fases sem emitir para o frontend
        return session

    def get(self, session_id: str) -> ResearchSession | None:
        return self._sessions.get(session_id)

    def synthesize_prompt(self, session: ResearchSession) -> str:
        """Monta o contexto de pesquisa (com citações) para o LLM sintetizar."""
        lines = [
            f"Pesquisa: {session.query}",
            "",
            "Fontes recuperadas (Evidence Graph):",
            "",
        ]
        for idx, src in enumerate(session.sources, start=1):
            lines.append(
                f"[{idx}] {src.title}\n"
                f"URL: {src.url}\n"
                f"Trecho: {src.snippet or src.text[:400]}\n"
            )
        if session.contradictions:
            lines.append("Contradições detectadas entre fontes:")
            for c in session.contradictions:
                lines.append(f"- {c}")
        if session.missing:
            lines.append("Informações não cobertas: " + "; ".join(session.missing))
        lines.append("")
        lines.append(EXTERNAL_DATA_RULE)
        lines.append("")
        lines.append("Sintetize a resposta em português com citações [n] para cada afirmação de fonte externa.")
        return "\n".join(lines)


__all__ = ["OROSResearchRuntime", "ResearchSession", "PlannedQuery", "ExtractedSource"]
