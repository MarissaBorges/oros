"""Remove presentation Chrome windows if their owner or watched window exits."""

from __future__ import annotations

import os
import signal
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


def main() -> None:
    parent, watched, *cleanup = map(int, sys.argv[1:])
    if not cleanup:
        cleanup = [watched]
    while alive(parent) and alive(watched):
        time.sleep(0.25)
    for pid in cleanup:
        stop_group(pid)


if __name__ == "__main__":
    main()
