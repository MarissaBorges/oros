"""SQLite repository for EvolutionProposal contracts."""

from __future__ import annotations

import json
import sqlite3

from backend.contracts.evolution import EvolutionProposal, EvolutionStatus

from ..database import SQLiteDatabase


def _row_to_proposal(row: sqlite3.Row) -> EvolutionProposal:
    return EvolutionProposal.model_validate(
        {
            "id": row["id"],
            "category": row["category"],
            "feedback_summary": row["feedback_summary"],
            "hypothesis": row["hypothesis"],
            "target_components": json.loads(row["target_components_json"]),
            "target_files": json.loads(row["target_files_json"]),
            "requires_approval": bool(row["requires_approval"]),
            "status": row["status"],
            "version_from": row["version_from"],
            "version_to": row["version_to"],
            "justification": row["justification"],
            "evidences": json.loads(row["evidences_json"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
    )


class SQLiteEvolutionProposalRepository:
    def __init__(self, db: SQLiteDatabase) -> None:
        self.db = db

    def save(self, proposal: EvolutionProposal) -> EvolutionProposal:
        validated = EvolutionProposal.model_validate(proposal)
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO evolution_proposals (
                    id, category, feedback_summary, hypothesis, target_components_json,
                    target_files_json, requires_approval, status, version_from, version_to,
                    justification, evidences_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    category = excluded.category,
                    feedback_summary = excluded.feedback_summary,
                    hypothesis = excluded.hypothesis,
                    target_components_json = excluded.target_components_json,
                    target_files_json = excluded.target_files_json,
                    requires_approval = excluded.requires_approval,
                    status = excluded.status,
                    version_from = excluded.version_from,
                    version_to = excluded.version_to,
                    justification = excluded.justification,
                    evidences_json = excluded.evidences_json,
                    updated_at = excluded.updated_at
                """,
                (
                    validated.id,
                    validated.category.value,
                    validated.feedback_summary,
                    validated.hypothesis,
                    json.dumps(validated.target_components, ensure_ascii=False),
                    json.dumps(validated.target_files, ensure_ascii=False),
                    int(validated.requires_approval),
                    validated.status.value,
                    validated.version_from,
                    validated.version_to,
                    validated.justification,
                    json.dumps(
                        [ev.model_dump(mode="json") for ev in validated.evidences],
                        ensure_ascii=False,
                    ),
                    validated.created_at.isoformat(),
                    validated.updated_at.isoformat(),
                ),
            )
        return validated

    def get(self, proposal_id: str) -> EvolutionProposal | None:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM evolution_proposals WHERE id = ?",
                (proposal_id,),
            ).fetchone()
            return _row_to_proposal(row) if row else None

    def list_by_status(self, status: EvolutionStatus) -> list[EvolutionProposal]:
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM evolution_proposals WHERE status = ? ORDER BY created_at ASC",
                (status.value,),
            ).fetchall()
            return [_row_to_proposal(row) for row in rows]

    def list_all(self) -> list[EvolutionProposal]:
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM evolution_proposals ORDER BY created_at ASC"
            ).fetchall()
            return [_row_to_proposal(row) for row in rows]
