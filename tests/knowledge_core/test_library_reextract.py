"""A failed page-level OCR retry must retain previously searchable text."""

from __future__ import annotations

import os
from uuid import uuid4

import pytest

from backend.knowledge_core import KnowledgeCore, LibraryService
from tests.knowledge_core.test_knowledge_library import _minimal_pdf


def test_failed_page_retry_preserves_previous_text(tmp_path, monkeypatch):
    dsn = os.getenv("OROS_TEST_PG_DSN", "")
    if "dbname=oros_oke_f1" not in dsn:
        pytest.skip("isolated OKE PostgreSQL required")
    core = KnowledgeCore(dsn)
    core.migrate()
    library = LibraryService(core, tmp_path / "stored")
    token = f"Retry{uuid4().hex}"
    source = tmp_path / "lesson.pdf"
    _minimal_pdf(source, token)
    doc = library.import_file(source)
    assert library.extract(doc["entity_id"])["extraction_status"] == "ready"
    assert any(hit["entity_id"] == doc["entity_id"] for hit in library.search(token))
    monkeypatch.setattr(library, "_pdf_sections", lambda *_args, **_kwargs: (
        [("page:1", 1, "")], {"failed_pages": [1], "method": "none", "pages_processed": 1}))
    retry = library.extract(doc["entity_id"], ocr=True, language="eng")
    assert retry["extraction_status"] == "needs_ocr"
    assert any(hit["entity_id"] == doc["entity_id"] for hit in library.search(token))
