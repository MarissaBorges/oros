"""Persistent approvals bound to exact action arguments and consumed once."""

from __future__ import annotations

import hashlib
import json
import time
import uuid
from typing import Any

from backend.contracts.policies import PermissionLevel
from backend.infrastructure.persistence.database import SQLiteDatabase


def action_fingerprint(name: str, domain: str, level: PermissionLevel, args: dict[str, Any], task_id: str) -> str:
    payload = json.dumps([name, domain, level.value, args, task_id], sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode()).hexdigest()


class ApprovalManager:
    """Only trusted UI/controller code should call approve; models only propose."""

    def __init__(self, db: SQLiteDatabase, *, ttl_seconds: int = 900) -> None:
        self._db = db
        self._ttl = ttl_seconds

    def request(self, name: str, domain: str, level: PermissionLevel, args: dict[str, Any], task_id: str) -> str:
        fingerprint = action_fingerprint(name, domain, level, args, task_id)
        now = time.time()
        with self._db.transaction() as conn:
            row = conn.execute(
                "SELECT id FROM action_approvals WHERE fingerprint=? AND status='pending' AND expires_at>? ORDER BY requested_at DESC LIMIT 1",
                (fingerprint, now),
            ).fetchone()
            if row:
                return str(row["id"])
            approval_id = uuid.uuid4().hex
            conn.execute(
                "INSERT INTO action_approvals(id,fingerprint,action_name,task_id,domain,level,arguments_json,status,requested_at,expires_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (approval_id, fingerprint, name, task_id, domain, level.value,
                 json.dumps(args, sort_keys=True, ensure_ascii=False), "pending", now, now + self._ttl),
            )
        return approval_id

    def approve(self, approval_id: str, *, approved_by: str) -> bool:
        if not approved_by.strip() or approved_by.casefold() in {"model", "llm", "assistant"}:
            raise ValueError("Approval requires a trusted human actor")
        now = time.time()
        with self._db.transaction() as conn:
            cursor = conn.execute(
                "UPDATE action_approvals SET status='approved',approved_by=?,resolved_at=? WHERE id=? AND status='pending' AND expires_at>?",
                (approved_by, now, approval_id, now),
            )
            return cursor.rowcount == 1

    def reject(self, approval_id: str) -> bool:
        with self._db.transaction() as conn:
            cursor = conn.execute(
                "UPDATE action_approvals SET status='rejected',resolved_at=? WHERE id=? AND status='pending'",
                (time.time(), approval_id),
            )
            return cursor.rowcount == 1

    def revoke(self, approval_id: str) -> bool:
        """Invalidate a pending or unused approved gateway token."""
        with self._db.transaction() as conn:
            cursor = conn.execute(
                "UPDATE action_approvals SET status='rejected',resolved_at=COALESCE(resolved_at, ?) "
                "WHERE id=? AND status IN ('pending','approved')",
                (time.time(), approval_id),
            )
            return cursor.rowcount == 1

    def consume(self, approval_id: str, name: str, domain: str, level: PermissionLevel, args: dict[str, Any], task_id: str) -> bool:
        fingerprint = action_fingerprint(name, domain, level, args, task_id)
        with self._db.transaction() as conn:
            cursor = conn.execute(
                "UPDATE action_approvals SET status='consumed' WHERE id=? AND fingerprint=? AND status='approved' AND expires_at>?",
                (approval_id, fingerprint, time.time()),
            )
            return cursor.rowcount == 1

    def pending(self) -> list[dict[str, Any]]:
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT id,action_name,task_id,domain,level,arguments_json,requested_at,expires_at FROM action_approvals WHERE status='pending' AND expires_at>? ORDER BY requested_at",
                (time.time(),),
            ).fetchall()
            return [{**dict(row), "arguments": json.loads(row["arguments_json"])} for row in rows]

    def reconcile_stale(self) -> dict[str, int]:
        """Idempotently reject TTL-elapsed or orphan/terminal-task gateway tokens preserving audit rows."""
        now = time.time()
        with self._db.transaction() as conn:
            cursor = conn.execute(
                "UPDATE action_approvals SET status='rejected', resolved_at=COALESCE(resolved_at, ?) "
                "WHERE status IN ('pending','approved') AND ("
                "expires_at IS NULL OR expires_at <= ? "
                "OR NOT EXISTS (SELECT 1 FROM tasks t WHERE t.id = action_approvals.task_id) "
                "OR EXISTS (SELECT 1 FROM tasks t WHERE t.id = action_approvals.task_id AND t.state IN ('completed','failed','cancelled'))"
                ")",
                (now, now),
            )
            return {"expired_tokens": cursor.rowcount}
