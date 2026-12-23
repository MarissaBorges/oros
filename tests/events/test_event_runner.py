from __future__ import annotations

import multiprocessing
import json
import os
import threading
import time

from backend.app.bootstrap import create_application
from backend.contracts.event_execution import EventDefinition, EventModule, ModuleResult
from backend.contracts.event_triggers import ConditionResult, EventActivation, EventTrigger
from backend.contracts.events import Event
from backend.infrastructure.persistence.database import SQLiteDatabase
from backend.infrastructure.persistence.migrations.v029_event_execution import MIGRATION_V029
from backend.infrastructure.persistence.repositories.event_execution import SQLiteEventExecutionRepository


def _claim_in_process(db_path, event, queue):
    repo = SQLiteEventExecutionRepository(SQLiteDatabase(db_path))
    queue.put(repo.claim_execution("act-concurrent", event, "trace-concurrent")[1])


def _wait_execution(runner, activation_id, timeout=10):
    until = time.monotonic() + timeout
    execution_id = None
    while time.monotonic() < until:
        execution_id = runner.find_execution(activation_id)
        if execution_id:
            payload = runner.get_execution(execution_id)
            if payload and payload.status in {"completed", "partial", "failed", "cancelled"}:
                return payload
        time.sleep(0.02)
    raise AssertionError(f"Execution for {activation_id} did not finish; id={execution_id}")


def test_real_manual_and_text_activations_produce_ordered_eventbus_payloads(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.user_prefs.USER_PREFS_FILE", tmp_path / "user.json")
    app = create_application(
        db_path=tmp_path / "runner.sqlite3", log_dir=tmp_path / "logs", legacy_json_path=None,
        auto_start=True, recover_on_start=False,
    )
    try:
        app.event_trigger_service.create(EventTrigger(
            id="cheguei-manual", name="Cheguei manual", type="manual", parameters={}, event_id="cheguei",
            conditions={"require_active_session": False},
        ))
        app.event_trigger_service.create(EventTrigger(
            id="bom-dia-text", name="Bom dia texto", type="text", parameters={"phrases": ["Oros, bom dia"]}, event_id="bom_dia",
        ))
        monkeypatch.setattr("backend.orchestrator.run_orchestrator", lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("EventRunner must not use the general orchestrator")))
        manual = app.event_trigger_service.activate_manual("cheguei-manual")
        textual = app.event_trigger_service.activate_phrase("Oros, bom dia", source="text")
        assert manual["accepted"] and textual["accepted"]
        manual_payload = _wait_execution(app.event_runner, manual["activation"]["activation_id"])
        text_payload = _wait_execution(app.event_runner, textual["activation"]["activation_id"])

        assert manual_payload.event_id == "cheguei"
        assert [scene.module_id for scene in manual_payload.scenes] == ["welcome", "news", "technology", "email", "weekly_focus", "daily_tasks", "progress", "motivation"]
        assert manual_payload.status == "partial"
        assert {m.module_id: m.status for m in manual_payload.modules}["email"] == "unavailable"
        assert {m.module_id: m.status for m in manual_payload.modules}["news"] in {"completed", "unavailable", "failed"}
        assert {m.module_id: m.external_calls for m in manual_payload.modules}["news"]
        assert manual_payload.modules[0].narration

        assert text_payload.event_id == "bom_dia"
        assert [scene.module_id for scene in text_payload.scenes] == ["welcome", "motivation", "technology"]
        assert {m.module_id: m.status for m in text_payload.modules}["technology"] in {"completed", "unavailable", "failed"}
        assert {m.module_id: m.external_calls for m in text_payload.modules}["technology"]
        activated = app.context.event_bus.replay(event_type="event.trigger_activated")
        assert {event.payload["activation"]["activation_id"] for event in activated} >= {
            manual["activation"]["activation_id"], textual["activation"]["activation_id"],
        }
        progressive = [event for event in app.context.event_bus.replay(event_type="event.execution.updated") if event.payload.get("execution_id") in {manual_payload.execution_id, text_payload.execution_id}]
        assert len(progressive) >= 2
        assert all(event.payload["trace_id"] for event in progressive)
    finally:
        app.stop()


