"""Admission ordering and idle lifecycle under concurrent inference."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event
import time

from backend.infrastructure.models.inference_manager import InferenceManager


def test_waiting_conversation_precedes_indexing():
    manager = InferenceManager()
    entered = Event()
    release = Event()
    order = []

    def first():
        with manager.lease("research"):
            entered.set()
            assert release.wait(2)

    def waiter(kind):
        with manager.lease(kind):
            order.append(kind)

    with ThreadPoolExecutor(max_workers=3) as pool:
        a = pool.submit(first)
        assert entered.wait(2)
        b = pool.submit(waiter, "indexing")
        c = pool.submit(waiter, "conversation")
        deadline = time.monotonic() + 2
        while manager.status()["waiting"] < 2 and time.monotonic() < deadline:
            time.sleep(0.001)
        assert manager.status()["waiting"] == 2
        release.set()
        a.result(timeout=2)
        b.result(timeout=2)
        c.result(timeout=2)
    assert order == ["conversation", "indexing"]


def test_idle_unload_waits_for_active_inference():
    now = [0.0]
    manager = InferenceManager(idle_seconds=10, clock=lambda: now[0])
    calls = []
    with manager.lease():
        now[0] = 20
        assert manager.unload_if_idle(lambda: calls.append(True) or True) is False
    now[0] = 29
    assert manager.unload_if_idle(lambda: calls.append(True) or True) is False
    now[0] = 31
    assert manager.unload_if_idle(lambda: calls.append(True) or True) is True
    assert calls == [True]
