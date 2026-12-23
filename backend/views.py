import json
import itertools
import logging
import mimetypes
import os
import queue
import re
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from django.http import FileResponse, HttpResponse, JsonResponse, StreamingHttpResponse
from django.views.decorators.csrf import csrf_exempt, ensure_csrf_cookie

from .browser import find_chrome_debug_sessions, navigate_existing_browser
from .contracts import PermissionLevel, Task
from .coder import agy_status, get_agy_job, list_agy_jobs, run_antigravity_task, submit_agy_job
from .context import active_window as context_active_window, snapshot as context_snapshot
from .desktop import active_windows, capture_screen, find_window, focus_window, open_url
from .guardian import Guardian, canonical_args_digest
_REAL_GUARDIAN = Guardian
from .loaders.gitloader import download_repo
from .loaders.scraper import scraper_docs
from .openjarvis_bridge import runtime_info
from .orchestrator import get_warmup_state, run_orchestrator, scan_projects, warmup_llm_async
from .rag import get_ollama_models, invalidate_source_cache, search_sources, select_best_chat_model
from .research import create_report, extract as research_extract, search as research_search
from .research_runtime.runtime import ExtractedSource, OROSResearchRuntime, ResearchSession
from .research_runtime import chat_bridge
from .sentinel import snapshot as sentinel_snapshot
from .telemetry import snapshot as telemetry_snapshot
from .shell import run_command, validate_command
from .user_prefs import load_user_preferences, render_boot_prefs_payload, save_user_preferences
from .vault import Vault, VaultError
from .voice import (
    is_ui_voice_active,
    load_voice_config,
    save_voice_config,
    set_ui_voice_active,
    stream_speech_chunks,
    synthesize_speech_detailed,
    synthesize_speech_with_mime,
    transcribe_audio,
    voice_status,
    warmup_stt_async,
    warmup_tts_async,
)
from .voice_manager import get_voice_configuration_manager, get_voice_manager
from .wake_daemon import read_wake_status, start_wake_daemon_process, stop_wake_daemon_process
from .warroom import start_war_room


ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"
executor = ThreadPoolExecutor(max_workers=3)
CONFIG_PATH = ROOT / "config" / "oros.json"
CHAT_DB = ROOT / "data" / "chat-history.sqlite3"


def _guardian_allows(
    guardian: Guardian,
    action: str,
    resource: str,
    approval_id: str,
    *,
    handler_name: str | None = None,
    handler_args: dict | None = None,
    origin: str = "api",
    title: str = "",
) -> dict:
    """AUD-01 + OROS-TASK-LIFECYCLE-01: bind pending approvals to Task + normalized args."""
    row = guardian.get(approval_id) if (approval_id and hasattr(guardian, "get")) else None
    if approval_id:
        expected_digest = None
        if row and row.get("args_sha256") and handler_name and handler_args is not None:
            _, expected_digest = canonical_args_digest(handler_name, handler_args, resource)
        if guardian.consume_approved(
            approval_id,
            action,
            resource,
            task_id=row.get("task_id") if row else None,
            args_sha256=expected_digest,
        ):
            return {
                "id": approval_id,
                "task_id": row.get("task_id") if row else None,
                "risk_level": guardian.classify(action, resource),
                "status": "consumed",
                "allowed": True,
            }
        if guardian.classify(action, resource) == 0:
            return guardian.authorize(action, resource)
        return {
            "id": approval_id,
            "risk_level": guardian.classify(action, resource),
            "status": "pending",
            "allowed": False,
        }

    if hasattr(guardian, "classify_detailed"):
        outcome = guardian.classify_detailed(action, resource)
        if outcome.decision == "blocked":
            return {
                "id": None,
                "risk_level": outcome.risk_level,
                "status": "blocked",
                "allowed": False,
                "blocked": True,
                "reason": outcome.reason,
            }
        if outcome.decision in {"allowed_default", "allowed_by_rule"}:
            return guardian.authorize(action, resource)
    elif guardian.classify(action, resource) == 0:
        return guardian.authorize(action, resource)

    if Guardian is _REAL_GUARDIAN and type(guardian) is _REAL_GUARDIAN and handler_name and handler_args is not None:
        from .runtime.background.task_approval_lifecycle import request_task_approval

        return request_task_approval(
            action=action,
            resource=resource,
            handler_name=handler_name,
            handler_args=handler_args,
            origin=origin,
            title=title or action,
            guardian=guardian,
        )
    return guardian.authorize(action, resource)


def _authorize_or_reject(
    guardian: Guardian,
    action: str,
    resource: str,
    approval_id: str,
    *,
    handler_name: str | None = None,
    handler_args: dict | None = None,
    origin: str = "api",
    title: str = "",
) -> tuple[dict, JsonResponse | None]:
    auth = _guardian_allows(
        guardian,
        action,
        resource,
        approval_id,
        handler_name=handler_name,
        handler_args=handler_args,
        origin=origin,
        title=title,
    )
    if auth.get("blocked"):
        return auth, JsonResponse({"ok": False, "blocked": True, "error": auth.get("reason")}, status=403)
    if not auth["allowed"]:
        return auth, JsonResponse({"ok": False, "requires_approval": True, "approval": auth}, status=202)
    return auth, None


def _complete_inline_task(task_id: str | None, *, source: str, outcome: dict) -> None:
    """When an inline retry consumes a Task-bound Guardian approval, record completion+evidence."""
    if not task_id:
        return
    try:
        from .app import bootstrap
        from .contracts import Evidence, EvidenceType, TaskState

        if bootstrap._APP_SINGLETON is None:
            return
        app = bootstrap._APP_SINGLETON
        t = app.context.tasks.get(task_id)
        if t is None or t.state != TaskState.AWAITING_APPROVAL:
            return
        ok = bool(outcome.get("ok", True))
        app.orchestrator.record_evidence(
            Evidence(
                task_id=task_id,
                evidence_type=EvidenceType.TOOL_OUTPUT,
                source=source,
                observed_result=json.dumps(outcome, ensure_ascii=False, default=str)[:4000],
            )
        )
        app.orchestrator.transition_task(
            task_id,
            TaskState.COMPLETED if ok else TaskState.FAILED,
            reason=f"inline_{source}",
            result=outcome if ok else {"error": outcome.get("error") or outcome.get("stderr") or "failed", **outcome},
            expected_from_state=TaskState.AWAITING_APPROVAL,
        )
    except Exception:
        pass

_research_runtime: OROSResearchRuntime | None = None
research_logger = logging.getLogger("oros.research.stream")


def _is_strict_offline() -> bool:
    try:
        from backend.app.bootstrap import get_application

        cm = get_application().context.config_manager
        return str(getattr(cm.get().system, "offline_mode", "") or "").lower() == "strict"
    except Exception:
        return False


def _get_research_runtime() -> OROSResearchRuntime:
    """Instância compartilhada (lazy) do OROSResearchRuntime."""
    global _research_runtime
    if _research_runtime is None:
        from backend.app.bootstrap import get_application

        cm = get_application().context.config_manager
        cfg = cm.get()
        _research_runtime = OROSResearchRuntime(
            config_manager=cm,
            max_parallel_queries=cfg.research_runtime.max_parallel_queries,
            max_chars_per_source=cfg.research_runtime.max_chars_per_source,
        )
    return _research_runtime


def _config():
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def _vault():
    return Vault(_config()["vault"])


def _chat_db():
    CHAT_DB.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(CHAT_DB, timeout=15)
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("""
        CREATE TABLE IF NOT EXISTS conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        )
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id INTEGER NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            payload TEXT,
            created_at REAL NOT NULL,
            FOREIGN KEY(conversation_id) REFERENCES conversations(id)
        )
    """)
    chat_bridge.ensure_tables(connection)
    return connection


def _save_research_session(session) -> None:
    connection = _chat_db()
    try:
        chat_bridge.save_session(connection, session)
    finally:
        connection.close()


def _research_for_chat(query: str, conversation_id: int | None,
                       on_event=None) -> dict:
    if on_event:
        on_event({"type": "research_start", "query": query})
    runtime = _get_research_runtime()
    sid = runtime.start(query)
    session = runtime.execute(sid)
    _save_research_session(session)
    if conversation_id:
        connection = _chat_db()
        try:
            chat_bridge.attach_session(connection, int(conversation_id), sid)
        finally:
            connection.close()
    output = {"session_id": sid, "query": query, "semantics": session.semantics,
              "sources": [{"title": s.title, "url": s.url, "source": s.source,
                           "snippet": s.snippet or s.text[:300]}
                          for s in session.sources]}
    if on_event:
        on_event({"type": "research_done", **output})
    return output


_MONTHS_PT = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
              "agosto", "setembro", "outubro", "novembro", "dezembro"]


def _screen_news_turn(question: str, conversation_id, on_event=None) -> dict:
    """Real research -> story cards on screen. No LLM involved, so nothing is invented."""
    from backend.display import publish_presentation, sanitize_presentation

    now = datetime.now()
    q = question.casefold()
    topic = re.sub(r"\b(me|mostre|mostrar|exiba|exibir|apresente|traga|na|tela|as|os|principais|do|da|de|mês|mes|hoje)\b", " ", q)
    topic = re.sub(r"\s+", " ", topic).strip(" ,.?!") or "notícias"
    when = f"{_MONTHS_PT[now.month - 1]} {now.year}" if re.search(r"\bm[eê]s\b", q) else now.strftime("%d/%m/%Y")
    query = f"principais {topic} {when}"
    if on_event:
        on_event({"type": "step", "label": "Pesquisando notícias", "detail": query})
    result = _research_for_chat(query, conversation_id, on_event)
    slides = []
    for src in result.get("sources", [])[:8]:
        slides.append({
            "kind": "news", "title": src.get("title") or "", "body": src.get("snippet") or "",
            "source": src.get("source") or "", "url": src.get("url") or "",
        })
    pres = sanitize_presentation({"layout": "story", "slides": slides}) if slides else None
    if pres:
        publish_presentation(pres)
        titles = "; ".join(s["title"] for s in pres["slides"][:3] if s["title"])
        answer = f"Exibi {len(pres['slides'])} notícias na tela, Senhor. Destaques: {titles}."
    else:
        answer = ("Pesquisei, mas não encontrei fontes utilizáveis agora, Senhor "
                  f"(resultado da pesquisa: {result.get('semantics') or 'sem resultado'}). Verifique a conexão ou o SearXNG.")
    return {
        "answer": answer, "ack": "", "steps": [{"label": "Pesquisa real", "detail": query}],
        "sources": result.get("sources", []), "tools_used": [{"name": "web_search", "ok": bool(pres)}],
        "model": "research-runtime", "runtime": "ResearchRuntime", "presentation": pres,
        "research_semantics": result.get("semantics", ""), "research_session_ids": [result.get("session_id")],
        "latency_ms": 0,
    }


def _run_chat_turn(
    question: str,
    conversation_id,
    history,
    voice_mode,
    model,
    on_event=None,
    *,
    origin: str = "chat",
) -> dict:
    from backend.app.bootstrap import get_application

    event_trigger_service = get_application().event_trigger_service
    if event_trigger_service is not None:
        outcome = event_trigger_service.activate_phrase(
            question,
            source="voice" if voice_mode else "text",
            context={"conversation_id": conversation_id} if conversation_id else {},
        )
        if outcome is not None:
            accepted = bool(outcome.get("accepted"))
            activation = outcome.get("activation")
            return {
                "answer": (
                    f"Ativação do evento enviada (ID {activation['activation_id']}); a execução ainda não foi iniciada."
                    if accepted else f"O gatilho não foi ativado: {outcome.get('reason', 'conditions_failed')}."
                ),
                "steps": [],
                "sources": [],
                "tools_used": [],
                "model": "deterministic-trigger",
                "runtime": "OROS Event Dispatcher",
                "event_activation": activation,
                "trigger_outcome": outcome,
                "conversation_id": conversation_id,
                "latency_ms": 0,
            }
    if chat_bridge.wants_screen_news(question):
        try:
            return _screen_news_turn(question, int(conversation_id) if conversation_id else None, on_event)
        except Exception:
            research_logger.exception("Falha na pesquisa de notícias para tela")
            return {"answer": "Não consegui pesquisar as notícias agora, Senhor: a pesquisa falhou. Nada foi exibido.",
                    "steps": [], "sources": [], "tools_used": [], "model": "research-runtime", "error": "research_failed"}
    cid = int(conversation_id) if conversation_id else None
    research_semantics = ""
    if cid is None and chat_bridge.wants_new_research(question):
        connection = _chat_db()
        try:
            now = time.time()
            cursor = connection.execute(
                "INSERT INTO conversations(title,created_at,updated_at) VALUES(?,?,?)",
                (question[:48].replace("\n", " "), now, now),
            )
            connection.commit()
            cid = cursor.lastrowid
        finally:
            connection.close()
    if chat_bridge.wants_new_research(question):
        try:
            result = _research_for_chat(question, cid, on_event)
            research_semantics = result["semantics"]
        except Exception:
            research_logger.exception("Falha ao pesquisar durante conversa %s", cid)
            research_semantics = "error"
            if on_event:
                on_event({"type": "research_done", "semantics": "error", "sources": []})

    def _retrieve() -> list[dict]:
        if not cid:
            return []
        connection = _chat_db()
        try:
            return chat_bridge.retrieve(connection, cid, question)
        finally:
            connection.close()

    research_sources = _retrieve()

    def _tool_search(query: str) -> dict:
        nonlocal research_semantics
        result = _research_for_chat(query, cid, on_event)
        research_semantics = result["semantics"]
        research_sources[:] = _retrieve()
        return result

    def _tool_retrieve(query: str) -> list[dict]:
        if not cid:
            return []
        connection = _chat_db()
        try:
            found = chat_bridge.retrieve(connection, cid, query)
            research_sources[:] = found
            return found
        finally:
            connection.close()

    result = run_orchestrator(
        question, history=history, voice_mode=voice_mode, model=model,
        on_event=on_event, research_sources=research_sources,
        research_semantics=research_semantics, research_search_callback=_tool_search,
        research_retrieve_callback=_tool_retrieve,
        origin=origin, conversation_id=cid,
    )
    result["research_semantics"] = research_semantics
    if cid:
        result["conversation_id"] = cid
    result["research_session_ids"] = []
    if cid:
        connection = _chat_db()
        try:
            result["research_session_ids"] = chat_bridge.session_ids(connection, cid)
        finally:
            connection.close()
    return result


def _load_db_history(conversation_id: int | None, limit: int = 12) -> list[dict]:
    if not conversation_id:
        return []
    connection = _chat_db()
    try:
        rows = connection.execute(
            "SELECT role, content FROM messages WHERE conversation_id=? ORDER BY id DESC LIMIT ?",
            (int(conversation_id), limit),
        ).fetchall()
        return [{"role": row[0], "content": row[1]} for row in reversed(rows)]
    except sqlite3.Error:
        return []
    finally:
        connection.close()


