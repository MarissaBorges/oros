"""Shared identity and relation contracts for the knowledge ecosystem."""

from .repository import KnowledgeCore, EntityConflict, EntityNotFound
from .legacy_import import backfill_knowledge_identities
from .notes import NoteService, NoteConflict
from .library import LibraryService
from .vault_index import VaultIndex, VaultConflict

__all__ = [
    "KnowledgeCore", "EntityConflict", "EntityNotFound", "backfill_knowledge_identities",
    "NoteService", "NoteConflict",
    "LibraryService", "VaultIndex", "VaultConflict",
]
