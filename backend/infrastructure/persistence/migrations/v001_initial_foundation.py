"""Initial Etapa 1 Phase 1.1 SQLite schema covering all Section 3.3 entities."""

from __future__ import annotations

import sqlite3

from ..database import Migration


def apply(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS sessions (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            metadata_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS conversation_messages (
            id TEXT PRIMARY KEY,
            session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            metadata_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS tasks (
            id TEXT PRIMARY KEY,
            description TEXT NOT NULL,
            origin TEXT NOT NULL,
            priority INTEGER NOT NULL,
            dependencies_json TEXT NOT NULL DEFAULT '[]',
            required_resources_json TEXT NOT NULL DEFAULT '{}',
            required_permissions_json TEXT NOT NULL DEFAULT '["P0"]',
            deadline TEXT,
            state TEXT NOT NULL,
            result_json TEXT,
            parent_task_id TEXT,
            session_id TEXT,
            correlation_id TEXT,
            metadata_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS task_state_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
            from_state TEXT,
            to_state TEXT NOT NULL,
            reason TEXT NOT NULL DEFAULT '',
            changed_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS evidences (
            id TEXT PRIMARY KEY,
            task_id TEXT,
            action_ref TEXT,
            evidence_type TEXT NOT NULL,
            source TEXT NOT NULL,
            observed_result TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            artifact_ref TEXT,
            reliability REAL NOT NULL,
            verified_by_system INTEGER NOT NULL DEFAULT 1,
            metadata_json TEXT NOT NULL DEFAULT '{}'
        );

        CREATE TABLE IF NOT EXISTS events (
            id TEXT PRIMARY KEY,
            event_type TEXT NOT NULL,
            source TEXT NOT NULL,
            payload_json TEXT NOT NULL DEFAULT '{}',
            task_id TEXT,
            session_id TEXT,
            correlation_id TEXT NOT NULL,
            idempotency_key TEXT UNIQUE,
            persistent INTEGER NOT NULL DEFAULT 1,
            timestamp TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS config_overrides (
            key TEXT PRIMARY KEY,
            value_json TEXT NOT NULL,
            updated_by TEXT NOT NULL DEFAULT 'system',
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS prompt_versions (
            id TEXT PRIMARY KEY,
            prompt_name TEXT NOT NULL,
            version TEXT NOT NULL,
            content TEXT NOT NULL,
            origin TEXT NOT NULL,
            justification TEXT NOT NULL DEFAULT '',
            tests_run_json TEXT NOT NULL DEFAULT '[]',
            evaluation_result_json TEXT NOT NULL DEFAULT '{}',
            active INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            UNIQUE(prompt_name, version)
        );

        CREATE TABLE IF NOT EXISTS focus_objectives (
            id TEXT PRIMARY KEY,
            description TEXT NOT NULL,
            deadline TEXT,
            priority INTEGER NOT NULL,
            status TEXT NOT NULL,
            steps_json TEXT NOT NULL DEFAULT '[]',
            next_action TEXT NOT NULL DEFAULT '',
            progress REAL NOT NULL DEFAULT 0.0,
            blockers_json TEXT NOT NULL DEFAULT '[]',
            history_json TEXT NOT NULL DEFAULT '[]',
            change_justifications_json TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS evolution_proposals (
            id TEXT PRIMARY KEY,
            category TEXT NOT NULL,
            feedback_summary TEXT NOT NULL,
            hypothesis TEXT NOT NULL,
            target_components_json TEXT NOT NULL DEFAULT '[]',
            target_files_json TEXT NOT NULL DEFAULT '[]',
            requires_approval INTEGER NOT NULL DEFAULT 1,
            status TEXT NOT NULL,
            version_from TEXT,
            version_to TEXT,
            justification TEXT NOT NULL,
            evidences_json TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS execution_logs (
            id TEXT PRIMARY KEY,
            task_id TEXT,
            correlation_id TEXT,
            component TEXT NOT NULL,
            action TEXT NOT NULL,
            status TEXT NOT NULL,
            details_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_messages_session ON conversation_messages(session_id, created_at);
        CREATE INDEX IF NOT EXISTS idx_tasks_state ON tasks(state, priority);
        CREATE INDEX IF NOT EXISTS idx_task_history_task ON task_state_history(task_id, id);
        CREATE INDEX IF NOT EXISTS idx_evidences_task ON evidences(task_id, timestamp);
        CREATE INDEX IF NOT EXISTS idx_evidences_action ON evidences(action_ref, timestamp);
        CREATE INDEX IF NOT EXISTS idx_events_type ON events(event_type, timestamp);
        CREATE INDEX IF NOT EXISTS idx_events_task ON events(task_id, timestamp);
        CREATE INDEX IF NOT EXISTS idx_events_corr ON events(correlation_id, timestamp);
        CREATE INDEX IF NOT EXISTS idx_exec_logs_task ON execution_logs(task_id, created_at);
        CREATE INDEX IF NOT EXISTS idx_exec_logs_corr ON execution_logs(correlation_id, created_at);
        """
    )


MIGRATION_V001 = Migration(version=1, name="initial_foundation", apply=apply)
