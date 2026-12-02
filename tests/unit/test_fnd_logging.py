"""Unit tests for StructuredLogger (FND-06)."""

from __future__ import annotations

from pathlib import Path

from backend.observability.logging import StructuredLogger


def test_structured_logger_writes_jsonl_redacts_secrets_and_reads_recent(
    tmp_path: Path,
) -> None:
    logger = StructuredLogger(tmp_path, component="core", level="INFO")
    assert logger.debug("debug.skip", "should be filtered") is None

    child = logger.with_context(correlation_id="corr_99", task_id="tsk_99", session_id="ses_99")
    child.info(
        "auth.checked",
        "Sensitive payload logged safely",
        data={
            "api_key": "sk-secret-value-1234567890",
            "nested": {
                "password": "my-password",
                "access_token": "tok_abc",
                "safe": "visible",
            },
            "items": [{"secret_note": "hidden", "ok": 42}],
        },
    )
    child.error("task.failed", "Simulated error", data={"code": "E_TIMEOUT"})

    recent = logger.read_recent(limit=10)
    assert len(recent) == 2
    first, second = recent[0], recent[1]
    assert first["correlation_id"] == "corr_99"
    assert first["task_id"] == "tsk_99"
    assert first["session_id"] == "ses_99"
    assert first["data"]["api_key"] == "[REDACTED]"
    assert first["data"]["nested"]["password"] == "[REDACTED]"
    assert first["data"]["nested"]["access_token"] == "[REDACTED]"
    assert first["data"]["nested"]["safe"] == "visible"
    assert first["data"]["items"][0]["secret_note"] == "[REDACTED]"
    assert first["data"]["items"][0]["ok"] == 42
    assert second["level"] == "ERROR"
    assert second["event"] == "task.failed"
