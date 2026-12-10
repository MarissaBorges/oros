"""Read-only hardware telemetry from the machine running O.R.O.S."""

from __future__ import annotations

import platform
import re
import shutil
import subprocess
import time
import os
from pathlib import Path


def _cpu_percent() -> float | None:
    def sample() -> tuple[int, int] | None:
        try:
            fields = Path("/proc/stat").read_text().splitlines()[0].split()[1:]
            values = [int(value) for value in fields]
            return sum(values), sum(values) - values[3] - (values[4] if len(values) > 4 else 0)
        except (OSError, ValueError, IndexError):
            return None

    first = sample()
    if first is None:
        return None
    time.sleep(0.08)
    second = sample()
    if second is None:
        return None
    total, busy = second[0] - first[0], second[1] - first[1]
    return round(max(0, min(100, busy * 100 / total)), 1) if total > 0 else None


def _memory() -> dict:
    try:
        values = {}
        for line in Path("/proc/meminfo").read_text().splitlines():
            match = re.match(r"(MemTotal|MemAvailable):\s+(\d+)", line)
            if match:
                values[match.group(1)] = int(match.group(2)) * 1024
        total = values["MemTotal"]
        available = values["MemAvailable"]
        used = total - available
        return {"total_gb": round(total / 1e9, 1), "used_gb": round(used / 1e9, 1), "percent_used": round(used * 100 / total) if total else None}
    except (OSError, ValueError, KeyError):
        return {"total_gb": None, "used_gb": None, "percent_used": None}


def _gpu() -> dict:
    smi = shutil.which("nvidia-smi")
    if not smi:
        return {"name": None, "vram_total_gb": None, "vram_used_gb": None, "available": False}
    try:
        result = subprocess.run(
            [smi, "--query-gpu=name,memory.total,memory.used", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=3, check=True,
        )
        name, total, used = result.stdout.strip().splitlines()[0].split(",", 2)
        return {"name": name.strip(), "vram_total_gb": round(int(total) / 1024, 1), "vram_used_gb": round(int(used) / 1024, 1), "available": True}
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return {"name": None, "vram_total_gb": None, "vram_used_gb": None, "available": False}


def _temperature() -> float | None:
    for zone in Path("/sys/class/thermal").glob("thermal_zone*"):
        try:
            zone_type = (zone / "type").read_text().strip().lower()
            if not any(token in zone_type for token in ("cpu", "x86_pkg", "k10temp", "coretemp")):
                continue
            value = float((zone / "temp").read_text().strip())
            return round(value / 1000 if value > 1000 else value, 1)
        except (OSError, ValueError):
            continue
    for sensor in Path("/sys/class/hwmon").glob("hwmon*/temp*_input"):
        try:
            parent = sensor.parent
            label = (parent / sensor.name.replace("_input", "_label")).read_text().strip().lower()
            if label and not any(token in label for token in ("cpu", "package", "tctl", "tdie", "core")):
                continue
            value = float(sensor.read_text().strip())
            return round(value / 1000 if value > 1000 else value, 1)
        except (OSError, ValueError):
            continue
    return None


def snapshot() -> dict:
    memory = _memory()
    try:
        disk = shutil.disk_usage("/")
        disk_data = {"total_gb": round(disk.total / 1e9, 1), "used_gb": round(disk.used / 1e9, 1), "percent_used": round(disk.used * 100 / disk.total) if disk.total else None}
    except OSError:
        disk_data = {"total_gb": None, "used_gb": None, "percent_used": None}
    try:
        cpu_name = next((line.split(":", 1)[1].strip() for line in Path("/proc/cpuinfo").read_text().splitlines() if line.startswith("model name")), platform.processor() or None)
    except OSError:
        cpu_name = platform.processor() or None
    return {
        "ok": True,
        "generated_at": time.time(),
        "os": platform.platform(),
        "cpu": {"name": cpu_name, "logical_cores": os.cpu_count(), "percent_used": _cpu_percent(), "temperature_c": _temperature()},
        "memory": memory,
        "disk": disk_data,
        "gpu": _gpu(),
    }
