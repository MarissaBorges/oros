"""Antigravity CLI (agy) coding agent integration for OROS."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable

from .live_terminal import run_in_floating_terminal
from .shell import is_allowed_directory, load_config

_JOBS_LOCK = threading.Lock()
_JOBS: dict[str, dict[str, Any]] = {}
_MAX_JOBS = 50

_AGY_STATUS_LOCK = threading.Lock()
_AGY_STATUS_CACHE: dict[str, Any] = {"timestamp": 0.0, "data": None}
_AGY_STATUS_TTL = 300.0


def agy_binary() -> str | None:
    return shutil.which("agy")


def agy_status(force: bool = False) -> dict[str, Any]:
    now = time.monotonic()
    if not force:
        with _AGY_STATUS_LOCK:
            cached = _AGY_STATUS_CACHE.get("data")
            if cached is not None and (now - float(_AGY_STATUS_CACHE["timestamp"])) < _AGY_STATUS_TTL:
                return dict(cached)

    binary = agy_binary()
    if not binary:
        result = {"available": False, "binary": None, "version": ""}
    else:
        version = ""
        try:
            proc = subprocess.run([binary, "--version"], capture_output=True, text=True, timeout=5)
            if proc.returncode == 0:
                version = proc.stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            pass
        result = {"available": True, "binary": binary, "version": version}

    with _AGY_STATUS_LOCK:
        _AGY_STATUS_CACHE["timestamp"] = now
        _AGY_STATUS_CACHE["data"] = dict(result)
    return result


def _validate_project_dir(project_path: str) -> tuple[Path | None, str | None]:
    config = load_config()
    allowed = list(config.get("allowed_project_dirs", [])) + list(config.get("allowed_shell_dirs", []))
    candidate = Path(project_path).expanduser().resolve()
    if not candidate.is_dir():
        return None, f"Diretório do projeto não encontrado: {candidate}"
    if not is_allowed_directory(str(candidate), allowed):
        return None, f"Projeto fora da allowlist do OROS: {candidate}"
    return candidate, None


def _parse_agy_output(stdout: str, stderr: str, returncode: int) -> dict[str, Any]:
    raw = stdout.strip()
    parsed: Any = None
    if raw:
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            # Handle trailing/leading log lines around a JSON payload
            for line in reversed(raw.splitlines()):
                line = line.strip()
                if line.startswith("{") and line.endswith("}"):
                    try:
                        parsed = json.loads(line)
                        break
                    except json.JSONDecodeError:
                        continue

    text_result = ""
    conversation_id = ""
    if isinstance(parsed, dict):
        text_result = str(
            parsed.get("result")
            or parsed.get("response")
            or parsed.get("text")
            or parsed.get("content")
            or parsed.get("message")
            or ""
        ).strip()
        conversation_id = str(parsed.get("conversation_id") or parsed.get("conversationId") or "")
    if not text_result:
        text_result = raw[-16000:]

    return {
        "ok": returncode == 0,
        "returncode": returncode,
        "result": text_result,
        "conversation_id": conversation_id,
        "raw_json": parsed if isinstance(parsed, dict) else None,
        "stderr": stderr.strip()[-4000:],
    }


def run_antigravity_task(
    prompt: str,
    project_path: str = "/home/borges/dev/oros",
    *,
    mode: str = "accept-edits",
    model: str = "",
    effort: str = "",
    timeout: int = 300,
    visible: bool = True,
    on_event: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Run an Antigravity CLI (`agy`) coding task visibly in a floating terminal by default."""
    clean_prompt = (prompt or "").strip()
    if not clean_prompt:
        return {"ok": False, "error": "O prompt da tarefa de código é obrigatório."}

    binary = agy_binary()
    if not binary:
        return {"ok": False, "error": "Antigravity CLI (agy) não encontrado no PATH."}

    project, err = _validate_project_dir(project_path)
    if err or project is None:
        return {"ok": False, "error": err or "Projeto inválido."}

    valid_modes = {"accept-edits", "auto", "plan"}
    chosen_mode = mode if mode in valid_modes else "accept-edits"
    bounded_timeout = max(15, min(int(timeout or 300), 900))

    cmd = [binary, "--print"]
    if not visible:
        cmd.extend(["--output-format", "json"])
    cmd.extend([
        "--mode",
        chosen_mode,
        "--add-dir",
        str(project),
        "--print-timeout",
        f"{bounded_timeout}s",
    ])
    if model:
        cmd.extend(["--model", model])
    if effort in {"low", "medium", "high", "xhigh", "max"}:
        cmd.extend(["--effort", effort])
    cmd.append(clean_prompt)

    started = time.time()
    if visible:
        if on_event is not None:
            try:
                on_event({
                    "type": "step",
                    "label": "Antigravity CLI",
                    "detail": f"Abrindo terminal flutuante do Antigravity CLI em {project.name}...",
                })
            except Exception:
                pass

        term_res = run_in_floating_terminal(
            cmd,
            title=f"OROS · Antigravity CLI ({project.name})",
            cwd=project,
            timeout=bounded_timeout + 30,
            on_event=on_event,
            prompt_context=f"executar o Antigravity CLI em {project.name}",
        )
        if not term_res.get("visible_terminal"):
            return {
                "ok": False,
                "visible_terminal": False,
                "returncode": -1,
                "result": "",
                "error": str(
                    term_res.get("error")
                    or "Não foi possível abrir o terminal flutuante para executar o Antigravity CLI de forma visível."
                ),
                "project": str(project),
                "mode": chosen_mode,
                "duration_s": round(time.time() - started, 2),
            }

        output = str(term_res.get("output") or "").strip()
        return {
            "ok": bool(term_res.get("ok")),
            "visible_terminal": True,
            "session_id": term_res.get("session_id"),
            "log_path": term_res.get("log_path"),
            "window_closed": bool(term_res.get("window_closed")),
            "returncode": term_res.get("exit_code", -1),
            "result": output[-16000:],
            "conversation_id": "",
            "error": str(term_res.get("error") or ""),
            "project": str(project),
            "mode": chosen_mode,
            "duration_s": term_res.get("duration_s", round(time.time() - started, 2)),
        }

    try:
        proc = subprocess.run(
            cmd,
            cwd=str(project),
            env=os.environ.copy(),
            capture_output=True,
            text=True,
            timeout=bounded_timeout + 15,
        )
        parsed = _parse_agy_output(proc.stdout, proc.stderr, proc.returncode)
        parsed["visible_terminal"] = False
        parsed["project"] = str(project)
        parsed["mode"] = chosen_mode
        parsed["duration_s"] = round(time.time() - started, 2)
        return parsed
    except subprocess.TimeoutExpired:
        return {
            "ok": False,
            "visible_terminal": False,
            "error": f"A tarefa no Antigravity CLI excedeu o limite de {bounded_timeout}s.",
            "project": str(project),
            "mode": chosen_mode,
            "duration_s": round(time.time() - started, 2),
        }
    except OSError as exc:
        return {
            "ok": False,
            "visible_terminal": False,
            "error": f"Falha ao executar agy: {exc}",
            "project": str(project),
            "mode": chosen_mode,
        }


