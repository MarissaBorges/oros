from __future__ import annotations

import json
import multiprocessing
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from django.test import RequestFactory

from backend.contracts.event_triggers import EventTrigger
from backend.contracts.events import Event
from backend.core.event_bus import EventBus
from backend.events.trigger_service import EventTriggerService
from backend.infrastructure.persistence.database import SQLiteDatabase
from backend.infrastructure.persistence.migrations.v028_event_triggers import MIGRATION_V028
from backend.infrastructure.persistence.migrations.v029_event_execution import MIGRATION_V029
from backend.infrastructure.persistence.repositories.event_triggers import SQLiteEventTriggerRepository


class _Runtime:
    def register_tick_handler(self, handler):
        self.tick_handler = handler


class _Logger:
    def info(self, *args, **kwargs):
        pass

    def error(self, *args, **kwargs):
        pass


def _reserve_from_process(db_path, key, event_id, queue):
    from backend.contracts.events import Event
    from backend.infrastructure.persistence.database import SQLiteDatabase
    from backend.infrastructure.persistence.repositories.event_triggers import SQLiteEventTriggerRepository

    repository = SQLiteEventTriggerRepository(SQLiteDatabase(db_path))
    event = Event(
        event_type="event.trigger_activated", source="test", idempotency_key=event_id,
        payload={"activation": {"activation_id": event_id}},
    )
    queue.put(repository.reserve_activation(
        "arrival-voice", key, datetime.now(timezone.utc), cooldown_seconds=0,
        deduplication_seconds=60, event=event,
    )[0])


@pytest.fixture
def event_service(tmp_path, monkeypatch):
    db = SQLiteDatabase(tmp_path / "events.sqlite3")
    with db.transaction() as conn:
        MIGRATION_V028.apply(conn)
        MIGRATION_V029.apply(conn)
    bus = EventBus()
    context = SimpleNamespace(event_bus=bus, logger=_Logger())
    service = EventTriggerService(context, SQLiteEventTriggerRepository(db), _Runtime())
    monkeypatch.setattr(service, "_do_not_disturb", lambda: False)
    monkeypatch.setattr(service, "_fullscreen", lambda: False)
    return service


def _trigger(**overrides):
    data = {
        "id": "arrival-voice",
        "name": "Cheguei por voz",
        "type": "voice",
        "parameters": {"phrases": ["Oros, cheguei", "Oros, voltei"]},
        "event_id": "arrival",
        "conditions": {"deduplication_seconds": 30},
    }
    data.update(overrides)
    return data


def test_persistent_crud_and_deterministic_phrase_dispatch(event_service):
    trigger = event_service.create(_trigger())
    reopened = SQLiteEventTriggerRepository(event_service.repository.db)
    assert reopened.get(trigger.id).name == "Cheguei por voz"

    received = []
    event_service.context.event_bus.subscribe("event.trigger_activated", received.append, subscriber_name="test_consumer")
    matched = event_service.activate_phrase("Óros, VOLTEI!", source="voice")
    assert matched["accepted"] is True
    assert len(received) == 1
    activation = received[0].payload["activation"]
    assert activation["schema_version"] == 1
    assert activation["trigger_id"] == trigger.id
    assert activation["event_id"] == "arrival"
    assert activation["conditions"]["passed"] is True
    assert activation["trace_id"]
    assert event_service.match_phrase("Oros, bom dia", source="voice") is None

    updated = event_service.update(trigger.id, {"name": "Cheguei", "enabled": False})
    assert updated.name == "Cheguei" and not updated.enabled
    assert event_service.match_phrase("Oros, cheguei", source="voice") is None
    assert event_service.set_enabled(trigger.id, True).enabled
    assert event_service.delete(trigger.id)
    assert event_service.get(trigger.id) is None


def test_cooldown_state_survives_service_reconstruction(event_service, monkeypatch):
    trigger = event_service.create(_trigger(conditions={"cooldown_seconds": 3600, "deduplication_seconds": 0}))
    assert event_service.activate_phrase("Oros, cheguei", source="voice")["accepted"]
    restored = EventTriggerService(
        event_service.context,
        SQLiteEventTriggerRepository(event_service.repository.db),
        _Runtime(),
    )
    monkeypatch.setattr(restored, "_do_not_disturb", lambda: False)
    denied = restored.activate_phrase("Oros, voltei", source="voice")
    assert not denied["accepted"] and "cooldown" in denied["reason"]


