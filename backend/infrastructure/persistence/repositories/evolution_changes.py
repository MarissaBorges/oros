"""SQLite storage for immutable evolution candidates."""

from __future__ import annotations

from backend.contracts.evolution import EvolutionChangeSet

from ..database import SQLiteDatabase


class SQLiteEvolutionChangeSetRepository:
    def __init__(self, db: SQLiteDatabase) -> None:
        self.db = db

    def save(self, change: EvolutionChangeSet) -> EvolutionChangeSet:
        validated = EvolutionChangeSet.model_validate(change)
        with self.db.transaction() as conn:
            conn.execute(
                """INSERT INTO evolution_change_sets (
                    proposal_id, target_path, kind, baseline_text, candidate_text,
                    baseline_hash, candidate_hash, version_from, version_to, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (validated.proposal_id, validated.target_path, validated.kind,
                 validated.baseline_text, validated.candidate_text,
                 validated.baseline_hash, validated.candidate_hash,
                 validated.version_from, validated.version_to, validated.created_at.isoformat()),
            )
        return validated

    def get(self, proposal_id: str) -> EvolutionChangeSet | None:
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM evolution_change_sets WHERE proposal_id=?", (proposal_id,)).fetchone()
        return EvolutionChangeSet.model_validate(dict(row)) if row else None
