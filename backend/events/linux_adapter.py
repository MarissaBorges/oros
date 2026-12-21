"""Native logind signal adapter for Linux session and sleep events."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import threading
import time
from datetime import datetime, timezone
from typing import Any, Callable


_LOCK_SIGNAL = re.compile(r"/org/freedesktop/login1/session/([^:]+): .*Session\.(Lock|Unlock)\s*\(")
_SLEEP_SIGNAL = re.compile(r"Manager\.PrepareForSleep\s*\((true|false),?\)", re.IGNORECASE)
_SESSION_NEW = re.compile(r"Manager\.SessionNew\s*\('([^']+)'")


class LinuxSessionAdapter:
    """Consumes systemd-logind D-Bus signals without polling."""

    def __init__(self, callback: Callable[[str, dict[str, Any]], None], logger: Any = None) -> None:
        self.callback = callback
        self.logger = logger
        self.session_id = os.getenv("XDG_SESSION_ID", "").strip()
        self._process: subprocess.Popen[str] | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._locked_at: float | None = None
        self._active = True

    @property
    def state(self) -> dict[str, Any]:
        return {"active": self._active, "locked_at": None, "locked_duration_seconds": None}

    def start(self) -> bool:
        self.session_id = self._discover_session_id() or self.session_id
        self._read_initial_state()
        gdbus = shutil.which("gdbus")
        if not gdbus:
            self._log("error", "linux.events_unavailable", "gdbus not found")
            return False
        try:
            self._process = subprocess.Popen(
                [gdbus, "monitor", "--system", "--dest", "org.freedesktop.login1"],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
        except OSError as exc:
            self._log("error", "linux.events_unavailable", str(exc))
            return False
        self._thread = threading.Thread(target=self._read_signals, name="oros-logind-events", daemon=True)
        self._thread.start()
        self._log("info", "linux.events_connected", "Listening to systemd-logind D-Bus signals")
        return True

    def stop(self) -> None:
        self._stop.set()
        process = self._process
        self._process = None
        if process is not None:
            process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2)
        self._thread = None

    def _read_signals(self) -> None:
        process = self._process
        if process is None or process.stdout is None:
            return
        try:
            for line in process.stdout:
                if self._stop.is_set():
                    break
                self._consume(line.strip())
            if not self._stop.is_set():
                self._log("error", "linux.events_disconnected", f"gdbus monitor exited ({process.poll()})")
        except (OSError, ValueError) as exc:
            if not self._stop.is_set():
                self._log("error", "linux.events_error", str(exc))

    def _consume(self, line: str) -> None:
        match = _LOCK_SIGNAL.search(line)
        if match and self.session_id and match.group(1).endswith("_" + self.session_id):
            signal = match.group(2).lower()
            if signal == "lock":
                self._locked_at = time.monotonic()
                self._active = False
                self._emit("system.session_locked", {"session_active": False, "locked_at": datetime.now(timezone.utc).isoformat(), "dedup_key": f"locked:{self.session_id}"})
            else:
                duration = time.monotonic() - self._locked_at if self._locked_at is not None else None
                self._locked_at = None
                self._active = True
                self._emit("system.session_unlocked", {"session_active": True, "locked_duration_seconds": duration, "dedup_key": f"unlocked:{self.session_id}"})
            return
        match = _SLEEP_SIGNAL.search(line)
        if match:
            sleeping = match.group(1).lower() == "true"
            self._active = not sleeping and self._locked_at is None
            self._emit("system.suspend" if sleeping else "system.resume", {"session_active": self._active, "dedup_key": "suspend" if sleeping else "resume"})
            return
        match = _SESSION_NEW.search(line)
        if match and self.session_id and match.group(1) == self.session_id:
            self._emit("system.session_started", {"session_active": True, "session_id": self.session_id, "dedup_key": f"session:{self.session_id}"})

    def _emit(self, signal: str, context: dict[str, Any]) -> None:
        try:
            self.callback(signal, context)
        except Exception as exc:
            self._log("error", "linux.events_dispatch_error", str(exc))

    def _discover_session_id(self) -> str:
        loginctl = shutil.which("loginctl")
        if not loginctl:
            return ""
        try:
            proc = subprocess.run([loginctl, "list-sessions", "--no-legend", "--no-pager"], capture_output=True, text=True, timeout=3)
        except (OSError, subprocess.TimeoutExpired):
            return ""
        candidates = []
        for row in proc.stdout.splitlines():
            columns = row.split()
            if len(columns) >= 4 and columns[1] == str(os.getuid()) and columns[3] != "-":
                candidates.append((columns[0], columns[3]))
        seat_ids = [session_id for session_id, _seat in candidates]
        if self.session_id in seat_ids:
            return self.session_id
        return seat_ids[0] if seat_ids else ""

    def _read_initial_state(self) -> None:
        loginctl = shutil.which("loginctl")
        if not loginctl or not self.session_id:
            self._active = False
            return
        try:
            proc = subprocess.run(
                [loginctl, "show-session", self.session_id, "--property=Active", "--property=LockedHint"],
                capture_output=True, text=True, timeout=3,
            )
        except (OSError, subprocess.TimeoutExpired):
            self._active = False
            return
        values = dict(line.split("=", 1) for line in proc.stdout.splitlines() if "=" in line)
        active = values.get("Active", "no").lower() in {"yes", "true", "1"}
        locked = values.get("LockedHint", "no").lower() in {"yes", "true", "1"}
        self._active = proc.returncode == 0 and active and not locked

    def _log(self, level: str, name: str, message: str) -> None:
        logger = self.logger
        if logger is not None:
            getattr(logger, level, logger.info)(name, message)
