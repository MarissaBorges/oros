"""F2 integration contracts against the isolated OKE PostgreSQL database."""

from __future__ import annotations

import os
import zipfile
from pathlib import Path
from uuid import uuid4

import pytest

from backend.knowledge_core import KnowledgeCore, LibraryService, NoteConflict, NoteService, VaultConflict, VaultIndex


@pytest.fixture(scope="module")
def core() -> KnowledgeCore:
    dsn = os.getenv("OROS_TEST_PG_DSN", "")
    if "dbname=oros_oke_f1" not in dsn and os.getenv("CI"):
        pytest.fail("OROS_TEST_PG_DSN must target isolated PostgreSQL in CI (AUD-07)")
    if "dbname=oros_oke_f1" not in dsn:
        pytest.skip("F2 integration tests require isolated oros_oke_f1 PostgreSQL")
    service = KnowledgeCore(dsn)
    service.migrate()
    return service


def _minimal_pdf(path: Path, text: str) -> None:
    stream = f"BT /F1 16 Tf 72 700 Td ({text}) Tj ET".encode("ascii")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    output = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for i, body in enumerate(objects, 1):
        offsets.append(len(output))
        output.extend(f"{i} 0 obj\n".encode() + body + b"\nendobj\n")
    xref = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode())
    output.extend(f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    path.write_bytes(output)


def test_native_notes_versions_links_backlinks_and_search(core: KnowledgeCore):
    notes = NoteService(core)
    target = notes.create(f"Target {uuid4()}", "Aula de embeddings")
    source = notes.create(f"Source {uuid4()}", f"Veja [[{target['title']}]] para aprender RAG")
    assert notes.links(source["entity_id"])[0]["target_entity_id"] == target["entity_id"]
    assert notes.backlinks(target["entity_id"])[0]["source_entity_id"] == source["entity_id"]
    assert any(hit["entity_id"] == source["entity_id"] for hit in notes.search("RAG"))
    updated = notes.update(source["entity_id"], "Novo conteúdo RAG", expected_hash=source["content_hash"])
    assert updated["content_hash"] != source["content_hash"]
    with pytest.raises(NoteConflict):
        notes.update(source["entity_id"], "Edição perdida", expected_hash=source["content_hash"])
    assert notes.links(source["entity_id"]) == []


def test_vault_index_detects_external_change_rename_and_missing_without_writes(core: KnowledgeCore, tmp_path):
    vault_root = tmp_path / "vault"
    vault_root.mkdir()
    note = vault_root / "note.md"
    note.write_text("# Primeiro", encoding="utf-8")
    (vault_root / ".obsidian").mkdir()
    (vault_root / ".obsidian" / "hidden.md").write_text("private", encoding="utf-8")
    index = VaultIndex(core)
    vault = index.register(vault_root)
    before = note.read_bytes()
    assert index.scan(vault["id"])["created"] == 1
    assert note.read_bytes() == before
    first = index.list_files(vault["id"])[0]
    assert index.scan(vault["id"])["unchanged"] == 1
    note.write_text("# Alterado por Obsidian", encoding="utf-8")
    assert index.scan(vault["id"])["changed"] == 1
    renamed = vault_root / "renamed.md"
    note.rename(renamed)
    assert index.scan(vault["id"])["renamed"] == 1
    assert index.list_files(vault["id"])[0]["entity_id"] == first["entity_id"]
    renamed.unlink()
    assert index.scan(vault["id"])["missing"] == 1
    assert index.list_files(vault["id"])[0]["sync_state"] == "missing"


def test_vault_write_detects_conflict_and_preserves_external_edit(core: KnowledgeCore, tmp_path):
    vault_root = tmp_path / "vault"
    vault_root.mkdir()
    note = vault_root / "note.md"
    note.write_text("Original", encoding="utf-8")
    index = VaultIndex(core, backup_root=tmp_path / "backups")
    vault = index.register(vault_root)
    index.scan(vault["id"])
    indexed = index.list_files(vault["id"])[0]
    note.write_text("Edição externa", encoding="utf-8")
    with pytest.raises(VaultConflict):
        index.write_note(vault["id"], "note.md", "OROS edit", expected_hash=indexed["content_hash"])
    assert note.read_text(encoding="utf-8") == "Edição externa"
    assert index.list_files(vault["id"])[0]["sync_state"] == "conflict"
    assert index.scan(vault["id"])["changed"] == 1
    current = index.list_files(vault["id"])[0]
    result = index.write_note(vault["id"], "note.md", "OROS edit", expected_hash=current["content_hash"])
    assert result["changed"] is True
    assert note.read_text(encoding="utf-8") == "OROS edit"
    assert Path(result["backup_path"]).read_text(encoding="utf-8") == "Edição externa"


def test_library_import_extract_search_and_reuse(core: KnowledgeCore, tmp_path):
    library = LibraryService(core, tmp_path / "stored")
    pdf = tmp_path / "rag.pdf"
    _minimal_pdf(pdf, "RAG architecture")
    document = library.import_file(pdf)
    assert library.import_file(pdf)["entity_id"] == document["entity_id"]
    extracted = library.extract(document["entity_id"])
    assert extracted["extraction_status"] == "ready"
    hits = library.search("architecture")
    assert any(hit["entity_id"] == document["entity_id"] and hit["page_number"] == 1 for hit in hits)
    project = core.register_entity(entity_type="project", origin_system="oke_test", origin_key=f"project:{uuid4()}", title="OROS")
    course = core.register_entity(entity_type="course", origin_system="oke_test", origin_key=f"course:{uuid4()}", title="RAG")
    project_link = library.attach(document["entity_id"], project["id"])
    course_link = library.attach(document["entity_id"], course["id"])
    link_ids = {row["id"] for row in core.list_relations(document["entity_id"], direction="outgoing")}
    assert {project_link["id"], course_link["id"]}.issubset(link_ids)


def test_library_extracts_docx_and_epub(core: KnowledgeCore, tmp_path):
    library = LibraryService(core, tmp_path / "stored")
    docx = tmp_path / "lesson.docx"
    with zipfile.ZipFile(docx, "w") as archive:
        archive.writestr("word/document.xml", "<w:document xmlns:w='urn:test'><w:body><w:t>Study material</w:t></w:body></w:document>")
    epub = tmp_path / "book.epub"
    with zipfile.ZipFile(epub, "w") as archive:
        archive.writestr("OEBPS/chapter.xhtml", "<html><body><p>Research reading</p></body></html>")
    for path, query in ((docx, "Study"), (epub, "Research")):
        doc = library.import_file(path)
        assert library.extract(doc["entity_id"])["extraction_status"] == "ready"
        assert any(hit["entity_id"] == doc["entity_id"] for hit in library.search(query))


def test_library_rejects_oversized_archive_text(core: KnowledgeCore, tmp_path):
    library = LibraryService(core, tmp_path / "stored")
    docx = tmp_path / "large.docx"
    with zipfile.ZipFile(docx, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", "x" * (32 * 1024 * 1024 + 1))
    document = library.import_file(docx)
    result = library.extract(document["entity_id"])
    assert result["extraction_status"] == "error"
    assert "archive text limit" in result["extraction_error"]


def test_library_failed_reextraction_preserves_existing_search_sections(core: KnowledgeCore, tmp_path, monkeypatch):
    library = LibraryService(core, tmp_path / "stored")
    docx = tmp_path / "valid.docx"
    with zipfile.ZipFile(docx, "w") as archive:
        archive.writestr("word/document.xml", "<document><body>Persistent lesson text</body></document>")
    document = library.import_file(docx)
    assert library.extract(document["entity_id"])["extraction_status"] == "ready"
    assert any(hit["entity_id"] == document["entity_id"] for hit in library.search("Persistent"))

    def failed_extraction(*_args, **_kwargs):
        raise RuntimeError("extractor temporarily unavailable")

    monkeypatch.setattr(library, "_archive_sections", failed_extraction)
    result = library.extract(document["entity_id"])
    assert result["extraction_status"] == "error"
    assert any(hit["entity_id"] == document["entity_id"] for hit in library.search("Persistent"))


def test_library_reports_corrupt_document_without_sections(core: KnowledgeCore, tmp_path):
    library = LibraryService(core, tmp_path / "stored")
    docx = tmp_path / "corrupt.docx"
    docx.write_bytes(b"not a DOCX archive")
    document = library.import_file(docx)
    result = library.extract(document["entity_id"])
    assert result["extraction_status"] == "error"
    assert result["sections"] == 0