def test_six_event_activation_paths_persist_and_replay(tmp_path, monkeypatch):
    """Isolated SQLite, real runner and EventBus; RSS may be live or explicitly unavailable."""
    monkeypatch.setattr("backend.user_prefs.USER_PREFS_FILE", tmp_path / "user.json")
    app = create_application(
        db_path=tmp_path / "six-paths.sqlite3", log_dir=tmp_path / "logs", legacy_json_path=None,
        auto_start=True, recover_on_start=False,
    )
    observed = []
    try:
        for event_id, phrase in (("cheguei", "Oros, cheguei"), ("bom_dia", "Oros, bom dia")):
            app.event_trigger_service.create(EventTrigger(
                id=f"{event_id}-manual-six", name=f"{event_id} manual", type="manual",
                event_id=event_id, conditions={"require_active_session": False, "deduplication_seconds": 0},
            ))
            app.event_trigger_service.create(EventTrigger(
                id=f"{event_id}-text-six", name=f"{event_id} text", type="text",
                parameters={"phrases": [phrase]}, event_id=event_id,
                conditions={"deduplication_seconds": 0},
            ))
            for path in ("manual", "text", "eventbus"):
                if path == "manual":
                    activation = app.event_trigger_service.activate_manual(f"{event_id}-manual-six")["activation"]
                elif path == "text":
                    activation = app.event_trigger_service.activate_phrase(phrase, source="text")["activation"]
                else:
                    activation = EventActivation(
                        activation_id=f"act-six-{event_id}", event_id=event_id,
                        trigger_id="six-path-bus", source="internal", trace_id=f"trace-six-{event_id}",
                        conditions=ConditionResult(passed=True, checks={"enabled": True}),
                    ).model_dump(mode="json")
                    app.context.event_bus.publish(Event(
                        event_type="event.trigger_activated", source="test.six_paths",
                        payload={"activation": activation}, idempotency_key=activation["activation_id"],
                    ))
                assert activation["activation_id"] and activation["trace_id"]
                payload = _wait_execution(app.event_runner, activation["activation_id"], timeout=20)
                assert payload.schema_version == 1
                assert payload.activation_id == activation["activation_id"]
                assert payload.trace_id == activation["trace_id"]
                assert [scene.module_id for scene in payload.scenes] == [module.id for module in app.event_runner.get_event(event_id).modules]
                assert payload.execution_id == app.event_runner.find_execution(payload.activation_id)
                assert sum(module.tokens_used for module in payload.modules) == 0
                if event_id == "cheguei":
                    assert payload.status == "partial"
                    availability = {module.module_id: module.availability for module in payload.modules}
                    assert availability["email"] == "not_configured"
                    assert {availability[key] for key in ("weekly_focus", "daily_tasks", "progress")} == {"empty"}
                updates = [item for item in app.context.event_bus.replay(event_type="event.execution.updated") if item.payload.get("execution_id") == payload.execution_id]
                assert len(updates) >= len(payload.scenes) + 1
                assert len({item.payload["updated_at"] for item in updates}) == len(updates)
                assert all(item.payload["trace_id"] == payload.trace_id for item in updates)
                result_availability = {result.module_id: result.availability for result in payload.modules}
                assert all(scene.availability == result_availability[scene.module_id] for scene in payload.scenes)
                assert all(scene.data_schema_version == 1 for scene in payload.scenes)
                app.event_runner._on_activation(Event(
                    event_type="event.trigger_activated", source="test.duplicate", payload={"activation": activation},
                ))
                assert app.event_runner.find_execution(payload.activation_id) == payload.execution_id
                observed.append((event_id, path, payload.execution_id, payload.status, len(updates)))
        with app.db.connect() as conn:
            assert conn.execute("SELECT COUNT(*) FROM event_executions").fetchone()[0] == 6
        assert {item[:2] for item in observed} == {(event, path) for event in ("cheguei", "bom_dia") for path in ("manual", "text", "eventbus")}
        print("SIX_PATHS", json.dumps(observed))
    finally:
        app.stop()


def test_activation_execution_claim_is_atomic_across_processes(tmp_path):
    db = SQLiteDatabase(tmp_path / "claims.sqlite3")
    with db.transaction() as conn:
        MIGRATION_V029.apply(conn)
    event = EventDefinition(id="test_event", name="Test", modules=[EventModule(id="welcome")])
    ctx = multiprocessing.get_context("fork")
    queue = ctx.Queue()
    processes = [ctx.Process(target=_claim_in_process, args=(str(db.db_path), event, queue)) for _ in range(2)]
    for process in processes:
        process.start()
    outcomes = [queue.get(timeout=5) for _ in processes]
    for process in processes:
        process.join(timeout=5)
        assert process.exitcode == 0
    assert sorted(outcomes) == [False, True]
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM event_executions WHERE activation_id='act-concurrent'").fetchone()[0] == 1


