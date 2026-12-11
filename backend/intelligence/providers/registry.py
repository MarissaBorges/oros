"""Registro persistente de provedores e modelos (sem roteamento paralelo)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from backend.infrastructure.persistence.database import SQLiteDatabase


@dataclass(frozen=True)
class ProviderRow:
    provider_id: str
    name: str
    type: str
    endpoint: Optional[str]
    status: str
    priority: int
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class ModelRow:
    model_id: str
    provider_id: str
    model_name: str
    runtime: str
    group_id: Optional[str]
    is_local: bool
    created_at: str


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat()


class ProviderRegistryRepository:
    """Acesso de baixo nível a provedores, modelos e grupos de roteamento."""

    def __init__(self, db: SQLiteDatabase) -> None:
        self._db = db

    # --- provedores ---

    def upsert_provider(
        self,
        *,
        provider_id: str,
        name: str,
        type: str,
        endpoint: Optional[str],
        status: str,
        priority: int,
    ) -> ProviderRow:
        now = _utc()
        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO intelligence_providers
                    (provider_id, name, type, endpoint, status, priority, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(provider_id) DO UPDATE SET
                    name=excluded.name, type=excluded.type, endpoint=excluded.endpoint,
                    status=excluded.status, priority=excluded.priority, updated_at=excluded.updated_at
                """,
                (provider_id, name, type, endpoint, status, priority, now, now),
            )
        return self.get_provider(provider_id)

    def get_provider(self, provider_id: str) -> Optional[ProviderRow]:
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT provider_id, name, type, endpoint, status, priority, created_at, updated_at "
                "FROM intelligence_providers WHERE provider_id=?",
                (provider_id,),
            ).fetchone()
        if row is None:
            return None
        data = dict(row)
        return ProviderRow(**data)

    def list_providers(self) -> list[ProviderRow]:
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT provider_id, name, type, endpoint, status, priority, created_at, updated_at "
                "FROM intelligence_providers ORDER BY priority, name"
            ).fetchall()
        return [ProviderRow(**dict(r)) for r in rows]

    # --- modelos ---

    def upsert_model(
        self,
        *,
        model_id: str,
        provider_id: str,
        model_name: str,
        runtime: str,
        group_id: Optional[str],
        is_local: bool,
    ) -> ModelRow:
        now = _utc()
        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO intelligence_models
                    (model_id, provider_id, model_name, runtime, group_id, is_local, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(model_id) DO UPDATE SET
                    provider_id=excluded.provider_id, model_name=excluded.model_name,
                    runtime=excluded.runtime, group_id=excluded.group_id,
                    is_local=excluded.is_local
                """,
                (model_id, provider_id, model_name, runtime, group_id, 1 if is_local else 0, now),
            )
        return self.get_model(model_id)

    def get_model(self, model_id: str) -> Optional[ModelRow]:
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT model_id, provider_id, model_name, runtime, group_id, is_local, created_at "
                "FROM intelligence_models WHERE model_id=?",
                (model_id,),
            ).fetchone()
        if row is None:
            return None
        data = dict(row)
        data["group_id"] = data.get("group_id")
        data["is_local"] = bool(data["is_local"])
        return ModelRow(**data)

    def list_models(self, provider_id: Optional[str] = None) -> list[ModelRow]:
        with self._db.connect() as conn:
            if provider_id:
                rows = conn.execute(
                    "SELECT model_id, provider_id, model_name, runtime, group_id, is_local, created_at "
                    "FROM intelligence_models WHERE provider_id=? ORDER BY model_name",
                    (provider_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT model_id, provider_id, model_name, runtime, group_id, is_local, created_at "
                    "FROM intelligence_models ORDER BY model_name"
                ).fetchall()
        return [ModelRow(**{**dict(r), "is_local": bool(dict(r)["is_local"])}) for r in rows]

    def list_models_by_group(self, group_id: str) -> list[ModelRow]:
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT model_id, provider_id, model_name, runtime, group_id, is_local, created_at "
                "FROM intelligence_models WHERE group_id=? ORDER BY model_name",
                (group_id,),
            ).fetchall()
        return [ModelRow(**{**dict(r), "is_local": bool(dict(r)["is_local"])}) for r in rows]

    # --- grupos de roteamento ---

    def upsert_routing_group(
        self, *, group_id: str, label: str, model_ids: list[str]
    ) -> None:
        now = _utc()
        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO intelligence_routing_groups
                    (group_id, label, model_ids, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(group_id) DO UPDATE SET
                    label=excluded.label, model_ids=excluded.model_ids, updated_at=excluded.updated_at
                """,
                (group_id, label, ",".join(model_ids), now),
            )

    def get_routing_group(self, group_id: str) -> Optional[dict]:
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT group_id, label, model_ids, updated_at "
                "FROM intelligence_routing_groups WHERE group_id=?",
                (group_id,),
            ).fetchone()
        if row is None:
            return None
        data = dict(row)
        data["model_ids"] = [m for m in data["model_ids"].split(",") if m] if data["model_ids"] else []
        return data

    def list_routing_groups(self) -> list[dict]:
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT group_id, label, model_ids, updated_at FROM intelligence_routing_groups ORDER BY group_id"
            ).fetchall()
        result = []
        for r in rows:
            data = dict(r)
            data["model_ids"] = [m for m in data["model_ids"].split(",") if m] if data["model_ids"] else []
            result.append(data)
        return result

    def set_model_group(self, model_id: str, group_id: Optional[str]) -> None:
        with self._db.transaction() as conn:
            conn.execute(
                "UPDATE intelligence_models SET group_id=? WHERE model_id=?",
                (group_id, model_id),
            )
