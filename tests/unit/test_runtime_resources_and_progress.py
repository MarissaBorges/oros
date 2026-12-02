"""Unit tests for ResourceManager, JobQueue, and adaptive ProgressReporter (AUT-03, AUT-09, §9.6)."""

from __future__ import annotations

from pathlib import Path

from backend.config import ConfigManager
from backend.core.event_bus import EventBus
from backend.observability.logging import StructuredLogger
from backend.runtime.background import (
    JobQueue,
    ProgressReporter,
    ResourceManager,
    ResourceRequest,
    ResourceSnapshot,
)
from backend.runtime.conversation import NotificationManager


def test_resource_manager_enforces_concurrency_gpu_vram_and_exclusive_keys() -> None:
    cfg_mgr = ConfigManager()
    cfg_mgr.load()
    cfg_mgr.update(
        {
            "execution": {"max_concurrent_tasks": 2, "resource_aware": True},
            "resources": {
                "max_cpu_percent": 80,
                "max_ram_percent": 85,
                "max_vram_mb": 4000,
                "gpu_inference_exclusive": True,
            },
        }
    )
    snapshot = ResourceSnapshot(
        cpu_percent=25.0,
        ram_percent=40.0,
        disk_free_gb=50.0,
        vram_used_mb=1000.0,
        gpu_busy=False,
    )
    rm = ResourceManager(cfg_mgr, probe=lambda: snapshot)

    # 1. GPU exclusive vs LLM inference
    rm.set_inference_active(True)
    ok, reason = rm.try_acquire("t_gpu", ResourceRequest(uses_gpu=True, vram_mb=500))
    assert ok is False and "inference" in reason.lower()
    rm.set_inference_active(False)

    # 2. Acquire first GPU task (uses 2000 MB + 1000 MB baseline = 3000 MB)
    ok1, _ = rm.try_acquire(
        "t1", ResourceRequest(uses_gpu=True, vram_mb=2000, exclusive_keys=("vault",))
    )
    assert ok1 is True

    # 3. Second GPU task blocked by gpu_inference_exclusive
    ok_gpu2, _ = rm.try_acquire("t_gpu2", ResourceRequest(uses_gpu=True, vram_mb=500))
    assert ok_gpu2 is False

    # 4. Exclusive key conflict
    ok_key, reason_key = rm.try_acquire(
        "t_key", ResourceRequest(exclusive_keys=("vault",))
    )
    assert ok_key is False and "conflict" in reason_key.lower()

    # 5. VRAM budget exceeded (3000 + 1500 > 4000)
    ok_vram, reason_vram = rm.try_acquire("t_vram", ResourceRequest(vram_mb=1500))
    assert ok_vram is False and "vram" in reason_vram.lower()

    # 6. Non-conflicting second task succeeds, third blocked by max_concurrent_tasks=2
    ok2, _ = rm.try_acquire("t2", ResourceRequest(vram_mb=500))
    assert ok2 is True
    ok3, reason_limit = rm.try_acquire("t3", ResourceRequest())
    assert ok3 is False and "concurrency limit" in reason_limit.lower()

    # 7. Release restores capacity
    assert rm.release("t1") is True
    assert rm.release("t2") is True
    assert rm.active_count() == 0

    # 8. High CPU / RAM snapshot blocks new tasks
    high_cpu = ResourceSnapshot(cpu_percent=95.0, ram_percent=40.0, disk_free_gb=50.0)
    rm_hot = ResourceManager(cfg_mgr, probe=lambda: high_cpu)
    ok_hot, reason_hot = rm_hot.try_acquire("t_hot", ResourceRequest())
    assert ok_hot is False and "cpu" in reason_hot.lower()


def test_job_queue_orders_by_priority_and_prevents_duplicates() -> None:
    q = JobQueue()
    assert q.enqueue("t_low", priority=4, handler_name="h", dedup_key="sync:vault") is True
    assert q.enqueue("t_high", priority=1, handler_name="h") is True
    assert q.enqueue("t_mid", priority=2, handler_name="h") is True

    # Duplicate by task_id or dedup_key rejected
    assert q.enqueue("t_high", priority=1, handler_name="h") is False
    assert q.enqueue("t_dup", priority=1, handler_name="h", dedup_key="sync:vault") is False

    ordered = [job.task_id for job in q.snapshot()]
    assert ordered == ["t_high", "t_mid", "t_low"]

    # Active dedup_key stays blocked until mark_finished
    q.mark_active("t_low", dedup_key="sync:vault")
    assert q.enqueue("t_low2", priority=1, handler_name="h", dedup_key="sync:vault") is False
    q.mark_finished("t_low", dedup_key="sync:vault")
    assert q.enqueue("t_low2", priority=1, handler_name="h", dedup_key="sync:vault") is True


def test_progress_reporter_suppresses_redundant_updates_and_keeps_high_signal(
    tmp_path: Path,
) -> None:
    cfg = ConfigManager()
    cfg.load()
    bus = EventBus()
    notif = NotificationManager()
    logger = StructuredLogger(tmp_path / "logs", component="progress")

    reporter = ProgressReporter(
        cfg,
        bus,
        notif,
        logger,
        min_interval_seconds=60.0,
        min_percent_delta=20.0,
    )

    assert reporter.report("tsk_1", "started", "Iniciada", percent=0.0) is True
    assert reporter.report("tsk_1", "progress", "Passo 1", percent=5.0) is True
    # Exact duplicate suppressed
    assert reporter.report("tsk_1", "progress", "Passo 1", percent=5.0) is False
    # Small delta (<20%) within min_interval_seconds suppressed
    assert reporter.report("tsk_1", "progress", "Passo 1b", percent=10.0) is False
    # Significant delta (>=20%) emitted
    assert reporter.report("tsk_1", "progress", "Passo 2", percent=30.0) is True
    # High-signal discovery & completion NEVER suppressed
    assert reporter.report("tsk_1", "discovery", "Disco degradado") is True
    assert reporter.report("tsk_1", "completed", "Concluída", percent=100.0) is True

    emitted_kinds = [item["kind"] for item in notif.list_notifications(task_id="tsk_1")]
    assert emitted_kinds == ["started", "progress", "progress", "discovery", "completed"]

    # Minimal mode suppresses routine progress completely
    cfg.update({"communication": {"progress_updates": "minimal"}})
    assert reporter.report("tsk_2", "progress", "Ruído", percent=50.0) is False
    assert reporter.report("tsk_2", "failed", "Falha real") is True