def test_activation_reservation_is_atomic_across_processes(event_service):
    event_service.create(_trigger())
    ctx = multiprocessing.get_context("fork")
    queue = ctx.Queue()
    workers = [ctx.Process(target=_reserve_from_process, args=(
        str(event_service.repository.db.db_path), "same-phrase", f"act-{i}", queue,
    )) for i in range(2)]
    for worker in workers:
        worker.start()
    outcomes = [queue.get(timeout=5) for _ in workers]
    for worker in workers:
        worker.join(timeout=5)
        assert worker.exitcode == 0
    assert sorted(outcomes) == [False, True]
    with event_service.repository.db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM event_activation_outbox").fetchone()[0] == 1


def test_unpublished_activation_is_recovered_from_outbox(event_service, monkeypatch):
    trigger = event_service.create(_trigger())
    original_publish = event_service.context.event_bus.publish
    monkeypatch.setattr(event_service.context.event_bus, "publish", lambda _: (_ for _ in ()).throw(OSError("crash window")))
    outcome = event_service.activate_phrase("Oros, cheguei", source="voice")
    assert not outcome["accepted"]
    assert len(event_service.repository.pending_activations()) == 1

    received = []
    event_service.context.event_bus.subscribe("event.trigger_activated", received.append)
    monkeypatch.setattr(event_service.context.event_bus, "publish", original_publish)
    event_service.start()
    assert len(received) == 1
    assert received[0].payload["activation"]["trigger_id"] == trigger.id
    assert event_service.repository.pending_activations() == []


def test_system_lock_duration_cooldown_and_explicit_phrase_scope(event_service):
    unlock = event_service.create(_trigger(
        id="arrival-unlock",
        name="Cheguei ao desbloquear",
        type="system",
        parameters={"signal": "system.session_unlocked"},
        conditions={"minimum_locked_seconds": 1800, "cooldown_seconds": 7200},
    ))
    suppressed = event_service.activate(
        unlock, source="system.session_unlocked",
        context={"session_active": True, "locked_duration_seconds": 1200},
    )
    assert not suppressed["accepted"]
    assert "minimum_locked_seconds" in suppressed["reason"]
    accepted = event_service.activate(
        unlock, source="system.session_unlocked",
        context={"session_active": True, "locked_duration_seconds": 1800, "dedup_key": "unlock-1"},
    )
    assert accepted["accepted"]
    cooldown = event_service.activate(
        unlock, source="system.session_unlocked",
        context={"session_active": True, "locked_duration_seconds": 2000, "dedup_key": "unlock-2"},
    )
    assert not cooldown["accepted"] and "cooldown" in cooldown["reason"]

    with pytest.raises(ValueError, match="system.session_unlocked"):
        EventTrigger.model_validate(_trigger(conditions={"minimum_locked_seconds": 1800}))


def test_do_not_disturb_fullscreen_and_active_session_conditions(event_service, monkeypatch):
    event_service.create(_trigger(conditions={
        "respect_do_not_disturb": True,
        "suppress_if_fullscreen": True,
    }))
    monkeypatch.setattr(event_service, "_do_not_disturb", lambda: True)
    dnd = event_service.activate_phrase("Oros, cheguei", source="voice")
    assert not dnd["accepted"] and "do_not_disturb" in dnd["reason"]
    monkeypatch.setattr(event_service, "_do_not_disturb", lambda: False)
    monkeypatch.setattr(event_service, "_fullscreen", lambda: True)
    fullscreen = event_service.activate_phrase("Oros, cheguei", source="voice")
    assert not fullscreen["accepted"] and "fullscreen" in fullscreen["reason"]

    inactive = EventTrigger.model_validate(_trigger(
        id="internal-inactive", type="internal", parameters={"event_type": "agent.task_completed"},
    ))
    event_service._session["active"] = False
    result = event_service.activate(inactive, source="internal.agent.task_completed", context={"session_active": False})
    assert not result["accepted"] and "session_active" in result["reason"]
    manual = event_service.create(_trigger(id="manual-idle", type="manual", parameters={}))
    result = event_service.activate_manual(manual.id)
    assert not result["accepted"] and "session_active" in result["reason"]