def _persist_chat_turn(conversation_id: int | None, question: str, result: dict) -> int | None:
    connection = _chat_db()
    try:
        now = time.time()
        if not conversation_id:
            cursor = connection.execute(
                "INSERT INTO conversations(title,created_at,updated_at) VALUES(?,?,?)",
                (question[:48].replace("\n", " ") or "Nova conversa", now, now),
            )
            cid = cursor.lastrowid
        else:
            cid = int(conversation_id)
        connection.execute(
            "INSERT INTO messages(conversation_id,role,content,payload,created_at) VALUES(?,?,?,?,?)",
            (cid, "user", question, None, now),
        )
        connection.execute(
            "INSERT INTO messages(conversation_id,role,content,payload,created_at) VALUES(?,?,?,?,?)",
            (cid, "assistant", result.get("answer", ""), json.dumps(result, ensure_ascii=False), now + 0.001),
        )
        connection.execute(
            "UPDATE conversations SET updated_at=? WHERE id=?",
            (now, cid),
        )
        connection.execute(
            "UPDATE conversations SET title=? WHERE id=? AND title='Nova conversa'",
            (question[:48].replace("\n", " "), cid),
        )
        connection.commit()
        return cid
    except sqlite3.Error:
        return None
    finally:
        connection.close()


def _json(request):
    try:
        return json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return {}


_ASSET_MIME_OVERRIDES = {
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".json": "application/json; charset=utf-8",
}


@ensure_csrf_cookie
def frontend(request):
    html = (FRONTEND / "index.html").read_text(encoding="utf-8")
    boot_prefs_json = json.dumps(render_boot_prefs_payload(), ensure_ascii=False).replace("</", "<\\/")
    inject = f"<script>window.__OROS_USER_PREFS__ = {boot_prefs_json};</script>\n</head>"
    if "</head>" in html:
        html = html.replace("</head>", inject, 1)
    response = HttpResponse(html, content_type="text/html; charset=utf-8")
    response["Cache-Control"] = "no-store, no-cache, must-revalidate"
    return response


def frontend_asset(request, asset):
    path = (FRONTEND / asset).resolve()
    if FRONTEND not in path.parents or not path.is_file():
        return HttpResponse(status=404)
    content_type = _ASSET_MIME_OVERRIDES.get(path.suffix.lower()) or mimetypes.guess_type(str(path))[0] or "application/octet-stream"
    response = FileResponse(open(path, "rb"), content_type=content_type)
    response["Cache-Control"] = "no-cache"
    return response


def status(request):
    sources = search_sources("documentation", limit=1000)
    collections = list((ROOT / "data" / "collections").glob("*/"))
    repos = list((ROOT / "data" / "repos").glob("*/"))
    ollama_ok, models = get_ollama_models()
    return JsonResponse({
        "ok": True,
        "source_count": len(sources),
        "collections": [p.name for p in collections],
        "repositories": [p.name for p in repos],
        "ollama_ok": ollama_ok,
        "active_model": select_best_chat_model(models) if ollama_ok else None,
        "hf_configured": bool(os.getenv("HF_TOKEN") or os.getenv("HUGGINGFACE_API_KEY")),
    })


def dashboard_summary(request):
    """Lightweight aggregated Home payload fetching only what Mission Control needs."""
    if request.method != "GET":
        return JsonResponse({"error": "Use GET."}, status=405)

    force = request.GET.get("refresh") in {"1", "true", "yes"}
    ollama_ok, models = get_ollama_models(force=force)
    active_model = select_best_chat_model(models) if ollama_ok else None

    vs = voice_status()
    tts_full = vs.get("tts", {})
    voice_light = {
        "ok": vs.get("ok", True),
        "stt": vs.get("stt", {}),
        "tts": {
            "available": tts_full.get("available", False),
            "engines": tts_full.get("engines", {}),
            "active_voice": tts_full.get("active_voice"),
            "default_voice": tts_full.get("default_voice"),
            "local_models_count": tts_full.get("local_models_count", 0),
            "config": tts_full.get("config", {}),
        },
        "ffmpeg": vs.get("ffmpeg", False),
    }

    try:
        notes = _vault().list_notes()
        recent_notes = sorted(notes, key=lambda n: n.get("modified", 0), reverse=True)[:7]
        vault_summary = {"available": True, "count": len(notes), "recent": recent_notes}
    except (VaultError, OSError):
        vault_summary = {"available": False, "count": 0, "recent": []}

    projs = scan_projects(force=force)
    projects_summary = {
        "count": len(projs),
        "git_count": sum(1 for p in projs if p.get("git")),
        "recent": projs[:4],
    }

    wins = active_windows()
    active_win = context_active_window()
    pending_count = len(Guardian().pending())
    sentinel = sentinel_snapshot(force=force, quick=not force)

    conversations_count = 0
    connection = _chat_db()
    try:
        row = connection.execute("SELECT COUNT(*) FROM conversations").fetchone()
        if row:
            conversations_count = int(row[0])
    except sqlite3.Error:
        conversations_count = 0
    finally:
        connection.close()

    return JsonResponse({
        "ok": True,
        "ollama": {
            "ok": ollama_ok,
            "model": active_model,
            "active_model": active_model,
            "installed_count": len(models),
        },
        "voice": voice_light,
        "wake_daemon": read_wake_status(),
        "agy": agy_status(force=force),
        "vault": vault_summary,
        "projects": projects_summary,
        "desktop": {
            "window_count": len(wins),
            "active_window": active_win,
        },
        "guardian": {"pending_count": pending_count},
        "sentinel": sentinel,
        "conversations_count": conversations_count,
    })


def capabilities_status(request):
    config = _config()
    ollama_ok, models = get_ollama_models()
    active_model = select_best_chat_model(models)
    ollama_status = {
        "ok": ollama_ok,
        "model": active_model,
        "active_model": active_model,
        "installed_models": models,
        "server": os.getenv("OROS_OLLAMA_URL", "http://127.0.0.1:11434"),
    }
    openjarvis_info = runtime_info()
    return JsonResponse({
        "ok": True,
        "runtime": "OpenJarvis",
        "runtime_info": openjarvis_info,
        "runtime_source": str(ROOT / "vendor" / "OpenJarvis"),
        "vault": config["vault"],
        "browser_mode": config["browser_mode"],
        "browser_preferred": config.get("browser_preferred", "zen-browser"),
        "autonomy": config["autonomy"],
        "desktop": "Hyprland",
        "active_windows": active_windows(),
        "ollama": ollama_status,
        "agy": agy_status(),
        "voice": voice_status(),
        "wake_daemon": read_wake_status(),
    })


@csrf_exempt
def screen_capture(request):
    if request.method != "POST":
        return JsonResponse({"error": "Use POST."}, status=405)
    result = capture_screen(_config()["capture_dir"])
    if not result["ok"]:
        return JsonResponse(result, status=503)
    result.pop("base64", None)
    result["download_url"] = "/api/capabilities/screen/image"
    return JsonResponse(result)


def screen_image(request):
    path = Path(_config()["capture_dir"]) / "screen.png"
    if not path.is_file():
        return HttpResponse(status=404)
    return FileResponse(open(path, "rb"), content_type="image/png")


@csrf_exempt
def desktop_windows(request):
    if request.method != "GET":
        return JsonResponse({"error": "Use GET."}, status=405)
    return JsonResponse({"ok": True, "windows": active_windows()})


@csrf_exempt
def desktop_focus(request):
    if request.method != "POST":
        return JsonResponse({"error": "Use POST."}, status=405)
    payload = _json(request)
    address = str(payload.get("address", "")).strip()
    query = str(payload.get("match", "")).strip()
    if not address and query:
        win = find_window(query)
        address = win["address"] if win else ""
    if not address:
        return JsonResponse({"ok": False, "error": "Window address or match query is required."}, status=400)
    authorization, denied = _authorize_or_reject(
        Guardian(),
        f"focus window {query or address}",
        address,
        str(payload.get("approval_id", "")).strip(),
        handler_name="desktop_action",
        handler_args={"op": "focus_window", "focus_window": query or address, "match": query},
        origin="desktop",
    )
    if denied is not None:
        return denied
    res = focus_window(address)
    _complete_inline_task(authorization.get("task_id"), source="desktop_focus", outcome=res)
    return JsonResponse(res, status=200 if res.get("ok") else 400)


@csrf_exempt
def desktop_open(request):
    if request.method != "POST":
        return JsonResponse({"error": "Use POST."}, status=405)
    payload = _json(request)
    url = str(payload.get("url", "")).strip()
    if not url:
        return JsonResponse({"error": "URL is required."}, status=400)
    match = str(payload.get("match", "")).strip()
    authorization, denied = _authorize_or_reject(
        Guardian(),
        "open browser",
        url,
        str(payload.get("approval_id", "")).strip(),
        handler_name="desktop_action",
        handler_args={"op": "open_url", "url": url, "match": match},
        origin="desktop",
    )
    if denied is not None:
        return denied
    existing = find_window(match) if match else None
    if existing:
        focus_result = focus_window(existing["address"])
        if focus_result["ok"]:
            open_result = open_url(url)
            res = {"ok": True, "existing_window": existing, "focused": True, "open": open_result}
            _complete_inline_task(authorization.get("task_id"), source="desktop_open", outcome=res)
            return JsonResponse(res)
    res = {"ok": True, "existing_window": None, "open": open_url(url)}
    _complete_inline_task(authorization.get("task_id"), source="desktop_open", outcome=res)
    return JsonResponse(res)


def browser_sessions(request):
    return JsonResponse({"ok": True, "sessions": find_chrome_debug_sessions()})


@csrf_exempt
def browser_navigate(request):
    if request.method != "POST":
        return JsonResponse({"error": "Use POST."}, status=405)
    payload = _json(request)
    url = str(payload.get("url", "")).strip()
    port = payload.get("port")
    if not url:
        return JsonResponse({"error": "URL is required."}, status=400)
    authorization, denied = _authorize_or_reject(
        Guardian(),
        "open browser",
        url,
        str(payload.get("approval_id", "")).strip(),
        handler_name="desktop_action",
        handler_args={"op": "open_url", "url": url},
        origin="browser",
    )
    if denied is not None:
        return denied
    if port:
        result = navigate_existing_browser(int(port), url)
    else:
        result = open_url(url)
    _complete_inline_task(authorization.get("task_id"), source="browser_navigate", outcome=result)
    return JsonResponse(result, status=200 if result.get("ok") else 400)


@csrf_exempt
def guardian_requests(request):
    guardian = Guardian()
    if request.method == "GET":
        try:
            from .app import bootstrap

            if bootstrap._APP_SINGLETON is not None:
                bootstrap._APP_SINGLETON.background_runtime.reconcile_pending_approvals(guardian)
        except Exception:
            pass
        return JsonResponse({"ok": True, "pending": guardian.pending(), "audit": guardian.audit()})
    if request.method != "POST":
        return JsonResponse({"error": "Use GET or POST."}, status=405)
    payload = _json(request)
    action = str(payload.get("action", "")).strip()
    resource = str(payload.get("resource", "")).strip()
    if not action:
        return JsonResponse({"error": "Action is required."}, status=400)
    if payload.get("create_task"):
        from .runtime.background.task_approval_lifecycle import request_task_approval

        handler_name = str(payload.get("handler_name") or "antigravity_task").strip()
        handler_args = payload.get("handler_args") if isinstance(payload.get("handler_args"), dict) else None
        if handler_args is None and handler_name == "antigravity_task":
            raw_dir = resource or str(ROOT)
            p = Path(raw_dir).expanduser()
            if not p.is_absolute():
                candidate = Path.home() / "dev" / raw_dir
                p = candidate if candidate.is_dir() else ROOT / raw_dir
            handler_args = {
                "request": {
                    "prompt": action,
                    "project_dir": str(p.resolve(strict=False)),
                    "mode": "accept-edits",
                    "sandbox": True,
                    "timeout_seconds": 900,
                }
            }
        auth = request_task_approval(
            action=action,
            resource=resource,
            handler_name=handler_name,
            handler_args=handler_args or {},
            origin=str(payload.get("origin") or "tasks_module"),
            title=action,
            require_approval=bool(payload.get("require_approval", True)),
            guardian=guardian,
        )
        return JsonResponse({"ok": not auth.get("blocked", False), **auth}, status=403 if auth.get("blocked") else 200)
    # AUD-01: a client may only create a pending record here; approval
    # happens exclusively through POST /api/guardian/<id>/approve.
    return JsonResponse({"ok": True, **guardian.authorize(action, resource, reason=str(payload.get("reason", "")), require_approval=bool(payload.get("require_approval", False)))})


@csrf_exempt
def guardian_approve(request, record_id):
    if request.method != "POST":
        return JsonResponse({"error": "Use POST."}, status=405)
    from .runtime.background.task_approval_lifecycle import approve_and_enqueue_task

    payload = _json(request)
    result, status_code = approve_and_enqueue_task(
        record_id,
        approved_by=str(payload.get("approved_by") or "operator"),
        execute=bool(payload.get("execute", False)),
    )
    return JsonResponse(result, status=status_code)


@csrf_exempt
def guardian_reject(request, record_id):
    if request.method != "POST":
        return JsonResponse({"error": "Use POST."}, status=405)
    from .runtime.background.task_approval_lifecycle import reject_or_revoke_task_approval

    result, status_code = reject_or_revoke_task_approval(record_id, action_type="reject")
    return JsonResponse(result, status=status_code)


@csrf_exempt
def guardian_revoke(request, record_id):
    """V-05: invalidate a pending or approved-but-unused approval."""
    if request.method != "POST":
        return JsonResponse({"error": "Use POST."}, status=405)
    from .runtime.background.task_approval_lifecycle import reject_or_revoke_task_approval

    payload = _json(request)
    result, status_code = reject_or_revoke_task_approval(
        record_id,
        action_type="revoke",
        revoked_by=str(payload.get("revoked_by") or "operator"),
    )
    return JsonResponse(result, status=status_code)


@csrf_exempt
def guardian_rules(request):
    """Manage operator-configured trusted/blocked/require_approval command rules."""
    from .app.bootstrap import get_application
    from .config.config_manager import ConfigError
    from .config.schema import GuardCommandRule
    from .security.command_policy import (
        ALLOWLISTED_EXECUTABLES,
        IMMUTABLE_BLOCKED_EXECUTABLES,
        INTERPRETER_OR_RUNNER_EXECUTABLES,
        NEVER_TRUST_EXECUTABLES,
    )

    app = get_application()
    cfg = app.context.config_manager.get()
    if request.method == "GET":
        return JsonResponse({
            "ok": True,
            "rules": [r.model_dump(mode="json") for r in cfg.permissions.command_rules],
            "blocked_shell_patterns": list(cfg.permissions.blocked_shell_patterns),
            "allowed_shell_dirs": list(cfg.permissions.allowed_shell_dirs),
            "allowlisted_executables": sorted(ALLOWLISTED_EXECUTABLES),
            "immutable_blocked": sorted(IMMUTABLE_BLOCKED_EXECUTABLES),
            "never_trust": sorted(NEVER_TRUST_EXECUTABLES),
            "require_scoped_match": sorted(INTERPRETER_OR_RUNNER_EXECUTABLES),
        })
    if request.method != "POST":
        return JsonResponse({"error": "Use GET or POST."}, status=405)
    payload = _json(request)
    try:
        rule = GuardCommandRule(
            mode=str(payload.get("mode") or payload.get("effect") or "").strip(),
            pattern=str(payload.get("pattern", "")).strip(),
            match=str(payload.get("match") or payload.get("match_type") or "prefix").strip(),
            allowed_dirs=[str(d).strip() for d in (payload.get("allowed_dirs") or []) if str(d).strip()],
            note=str(payload.get("note") or payload.get("reason") or "").strip(),
            created_by=str(payload.get("created_by") or "operator").strip(),
        )
    except Exception as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)

    updated_rules = [r.model_dump(mode="json") for r in cfg.permissions.command_rules]
    updated_rules.append(rule.model_dump(mode="json"))
    try:
        app.context.config_manager.update(
            {"permissions": {"command_rules": updated_rules}},
            persist=bool(getattr(app.context.config_manager, "_repository", None)),
            updated_by="operator",
        )
    except ConfigError as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)
    return JsonResponse({"ok": True, "rule": rule.model_dump(mode="json")}, status=201)


