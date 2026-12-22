from datetime import datetime, timezone

from backend.contracts.event_execution import ModuleResult, PresentationPayload, PresentationScene
from backend.events.event_runner import EventRunner


def test_payload_v1_accepts_legacy_scene_and_serializes_additive_metadata():
    now = datetime.now(timezone.utc)
    legacy_scene = PresentationScene(id="welcome", type="welcome", module_id="welcome", status="completed")
    payload = PresentationPayload(
        event_id="bom_dia", execution_id="exe-1", activation_id="act-1", trace_id="trace-1",
        status="completed", scenes=[legacy_scene], modules=[], errors=[], created_at=now, updated_at=now,
    )

    serialized = payload.model_dump(mode="json")
    restored = PresentationPayload.model_validate(serialized)

    assert restored.schema_version == 1
    assert restored.scenes[0].availability is None
    assert restored.scenes[0].data_completeness == "complete"
    assert restored.scenes[0].data_schema_version == 1


def test_runner_copies_provider_state_and_data_version_to_scene_snapshot():
    now = datetime.now(timezone.utc)
    results = [
        ModuleResult(
            module_id="weather", status="completed", availability="stale", data_completeness="partial",
            data={"provider": "open_meteo", "cached": True}, started_at=now, finished_at=now,
        ),
        ModuleResult(module_id="email", status="unavailable", availability="rate_limited", started_at=now, finished_at=now),
    ]
    record = {
        "event": {}, "event_id": "cheguei", "execution_id": "exe-2", "activation_id": "act-2",
        "trace_id": "trace-2", "status": "partial", "created_at": now.isoformat(), "updated_at": now.isoformat(),
        "modules": [{"ordinal": index, "module_id": result.module_id, "status": result.status, "result": result.model_dump(mode="json")} for index, result in enumerate(results)],
    }

    payload = EventRunner.__new__(EventRunner)._payload(record)

    assert payload.schema_version == 1
    assert [(scene.module_id, scene.availability, scene.data_completeness, scene.data_schema_version) for scene in payload.scenes] == [
        ("weather", "stale", "partial", 1), ("email", "rate_limited", "complete", 1),
    ]
