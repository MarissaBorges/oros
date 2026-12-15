"""Local document import and text extraction with verifiable locators."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

import psycopg2
from psycopg2.extras import RealDictCursor

from .repository import EntityNotFound, KnowledgeCore, _entity_id


FORMATS = {".pdf": "pdf", ".epub": "epub", ".docx": "docx"}
MAX_BYTES = 200 * 1024 * 1024
MAX_ARCHIVE_TEXT_BYTES = 32 * 1024 * 1024
MAX_ARCHIVE_ENTRIES = 300


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _xml_text(raw: bytes) -> str:
    root = ET.fromstring(raw)
    return " ".join(text.strip() for text in root.itertext() if text and text.strip())


def _run(args: list[str], *, timeout: int = 30) -> str:
    result = subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=False)
    if result.returncode:
        raise RuntimeError(result.stderr.strip()[:500] or f"extractor failed: {args[0]}")
    return result.stdout


def _version(command: str, flag: str) -> str | None:
    if not shutil.which(command):
        return None
    try:
        result = subprocess.run([command, flag], capture_output=True, text=True, timeout=5, check=False)
        return (result.stdout or result.stderr).splitlines()[0][:120]
    except (OSError, subprocess.TimeoutExpired, IndexError):
        return None


class LibraryService:
    def __init__(self, core: KnowledgeCore, storage_root: Path) -> None:
        self.core = core
        self.storage_root = Path(storage_root).expanduser().resolve()
        self.storage_root.mkdir(parents=True, exist_ok=True)

    def import_file(self, source: Path) -> dict[str, Any]:
        source = Path(source).expanduser().resolve(strict=True)
        if not source.is_file():
            raise FileNotFoundError(source)
        fmt = FORMATS.get(source.suffix.lower())
        if fmt is None:
            raise ValueError("supported formats: PDF, EPUB, DOCX")
        size = source.stat().st_size
        if size > MAX_BYTES:
            raise ValueError("document exceeds local size limit")
        digest = _hash_file(source)
        with closing(psycopg2.connect(self.core.dsn)) as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("SELECT * FROM oke.documents WHERE sha256 = %s", (digest,))
                existing = cur.fetchone()
                existing_path = Path(existing["stored_path"]).resolve() if existing is not None else None
                if (existing_path is not None and existing_path.is_relative_to(self.storage_root)
                        and existing_path.is_file() and _hash_file(existing_path) == digest):
                    return dict(existing)
        target = self.storage_root / f"{digest}{source.suffix.lower()}"
        if target.exists() and _hash_file(target) != digest:
            raise ValueError("stored document hash mismatch")
        if not target.exists():
            with tempfile.NamedTemporaryFile(dir=self.storage_root, prefix=".import-", delete=False) as temp:
                temp_path = Path(temp.name)
                try:
                    with source.open("rb") as original:
                        shutil.copyfileobj(original, temp)
                    temp.flush()
                    os.fsync(temp.fileno())
                except BaseException:
                    temp_path.unlink(missing_ok=True)
                    raise
            if _hash_file(temp_path) != digest:
                temp_path.unlink(missing_ok=True)
                raise ValueError("source changed during import")
            os.replace(temp_path, target)
        entity = self.core.register_entity(
            entity_type="document", origin_system="library_sha256", origin_key=digest,
            title=source.stem, metadata={"format": fmt},
        )
        with closing(psycopg2.connect(self.core.dsn)) as conn:
            with conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute("""
                        INSERT INTO oke.documents (entity_id, sha256, format, title, stored_path, size_bytes)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        ON CONFLICT (sha256) DO UPDATE SET stored_path = EXCLUDED.stored_path,
                            size_bytes = EXCLUDED.size_bytes, updated_at = now()
                        RETURNING *
                    """, (entity["id"], digest, fmt, source.stem, str(target), size))
                    return dict(cur.fetchone())

    def get(self, entity_id: str) -> dict[str, Any] | None:
        with closing(psycopg2.connect(self.core.dsn)) as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("SELECT * FROM oke.documents WHERE entity_id = %s", (_entity_id(entity_id),))
                row = cur.fetchone()
                return dict(row) if row else None

    def _pdf_sections(self, path: Path, *, ocr: bool, language: str) -> tuple[list[tuple[str, int | None, str]], dict[str, Any]]:
        info = _run(["pdfinfo", str(path)])
        match = re.search(r"^Pages:\s*(\d+)", info, flags=re.MULTILINE)
        if match is None:
            raise ValueError("PDF page count unavailable")
        pages = int(match.group(1))
        if pages > 1000:
            raise ValueError("PDF page limit exceeded")
        sections = []
        text_pages = 0
        ocr_pages = 0
        failed_pages: list[int] = []
        page_methods: dict[str, str] = {}
        ocr_available = bool(shutil.which("pdftoppm") and shutil.which("tesseract"))
        for page in range(1, pages + 1):
            try:
                text = _run(["pdftotext", "-f", str(page), "-l", str(page), "-layout", str(path), "-"])
            except (OSError, RuntimeError, subprocess.TimeoutExpired):
                text = ""
            if text.strip():
                text_pages += 1
                page_methods[str(page)] = "text"
            elif ocr and ocr_available:
                try:
                    with tempfile.TemporaryDirectory(prefix="oros-ocr-") as scratch:
                        prefix = str(Path(scratch) / "page")
                        _run(["pdftoppm", "-f", str(page), "-l", str(page), "-png", "-singlefile", str(path), prefix], timeout=60)
                        text = _run(["tesseract", prefix + ".png", "stdout", "-l", language], timeout=60)
                    if sum(character.isalnum() for character in text) >= 3:
                        ocr_pages += 1
                        page_methods[str(page)] = "ocr"
                    else:
                        text = ""
                except (OSError, RuntimeError, subprocess.TimeoutExpired):
                    text = ""
            if not text.strip():
                failed_pages.append(page)
                page_methods[str(page)] = "failed"
            sections.append((f"page:{page}", page, text.strip()))
        method = "mixed" if text_pages and ocr_pages else "ocr" if ocr_pages else "text" if text_pages else "none"
        return sections, {"method": method, "language": language if ocr_pages or ocr else None,
                          "pages_processed": pages, "text_pages": text_pages,
                          "ocr_pages": ocr_pages, "failed_pages": failed_pages,
                          "page_methods": page_methods,
                          "quality": (pages - len(failed_pages)) / pages if pages else 0,
                          "engine": "poppler+tesseract" if ocr_pages else "poppler",
                          "engine_version": {"poppler": _version("pdfinfo", "-v"),
                                             "tesseract": _version("tesseract", "--version") if ocr_pages else None},
                          "confidence": None,
                          "extracted_at": datetime.now(timezone.utc).isoformat()}

    def _archive_sections(self, path: Path, fmt: str) -> list[tuple[str, int | None, str]]:
        with zipfile.ZipFile(path) as archive:
            entries = archive.infolist()
            if len(entries) > MAX_ARCHIVE_ENTRIES:
                raise ValueError("archive entry limit exceeded")
            names = {entry.filename: entry for entry in entries}
            if fmt == "docx":
                if "word/document.xml" not in names:
                    raise ValueError("DOCX body missing")
                if names["word/document.xml"].file_size > MAX_ARCHIVE_TEXT_BYTES:
                    raise ValueError("archive text limit exceeded")
                return [("body", None, _xml_text(archive.read("word/document.xml")))]
            xhtml = sorted(name for name in names if name.lower().endswith((".xhtml", ".html", ".htm")))
            if sum(names[name].file_size for name in xhtml) > MAX_ARCHIVE_TEXT_BYTES:
                raise ValueError("archive text limit exceeded")
            return [(name, None, _xml_text(archive.read(name))) for name in xhtml]

    def extract(self, entity_id: str, *, ocr: bool = False, language: str = "por+eng") -> dict[str, Any]:
        document = self.get(entity_id)
        if document is None:
            raise EntityNotFound("document not found")
        path = Path(document["stored_path"])
        if not path.is_file() or _hash_file(path) != document["sha256"]:
            raise ValueError("stored document missing or changed")
        if not re.fullmatch(r"[a-z]{3}(?:\+[a-z]{3}){0,3}", language):
            raise ValueError("invalid OCR language")
        try:
            if document["format"] == "pdf":
                sections, metadata = self._pdf_sections(path, ocr=ocr, language=language)
                needs_ocr = bool(metadata["failed_pages"])
            else:
                sections = self._archive_sections(path, document["format"])
                needs_ocr = not any(text for _, _, text in sections)
                metadata = {"method": "archive_text" if not needs_ocr else "none",
                            "language": None, "pages_processed": len(sections),
                            "failed_pages": [], "engine": "zip+xml", "engine_version": None,
                            "confidence": None, "extracted_at": datetime.now(timezone.utc).isoformat()}
            status = "needs_ocr" if needs_ocr else "ready"
            error = None
        except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired, zipfile.BadZipFile, ET.ParseError) as exc:
            sections, status, error, metadata = [], "error", str(exc)[:500], document["metadata"]
        with closing(psycopg2.connect(self.core.dsn)) as conn:
            with conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    if status == "ready":
                        cur.execute("DELETE FROM oke.document_sections WHERE document_entity_id = %s", (_entity_id(entity_id),))
                    if status != "error":
                        for locator, page, text in sections:
                            cur.execute("""
                                INSERT INTO oke.document_sections (id, document_entity_id, locator, page_number, text)
                                VALUES (%s, %s, %s, %s, %s)
                                ON CONFLICT (document_entity_id, locator) DO UPDATE SET
                                    text = CASE WHEN EXCLUDED.text <> '' THEN EXCLUDED.text
                                        ELSE oke.document_sections.text END,
                                    page_number = EXCLUDED.page_number
                            """, (str(uuid4()), _entity_id(entity_id), locator, page, text))
                    cur.execute("""
                        UPDATE oke.documents SET extraction_status = %s, extraction_error = %s,
                            metadata = %s::jsonb,
                            updated_at = now() WHERE entity_id = %s RETURNING *
                    """, (status, error, json.dumps(metadata), _entity_id(entity_id)))
                    return {**dict(cur.fetchone()), "sections": len(sections)}

    def search(self, query: str, *, limit: int = 20) -> list[dict[str, Any]]:
        if not query.strip():
            raise ValueError("query is required")
        with closing(psycopg2.connect(self.core.dsn)) as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("""
                    SELECT d.entity_id, d.title, s.locator, s.page_number,
                        left(s.text, 400) AS excerpt FROM oke.document_sections s
                    JOIN oke.documents d ON d.entity_id = s.document_entity_id
                    JOIN oke.entities e ON e.id = d.entity_id
                    WHERE e.deleted_at IS NULL AND
                        to_tsvector('simple', s.text) @@ plainto_tsquery('simple', %s)
                    ORDER BY d.updated_at DESC, s.page_number NULLS LAST LIMIT %s
                """, (query, max(1, min(limit, 100))))
                return [dict(row) for row in cur.fetchall()]

    def list_documents(self, *, limit: int = 50) -> list[dict[str, Any]]:
        with closing(psycopg2.connect(self.core.dsn)) as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("""
                    SELECT d.* FROM oke.documents d JOIN oke.entities e ON e.id = d.entity_id
                    WHERE e.deleted_at IS NULL ORDER BY d.updated_at DESC LIMIT %s
                """, (max(1, min(limit, 100)),))
                return [dict(row) for row in cur.fetchall()]

    def attach(self, document_id: str, entity_id: str, *, relation_type: str = "attached_to") -> dict[str, Any]:
        if self.get(document_id) is None:
            raise EntityNotFound("document not found")
        return self.core.link_entities(document_id, entity_id, relation_type)