@csrf_exempt
def guardian_rule_detail(request, rule_id):
    if request.method != "DELETE":
        return JsonResponse({"error": "Use DELETE."}, status=405)
    from .app.bootstrap import get_application

    app = get_application()
    cfg = app.context.config_manager.get()
    remaining = [r.model_dump(mode="json") for r in cfg.permissions.command_rules if r.id != rule_id]
    if len(remaining) == len(cfg.permissions.command_rules):
        return JsonResponse({"ok": False, "error": "Regra não encontrada."}, status=404)
    app.context.config_manager.update(
        {"permissions": {"command_rules": remaining}},
        persist=bool(getattr(app.context.config_manager, "_repository", None)),
        updated_by="operator",
    )
    return JsonResponse({"ok": True, "deleted": rule_id})


@csrf_exempt
def guardian_rules_test(request):
    if request.method != "POST":
        return JsonResponse({"error": "Use POST."}, status=405)
    from .app.bootstrap import get_application
    from .security.command_policy import evaluate_shell_policy, split_command_tokens

    payload = _json(request)
    command = str(payload.get("command") or "").strip()
    working_dir = str(payload.get("working_dir") or "").strip() or None
    if not command:
        return JsonResponse({"ok": False, "error": "command is required."}, status=400)
    cfg = get_application().context.config_manager.get()
    tokens = split_command_tokens(command)
    outcome = evaluate_shell_policy(
        tokens[0] if tokens else "",
        tokens[1:],
        working_dir,
        rules=cfg.permissions.command_rules,
        blocked_patterns=cfg.permissions.blocked_shell_patterns,
        max_auto_permission=cfg.permissions.default_max_auto,
    )
    return JsonResponse({
        "ok": True,
        "decision": outcome.decision,
        "permission": outcome.permission.value,
        "risk_level": outcome.risk_level,
        "reason": outcome.reason,
        "matched_rule_id": outcome.matched_rule_id,
        "matched_rule_mode": outcome.matched_rule_mode,
    })


def context_active(request):
    return JsonResponse(context_snapshot())


def sentinel_status(request):
    force = request.GET.get("refresh") in {"1", "true", "yes"}
    return JsonResponse(sentinel_snapshot(force=force))


def system_telemetry(request):
    return JsonResponse(telemetry_snapshot())


@csrf_exempt
def war_room(request):
    if request.method != "POST":
        return JsonResponse({"error": "Use POST."}, status=405)
    payload = _json(request)
    project = str(payload.get("project", "")).strip()
    note = str(payload.get("note", ""))
    if not project:
        return JsonResponse({"error": "Project path is required."}, status=400)
    return JsonResponse(start_war_room(project, note))


@csrf_exempt
def vault_graph(request):
    try:
        return JsonResponse(_vault().graph())
    except (VaultError, OSError) as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)


@csrf_exempt
def vault_garden(request):
    try:
        return JsonResponse(_vault().daily_garden())
    except (VaultError, OSError) as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)


@csrf_exempt
def vault_frontmatter(request):
    path = str(request.GET.get("path", "")).strip()
    if not path:
        return JsonResponse({"error": "path is required."}, status=400)
    try:
        return JsonResponse(_vault().frontmatter(path))
    except (VaultError, OSError) as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)


def _format_research_output(query: str, session, max_results: int, save_to_vault: bool) -> dict:
    results = [
        {
            "title": src.title,
            "url": src.url,
            "snippet": src.snippet or src.text[:300],
            "source": src.source,
        }
        for src in session.sources[:max_results]
    ]
    extracted = [
        {
            "ok": True,
            "url": src.url,
            "title": src.title,
            "text": src.text,
            "snippet": src.snippet,
            "isolated_record": src.isolated_record,
            "source": src.source,
        }
        for src in session.sources
    ]
    report = None
    if save_to_vault:
        try:
            report = create_report(query, results, _vault().root)
        except Exception:
            report = None
    return {"results": results, "extracted": extracted, "report": report}


@csrf_exempt
def research(request):
    if request.method != "POST":
        return JsonResponse({"error": "Use POST."}, status=405)
    if _is_strict_offline():
        return JsonResponse({"ok": False, "error": "blocked_offline", "results": [], "extracted": []}, status=403)
    payload = _json(request)
    query = str(payload.get("query", "")).strip()
    if not query:
        return JsonResponse({"error": "Research query is required."}, status=400)
    max_results = int(payload.get("max_results", 8))
    save_to_vault = bool(payload.get("save_to_vault", True))
    from .observability.tracing import traced_endpoint

    with traced_endpoint(
        "research",
        "research.run",
        component="api.views",
        input_summary=query,
        attributes={"max_results": max_results, "save_to_vault": save_to_vault},
    ) as sp:
        try:
            # Caminho primário: O.R.O.S. Research Runtime (busca paralela + extração seletiva + Evidence Graph)
            runtime = _get_research_runtime()
            session_id = runtime.start(query)
            session = runtime.execute(session_id)
            _save_research_session(session)

            formatted = _format_research_output(query, session, max_results, save_to_vault)
            q_tokens = [w for w in query.lower().split() if len(w) >= 4]
            has_relevance = (
                not q_tokens
                or any(
                    any(tok in f"{r.get('title', '')} {r.get('snippet', '')}".lower() for tok in q_tokens)
                    for r in formatted["results"]
                )
            )
            warning_msg = (
                "A fonte web não retornou resultados para essa consulta."
                if not formatted["results"]
                else (
                    "As fontes retornadas não contêm os termos principais da consulta (baixa relevância)."
                    if not has_relevance
                    else ""
                )
            )
            if isinstance(sp, dict):
                rcount = len(formatted.get("results") or [])
                sp["attributes"]["runtime"] = "oros_research_runtime"
                sp["attributes"]["results_count"] = rcount
                sp["attributes"]["low_relevance"] = bool(formatted["results"] and not has_relevance)
                sp["attributes"]["effect_verified"] = bool(rcount > 0 and has_relevance)
                sp["attributes"]["output_summary"] = f"{rcount} resultados" + (" (baixa relevância)" if formatted["results"] and not has_relevance else "")
            return JsonResponse({
                "ok": True,
                "query": query,
                "session_id": session_id,
                **formatted,
                "evidence_graph": session.evidence_graph,
                "low_relevance": bool(formatted["results"] and not has_relevance),
                "warning": warning_msg,
                "runtime": "oros_research_runtime",
            })
        except Exception as exc:
            # Fallback legado (scraping direto DuckDuckGo) se o runtime estiver indisponível
            try:
                results = research_search(query, max_results)
                extracted = []
                for result in results[: min(5, len(results))]:
                    try:
                        item = research_extract(result["url"])
                        if item["ok"]:
                            extracted.append(item)
                    except Exception:
                        continue
                report = None
                if save_to_vault:
                    try:
                        report = create_report(query, results, _vault().root)
                    except Exception:
                        report = None
                if isinstance(sp, dict):
                    sp["attributes"]["runtime"] = "legacy_duckduckgo_fallback"
                    sp["attributes"]["results_count"] = len(results)
                return JsonResponse({
                    "ok": True,
                    "query": query,
                    "results": results,
                    "extracted": extracted,
                    "report": report,
                    "warning": "A fonte web não retornou resultados para essa consulta." if not results else "",
                    "runtime": "legacy_duckduckgo_fallback",
                })
            except Exception as exc2:
                if isinstance(sp, dict):
                    sp["status"] = "error"
                return JsonResponse({"ok": False, "error": str(exc2)}, status=502)


@csrf_exempt
def research_stream(request):
    """Pesquisa com streaming de progresso via SSE (Server-Sent Events).

    Envia eventos incrementais: planning, searching, adaptive_search,
    reranking, evidence, completed. O frontend pode renderizar cada etapa
    à medida que ocorre, sem esperar a pesquisa inteira terminar.
    """
    if request.method != "POST":
        return JsonResponse({"error": "Use POST."}, status=405)
    if _is_strict_offline():
        return JsonResponse({"ok": False, "error": "blocked_offline"}, status=403)
    payload = _json(request)
    query = str(payload.get("query", "")).strip()
    if not query:
        return JsonResponse({"error": "Research query is required."}, status=400)
    max_results = int(payload.get("max_results", 8))
    save_to_vault = bool(payload.get("save_to_vault", True))

    def event_stream():
        from .observability.tracing import traced_endpoint

        runtime = None
        session_id = None
        terminal = False
        with traced_endpoint(
            "research",
            "research.stream",
            component="api.views",
            input_summary=query,
            attributes={"max_results": max_results, "save_to_vault": save_to_vault},
        ) as sp:
            try:
                runtime = _get_research_runtime()
                session_id = runtime.start(query)
                yield f"data: {json.dumps({'event': 'started', 'session_id': session_id, 'query': query}, ensure_ascii=False)}\n\n"
                for event_name, data in runtime._execute_stream(
                    runtime._sessions[session_id]
                ):
                    payload_out = {"event": event_name, **data}
                    if event_name in ("completed", "error"):
                        terminal = True
                    if event_name == "completed":
                        # Adiciona campos esperados pelo frontend (results/extracted/report)
                        session = runtime._sessions[session_id]
                        _save_research_session(session)
                        payload_out.update(_format_research_output(query, session, max_results, save_to_vault))
                        payload_out["warning"] = (
                            "Nenhuma fonte disponível." if session.semantics == "unavailable"
                            else "Fontes consultadas sem resultados." if session.semantics == "empty"
                            else ""
                        )
                        payload_out["runtime"] = "oros_research_runtime"
                        if isinstance(sp, dict):
                            sp["attributes"]["output_summary"] = f"session={session_id}"
                    yield f"data: {json.dumps(payload_out, ensure_ascii=False)}\n\n"
                if not terminal:
                    raise RuntimeError("Pesquisa encerrada sem evento terminal")
            except Exception:
                research_logger.exception("Falha no stream de pesquisa %s", session_id)
                if isinstance(sp, dict):
                    sp["status"] = "error"
                if runtime is not None and session_id in runtime._sessions:
                    session = runtime._sessions[session_id]
                    session.status = "failed"
                    session.semantics = "error"
                yield f"data: {json.dumps({'event': 'error', 'session_id': session_id, 'semantics': 'error', 'status': 'failed', 'error': 'Falha interna ao executar a pesquisa.'}, ensure_ascii=False)}\n\n"

    return StreamingHttpResponse(
        event_stream(),
        content_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@csrf_exempt
def code_task(request):
    if request.method != "POST":
        return JsonResponse({"error": "Use POST."}, status=405)
    payload = _json(request)
    project = str(payload.get("project", "")).strip()
    command = str(payload.get("command", "")).strip()
    task = str(payload.get("task", "")).strip()
    engine = str(payload.get("engine", "")).strip().lower()
    if not project:
        return JsonResponse({"error": "Project path is required."}, status=400)

    if engine == "agy" or payload.get("use_agy"):
        prompt = task or command
        if not prompt:
            return JsonResponse({"error": "Task prompt is required for Antigravity CLI."}, status=400)
        mode = str(payload.get("mode", "accept-edits")).strip() or "accept-edits"
        authorization, denied = _authorize_or_reject(
            Guardian(), f"run agy {prompt}", project,
            str(payload.get("approval_id", "")).strip(),
            handler_name="antigravity_task",
            handler_args={"request": {"prompt": prompt, "project_dir": project, "mode": mode, "sandbox": True, "timeout_seconds": int(payload.get("timeout", 300))}},
            origin="projects",
            title=f"Antigravity: {prompt[:80]}",
        )
        if denied is not None:
            return denied
        if payload.get("background"):
            res = submit_agy_job(prompt, project, mode=mode)
            _complete_inline_task(authorization.get("task_id"), source="code_task", outcome=res)
            return JsonResponse(res, status=202 if res.get("ok") else 400)
        res = run_antigravity_task(
            prompt,
            project,
            mode=mode,
            timeout=int(payload.get("timeout", 300)),
        )
        _complete_inline_task(authorization.get("task_id"), source="code_task", outcome=res)
        return JsonResponse(res, status=200 if res.get("ok") else 400)

    project_path = Path(project).expanduser().resolve()
    if not project_path.is_dir():
        return JsonResponse({"error": "Project directory does not exist."}, status=400)
    if not any(project_path == Path(item).resolve() or project_path.is_relative_to(Path(item).resolve()) for item in _config()["allowed_shell_dirs"]):
        return JsonResponse({"error": "Project is outside the OROS allowlist."}, status=403)
    if not command:
        if (project_path / "pyproject.toml").exists():
            command = "python -m pytest -q"
        elif (project_path / "package.json").exists():
            command = "npm test -- --run"
        elif (project_path / "Cargo.toml").exists():
            command = "cargo test"
        elif (project_path / "go.mod").exists():
            command = "go test ./..."
        else:
            return JsonResponse({"error": "No test command could be inferred."}, status=400)
    from .security.command_policy import split_command_tokens

    tokens = split_command_tokens(command)
    head = tokens[0].rsplit("/", 1)[-1] if tokens and "/" in tokens[0] else (tokens[0] if tokens else "")
    authorization, denied = _authorize_or_reject(
        Guardian(),
        f"run {task or command}",
        str(project_path),
        str(payload.get("approval_id", "")).strip(),
        handler_name="terminal_command",
        handler_args={"command": head, "args": tokens[1:], "working_dir": str(project_path), "timeout_seconds": float(payload.get("timeout", 300)), "max_output_bytes": 262144},
        origin="projects",
    )
    if denied is not None:
        return denied
    res = {"ok": True, "project": str(project_path), "command": command, **run_command(command, str(project_path), int(payload.get("timeout", 300)))}
    _complete_inline_task(authorization.get("task_id"), source="code_task", outcome=res)
    return JsonResponse(res)


@csrf_exempt
def code_agy(request):
    """Direct endpoint to execute coding tasks via Antigravity CLI (`agy`)."""
    if request.method == "GET":
        return JsonResponse({"ok": True, **agy_status()})
    if request.method != "POST":
        return JsonResponse({"error": "Use GET or POST."}, status=405)
    payload = _json(request)
    prompt = str(payload.get("prompt") or payload.get("task") or "").strip()
    project = str(payload.get("project") or payload.get("project_path") or "/home/borges/dev/oros").strip()
    mode = str(payload.get("mode", "accept-edits")).strip() or "accept-edits"
    model = str(payload.get("model", "")).strip()
    effort = str(payload.get("effort", "")).strip()
    timeout = int(payload.get("timeout", 300))
    if not prompt:
        return JsonResponse({"ok": False, "error": "prompt is required."}, status=400)

    from .observability.tracing import traced_endpoint

    with traced_endpoint(
        "coding",
        "coding.antigravity",
        component="api.views",
        input_summary=prompt,
        attributes={"project": project, "mode": mode},
    ) as csp:
        # AUD-01/03: agy writes code with accept-edits by default — same
        # pending-then-consume gate as terminal. GET stays a status probe.
        authorization, denied = _authorize_or_reject(
            Guardian(),
            f"run agy {prompt}",
            project,
            str(payload.get("approval_id", "")).strip(),
            handler_name="antigravity_task",
            handler_args={"request": {"prompt": prompt, "project_dir": project, "mode": mode, "sandbox": True, "timeout_seconds": timeout}},
            origin="projects",
            title=f"Antigravity: {prompt[:80]}",
        )
        if denied is not None:
            if isinstance(csp, dict):
                csp["status"] = "awaiting_approval"
                csp["approval_id"] = authorization.get("id")
                csp["task_id"] = authorization.get("task_id")
            return denied

        if payload.get("background"):
            res = submit_agy_job(prompt, project, mode=mode, model=model, effort=effort, timeout=timeout)
            _complete_inline_task(authorization.get("task_id"), source="code_agy", outcome=res)
            return JsonResponse(res, status=202 if res.get("ok") else 400)
        res = run_antigravity_task(prompt, project, mode=mode, model=model, effort=effort, timeout=timeout)
        _complete_inline_task(authorization.get("task_id"), source="code_agy", outcome=res)
        return JsonResponse(res, status=200 if res.get("ok") else 400)


def code_jobs(request):
    return JsonResponse({"ok": True, "jobs": list_agy_jobs()})


def code_job_detail(request, job_id):
    job = get_agy_job(job_id)
    if not job:
        return JsonResponse({"ok": False, "error": "Job not found."}, status=404)
    return JsonResponse({"ok": True, "job": job})


def voice_status_view(request):
    status = voice_status()
    active = get_voice_configuration_manager().get()
    status.setdefault("tts", {})["active_voice"] = active.voice_id
    status["active_voice_config"] = active.model_dump()
    return JsonResponse(status)


@csrf_exempt
def voice_config_view(request):
    if request.method == "GET":
        active = get_voice_configuration_manager().get()
        return JsonResponse({"ok": True, **load_voice_config(),
                             "voice": active.voice_id, "rate": active.rate_percent,
                             "active_voice_config": active.model_dump()})
    if request.method != "POST":
        return JsonResponse({"error": "Use GET or POST."}, status=405)
    payload = _json(request)
    active = get_voice_configuration_manager()
    if payload.get("voice") is not None or payload.get("rate") is not None:
        try:
            active.update_selection(voice_id=payload.get("voice"), rate=payload.get("rate"),
                                    validate_capabilities=True)
        except (ValueError, TypeError) as exc:
            return JsonResponse({"ok": False, "error": str(exc)}, status=400)
    cfg = save_voice_config(
        voice=payload.get("voice"),
        rate=payload.get("rate"),
        elevenlabs_api_key=payload.get("elevenlabs_api_key"),
        elevenlabs_voice_id=payload.get("elevenlabs_voice_id"),
        stt_model=payload.get("stt_model"),
        asr_engine=payload.get("asr_engine"),
    )
    if payload.get("stt_model") or payload.get("asr_engine"):
        from backend.app import bootstrap

        if bootstrap._APP_SINGLETON is not None:
            config_manager = bootstrap._APP_SINGLETON.context.config_manager
            patch: dict[str, Any] = {}
            if payload.get("stt_model"):
                patch["speech"] = {"default_model": cfg["stt_model"]}
            if payload.get("asr_engine"):
                patch["voice"] = {"asr": {"engine": cfg["asr_engine"]}}
            if patch:
                config_manager.update(
                    patch,
                    persist=config_manager._repository is not None,
                    updated_by="voice_settings",
                )
    return JsonResponse({"ok": True, **cfg, "active_voice_config": active.get().model_dump()})


@csrf_exempt
def personality_config_view(request):
    from backend.app import bootstrap

    app = bootstrap._APP_SINGLETON
    if app is None:
        return JsonResponse({"ok": False, "error": "Configuração de personalidade indisponível."}, status=503)
    config_manager = app.context.config_manager

    if request.method == "GET":
        return JsonResponse({"ok": True, "custom_instructions": config_manager.get().personality.custom_instructions})
    if request.method != "POST":
        return JsonResponse({"ok": False, "error": "Use GET ou POST."}, status=405)

    payload = _json(request)
    instructions = payload.get("custom_instructions", "")
    if not isinstance(instructions, str) or len(instructions) > 1000:
        return JsonResponse({"ok": False, "error": "As instruções devem ter até 1000 caracteres."}, status=400)

    try:
        updated = config_manager.update(
            {"personality": {"custom_instructions": instructions.strip()}},
            persist=config_manager._repository is not None,
            updated_by="memory_personality_editor",
        )
    except (ValueError, TypeError) as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)
    return JsonResponse({"ok": True, "custom_instructions": updated.personality.custom_instructions})


