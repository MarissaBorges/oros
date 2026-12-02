"""Unit tests for the decoupled EventBus (FND-05)."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path

from backend.contracts.events import Event, StandardEventType
from backend.core.event_bus import EventBus
from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.infrastructure.persistence.repositories import SQLiteEventRepository
from backend.observability.logging import StructuredLogger


def test_event_bus_wildcard_isolation_and_unsubscribe(tmp_path: Path) -> None:
    logger = StructuredLogger(tmp_path / "logs", component="test")
    bus = EventBus(logger=logger)
    seen: list[str] = []

    def failing_handler(_event: Event) -> None:
        raise RuntimeError("boom")

    def ok_handler(event: Event) -> None:
        seen.append(f"ok:{event.event_type}")

    sub_fail = bus.subscribe("task.*", failing_handler, subscriber_name="failing")
    bus.subscribe("*", ok_handler, subscriber_name="wildcard")

    res = bus.publish(
        Event(event_type=StandardEventType.TASK_CREATED, source="test", task_id="tsk_1")
    )
    assert res.delivered == 1
    assert len(res.errors) == 1
    assert res.errors[0]["subscriber"] == "failing"
    assert seen == ["ok:task.created"]

    assert bus.unsubscribe(sub_fail) is True
    res2 = bus.publish(
        Event(event_type=StandardEventType.TASK_STARTED, source="test", task_id="tsk_1")
    )
    assert res2.delivered == 1
    assert res2.errors == []
    assert seen == ["ok:task.created", "ok:task.started"]


def test_event_bus_idempotency_persistence_and_replay(tmp_path: Path) -> None:
    db = SQLiteDatabase(tmp_path / "events.sqlite3")
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    repo = SQLiteEventRepository(db)

    bus1 = EventBus(event_repository=repo)
    delivered_count = 0

    def counter(_ev: Event) -> None:
        nonlocal delivered_count
        delivered_count += 1

    bus1.subscribe("task.*", counter)
    t0 = datetime.now(timezone.utc) - timedelta(seconds=1)

    ev = Event(
        event_type=StandardEventType.TASK_COMPLETED,
        source="worker",
        task_id="tsk_42",
        correlation_id="corr_42",
        idempotency_key="idem-task-42-done",
        payload={"ok": True},
    )
    r1 = bus1.publish(ev)
    r2 = bus1.publish(ev)
    assert r1.persisted is True
    assert r1.duplicate is False
    assert r1.delivered == 1
    assert r2.duplicate is True
    assert r2.delivered == 0
    assert delivered_count == 1

    # Fresh EventBus instance against same DB must also deduplicate
    bus2 = EventBus(event_repository=repo)
    bus2.subscribe("task.*", counter)
    r3 = bus2.publish(
        Event(
            event_type=StandardEventType.TASK_COMPLETED,
            source="worker",
            task_id="tsk_42",
            correlation_id="corr_42",
            idempotency_key="idem-task-42-done",
        )
    )
    assert r3.duplicate is True
    assert delivered_count == 1

    replayed = bus2.replay(task_id="tsk_42", since=t0)
    assert len(replayed) == 1
    assert replayed[0].idempotency_key == "idem-task-42-done"


def test_event_bus_async_dispatch() -> None:
    bus = EventBus()
    captured: list[str] = []

    async def async_handler(event: Event) -> None:
        await asyncio.sleep(0)
        captured.append(event.event_type)

    bus.subscribe("initiative.*", async_handler)
    res = asyncio.run(
        bus.publish_async(
            Event(event_type=StandardEventType.INITIATIVE_DETECTED, source="proactivity")
        )
    )
    assert res.delivered == 1
    assert captured == ["initiative.detected"]
