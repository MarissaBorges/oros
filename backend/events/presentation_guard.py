"""Remove presentation Chrome windows if their owner or watched window exits."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False


def stop_group(pid: int) -> None:
    try:
        os.killpg(pid, signal.SIGTERM)
    except ProcessLookupError:
        pass


def enable_dpms(monitor: str) -> None:
    if not monitor or not monitor.replace("-", "").replace("_", "").isalnum():
        return
    try:
        subprocess.run(
            ["hyprctl", "eval", f'hl.dispatch(hl.dsp.dpms({{ action = "enable", monitor = "{monitor}" }}))'],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=4,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        pass


def main() -> None:
    parent = int(sys.argv[1])
    watched = int(sys.argv[2])
    raw_cleanup = sys.argv[3:]
    pids = [int(item) for item in raw_cleanup if not item.startswith("dpms:")]
    monitors = [item[5:] for item in raw_cleanup if item.startswith("dpms:")]
    if not pids:
        pids = [watched]
    while alive(parent) and alive(watched):
        time.sleep(0.25)
    for pid in pids:
        stop_group(pid)
    for monitor in monitors:
        enable_dpms(monitor)


if __name__ == "__main__":
    main()
