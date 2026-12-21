"""Application routes for native notes, local documents and vault inventory."""

from __future__ import annotations

import json
import sqlite3
import tempfile
from pathlib import Path

try:
    import psycopg2
except ImportError:  # pragma: no cover - optional dependency
    psycopg2 = None
from django.http import FileResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt

from backend.app.bootstrap import ROOT, get_application
from backend.vault_bridge import _resolve_vault_root

from .library import MAX_BYTES, LibraryService
from .navigation import KnowledgeNavigation
from .notes import NoteConflict, NoteService
from .repository import EntityConflict, EntityNotFound
from .vault_index import VaultConflict, VaultIndex


class CoreUnavailable(RuntimeError):
    pass


def _core():
    core = get_application().knowledge_core
    if core is None:
        raise CoreUnavailable("Knowledge Core is not configured")
    return core


def _body(request) -> dict:
    try:
        value = json.loads(request.body or b"{}")
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValueError("invalid JSON body") from exc
    if not isinstance(value, dict):
        raise ValueError("JSON object required")
    return value


def _error(exc: Exception) -> JsonResponse:
    if isinstance(exc, CoreUnavailable):
        return JsonResponse({"ok": False, "error": str(exc)}, status=503)
    if isinstance(exc, (NoteConflict, VaultConflict, EntityConflict, FileExistsError)):
        return JsonResponse({"ok": False, "error": str(exc)}, status=409)
    if isinstance(exc, (EntityNotFound, FileNotFoundError)):
        return JsonResponse({"ok": False, "error": str(exc)}, status=404)
    if isinstance(exc, (ValueError, TypeError)):
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)
    if isinstance(exc, PermissionError):
        return JsonResponse({"ok": False, "error": "Access denied"}, status=403)
    if isinstance(exc, OSError):
        return JsonResponse({"ok": False, "error": "Knowledge file unavailable"}, status=503)
    if psycopg2 is not None and isinstance(exc, psycopg2.Error):
        return JsonResponse({"ok": False, "error": "Knowledge database unavailable"}, status=503)
    if isinstance(exc, sqlite3.Error):
        return JsonResponse({"ok": False, "error": "Knowledge database unavailable"}, status=503)
    raise exc


def knowledge_search(request):
    try:
        if request.method != "GET":
            return JsonResponse({"error": "Use GET"}, status=405)
        query = request.GET.get("q", "")
        results = KnowledgeNavigation(_core()).search(
            query, entity_type=request.GET.get("type") or None,
            origin=request.GET.get("origin") or None,
        )
        return JsonResponse({"ok": True, "results": results})
    except Exception as exc:
        return _error(exc)


@csrf_exempt
def knowledge_entity(request, entity_id):
    try:
        navigation = KnowledgeNavigation(_core())
        if request.method == "GET":
            return JsonResponse({"ok": True, "context": navigation.context(str(entity_id))})
        if request.method == "POST":
            payload = _body(request)
            if payload.get("action") == "tag":
                tag = navigation.add_tag(str(entity_id), payload.get("name", ""))
                return JsonResponse({"ok": True, "tag": tag}, status=201)
            if payload.get("action") == "relation":
                relation = navigation.add_relation(
                    str(entity_id), payload.get("target_entity_id", ""),
                    payload.get("relation_type", ""),
                    bidirectional=payload.get("bidirectional", False),
                )
                return JsonResponse({"ok": True, "relation": relation}, status=201)
            raise ValueError("action must be tag or relation")
        return JsonResponse({"error": "Use GET or POST"}, status=405)
    except Exception as exc:
        return _error(exc)


@csrf_exempt
def notes_collection(request):
    try:
        notes = NoteService(_core())
        if request.method == "GET":
            query = request.GET.get("q", "").strip()
            return JsonResponse({"ok": True, "notes": notes.search(query) if query else notes.list_notes()})
        if request.method == "POST":
            payload = _body(request)
            from backend.observability.tracing import traced_endpoint

            with traced_endpoint(
                "knowledge",
                "knowledge.note_create",
                component="knowledge_core.api",
                input_summary=str(payload.get("title", "")),
                flow_type="data_mutation",
            ) as sp:
                note = notes.create(payload.get("title", ""), payload.get("content", ""))
                if isinstance(sp, dict):
                    eid = note.get("entity_id")
                    sp["attributes"].update({
                        "entity_id": eid,
                        "title": note.get("title"),
                        "persisted": bool(eid),
                        "effect_verified": bool(eid),
                        "output_summary": f"Nota criada: {note.get('title')} ({eid})",
                        "evidence": {"kind": "note_record", "summary": f"entity_id={eid}", "payload": {"entity_id": eid, "content_hash": note.get("content_hash")}},
                    })
                return JsonResponse({"ok": True, "note": note}, status=201)
        return JsonResponse({"error": "Use GET or POST"}, status=405)
    except Exception as exc:
        return _error(exc)