@csrf_exempt
def user_preferences_view(request):
    """Load or save full UI & voice customizations to data/user.json."""
    if request.method == "GET":
        resp = JsonResponse({"ok": True, "preferences": load_user_preferences()})
        resp["Cache-Control"] = "no-store"
        return resp
    if request.method not in {"POST", "PUT"}:
        return JsonResponse({"error": "Use GET, POST or PUT."}, status=405)
    payload = _json(request)
    if not payload and request.body:
        try:
            raw = json.loads(request.body.decode("utf-8"))
            if isinstance(raw, dict):
                payload = raw
        except (UnicodeDecodeError, json.JSONDecodeError):
            payload = {}
    if not isinstance(payload, dict):
        payload = {}
    replace = bool(payload.get("replace", False))
    updates = payload.get("preferences") if isinstance(payload.get("preferences"), dict) else payload
    saved = save_user_preferences(updates, replace=replace)
    resp = JsonResponse({"ok": True, "preferences": saved})
    resp["Cache-Control"] = "no-store"
    return resp


@csrf_exempt
def voice_warmup(request):
    if request.method != "POST":
        return JsonResponse({"error": "Use POST."}, status=405)
    started = warmup_stt_async()
    llm_warming = warmup_llm_async()
    return JsonResponse({"ok": True, "warming": started, "llm_warming": llm_warming, "llm_warmup": get_warmup_state(), **voice_status()})


@csrf_exempt
def voice_ui_state(request):
    """Track browser UI voice capture/playback so the background wake daemon avoids double-replies."""
    if request.method == "GET":
        return JsonResponse({"ok": True, "active": is_ui_voice_active()})
    if request.method != "POST":
        return JsonResponse({"error": "Use GET or POST."}, status=405)
    payload = _json(request)
    if not payload and request.body:
        try:
            raw = json.loads(request.body.decode("utf-8"))
            if isinstance(raw, dict):
                payload = raw
        except (UnicodeDecodeError, json.JSONDecodeError):
            payload = {}
    active = bool(payload.get("active", False))
    try:
        ttl = max(2.0, min(60.0, float(payload.get("ttl", 18.0))))
    except (TypeError, ValueError):
        ttl = 18.0
    state = set_ui_voice_active(active, ttl_seconds=ttl, source=str(payload.get("source", "ui")))
    return JsonResponse({"ok": True, **state})


@csrf_exempt
def voice_transcribe(request):
    """Transcribe uploaded browser microphone audio via local Faster-Whisper."""
    if request.method != "POST":
        return JsonResponse({"error": "Use POST."}, status=405)
    set_ui_voice_active(True, ttl_seconds=18.0, source="transcribe")
    language = str(request.POST.get("language") or request.GET.get("language") or "pt").strip()
    upload = request.FILES.get("audio")
    if upload is not None:
        audio_bytes = upload.read()
        mime_type = upload.content_type or "audio/webm"
    else:
        audio_bytes = request.body or b""
        mime_type = request.content_type or "audio/webm"
    result = transcribe_audio(audio_bytes, mime_type=mime_type, language=language)
    return JsonResponse(result, status=200 if result.get("ok") else 500)


@csrf_exempt
def voice_speak(request):
    """Synthesize speech (Edge Multilingual HD IPv4, Piper Local WAV, or ElevenLabs MP3)."""
    if request.method != "POST":
        return JsonResponse({"error": "Use POST."}, status=405)
    payload = _json(request)
    text = str(payload.get("text", "")).strip()
    voice = str(payload.get("voice", "")).strip()
    rate = str(payload.get("rate", "")).strip()
    if not text:
        return JsonResponse({"error": "text is required."}, status=400)
    selected = get_voice_configuration_manager().get()
    if (voice and voice != selected.voice_id) or (rate and rate != selected.rate_percent):
        return JsonResponse({"ok": False, "error": "Requested voice/rate differs from Config."}, status=409)
    set_ui_voice_active(True, ttl_seconds=16.0, source="speak")
    try:
        result = get_voice_manager().synthesize(text)
    except Exception as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=503)
    response = HttpResponse(result.audio, content_type=result.mime_type)
    response["Cache-Control"] = "no-store"
    response["X-OROS-Voice-Requested"] = selected.voice_id
    response["X-OROS-Voice-Used"] = result.voice_id
    response["X-OROS-Voice-Engine"] = result.provider_id
    response["X-OROS-Voice-Fallback"] = "0"
    return response


@csrf_exempt
def voice_speak_stream(request):
    """Stream synthesized audio chunks immediately for ultra-low time-to-first-audio."""
    if request.method == "GET":
        text = str(request.GET.get("text", "")).strip()
        voice = str(request.GET.get("voice", "")).strip()
        rate = str(request.GET.get("rate", "")).strip()
    elif request.method == "POST":
        payload = _json(request)
        text = str(payload.get("text", "")).strip()
        voice = str(payload.get("voice", "")).strip()
        rate = str(payload.get("rate", "")).strip()
    else:
        return JsonResponse({"error": "Use GET or POST."}, status=405)
    if not text:
        return JsonResponse({"error": "text is required."}, status=400)
    selected = get_voice_configuration_manager().get()
    if (voice and voice != selected.voice_id) or (rate and rate != selected.rate_percent):
        return JsonResponse({"ok": False, "error": "Requested voice/rate differs from Config."}, status=409)
    set_ui_voice_active(True, ttl_seconds=16.0, source="speak-stream")
    # Fetch the first chunk before sending headers so an immediately failed
    # selected voice is reported as 503.
    try:
        stream = get_voice_manager().stream(text)
        first = next(stream)
    except StopIteration:
        return JsonResponse({"ok": False, "error": "TTS returned no audio."}, status=503)
    except Exception as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=503)
    chunks = itertools.chain((first,), stream)
    mime = "audio/wav" if selected.provider_id in {"piper", "simulated"} else "audio/mpeg"
    response = StreamingHttpResponse(chunks, content_type=mime)
    response["Cache-Control"] = "no-store"
    response["X-Accel-Buffering"] = "no"
    return response


def wake_status_view(request):
    return JsonResponse({"ok": True, **read_wake_status()})


@csrf_exempt
def wake_toggle_view(request):
    if request.method != "POST":
        return JsonResponse({"error": "Use POST."}, status=405)
    payload = _json(request)
    action = str(payload.get("action", "toggle")).strip().lower()
    current = read_wake_status()
    if action == "start" or (action == "toggle" and not current.get("running")):
        return JsonResponse(start_wake_daemon_process())
    return JsonResponse(stop_wake_daemon_process())


def google_status(request):
    openjarvis_config = Path.home() / ".openjarvis"
    connectors = openjarvis_config / "connectors"
    available = []
    if connectors.exists():
        available = sorted(path.stem for path in connectors.glob("*.json"))
    return JsonResponse({
        "ok": True,
        "configured_connectors": available,
        "supported": ["gmail", "gcalendar", "gdrive", "gcontacts", "gtasks"],
        "setup": "Use 'jarvis connect gdrive' or the OpenJarvis connector UI.",
    })


@csrf_exempt
def vault_notes(request):
    if request.method != "GET":
        return JsonResponse({"error": "Use GET."}, status=405)
    directory = str(request.GET.get("directory", "")).strip()
    query = str(request.GET.get("query", "")).strip()
    try:
        vault = _vault()
        payload = vault.search(query) if query else vault.list_notes(directory)
        return JsonResponse({"ok": True, "notes": payload})
    except (VaultError, OSError) as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)


@csrf_exempt
def terminal_run(request):
    if request.method != "POST":
        return JsonResponse({"error": "Use POST."}, status=405)
    from .security.command_policy import split_command_tokens

    payload = _json(request)
    command = str(payload.get("command", "")).strip()
    working_dir = str(payload.get("working_dir", "/home/borges/dev")).strip()
    timeout = int(payload.get("timeout", 60))
    approval_id = str(payload.get("approval_id", "")).strip()
    action = f"run {command}"
    blocked_err = validate_command(command, working_dir=working_dir)
    if blocked_err:
        return JsonResponse({"ok": False, "error": blocked_err}, status=403)
    tokens = split_command_tokens(command)
    head = tokens[0].rsplit("/", 1)[-1] if tokens and "/" in tokens[0] else (tokens[0] if tokens else "")
    from .observability.tracing import traced_endpoint

    with traced_endpoint(
        "terminal",
        "terminal.run",
        component="api.views",
        input_summary=command,
        attributes={"working_dir": working_dir},
    ) as tsp:
        authorization, denied = _authorize_or_reject(
            Guardian(),
            action,
            working_dir,
            approval_id,
            handler_name="terminal_command",
            handler_args={"command": head, "args": tokens[1:], "working_dir": working_dir, "timeout_seconds": float(timeout), "max_output_bytes": 262144},
            origin="terminal",
        )
        if denied is not None:
            if isinstance(tsp, dict):
                tsp["status"] = "awaiting_approval"
                tsp["approval_id"] = authorization.get("id")
                tsp["task_id"] = authorization.get("task_id")
            return denied
        res = run_command(command, working_dir, timeout)
        _complete_inline_task(authorization.get("task_id"), source="terminal_run", outcome=res)
        if isinstance(tsp, dict):
            tsp["attributes"]["returncode"] = res.get("returncode")
            tsp["attributes"]["output_summary"] = f"rc={res.get('returncode')}"
        status_code = 403 if res.get("status") == "blocked" else 200
        return JsonResponse(res, status=status_code)


@csrf_exempt
def project_snapshot(request):
    force = request.GET.get("refresh") in {"1", "true", "yes"}
    return JsonResponse({"ok": True, "projects": scan_projects(force=force)})


