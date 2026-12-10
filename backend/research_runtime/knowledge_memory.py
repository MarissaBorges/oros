"""Knowledge Memory — memória persistente de pesquisas do O.R.O.S.

Armazena pesquisas, fontes e afirmações no Qdrant (indexação vetorial) e no
Vault (checkpoints SHA-256), permitindo reuso em investigações futuras,
detecção de informações desatualizadas e identificação de lacunas de conhecimento.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

try:
    from qdrant_client import QdrantClient  # type: ignore
    from qdrant_client.http import models as qdrant_models  # type: ignore

    _HAS_QDRANT = True
except Exception:  # pragma: no cover - dependência opcional
    QdrantClient = None  # type: ignore
    qdrant_models = None  # type: ignore
    _HAS_QDRANT = False


@dataclass
class ResearchRecord:
    """Registro persistente de uma pesquisa."""

    id: str
    query: str
    sources: list[dict[str, Any]]
    evidence_graph: dict[str, Any]
    created_at: str
    expires_at: str | None = None
    vault_path: str | None = None
    sha256: str | None = None


class KnowledgeMemory:
    """Memória persistente de pesquisas (Qdrant + Vault)."""

    def __init__(
        self,
        *,
        qdrant_url: str = "http://127.0.0.1:6333",
        collection: str = "oros_research",
        vault_root=None,
        ttl_days: int = 30,
    ) -> None:
        self.qdrant_url = qdrant_url
        self.collection = collection
        self.vault_root = vault_root
        self.ttl_days = ttl_days
        self._client = None
        self._available = False

    def _ensure_client(self):
        if self._client is None and _HAS_QDRANT:
            try:
                self._client = QdrantClient(url=self.qdrant_url, timeout=10)
                self._available = True
                self._ensure_collection()
            except Exception:  # pragma: no cover - Qdrant indisponível
                self._available = False
        return self._client

    def _ensure_collection(self) -> None:
        if not self._available or qdrant_models is None:
            return
        client = self._client
        try:
            client.get_collection(collection_name=self.collection)
        except Exception:
            client.create_collection(
                collection_name=self.collection,
                vectors_config=qdrant_models.VectorParams(
                    size=1024, distance=qdrant_models.Distance.COSINE
                ),
            )

    def is_available(self) -> bool:
        self._ensure_client()
        return self._available

    def store(self, record: ResearchRecord) -> str:
        """Armazena um registro de pesquisa no Qdrant e opcionalmente no Vault."""
        # Vetor simples (hash-based fallback se não houver embeddings)
        vector = self._query_vector(record.query)

        payload = {
            "id": record.id,
            "query": record.query,
            "sources": record.sources,
            "evidence_graph": record.evidence_graph,
            "created_at": record.created_at,
            "expires_at": record.expires_at,
            "vault_path": record.vault_path,
            "sha256": record.sha256,
        }

        if self.is_available():
            client = self._client
            client.upsert(
                collection_name=self.collection,
                points=[
                    qdrant_models.PointStruct(
                        id=record.id,
                        vector=vector,
                        payload=payload,
                    )
                ],
            )

        # Vault checkpoint (opcional)
        if self.vault_root is not None and record.sha256:
            try:
                self._save_vault_checkpoint(record)
            except Exception:  # pragma: no cover - Vault indisponível
                pass

        return record.id

    def _query_vector(self, text: str) -> list[float]:
        """Vetor determinístico baseado em hash (fallback sem embeddings)."""
        # Sem sentence-transformers instalado: usa hash para um vetor fixo de 1024
        import struct

        h = hashlib.sha256(text.encode("utf-8")).digest()
        vector = []
        for i in range(0, len(h), 4):
            chunk = h[i : i + 4]
            val = struct.unpack("<f", chunk)[0] if len(chunk) == 4 else 0.0
            vector.append(max(-1.0, min(1.0, val)))
        # Ajusta para 1024 dims
        while len(vector) < 1024:
            vector.extend(vector[: 1024 - len(vector)])
        return vector[:1024]

    def _save_vault_checkpoint(self, record: ResearchRecord) -> None:
        """Salva checkpoint SHA-256 da pesquisa no Vault."""
        from pathlib import Path

        root = Path(self.vault_root)
        folder = root / "05 Recursos" / "OROS" / "Pesquisas"
        folder.mkdir(parents=True, exist_ok=True)
        safe_name = re.sub(r"[^A-Za-z0-9À-ÿ]+", "-", record.query).strip("-")[:80] or "Pesquisa"
        from datetime import datetime

        now = datetime.now()
        path = folder / f"{now.strftime('%Y-%m-%d')}-{safe_name}.md"
        lines = [
            f"# Pesquisa: {record.query}",
            "",
            f"Gerado pelo OROS Research Runtime em {now.isoformat(timespec='minutes')}",
            "",
            f"SHA-256: {record.sha256}",
            "",
            "## Fontes",
            "",
        ]
        for src in record.sources:
            lines.append(f"- [{src.get('title','')}] {src.get('url','')}")
            lines.append(f"  - {src.get('snippet','')[:300]}")
        path.write_text("\n".join(lines), encoding="utf-8")
        record.vault_path = str(path.relative_to(root))

    def search_previous(
        self, query: str, limit: int = 5, *, min_confidence: float = 0.0
    ) -> list[ResearchRecord]:
        """Busca pesquisas anteriores similares no Qdrant."""
        if not self.is_available():
            return []
        vector = self._query_vector(query)
        client = self._client
        try:
            results = client.search(
                collection_name=self.collection,
                query_vector=vector,
                limit=limit,
                with_payload=True,
            )
        except Exception:  # pragma: no cover - Qdrant indisponível
            return []

        records: list[ResearchRecord] = []
        now = datetime.now(timezone.utc)
        for pt in results:
            payload = pt.payload or {}
            expires_at = payload.get("expires_at")
            if expires_at:
                try:
                    exp = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
                    if exp <= now:
                        continue  # expirado
                except Exception:
                    pass
            records.append(
                ResearchRecord(
                    id=str(payload.get("id", "")),
                    query=str(payload.get("query", "")),
                    sources=payload.get("sources", []),
                    evidence_graph=payload.get("evidence_graph", {}),
                    created_at=str(payload.get("created_at", "")),
                    expires_at=payload.get("expires_at"),
                    vault_path=payload.get("vault_path"),
                    sha256=payload.get("sha256"),
                )
            )
        return records

    def detect_stale(self, max_age_days: int = 90) -> list[dict[str, Any]]:
        """Detecta pesquisas cujas informações podem estar desatualizadas."""
        if not self.is_available():
            return []
        # Implementação simplificada: lista registros expirados ou antigos
        client = self._client
        try:
            all_pts = client.scroll(
                collection_name=self.collection, limit=100, with_payload=True
            )[0]
        except Exception:
            return []

        stale = []
        now = datetime.now(timezone.utc)
        for pt in all_pts:
            payload = pt.payload or {}
            created_at = payload.get("created_at")
            if not created_at:
                continue
            try:
                cdate = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
                age = (now - cdate).days
                if age > max_age_days:
                    stale.append(
                        {
                            "id": str(payload.get("id", "")),
                            "query": str(payload.get("query", "")),
                            "age_days": age,
                            "vault_path": payload.get("vault_path"),
                        }
                    )
            except Exception:
                continue
        return stale

    def identify_gaps(self, query: str) -> list[str]:
        """Identifica lacunas: termos da consulta não cobertos por pesquisas anteriores."""
        previous = self.search_previous(query, limit=10)
        if not previous:
            return [query]  # nada coberto ainda
        # Retorna termos não encontrados em pesquisas prévias (heurística simples)
        terms = [t for t in re.split(r"\s+", query.lower()) if len(t) > 3]
        covered = " ".join(
            (p.query + " " + " ".join(s.get("snippet", "") for s in p.sources)).lower()
            for p in previous
        )
        gaps = [t for t in terms if t not in covered]
        return gaps[:5]


import re  # noqa: E402  (usado em _save_vault_checkpoint e identify_gaps)


__all__ = ["KnowledgeMemory", "ResearchRecord"]
