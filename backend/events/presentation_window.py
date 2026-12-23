"""Dedicated local Chrome window for event presentations on Hyprland."""

from __future__ import annotations

import json
import logging
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit

from backend.user_prefs import load_user_preferences

_LOG = logging.getLogger(__name__)


def hyprland_env() -> dict[str, str] | None:
    runtime = Path(os.getenv("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"))
    signatures = [path.name for path in (runtime / "hypr").glob("*") if path.is_dir()]
    signature = os.getenv("HYPRLAND_INSTANCE_SIGNATURE") or (signatures[0] if len(signatures) == 1 else "")
    displays = [path.name for path in runtime.glob("wayland-*") if path.is_socket()]
    display = os.getenv("WAYLAND_DISPLAY") or (displays[0] if len(displays) == 1 else "")
    if not signature or not display:
        return None
    return {**os.environ, "XDG_RUNTIME_DIR": str(runtime), "HYPRLAND_INSTANCE_SIGNATURE": signature, "WAYLAND_DISPLAY": display}


class PresentationWindow:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._process: subprocess.Popen | None = None
        self._profile: tempfile.TemporaryDirectory | None = None
        self._blackout_process: subprocess.Popen | None = None
        self._blackout_profile: tempfile.TemporaryDirectory | None = None
        self._env: dict[str, str] | None = None
        self._guards: list[subprocess.Popen] = []
        self._disabled_monitors: list[str] = []
        self.execution_id: str | None = None
        self._shutdown = False
        self._cancelled: set[str] = set()
        self.selected_monitor: str | None = None
        self.monitor_selection_source: str | None = None

    @staticmethod
    def _select_monitor(monitors: list[dict], selected: str, env: dict[str, str]) -> tuple[dict | None, str]:
        monitor = next((m for m in monitors if selected != "auto" and m.get("name") == selected), None)
        if monitor:
            return monitor, "config"
        primary_name = env.get("OROS_PRIMARY_MONITOR")
        monitor = next((m for m in monitors if m.get("primary") is True or m.get("isPrimary") is True or (primary_name and m.get("name") == primary_name)), None)
        if monitor:
            return monitor, "environment-primary"
        monitor = next((m for m in monitors if m.get("focused") is True), None)
        if monitor:
            return monitor, "focused"
        return (monitors[0], "fallback") if monitors else (None, "unavailable")

    @staticmethod
    def _hyprctl(env: dict[str, str], *args: str) -> str:
        return subprocess.check_output(["hyprctl", *args], env=env, text=True, timeout=4)

    @classmethod
    def available_monitors(cls) -> list[dict]:
        env = hyprland_env()
        if not env:
            return []
        try:
            return json.loads(cls._hyprctl(env, "-j", "monitors"))
        except (OSError, subprocess.SubprocessError, ValueError):
            return []

    @classmethod
    def _set_dpms(cls, env: dict[str, str], monitor: str, action: str) -> bool:
        if action not in {"enable", "disable"} or not monitor.replace("-", "").replace("_", "").isalnum():
            return False
        try:
            cls._hyprctl(env, "eval", f'hl.dispatch(hl.dsp.dpms({{ action = "{action}", monitor = "{monitor}" }}))')
            return True
        except (OSError, subprocess.SubprocessError) as exc:
            _LOG.warning("dpms %s failed for monitor %s: %s", action, monitor, exc)
            return False

    @classmethod
    def _position(cls, env: dict[str, str], process: subprocess.Popen, monitor: str, fullscreen: bool) -> bool:
        if not monitor.replace("-", "").replace("_", "").isalnum():
            return False
        for _ in range(20):
            if process.poll() is not None:
                return False
            try:
                clients = json.loads(cls._hyprctl(env, "-j", "clients"))
                client = next(
                    (
                        item for item in clients
                        if item.get("pid") and (item["pid"] == process.pid or os.getpgid(item["pid"]) == process.pid)
                    ),
                    None,
                )
                if client:
                    selector = f'pid:{client["pid"]}'
                    cls._hyprctl(env, "eval", f'hl.dispatch(hl.dsp.window.move({{ window = "{selector}", monitor = "{monitor}", follow = true }}))')
                    if fullscreen:
                        cls._hyprctl(env, "eval", f'hl.dispatch(hl.dsp.window.fullscreen({{ window = "{selector}", mode = "fullscreen", action = "set" }}))')
                    return True
            except (OSError, subprocess.SubprocessError, ValueError, ProcessLookupError) as exc:
                _LOG.debug("presentation window positioning retry failed: %s", exc)
            time.sleep(0.2)
        _LOG.warning("presentation window could not be positioned on monitor %s (pid=%s)", monitor, process.pid)
        return False

    def open(self, execution_id: str) -> bool:
        if os.getenv("PYTEST_CURRENT_TEST"):
            return False
        with self._lock:
            if self._shutdown or execution_id in self._cancelled:
                self._cancelled.discard(execution_id)
                return False
            if self._process and self._process.poll() is None:
                self.execution_id = execution_id
                return True
            env = hyprland_env()
            chrome = shutil.which("google-chrome-stable") or shutil.which("google-chrome")
            if not env or not chrome:
                _LOG.warning("presentation window skipped: hyprland_env=%s chrome=%s", bool(env), bool(chrome))
                return False
            try:
                monitors = json.loads(self._hyprctl(env, "-j", "monitors"))
                prefs = load_user_preferences()
                selected = prefs.get("eventDisplayMonitor", "auto")
                primary, source = self._select_monitor(monitors, selected, env)
                if not primary:
                    return False
                self.selected_monitor = primary["name"]
                self.monitor_selection_source = source
                _LOG.info("event presentation monitor selected: %s (source=%s)", self.selected_monitor, source)
                self._env = env
                self.execution_id = execution_id
                secondary = [m for m in monitors if m.get("name") != primary["name"] and m.get("dpmsStatus", True)]
                self._disabled_monitors = []
                if prefs.get("eventSuspendSecondary") and secondary:
                    for mon in secondary:
                        mon_name = mon.get("name")
                        if mon_name and self._set_dpms(env, mon_name, "disable"):
                            self._disabled_monitors.append(mon_name)
                self._profile = tempfile.TemporaryDirectory(prefix="oros-presentation-")
                origin = os.getenv("OROS_PRESENTATION_ORIGIN", "http://127.0.0.1:8000").rstrip("/")
                parsed = urlsplit(origin)
                if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost"} or parsed.username or parsed.password or parsed.path or parsed.query:
                    raise ValueError("Presentation origin must be local HTTP")
                url = origin + "/?" + urlencode({"event_presentation": "1", "execution_id": execution_id})
                self._process = subprocess.Popen(
                    [chrome, f"--app={url}", *(["--start-fullscreen"] if prefs.get("eventFullscreen", True) else []), "--ozone-platform=wayland",
                     f"--user-data-dir={self._profile.name}", "--no-first-run", "--no-default-browser-check",
                     f"--window-position={primary['x']},{primary['y']}"],
                    env=env, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                process = self._process
                self._guards.append(subprocess.Popen(
                    [
                        sys.executable,
                        "-m",
                        "backend.events.presentation_guard",
                        str(os.getpid()),
                        str(process.pid),
                        str(process.pid),
                        *[f"dpms:{name}" for name in self._disabled_monitors],
                    ],
                    cwd=Path(__file__).resolve().parents[2], env=env, start_new_session=True,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                ))
                if not self._position(env, process, primary["name"], prefs.get("eventFullscreen", True)):
                    self.close()
                    return False
                self.execution_id = execution_id
                threading.Thread(target=self._watch, args=(process,), daemon=True).start()
                return True
            except (OSError, subprocess.SubprocessError, ValueError, KeyError, IndexError) as exc:
                _LOG.warning("presentation window open failed: %s", exc)
                self.close()
                return False

    def _watch(self, process: subprocess.Popen) -> None:
        process.wait()
        with self._lock:
            if self._process is process:
                self._cleanup()

    def _cleanup(self) -> None:
        for guard in self._guards:
            try:
                if guard.poll() is None:
                    guard.terminate()
                    guard.wait(timeout=2)
            except subprocess.TimeoutExpired:
                guard.kill()
                try:
                    guard.wait(timeout=2)
                except (OSError, subprocess.TimeoutExpired):
                    _LOG.warning("presentation guard did not exit after kill: pid=%s", guard.pid)
            except OSError:
                pass
        self._guards = []
        for process in (self._blackout_process, self._process):
            if process and process.poll() is None:
                try:
                    os.killpg(process.pid, signal.SIGTERM)
                    process.wait(timeout=2)
                except (OSError, subprocess.TimeoutExpired):
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                        process.wait(timeout=1)
                    except OSError:
                        pass
                    except subprocess.TimeoutExpired:
                        _LOG.error("presentation Chrome process did not exit after SIGKILL: pid=%s", process.pid)
        if self._env and self._disabled_monitors:
            for mon_name in self._disabled_monitors:
                self._set_dpms(self._env, mon_name, "enable")
        self._disabled_monitors = []
        self._blackout_process = None
        self._process = None
        self.execution_id = None
        if self._blackout_profile:
            self._blackout_profile.cleanup()
        self._blackout_profile = None
        if self._profile:
            self._profile.cleanup()
        self._profile = None

    def close(self) -> None:
        with self._lock:
            self._cleanup()

    def shutdown(self) -> None:
        with self._lock:
            self._shutdown = True
            self.close()

    def close_for(self, execution_id: str) -> None:
        with self._lock:
            self._cancelled.add(execution_id)
            if self.execution_id == execution_id:
                self.close()
                self._cancelled.discard(execution_id)

    def resume(self) -> None:
        with self._lock:
            self._shutdown = False