@csrf_exempt
@csrf_exempt
def memory_learnings(request):
    from .memory import list_learnings, save_learning, search_memory
    from .observability.tracing import traced_endpoint

    if request.method == "GET":
        q = (request.GET.get("q") or "").strip()
        if q:
            with traced_endpoint(
                "memory",
                "memory.search",
                component="memory.api",
                input_summary=q,
                attributes={"query": q},
                flow_type="direct_operation",
            ) as sp:
                items = search_memory(q)
                if isinstance(sp, dict):
                    sp["attributes"].update({
                        "hits": len(items),
                        "effect_verified": True,
                        "output_summary": f"{len(items)} resultado(s) para '{q}'",
                    })
        else:
            items = list_learnings()
        return JsonResponse({"ok": True, "learnings": items})
    if request.method == "POST":
        payload = _json(request)
        topic = str(payload.get("topic") or payload.get("title") or "").strip()
        content = str(payload.get("content") or payload.get("body") or "").strip()
        tags = str(payload.get("tags") or payload.get("tier") or "").strip()
        with traced_endpoint(
            "memory",
            "memory.save_learning",
            component="memory.api",
            input_summary=topic,
            attributes={"topic": topic, "tags": tags},
            flow_type="data_mutation",
        ) as sp:
            res = save_learning(topic, content, tags=tags)
            ok = bool(res.get("ok"))
            if isinstance(sp, dict):
                sp["attributes"].update({
                    "slug": res.get("slug"),
                    "ok": ok,
                    "persisted": ok,
                    "effect_verified": ok,
                    "output_summary": f"Memória salva: {res.get('slug')}" if ok else f"Falha ao salvar memória: {res.get('error')}",
                    "evidence": {"kind": "memory_file", "summary": f"slug={res.get('slug')}", "payload": {"slug": res.get("slug"), "ok": ok}} if ok else None,
                })
                if not ok:
                    sp["status"] = "error"
                    sp["error"] = str(res.get("error") or "save_learning failed")
            status = 201 if ok else 400
            return JsonResponse(res, status=status)
    return JsonResponse({"ok": False, "error": "Use GET or POST."}, status=405)


@csrf_exempt
def memory_learning_detail(request, slug: str):
    from .memory import delete_learning
    from .observability.tracing import traced_endpoint

    if request.method == "DELETE":
        with traced_endpoint(
            "memory",
            "memory.delete_learning",
            component="memory.api",
            input_summary=slug,
            attributes={"slug": slug},
            flow_type="data_mutation",
        ) as sp:
            res = delete_learning(slug)
            deleted = bool(res.get("deleted"))
            if isinstance(sp, dict):
                sp["attributes"].update({
                    "slug": slug,
                    "deleted": deleted,
                    "persisted": deleted,
                    "effect_verified": deleted,
                    "output_summary": f"Memória excluída: {slug}" if deleted else f"Memória não encontrada: {slug}",
                    "evidence": {"kind": "memory_deleted", "summary": f"slug={slug} deleted={deleted}", "payload": {"slug": slug, "deleted": deleted}} if deleted else None,
                })
                if not deleted:
                    sp["status"] = "error"
                    sp["error"] = "learning not found"
            return JsonResponse(res, status=200 if deleted else 404)
    return JsonResponse({"ok": False, "error": "Use DELETE."}, status=405)


def chat_history(request):
    connection = _chat_db()
    try:
        if request.method == "GET":
            rows = connection.execute(
                "SELECT id,title,created_at,updated_at FROM conversations ORDER BY updated_at DESC"
            ).fetchall()
            return JsonResponse({
                "ok": True,
                "conversations": [
                    {"id": row[0], "title": row[1], "created_at": row[2], "updated_at": row[3]}
                    for row in rows
                ],
            })
        if request.method != "POST":
            return JsonResponse({"error": "Use GET or POST."}, status=405)
        payload = _json(request)
        conversation_id = payload.get("conversation_id")
        title = str(payload.get("title", "Nova conversa")).strip() or "Nova conversa"
        now = time.time()
        if conversation_id:
            conversation_id = int(conversation_id)
            connection.execute(
                "UPDATE conversations SET updated_at=? WHERE id=?",
                (now, conversation_id),
            )
        else:
            cursor = connection.execute(
                "INSERT INTO conversations(title,created_at,updated_at) VALUES(?,?,?)",
                (title, now, now),
            )
            conversation_id = cursor.lastrowid
        connection.commit()
        return JsonResponse({"ok": True, "conversation_id": conversation_id})
    finally:
        connection.close()


@csrf_exempt
def conversation_detail(request, conversation_id):
    connection = _chat_db()
    try:
        if request.method == "GET":
            conversation = connection.execute(
                "SELECT id,title,created_at,updated_at FROM conversations WHERE id=?",
                (conversation_id,),
            ).fetchone()
            if not conversation:
                return JsonResponse({"error": "Conversation not found."}, status=404)
            messages = connection.execute(
                "SELECT id,role,content,payload,created_at FROM messages "
                "WHERE conversation_id=? ORDER BY id",
                (conversation_id,),
            ).fetchall()
            return JsonResponse({
                "ok": True,
                "conversation": {
                    "id": conversation[0],
                    "title": conversation[1],
                    "created_at": conversation[2],
                    "updated_at": conversation[3],
                },
                "messages": [
                    {
                        "id": row[0],
                        "role": row[1],
                        "content": row[2],
                        "payload": json.loads(row[3]) if row[3] else None,
                        "created_at": row[4],
                    }
                    for row in messages
                ],
            })
        if request.method == "DELETE":
            connection.execute("DELETE FROM conversation_research WHERE conversation_id=?", (conversation_id,))
            connection.execute("DELETE FROM messages WHERE conversation_id=?", (conversation_id,))
            cursor = connection.execute("DELETE FROM conversations WHERE id=?", (conversation_id,))
            connection.commit()
            if cursor.rowcount == 0:
                return JsonResponse({"error": "Conversation not found."}, status=404)
            return JsonResponse({"ok": True, "deleted": conversation_id})
        if request.method != "POST":
            return JsonResponse({"error": "Use GET, POST or DELETE."}, status=405)
        payload = _json(request)
        role = str(payload.get("role", "")).strip()
        content = str(payload.get("content", "")).strip()
        if role not in {"user", "assistant", "system"} or not content:
            return JsonResponse({"error": "Valid role and content are required."}, status=400)
        now = time.time()
        connection.execute(
            "INSERT INTO messages(conversation_id,role,content,payload,created_at) VALUES(?,?,?,?,?)",
            (
                conversation_id,
                role,
                content,
                json.dumps(payload.get("payload"), ensure_ascii=False) if payload.get("payload") is not None else None,
                now,
            ),
        )
        connection.execute(
            "UPDATE conversations SET updated_at=? WHERE id=?",
            (now, conversation_id),
        )
        if role == "user":
            title = content[:48].replace("\n", " ")
            connection.execute(
                "UPDATE conversations SET title=? WHERE id=? AND title='Nova conversa'",
                (title, conversation_id),
            )
        connection.commit()
        return JsonResponse({"ok": True})
    finally:
        connection.close()


@csrf_exempt
def research_attach(request):
    """Attach a completed research session to an existing chat conversation."""
    if request.method != "POST":
        return JsonResponse({"error": "Use POST."}, status=405)
    payload = _json(request)
    raw_cid = payload.get("conversation_id")
    try:
        cid = int(raw_cid) if raw_cid is not None else None
    except (TypeError, ValueError):
        return JsonResponse({"error": "conversation_id is invalid."}, status=400)
    sid = str(payload.get("session_id") or "").strip()
    if not sid:
        return JsonResponse({"error": "session_id is required."}, status=400)
    connection = _chat_db()
    try:
        chat_bridge.ensure_tables(connection)
        session_row = connection.execute(
            "SELECT query,semantics,sources FROM research_sessions WHERE id=?", (sid,)
        ).fetchone()
        if not session_row:
            live_session = _get_research_runtime().get(sid)
            if live_session is not None:
                chat_bridge.save_session(connection, live_session)
                session_row = connection.execute(
                    "SELECT query,semantics,sources FROM research_sessions WHERE id=?", (sid,)
                ).fetchone()
        if not session_row:
            raw_sources = payload.get("sources")
            raw_sem = str(payload.get("semantics") or "success").strip().lower()
            if isinstance(raw_sources, list) and raw_sources and raw_sem in {"success", "partial"}:
                extracted_sources = [
                    ExtractedSource(
                        url=str(item.get("url") or "").strip(),
                        title=str(item.get("title") or item.get("url") or "Fonte").strip(),
                        snippet=str(item.get("snippet") or item.get("excerpt") or "").strip(),
                        text=str(item.get("text") or item.get("excerpt") or item.get("snippet") or item.get("title") or "").strip(),
                        source=str(item.get("source") or item.get("kind") or "web").strip().lower(),
                    )
                    for item in raw_sources
                    if isinstance(item, dict)
                    and any(str(item.get(k) or "").strip() for k in ("title", "url", "text", "snippet", "excerpt"))
                ]
                if extracted_sources:
                    hydrated = ResearchSession(
                        id=sid,
                        query=str(payload.get("query") or payload.get("title") or sid).strip() or sid,
                        status="completed",
                        semantics=raw_sem,
                        sources=extracted_sources,
                    )
                    chat_bridge.save_session(connection, hydrated)
                    session_row = connection.execute(
                        "SELECT query,semantics,sources FROM research_sessions WHERE id=?", (sid,)
                    ).fetchone()
        if not session_row:
            return JsonResponse({"error": "Research session not found."}, status=404)
        if session_row[1] not in {"success", "partial"} or not json.loads(session_row[2]):
            return JsonResponse({"error": "A pesquisa não tem fontes disponíveis para enviar ao OROS."}, status=409)
        if cid is not None and not connection.execute("SELECT 1 FROM conversations WHERE id=?", (cid,)).fetchone():
            return JsonResponse({"error": "Conversation not found."}, status=404)
        if cid is None:
            now = time.time()
            title = f"Pesquisa: {session_row[0]}"[:120]
            cursor = connection.execute(
                "INSERT INTO conversations(title,created_at,updated_at) VALUES(?,?,?)", (title, now, now)
            )
            cid = int(cursor.lastrowid)
        if not chat_bridge.attach_session(connection, cid, sid):
            return JsonResponse({"error": "Research session not found."}, status=404)
        return JsonResponse({"ok": True, "conversation_id": cid, "session_id": sid})
    finally:
        connection.close()


def _parse_chat_request(request) -> tuple[dict | None, JsonResponse | None]:
    if request.method != "POST":
        return None, JsonResponse({"error": "Use POST."}, status=405)
    payload = _json(request)
    question = str(payload.get("message", "")).strip()
    if not question:
        return None, JsonResponse({"error": "A mensagem é obrigatória."}, status=400)
    conversation_id = payload.get("conversation_id")
    return {
        "question": question,
        "conversation_id": conversation_id,
        "history": payload.get("history") or _load_db_history(conversation_id),
        "voice_mode": bool(payload.get("voice_mode", False)),
        "model": str(payload.get("model", "")).strip(),
        "origin": str(payload.get("origin") or "chat").strip() or "chat",
    }, None


def _run_traced_chat_turn(parsed: dict, *, on_event=None) -> dict:
    from contextlib import nullcontext
    from backend.app.bootstrap import get_application
    from backend.observability.tracing import get_active_tracer, trace_scope

    tracer = get_active_tracer()
    if tracer is None:
        try:
            tracer = get_application().tracer
        except Exception:
            tracer = None

    question = parsed["question"]
    cid_raw = parsed["conversation_id"]
    cid = int(cid_raw) if cid_raw else None
    trace_id: str | None = None
    if tracer is not None:
        trace_id = tracer.start_trace(
            channel="web_chat",
            origin=parsed["origin"],
            title=question[:140],
            input_summary=question,
            conversation_id=cid,
            metadata={"voice_mode": parsed["voice_mode"], "requested_model": parsed["model"]},
        )
    scope_cm = (
        trace_scope(
            trace_id=trace_id,
            channel="web_chat",
            origin=parsed["origin"],
            conversation_id=cid,
        )
        if tracer is not None and trace_id
        else nullcontext()
    )
    with scope_cm:
        span_cm = (
            tracer.span(
                "chat.turn",
                component="api.views",
                attributes={
                    "question": question,
                    "voice_mode": parsed["voice_mode"],
                    "requested_model": parsed["model"],
                },
            )
            if tracer is not None and trace_id
            else nullcontext(None)
        )
        try:
            with span_cm as turn_span:
                result = _run_chat_turn(
                    question,
                    cid_raw,
                    parsed["history"],
                    parsed["voice_mode"],
                    parsed["model"],
                    on_event=on_event,
                    origin=parsed["origin"],
                )
                if trace_id:
                    result["trace_id"] = trace_id
                persist_span_cm = (
                    tracer.span(
                        "chat.persist",
                        component="api.views",
                        attributes={"conversation_id": result.get("conversation_id") or cid_raw},
                    )
                    if tracer is not None and trace_id
                    else nullcontext(None)
                )
                with persist_span_cm:
                    saved_id = _persist_chat_turn(
                        result.get("conversation_id") or cid_raw, question, result
                    )
                if saved_id is not None:
                    result["conversation_id"] = saved_id
                if isinstance(turn_span, dict):
                    turn_span["conversation_id"] = result.get("conversation_id") or cid
                    turn_span["attributes"].update({
                        "model": result.get("model"),
                        "runtime": result.get("runtime"),
                        "usage": result.get("usage"),
                        "tools_used": result.get("tools_used"),
                        "pending_approvals_count": len(result.get("pending_approvals") or []),
                        "answer": result.get("answer"),
                        "error": result.get("error"),
                    })
        except Exception as exc:
            if tracer is not None and trace_id:
                tracer.finish_trace(trace_id, status="failed", error=str(exc))
            raise

    if tracer is not None and trace_id:
        pending = result.get("pending_approvals") or []
        tools_used = result.get("tools_used") or []
        final_conv = result.get("conversation_id") or cid
        if final_conv is not None:
            tracer.update_trace(trace_id, conversation_id=int(final_conv))
        if pending:
            tracer.update_trace(
                trace_id,
                status="awaiting_approval",
                task_id=pending[0].get("task_id"),
                approval_id=pending[0].get("id"),
                output_summary=result.get("answer"),
            )
        elif result.get("error"):
            tracer.finish_trace(
                trace_id,
                status="failed",
                output_summary=result.get("answer"),
                error=str(result.get("error")),
            )
        elif any(t.get("verification_status") == "unverified" for t in tools_used):
            tracer.finish_trace(
                trace_id,
                status="unverified",
                verification_status="unverified",
                output_summary=result.get("answer"),
            )
        else:
            has_verified = any(t.get("verification_status") == "verified" for t in tools_used)
            tracer.finish_trace(
                trace_id,
                status="completed",
                verification_status="verified" if has_verified else "not_applicable",
                output_summary=result.get("answer"),
            )
    return result


@csrf_exempt
def event_definitions(request):
    from backend.app.bootstrap import get_application

    runner = get_application().event_runner
    if request.method == "GET":
        response = JsonResponse({"ok": True, "events": [item.model_dump(mode="json") for item in runner.list_events()]})
        response["Cache-Control"] = "no-store"
        return response
    if request.method != "POST":
        return JsonResponse({"ok": False, "error": "Use GET or POST."}, status=405)
    payload = _json(request)
    if not isinstance(payload, dict):
        return JsonResponse({"ok": False, "error": "JSON object required."}, status=400)
    from sqlite3 import IntegrityError

    try:
        event = runner.create_event(payload)
    except (ValueError, TypeError) as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)
    except IntegrityError:
        return JsonResponse({"ok": False, "error": "Event id already exists."}, status=409)
    return JsonResponse({"ok": True, "event": event.model_dump(mode="json")}, status=201)


