"""SQLite schema for unified runtime traces and hierarchical spans (OROS-OBS-01)."""

from __future__ import annotations

import sqlite3

from ..database import Migration


def apply(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS traces (
            trace_id TEXT PRIMARY KEY,
            channel TEXT NOT NULL DEFAULT 'unknown',
            origin TEXT NOT NULL DEFAULT '',
            title TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'running',
            verification_status TEXT NOT NULL DEFAULT 'not_applicable',
            conversation_id INTEGER,
            session_id TEXT,
            task_id TEXT,
            approval_id TEXT,
            correlation_id TEXT,
            parent_trace_id TEXT,
            input_summary TEXT,
            output_summary TEXT,
            error TEXT,
            truncated_fields_json TEXT NOT NULL DEFAULT '[]',
            metadata_json TEXT NOT NULL DEFAULT '{}',
            started_at TEXT NOT NULL,
            ended_at TEXT,
            duration_ms REAL
        );

        CREATE INDEX IF NOT EXISTS idx_traces_started_at
            ON traces(started_at DESC);
        CREATE INDEX IF NOT EXISTS idx_traces_status
            ON traces(status);
        CREATE INDEX IF NOT EXISTS idx_traces_task_id
            ON traces(task_id);
        CREATE INDEX IF NOT EXISTS idx_traces_conversation_id
            ON traces(conversation_id);
        CREATE INDEX IF NOT EXISTS idx_traces_session_id
            ON traces(session_id);

        CREATE TABLE IF NOT EXISTS trace_spans (
            span_id TEXT PRIMARY KEY,
            trace_id TEXT NOT NULL REFERENCES traces(trace_id) ON DELETE CASCADE,
            parent_span_id TEXT,
            name TEXT NOT NULL,
            component TEXT NOT NULL,
            status TEXT NOT NULL,
            started_at TEXT NOT NULL,
            ended_at TEXT,
            duration_ms REAL,
            task_id TEXT,
            session_id TEXT,
            conversation_id INTEGER,
            approval_id TEXT,
            tool_call_id TEXT,
            model_request_id TEXT,
            correlation_id TEXT,
            attributes_json TEXT NOT NULL DEFAULT '{}',
            error TEXT
        );

        CREATE INDEX IF NOT EXISTS idx_trace_spans_trace_started
            ON trace_spans(trace_id, started_at ASC);
        CREATE INDEX IF NOT EXISTS idx_trace_spans_component
            ON trace_spans(component);
        CREATE INDEX IF NOT EXISTS idx_trace_spans_task_id
            ON trace_spans(task_id);
        """
    )


MIGRATION_V027 = Migration(
    version=27,
    name="observability_traces",
    apply=apply,
)
