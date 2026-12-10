"""Recuperação híbrida (lexical + semântica) para o O.R.O.S. Research Runtime.

Combina:
- BM25 (recuperação lexical por palavras-chave) — sempre disponível.
- BGE-M3 embeddings + BGE Reranker (cross-encoder) — opcional, requer
  torch + sentence-transformers. Quando indisponíveis, degrada graciosamente
  para o ranqueamento lexical.

Projetado para a restrição de VRAM da GTX 1650 4 GB: os modelos de embeddings
são carregados sob demanda e podem ser executados em CPU com offload.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any


@dataclass
class RankedPassage:
    """Trecho classificado com score híbrido e proveniência."""

    text: str
    url: str
    title: str
    score: float
    lexical_score: float = 0.0
    semantic_score: float = 0.0
    source: str = ""
    rank: int = 0


def _tokenize(text: str) -> list[str]:
    return [t for t in re.split(r"[^\wÀ-ÿ]+", text.lower()) if t]


def _bm25_score(query_tokens: list[str], doc_tokens: list[str], doc_len: int,
                avgdl: float, k1: float = 1.5, b: float = 0.75) -> float:
    if not query_tokens or not doc_tokens:
        return 0.0
    tf = Counter(doc_tokens)
    score = 0.0
    n_docs = 1  # este módulo opera sobre um conjunto já recuperado (poucos docs)
    idf = math.log((n_docs + 1) / 1)  # termo presente no único doc do conjunto
    for q in query_tokens:
        if q not in tf:
            continue
        f = tf[q]
        score += idf * ((f * (k1 + 1)) / (f + k1 * (1 - b + b * doc_len / max(avgdl, 1))))
    return score


class SemanticRanker:
    """Embeddings BGE-M3 + re-ranking BGE Reranker (opcional).

    Carregamento sob demanda. Se torch/sentence-transformers não estiverem
    instalados, ``rank`` retorna scores neutros (0.5) e o híbrido recai em BM25.
    """

    def __init__(self, *, embedding_model: str = "BAAI/bge-m3",
                 reranker_model: str = "BAAI/bge-reranker-v2-m3",
                 device: str = "cpu") -> None:
        self.embedding_model = embedding_model
        self.reranker_model = reranker_model
        self.device = device
        self._embedder = None
        self._reranker = None
        self._available = self._check_available()

    def _check_available(self) -> bool:
        try:
            import sentence_transformers  # noqa: F401  (type: ignore)
            import torch  # noqa: F401  (type: ignore)
            return True
        except Exception:
            return False

    def is_available(self) -> bool:
        return self._available

    def _ensure_embedder(self):
        if self._embedder is None and self._available:
            from sentence_transformers import SentenceTransformer  # type: ignore
            self._embedder = SentenceTransformer(self.embedding_model, device=self.device)
        return self._embedder

    def _ensure_reranker(self):
        if self._reranker is None and self._available:
            from sentence_transformers import CrossEncoder  # type: ignore
            self._reranker = CrossEncoder(self.reranker_model, device=self.device)
        return self._reranker

    def rank(self, query: str, passages: list[tuple[str, str, str]]) -> list[float]:
        """Retorna score semântico (0..1) para cada (title, url, text)."""
        if not self._available or not passages:
            return [0.5] * len(passages)
        try:
            embedder = self._ensure_embedder()
            if embedder is None:
                return [0.5] * len(passages)
            texts = [query] + [t for _, _, t in passages]
            embs = embedder.encode(texts, convert_to_numpy=True, normalize_embeddings=True)
            q_emb = embs[0]
            p_embs = embs[1:]
            # similaridade do coseno (vetores já normalizados)
            scores = (p_embs @ q_emb).tolist()
            # normaliza para 0..1
            scores = [(max(0.0, min(1.0, (s + 1) / 2))) for s in scores]

            # Re-ranking com cross-encoder se houver poucos candidatos
            if len(passages) <= 10:
                reranker = self._ensure_reranker()
                if reranker is not None:
                    pairs = [(query, t) for _, _, t in passages]
                    ce_scores = reranker.predict(pairs)
                    # Mescla: 60% cross-encoder + 40% embedding
                    merged = [(0.6 * float(cs) + 0.4 * emb) for cs, emb in zip(ce_scores, scores)]
                    return [max(0.0, min(1.0, m)) for m in merged]
            return scores
        except Exception:  # pragma: no cover - falha de runtime do modelo
            return [0.5] * len(passages)


class HybridRetriever:
    """Combina BM25 (lexical) + SemanticRanker em um score híbrido."""

    def __init__(self, *, semantic_ranker: SemanticRanker | None = None,
                 lexical_weight: float = 0.4, semantic_weight: float = 0.6) -> None:
        self.semantic_ranker = semantic_ranker or SemanticRanker()
        self.lexical_weight = lexical_weight
        self.semantic_weight = semantic_weight

    def retrieve(self, query: str, passages: list[dict[str, Any]],
                 top_k: int = 5) -> list[RankedPassage]:
        """Rankear passagens e retornar as top_k.

        Cada passagem é um dict com chaves: text, url, title, source (opcional).
        """
        if not passages:
            return []

        query_tokens = _tokenize(query)
        doc_token_lists = [_tokenize(p.get("text", "") or "") for p in passages]
        doc_lens = [max(len(t), 1) for t in doc_token_lists]
        avgdl = sum(doc_lens) / max(len(doc_lens), 1)

        semantic_inputs = [(p.get("title", ""), p.get("url", ""), p.get("text", "")) for p in passages]
        semantic_scores = self.semantic_ranker.rank(query, semantic_inputs)

        ranked: list[RankedPassage] = []
        for p, sem_score, toks, dlen in zip(passages, semantic_scores, doc_token_lists, doc_lens):
            lex_score = _bm25_score(query_tokens, toks, dlen, avgdl)
            hybrid = (self.lexical_weight * lex_score) + (self.semantic_weight * sem_score)
            ranked.append(RankedPassage(
                text=p.get("text", ""),
                url=p.get("url", ""),
                title=p.get("title", ""),
                score=round(hybrid, 4),
                lexical_score=round(lex_score, 4),
                semantic_score=round(sem_score, 4),
                source=p.get("source", ""),
            ))

        ranked.sort(key=lambda r: r.score, reverse=True)
        for i, r in enumerate(ranked[:top_k], start=1):
            r.rank = i
        return ranked[:top_k]


__all__ = ["HybridRetriever", "SemanticRanker", "RankedPassage"]