def test_interrupted_module_is_marked_indeterminate_and_not_retried(tmp_path):
    db = SQLiteDatabase(tmp_path / "recovery.sqlite3")
    with db.transaction() as conn:
        MIGRATION_V029.apply(conn)
    repository = SQLiteEventExecutionRepository(db)
    definition = EventDefinition(id="recover", name="Recover", modules=[EventModule(id="welcome")])
    execution_id, created = repository.claim_execution("act-recover", definition, "trace-recover")
    assert created
    repository.update_execution(execution_id, status="running")
    repository.module_state(execution_id, 0, "running")
    with db.transaction() as conn:
        conn.execute("UPDATE event_executions SET owner_pid=2147483647 WHERE execution_id=?", (execution_id,))
    resumed, should_resume = repository.claim_recovery("act-recover")
    assert resumed == execution_id and should_resume
    record = repository.get_execution(execution_id)
    assert record["modules"][0]["status"] == "indeterminate"
    assert record["status"] == "pending"


def test_eventbus_replay_recovers_activation_after_claim_before_execution_start(tmp_path):
    app = create_application(
        db_path=tmp_path / "activation-recovery.sqlite3", log_dir=tmp_path / "logs", legacy_json_path=None,
        auto_start=False, recover_on_start=False,
    )
    activation_id = "act-recover-before-run"
    try:
        app.migration_runner.apply_pending()
        app.event_runner._seed_defaults()
        definition = app.event_runner.get_event("bom_dia")
        execution_id, created = app.event_runner.repository.claim_execution(activation_id, definition, "trace-recover")
        assert created
        with app.db.transaction() as conn:
            conn.execute("UPDATE event_executions SET owner_pid=2147483647 WHERE execution_id=?", (execution_id,))
        activation = EventActivation(
            activation_id=activation_id, event_id="bom_dia", trigger_id="bom-dia-text", source="text",
            context={"phrase": "oros bom dia"}, conditions=ConditionResult(passed=True, checks={"enabled": True}), trace_id="trace-recover",
        )
        app.context.event_bus.publish(Event(
            event_type="event.trigger_activated", source="test.recovery",
            payload={"activation": activation.model_dump(mode="json")},
            idempotency_key=activation_id,
        ))
        app.start()
        payload = _wait_execution(app.event_runner, activation_id)
        assert payload.execution_id == execution_id
        assert payload.event_id == "bom_dia"
        assert payload.status in {"completed", "partial"}
        assert app.event_runner.find_execution(activation_id) == execution_id
    finally:
        app.stop()


def test_module_configuration_versioning_and_bounded_parallelism(tmp_path, monkeypatch):
    app = create_application(
        db_path=tmp_path / "parallel.sqlite3", log_dir=tmp_path / "logs", legacy_json_path=None,
        auto_start=True, recover_on_start=False,
    )
    state_lock = threading.Lock()
    current = 0
    maximum = 0

    def collect(module, activation, execution_id):
        nonlocal current, maximum
        with state_lock:
            current += 1
            maximum = max(maximum, current)
        time.sleep(0.15)
        with state_lock:
            current -= 1
        return ModuleResult(module_id=module.id, status="completed", data={"ok": True})

    try:
        definition = app.event_runner.save_event({
            "id": "parallel_test", "name": "Parallel test", "modules": [{"id": "welcome"}, {"id": "motivation"}],
            "max_concurrency": 2,
        })
        changed = app.event_runner.update_event(definition.id, {"modules": [{"id": "welcome", "config": {}}], "max_concurrency": 1})
        assert changed.version == definition.version + 1
        assert [module.id for module in app.event_runner.get_event(definition.id).modules] == ["welcome"]
        definition = app.event_runner.update_event(definition.id, {"modules": [{"id": "welcome"}, {"id": "motivation"}], "max_concurrency": 2})
        app.event_trigger_service.create(EventTrigger(
            id="parallel-manual", name="Parallel manual", type="manual", parameters={}, event_id=definition.id,
            conditions={"require_active_session": False},
        ))
        monkeypatch.setattr(app.event_runner, "_execute_module", collect)
        outcome = app.event_trigger_service.activate_manual("parallel-manual")
        payload = _wait_execution(app.event_runner, outcome["activation"]["activation_id"])
        assert payload.status == "completed"
        assert maximum == 2
    finally:
        app.stop()


