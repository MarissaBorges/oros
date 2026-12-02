"""Resource-aware concurrency control for CPU, RAM, VRAM, GPU, disk, and exclusive locks (AUT-09)."""

from __future__ import annotations

import os
import shutil
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from backend.config.config_manager import ConfigManager


@dataclass(frozen=True)
class ResourceSnapshot:
    """Point-in-time system resource telemetry."""

    cpu_percent: float
    ram_percent: float
    disk_free_gb: float
    vram_used_mb: float = 0.0
    gpu_busy: bool = False
    external_processes: int = 0


@dataclass(frozen=True)
class ResourceRequest:
    """Declared resource requirements for a background task."""

    cpu_slots: int = 1
    vram_mb: int = 0
    uses_gpu: bool = False
    exclusive_keys: tuple[str, ...] = ()
    io_intensive: bool = False


@dataclass(frozen=True)
class _ResourceLease:
    task_id: str
    request: ResourceRequest


def default_linux_probe() -> ResourceSnapshot:
    """Read local Linux CPU/RAM/Disk telemetry without external dependencies."""
    cpu_pct = 0.0
    try:
        load1 = os.getloadavg()[0]
        cores = os.cpu_count() or 1
        cpu_pct = max(0.0, min(100.0, (load1 / cores) * 100.0))
    except OSError:
        cpu_pct = 0.0

    ram_pct = 0.0
    meminfo = Path("/proc/meminfo")
    try:
        if meminfo.is_file():
            vals: dict[str, int] = {}
            for line in meminfo.read_text(encoding="utf-8", errors="ignore").splitlines():
                if ":" not in line:
                    continue
                k, v = line.split(":", 1)
                num_part = v.strip().split()[0]
                if num_part.isdigit():
                    vals[k.strip()] = int(num_part)
            total = vals.get("MemTotal", 0)
            avail = vals.get("MemAvailable", vals.get("MemFree", 0))
            if total > 0:
                ram_pct = max(0.0, min(100.0, ((total - avail) / total) * 100.0))
    except OSError:
        ram_pct = 0.0

    disk_free_gb = 0.0
    try:
        usage = shutil.disk_usage(".")
        disk_free_gb = round(usage.free / (1024**3), 2)
    except OSError:
        disk_free_gb = 0.0

    return ResourceSnapshot(
        cpu_percent=round(cpu_pct, 2),
        ram_percent=round(ram_pct, 2),
        disk_free_gb=disk_free_gb,
        vram_used_mb=0.0,
        gpu_busy=False,
    )


class ResourceManager:
    """Controls background concurrency and prevents GPU/resource contention."""

    def __init__(
        self,
        config_manager: ConfigManager,
        probe: Callable[[], ResourceSnapshot] = default_linux_probe,
    ) -> None:
        self._config_manager = config_manager
        self._probe = probe
        self._lock = threading.RLock()
        self._active_leases: dict[str, _ResourceLease] = {}
        self._inference_active = False

    def set_inference_active(self, active: bool) -> None:
        with self._lock:
            self._inference_active = bool(active)

    def is_inference_active(self) -> bool:
        with self._lock:
            return self._inference_active

    @staticmethod
    def parse_request(required_resources: dict[str, Any] | None) -> ResourceRequest:
        raw = required_resources or {}
        raw_keys = raw.get("exclusive_keys", ())
        if isinstance(raw_keys, str):
            keys = (raw_keys,) if raw_keys.strip() else ()
        elif isinstance(raw_keys, (list, tuple, set)):
            keys = tuple(str(k).strip() for k in raw_keys if str(k).strip())
        else:
            keys = ()
        return ResourceRequest(
            cpu_slots=max(1, int(raw.get("cpu_slots", 1))),
            vram_mb=max(0, int(raw.get("vram_mb", 0))),
            uses_gpu=bool(raw.get("uses_gpu", False)),
            exclusive_keys=keys,
            io_intensive=bool(raw.get("io_intensive", False)),
        )

    def _check_acquire_locked(
        self, task_id: str, request: ResourceRequest
    ) -> tuple[bool, str]:
        if task_id in self._active_leases:
            return False, f"Task '{task_id}' already holds an active resource lease"

        cfg = self._config_manager.get()
        if len(self._active_leases) >= cfg.execution.max_concurrent_tasks:
            return (
                False,
                f"Concurrency limit reached ({len(self._active_leases)}/{cfg.execution.max_concurrent_tasks})",
            )

        snapshot = self._probe()
        if cfg.execution.resource_aware:
            if snapshot.cpu_percent > cfg.resources.max_cpu_percent:
                return (
                    False,
                    f"CPU utilization {snapshot.cpu_percent:.1f}% exceeds limit {cfg.resources.max_cpu_percent}%",
                )
            if snapshot.ram_percent > cfg.resources.max_ram_percent:
                return (
                    False,
                    f"RAM utilization {snapshot.ram_percent:.1f}% exceeds limit {cfg.resources.max_ram_percent}%",
                )

        if request.uses_gpu and cfg.resources.gpu_inference_exclusive:
            if self._inference_active or snapshot.gpu_busy:
                return False, "GPU busy with active inference"
            if any(lease.request.uses_gpu for lease in self._active_leases.values()):
                return False, "GPU exclusive lock held by another task"

        if request.vram_mb > 0:
            allocated_vram = sum(
                lease.request.vram_mb for lease in self._active_leases.values()
            )
            projected = allocated_vram + snapshot.vram_used_mb + request.vram_mb
            if projected > cfg.resources.max_vram_mb:
                return (
                    False,
                    f"Projected VRAM {projected:.0f}MB exceeds limit {cfg.resources.max_vram_mb}MB",
                )

        if request.exclusive_keys:
            held_keys = {
                key
                for lease in self._active_leases.values()
                for key in lease.request.exclusive_keys
            }
            conflict = sorted(set(request.exclusive_keys) & held_keys)
            if conflict:
                return False, f"Exclusive resource conflict on {conflict}"

        return True, "ok"

    def can_acquire(self, task_id: str, request: ResourceRequest) -> tuple[bool, str]:
        with self._lock:
            return self._check_acquire_locked(task_id, request)

    def try_acquire(self, task_id: str, request: ResourceRequest) -> tuple[bool, str]:
        with self._lock:
            ok, reason = self._check_acquire_locked(task_id, request)
            if not ok:
                return False, reason
            self._active_leases[task_id] = _ResourceLease(task_id=task_id, request=request)
            return True, "acquired"

    def release(self, task_id: str) -> bool:
        with self._lock:
            return self._active_leases.pop(task_id, None) is not None

    def active_count(self) -> int:
        with self._lock:
            return len(self._active_leases)

    def status(self) -> dict[str, Any]:
        with self._lock:
            cfg = self._config_manager.get()
            snapshot = self._probe()
            return {
                "active_tasks": len(self._active_leases),
                "max_concurrent_tasks": cfg.execution.max_concurrent_tasks,
                "active_task_ids": sorted(self._active_leases.keys()),
                "inference_active": self._inference_active,
                "allocated_vram_mb": sum(
                    lease.request.vram_mb for lease in self._active_leases.values()
                ),
                "snapshot": {
                    "cpu_percent": snapshot.cpu_percent,
                    "ram_percent": snapshot.ram_percent,
                    "disk_free_gb": snapshot.disk_free_gb,
                    "vram_used_mb": snapshot.vram_used_mb,
                    "gpu_busy": snapshot.gpu_busy,
                },
            }
