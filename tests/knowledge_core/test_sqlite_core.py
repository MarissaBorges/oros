"""Exercise the existing F2 contracts against SQLite in the main OROS layout."""

from pathlib import Path

import pytest

from backend.knowledge_core import KnowledgeCore
from tests.knowledge_core import test_knowledge_library as contracts
from tests.knowledge_core import test_navigation as navigation_contracts
from tests.knowledge_core import test_vault_attachments as attachment_contracts


@pytest.fixture
def core(tmp_path: Path) -> KnowledgeCore:
    service = KnowledgeCore("sqlite:///" + str(tmp_path / "oros.sqlite3"))
    assert service.migrate() == [1, 2, 3, 4, 5, 6]
    assert service.migrate() == []
    return service


def test_notes_contract(core):
    contracts.test_native_notes_versions_links_backlinks_and_search(core)


def test_vault_contract(core, tmp_path):
    contracts.test_vault_index_detects_external_change_rename_and_missing_without_writes(core, tmp_path)


def test_vault_conflict_contract(core, tmp_path):
    contracts.test_vault_write_detects_conflict_and_preserves_external_edit(core, tmp_path)


def test_library_contract(core, tmp_path):
    contracts.test_library_import_extract_search_and_reuse(core, tmp_path)


def test_library_reextraction_contract(core, tmp_path, monkeypatch):
    contracts.test_library_failed_reextraction_preserves_existing_search_sections(core, tmp_path, monkeypatch)


def test_library_archives_contract(core, tmp_path):
    contracts.test_library_extracts_docx_and_epub(core, tmp_path)


def test_navigation_contract(core, tmp_path):
    navigation_contracts.test_notes_documents_tags_and_relations_share_context(core, tmp_path)


def test_attachments_contract(core, tmp_path):
    attachment_contracts.test_attachment_scan_references_rename_and_missing(core, tmp_path)