def test_cancellation_stops_background_event_task(tmp_path, monkeypatch):
    app = create_application(
        db_path=tmp_path / "cancel.sqlite3", log_dir=tmp_path / "logs", legacy_json_path=None,
        auto_start=True, recover_on_start=False,
    )
    started = threading.Event()

    def slow(module, activation, execution_id):
        started.set()
        time.sleep(0.25)
        return ModuleResult(module_id=module.id, status="completed")

    try:
        event = app.event_runner.save_event({"id": "cancel_test", "name": "Cancel test", "modules": [{"id": "welcome"}]})
        app.event_trigger_service.create(EventTrigger(
            id="cancel-manual", name="Cancel manual", type="manual", parameters={}, event_id=event.id,
            conditions={"require_active_session": False},
        ))
        monkeypatch.setattr(app.event_runner, "_execute_module", slow)
        outcome = app.event_trigger_service.activate_manual("cancel-manual")
        execution_id = app.event_runner.find_execution(outcome["activation"]["activation_id"])
        assert execution_id and started.wait(5)
        assert app.event_runner.cancel_execution(execution_id)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            payload = app.event_runner.get_execution(execution_id)
            if payload and payload.status == "cancelled":
                break
            time.sleep(0.02)
        assert payload.status == "cancelled"
        assert app.background_runtime.wait_for_task(execution_id, timeout=3).state.value == "cancelled"
    finally:
        app.stop()


def test_event_definition_api_reuses_remote_access_boundary(tmp_path, monkeypatch):
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")
    import django
    django.setup()
    from django.test import RequestFactory

    from backend import views
    from backend.app import bootstrap
    from backend.remote_access import RemoteAccessMiddleware

    app = create_application(
        db_path=tmp_path / "api.sqlite3", log_dir=tmp_path / "logs", legacy_json_path=None,
        auto_start=True, recover_on_start=False,
    )
    monkeypatch.setattr(bootstrap, "get_application", lambda: app)
    api = RemoteAccessMiddleware(views.event_definitions)
    factory = RequestFactory()
    body = json.dumps({"id": "api_event", "name": "API event", "modules": [{"id": "welcome"}]})
    try:
        remote = api(factory.post("/api/events/definitions", body, content_type="application/json", HTTP_HOST="testserver", REMOTE_ADDR="203.0.113.8"))
        assert remote.status_code == 401
        hostile = api(factory.post("/api/events/definitions", body, content_type="application/json", HTTP_HOST="127.0.0.1", REMOTE_ADDR="127.0.0.1", HTTP_ORIGIN="https://evil.example"))
        assert hostile.status_code == 403
        local = api(factory.post("/api/events/definitions", body, content_type="application/json", HTTP_HOST="127.0.0.1", REMOTE_ADDR="127.0.0.1"))
        assert local.status_code == 201
        listed = api(factory.get("/api/events/definitions", HTTP_HOST="127.0.0.1", REMOTE_ADDR="127.0.0.1"))
        assert listed.status_code == 200
        assert "api_event" in {item["id"] for item in json.loads(listed.content)["events"]}
        app.event_trigger_service.create(EventTrigger(
            id="api-event-manual", name="API event manual", type="manual", parameters={}, event_id="api_event",
            conditions={"require_active_session": False},
        ))
        run_api = RemoteAccessMiddleware(lambda request: views.event_execute(request, "api_event"))
        executed = run_api(factory.post("/api/events/definitions/api_event/run", "{}", content_type="application/json", HTTP_HOST="127.0.0.1", REMOTE_ADDR="127.0.0.1"))
        assert executed.status_code == 202
        activation_id = json.loads(executed.content)["activation"]["activation_id"]
        payload = _wait_execution(app.event_runner, activation_id)
        detail_api = RemoteAccessMiddleware(lambda request: views.event_execution_detail(request, payload.execution_id))
        detail = detail_api(factory.get(f"/api/events/executions/{payload.execution_id}", HTTP_HOST="127.0.0.1", REMOTE_ADDR="127.0.0.1"))
        assert detail.status_code == 200
        by_activation = RemoteAccessMiddleware(views.event_execution_by_activation)
        queried = by_activation(factory.get(f"/api/events/executions?activation_id={activation_id}", HTTP_HOST="127.0.0.1", REMOTE_ADDR="127.0.0.1"))
        assert queried.status_code == 200
        assert json.loads(queried.content)["presentation"]["execution_id"] == payload.execution_id
    finally:
        app.stop()