@csrf_exempt
def event_definition_detail(request, event_id: str):
    from backend.app.bootstrap import get_application

    runner = get_application().event_runner
    if request.method == "GET":
        event = runner.get_event(event_id)
        if event is None:
            return JsonResponse({"ok": False, "error": "Event not found."}, status=404)
        response = JsonResponse({"ok": True, "event": event.model_dump(mode="json")})
        response["Cache-Control"] = "no-store"
        return response
    if request.method in {"PUT", "PATCH"}:
        payload = _json(request)
        if not isinstance(payload, dict):
            return JsonResponse({"ok": False, "error": "JSON object required."}, status=400)
        if runner.get_event(event_id) is None:
            return JsonResponse({"ok": False, "error": "Event not found."}, status=404)
        try:
            if request.method == "PATCH":
                event = runner.update_event(event_id, payload)
                if event is None:
                    return JsonResponse({"ok": False, "error": "Event not found."}, status=404)
            else:
                payload["id"] = event_id
                event = runner.save_event(payload)
        except (ValueError, TypeError) as exc:
            return JsonResponse({"ok": False, "error": str(exc)}, status=400)
        return JsonResponse({"ok": True, "event": event.model_dump(mode="json")})
    if request.method == "DELETE":
        return JsonResponse({"ok": True}) if runner.delete_event(event_id) else JsonResponse({"ok": False, "error": "Event not found."}, status=404)
    return JsonResponse({"ok": False, "error": "Use GET, PUT, PATCH or DELETE."}, status=405)


@csrf_exempt
def event_modules(request):
    if request.method != "GET":
        return JsonResponse({"ok": False, "error": "Use GET."}, status=405)
    from backend.app.bootstrap import get_application

    return JsonResponse({"ok": True, "modules": get_application().event_runner.list_modules()})


@csrf_exempt
def event_module_run(request, module_id: str):
    if request.method != "POST":
        return JsonResponse({"ok": False, "error": "Use POST."}, status=405)
    from backend.app.bootstrap import get_application

    try:
        body = json.loads(request.body) if request.body else {}
    except (ValueError, TypeError):
        return JsonResponse({"ok": False, "error": "Invalid JSON body."}, status=400)
    if not isinstance(body, dict):
        return JsonResponse({"ok": False, "error": "JSON object expected."}, status=400)
    config = body.get("config") or {}
    if not isinstance(config, dict) or "project_repos" in config:
        return JsonResponse({"ok": False, "error": "Unsupported module config."}, status=400)
    try:
        payload = get_application().event_runner.run_single_module(module_id, config)
    except ValueError as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)
    return JsonResponse({"ok": True, "presentation": payload.model_dump(mode="json")})


def event_music_status(request):
    if request.method != "GET":
        return JsonResponse({"ok": False, "error": "Use GET."}, status=405)
    from backend.integrations.music_mpris import MprisMediaBridge

    player = request.GET.get("player") or None
    return JsonResponse({"ok": True, "music": MprisMediaBridge().snapshot(selected_player=player)})


def event_music_stream(request):
    """Demand-driven SSE stream for MPRIS metadata (<= 1 Hz) and PipeWire 6-band spectrum (<= 30 Hz)."""
    if request.method != "GET":
        return JsonResponse({"ok": False, "error": "Use GET."}, status=405)
    from backend.contracts.common import make_id
    from backend.integrations.music_mpris import MprisMediaBridge, MusicStreamSession

    player = request.GET.get("player") or None
    once = request.GET.get("once") in {"1", "true", "yes"}
    bridge = MprisMediaBridge()
    snap = bridge.snapshot(selected_player=player)
    selected_id = snap.get("selected_player") or player
    session = MusicStreamSession(bridge=bridge, allow_global_monitor=False)
    sub_id = make_id("msub")
    queue = session.subscribe(sub_id, player_id=selected_id)

    def _generator():
        try:
            isolation = session.isolation_status
            yield f"data: {json.dumps({'type': 'music.snapshot', 'isolation': isolation, 'music': snap}, ensure_ascii=False)}\n\n"
            if once:
                return
            while True:
                time.sleep(0.033)
                while queue:
                    item = queue.popleft()
                    if item.get("type") == "music.spectrum":
                        yield f"data: {json.dumps(item, ensure_ascii=False)}\n\n"
                meta = session.poll_metadata(selected_player=selected_id)
                if meta is not None:
                    yield f"data: {json.dumps(meta, ensure_ascii=False)}\n\n"
        finally:
            session.unsubscribe(sub_id)

    response = StreamingHttpResponse(_generator(), content_type="text/event-stream")
    response["Cache-Control"] = "no-cache"
    response["X-Accel-Buffering"] = "no"
    return response


@csrf_exempt
def event_music_control(request):
    """Execute authorized MPRIS playback actions strictly through ExecutionGateway."""
    if request.method != "POST":
        return JsonResponse({"ok": False, "error": "Use POST."}, status=405)
    from backend.app.bootstrap import get_application

    try:
        body = json.loads(request.body) if request.body else {}
    except (ValueError, TypeError):
        return JsonResponse({"ok": False, "error": "Invalid JSON body."}, status=400)
    if not isinstance(body, dict):
        return JsonResponse({"ok": False, "error": "JSON object expected."}, status=400)
    player_id = body.get("player_id")
    action = body.get("action")
    position_us = body.get("position_us")
    allowed_actions = {"play", "pause", "play_pause", "next", "previous", "seek"}
    if not isinstance(player_id, str) or not player_id or action not in allowed_actions:
        return JsonResponse({"ok": False, "error": "Valid player_id and action are required."}, status=400)
    payload = {"position_us": int(position_us)} if action == "seek" and position_us is not None else {}

    gateway = getattr(get_application(), "execution_gateway", None)
    if gateway is None:
        return JsonResponse({"ok": False, "error": "ExecutionGateway unavailable."}, status=503)
    try:
        result = gateway.execute(
            "music_control",
            {"player_id": player_id, "action": action, "payload": json.dumps(payload)},
            specialist="media",
        )
    except PermissionError as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=403)
    except Exception as exc:
        return JsonResponse({"ok": False, "error": type(exc).__name__}, status=400)
    ok = bool(getattr(result, "success", getattr(result, "allowed", False)))
    return JsonResponse({"ok": ok, "action": action, "player_id": player_id}, status=200 if ok else 403)


def event_cortex_snapshot(request):
    if request.method != "GET":
        return JsonResponse({"ok": False, "error": "Use GET."}, status=405)
    from backend.app.bootstrap import get_application
    from backend.observability.cortex_projection import CortexProjectionService

    app = get_application()
    return JsonResponse({"ok": True, "cortex": CortexProjectionService(app.context, app=app).snapshot()})


@csrf_exempt
def event_newsletter_confirm(request):
    if request.method != "POST":
        return JsonResponse({"ok": False, "error": "Use POST."}, status=405)
    from backend.app.bootstrap import get_application
    from backend.user_prefs import load_user_preferences

    try:
        body = json.loads(request.body) if request.body else {}
    except (ValueError, TypeError):
        return JsonResponse({"ok": False, "error": "Invalid JSON body."}, status=400)
    if not isinstance(body, dict):
        return JsonResponse({"ok": False, "error": "JSON object expected."}, status=400)
    execution_id = body.get("execution_id")
    message_id = body.get("message_id")
    item_id = body.get("item_id") or ""
    state = body.get("state") or "presented"
    evidence = body.get("evidence")
    if not isinstance(execution_id, str) or not execution_id or not isinstance(message_id, str) or not message_id:
        return JsonResponse({"ok": False, "error": "execution_id and message_id are required."}, status=400)
    if not isinstance(item_id, str) or state not in {"presented", "interrupted"}:
        return JsonResponse({"ok": False, "error": "Invalid item_id or state."}, status=400)
    if evidence is not None and (not isinstance(evidence, str) or len(evidence) > 120):
        return JsonResponse({"ok": False, "error": "Invalid evidence value."}, status=400)

    runner = get_application().event_runner
    payload = runner.get_execution(execution_id)
    if payload is None:
        return JsonResponse({"ok": False, "error": "Execution not found."}, status=404)

    matched = None
    sibling_item_ids = []
    for scene in payload.scenes:
        if scene.module_id not in {"news", "technology", "email"}:
            continue
        for item in (scene.data.get("items") or scene.data.get("messages") or []):
            if not isinstance(item, dict):
                continue
            item_mid = item.get("message_id") or item.get("newsletter_id") or item.get("id")
            if item_mid == message_id or item.get("id") == message_id:
                cand_iid = str(item.get("id") or "")
                if cand_iid and cand_iid != message_id and cand_iid not in sibling_item_ids:
                    sibling_item_ids.append(cand_iid)
                if item_id:
                    if cand_iid == item_id:
                        matched = item
                elif matched is None:
                    matched = item
    if matched is None:
        return JsonResponse({"ok": False, "error": "Newsletter item not found in execution."}, status=403)

    prefs = load_user_preferences()
    user_id = str(prefs.get("googleAccount") or prefs.get("operatorName") or "")
    outcome = runner.confirm_newsletter_presented(
        message_id,
        item_id=item_id,
        execution_id=execution_id,
        user_id=user_id,
        state=state,
        evidence=evidence,
        source=matched.get("source"),
        subject=matched.get("title") or matched.get("subject"),
        expected_item_ids=sibling_item_ids,
    )
    return JsonResponse({"ok": True, "execution_id": execution_id, **outcome})


@csrf_exempt
def event_execute(request, event_id: str):
    if request.method != "POST":
        return JsonResponse({"ok": False, "error": "Use POST."}, status=405)
    from backend.app.bootstrap import get_application
    from backend.contracts.event_triggers import TriggerType

    app = get_application()
    definition = app.event_runner.get_event(event_id)
    if definition is None:
        return JsonResponse({"ok": False, "error": "Event not found."}, status=404)
    if not definition.enabled:
        return JsonResponse({"ok": False, "error": "Event is disabled."}, status=409)
    trigger = next((item for item in app.event_trigger_service.list() if item.enabled and item.event_id == event_id and item.type == TriggerType.MANUAL), None)
    if trigger is None:
        return JsonResponse({"ok": False, "error": "No enabled manual trigger is configured for this event."}, status=409)
    try:
        outcome = app.event_trigger_service.activate_manual(trigger.id, context={"requested_via": "authenticated_api"})
    except (KeyError, ValueError) as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=409)
    activation_id = (outcome.get("activation") or {}).get("activation_id")
    return JsonResponse({"ok": True, **outcome, "execution_id": app.event_runner.find_execution(activation_id) if activation_id else None}, status=202 if outcome.get("accepted") else 409)


@csrf_exempt
def event_execution_detail(request, execution_id: str, action: str | None = None):
    from backend.app.bootstrap import get_application

    runner = get_application().event_runner
    if action == "cancel":
        if request.method != "POST":
            return JsonResponse({"ok": False, "error": "Use POST."}, status=405)
        if not runner.cancel_execution(execution_id):
            return JsonResponse({"ok": False, "error": "Execution not found or already terminal."}, status=409)
        return JsonResponse({"ok": True, "execution_id": execution_id, "status": "cancelled"}, status=202)
    if action is not None or request.method != "GET":
        return JsonResponse({"ok": False, "error": "Use GET or POST cancel."}, status=405)
    payload = runner.get_execution(execution_id)
    if payload is None:
        return JsonResponse({"ok": False, "error": "Execution not found."}, status=404)
    response = JsonResponse({"ok": True, "presentation": payload.model_dump(mode="json")})
    response["Cache-Control"] = "no-store"
    return response


@csrf_exempt
def event_presentation_close(request):
    if request.method != "POST":
        return JsonResponse({"ok": False, "error": "Use POST."}, status=405)
    if getattr(request, "remote_auth_id", None) != "local":
        return JsonResponse({"ok": False, "error": "Local session required."}, status=403)
    from backend.app.bootstrap import get_application

    threading.Timer(0.3, get_application().event_runner.presentation_window.close).start()
    return JsonResponse({"ok": True})


def event_presentation_monitors(request):
    if request.method != "GET":
        return JsonResponse({"ok": False, "error": "Use GET."}, status=405)
    if getattr(request, "remote_auth_id", None) != "local":
        return JsonResponse({"ok": False, "error": "Local session required."}, status=403)
    from backend.events.presentation_window import PresentationWindow

    return JsonResponse({"ok": True, "monitors": [
        {"name": monitor["name"], "physicalWidth": monitor.get("physicalWidth"), "physicalHeight": monitor.get("physicalHeight")}
        for monitor in PresentationWindow.available_monitors() if monitor.get("name")
    ]})


@csrf_exempt
def event_execution_by_activation(request):
    if request.method != "GET":
        return JsonResponse({"ok": False, "error": "Use GET."}, status=405)
    activation_id = str(request.GET.get("activation_id") or "").strip()
    if not activation_id:
        return JsonResponse({"ok": False, "error": "activation_id is required."}, status=400)
    from backend.app.bootstrap import get_application

    payload = get_application().event_runner.get_execution_by_activation(activation_id)
    if payload is None:
        return JsonResponse({"ok": False, "error": "Execution not found."}, status=404)
    response = JsonResponse({"ok": True, "presentation": payload.model_dump(mode="json")})
    response["Cache-Control"] = "no-store"
    return response


@csrf_exempt
def event_triggers(request):
    """Authenticated management API for EVT-01 trigger definitions."""
    from backend.app.bootstrap import get_application

    service = get_application().event_trigger_service
    if request.method == "GET":
        response = JsonResponse({"ok": True, "triggers": [item.model_dump(mode="json") for item in service.list()]})
        response["Cache-Control"] = "no-store"
        return response
    if request.method != "POST":
        return JsonResponse({"ok": False, "error": "Use GET or POST."}, status=405)
    payload = _json(request)
    if not isinstance(payload, dict):
        return JsonResponse({"ok": False, "error": "JSON object required."}, status=400)
    try:
        trigger = service.create(payload)
    except (ValueError, TypeError) as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)
    return JsonResponse({"ok": True, "trigger": trigger.model_dump(mode="json")}, status=201)


@csrf_exempt
def event_trigger_detail(request, trigger_id: str):
    from backend.app.bootstrap import get_application

    service = get_application().event_trigger_service
    if request.method == "GET":
        trigger = service.get(trigger_id)
        if trigger is None:
            return JsonResponse({"ok": False, "error": "Trigger not found."}, status=404)
        response = JsonResponse({"ok": True, "trigger": trigger.model_dump(mode="json")})
        response["Cache-Control"] = "no-store"
        return response
    if request.method in {"PUT", "PATCH"}:
        payload = _json(request)
        if not isinstance(payload, dict):
            return JsonResponse({"ok": False, "error": "JSON object required."}, status=400)
        try:
            trigger = service.update(trigger_id, payload)
        except (ValueError, TypeError) as exc:
            return JsonResponse({"ok": False, "error": str(exc)}, status=400)
        return JsonResponse({"ok": True, "trigger": trigger.model_dump(mode="json")}) if trigger else JsonResponse({"ok": False, "error": "Trigger not found."}, status=404)
    if request.method == "DELETE":
        return JsonResponse({"ok": True}) if service.delete(trigger_id) else JsonResponse({"ok": False, "error": "Trigger not found."}, status=404)
    return JsonResponse({"ok": False, "error": "Use GET, PUT, PATCH or DELETE."}, status=405)


