"""Read-only Arch Linux health and maintenance sentry."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from .guardian import Guardian, canonical_args_digest
from .live_terminal import can_launch_floating_terminal, run_in_floating_terminal

_REAL_SENTINEL_GUARDIAN = Guardian

_SENTINEL_LOCK = threading.Lock()
_SENTINEL_CACHE: dict = {"timestamp": 0.0, "data": None}
_SENTINEL_TTL = 60.0
_SENTINEL_WARMING = False


def _run(command: list[str], timeout: int = 20) -> dict:
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
        return {"ok": result.returncode == 0, "stdout": result.stdout[-10000:], "stderr": result.stderr[-2000:], "returncode": result.returncode}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "stdout": "", "stderr": str(exc), "returncode": -1}


# --- V-03: privileged writes need a consumed Guardian approval -------------
# Diagnostics (snapshot/_run reads above) stay automatic. Anything that
# mutates the system (pacman -Syu, paccache, service restart) goes through
# _privileged_gate(): without a matching approval_id it returns a pending
# action and NEVER launches a terminal or subprocess.

def _privileged_gate(
    action: str,
    resource: str,
    approval_id: str,
    *,
    handler_args: dict | None = None,
    origin: str = "sentinel",
) -> dict:
    """Consume approval for a system write, or create a persistent Task-bound approval."""
    guardian = Guardian()
    is_real_guardian = Guardian is _REAL_SENTINEL_GUARDIAN and type(guardian) is _REAL_SENTINEL_GUARDIAN
    if approval_id:
        row = guardian.get(approval_id) if (is_real_guardian and hasattr(guardian, "get")) else None
        expected_digest = (
            canonical_args_digest("sentinel_maintenance", handler_args, resource)[1]
            if (is_real_guardian and row and row.get("args_sha256") and handler_args is not None)
            else None
        )
        consumed = (
            guardian.consume_approved(
                approval_id,
                action,
                resource,
                task_id=row.get("task_id") if row else None,
                args_sha256=expected_digest,
            )
            if is_real_guardian
            else guardian.consume_approved(approval_id, action, resource)
        )
        if consumed:
            return {
                "allowed": True,
                "id": approval_id,
                "task_id": row.get("task_id") if row else None,
                "status": "consumed",
            }
    if guardian.classify(action, resource) == 0:
        return {"allowed": True, **guardian.authorize(action, resource)}
    if approval_id:
        auth = {
            "id": approval_id,
            "status": "pending",
            "allowed": False,
            "risk_level": guardian.classify(action, resource),
        }
    elif is_real_guardian and handler_args is not None:
        from .runtime.background.task_approval_lifecycle import request_task_approval

        auth = request_task_approval(
            action=action,
            resource=resource,
            handler_name="sentinel_maintenance",
            handler_args=handler_args,
            origin=origin,
            title=action,
            guardian=guardian,
        )
    else:
        auth = guardian.authorize(action, resource)
    return {"allowed": bool(auth.get("allowed")), **auth}


def _pending_privileged(action_label: str, auth: dict, count: int = 0) -> dict:
    # Contract (D2): every pending action carries requires_terminal —
    # False here because approval, not a terminal, is the blocker.
    return {
        "ok": False,
        "resolved": False,
        "visible_terminal": False,
        "requires_terminal": False,
        "requires_approval": True,
        "approval": {"id": auth.get("id"), "status": auth.get("status", "pending"),
                     "risk_level": auth.get("risk_level", 2)},
        "count": count,
        "summary": (
            f"{action_label} aguarda aprovação Guardian "
            f"({str(auth.get('id') or '')[:8]}). Nenhum comando foi executado."
        ),
    }


def disk_usage() -> dict:
    result = _run(["df", "-B1", "--output=target,size,used,avail,pcent", "/"])
    if not result["ok"]:
        return {"ok": False, "error": result["stderr"]}
    lines = [line.split() for line in result["stdout"].strip().splitlines()[1:] if line.strip()]
    if not lines:
        return {"ok": False, "error": "Unexpected df output"}
    target, size, used, available, percent = lines[0]
    return {
        "ok": True,
        "target": target,
        "size_bytes": int(size),
        "used_bytes": int(used),
        "available_bytes": int(available),
        "percent": percent,
    }


def failed_services(limit: int = 20) -> dict:
    result = _run(["systemctl", "--failed", "--no-pager", "--plain"], timeout=10)
    return {
        "ok": result["ok"],
        "services": [line for line in result["stdout"].splitlines() if ".service" in line][:limit],
        "error": result["stderr"] if not result["ok"] else "",
    }


def recent_journal(limit: int = 30) -> dict:
    result = _run(["journalctl", "-p", "warning", "-b", "-n", str(limit), "--no-pager", "-o", "short-iso"], timeout=20)
    return {
        "ok": result["ok"],
        "entries": [line for line in result["stdout"].splitlines() if line.strip()],
        "error": result["stderr"] if not result["ok"] else "",
    }


def package_state() -> dict:
    checkupdates = shutil.which("checkupdates")
    pending = _run([checkupdates], timeout=8) if checkupdates else {"ok": False, "stdout": "", "stderr": "checkupdates unavailable"}
    orphaned = _run(["pacman", "-Qdt"], timeout=8)
    return {
        "ok": True,
        "updates": [line for line in pending["stdout"].splitlines() if line.strip()],
        "updates_available": pending["ok"] and bool(pending["stdout"].strip()),
        "orphaned_packages": [line for line in orphaned["stdout"].splitlines() if line.strip()],
        "checkupdates_error": pending["stderr"] if not pending["ok"] else "",
    }


def _warm_full_snapshot_async() -> None:
    global _SENTINEL_WARMING
    with _SENTINEL_LOCK:
        if _SENTINEL_WARMING:
            return
        _SENTINEL_WARMING = True

    def _run_warm() -> None:
        global _SENTINEL_WARMING
        try:
            snapshot(force=True, quick=False)
        except Exception:
            pass
        finally:
            with _SENTINEL_LOCK:
                _SENTINEL_WARMING = False

    threading.Thread(target=_run_warm, name="oros-sentinel-warm", daemon=True).start()


def snapshot(force: bool = False, quick: bool = False) -> dict:
    now = time.monotonic()
    if not force:
        with _SENTINEL_LOCK:
            if _SENTINEL_CACHE["data"] is not None and now - _SENTINEL_CACHE["timestamp"] < _SENTINEL_TTL:
                return _SENTINEL_CACHE["data"]

    if quick and not force:
        disk = disk_usage()
        warnings = []
        if disk["ok"] and int(disk["percent"].rstrip("%")) >= 85:
            warnings.append("Disk usage is above 85 percent")
        _warm_full_snapshot_async()
        return {
            "ok": True,
            "quick": True,
            "generated_at": datetime.now().isoformat(),
            "disk": disk,
            "failed_services": {"ok": True, "services": []},
            "journal": {"ok": True, "entries": []},
            "packages": {"ok": True, "updates": [], "updates_available": False, "orphaned_packages": []},
            "warnings": warnings,
        }

    disk = disk_usage()
    failed = failed_services()
    journal = recent_journal()
    packages = package_state()
    warnings = []
    if disk["ok"] and int(disk["percent"].rstrip("%")) >= 85:
        warnings.append("Disk usage is above 85 percent")
    if failed["services"]:
        warnings.append(f"{len(failed['services'])} failed system services")
    if packages["updates_available"]:
        warnings.append(f"{len(packages['updates'])} package updates available")
    if packages["orphaned_packages"]:
        warnings.append(f"{len(packages['orphaned_packages'])} orphaned packages")
    data = {
        "ok": True,
        "generated_at": datetime.now().isoformat(),
        "disk": disk,
        "failed_services": failed,
        "journal": journal,
        "packages": packages,
        "warnings": warnings,
    }
    with _SENTINEL_LOCK:
        _SENTINEL_CACHE["timestamp"] = time.monotonic()
        _SENTINEL_CACHE["data"] = data
    return data


_PACMAN_ERROR_RULES: tuple[tuple[str, str, re.Pattern[str], bool, str], ...] = (
    (
        "db_lock",
        "trava no banco do pacman",
        re.compile(
            r"unable to lock database|could not lock database|db\.lck|"
            r"n[aã]o foi poss[ií]vel (?:bloquear|travar) a base de dados|base de dados.*bloqueada",
            re.IGNORECASE,
        ),
        False,
        "O banco de dados do pacman está travado (/var/lib/pacman/db.lck). Verifique se não há outra instância do pacman rodando antes de remover a trava.",
    ),
    (
        "pgp_keyring",
        "erro de assinatura PGP / keyring",
        re.compile(
            r"PGP signature|signature from .+ is (?:invalid|unknown trust)|unknown trust|"
            r"corrupted \(invalid or corrupted package|chave .+ desconhecida|assinatura (?:PGP|inv[aá]lida|corrompida)",
            re.IGNORECASE,
        ),
        True,
        "Falha de assinatura PGP ou keyring desatualizado; vou atualizar o archlinux-keyring e tentar novamente.",
    ),
    (
        "mirror_sync",
        "falha de sincronização/download nos mirrors",
        re.compile(
            r"failed retrieving file|error:\s*failed to retrieve|404 Not Found|"
            r"could not resolve host|falha ao baixar|n[aã]o foi poss[ií]vel baixar|operation too slow",
            re.IGNORECASE,
        ),
        True,
        "Falha ao baixar pacotes dos mirrors; vou forçar sincronização completa com pacman -Syyu.",
    ),
    (
        "disk_space",
        "falta de espaço livre em disco",
        re.compile(
            r"not enough free disk space|partition .+ is too full|"
            r"espa[çc]o livre insuficiente|sem espa[çc]o em disco",
            re.IGNORECASE,
        ),
        True,
        "Falta de espaço em disco para a atualização; vou limpar o cache antigo de pacotes e tentar novamente.",
    ),
    (
        "file_conflict",
        "conflito de arquivos no sistema",
        re.compile(
            r"exists in filesystem|j[aá] existe no sistema de arquivos|conflicting files|arquivos em conflito",
            re.IGNORECASE,
        ),
        False,
        "Conflito de arquivos já existentes no sistema de arquivos; requer inspeção manual antes de sobrescrever.",
    ),
    (
        "user_cancelled",
        "operação cancelada ou senha não validada",
        re.compile(
            r"opera[çc][aã]o abortada|installation aborted|authentication failure|"
            r"incorrect password attempts|sudo: timed out|cancelad[oa] pelo usu[aá]rio",
            re.IGNORECASE,
        ),
        False,
        "A atualização foi cancelada no terminal ou a autenticação sudo não foi concluída.",
    ),
)


def _fix_command_for_error(code: str) -> list[str] | None:
    # V-03: no bash -lc anywhere. Each fix runs as an explicit argv list in
    # the floating terminal and still needs its own Guardian approval
    # (enforced at the call site via _privileged_gate).
    if code == "pgp_keyring":
        return ["sudo", "pacman", "-Sy", "--needed", "archlinux-keyring"]
    if code == "mirror_sync":
        return ["sudo", "pacman", "-Syyu"]
    if code == "disk_space":
        if shutil.which("paccache"):
            return ["sudo", "paccache", "-rk2"]
        return ["sudo", "pacman", "-Sc"]
    return None


def _fix_action_for_error(code: str) -> str:
    return f"fix system update {code}"


def diagnose_pacman_errors(output: str) -> dict[str, Any]:
    """Classify pacman update failures and propose safe corrective commands."""
    text = (output or "").strip()
    for code, label, pattern, auto_fixable, summary in _PACMAN_ERROR_RULES:
        if pattern.search(text):
            fix_cmd = _fix_command_for_error(code) if auto_fixable else None
            return {
                "code": code,
                "label": label,
                "auto_fixable": bool(auto_fixable and fix_cmd),
                "fix_command": fix_cmd,
                "summary": summary,
            }

    err_lines = [
        line.strip()
        for line in text.splitlines()
        if line.strip() and any(tok in line.casefold() for tok in ("error:", "erro:", "falha", "warning:"))
    ]
    excerpt = " | ".join(err_lines[-3:])[:220] if err_lines else text[-220:]
    return {
        "code": "unknown",
        "label": "erro não classificado no pacman",
        "auto_fixable": False,
        "fix_command": None,
        "summary": f"Falha na atualização do pacman: {excerpt or 'saída sem detalhes.'}",
    }


def _emit_step(on_event: Callable[[dict[str, Any]], None] | None, label: str, detail: str) -> None:
    if on_event is None:
        return
    try:
        on_event({"type": "step", "label": label, "detail": detail})
    except Exception:
        pass


def run_visible_system_update(
    snap: dict | None = None,
    *,
    on_event: Callable[[dict[str, Any]], None] | None = None,
    auto_retry_fix: bool = True,
    approval_id: str = "",
) -> dict[str, Any]:
    """Run pacman -Syu inside a visible floating terminal with error diagnosis and safe retry.

    V-03: a system update is privileged; without a consumed Guardian
    approval bound to this exact action it returns requires_approval and
    never opens a terminal.
    """
    updates = (snap or {}).get("packages", {}).get("updates") or []
    _count_pre = len(updates)
    # D1 (REPAIR-04): terminal availability is reported BEFORE approval —
    # without a graphical session there is nothing to approve into, so
    # requires_terminal=True wins regardless of approval state.
    if not can_launch_floating_terminal():
        return {
            "ok": False,
            "resolved": False,
            "visible_terminal": False,
            "requires_terminal": True,
            "count": _count_pre,
            "summary": (
                f"Identifiquei {_count_pre} atualizações pendentes no pacman, mas não há sessão gráfica Hyprland ativa "
                "para abrir o terminal flutuante visível e solicitar sua senha."
                if _count_pre
                else "Não há sessão gráfica Hyprland ativa para abrir o terminal flutuante visível."
            ),
        }
    _action = "update system packages pacman -Syu"
    _gate = _privileged_gate(_action, "pacman", approval_id, handler_args={"op": "system_update"})
    if not _gate["allowed"]:
        return _pending_privileged("Atualização do sistema", _gate, _count_pre)
    count = len(updates)
    pacman_bin = shutil.which("pacman") or ""
    if not pacman_bin:
        return {
            "ok": False,
            "resolved": False,
            "visible_terminal": False,
            "requires_terminal": False,
            "count": count,
            "summary": "Binário pacman não encontrado neste ambiente.",
        }

    _emit_step(
        on_event,
        "Terminal Flutuante",
        f"Abrindo terminal flutuante visível para atualizar {count or 'os'} pacotes via pacman...",
    )
    term_res = run_in_floating_terminal(
        ["sudo", pacman_bin, "-Syu"],
        title="OROS · Atualização do Sistema (pacman)",
        cwd="/home/borges",
        timeout=900,
        on_event=on_event,
        prompt_context="atualizar o sistema no pacman",
    )
    if not term_res.get("visible_terminal"):
        return {
            "ok": False,
            "resolved": False,
            "visible_terminal": False,
            "requires_terminal": True,
            "count": count,
            "summary": str(term_res.get("error") or "Falha ao abrir terminal flutuante para atualização."),
        }

    output = str(term_res.get("output") or "")
    if term_res.get("ok"):
        return {
            "ok": True,
            "resolved": True,
            "visible_terminal": True,
            "requires_terminal": False,
            "count": count,
            "session_id": term_res.get("session_id"),
            "log_path": term_res.get("log_path"),
            "password_prompted": bool(term_res.get("password_prompted")),
            "output": output[-4000:],
            "summary": (
                f"Tinham {count} atualizações pendentes que já foram resolvidas no terminal flutuante via pacman."
                if count
                else "A atualização do sistema no terminal flutuante via pacman foi concluída com sucesso."
            ),
        }

    if term_res.get("window_closed"):
        return {
            "ok": False,
            "resolved": False,
            "visible_terminal": True,
            "requires_terminal": False,
            "window_closed": True,
            "count": count,
            "session_id": term_res.get("session_id"),
            "output": output[-4000:],
            "summary": "A janela do terminal flutuante foi fechada antes de concluir a atualização no pacman.",
        }

    diag = diagnose_pacman_errors(output)
    # V-03: the auto-retry is itself a privileged write; it needs a
    # consumed approval bound to the fix. Without one, report and stop —
    # the original approval does not silently extend to the repair.
    _retry_gate = None
    if auto_retry_fix and diag.get("auto_fixable") and diag.get("fix_command"):
        _code = str(diag.get("code") or "")
        _retry_gate = _privileged_gate(
            _fix_action_for_error(_code),
            "pacman",
            "",
            handler_args={"op": "fix_update", "code": _code},
        )
    if auto_retry_fix and diag.get("auto_fixable") and diag.get("fix_command") and _retry_gate and not _retry_gate["allowed"]:
        # D3: the pending retry IS a pending action for the caller —
        # diagnosis, fix command and reason all ride along; the fix
        # itself was never executed (no second terminal launch).
        return {
            "ok": False, "resolved": False, "visible_terminal": True,
            "requires_terminal": False,
            "retried": False, "requires_approval": True,
            "pending_retry": {
                "code": diag.get("code"),
                "command": diag.get("fix_command"),
                "reason": diag.get("summary"),
                "approval": {"id": _retry_gate.get("id"), "status": "pending",
                             "risk_level": _retry_gate.get("risk_level", 2)},
            },
            "approval": {"id": _retry_gate.get("id"), "status": "pending",
                         "risk_level": _retry_gate.get("risk_level", 2)},
            "diagnosis": diag, "count": count, "session_id": term_res.get("session_id"),
            "output": output[-4000:],
            "summary": (
                f"A atualização falhou ({diag['label']}). A correção "
                f"'{diag['code']}' aguarda aprovação Guardian "
                f"({str(_retry_gate.get('id') or '')[:8]}); nenhum comando de correção foi executado."
            ),
        }
    if auto_retry_fix and diag.get("auto_fixable") and diag.get("fix_command"):
        _emit_step(
            on_event,
            "Correção Visível",
            f"Detectei {diag['label']}; abrindo terminal flutuante para corrigir e concluir a atualização...",
        )
        retry_res = run_in_floating_terminal(
            list(diag["fix_command"]),
            title=f"OROS · Correção ({diag['code']})",
            cwd="/home/borges",
            timeout=900,
            on_event=on_event,
            prompt_context=f"corrigir o {diag['label']} e concluir a atualização",
        )
        retry_out = str(retry_res.get("output") or "")
        if retry_res.get("ok"):
            return {
                "ok": True,
                "resolved": True,
                "visible_terminal": True,
                "requires_terminal": False,
                "retried": True,
                "diagnosis": diag,
                "count": count,
                "session_id": retry_res.get("session_id"),
                "log_path": retry_res.get("log_path"),
                "password_prompted": bool(term_res.get("password_prompted") or retry_res.get("password_prompted")),
                "output": retry_out[-4000:],
                "summary": (
                    f"Tinham {count} atualizações pendentes. Ocorreu {diag['label']}, "
                    "mas apliquei a correção visivelmente no terminal flutuante e concluí a atualização."
                    if count
                    else f"Ocorreu {diag['label']}, mas apliquei a correção visivelmente no terminal flutuante e concluí a atualização."
                ),
            }

        retry_diag = diagnose_pacman_errors(retry_out) if retry_out.strip() else diag
        return {
            "ok": False,
            "resolved": False,
            "visible_terminal": True,
            "requires_terminal": False,
            "retried": True,
            "diagnosis": retry_diag,
            "count": count,
            "session_id": retry_res.get("session_id"),
            "output": retry_out[-4000:] or output[-4000:],
            "summary": (
                f"Identifiquei {count} atualizações pendentes e tentei corrigir o {diag['label']} no terminal flutuante, "
                f"mas ainda falhou: {retry_diag['summary']}"
            ),
        }

    return {
        "ok": False,
        "resolved": False,
        "visible_terminal": True,
        "requires_terminal": False,
        "diagnosis": diag,
        "count": count,
        "session_id": term_res.get("session_id"),
        "output": output[-4000:],
        "summary": (
            f"Executei a atualização de {count} pacotes no terminal flutuante, mas houve falha ({diag['label']}): {diag['summary']}"
            if count
            else f"Executei a atualização no terminal flutuante, mas houve falha ({diag['label']}): {diag['summary']}"
        ),
    }


def run_proactive_maintenance(
    snap: dict | None = None,
    *,
    on_event: Callable[[dict[str, Any]], None] | None = None,
    allow_visible_terminal: bool = True,
    approval_id: str = "",
    approvals: dict[str, str] | None = None,
) -> dict:
    """Diagnostics stay automatic; privileged writes need consumed approvals.

    ``approval_id`` authorizes the package update; ``approvals["paccache"]``
    and per-service keys authorize the other writes. Without them those
    actions are reported as pending and nothing is executed (V-03).
    """
    _approvals = dict(approvals or {})
    """Resolve safe local maintenance visibly in a floating terminal without passwordless sudo."""
    from backend.observability.tracing import traced_endpoint

    with traced_endpoint(
        "sentinel",
        "sentinel.maintenance",
        component="sentinel",
        input_summary="proactive_maintenance",
    ) as sp:
        res = _run_proactive_maintenance_impl(
            snap,
            on_event=on_event,
            allow_visible_terminal=allow_visible_terminal,
            approval_id=approval_id,
            approvals=_approvals,
        )
        if isinstance(sp, dict):
            sp["attributes"].update({
                "enabled": res.get("enabled", True),
                "actions_count": len(res.get("actions") or []),
                "resolved_actions": res.get("resolved_actions") or [],
                "pending_actions": res.get("pending_actions") or [],
                "output_summary": f"actions={len(res.get('actions') or [])}, pending={len(res.get('pending_actions') or [])}",
            })
        return res


def _run_proactive_maintenance_impl(
    snap: dict | None = None,
    *,
    on_event: Callable[[dict[str, Any]], None] | None = None,
    allow_visible_terminal: bool = True,
    approval_id: str = "",
    approvals: dict[str, str] | None = None,
) -> dict:
    _approvals = dict(approvals or {})
    base_snap = snap or snapshot()
    if os.getenv("OROS_PROACTIVE_MAINTENANCE", "1").strip().lower() in {"0", "false", "no"}:
        return {
            "ok": True,
            "enabled": False,
            "snapshot_before": base_snap,
            "snapshot_after": base_snap,
            "actions": [],
            "resolved_actions": [],
            "pending_actions": [],
        }

    actions: list[dict] = []
    state_changed = False

    # 1. Pending Arch package updates (always visible in floating terminal; never hidden or sudo -n)
    updates = (base_snap.get("packages") or {}).get("updates") or []
    if updates:
        count = len(updates)
        if allow_visible_terminal:
            upd_action = run_visible_system_update(
                base_snap, on_event=on_event, auto_retry_fix=True, approval_id=approval_id,
            )
            upd_action["type"] = "package_updates"
            if upd_action.get("resolved"):
                state_changed = True
            actions.append(upd_action)
        else:
            actions.append({
                "type": "package_updates",
                "ok": False,
                "resolved": False,
                "requires_terminal": True,
                "count": count,
                "summary": f"Identifiquei {count} atualizações pendentes no pacman aguardando execução em terminal visível.",
            })

    # 2. Failed user-level systemd services (never restart OROS itself mid-request)
    if shutil.which("systemctl"):
        failed_usr = _run(["systemctl", "--user", "--failed", "--no-pager", "--plain"], timeout=3)
        if failed_usr.get("ok"):
            units: list[str] = []
            for line in failed_usr.get("stdout", "").splitlines():
                parts = line.strip().split()
                if parts and parts[0].endswith(".service") and not parts[0].startswith("oros-"):
                    units.append(parts[0])
            for unit in units[:3]:
                # V-03: restarting a service is a write; needs consumed approval.
                _svc_gate = _privileged_gate(
                    f"restart user service {unit}", unit,
                    _approvals.get(unit) or _approvals.get("restart_service", ""),
                    handler_args={"op": "restart_service", "unit": unit},
                )
                if not _svc_gate["allowed"]:
                    actions.append({
                        "type": "user_service_restart",
                        "ok": False, "resolved": False,
                        "requires_terminal": False,
                        "requires_approval": True,
                        "approval": {"id": _svc_gate.get("id"), "status": "pending",
                                     "risk_level": _svc_gate.get("risk_level", 2)},
                        "service": unit,
                        "summary": f"O serviço {unit} falhou; reinicialização aguarda aprovação Guardian ({str(_svc_gate.get('id') or '')[:8]}).",
                    })
                    continue
                restart_res = _run(["systemctl", "--user", "restart", unit], timeout=8)
                active_res = _run(["systemctl", "--user", "is-active", unit], timeout=3)
                if restart_res.get("ok") and active_res.get("ok"):
                    state_changed = True
                    actions.append({
                        "type": "user_service_restart",
                        "ok": True,
                        "resolved": True,
                        "requires_terminal": False,
                        "service": unit,
                        "summary": f"O serviço de usuário {unit} estava com falha e já foi reiniciado com sucesso.",
                    })
                else:
                    actions.append({
                        "type": "user_service_restart",
                        "ok": False,
                        "resolved": False,
                        "requires_terminal": False,
                        "service": unit,
                        "summary": f"O serviço de usuário {unit} apresentou falha e não pôde ser reativado automaticamente.",
                    })

    # 3. Clean stale temporary OROS screen captures (> 7 days)
    captures_dir = Path("/tmp/oros-captures")
    if captures_dir.is_dir():
        cutoff = time.time() - 7 * 86400
        removed = 0
        for item in captures_dir.iterdir():
            try:
                if item.is_file() and item.stat().st_mtime < cutoff:
                    item.unlink(missing_ok=True)
                    removed += 1
            except OSError:
                continue
        if removed:
            actions.append({
                "type": "temp_cleanup",
                "ok": True,
                "resolved": True,
                "requires_terminal": False,
                "count": removed,
                "summary": f"Limpei {removed} capturas temporárias antigas em /tmp/oros-captures.",
            })

    # 4. Clean pacman package cache when disk >= 80% (always via visible floating terminal, never sudo -n)
    disk_pct_raw = str((base_snap.get("disk") or {}).get("percent", "0")).rstrip("%")
    try:
        disk_pct = int(disk_pct_raw)
    except ValueError:
        disk_pct = 0
    if disk_pct >= 80:
        paccache_bin = shutil.which("paccache") or ""
        _pc_gate = _privileged_gate(
            "clean pacman cache paccache -rk2", "paccache",
            _approvals.get("paccache", ""),
            handler_args={"op": "paccache"},
        ) if paccache_bin else {"allowed": False, "id": None, "status": "pending", "risk_level": 2}
        if paccache_bin and allow_visible_terminal and not _pc_gate["allowed"]:
            actions.append({
                "type": "package_cache_cleanup",
                "ok": False, "resolved": False,
                "visible_terminal": False,
                "requires_terminal": not can_launch_floating_terminal(),
                "requires_approval": True,
                "approval": {"id": _pc_gate.get("id"), "status": "pending",
                             "risk_level": _pc_gate.get("risk_level", 2)},
                "summary": (
                    f"Disco em {disk_pct}%; limpeza do cache com paccache aguarda "
                    f"aprovação Guardian ({str(_pc_gate.get('id') or '')[:8]}). Nenhum comando foi executado."
                ),
            })
        elif paccache_bin and allow_visible_terminal and can_launch_floating_terminal():
            pc = run_in_floating_terminal(
                ["sudo", paccache_bin, "-rk2"],
                title="OROS · Limpeza de Cache (paccache)",
                cwd="/home/borges",
                timeout=300,
                on_event=on_event,
                prompt_context="limpar o cache antigo de pacotes",
            )
            if pc.get("ok"):
                state_changed = True
                actions.append({
                    "type": "package_cache_cleanup",
                    "ok": True,
                    "resolved": True,
                    "visible_terminal": True,
                    "summary": "O disco estava acima de 80% e limpei o cache antigo de pacotes no terminal flutuante com paccache.",
                })

    after_snap = snapshot(force=True, quick=False) if state_changed else base_snap
    return {
        "ok": True,
        "enabled": True,
        "snapshot_before": base_snap,
        "snapshot_after": after_snap,
        "actions": actions,
        "resolved_actions": [a for a in actions if a.get("resolved")],
        "pending_actions": [a for a in actions if not a.get("resolved")],
    }
