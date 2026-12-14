"""Dunst restart only succeeds after the process is observed running."""

import subprocess

from backend import desktop_services


def test_restart_dunst_verifies_process_after_direct_launch(monkeypatch):
    running = [False]
    monkeypatch.setattr(desktop_services.shutil, "which", lambda name: {
        "dunst": "/usr/bin/dunst", "pgrep": "/usr/bin/pgrep",
    }.get(name))

    def run(args, timeout=5):
        if args[0].endswith("pgrep"):
            return subprocess.CompletedProcess(args, 0 if running[0] else 1,
                                               "123\n" if running[0] else "", "")
        raise AssertionError(args)

    class Process:
        def poll(self):
            return None

    def launch(*_args, **_kwargs):
        running[0] = True
        return Process()

    monkeypatch.setattr(desktop_services, "_run", run)
    monkeypatch.setattr(desktop_services.subprocess, "Popen", launch)
    monkeypatch.setattr(desktop_services.time, "sleep", lambda _seconds: None)
    result = desktop_services.restart_dunst()
    assert result == {"ok": True, "running": True, "method": "processo direto", "pids": ["123"]}


def test_restart_dunst_returns_systemd_error(monkeypatch):
    monkeypatch.setattr(desktop_services.shutil, "which", lambda name: "/usr/bin/systemctl" if name == "systemctl" else None)

    def run(args, timeout=5):
        if "cat" in args:
            return subprocess.CompletedProcess(args, 0, "unit", "")
        return subprocess.CompletedProcess(args, 1, "", "Failed to connect to bus")

    monkeypatch.setattr(desktop_services, "_run", run)
    result = desktop_services.restart_dunst()
    assert result["ok"] is False
    assert result["error"] == "Failed to connect to bus"


def test_failed_unit_with_running_dunst_restarts_process_directly(monkeypatch):
    running = [True]
    launched = []
    pid = ["123"]
    monkeypatch.setattr(desktop_services.shutil, "which", lambda name: {
        "systemctl": "/usr/bin/systemctl", "dunst": "/usr/bin/dunst",
        "pgrep": "/usr/bin/pgrep", "pkill": "/usr/bin/pkill",
    }.get(name))

    def run(args, timeout=5):
        if "cat" in args:
            return subprocess.CompletedProcess(args, 0, "unit", "")
        if "is-active" in args:
            return subprocess.CompletedProcess(args, 3, "failed\n", "")
        if args[0].endswith("pgrep"):
            return subprocess.CompletedProcess(args, 0 if running[0] else 1,
                                               f"{pid[0]}\n" if running[0] else "", "")
        if args[0].endswith("pkill"):
            running[0] = False
            return subprocess.CompletedProcess(args, 0, "", "")
        raise AssertionError(args)

    class Process:
        def poll(self):
            return None

    def launch(*_args, **_kwargs):
        launched.append(True)
        running[0] = True
        pid[0] = "456"
        return Process()

    monkeypatch.setattr(desktop_services, "_run", run)
    monkeypatch.setattr(desktop_services.subprocess, "Popen", launch)
    monkeypatch.setattr(desktop_services.time, "sleep", lambda _seconds: None)
    result = desktop_services.restart_dunst()
    assert launched == [True]
    assert result["ok"] is True
    assert result["method"] == "processo direto"
