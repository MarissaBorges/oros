"""Focused tests for OROS Events Cinematic Phase G5.1 (Spector Opportunity Intelligence V2 briefing)."""

from __future__ import annotations

import json
import sqlite3
import subprocess
from datetime import datetime, timezone

from backend.app.bootstrap import create_application
from backend.spector.briefing import build_spector_briefing


class _FakeDB:
    def __init__(self, conn: sqlite3.Connection):
        self._conn = conn

    def connect(self):
        class _Ctx:
            def __init__(self, c):
                self._c = c

            def __enter__(self):
                return self._c

            def __exit__(self, *args):
                return False

        return _Ctx(self._conn)


def _setup_spector_db() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE spector_investigation_session (
            session_id TEXT PRIMARY KEY,
            query TEXT,
            city TEXT,
            state TEXT,
            status TEXT,
            provider_status_json TEXT,
            metrics_json TEXT,
            created_at TEXT,
            updated_at TEXT
        );
        CREATE TABLE spector_opportunity_dossier (
            id TEXT PRIMARY KEY,
            company_id TEXT,
            session_id TEXT,
            opportunity_score REAL,
            commercial_strategy_json TEXT,
            updated_at TEXT
        );
        CREATE TABLE spector_outreach_draft (
            id TEXT PRIMARY KEY,
            company_id TEXT,
            approval_status TEXT,
            sent_at TEXT,
            personalization_context_json TEXT
        );
        CREATE TABLE spector_send_approval (
            id TEXT PRIMARY KEY,
            draft_id TEXT,
            status TEXT
        );
        """
    )
    return conn


def test_g5_1_briefing_empty_and_unavailable():
    empty_conn = sqlite3.connect(":memory:")
    empty_conn.row_factory = sqlite3.Row
    res_unavail = build_spector_briefing(_FakeDB(empty_conn))
    assert res_unavail["availability"] == "unavailable"
    assert res_unavail["demo"] is False
    assert res_unavail["read_only"] is True
    assert res_unavail["collected"] is None
    assert res_unavail["pendingHighScore"] is None

    conn = _setup_spector_db()
    res_empty = build_spector_briefing(_FakeDB(conn), operator_name="Ada")
    assert res_empty["availability"] == "empty"
    assert res_empty["pendingHighScore"] == 0
    assert "Ada" in res_empty["narration"][0]["text"]


def test_g5_1_briefing_latest_attempt_failed_preserves_valid_and_overlapping_categories():
    conn = _setup_spector_db()
    # Older completed session
    conn.execute(
        "INSERT INTO spector_investigation_session VALUES (?,?,?,?,?,?,?,?,?)",
        (
            "sess_ok",
            "clinicas",
            "Catalão",
            "GO",
            "completed",
            "{}",
            json.dumps({"discovered_count": 12}),
            "2026-12-22T12:00:00+00:00",
            "2026-12-22T12:30:00+00:00",
        ),
    )
    # Newer failed attempt must NOT wipe out valid results
    conn.execute(
        "INSERT INTO spector_investigation_session VALUES (?,?,?,?,?,?,?,?,?)",
        (
            "sess_fail",
            "clinicas",
            "Goiânia",
            "GO",
            "failed",
            "{}",
            json.dumps({"discovered_count": 0}),
            "2026-12-22T14:00:00+00:00",
            "2026-12-22T14:05:00+00:00",
        ),
    )
    # Company c1 has 2 overlapping opportunities (web_development + automation)
    conn.execute(
        "INSERT INTO spector_opportunity_dossier VALUES (?,?,?,?,?,?)",
        (
            "dos1",
            "c1",
            "sess_ok",
            72.0,
            json.dumps(
                {
                    "qualified_opportunities": [
                        {"service_id": "web_development"},
                        {"service_id": "process_automation"},
                    ]
                }
            ),
            "2026-12-22T12:30:00+00:00",
        ),
    )
    # Duplicate row for same company+category must deduplicate
    conn.execute(
        "INSERT INTO spector_opportunity_dossier VALUES (?,?,?,?,?,?)",
        (
            "dos2",
            "c1",
            "sess_ok",
            72.0,
            json.dumps({"qualified_opportunities": [{"service_id": "web_development"}]}),
            "2026-12-22T12:31:00+00:00",
        ),
    )
    # Company c2 has low score (below threshold 50)
    conn.execute(
        "INSERT INTO spector_opportunity_dossier VALUES (?,?,?,?,?,?)",
        (
            "dos3",
            "c2",
            "sess_ok",
            35.0,
            json.dumps({"qualified_opportunities": [{"service_id": "web_development"}]}),
            "2026-12-22T12:32:00+00:00",
        ),
    )
    # Drafts: d1 eligible high-score, d2 low-score, d3 sent, d4 revoked in approvals, d5 rejected
    conn.executemany(
        "INSERT INTO spector_outreach_draft VALUES (?,?,?,?,?)",
        [
            ("d1", "c1", "pending", None, "{}"),
            ("d2", "c2", "pending", None, "{}"),
            ("d3", "c1", "approved", "2026-12-22T13:00:00+00:00", "{}"),
            ("d4", "c1", "pending", None, "{}"),
            ("d5", "c1", "rejected", None, "{}"),
        ],
    )
    conn.execute("INSERT INTO spector_send_approval VALUES (?,?,?)", ("a1", "d4", "revoked"))

    res = build_spector_briefing(
        _FakeDB(conn),
        operator_name="Ada",
        min_opportunity_score=50.0,
        now=datetime(2026, 12, 22, 15, 0, tzinfo=timezone.utc),
    )
    assert res["availability"] == "available"
    assert res["latest_completed"]["session_id"] == "sess_ok"
    assert res["latest_attempt"]["session_id"] == "sess_fail"
    assert res["collected"] == 12
    assert res["region"] == "Catalão — GO"
    assert res["geography"]["has_geometry"] is False
    assert res["pendingHighScore"] == 1
    assert res["pending_total"] == 2
    assert res["score_threshold"] == 50.0
    assert res["categories_meta"]["overlapping"] is True
    cat_map = {c["name"]: c["count"] for c in res["categories"]}
    assert cat_map["Desenvolvimento web"] == 2
    assert cat_map["Automação de processos"] == 1
    assert "falhou" in res["narration"][1]["text"]


def test_g5_1_single_module_runs_read_only_without_external_calls_or_blackout(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.user_prefs.USER_PREFS_FILE", tmp_path / "user.json")
    app = create_application(
        db_path=tmp_path / "g5_1.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        auto_start=True,
        recover_on_start=False,
    )
    try:
        opened = []
        app.event_runner.presentation_window.open = lambda *a, **kw: opened.append(True)
        payload = app.event_runner.run_single_module("spector_prospecting")
        assert payload.event_id == "module:spector_prospecting"
        assert len(payload.scenes) == 1
        assert payload.scenes[0].data["read_only"] is True
        assert payload.scenes[0].data["demo"] is False
        assert opened == []
    finally:
        app.stop()


def test_g5_1_prototype_remains_unmodified():
    from pathlib import Path
    if not Path("OROS_DESIGN_SPEC").is_dir():
        return
    proc = subprocess.run(
        ["git", "diff", "--name-only", "--", "OROS_DESIGN_SPEC/"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert proc.stdout.strip() == ""
