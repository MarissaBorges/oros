"""Editable, versioned service knowledge base for commercial use."""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from .models import Service, ServiceVersion
from .repository import SpectorRepository


class ServiceNotFound(ValueError):
    pass


class ServiceConflict(ValueError):
    pass


SERVICE_FIELDS = set(Service.model_fields) - {"id", "created_at", "updated_at"}
LIST_FIELDS = {
    "problems_solved", "benefits", "deliverables", "requirements", "limitations",
    "case_studies", "sales_arguments", "objections", "responses_to_objections", "keywords",
}
SEARCH_COLUMNS = (
    "name", "slug", "short_description", "full_description", "category", "target_market",
    "ideal_customer_profile", "problems_solved_json", "benefits_json", "deliverables_json",
    "requirements_json", "limitations_json", "case_studies_json", "sales_arguments_json",
    "objections_json", "responses_to_objections_json", "keywords_json",
)


class ServiceCatalog:
    def __init__(self, repository: SpectorRepository) -> None:
        self.repository = repository

    @staticmethod
    def _validate_content(data: dict[str, Any]) -> dict[str, Any]:
        unknown = set(data) - SERVICE_FIELDS
        if unknown:
            raise ValueError(f"Unknown service fields: {', '.join(sorted(unknown))}")
        for key in LIST_FIELDS & data.keys():
            values = data[key]
            if not isinstance(values, list) or any(not isinstance(item, str) or not item.strip() for item in values):
                raise ValueError(f"{key} must be a list of nonempty text items")
            data[key] = [item.strip() for item in values]
        for key in ("name", "slug", "short_description", "full_description"):
            if key in data and isinstance(data[key], str):
                data[key] = data[key].strip()
        if data.get("status") == "active":
            required = ("short_description", "full_description", "problems_solved", "benefits", "deliverables")
            missing = [key for key in required if not data.get(key)]
            if missing:
                raise ValueError(f"Active service requires: {', '.join(missing)}")
        return data

    def create(self, payload: dict[str, Any]) -> Service:
        if "slug" not in payload and isinstance(payload.get("name"), str):
            name = unicodedata.normalize("NFKD", payload["name"])
            slug = re.sub(r"[^a-z0-9]+", "-", name.encode("ascii", "ignore").decode().lower()).strip("-")
            payload = {**payload, "slug": slug}
        if payload.get("status") == "archived":
            raise ValueError("Archive an existing service instead")
        service = Service.model_validate(self._validate_content(dict(payload)))
        return self.repository.save(service)

    def get(self, service_id: str) -> Service:
        service = self.repository.get(Service, service_id)
        if service is None:
            raise ServiceNotFound("Service not found")
        return service

    def update(self, service_id: str, payload: dict[str, Any], *, expected_version: int) -> Service:
        current = self.get(service_id)
        if current.status == "archived":
            raise ValueError("Archived services cannot be edited")
        merged = current.model_dump(mode="json")
        merged.update(self._validate_content(dict(payload)))
        self._validate_content({key: merged[key] for key in SERVICE_FIELDS})
        updated = Service.model_validate(merged)
        try:
            return self.repository.save(updated, expected_version=expected_version)
        except ValueError as exc:
            if str(exc) == "Service version conflict":
                raise ServiceConflict(str(exc)) from exc
            raise

    def archive(self, service_id: str, *, expected_version: int) -> Service:
        current = self.get(service_id)
        if current.status == "archived":
            raise ValueError("Service already archived")
        return self.update(service_id, {"status": "archived"}, expected_version=expected_version)

    def versions(self, service_id: str) -> list[ServiceVersion]:
        self.get(service_id)
        versions = self.repository.list(ServiceVersion, parent_field="service_id", parent_id=service_id, limit=1000)
        return sorted(versions, key=lambda version: version.version, reverse=True)

    def search(self, query: str = "", *, campaign_id: str | None = None, include_archived: bool = False,
               limit: int = 100) -> list[Service]:
        if not 1 <= limit <= 1000:
            raise ValueError("Invalid search limit")
        if len(query) > 200:
            raise ValueError("Search query too long")
        clauses = []
        params: list[Any] = []
        if not include_archived:
            clauses.append("s.status != 'archived'")
        if campaign_id:
            clauses.append("EXISTS (SELECT 1 FROM spector_campaign_service cs WHERE cs.service_id=s.id AND cs.campaign_id=?)")
            params.append(campaign_id)
        if query.strip():
            pattern = "%" + query.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            clauses.append("(" + " OR ".join(f"s.{column} LIKE ? ESCAPE '\\'" for column in SEARCH_COLUMNS) + ")")
            params.extend([pattern] * len(SEARCH_COLUMNS))
        where = "WHERE " + " AND ".join(clauses) if clauses else ""
        with self.repository.db.connect() as conn:
            rows = conn.execute(f"SELECT s.id FROM spector_service s {where} ORDER BY s.updated_at DESC,s.id LIMIT ?",
                                (*params, limit)).fetchall()
            return [service for row in rows
                    if (service := self.repository._get_in_conn(conn, Service, row["id"])) is not None]