@csrf_exempt
def event_trigger_activation(request, trigger_id: str, action: str):
    if request.method != "POST" or action not in {"enable", "disable", "activate"}:
        return JsonResponse({"ok": False, "error": "Use POST with enable, disable or activate."}, status=405)
    from backend.app.bootstrap import get_application

    service = get_application().event_trigger_service
    try:
        if action == "activate":
            outcome = service.activate_manual(trigger_id)
            return JsonResponse({"ok": True, **outcome}, status=202 if outcome.get("accepted") else 409)
        trigger = service.set_enabled(trigger_id, action == "enable")
    except KeyError:
        trigger = None
    except ValueError as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)
    return JsonResponse({"ok": True, "trigger": trigger.model_dump(mode="json")}) if trigger else JsonResponse({"ok": False, "error": "Trigger not found."}, status=404)


@csrf_exempt
def chat(request):
    parsed, err = _parse_chat_request(request)
    if err is not None:
        return err
    result = _run_traced_chat_turn(parsed)
    return JsonResponse(result)


@csrf_exempt
def chat_stream(request):
    """Server-Sent Events endpoint streaming live orchestrator steps and final answer."""
    parsed, err = _parse_chat_request(request)
    if err is not None:
        return err

    events: queue.Queue[dict | None] = queue.Queue()

    def _worker() -> None:
        try:
            result = _run_traced_chat_turn(
                parsed,
                on_event=lambda ev: events.put(ev) if ev.get("type") != "done" else None,
            )
            events.put({"type": "done", **result})
        except Exception as exc:
            events.put({"type": "error", "error": str(exc)})
        finally:
            events.put(None)

    threading.Thread(target=_worker, name="oros-chat-stream", daemon=True).start()

    def _generator():
        while True:
            item = events.get()
            if item is None:
                break
            yield f"data: {json.dumps(item, ensure_ascii=False)}\n\n"

    response = StreamingHttpResponse(_generator(), content_type="text/event-stream")
    response["Cache-Control"] = "no-cache"
    response["X-Accel-Buffering"] = "no"
    return response


@csrf_exempt
def ingest_docs(request):
    if request.method != "POST":
        return JsonResponse({"error": "Use POST."}, status=405)
    if _is_strict_offline():
        return JsonResponse({"ok": False, "error": "blocked_offline"}, status=403)
    payload = _json(request)
    url = str(payload.get("url", "")).strip()
    if not url:
        return JsonResponse({"error": "Informe a URL da documentação."}, status=400)
    collection = str(payload.get("collection", "docs")).strip() or "docs"

    def _job():
        try:
            scraper_docs(
                nome_colecao=collection,
                url=url,
                versao=payload.get("version") or None,
                acessar_links_internos=bool(payload.get("follow_links", True)),
                batch_size=int(payload.get("batch_size", 10)),
                profundidade=int(payload.get("depth", 10)),
            )
        finally:
            invalidate_source_cache()

    executor.submit(_job)
    return JsonResponse({"queued": True, "collection": collection, "message": "Coleta iniciada. O conteúdo ficará disponível para o chat ao terminar."}, status=202)


@csrf_exempt
def ingest_repo(request):
    if request.method != "POST":
        return JsonResponse({"error": "Use POST."}, status=405)
    if _is_strict_offline():
        return JsonResponse({"ok": False, "error": "blocked_offline"}, status=403)
    payload = _json(request)
    url = str(payload.get("url", "")).strip()
    if not url.startswith(("https://github.com/", "http://github.com/")):
        return JsonResponse({"error": "Informe uma URL pública do GitHub."}, status=400)

    def _job():
        try:
            download_repo(url)
        finally:
            invalidate_source_cache()

    executor.submit(_job)
    return JsonResponse({"queued": True, "message": "Repositório adicionado à fila de indexação."}, status=202)


def foundation_health(request):
    """Health check endpoint for the Etapa 1 modular Foundation runtime."""
    from .app.bootstrap import get_application

    app = get_application()
    return JsonResponse({"ok": True, **app.health_check()})


@csrf_exempt
def runtime_message(request):
    """Immediate non-blocking Conversational Runtime message endpoint."""
    if request.method != "POST":
        return JsonResponse({"ok": False, "error": "Use POST."}, status=405)
    from dataclasses import asdict
    from .app.bootstrap import get_application

    payload = _json(request)
    message = str(payload.get("message", "")).strip()
    if not message:
        return JsonResponse({"ok": False, "error": "message is required"}, status=400)
    session_id = payload.get("session_id")
    metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else None
    app = get_application()
    from .observability.tracing import traced_endpoint

    with traced_endpoint(
        "runtime",
        "runtime.message",
        component="api.views",
        input_summary=message,
        attributes={"session_id": str(session_id) if session_id else None},
    ):
        result = app.conversational_runtime.handle_message(
            message,
            session_id=str(session_id) if session_id else None,
            metadata=metadata,
        )
    return JsonResponse({"ok": True, **asdict(result)})


def runtime_tasks(request):
    """List background tasks optionally filtered by state."""
    if request.method != "GET":
        return JsonResponse({"ok": False, "error": "Use GET."}, status=405)
    from .app.bootstrap import get_application
    from .contracts import TaskState

    state_param = str(request.GET.get("state", "")).strip()
    state_filter = None
    if state_param:
        try:
            state_filter = TaskState(state_param)
        except ValueError:
            return JsonResponse({"ok": False, "error": f"Invalid state: {state_param}"}, status=400)

    app = get_application()
    try:
        app.background_runtime.reconcile_pending_approvals()
    except Exception:
        pass
    tasks = app.background_runtime.list_tasks(state=state_filter)
    return JsonResponse({"ok": True, "tasks": [t.model_dump(mode="json") for t in tasks]})


def audit_logs(request):
    """Read operational, execution and Guardian audit records in one timeline."""
    if request.method != "GET":
        return JsonResponse({"ok": False, "error": "Use GET."}, status=405)
    from .app.bootstrap import get_application

    try:
        limit = max(1, min(int(request.GET.get("limit", 200)), 1000))
    except ValueError:
        return JsonResponse({"ok": False, "error": "Limite inválido."}, status=400)
    app = get_application()
    records = []
    for row in app.context.execution_logs.list_recent(limit=limit):
        records.append({"source": "execution", "timestamp": row["created_at"], **row})
    for row in app.context.logger.read_recent(limit=limit):
        records.append({"source": "system", **row})
    for row in Guardian().audit(limit=min(limit, 500)):
        records.append({
            "source": "guardian", "timestamp": datetime.fromtimestamp(row["resolved_at"] or row["created_at"]).astimezone().isoformat(),
            "id": row["id"], "component": "guardian", "action": row["action"],
            "status": row["status"], "details": {"resource": row["resource"], "reason": row["reason"], "risk_level": row["risk_level"]},
        })
    records.sort(key=lambda row: row.get("timestamp") or "", reverse=True)
    return JsonResponse({"ok": True, "logs": records[:limit]})


@csrf_exempt
def runtime_task_submit(request):
    """Submit an approved user task to the serialized Antigravity queue."""
    if request.method != "POST":
        return JsonResponse({"ok": False, "error": "Use POST."}, status=405)
    from .app.bootstrap import get_application
    from .tools.antigravity.adapter import AntigravityTaskRequest

    payload = _json(request)
    title = str(payload.get("title", "")).strip()
    prompt = str(payload.get("prompt", title)).strip()
    raw_project = str(payload.get("project_dir") or payload.get("project") or "").strip()
    approval_resource = str(payload.get("approval_resource") or raw_project).strip()
    approval_id = str(payload.get("approval_id") or "").strip()
    try:
        permission = PermissionLevel(str(payload.get("permission", "P1")).upper())
    except ValueError:
        return JsonResponse({"ok": False, "error": "Permissão inválida."}, status=400)
    if not title or not prompt or not raw_project:
        return JsonResponse({"ok": False, "error": "Título, tarefa e projeto são obrigatórios."}, status=400)
    if permission == PermissionLevel.P4:
        return JsonResponse({"ok": False, "error": "Tarefas P4 não podem ser executadas pelo módulo Tasks."}, status=403)
    approval = None
    if permission > PermissionLevel.P1:
        if not approval_id:
            return JsonResponse({"ok": False, "error": "Aprovação Guardian obrigatória para esta permissão."}, status=403)
        # D1 (AUD-SEC-02): do NOT consume yet — a 400/403 below (bad project,
        # vault target outside root) must not burn the operator's approval.
        # Peek only to drive vault handling; the atomic consume happens
        # right before enqueue, after every validation passed.
        _g = Guardian()
        _row = _g.get(approval_id) if hasattr(_g, "get") else next((i for i in _g.audit(500) if i["id"] == approval_id), None)
        if not _row or _row["action"] != title or _row["resource"] != approval_resource:
            return JsonResponse({"ok": False, "error": "A aprovação Guardian não corresponde à tarefa e ao projeto enviados."}, status=403)
        if _row["status"] != "approved":
            if _row["status"] == "consumed":
                return JsonResponse({"ok": False, "error": "Esta aprovação já foi utilizada."}, status=403)
            if _row["status"] in {"expired", "revoked"}:
                return JsonResponse({"ok": False, "error": "A aprovação Guardian expirou ou foi revogada."}, status=403)
            return JsonResponse({"ok": False, "error": "A aprovação Guardian ainda não foi concedida."}, status=403)
        approval = {"id": approval_id, "action": title, "resource": approval_resource, "status": "approved"}

    project_path = Path(raw_project).expanduser()
    vault_action = bool(approval and any(term in approval["action"].casefold() for term in ("vault", "note", "nota")))
    vault_root = None
    vault_target = None
    if vault_action:
        try:
            vault_root = Path(_config()["vault"]).expanduser().resolve(strict=True)
            requested_target = Path(approval["resource"]).expanduser()
            vault_target = requested_target.resolve(strict=False) if requested_target.is_absolute() else (vault_root / requested_target).resolve(strict=False)
            vault_target.relative_to(vault_root)
            project_path = vault_root
        except (KeyError, OSError, RuntimeError, ValueError):
            return JsonResponse({"ok": False, "error": "O alvo aprovado está fora do Vault configurado ou não pode ser resolvido."}, status=403)
        target_label = vault_target.relative_to(vault_root).as_posix()
        prompt = f"{prompt}\nAlvo autorizado pelo Guardian no Vault: {target_label}. Execute somente a operação aprovada nesse alvo."
    elif not project_path.is_absolute():
        if raw_project in {"minha-mente", "vault"}:
            try:
                project_path = Path(_config()["vault"]).expanduser()
            except (KeyError, TypeError):
                return JsonResponse({"ok": False, "error": "O caminho do Vault não está configurado."}, status=400)
        else:
            candidate = Path.home() / "dev" / raw_project
            project_path = candidate if candidate.is_dir() else ROOT / raw_project
    try:
        project_path = project_path.resolve(strict=True)
    except (OSError, RuntimeError):
        return JsonResponse({"ok": False, "error": "Diretório do projeto não encontrado."}, status=400)
    if not project_path.is_dir():
        return JsonResponse({"ok": False, "error": "O projeto precisa ser um diretório."}, status=400)

    app = get_application()
    # V-02 + D1 fix: consume atomically NOW — every validation above has
    # passed, and this is the last step before enqueue. Concurrent retries
    # with the same approval_id lose here (one winner), and a consumed
    # approval can never enqueue a second task after completion/cleanup.
    if permission > PermissionLevel.P1:
        if not Guardian().consume_approved(approval_id, title, approval_resource):
            return JsonResponse({"ok": False, "error": "A aprovação Guardian é inválida, expirada, revogada ou já foi utilizada."}, status=403)
        approval["status"] = "consumed"
    req = AntigravityTaskRequest(
        prompt=prompt,
        project_dir=str(project_path),
        mode="accept-edits" if permission > PermissionLevel.P1 else "plan",
        sandbox=True,
        timeout_seconds=900,
    )
    task = Task(
        description=prompt,
        origin="tasks_module",
        priority=3,
        required_permissions=[permission],
        required_resources={"exclusive_keys": ["tasks-module-serial"], "cpu_slots": 1},
        metadata={
            "title": title,
            "project": str(project_path),
            "guardian_id": approval_id or None,
        },
    )
    # Guardian approves the human-facing request; the execution gateway requires a
    # separate, single-use approval bound to the exact tool arguments and task ID.
    gateway_approval_id = None
    if permission > PermissionLevel.P1:
        gateway_approval_id = app.approval_manager.request(
            "antigravity_execute", "shell", PermissionLevel.P2,
            req.model_dump(exclude_none=True), task.id,
        )
        if not app.approval_manager.approve(gateway_approval_id, approved_by="tasks_ui"):
            # D2 (AUD-SEC-02): gateway refused BEFORE enqueue — nothing ran,
            # so refunding the Guardian approval is safe (no duplicate).
            Guardian().refund_consumed(approval_id, title, approval_resource)
            return JsonResponse({"ok": False, "error": "Não foi possível vincular a aprovação ao gateway."}, status=409)
    try:
        queued, enqueued = app.background_runtime.submit_task(
            task,
            handler_name="antigravity_task",
            handler_args={"request": req.model_dump(mode="json", exclude_none=True), "approval_id": gateway_approval_id},
            dedup_key=None,
            recoverable=True,
            idempotent=False,
            pausable=True,
        )
    except Exception:
        # D2: submit_task raising does not prove nothing started. Do NOT
        # refund here — a retry would duplicate a possibly-running task.
        # The approval stays consumed (fail-closed); operator re-approves.
        raise
    if not enqueued and permission > PermissionLevel.P1:
        # Queue explicitly did not accept the task: nothing will run, so
        # refund is safe and avoids burning the approval on a no-op.
        Guardian().refund_consumed(approval_id, title, approval_resource)
    # D1 (REPAIR-03): submit_task returns a Task in production, but do not
    # assume .model_dump() exists — accept dict-shaped returns too.
    _task_payload = queued.model_dump(mode="json") if hasattr(queued, "model_dump") else dict(queued)
    return JsonResponse({"ok": True, "enqueued": enqueued, "task": _task_payload}, status=202)


def runtime_task_detail(request, task_id):
    """Inspect a single background task with history, evidences, logs, and progress."""
    if request.method != "GET":
        return JsonResponse({"ok": False, "error": "Use GET."}, status=405)
    from .app.bootstrap import get_application

    app = get_application()
    details = app.background_runtime.get_task_details(task_id)
    if details is None:
        return JsonResponse({"ok": False, "error": "Task not found"}, status=404)
    return JsonResponse(
        {
            "ok": True,
            "task": details["task"].model_dump(mode="json"),
            "state_history": details["state_history"],
            "evidences": [ev.model_dump(mode="json") for ev in details["evidences"]],
            "execution_logs": details["execution_logs"],
            "progress": details["progress"],
        }
    )


