"""Cached local RAG retrieval and Ollama helper utilities for OROS."""

from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx


ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
IGNORED = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build"}
EXTENSIONS = {".md", ".txt", ".py", ".js", ".ts", ".tsx", ".jsx", ".json", ".html", ".css"}

SYSTEM_PROMPT = """Você é OROS, um assistente técnico pessoal especialista em documentação, código e operação local do computador.
Responda em português claro, com precisão e sem inventar fatos.
Quando houver fontes recuperadas, cite-as com fidelidade. Quando não houver fontes locais, use seu conhecimento geral de forma útil e objetiva.
Entregue uma resposta direta, com passos ou código quando ajudar.
"""

_SOURCE_CACHE_LOCK = threading.Lock()
_SOURCE_CACHE: dict = {"timestamp": 0.0, "sources": []}
_SOURCE_CACHE_TTL = 20.0

_OLLAMA_CACHE_LOCK = threading.Lock()
_OLLAMA_CACHE: dict = {"timestamp": 0.0, "models": [], "ok": False}
_OLLAMA_CACHE_TTL = 15.0

_EMBED_KEYWORDS = ("embed", "bge", "nomic", "mxbai", "minilm", "e5")


def _words(text: str) -> set[str]:
    return set(re.findall(r"[\wÀ-ÿ]{3,}", text.lower()))


def invalidate_source_cache() -> None:
    with _SOURCE_CACHE_LOCK:
        _SOURCE_CACHE["timestamp"] = 0.0


def _read_sources() -> list[dict]:
    now = time.monotonic()
    with _SOURCE_CACHE_LOCK:
        if now - _SOURCE_CACHE["timestamp"] < _SOURCE_CACHE_TTL:
            return _SOURCE_CACHE["sources"]

    sources: list[dict] = []
    scan_dirs = [DATA_DIR / "collections", DATA_DIR / "repos"]
    for scan_dir in scan_dirs:
        if not scan_dir.is_dir():
            continue
        for path in scan_dir.rglob("*"):
            if not path.is_file() or path.suffix.lower() not in EXTENSIONS or any(part in IGNORED for part in path.parts):
                continue
            if path.name == "urls.json":
                continue
            try:
                content = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if content.strip():
                sources.append({
                    "title": path.stem.replace("_", " "),
                    "path": str(path.relative_to(ROOT)),
                    "url": "",
                    "content": content,
                    "_words": _words(content),
                })

    if DATA_DIR.is_dir():
        for collection in DATA_DIR.glob("collections/*/urls.json"):
            try:
                urls = json.loads(collection.read_text(encoding="utf-8")).get("urls_vistas", [])
            except (OSError, json.JSONDecodeError):
                urls = []
            for url in urls:
                host = urlparse(url).hostname
                if not host:
                    continue
                for item in sources:
                    if host in item["path"] and not item["url"]:
                        item["url"] = url
                        break

    with _SOURCE_CACHE_LOCK:
        _SOURCE_CACHE["timestamp"] = now
        _SOURCE_CACHE["sources"] = sources
    return sources


def search_sources(query: str, limit: int = 6) -> list[dict]:
    from contextlib import nullcontext
    from backend.observability.tracing import current_trace_context, get_active_tracer

    tr = get_active_tracer()
    cm = (
        tr.span("rag.search", component="rag", attributes={"query": query, "limit": limit})
        if tr is not None and current_trace_context().trace_id
        else nullcontext(None)
    )
    with cm as sp:
        terms = _words(query)
        if not terms:
            return []
        ranked = []
        for source in _read_sources():
            score = len(terms & source["_words"])
            if score:
                ranked.append((score, source))
        ranked.sort(key=lambda item: item[0], reverse=True)
        selected = []
        for score, source in ranked[:limit]:
            excerpt = source["content"][:4000]
            selected.append({
                "title": source["title"],
                "path": source["path"],
                "url": source["url"],
                "content": source["content"],
                "score": score,
                "excerpt": excerpt,
            })
        if isinstance(sp, dict):
            sp["attributes"]["hits"] = len(selected)
            sp["attributes"]["titles"] = [s["title"] for s in selected]
        return selected


