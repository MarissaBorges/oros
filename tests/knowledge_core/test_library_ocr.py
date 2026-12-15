"""OCR detection, mixed pages, and per-page failure contracts."""

from __future__ import annotations

from pathlib import Path

import pytest

from backend.knowledge_core import library as module
from backend.knowledge_core.library import LibraryService


def _service() -> LibraryService:
    return LibraryService.__new__(LibraryService)


def test_mixed_pdf_uses_ocr_only_for_empty_page(monkeypatch):
    calls = []
    monkeypatch.setattr(module.shutil, "which", lambda name: name)

    def fake_run(args, **_kwargs):
        calls.append(args)
        if args[0] == "pdfinfo":
            return "Pages: 2\n"
        if args[0] == "pdftotext":
            return "Digital text" if args[2] == "1" else ""
        if args[0] == "tesseract":
            return "Scanned text"
        return ""

    monkeypatch.setattr(module, "_run", fake_run)
    sections, metadata = _service()._pdf_sections(Path("mixed.pdf"), ocr=True, language="eng")
    assert [section[2] for section in sections] == ["Digital text", "Scanned text"]
    assert metadata["method"] == "mixed"
    assert metadata["pages_processed"] == 2
    assert metadata["failed_pages"] == []
    assert len([args for args in calls if args[0] == "tesseract"]) == 1


def test_empty_pdf_page_is_flagged_when_ocr_unavailable(monkeypatch):
    monkeypatch.setattr(module.shutil, "which", lambda _name: None)
    monkeypatch.setattr(module, "_run", lambda args, **_kwargs: "Pages: 1\n" if args[0] == "pdfinfo" else "")
    sections, metadata = _service()._pdf_sections(Path("empty.pdf"), ocr=True, language="eng")
    assert sections == [("page:1", 1, "")]
    assert metadata["method"] == "none"
    assert metadata["failed_pages"] == [1]


def test_tesseract_failure_keeps_page_failure_visible(monkeypatch):
    monkeypatch.setattr(module.shutil, "which", lambda name: name)

    def fake_run(args, **_kwargs):
        if args[0] == "pdfinfo":
            return "Pages: 1\n"
        if args[0] == "tesseract":
            raise RuntimeError("OCR failed")
        return ""

    monkeypatch.setattr(module, "_run", fake_run)
    sections, metadata = _service()._pdf_sections(Path("scan.pdf"), ocr=True, language="eng")
    assert sections[0][2] == ""
    assert metadata["failed_pages"] == [1]


def test_corrupt_pdf_info_is_not_reported_as_success(monkeypatch):
    def fake_run(_args, **_kwargs):
        raise RuntimeError("unreadable PDF")

    monkeypatch.setattr(module, "_run", fake_run)
    with pytest.raises(RuntimeError, match="unreadable PDF"):
        _service()._pdf_sections(Path("corrupt.pdf"), ocr=True, language="eng")
