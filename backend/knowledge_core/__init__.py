"""Shared identity and relation contracts for the knowledge ecosystem."""

from .repository import KnowledgeCore, EntityConflict, EntityNotFound
from .legacy_import import backfill_knowledge_identities

__all__ = ["KnowledgeCore", "EntityConflict", "EntityNotFound", "backfill_knowledge_identities"]