@csrf_exempt
def note_detail(request, entity_id):
    try:
        notes = NoteService(_core())
        if request.method == "GET":
            note = notes.get(str(entity_id))
            if note is None:
                raise EntityNotFound("note not found")
            return JsonResponse({"ok": True, "note": note,
                "links": notes.links(str(entity_id)), "backlinks": notes.backlinks(str(entity_id))})
        if request.method == "PUT":
            payload = _body(request)
            from backend.observability.tracing import traced_endpoint

            with traced_endpoint(
                "knowledge",
                "knowledge.note_update",
                component="knowledge_core.api",
                input_summary=str(entity_id),
                flow_type="data_mutation",
            ) as sp:
                note = notes.update(str(entity_id), payload.get("content", ""),
                    expected_hash=payload.get("expected_hash", ""))
                if isinstance(sp, dict):
                    sp["attributes"].update({
                        "entity_id": str(entity_id),
                        "content_hash": note.get("content_hash"),
                        "persisted": True,
                        "effect_verified": bool(note.get("content_hash")),
                        "output_summary": f"Nota atualizada: {entity_id} (hash={str(note.get('content_hash') or '')[:12]})",
                        "evidence": {"kind": "note_revision", "summary": f"entity_id={entity_id}", "payload": {"content_hash": note.get("content_hash")}},
                    })
                return JsonResponse({"ok": True, "note": note})
        if request.method == "DELETE":
            from backend.observability.tracing import traced_endpoint

            with traced_endpoint(
                "knowledge",
                "knowledge.note_delete",
                component="knowledge_core.api",
                input_summary=str(entity_id),
                flow_type="data_mutation",
            ) as sp:
                archived = notes.delete(str(entity_id))
                if isinstance(sp, dict):
                    is_arch = bool(archived.get("deleted_at") or archived.get("status") == "archived")
                    state_label = "archived" if is_arch else str(archived.get("status") or "unknown")
                    sp["attributes"].update({
                        "entity_id": str(entity_id),
                        "status": state_label,
                        "deleted_at": archived.get("deleted_at"),
                        "persisted": is_arch,
                        "effect_verified": is_arch,
                        "output_summary": f"Nota arquivada: {entity_id} (status={state_label})",
                        "evidence": {"kind": "note_archived", "summary": f"status={state_label}", "payload": {"entity_id": str(entity_id), "status": state_label, "deleted_at": archived.get("deleted_at")}},
                    })
                return JsonResponse({"ok": True, "deleted": True, "note": archived})
        return JsonResponse({"error": "Use GET, PUT, or DELETE"}, status=405)
    except Exception as exc:
        return _error(exc)


