"""Risk classification and approval queue for OROS actions."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import hashlib
import json
import re
import sqlite3
import threading
import time
import uuid
from typing import Any

from backend.contracts.policies import PermissionLevel
from backend.security.command_policy import (
    CommandPolicyOutcome,
    bare_executable,
    check_immutable_command_safety,
    evaluate_shell_policy,
    split_command_tokens,
)


ROOT = Path(__file__).resolve().parent.parent
AUDIT_DB = ROOT / "data" / "guardian.sqlite3"

# AUD-SEC-01 V-05: approvals expire. Legacy rows without expires_at were
# grandfathered as already-expired: they can never be consumed again, but
# their audit history stays readable.
APPROVAL_TTL_SECONDS = 15 * 60

_ADDED_COLUMNS = {
    "expires_at": "ALTER TABLE guardian_audit ADD COLUMN expires_at REAL",
    "approved_by": "ALTER TABLE guardian_audit ADD COLUMN approved_by TEXT",
    "revoked_by": "ALTER TABLE guardian_audit ADD COLUMN revoked_by TEXT",
    "task_id": "ALTER TABLE guardian_audit ADD COLUMN task_id TEXT",
    "tool_name": "ALTER TABLE guardian_audit ADD COLUMN tool_name TEXT",
    "args_sha256": "ALTER TABLE guardian_audit ADD COLUMN args_sha256 TEXT",
    "origin": "ALTER TABLE guardian_audit ADD COLUMN origin TEXT",
    "conversation_id": "ALTER TABLE guardian_audit ADD COLUMN conversation_id INTEGER",
    "handler_args_json": "ALTER TABLE guardian_audit ADD COLUMN handler_args_json TEXT",
}


def canonical_args_digest(
    tool_name: str,
    handler_args: dict[str, Any] | None = None,
    resource: str = "",
) -> tuple[dict[str, Any], str]:
    """Normalize execution context into canonical JSON and a binding SHA-256 digest."""
    normalized = dict(handler_args or {})
    canonical = json.dumps(
        {"tool": (tool_name or "").strip(), "resource": (resource or "").strip(), "args": normalized},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )
    return normalized, hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class Guardian:
    _schema_lock = threading.RLock()

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else AUDIT_DB
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with Guardian._schema_lock:
            connection = self._connection()
            try:
                connection.execute("""
                    CREATE TABLE IF NOT EXISTS guardian_audit (
                        id TEXT PRIMARY KEY,
                        risk_level INTEGER NOT NULL,
                        action TEXT NOT NULL,
                        resource TEXT NOT NULL,
                        status TEXT NOT NULL,
                        reason TEXT,
                        created_at REAL NOT NULL,
                        resolved_at REAL,
                        expires_at REAL,
                        approved_by TEXT,
                        revoked_by TEXT
                    )
                """)
                present = {row[1] for row in connection.execute("PRAGMA table_info(guardian_audit)")}
                for column, ddl in _ADDED_COLUMNS.items():
                    if column not in present:
                        try:
                            connection.execute(ddl)
                        except sqlite3.OperationalError as exc:
                            if "duplicate column name" not in str(exc).lower():
                                raise
                connection.commit()
            finally:
                connection.close()

    def _connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=15)
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    def _policy_settings(self) -> tuple[list, list[str], PermissionLevel]:
        try:
            from backend.app import bootstrap

            if bootstrap._APP_SINGLETON is not None:
                cfg = bootstrap._APP_SINGLETON.context.config_manager.get()
                return (
                    list(cfg.permissions.command_rules),
                    list(cfg.permissions.blocked_shell_patterns),
                    PermissionLevel.P0,
                )
        except Exception:
            pass
        try:
            cfg_path = ROOT / "config" / "oros.json"
            if cfg_path.is_file():
                raw = json.loads(cfg_path.read_text(encoding="utf-8"))
                return (
                    list(raw.get("command_rules") or ()),
                    list(raw.get("blocked_shell_patterns") or ()),
                    PermissionLevel.P0,
                )
        except Exception:
            pass
        return ([], [], PermissionLevel.P0)

    def classify_detailed(self, action: str, resource: str = "") -> CommandPolicyOutcome:
        """Separate intrinsic risk_level from policy decision (blocked / requires_approval / allowed)."""
        raw_action = (action or "").strip()
        folded = f"{raw_action} {resource}".casefold()
        glued = re.split(r"[^a-z0-9]+", folded)
        tokens = set(folded.replace("-", " ").replace("_", " ").split()) | set(glued)
        rules, blocked_patterns, max_auto = self._policy_settings()

        # Hard-block destructive/dangerous patterns across ALL action shapes.
        for pat in blocked_patterns:
            cleaned = str(pat).strip().casefold()
            if not cleaned:
                continue
            if cleaned == "rm -rf /":
                if re.search(r"\brm\s+-[A-Za-z]*[rR][A-Za-z]*\s+/+(?:\*|\s|$)", folded):
                    return CommandPolicyOutcome(
                        decision="blocked",
                        permission=PermissionLevel.P4,
                        risk_level=2,
                        reason=f"Blocked dangerous pattern: {pat}",
                    )
                continue
            if cleaned in folded:
                return CommandPolicyOutcome(
                    decision="blocked",
                    permission=PermissionLevel.P4,
                    risk_level=2,
                    reason=f"Blocked dangerous pattern: {pat}",
                )

        # Shell invocations (`run_shell <cmd>` or `run <cmd>` except `run agy ...`).
        shell_body: str | None = None
        if raw_action.casefold().startswith("run_shell "):
            shell_body = raw_action[len("run_shell "):].strip()
        elif raw_action.casefold().startswith("run ") and not raw_action.casefold().startswith("run agy "):
            shell_body = raw_action[4:].strip()

        if shell_body is not None:
            if any(m in shell_body for m in (";", "&&", "||", "|", "`", "$", "\n", "\r", ">", "<")):
                return CommandPolicyOutcome(
                    decision="blocked",
                    permission=PermissionLevel.P4,
                    risk_level=2,
                    reason="Blocked shell operator in command",
                )
            cmd_tokens = split_command_tokens(shell_body)
            if cmd_tokens:
                head = bare_executable(cmd_tokens[0])
                args = cmd_tokens[1:]
                outcome = evaluate_shell_policy(
                    cmd_tokens[0],
                    args,
                    resource or None,
                    rules=rules,
                    blocked_patterns=blocked_patterns,
                    max_auto_permission=max_auto,
                )
                # Unknown non-allowlisted command sent via legacy `run <action>`:
                # block if immutable-unsafe, else keep pending/requires_approval unless explicitly shell.
                if outcome.decision == "blocked" and (
                    raw_action.casefold().startswith("run_shell ")
                    or check_immutable_command_safety(head, args, blocked_patterns=blocked_patterns) is not None
                    or outcome.matched_rule_mode == "blocked"
                ):
                    return outcome
                if outcome.decision != "blocked":
                    return outcome

        if folded.strip().startswith(("read ", "list ", "search ", "get ")):
            if not (tokens & {"rm", "delete", "trash", "shred", "wipe", "mkfs"}):
                return CommandPolicyOutcome(
                    decision="allowed_default",
                    permission=PermissionLevel.P0,
                    risk_level=0,
                    reason="Read-only action",
                )

        destructive = (
            "rm", "delete", "trash", "shred", "wipe", "mkfs", "shutdown",
            "reboot", "poweroff", "halt", "publish", "send_email",
        )
        destructive_phrases = (
            "git push", "pacman -r", "send email", "dd if=",
        )
        reversible_write = (
            "create", "write", "edit", "append", "move", "patch",
            "open", "focus", "browser", "test", "pytest", "npm",
            "cargo", "cp", "mv", "mkdir", "touch", "agy", "restart", "update", "fix",
        )
        reversible_phrases = (
            "git add", "git commit", "git checkout",
        )
        if tokens & set(destructive) or any(p in folded for p in destructive_phrases):
            return CommandPolicyOutcome(
                decision="requires_approval",
                permission=PermissionLevel.P3 if (tokens & {"rm", "delete", "trash", "shred", "wipe", "mkfs"}) else PermissionLevel.P2,
                risk_level=2,
                reason="Destructive or high-impact operation requires approval",
            )
        if tokens & set(reversible_write) or any(p in folded for p in reversible_phrases):
            return CommandPolicyOutcome(
                decision="requires_approval",
                permission=PermissionLevel.P2,
                risk_level=1,
                reason="State-changing operation requires approval",
            )
        return CommandPolicyOutcome(
            decision="requires_approval",
            permission=PermissionLevel.P2,
            risk_level=1,
            reason="Unknown action requires explicit authorization",
        )

    def classify(self, action: str, resource: str = "") -> int:
        return self.classify_detailed(action, resource).risk_level

    def authorize(
        self,
        action: str,
        resource: str = "",
        *,
        reason: str = "",
        require_approval: bool = False,
        task_id: str = "",
        tool_name: str = "",
        handler_args: dict[str, Any] | None = None,
        origin: str = "",
        conversation_id: int | None = None,
        dedup: bool = False,
    ) -> dict:
        # AUD-01: never trust a caller-supplied `approved` flag.
        outcome = self.classify_detailed(action, resource)
        level = outcome.risk_level
        blocked = outcome.decision == "blocked"
        if blocked:
            status = "blocked"
        elif outcome.decision in {"allowed_default", "allowed_by_rule"} and not require_approval:
            status = "approved"
        else:
            status = "pending"
        effective_reason = reason
        approved_by = None
        if status == "approved" and outcome.decision == "allowed_by_rule":
            approved_by = "operator_rule"
            if not effective_reason:
                effective_reason = f"trusted_rule:{outcome.matched_rule_id}"
        elif status == "blocked" and not effective_reason:
            effective_reason = outcome.reason

        normalized_args, args_sha256 = (
            canonical_args_digest(tool_name or action, handler_args, resource)
            if (handler_args is not None or tool_name)
            else ({}, "")
        )
        args_json = (
            json.dumps(normalized_args, sort_keys=True, ensure_ascii=False, default=str)
            if handler_args is not None
            else None
        )

        now = time.time()
        connection = self._connection()
        if dedup and status == "pending":
            existing = connection.execute(
                "SELECT id,risk_level,status,reason,created_at,expires_at,task_id,tool_name,args_sha256,origin,conversation_id,handler_args_json "
                "FROM guardian_audit "
                "WHERE status='pending' AND action=? AND resource=? "
                "AND COALESCE(args_sha256,'')=? "
                "AND (expires_at IS NULL OR expires_at > ?) "
                "ORDER BY created_at DESC LIMIT 1",
                (action, resource, args_sha256, now),
            ).fetchone()
            if existing:
                connection.close()
                return {
                    "id": existing[0],
                    "risk_level": existing[1],
                    "permission": outcome.permission.value,
                    "status": existing[2],
                    "allowed": False,
                    "blocked": False,
                    "reason": existing[3] or outcome.reason,
                    "matched_rule_id": outcome.matched_rule_id,
                    "expires_at": existing[5],
                    "task_id": existing[6] or "",
                    "tool_name": existing[7] or "",
                    "args_sha256": existing[8] or "",
                    "origin": existing[9] or "",
                    "conversation_id": existing[10],
                    "handler_args": json.loads(existing[11]) if existing[11] else None,
                    "deduplicated": True,
                }

        record_id = uuid.uuid4().hex
        expires_at = now + APPROVAL_TTL_SECONDS
        connection.execute(
            "INSERT INTO guardian_audit "
            "(id,risk_level,action,resource,status,reason,created_at,resolved_at,expires_at,approved_by,"
            "task_id,tool_name,args_sha256,origin,conversation_id,handler_args_json) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                record_id,
                level,
                action,
                resource,
                status,
                effective_reason,
                now,
                now if status in {"approved", "blocked"} else None,
                expires_at,
                approved_by,
                (task_id or "").strip() or None,
                (tool_name or "").strip() or None,
                args_sha256 or None,
                (origin or "").strip() or None,
                int(conversation_id) if conversation_id is not None else None,
                args_json,
            ),
        )
        connection.commit()
        connection.close()
        return {
            "id": record_id,
            "risk_level": level,
            "permission": outcome.permission.value,
            "status": status,
            "allowed": status == "approved",
            "blocked": blocked,
            "reason": effective_reason or outcome.reason,
            "matched_rule_id": outcome.matched_rule_id,
            "expires_at": expires_at,
            "task_id": (task_id or "").strip(),
            "tool_name": (tool_name or "").strip(),
            "args_sha256": args_sha256,
            "origin": (origin or "").strip(),
            "conversation_id": int(conversation_id) if conversation_id is not None else None,
            "handler_args": normalized_args if handler_args is not None else None,
        }

    def link_task(self, record_id: str, task_id: str) -> bool:
        """Bind a Guardian record to its persistent Task ID."""
        connection = self._connection()
        cursor = connection.execute(
            "UPDATE guardian_audit SET task_id=? WHERE id=? AND (task_id IS NULL OR task_id='' OR task_id=?)",
            (task_id.strip(), (record_id or "").strip(), task_id.strip()),
        )
        connection.commit()
        connection.close()
        return cursor.rowcount == 1

    def approve(self, record_id: str, *, approved_by: str = "") -> dict:
        now = time.time()
        connection = self._connection()
        cursor = connection.execute(
            "UPDATE guardian_audit SET status='approved',resolved_at=?,approved_by=? "
            "WHERE id=? AND status='pending' AND (expires_at IS NULL OR expires_at > ?)",
            (now, approved_by or "operator", record_id, now),
        )
        connection.commit()
        connection.close()
        if cursor.rowcount == 0:
            return {"ok": False, "error": "Aprovação pendente não encontrada ou expirada"}
        return {"ok": True, "id": record_id, "status": "approved", "approved_by": approved_by or "operator"}

    def reject(self, record_id: str) -> dict:
        connection = self._connection()
        cursor = connection.execute(
            "UPDATE guardian_audit SET status='rejected',resolved_at=? WHERE id=? AND status='pending'",
            (time.time(), record_id),
        )
        connection.commit()
        connection.close()
        if cursor.rowcount == 0:
            return {"ok": False, "error": "Aprovação pendente não encontrada"}
        return {"ok": True, "id": record_id, "status": "rejected"}

    def revoke(self, record_id: str, *, revoked_by: str = "") -> dict:
        """Invalidate a pending or approved-but-unused approval (V-05)."""
        connection = self._connection()
        cursor = connection.execute(
            "UPDATE guardian_audit SET status='revoked',resolved_at=?,revoked_by=? "
            "WHERE id=? AND status IN ('pending','approved')",
            (time.time(), revoked_by or "operator", record_id),
        )
        connection.commit()
        connection.close()
        if cursor.rowcount == 0:
            return {"ok": False, "error": "Aprovação revogável não encontrada"}
        return {"ok": True, "id": record_id, "status": "revoked"}

    def consume_approved(
        self,
        record_id: str,
        action: str,
        resource: str = "",
        *,
        task_id: str | None = None,
        args_sha256: str | None = None,
    ) -> bool:
        """Atomically consume a prior approval bound to action, resource, task_id, and args_sha256."""
        record_id = (record_id or "").strip()
        if not record_id:
            return False
        now = time.time()
        clean_task = (task_id or "").strip()
        clean_digest = (args_sha256 or "").strip()
        connection = self._connection()
        try:
            # V-05: NULL expires_at = legacy row predating TTL migration;
            # treated as expired (fail closed, audit history preserved).
            cursor = connection.execute(
                "UPDATE guardian_audit SET status='consumed', resolved_at=? "
                "WHERE id=? AND status='approved' AND action=? AND resource=? "
                "AND (task_id IS NULL OR task_id='' OR task_id=?) "
                "AND (args_sha256 IS NULL OR args_sha256='' OR args_sha256=?) "
                "AND expires_at IS NOT NULL AND expires_at > ?",
                (now, record_id, action, resource, clean_task, clean_digest, now),
            )
            connection.commit()
            return cursor.rowcount == 1
        finally:
            connection.close()

    def expire_stale(self) -> int:
        """Mark pending/approved rows past their TTL (or legacy NULL expires_at) as expired (idempotent)."""
        now = time.time()
        connection = self._connection()
        cursor = connection.execute(
            "UPDATE guardian_audit SET status='expired', resolved_at=COALESCE(resolved_at, ?) "
            "WHERE status IN ('pending','approved') AND (expires_at IS NULL OR expires_at <= ?)",
            (now, now),
        )
        connection.commit()
        count = cursor.rowcount
        connection.close()
        return max(count, 0)

    def reconcile(
        self,
        *,
        existing_task_ids: set[str] | None = None,
        terminal_task_ids: set[str] | None = None,
    ) -> dict[str, int]:
        """Idempotently expire stale/legacy approvals and orphan task links without deleting audit history."""
        expired_stale = self.expire_stale()
        reconciled_orphans = 0
        if existing_task_ids is not None or terminal_task_ids is not None:
            now = time.time()
            terminal = terminal_task_ids or set()
            connection = self._connection()
            try:
                rows = connection.execute(
                    "SELECT id, task_id, reason FROM guardian_audit "
                    "WHERE status IN ('pending','approved') AND task_id IS NOT NULL AND task_id != ''"
                ).fetchall()
                to_expire: list[tuple[float, str, str]] = []
                for rid, tid, reason in rows:
                    clean_tid = str(tid or "").strip()
                    if not clean_tid:
                        continue
                    if (existing_task_ids is not None and clean_tid not in existing_task_ids) or clean_tid in terminal:
                        note = str(reason or "").strip()
                        new_reason = note if "reconciled:" in note else (f"{note} [reconciled:orphan_or_terminal_task]" if note else "reconciled:orphan_or_terminal_task")
                        to_expire.append((now, new_reason, str(rid)))
                for now_ts, new_reason, rid in to_expire:
                    cur = connection.execute(
                        "UPDATE guardian_audit SET status='expired', resolved_at=COALESCE(resolved_at, ?), reason=? "
                        "WHERE id=? AND status IN ('pending','approved')",
                        (now_ts, new_reason, rid),
                    )
                    reconciled_orphans += cur.rowcount
                connection.commit()
            finally:
                connection.close()
        return {"expired_stale": expired_stale, "reconciled_orphans": reconciled_orphans}

    def refund_consumed(self, record_id: str, action: str, resource: str = "") -> bool:
        """Return a consumed approval to 'approved' if still within TTL.

        Used only when the authorized operation never started (enqueue
        failure). Identity (action+resource) must match the consumed row;
        a row consumed by an actually-executed action whose status moved
        on cannot be refunded because status no longer reads 'consumed'
        with this binding after execution flows record their own outcome.
        """
        record_id = (record_id or "").strip()
        if not record_id:
            return False
        now = time.time()
        connection = self._connection()
        try:
            cursor = connection.execute(
                "UPDATE guardian_audit SET status='approved', resolved_at=NULL "
                "WHERE id=? AND status='consumed' AND action=? AND resource=? "
                "AND expires_at IS NOT NULL AND expires_at > ?",
                (record_id, action, resource, now),
            )
            connection.commit()
            return cursor.rowcount == 1
        finally:
            connection.close()

    def get(self, record_id: str) -> dict | None:
        connection = self._connection()
        row = connection.execute(
            "SELECT id,risk_level,action,resource,status,reason,created_at,resolved_at,expires_at,approved_by,revoked_by,"
            "task_id,tool_name,args_sha256,origin,conversation_id,handler_args_json "
            "FROM guardian_audit WHERE id=?",
            ((record_id or "").strip(),),
        ).fetchone()
        connection.close()
        if not row:
            return None
        return {
            "id": row[0],
            "risk_level": row[1],
            "action": row[2],
            "resource": row[3],
            "status": row[4],
            "reason": row[5],
            "created_at": row[6],
            "resolved_at": row[7],
            "expires_at": row[8],
            "approved_by": row[9],
            "revoked_by": row[10],
            "task_id": row[11] or "",
            "tool_name": row[12] or "",
            "args_sha256": row[13] or "",
            "origin": row[14] or "",
            "conversation_id": row[15],
            "handler_args": json.loads(row[16]) if row[16] else None,
        }

    def pending(self) -> list[dict]:
        self.expire_stale()
        now = time.time()
        connection = self._connection()
        rows = connection.execute(
            "SELECT id,risk_level,action,resource,status,reason,created_at,expires_at,"
            "task_id,tool_name,args_sha256,origin,conversation_id,handler_args_json "
            "FROM guardian_audit WHERE status='pending' AND (expires_at IS NULL OR expires_at > ?) "
            "ORDER BY created_at DESC",
            (now,),
        ).fetchall()
        connection.close()
        return [
            {
                "id": row[0],
                "risk_level": row[1],
                "action": row[2],
                "resource": row[3],
                "status": row[4],
                "reason": row[5],
                "created_at": row[6],
                "expires_at": row[7],
                "task_id": row[8] or "",
                "tool_name": row[9] or "",
                "args_sha256": row[10] or "",
                "origin": row[11] or "",
                "conversation_id": row[12],
                "handler_args": json.loads(row[13]) if row[13] else None,
            }
            for row in rows
        ]

    def audit(self, limit: int = 100) -> list[dict]:
        connection = self._connection()
        rows = connection.execute(
            "SELECT id,risk_level,action,resource,status,reason,created_at,resolved_at,expires_at,"
            "task_id,tool_name,args_sha256,origin,conversation_id,handler_args_json "
            "FROM guardian_audit ORDER BY created_at DESC LIMIT ?",
            (max(1, min(limit, 500)),),
        ).fetchall()
        connection.close()
        return [
            {
                "id": row[0],
                "risk_level": row[1],
                "action": row[2],
                "resource": row[3],
                "status": row[4],
                "reason": row[5],
                "created_at": row[6],
                "resolved_at": row[7],
                "expires_at": row[8],
                "task_id": row[9] or "",
                "tool_name": row[10] or "",
                "args_sha256": row[11] or "",
                "origin": row[12] or "",
                "conversation_id": row[13],
                "handler_args": json.loads(row[14]) if row[14] else None,
            }
            for row in rows
        ]