def submit_agy_job(
    prompt: str,
    project_path: str = "/home/borges/dev/oros",
    *,
    mode: str = "accept-edits",
    model: str = "",
    effort: str = "",
    timeout: int = 300,
    visible: bool = True,
    on_event: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Start an Antigravity CLI coding task asynchronously and return a job handle."""
    project, err = _validate_project_dir(project_path)
    if err or project is None:
        return {"ok": False, "error": err or "Projeto inválido."}
    if not agy_binary():
        return {"ok": False, "error": "Antigravity CLI (agy) não encontrado no PATH."}

    job_id = uuid.uuid4().hex[:12]
    job = {
        "id": job_id,
        "status": "running",
        "prompt": prompt.strip(),
        "project": str(project),
        "mode": mode,
        "created_at": time.time(),
        "finished_at": None,
        "result": None,
    }
    with _JOBS_LOCK:
        if len(_JOBS) >= _MAX_JOBS:
            oldest = sorted(_JOBS.values(), key=lambda item: item["created_at"])[0]["id"]
            _JOBS.pop(oldest, None)
        _JOBS[job_id] = job

    def _runner() -> None:
        outcome = run_antigravity_task(
            prompt,
            str(project),
            mode=mode,
            model=model,
            effort=effort,
            timeout=timeout,
            visible=visible,
            on_event=on_event,
        )
        with _JOBS_LOCK:
            current = _JOBS.get(job_id)
            if current is not None:
                current["status"] = "completed" if outcome.get("ok") else "failed"
                current["finished_at"] = time.time()
                current["result"] = outcome

    thread = threading.Thread(target=_runner, name=f"oros-agy-{job_id}", daemon=True)
    thread.start()
    return {"ok": True, "job": dict(job)}


def get_agy_job(job_id: str) -> dict[str, Any] | None:
    with _JOBS_LOCK:
        job = _JOBS.get(job_id)
        return dict(job) if job else None


def list_agy_jobs() -> list[dict[str, Any]]:
    with _JOBS_LOCK:
        return [dict(item) for item in sorted(_JOBS.values(), key=lambda x: x["created_at"], reverse=True)]