def test_concurrent_duplicate_phrase_emits_once(event_service):
    trigger = event_service.create(_trigger(conditions={"deduplication_seconds": 60}))
    received = []
    event_service.context.event_bus.subscribe("event.trigger_activated", received.append)
    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(lambda _: event_service.activate_phrase("Oros, cheguei", source="voice"), range(16)))
    assert sum(bool(outcome["accepted"]) for outcome in outcomes) == 1
    assert len(received) == 1


def test_internal_event_adapter_records_activation(event_service):
    trigger = event_service.create(_trigger(
        id="task-finished", name="Task concluída", type="internal", parameters={"event_type": "task.completed"},
    ))
    received = []
    event_service.context.event_bus.subscribe("event.trigger_activated", received.append)
    event_service.context.event_bus.subscribe("*", event_service._on_event, subscriber_name="trigger_adapter_test")
    event_service.context.event_bus.publish(
        Event(
            event_type="task.completed", source="test", payload={"sensitive": "not-forwarded"}
        )
    )
    assert len(received) == 1
    activation = received[0].payload["activation"]
    assert activation["trigger_id"] == trigger.id
    assert "payload" not in activation["context"]


def test_schedule_and_manual_adapters_dispatch_only_activation(event_service):
    now = datetime.now(timezone.utc)
    event_service.create(_trigger(
        id="morning-schedule", name="Bom dia agendado", type="schedule",
        parameters={"schedule": {"time": now.strftime("%H:%M"), "days": [now.weekday()], "timezone": "UTC"}},
        event_id="good_morning", conditions={"deduplication_seconds": 5},
    ))
    manual = event_service.create(_trigger(
        id="morning-manual", name="Bom dia manual", type="manual", parameters={}, event_id="good_morning",
    ))
    received = []
    event_service.context.event_bus.subscribe("event.trigger_activated", received.append)
    event_service._schedule_tick()
    outcome = event_service.activate_manual(manual.id)
    assert outcome["accepted"]
    assert len(received) == 2
    assert all(row.event_type == "event.trigger_activated" for row in received)
    assert all("execution" not in row.payload for row in received)


def test_management_api_crud_and_remote_auth_boundary(event_service, monkeypatch):
    from django.conf import settings

    if not settings.configured:
        settings.configure(DEFAULT_CHARSET="utf-8", SECRET_KEY="test", ALLOWED_HOSTS=["testserver", "127.0.0.1"])
    from backend.app import bootstrap
    from backend import views
    from backend.remote_access import RemoteAccessMiddleware

    monkeypatch.setattr(bootstrap, "get_application", lambda: SimpleNamespace(event_trigger_service=event_service))
    factory = RequestFactory()
    body = json.dumps(_trigger())
    created = views.event_triggers(factory.post("/api/events/triggers", body, content_type="application/json"))
    assert created.status_code == 201
    listed = views.event_triggers(factory.get("/api/events/triggers"))
    assert json.loads(listed.content)["triggers"][0]["id"] == "arrival-voice"
    changed = views.event_trigger_detail(factory.patch(
        "/api/events/triggers/arrival-voice", json.dumps({"name": "Cheguei atualizado"}), content_type="application/json"
    ), "arrival-voice")
    assert changed.status_code == 200
    disabled = views.event_trigger_activation(factory.post("/api/events/triggers/arrival-voice/disable"), "arrival-voice", "disable")
    assert disabled.status_code == 200 and not json.loads(disabled.content)["trigger"]["enabled"]
    enabled = views.event_trigger_activation(factory.post("/api/events/triggers/arrival-voice/enable"), "arrival-voice", "enable")
    assert enabled.status_code == 200 and json.loads(enabled.content)["trigger"]["enabled"]
    removed = views.event_trigger_detail(factory.delete("/api/events/triggers/arrival-voice"), "arrival-voice")
    assert removed.status_code == 200
    event_service.create(_trigger(id="manual", name="Manual", type="manual", parameters={}))
    activated = views.event_trigger_activation(factory.post("/api/events/triggers/manual/activate"), "manual", "activate")
    assert activated.status_code == 202

    remote = factory.post("/api/events/triggers", body, content_type="application/json", HTTP_HOST="testserver", REMOTE_ADDR="203.0.113.4")
    response = RemoteAccessMiddleware(lambda request: None)(remote)
    assert response.status_code == 401
    cross_origin = factory.post("/api/events/triggers", body, content_type="application/json", HTTP_HOST="127.0.0.1", REMOTE_ADDR="127.0.0.1", HTTP_ORIGIN="https://evil.example")
    response = RemoteAccessMiddleware(lambda request: None)(cross_origin)
    assert response.status_code == 403