def build_prompt(question: str, history: list[dict], sources: list[dict]) -> str:
    context = "\n\n".join(
        f"[FONTE {index}] {item['title']} | arquivo: {item['path']} | URL: {item.get('url') or 'local'}\n{item['excerpt']}"
        for index, item in enumerate(sources, 1)
    )
    conversation = "\n".join(f"{item.get('role', 'user')}: {item.get('content', '')}" for item in history[-6:])
    return (
        f"{SYSTEM_PROMPT}\n\nHISTÓRICO:\n{conversation}\n\n"
        f"CONTEXTO RECUPERADO:\n{context or 'Nenhuma fonte local específica foi encontrada.'}\n\n"
        f"PERGUNTA ATUAL:\n{question}"
    )


def get_ollama_models(force: bool = False) -> tuple[bool, list[str]]:
    """Return (ollama_ok, installed_model_names) with short TTL caching."""
    now = time.monotonic()
    if not force:
        with _OLLAMA_CACHE_LOCK:
            if now - _OLLAMA_CACHE["timestamp"] < _OLLAMA_CACHE_TTL:
                return _OLLAMA_CACHE["ok"], list(_OLLAMA_CACHE["models"])

    endpoint = os.getenv("OROS_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
    try:
        response = httpx.get(f"{endpoint}/api/tags", timeout=2.5)
        response.raise_for_status()
        models = [item["name"] for item in response.json().get("models", []) if item.get("name")]
        ok = True
    except Exception:
        models = []
        ok = False

    with _OLLAMA_CACHE_LOCK:
        _OLLAMA_CACHE["timestamp"] = now
        _OLLAMA_CACHE["models"] = models
        _OLLAMA_CACHE["ok"] = ok
    return ok, list(models)


def select_best_chat_model(installed_models: list[str] | None = None) -> str:
    """Pick the best available chat/tool-calling Ollama model without hitting 404s."""
    env_model = os.getenv("OROS_OLLAMA_MODEL", "").strip()
    if installed_models is None:
        _, installed_models = get_ollama_models()

    if env_model and (not installed_models or env_model in installed_models):
        return env_model

    chat_models = [
        name for name in installed_models
        if not any(kw in name.casefold() for kw in _EMBED_KEYWORDS)
    ]
    preferred_order = (
        "qwen3:8b",
        "qwen2.5:7b",
        "qwen3:4b-instruct",
        "qwen3:4b-instruct-2507-q4_K_M",
        "gemma3:4b",
        "qwen2.5:3b",
        "llama3.1:8b",
        "llama3.2:3b",
        "qwen3:4b",
        "mistral:7b-instruct-q4_K_M",
        "mistral:latest",
        "deepseek-r1:1.5b",
    )
    for candidate in preferred_order:
        if candidate in chat_models:
            return candidate
    if chat_models:
        return chat_models[0]
    return env_model or "qwen2.5:3b"


def ask_ollama(prompt: str) -> tuple[str | None, str | None, str]:
    """Direct Ollama fallback using the best installed local model."""
    from contextlib import nullcontext
    from backend.observability.tracing import current_trace_context, get_active_tracer

    tr = get_active_tracer()
    cm = (
        tr.span("model.fallback_ollama", component="rag", attributes={"prompt_chars": len(prompt)})
        if tr is not None and current_trace_context().trace_id
        else nullcontext(None)
    )
    with cm as sp:
        ok, installed = get_ollama_models()
        model = select_best_chat_model(installed)
        endpoint = os.getenv("OROS_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
        if not ok:
            if isinstance(sp, dict):
                sp["status"] = "error"
                sp["attributes"]["error"] = "Ollama unreachable"
            return None, "O servidor local Ollama não está acessível em 127.0.0.1:11434.", model

        candidates = [model] + [
            m for m in installed
            if m != model and not any(kw in m.casefold() for kw in _EMBED_KEYWORDS)
        ]
        last_error = ""
        num_ctx = int(os.getenv("OROS_NUM_CTX", "4096"))
        for candidate in candidates:
            try:
                response = httpx.post(
                    f"{endpoint}/api/chat",
                    json={
                        "model": candidate,
                        "messages": [{"role": "user", "content": prompt}],
                        "stream": False,
                        "keep_alive": "10m",
                        "options": {"temperature": 0.3, "num_predict": 900, "num_ctx": num_ctx},
                    },
                    timeout=120,
                )
                if response.status_code == 404:
                    last_error = f"Modelo local não encontrado: {candidate}"
                    continue
                response.raise_for_status()
                payload = response.json()
                answer = str(payload.get("message", {}).get("content", "")).strip()
                if answer:
                    if isinstance(sp, dict):
                        sp["attributes"]["chosen_model"] = candidate
                        sp["attributes"]["usage"] = {
                            "prompt_tokens": int(payload.get("prompt_eval_count") or 0),
                            "completion_tokens": int(payload.get("eval_count") or 0),
                        }
                    return answer, None, candidate
                last_error = f"O modelo {candidate} retornou uma resposta vazia."
            except httpx.HTTPError as exc:
                last_error = f"Falha ao consultar Ollama: {exc}"
                continue
        if isinstance(sp, dict):
            sp["status"] = "error"
            sp["attributes"]["error"] = last_error or "Ollama unavailable"
        return None, last_error or "O Ollama não está disponível.", model


def ask_huggingface(prompt: str) -> tuple[str | None, str | None]:
    from contextlib import nullcontext
    from backend.observability.tracing import current_trace_context, get_active_tracer

    tr = get_active_tracer()
    token = os.getenv("HF_TOKEN") or os.getenv("HUGGINGFACE_API_KEY")
    model = os.getenv("HF_MODEL", "meta-llama/Llama-3.2-3B-Instruct")
    cm = (
        tr.span("model.fallback_hf", component="rag", attributes={"model": model, "prompt_chars": len(prompt)})
        if tr is not None and current_trace_context().trace_id
        else nullcontext(None)
    )
    with cm as sp:
        try:
            from backend.app.bootstrap import get_application

            ctx = get_application().context
            if str(getattr(ctx.config_manager.get().system, "offline_mode", "") or "").lower() == "strict":
                if isinstance(sp, dict):
                    sp["status"] = "error"
                    sp["attributes"]["error"] = "blocked_offline"
                return None, "blocked_offline"
            if ctx.quota_manager.status("huggingface").rate_limited:
                if isinstance(sp, dict):
                    sp["status"] = "error"
                    sp["attributes"]["error"] = "quota_or_budget_exhausted"
                return None, "quota_or_budget_exhausted"
        except Exception:
            ctx = None
        if not token:
            if isinstance(sp, dict):
                sp["status"] = "error"
            return None, "HF_TOKEN não configurado e Ollama indisponível."
        endpoint = f"https://api-inference.huggingface.co/models/{model}"
        try:
            response = httpx.post(
                endpoint,
                headers={"Authorization": f"Bearer {token}"},
                json={"inputs": prompt, "parameters": {"max_new_tokens": 900, "temperature": 0.2, "return_full_text": False}},
                timeout=90,
            )
            response.raise_for_status()
            payload = response.json()
            if isinstance(payload, list) and payload and "generated_text" in payload[0]:
                if ctx is not None:
                    try:
                        ctx.quota_manager.record_usage("huggingface", requests=1)
                    except Exception:
                        pass
                return payload[0]["generated_text"].strip(), None
            if isinstance(payload, dict) and payload.get("error"):
                if isinstance(sp, dict):
                    sp["status"] = "error"
                return None, payload["error"]
            return None, "A API do Hugging Face retornou uma resposta inesperada."
        except httpx.HTTPError as exc:
            if isinstance(sp, dict):
                sp["status"] = "error"
                sp["attributes"]["error"] = str(exc)
            return None, f"Falha ao consultar o Hugging Face: {exc}"
