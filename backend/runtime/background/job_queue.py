"""Thread-safe priority job queue with duplicate prevention (AUT-03)."""

from __future__ import annotations

import heapq
import threading
import time
from dataclasses import dataclass


@dataclass(frozen=True)
class QueuedJob:
    """Pending background execution item."""

    task_id: str
    priority: int
    handler_name: str
    dedup_key: str | None
    enqueued_at: float
    seq: int


class JobQueue:
    """Priority queue preventing duplicate queued or active executions."""

    def __init__(self) -> None:
        self._condition = threading.Condition()
        self._heap: list[tuple[int, int, QueuedJob]] = []
        self._queued_ids: set[str] = set()
        self._active_ids: set[str] = set()
        self._queued_dedup: dict[str, str] = {}
        self._active_dedup: dict[str, str] = {}
        self._seq = 0

    def enqueue(
        self,
        task_id: str,
        *,
        priority: int = 3,
        handler_name: str = "default",
        dedup_key: str | None = None,
    ) -> bool:
        clean_dedup = dedup_key.strip() if dedup_key else None
        with self._condition:
            if task_id in self._queued_ids or task_id in self._active_ids:
                return False
            if clean_dedup and (
                clean_dedup in self._queued_dedup or clean_dedup in self._active_dedup
            ):
                return False

            self._seq += 1
            job = QueuedJob(
                task_id=task_id,
                priority=int(priority),
                handler_name=handler_name,
                dedup_key=clean_dedup,
                enqueued_at=time.monotonic(),
                seq=self._seq,
            )
            heapq.heappush(self._heap, (job.priority, job.seq, job))
            self._queued_ids.add(task_id)
            if clean_dedup:
                self._queued_dedup[clean_dedup] = task_id
            self._condition.notify_all()
            return True

    def remove(self, task_id: str) -> bool:
        with self._condition:
            if task_id not in self._queued_ids:
                return False
            self._queued_ids.discard(task_id)
            new_heap: list[tuple[int, int, QueuedJob]] = []
            removed_dedup: str | None = None
            for prio, seq, job in self._heap:
                if job.task_id == task_id:
                    removed_dedup = job.dedup_key
                else:
                    new_heap.append((prio, seq, job))
            heapq.heapify(new_heap)
            self._heap = new_heap
            if removed_dedup:
                self._queued_dedup.pop(removed_dedup, None)
            self._condition.notify_all()
            return True

    def snapshot(self) -> list[QueuedJob]:
        with self._condition:
            ordered = sorted(self._heap, key=lambda item: (item[0], item[1]))
            return [item[2] for item in ordered]

    def mark_active(self, task_id: str, dedup_key: str | None = None) -> None:
        with self._condition:
            if task_id in self._queued_ids:
                self.remove(task_id)
            self._active_ids.add(task_id)
            if dedup_key:
                self._active_dedup[dedup_key] = task_id

    def mark_finished(self, task_id: str, dedup_key: str | None = None) -> None:
        with self._condition:
            self._active_ids.discard(task_id)
            if dedup_key:
                self._active_dedup.pop(dedup_key, None)
            else:
                stale = [k for k, v in self._active_dedup.items() if v == task_id]
                for key in stale:
                    self._active_dedup.pop(key, None)
            self._condition.notify_all()

    def is_known(self, task_id: str, dedup_key: str | None = None) -> bool:
        with self._condition:
            if task_id in self._queued_ids or task_id in self._active_ids:
                return True
            if dedup_key and (
                dedup_key in self._queued_dedup or dedup_key in self._active_dedup
            ):
                return True
            return False

    def size(self) -> int:
        with self._condition:
            return len(self._queued_ids)

    def wait_for_work(self, timeout: float = 0.05) -> None:
        with self._condition:
            if not self._heap:
                self._condition.wait(timeout=timeout)

    def notify_all(self) -> None:
        with self._condition:
            self._condition.notify_all()