@csrf_exempt
def runtime_task_cancel(request, task_id):
    if request.method != "POST":
        return JsonResponse({"ok": False, "error": "Use POST."}, status=405)
    from .app.bootstrap import get_application

    payload = _json(request)
    reason = str(payload.get("reason", "Cancelled by user")).strip() or "Cancelled by user"
    app = get_application()
    try:
        task = app.background_runtime.cancel_task(task_id, reason=reason)
    except KeyError:
        return JsonResponse({"ok": False, "error": "Task not found"}, status=404)
    return JsonResponse({"ok": True, "task": task.model_dump(mode="json")})


@csrf_exempt
def runtime_task_pause(request, task_id):
    if request.method != "POST":
        return JsonResponse({"ok": False, "error": "Use POST."}, status=405)
    from .app.bootstrap import get_application

    payload = _json(request)
    reason = str(payload.get("reason", "Paused by user")).strip() or "Paused by user"
    app = get_application()
    try:
        task = app.background_runtime.pause_task(task_id, reason=reason)
    except KeyError:
        return JsonResponse({"ok": False, "error": "Task not found"}, status=404)
    except ValueError as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)
    return JsonResponse({"ok": True, "task": task.model_dump(mode="json")})


@csrf_exempt
def runtime_task_resume(request, task_id):
    if request.method != "POST":
        return JsonResponse({"ok": False, "error": "Use POST."}, status=405)
    from .app.bootstrap import get_application

    app = get_application()
    try:
        task = app.background_runtime.resume_task(task_id)
    except KeyError:
        return JsonResponse({"ok": False, "error": "Task not found"}, status=404)
    except ValueError as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)
    return JsonResponse({"ok": True, "task": task.model_dump(mode="json")})


def runtime_notifications(request):
    if request.method != "GET":
        return JsonResponse({"ok": False, "error": "Use GET."}, status=405)
    from .app.bootstrap import get_application

    app = get_application()
    session_id = request.GET.get("session_id") or None
    task_id = request.GET.get("task_id") or None
    consume = request.GET.get("consume") in ("1", "true", "yes")
    if consume:
        items = app.notification_manager.consume(session_id=session_id, task_id=task_id)
    else:
        items = app.notification_manager.list_notifications(
            session_id=session_id, task_id=task_id
        )
    return JsonResponse({"ok": True, "notifications": items})


def voice_realtime_status_view(request):
    if request.method != "GET":
        return JsonResponse({"ok": False, "error": "Use GET."}, status=405)
    from .app.bootstrap import get_application

    mgr = get_application().voice_runtime
    return JsonResponse(
        {
            "ok": True,
            "status": mgr.status().model_dump(mode="json"),
            "metrics": mgr.metrics_snapshot(),
        }
    )


@csrf_exempt
def voice_realtime_session_start_view(request):
    if request.method != "POST":
        return JsonResponse({"ok": False, "error": "Use POST."}, status=405)
    from .app.bootstrap import get_application
    from .speech.realtime.profile_manager import VoiceProfileError

    payload = _json(request)
    mgr = get_application().voice_runtime
    profile = payload.get("profile")
    try:
        if profile is not None and str(profile).strip():
            target = str(profile).strip().lower()
            if target != mgr.profile_manager.status().active_profile.value:
                mgr.switch_profile(target, reason="session_start_request")
        st = mgr.start_session(
            input_device=payload.get("input_device") or None,
            output_device=payload.get("output_device") or None,
            language=payload.get("language") or None,
            simulate=bool(payload.get("simulate", False)),
        )
    except (VoiceProfileError, ValueError, RuntimeError) as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)
    return JsonResponse(
        {
            "ok": True,
            "status": st.model_dump(mode="json"),
            "metrics": mgr.metrics_snapshot(),
        }
    )


@csrf_exempt
def voice_realtime_session_pause_view(request):
    if request.method != "POST":
        return JsonResponse({"ok": False, "error": "Use POST."}, status=405)
    from .app.bootstrap import get_application

    mgr = get_application().voice_runtime
    st = mgr.pause_session()
    return JsonResponse({"ok": True, "status": st.model_dump(mode="json")})


@csrf_exempt
def voice_realtime_session_resume_view(request):
    if request.method != "POST":
        return JsonResponse({"ok": False, "error": "Use POST."}, status=405)
    from .app.bootstrap import get_application

    mgr = get_application().voice_runtime
    st = mgr.resume_session()
    return JsonResponse({"ok": True, "status": st.model_dump(mode="json")})


@csrf_exempt
def voice_realtime_session_stop_view(request):
    if request.method != "POST":
        return JsonResponse({"ok": False, "error": "Use POST."}, status=405)
    from .app.bootstrap import get_application

    mgr = get_application().voice_runtime
    st = mgr.stop_session()
    return JsonResponse(
        {
            "ok": True,
            "status": st.model_dump(mode="json"),
            "metrics": mgr.metrics_snapshot(),
        }
    )


@csrf_exempt
def voice_realtime_session_interrupt_view(request):
    if request.method != "POST":
        return JsonResponse({"ok": False, "error": "Use POST."}, status=405)
    from .app.bootstrap import get_application

    payload = _json(request)
    reason = str(payload.get("reason", "manual_interrupt")).strip() or "manual_interrupt"
    mgr = get_application().voice_runtime
    st = mgr.interrupt_session(reason=reason)
    return JsonResponse({"ok": True, "status": st.model_dump(mode="json")})


@csrf_exempt
def voice_realtime_profile_view(request):
    from .app.bootstrap import get_application
    from .speech.realtime.profile_manager import VoiceProfileError

    mgr = get_application().voice_runtime
    if request.method == "GET":
        return JsonResponse(
            {
                "ok": True,
                "profile": mgr.profile_manager.status().model_dump(mode="json"),
            }
        )
    if request.method != "POST":
        return JsonResponse({"ok": False, "error": "Use GET or POST."}, status=405)

    payload = _json(request)
    target = str(payload.get("profile", "")).strip().lower()
    if not target:
        return JsonResponse({"ok": False, "error": "profile is required."}, status=400)
    reason = str(payload.get("reason", "api_request")).strip() or "api_request"
    try:
        st = mgr.switch_profile(target, reason=reason)
    except (VoiceProfileError, ValueError) as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)
    return JsonResponse({"ok": True, "status": st.model_dump(mode="json")})


def voice_realtime_devices_view(request):
    if request.method != "GET":
        return JsonResponse({"ok": False, "error": "Use GET."}, status=405)
    from .app.bootstrap import get_application

    mgr = get_application().voice_runtime
    devices = [dev.model_dump(mode="json") for dev in mgr.list_devices()]
    return JsonResponse({"ok": True, "devices": devices})


def voice_realtime_events_view(request):
    if request.method != "GET":
        return JsonResponse({"ok": False, "error": "Use GET."}, status=405)
    from .app.bootstrap import get_application

    mgr = get_application().voice_runtime
    once = request.GET.get("once") in ("1", "true", "yes")
    max_events_raw = request.GET.get("max_events")
    try:
        max_events = int(max_events_raw) if max_events_raw is not None else None
    except ValueError:
        max_events = None
    heartbeat_raw = request.GET.get("heartbeat_s")
    try:
        heartbeat_s = max(0.05, float(heartbeat_raw)) if heartbeat_raw is not None else 10.0
    except ValueError:
        heartbeat_s = 10.0

    def _generator():
        sub_id, ev_queue = mgr.dispatcher.subscribe()
        try:
            snap = {
                "event_type": "voice.snapshot",
                "payload": {
                    "status": mgr.status().model_dump(mode="json"),
                    "metrics": mgr.metrics_snapshot(),
                },
            }
            yield f"data: {json.dumps(snap, ensure_ascii=False)}\n\n"
            if once:
                return
            emitted = 0
            while True:
                item = ev_queue.get(timeout=heartbeat_s)
                if item is None:
                    if bool(ev_queue.stats()["closed"]):  # stream ended cleanly on shutdown
                        break
                    if max_events is not None:
                        break
                    yield ": keepalive\n\n"
                    continue
                yield f"data: {json.dumps(item, ensure_ascii=False)}\n\n"
                emitted += 1
                if max_events is not None and emitted >= max_events:
                    break
        finally:
            mgr.dispatcher.unsubscribe(sub_id)

    response = StreamingHttpResponse(_generator(), content_type="text/event-stream")
    response["Cache-Control"] = "no-cache"
    response["X-Accel-Buffering"] = "no"
    return response


@csrf_exempt
def voice_realtime_frame_view(request):
    if request.method != "POST":
        return JsonResponse({"ok": False, "error": "Use POST."}, status=405)
    import base64
    import binascii

    from pydantic import ValidationError

    from .app.bootstrap import get_application
    from .contracts.voice import AudioFrame

    payload = _json(request)
    raw_b64 = payload.get("pcm_base64") or payload.get("pcm_s16le_b64") or ""
    if not isinstance(raw_b64, str) or not raw_b64:
        return JsonResponse({"ok": False, "error": "pcm_base64 is required."}, status=400)
    try:
        pcm_bytes = base64.b64decode(raw_b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        return JsonResponse({"ok": False, "error": f"Invalid base64 audio: {exc}"}, status=400)
    try:
        frame = AudioFrame(
            sequence=int(payload.get("sequence", 0)),
            pcm_s16le=pcm_bytes,
            sample_rate=int(payload.get("sample_rate", 16000)),
            channels=int(payload.get("channels", 1)),
            timestamp_ms=float(payload.get("timestamp_ms", 0.0)),
            duration_ms=float(payload.get("duration_ms", 20.0)),
            device_id=payload.get("device_id") or None,
        )
    except (ValidationError, TypeError, ValueError) as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)

    mgr = get_application().voice_runtime
    events = mgr.feed_frame(frame)
    return JsonResponse(
        {
            "ok": True,
            "events": events,
            "status": mgr.status().model_dump(mode="json"),
        }
    )


def observability_traces(request):
    from .app.bootstrap import get_application
    from .observability.tracing import get_active_tracer

    tracer = get_active_tracer() or get_application().tracer
    if tracer is None:
        return JsonResponse({"ok": False, "error": "Tracer indisponível"}, status=503)
    try:
        limit = max(1, min(int(request.GET.get("limit", "100")), 500))
    except ValueError:
        limit = 100
    status_filter = (request.GET.get("status") or "").strip() or None
    channel_filter = (request.GET.get("channel") or "").strip() or None
    query = (request.GET.get("q") or "").strip() or None
    exclude_tests = request.GET.get("exclude_tests") == "1"
    all_traces = tracer.list_traces(
        limit=limit,
        status=status_filter,
        channel=channel_filter,
        query=query,
    )
    test_count = sum(1 for t in all_traces if (t.get("semantics") or {}).get("is_test"))
    real_count = len(all_traces) - test_count
    traces = [t for t in all_traces if not (exclude_tests and (t.get("semantics") or {}).get("is_test"))]
    metrics = {
        "total_loaded": len(traces),
        "real_count": real_count,
        "test_count": test_count,
        "failed_count": sum(1 for t in traces if t.get("status") == "failed"),
        "unverified_count": sum(1 for t in traces if (t.get("semantics") or {}).get("verification_state") == "unverified"),
        "not_executed_count": sum(
            1 for t in traces
            if (t.get("semantics") or {}).get("execution_state") in ("not_executed", "not_executed_no_tool_call", "not_executed_llm_refusal")
        ),
        "blocked_count": sum(1 for t in traces if (t.get("semantics") or {}).get("execution_state") == "blocked"),
        "incomplete_count": sum(1 for t in traces if t.get("status") == "incomplete"),
        "awaiting_approval_count": sum(1 for t in traces if t.get("status") == "awaiting_approval"),
    }
    summary = tracer.summary()
    metrics_scope = {
        "limit": limit,
        "returned": len(traces),
        "total_in_db": summary.get("total_traces"),
        "filtered": bool(status_filter or channel_filter or query or exclude_tests),
        "exclude_tests": exclude_tests,
    }
    return JsonResponse({
        "ok": True,
        "traces": traces,
        "summary": summary,
        "metrics": metrics,
        "metrics_scope": metrics_scope,
    })


def observability_trace_detail(request, trace_id: str):
    from django.http import HttpResponse
    from .app.bootstrap import get_application
    from .observability.tracing import get_active_tracer

    tracer = get_active_tracer() or get_application().tracer
    if tracer is None:
        return JsonResponse({"ok": False, "error": "Tracer indisponível"}, status=503)
    trace = tracer.get_trace(trace_id)
    if trace is None:
        return JsonResponse({"ok": False, "error": "Trace não encontrado"}, status=404)
    if request.GET.get("download") == "1":
        payload = json.dumps(trace, ensure_ascii=False, indent=2, default=str)
        resp = HttpResponse(payload, content_type="application/json; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="trace-{trace_id[:16]}.json"'
        return resp
    return JsonResponse({"ok": True, "trace": trace})


def observability_events_stream(request):
    """SSE stream backed by EventBus with persisted replay on reconnect."""
    from .app.bootstrap import get_application

    app = get_application()
    bus = app.context.event_bus
    events_q: queue.Queue[dict | None] = queue.Queue(maxsize=256)
    last_event_id = (
        request.headers.get("Last-Event-ID") or request.GET.get("last_event_id") or ""
    ).strip()

    def _on_bus_event(ev) -> None:
        data = {
            "id": ev.id,
            "event_type": ev.event_type,
            "source": ev.source,
            "task_id": ev.task_id,
            "session_id": ev.session_id,
            "correlation_id": ev.correlation_id,
            "payload": ev.payload,
            "timestamp": ev.timestamp.isoformat() if hasattr(ev.timestamp, "isoformat") else str(ev.timestamp),
        }
        try:
            events_q.put_nowait(data)
        except queue.Full:
            pass

    sub_id = bus.subscribe("*", _on_bus_event)

    def _generator():
        try:
            replayed_from = None
            resync_required = False
            if last_event_id:
                try:
                    replayed = app.context.events.list_recent(limit=50)
                    seen_anchor = False
                    for ev in reversed(replayed):
                        if ev.id == last_event_id:
                            seen_anchor = True
                            replayed_from = last_event_id
                            continue
                        if seen_anchor:
                            item = {
                                "id": ev.id,
                                "event_type": ev.event_type,
                                "source": ev.source,
                                "task_id": ev.task_id,
                                "session_id": ev.session_id,
                                "correlation_id": ev.correlation_id,
                                "payload": ev.payload,
                                "timestamp": ev.timestamp.isoformat() if hasattr(ev.timestamp, "isoformat") else str(ev.timestamp),
                                "replayed": True,
                            }
                            yield f"id: {ev.id}\ndata: {json.dumps(item, ensure_ascii=False, default=str)}\n\n"
                    if not seen_anchor:
                        resync_required = True
                except Exception:
                    resync_required = True
            yield f"data: {json.dumps({'type': 'connected', 'replayed_from': replayed_from, 'resync_required': resync_required})}\n\n"
            while True:
                try:
                    item = events_q.get(timeout=15.0)
                    if item is None:
                        break
                    yield f"id: {item['id']}\ndata: {json.dumps(item, ensure_ascii=False, default=str)}\n\n"
                except queue.Empty:
                    yield ": ping\n\n"
        finally:
            bus.unsubscribe(sub_id)

    response = StreamingHttpResponse(_generator(), content_type="text/event-stream")
    response["Cache-Control"] = "no-cache"
    response["X-Accel-Buffering"] = "no"
    return response
