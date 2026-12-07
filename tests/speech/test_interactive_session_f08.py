"""Tests for F08 Level 2 benchmark artifact and Level 3 interactive session runner."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from backend.app.bootstrap import create_application
from backend.speech.realtime import InteractiveVoiceRunner

ROOT = Path(__file__).resolve().parent.parent.parent


def test_level2_benchmark_artifact_has_language_and_condition_breakdown() -> None:
    artifact = ROOT / "docs" / "voice" / "benchmarks" / "level2_benchmark_results.json"
    assert artifact.is_file()
    data = json.loads(artifact.read_text(encoding="utf-8"))
    assert data["benchmark_level"] == "level_2_automated"
    assert data["manifest_version"] == "2.0.0"
    assert data["source_type"] == "synthetic_piper_corpus_v2"
    summary = data["summary"]
    assert summary["samples"] == 5
    assert {"pt", "mixed", "en"} <= set(summary["by_language"].keys())
    assert {"clean", "noise_16db"} <= set(summary["by_condition"].keys())


def test_level3_interactive_runner_consent_and_simulated_session(tmp_path: Path) -> None:
    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        auto_start=True,
        recover_on_start=False,
    )
    try:
        # Must reject audio persistence without explicit consent
        with pytest.raises(ValueError):
            InteractiveVoiceRunner(app.voice_runtime, persist_audio=True, consent=False)

        hud_seen: list[str] = []
        runner = InteractiveVoiceRunner(
            app.voice_runtime,
            persist_audio=False,
            on_hud_event=lambda ev: hud_seen.append(ev["event_type"]),
        )
        report = runner.run_simulated_session(
            phrases=["OROS, listar tarefas.", "Obrigado, tudo certo."]
        )
        assert report["mode"] == "simulated_interactive"
        assert report["audio_persisted"] is False
        assert report["events_captured"] > 0
        assert "voice.asr_partial" in hud_seen
        assert "voice.asr_final" in hud_seen
        assert report["status"]["metrics"]["asr_finals"] == 2
    finally:
        app.stop()


def test_interactive_cli_simulate_flag(tmp_path: Path) -> None:
    out_json = tmp_path / "interactive_report.json"
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "voice-interactive-test.py"),
            "--simulate",
            "--json-out",
            str(out_json),
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, proc.stderr
    assert out_json.is_file()
    payload = json.loads(out_json.read_text(encoding="utf-8"))
    assert payload["mode"] == "simulated_interactive"
    assert payload["audio_persisted"] is False