@csrf_exempt
def documents_collection(request):
    try:
        library = LibraryService(_core(), ROOT / "data" / "library")
        if request.method == "GET":
            query = request.GET.get("q", "").strip()
            return JsonResponse({"ok": True, "documents": library.search(query) if query else library.list_documents()})
        if request.method == "POST":
            uploaded = request.FILES.get("file")
            if uploaded is None:
                raise ValueError("file is required")
            if uploaded.size > MAX_BYTES:
                raise ValueError("document exceeds local size limit")
            from backend.observability.tracing import traced_endpoint

            with traced_endpoint(
                "knowledge",
                "knowledge.document_import",
                component="knowledge_core.api",
                input_summary=str(uploaded.name),
                attributes={"filename": str(uploaded.name), "size_bytes": uploaded.size},
                flow_type="document_import",
            ) as sp:
                suffix = Path(uploaded.name).suffix.lower()
                with tempfile.NamedTemporaryFile(suffix=suffix, prefix="oros-library-", delete=True) as temp:
                    for chunk in uploaded.chunks():
                        temp.write(chunk)
                    temp.flush()
                    document = library.import_file(Path(temp.name))
                extracted = library.extract(str(document["entity_id"]))
                if isinstance(sp, dict):
                    ext_status = extracted.get("extraction_status")
                    eid = extracted.get("entity_id")
                    sp["attributes"].update({
                        "entity_id": eid,
                        "format": extracted.get("format"),
                        "sha256": extracted.get("sha256"),
                        "extraction_status": ext_status,
                        "page_count": extracted.get("page_count"),
                        "persisted": bool(eid),
                        "effect_verified": ext_status == "ready",
                        "output_summary": f"Documento importado ({extracted.get('format')}): {eid} · status={ext_status}, páginas={extracted.get('page_count')}",
                        "evidence": {"kind": "library_document", "summary": f"entity_id={eid} extraction={ext_status}", "payload": {"entity_id": eid, "sha256": extracted.get("sha256"), "extraction_status": ext_status}},
                    })
                return JsonResponse({"ok": True, "document": extracted}, status=201)
        return JsonResponse({"error": "Use GET or POST"}, status=405)
    except Exception as exc:
        return _error(exc)


@csrf_exempt
def document_detail(request, entity_id):
    try:
        library = LibraryService(_core(), ROOT / "data" / "library")
        if request.method == "POST":
            payload = _body(request)
            if not isinstance(payload.get("ocr", False), bool):
                raise ValueError("ocr must be boolean")
            from backend.observability.tracing import traced_endpoint

            with traced_endpoint(
                "knowledge",
                "knowledge.document_extract",
                component="knowledge_core.api",
                input_summary=str(entity_id),
                attributes={"entity_id": str(entity_id), "ocr": payload.get("ocr", False), "language": payload.get("language", "por+eng")},
                flow_type="document_import",
            ) as sp:
                result = library.extract(str(entity_id), ocr=payload.get("ocr", False),
                                         language=payload.get("language", "por+eng"))
                if isinstance(sp, dict):
                    ext_status = result.get("extraction_status")
                    sp["attributes"].update({
                        "entity_id": str(entity_id),
                        "extraction_status": ext_status,
                        "page_count": result.get("page_count"),
                        "persisted": True,
                        "effect_verified": ext_status == "ready",
                        "output_summary": f"Extração {entity_id}: status={ext_status}, páginas={result.get('page_count')}",
                        "evidence": {"kind": "library_extraction", "summary": f"extraction={ext_status}", "payload": {"entity_id": str(entity_id), "extraction_status": ext_status, "page_count": result.get("page_count")}},
                    })
                return JsonResponse({"ok": True, "document": result})
        if request.method != "GET":
            return JsonResponse({"error": "Use GET or POST"}, status=405)
        document = library.get(str(entity_id))
        if document is None:
            raise EntityNotFound("document not found")
        if request.GET.get("raw") == "1":
            path = Path(document["stored_path"])
            if not path.resolve().is_relative_to(library.storage_root):
                raise ValueError("invalid document path")
            response = FileResponse(path.open("rb"), content_type={"pdf": "application/pdf", "epub": "application/epub+zip", "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}[document["format"]])
            response["Content-Disposition"] = f'inline; filename="{document["sha256"]}.{document["format"]}"'
            return response
        return JsonResponse({"ok": True, "document": document})
    except Exception as exc:
        return _error(exc)


@csrf_exempt
def vault_inventory(request):
    try:
        index = VaultIndex(_core(), backup_root=ROOT / "data" / "vault-backups")
        vault = index.register(_resolve_vault_root())
        if request.method == "POST":
            return JsonResponse({"ok": True, "vault": vault, "scan": index.scan(str(vault["id"]))})
        if request.method == "GET":
            return JsonResponse({"ok": True, "vault": vault, "files": index.list_files(str(vault["id"]))})
        if request.method == "PUT":
            payload = _body(request)
            result = index.write_note(str(vault["id"]), payload.get("path", ""),
                payload.get("content", ""), expected_hash=payload.get("expected_hash", ""))
            return JsonResponse(result)
        return JsonResponse({"error": "Use GET, POST or PUT"}, status=405)
    except Exception as exc:
        return _error(exc)
