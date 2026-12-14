"""Narrow, verified controls for desktop services used by voice commands."""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from typing import Any


def _run(args: list[str], timeout: float = 5) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=False)


def dunst_status() -> dict[str, Any]:
    """Report the current user's Dunst process, never infer status from old chat text."""
    pgrep = shutil.which("pgrep")
    if pgrep:
        try:
            check = _run([pgrep, "-u", str(os.getuid()), "-x", "dunst"])
            if check.returncode in (0, 1):
                status = {"ok": True, "running": check.returncode == 0,
                          "pids": check.stdout.split() if check.returncode == 0 else []}
                systemctl = shutil.which("systemctl")
                if systemctl:
                    service = _run([systemctl, "--user", "is-active", "dunst.service"])
                    status["service_state"] = service.stdout.strip() or "unknown"
                dunstctl = shutil.which("dunstctl")
                if dunstctl and status["running"]:
                    control = _run([dunstctl, "is-paused"])
                    status["responsive"] = control.returncode == 0
                return status
            return {"ok": False, "running": None, "error": check.stderr.strip() or "Falha ao consultar o processo Dunst."}
        except (OSError, subprocess.TimeoutExpired) as exc:
            return {"ok": False, "running": None, "error": str(exc)}
    return {"ok": False, "running": None, "error": "pgrep não está disponível para verificar o Dunst."}


def restart_dunst() -> dict[str, Any]:
    """Restart the user's Dunst and verify that its process came back."""
    systemctl = shutil.which("systemctl")
    dunst = shutil.which("dunst")
    method = ""
    try:
        unit_exists = bool(systemctl and _run([systemctl, "--user", "cat", "dunst.service"]).returncode == 0)
        current = dunst_status() if shutil.which("pgrep") else {"ok": False, "running": None}
        prior_pids = set(current.get("pids") or [])
        service_active = bool(systemctl and unit_exists and
                              _run([systemctl, "--user", "is-active", "dunst.service"]).returncode == 0)
        if unit_exists and (service_active or not current.get("running")):
            method = "systemd --user"
            operation = _run([systemctl, "--user", "restart", "dunst.service"], timeout=15)
            if operation.returncode != 0:
                return {"ok": False, "running": False, "method": method,
                        "error": operation.stderr.strip() or f"systemctl retornou {operation.returncode}."}
        elif dunst:
            method = "processo direto"
            if not current["ok"]:
                return {"ok": False, "running": None, "method": method, "error": current["error"]}
            if current["running"]:
                pkill = shutil.which("pkill")
                if not pkill:
                    return {"ok": False, "running": True, "method": method,
                            "error": "pkill não está disponível para reiniciar o processo existente."}
                stopped = _run([pkill, "-u", str(os.getuid()), "-x", "dunst"])
                if stopped.returncode != 0:
                    return {"ok": False, "running": True, "method": method,
                            "error": stopped.stderr.strip() or "Não consegui encerrar o Dunst anterior."}
                for _ in range(8):
                    time.sleep(0.1)
                    if not prior_pids.intersection(dunst_status().get("pids") or []):
                        break
                else:
                    return {"ok": False, "running": True, "method": method,
                            "error": "O processo Dunst anterior não encerrou."}
            proc = subprocess.Popen([dunst], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, start_new_session=True)
        else:
            return {"ok": False, "running": False,
                    "error": "Dunst não está instalado e não existe dunst.service no systemd do usuário."}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "running": None, "method": method, "error": str(exc)}

    for _ in range(12):
        time.sleep(0.25)
        status = dunst_status()
        if (status["ok"] and status["running"] and
                set(status["pids"]) - prior_pids and status.get("responsive") is not False):
            return {"ok": True, "running": True, "method": method, "pids": status["pids"]}
        if method == "processo direto" and proc.poll() is not None:
            return {"ok": False, "running": False, "method": method,
                    "error": f"Dunst encerrou ao iniciar (código {proc.returncode})."}
    status = dunst_status()
    return {"ok": False, "running": status.get("running"), "method": method,
            "error": status.get("error") or "O comando terminou, mas o processo Dunst não apareceu."}