def test_example_cheguei_and_bom_dia_records_are_valid(event_service):
    arrival = event_service.create(_trigger())
    event_service.create(_trigger(
        id="arrival-unlock", name="Cheguei ao desbloquear", type="system",
        parameters={"signal": "system.session_unlocked"},
        conditions={"minimum_locked_seconds": 1800, "cooldown_seconds": 7200},
    ))
    event_service.create(_trigger(
        id="good-morning-voice", name="Bom dia por voz", type="voice",
        parameters={"phrases": ["Oros, bom dia"]}, event_id="good_morning",
    ))
    event_service.create(_trigger(
        id="good-morning-manual", name="Bom dia manual", type="manual", parameters={}, event_id="good_morning",
    ))
    event_service.create(_trigger(
        id="good-morning-schedule", name="Bom dia agendado", type="schedule",
        parameters={"schedule": {"time": "07:00", "days": [0, 1, 2, 3, 4], "timezone": "America/Sao_Paulo"}},
        event_id="good_morning",
    ))
    assert arrival.event_id == "arrival"
    assert len(event_service.list()) == 5


def test_normal_runtime_fallback_and_chat_phrase_interception(tmp_path, monkeypatch):
    from backend.app.bootstrap import create_application

    calls = []
    app = create_application(
        db_path=tmp_path / "app.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        auto_start=True,
        recover_on_start=False,
        direct_responder=lambda message, history, tasks: calls.append(message) or "runtime reply",
    )
    try:
        app.event_trigger_service.create(_trigger(type="text"))
        ticked = threading.Event()
        app.background_runtime.register_tick_handler(ticked.set)
        assert ticked.wait(2)
        matched = app.conversational_runtime.handle_message("Oros, cheguei")
        assert matched.intent == "event_trigger"
        assert "execução ainda não foi iniciada" in matched.reply
        emitted = app.context.event_bus.replay(event_type="event.trigger_activated")[-1]
        trigger_trace = app.tracer.get_trace(emitted.payload["activation"]["trace_id"])
        assert trigger_trace["status"] == "completed"
        assert "execution not started" in trigger_trace["output_summary"]
        normal = app.conversational_runtime.handle_message("Pode explicar o git?")
        assert normal.reply == "runtime reply"
        assert calls == ["Pode explicar o git?"]

        from backend.app import bootstrap
        from backend import views

        monkeypatch.setattr(bootstrap, "get_application", lambda: app)
        monkeypatch.setattr(views, "run_orchestrator", lambda *args, **kwargs: pytest.fail("LLM/orchestrator called for a deterministic trigger"))
        chat_result = views._run_chat_turn("Oros, voltei", None, [], False, "", origin="chat")
        assert chat_result["model"] == "deterministic-trigger"
        assert chat_result["event_activation"]["event_id"] == "arrival"

        manual = app.event_trigger_service.create(_trigger(
            id="manual-arrival", name="Cheguei manual", type="manual", parameters={},
            conditions={"require_active_session": False},
        ))
        manual_result = app.event_trigger_service.activate_manual(manual.id)
        assert manual_result["accepted"]
        activations = app.context.event_bus.replay(event_type="event.trigger_activated")
        activations = [event.payload["activation"] for event in activations]
        assert {activation["trigger_id"] for activation in activations} == {"arrival-voice", "manual-arrival"}
        assert all(
            activation["schema_version"] == 1
            and activation["activation_id"]
            and activation["event_id"]
            and activation["source"] in {"text", "manual"}
            and activation["trace_id"]
            and activation["conditions"]["passed"]
            for activation in activations
        )
    finally:
        app.stop()


def test_trigger_registry_survives_application_restart(tmp_path):
    from backend.app.bootstrap import create_application

    args = {
        "db_path": tmp_path / "restart.sqlite3",
        "log_dir": tmp_path / "logs",
        "legacy_json_path": None,
        "auto_start": True,
        "recover_on_start": False,
    }
    first = create_application(**args)
    first.event_trigger_service.create(_trigger())
    first.stop()
    second = create_application(**args)
    try:
        restored = second.event_trigger_service.get("arrival-voice")
        assert restored is not None
        assert restored.parameters["phrases"] == ["Oros, cheguei", "Oros, voltei"]
    finally:
        second.stop()
