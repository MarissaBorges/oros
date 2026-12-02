"""SQLite repository for operational Evidence contracts."""

from __future__ import annotations

import json
import sqlite3

from backend.contracts.evidence import Evidence

from ..database import SQLiteDatabase


def row_to_evidence(row: sqlite3.Row) -> Evidence:
    return Evidence.model_validate(
        {
            "id": row["id"],
            "task_id": row["task_id"],
            "action_ref": row["action_ref"],
            "evidence_type": row["evidence_type"],
            "source": row["source"],
            "observed_result": row["observed_result"],
            "timestamp": row["timestamp"],
            "artifact_ref": row["artifact_ref"],
            "reliability": row["reliability"],
            "verified_by_system": bool(row["verified_by_system"]),
            "metadata": json.loads(row["metadata_json"]),
        }
    )


def insert_evidence_row(conn: sqlite3.Connection, evidence: Evidence) -> None:
    conn.execute(
        """
        INSERT OR REPLACE INTO evidences (
            id, task_id, action_ref, evidence_type, source, observed_result,
            timestamp, artifact_ref, reliability, verified_by_system, metadata_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            evidence.id,
            evidence.task_id,
            evidence.action_ref,
            evidence.evidence_type.value,
            evidence.source,
            evidence.observed_result,
            evidence.timestamp.isoformat(),
            evidence.artifact_ref,
            evidence.reliability,
            int(evidence.verified_by_system),
            json.dumps(evidence.metadata, ensure_ascii=False),
        ),
    )


class SQLiteEvidenceRepository:
    def __init__(self, db: SQLiteDatabase) -> None:
        self.db = db

    def add(self, evidence: Evidence) -> Evidence:
        validated = Evidence.model_validate(evidence)
        with self.db.transaction() as conn:
            insert_evidence_row(conn, validated)
        return validated

    def get(self, evidence_id: str) -> Evidence | None:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM evidences WHERE id = ?",
                (evidence_id,),
            ).fetchone()
            return row_to_evidence(row) if row else None

    def list_by_task(self, task_id: str) -> list[Evidence]:
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM evidences WHERE task_id = ? ORDER BY timestamp ASC, rowid ASC",
                (task_id,),
            ).fetchall()
            return [row_to_evidence(row) for row in rows]

    def list_by_action(self, action_ref: str) -> list[Evidence]:
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM evidences WHERE action_ref = ? ORDER BY timestamp ASC, rowid ASC",
                (action_ref,),
            ).fetchall()
            return [row_to_evidence(row) for row in rows]
