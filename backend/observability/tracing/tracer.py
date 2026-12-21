"""Thread-safe execution span tracing with ContextVar propagation, SQLite persistence, and secret redaction."""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
import uuid
from collections import deque
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator

from backend.contracts.events import Event
from backend.observability.logging.structured_logger import StructuredLogger, _redact_obj

_MAX_ATTR_JSON_BYTES = 16384
_MAX_STRING_CHARS = 4000
_MAX_SUMMARY_CHARS = 400


def _resolve_build_info() -> dict[str, Any]:
    repo_root = Path(__file__).resolve().parents[3]
    commit: str | None = None
    dirty: bool | None = None
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(repo_root),
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=1.5,
        ).strip() or None
        status_out = subprocess.check_output(
            ["git", "status", "--porcelain"],
            cwd=str(repo_root),
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=1.5,
        )
        dirty = bool(status_out.strip())
    except Exception:
        pass
    version: str | None = None
    try:
        pyproject = repo_root / "pyproject.toml"
        if pyproject.is_file():
            for line in pyproject.read_text(encoding="utf-8").splitlines():
                if line.strip().startswith("version ="):
                    version = line.split("=", 1)[1].strip().strip('"').strip("'")
                    break
    except Exception:
        pass
    return {
        "app_commit": commit,
        "git_dirty": dirty,
        "runtime_version": version,
    }


_BUILD_INFO: dict[str, Any] = _resolve_build_info()


@dataclass(frozen=True)
class TraceContext:
    """Propagated trace correlation context across sync/async/threads/tasks."""

    trace_id: str | None = None
    parent_span_id: str | None = None
    channel: str | None = None
    origin: str | None = None
    conversation_id: int | None = None
    session_id: str | None = None
    task_id: str | None = None
    approval_id: str | None = None
    tool_call_id: str | None = None
    model_request_id: str | None = None
    correlation_id: str | None = None

    def to_carrier(self) -> dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if v is not None}

    @classmethod
    def from_carrier(cls, carrier: dict[str, Any] | None) -> TraceContext:
        if not isinstance(carrier, dict):
            return cls()
        conv_raw = carrier.get("conversation_id")
        conv_id = int(conv_raw) if conv_raw is not None and str(conv_raw).lstrip("-").isdigit() else None
        return cls(
            trace_id=carrier.get("trace_id") or None,
            parent_span_id=carrier.get("parent_span_id") or None,
            channel=carrier.get("channel") or None,
            origin=carrier.get("origin") or None,
            conversation_id=conv_id,
            session_id=carrier.get("session_id") or None,
            task_id=carrier.get("task_id") or None,
            approval_id=carrier.get("approval_id") or None,
            tool_call_id=carrier.get("tool_call_id") or None,
            model_request_id=carrier.get("model_request_id") or None,
            correlation_id=carrier.get("correlation_id") or None,
        )


_TRACE_CTX: ContextVar[TraceContext] = ContextVar("oros_trace_context", default=TraceContext())
_ACTIVE_TRACER: ExecutionTracer | None = None


def register_active_tracer(tracer: ExecutionTracer | None) -> None:
    global _ACTIVE_TRACER
    _ACTIVE_TRACER = tracer


def get_active_tracer() -> ExecutionTracer | None:
    return _ACTIVE_TRACER


def _infer_flow_type(trace_dict: dict[str, Any], spans: list[dict[str, Any]]) -> str:
    """Classify the real flow contract without fabricating spans."""
    meta = trace_dict.get("metadata") or {}
    explicit = str(meta.get("flow_type") or "").strip().lower()
    if explicit:
        return explicit
    channel = str(trace_dict.get("channel") or "").strip().lower()
    names = [str(s.get("name") or "") for s in spans]
    for s in spans:
        ft = str((s.get("attributes") or {}).get("flow_type") or "").strip().lower()
        if ft:
            return ft
    if any(n in ("knowledge.document_import", "knowledge.document_extract") or n.startswith("ingest.") for n in names):
        return "document_import"
    if any(
        n in ("knowledge.note_create", "knowledge.note_update", "knowledge.note_delete", "memory.save_learning", "memory.delete_learning", "vault.write", "vault.delete", "vault.rename")
        for n in names
    ):
        return "data_mutation"
    if channel == "research" or any(n.startswith("research.") for n in names):
        return "research"
    if channel == "sentinel" or any(n.startswith("sentinel.") for n in names):
        return "autonomous"
    if channel == "background" or any(n.startswith("background.") for n in names):
        return "background"
    if any(n.startswith("config.") or n.startswith("system.config") or n == "voice.llm_config" for n in names):
        return "configuration"
    if any(n.startswith("tool.") or n.startswith("terminal.") or n == "orchestrator.dunst" or n.startswith("guardian.") for n in names):
        return "tool_execution"
    if channel in ("knowledge", "memory", "vault", "terminal", "runtime", "system"):
        return "direct_operation"
    return "conversational"


@contextmanager
def traced_endpoint(
    channel: str,
    name: str,
    *,
    component: str,
    input_summary: str | None = None,
    attributes: dict[str, Any] | None = None,
    metadata: dict[str, Any] | None = None,
    flow_type: str | None = None,
) -> Iterator[dict[str, Any] | None]:
    """Wrap an operation in a child span if inside a trace, or a root trace otherwise."""
    tracer = _ACTIVE_TRACER
    if tracer is None:
        yield None
        return
    inferred_flow = flow_type or _infer_flow_type({"channel": channel, "metadata": metadata or {}}, [{"name": name, "attributes": attributes or {}}])
    span_attrs = dict(attributes or {})
    span_attrs.setdefault("flow_type", inferred_flow)
    existing = _TRACE_CTX.get().trace_id
    if existing:
        with tracer.span(name, component=component, attributes=span_attrs) as sp:
            yield sp
        return
    trace_meta = dict(metadata or {})
    trace_meta.setdefault("flow_type", inferred_flow)
    tid = tracer.start_trace(
        channel=channel,
        origin=channel,
        title=(input_summary or name)[:140],
        input_summary=input_summary,
        metadata=trace_meta,
    )
    with trace_scope(trace_id=tid, channel=channel, origin=channel):
        try:
            with tracer.span(name, component=component, attributes=span_attrs) as sp:
                yield sp
        except Exception as exc:
            tracer.finish_trace(tid, status="failed", error=str(exc), verification_status="failed")
            raise
    if isinstance(sp, dict):
        st = sp.get("status")
        attrs = sp.get("attributes") or {}
        out_sum = str(attrs.get("output_summary") or "").strip() or None
        err_msg = str(sp.get("error") or attrs.get("error") or "").strip() or None
        if st == "awaiting_approval":
            tracer.update_trace(
                tid,
                status="awaiting_approval",
                task_id=sp.get("task_id") or attrs.get("task_id"),
                approval_id=sp.get("approval_id") or attrs.get("approval_id"),
            )
            return
        verif = str(attrs.get("verification_status") or "").strip()
        if not verif:
            if st == "error" or err_msg:
                verif = "failed"
            elif st == "blocked":
                verif = "not_applicable"
            elif attrs.get("effect_verified") is True:
                verif = "verified"
            else:
                verif = "unverified"
        tracer.finish_trace(
            tid,
            status="failed" if (st == "error" or err_msg) else "completed",
            error=err_msg,
            verification_status=verif,
            output_summary=out_sum,
        )
    else:
        tracer.finish_trace(tid, status="completed", verification_status="unverified")


def current_trace_context() -> TraceContext:
    return _TRACE_CTX.get()


def get_trace_carrier() -> dict[str, Any]:
    return _TRACE_CTX.get().to_carrier()


@contextmanager
def trace_scope(**overrides: Any) -> Iterator[TraceContext]:
    """Bind or extend the current TraceContext within a lexical scope."""
    prev = _TRACE_CTX.get()
    clean = {k: v for k, v in overrides.items() if v is not None}
    nxt = replace(prev, **clean) if clean else prev
    token = _TRACE_CTX.set(nxt)
    try:
        yield nxt
    finally:
        _TRACE_CTX.reset(token)


@contextmanager
def restore_trace_context(carrier: dict[str, Any] | None) -> Iterator[TraceContext]:
    """Restore a serialized TraceContext carrier (e.g. across threads or persisted tasks)."""
    if not carrier:
        yield _TRACE_CTX.get()
        return
    nxt = TraceContext.from_carrier(carrier)
    token = _TRACE_CTX.set(nxt)
    try:
        yield nxt
    finally:
        _TRACE_CTX.reset(token)


def _proc_started_at(pid: int) -> int | None:
    """Return Linux /proc/<pid>/stat starttime (field 22) to guard against PID reuse."""
    try:
        stat_txt = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
        rparen = stat_txt.rfind(")")
        if rparen == -1:
            return None
        fields = stat_txt[rparen + 2 :].split()
        return int(fields[19]) if len(fields) > 19 else None
    except (OSError, ValueError, IndexError):
        return None


def _truncate_text(text: str | None, limit: int = _MAX_SUMMARY_CHARS) -> str | None:
    if text is None:
        return None
    clean = str(_redact_obj(text))
    if len(clean) <= limit:
        return clean
    return clean[: max(0, limit - 15)] + "...[truncated]"


def _sanitize_and_truncate_attrs(
    attrs: dict[str, Any],
    *,
    max_bytes: int = _MAX_ATTR_JSON_BYTES,
) -> tuple[dict[str, Any], list[str]]:
    """Redact secrets and bound attribute size, recording any truncated keys."""
    redacted = _redact_obj(dict(attrs))
    truncated_keys: list[str] = []

    def _trim_value(key: str, val: Any) -> Any:
        if isinstance(val, str) and len(val) > _MAX_STRING_CHARS:
            truncated_keys.append(key)
            return val[:_MAX_STRING_CHARS] + "...[truncated]"
        if isinstance(val, (dict, list)):
            encoded = json.dumps(val, ensure_ascii=False, default=str)
            if len(encoded.encode("utf-8")) > max_bytes // 2:
                truncated_keys.append(key)
                if isinstance(val, list):
                    return val[:20] + [f"...[{len(val) - 20} more items truncated]"] if len(val) > 20 else encoded[:_MAX_STRING_CHARS] + "...[truncated]"
                return {
                    "_truncated": True,
                    "_original_bytes": len(encoded.encode("utf-8")),
                    "_preview": encoded[:_MAX_STRING_CHARS] + "...[truncated]",
                }
        return val

    bounded = {str(k): _trim_value(str(k), v) for k, v in redacted.items()}
    encoded_all = json.dumps(bounded, ensure_ascii=False, default=str).encode("utf-8")
    if len(encoded_all) > max_bytes:
        # Shrink largest string/dict fields until within budget
        for key in sorted(bounded.keys(), key=lambda k: len(str(bounded[k])), reverse=True):
            if len(json.dumps(bounded, ensure_ascii=False, default=str).encode("utf-8")) <= max_bytes:
                break
            truncated_keys.append(key)
            bounded[key] = str(bounded[key])[:500] + "...[truncated]"
    unique_truncated = sorted(set(truncated_keys))
    if unique_truncated:
        bounded["_truncated_fields"] = unique_truncated
    return bounded, unique_truncated


@dataclass(frozen=True)
class TraceSpan:
    """Completed execution span linking component, correlation, and latency."""

    span_id: str
    trace_id: str
    parent_span_id: str | None
    name: str
    component: str
    status: str
    started_at: str
    ended_at: str
    duration_ms: float
    task_id: str | None
    session_id: str | None
    correlation_id: str | None
    attributes: dict[str, Any]
    error: str | None = None
    conversation_id: int | None = None
    approval_id: str | None = None
    tool_call_id: str | None = None
    model_request_id: str | None = None


class ExecutionTracer:
    """Capture bounded in-memory, SQLite-backed, and optional JSONL execution traces & spans."""

    def __init__(
        self,
        *,
        log_dir: Path | None = None,
        db: Any | None = None,
        event_bus: Any | None = None,
        logger: StructuredLogger | None = None,
        max_spans: int = 2000,
        execution_config: dict[str, Any] | None = None,
        config_provider: Callable[[], dict[str, Any]] | None = None,
    ) -> None:
        self.log_dir = Path(log_dir) if log_dir is not None else None
        if self.log_dir is not None:
            self.log_dir.mkdir(parents=True, exist_ok=True)
        self._db = db
        self._event_bus = event_bus
        self._logger = logger
        self._execution_config = dict(execution_config or {})
        self._config_provider = config_provider
        self._spans: deque[TraceSpan] = deque(maxlen=max(1, max_spans))
        self._lock = threading.Lock()

    def _emit_live_update(self, trace_id: str, *, kind: str, data: dict[str, Any] | None = None) -> None:
        if self._event_bus is None:
            return
        try:
            self._event_bus.publish(
                Event(
                    event_type=f"observability.{kind}",
                    source="observability.tracer",
                    payload={"trace_id": trace_id, **(data or {})},
                    correlation_id=trace_id,
                    persistent=False,
                )
            )
        except Exception:
            pass

    def _persist_span_jsonl(self, span: TraceSpan) -> None:
        if self.log_dir is None:
            return
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
        target = self.log_dir / f"traces-{stamp}.jsonl"
        line = json.dumps(asdict(span), ensure_ascii=False, default=str)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")

    def _ensure_trace_row(self, conn: Any, trace_id: str, *, started_at: str, ctx: TraceContext) -> None:
        existing = conn.execute(
            "SELECT trace_id FROM traces WHERE trace_id = ?",
            (trace_id,),
        ).fetchone()
        if existing is not None:
            return
        conn.execute(
            """
            INSERT INTO traces (
                trace_id, channel, origin, title, status, verification_status,
                conversation_id, session_id, task_id, approval_id, correlation_id,
                started_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                trace_id,
                ctx.channel or "internal",
                ctx.origin or "internal",
                "",
                "running",
                "not_applicable",
                ctx.conversation_id,
                ctx.session_id,
                ctx.task_id,
                ctx.approval_id,
                ctx.correlation_id or trace_id,
                started_at,
            ),
        )

    def start_trace(
        self,
        *,
        trace_id: str | None = None,
        channel: str = "unknown",
        origin: str = "",
        title: str = "",
        input_summary: str | None = None,
        conversation_id: int | None = None,
        session_id: str | None = None,
        task_id: str | None = None,
        approval_id: str | None = None,
        correlation_id: str | None = None,
        parent_trace_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> str:
        tid = trace_id or uuid.uuid4().hex
        now_iso = datetime.now(timezone.utc).isoformat()
        pid = os.getpid()
        raw_meta = dict(metadata or {})
        is_test = bool(
            raw_meta.get("is_test")
            or channel in ("test", "bench")
            or origin in ("test", "bench", "pytest")
            or (raw_meta.get("requested_model") == "fake-model")
        )
        live_cfg = dict(self._execution_config)
        if self._config_provider is not None:
            try:
                live_cfg = dict(self._config_provider() or live_cfg)
            except Exception:
                pass
        meta_with_pid = {
            "pid": pid,
            "pid_started_at": _proc_started_at(pid),
            **({"app_commit": _BUILD_INFO["app_commit"]} if _BUILD_INFO.get("app_commit") else {}),
            **({"git_dirty": _BUILD_INFO["git_dirty"]} if _BUILD_INFO.get("git_dirty") is not None else {}),
            **({"runtime_version": _BUILD_INFO["runtime_version"]} if _BUILD_INFO.get("runtime_version") else {}),
            **({"execution_config": live_cfg} if live_cfg else {}),
            "is_test": is_test,
            **raw_meta,
        }
        clean_meta, truncated = _sanitize_and_truncate_attrs(meta_with_pid)
        clean_input = _truncate_text(input_summary)
        clean_title = _truncate_text(title or input_summary or origin, 140) or ""
        if self._db is not None:
            with self._db.transaction() as conn:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO traces (
                        trace_id, channel, origin, title, status, verification_status,
                        conversation_id, session_id, task_id, approval_id, correlation_id,
                        parent_trace_id, input_summary, truncated_fields_json, metadata_json,
                        started_at
                    ) VALUES (?, ?, ?, ?, 'running', 'not_applicable', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        tid,
                        channel,
                        origin,
                        clean_title,
                        conversation_id,
                        session_id,
                        task_id,
                        approval_id,
                        correlation_id or tid,
                        parent_trace_id,
                        clean_input,
                        json.dumps(truncated, ensure_ascii=False),
                        json.dumps(clean_meta, ensure_ascii=False, default=str),
                        now_iso,
                    ),
                )
        self._emit_live_update(tid, kind="trace_started", data={"channel": channel, "title": clean_title})
        return tid

    def update_trace(
        self,
        trace_id: str,
        *,
        status: str | None = None,
        verification_status: str | None = None,
        conversation_id: int | None = None,
        session_id: str | None = None,
        task_id: str | None = None,
        approval_id: str | None = None,
        output_summary: str | None = None,
        error: str | None = None,
        metadata_patch: dict[str, Any] | None = None,
        truncated_fields: list[str] | None = None,
    ) -> None:
        if not trace_id or self._db is None:
            return
        updates: list[str] = []
        params: list[Any] = []
        if status is not None:
            updates.append("status = ?")
            params.append(status)
        if verification_status is not None:
            updates.append("verification_status = ?")
            params.append(verification_status)
        if conversation_id is not None:
            updates.append("conversation_id = ?")
            params.append(conversation_id)
        if session_id is not None:
            updates.append("session_id = ?")
            params.append(session_id)
        if task_id is not None:
            updates.append("task_id = ?")
            params.append(task_id)
        if approval_id is not None:
            updates.append("approval_id = ?")
            params.append(approval_id)
        if output_summary is not None:
            updates.append("output_summary = ?")
            params.append(_truncate_text(output_summary))
        if error is not None:
            updates.append("error = ?")
            params.append(_truncate_text(error, 1000))

        with self._db.transaction() as conn:
            if metadata_patch or truncated_fields:
                row = conn.execute(
                    "SELECT metadata_json, truncated_fields_json FROM traces WHERE trace_id = ?",
                    (trace_id,),
                ).fetchone()
                if row is not None:
                    if metadata_patch:
                        existing_meta = json.loads(row["metadata_json"] or "{}")
                        clean_patch, patch_trunc = _sanitize_and_truncate_attrs(metadata_patch)
                        existing_meta.update(clean_patch)
                        updates.append("metadata_json = ?")
                        params.append(json.dumps(existing_meta, ensure_ascii=False, default=str))
                        truncated_fields = list(truncated_fields or []) + patch_trunc
                    if truncated_fields:
                        existing_trunc = set(json.loads(row["truncated_fields_json"] or "[]"))
                        existing_trunc.update(truncated_fields)
                        updates.append("truncated_fields_json = ?")
                        params.append(json.dumps(sorted(existing_trunc), ensure_ascii=False))
            if updates:
                params.append(trace_id)
                conn.execute(f"UPDATE traces SET {', '.join(updates)} WHERE trace_id = ?", params)
        self._emit_live_update(trace_id, kind="trace_updated", data={"status": status})

    def finish_trace(
        self,
        trace_id: str,
        *,
        status: str = "completed",
        verification_status: str | None = None,
        output_summary: str | None = None,
        error: str | None = None,
        metadata_patch: dict[str, Any] | None = None,
    ) -> None:
        if not trace_id:
            return
        now_dt = datetime.now(timezone.utc)
        now_iso = now_dt.isoformat()
        if self._db is not None:
            with self._db.transaction() as conn:
                row = conn.execute(
                    "SELECT started_at FROM traces WHERE trace_id = ?",
                    (trace_id,),
                ).fetchone()
                duration_ms: float | None = None
                if row is not None and row["started_at"]:
                    try:
                        start_dt = datetime.fromisoformat(row["started_at"])
                        duration_ms = round((now_dt - start_dt).total_seconds() * 1000.0, 3)
                    except ValueError:
                        duration_ms = None
                conn.execute(
                    "UPDATE traces SET ended_at = ?, duration_ms = COALESCE(?, duration_ms) WHERE trace_id = ?",
                    (now_iso, duration_ms, trace_id),
                )
        self.update_trace(
            trace_id,
            status=status,
            verification_status=verification_status,
            output_summary=output_summary,
            error=error,
            metadata_patch=metadata_patch,
        )

    def mark_interrupted_traces(self) -> int:
        """Mark stale 'running' traces from dead processes as 'incomplete' on startup."""
        if self._db is None:
            return 0
        now_iso = datetime.now(timezone.utc).isoformat()
        current_pid = os.getpid()

        def _pid_alive(pid: int) -> bool:
            try:
                os.kill(pid, 0)
                return True
            except ProcessLookupError:
                return False
            except PermissionError:
                return True
            except OSError:
                return False

        marked = 0
        with self._db.transaction() as conn:
            rows = conn.execute(
                "SELECT trace_id, metadata_json FROM traces WHERE status = 'running'"
            ).fetchall()
            for row in rows:
                try:
                    meta = json.loads(row["metadata_json"] or "{}")
                except Exception:
                    meta = {}
                owner_pid = meta.get("pid")
                owner_started = meta.get("pid_started_at")
                if isinstance(owner_pid, int) and owner_pid != current_pid and _pid_alive(owner_pid):
                    live_started = _proc_started_at(owner_pid)
                    if owner_started is None or live_started is None or live_started == owner_started:
                        continue
                conn.execute(
                    """
                    UPDATE traces
                    SET status = 'incomplete',
                        ended_at = COALESCE(ended_at, ?),
                        error = COALESCE(error, 'Interrupted by process restart')
                    WHERE trace_id = ? AND status = 'running'
                    """,
                    (now_iso, row["trace_id"]),
                )
                conn.execute(
                    """
                    UPDATE trace_spans
                    SET status = 'error',
                        ended_at = COALESCE(ended_at, ?),
                        error = COALESCE(error, 'Interrupted by process restart')
                    WHERE trace_id = ? AND status = 'running'
                    """,
                    (now_iso, row["trace_id"]),
                )
                marked += 1
        return marked

    @contextmanager
    def span(
        self,
        name: str,
        *,
        component: str = "oros",
        trace_id: str | None = None,
        parent_span_id: str | None = None,
        task_id: str | None = None,
        session_id: str | None = None,
        conversation_id: int | None = None,
        approval_id: str | None = None,
        tool_call_id: str | None = None,
        model_request_id: str | None = None,
        correlation_id: str | None = None,
        attributes: dict[str, Any] | None = None,
    ) -> Iterator[dict[str, Any]]:
        inherited = _TRACE_CTX.get()
        span_id = uuid.uuid4().hex[:16]
        resolved_trace = trace_id or inherited.trace_id or uuid.uuid4().hex
        resolved_parent = parent_span_id if parent_span_id is not None else inherited.parent_span_id
        resolved_task = task_id if task_id is not None else inherited.task_id
        resolved_session = session_id if session_id is not None else inherited.session_id
        resolved_conv = conversation_id if conversation_id is not None else inherited.conversation_id
        resolved_approval = approval_id if approval_id is not None else inherited.approval_id
        resolved_tool_call = tool_call_id if tool_call_id is not None else inherited.tool_call_id
        resolved_model_req = model_request_id if model_request_id is not None else inherited.model_request_id
        resolved_corr = correlation_id or inherited.correlation_id or resolved_trace

        ctx: dict[str, Any] = {
            "span_id": span_id,
            "trace_id": resolved_trace,
            "parent_span_id": resolved_parent,
            "status": None,
            "attributes": dict(attributes or {}),
        }
        started_dt = datetime.now(timezone.utc)
        started_iso = started_dt.isoformat()
        start_perf = time.perf_counter()
        status = "ok"
        error_msg: str | None = None

        next_ctx = replace(
            inherited,
            trace_id=resolved_trace,
            parent_span_id=span_id,
            task_id=resolved_task,
            session_id=resolved_session,
            conversation_id=resolved_conv,
            approval_id=resolved_approval,
            tool_call_id=resolved_tool_call,
            model_request_id=resolved_model_req,
            correlation_id=resolved_corr,
        )
        token = _TRACE_CTX.set(next_ctx)
        try:
            yield ctx
            if ctx.get("status"):
                status = str(ctx["status"])
        except Exception as exc:
            status = "error"
            error_msg = _truncate_text(str(exc), 1000)
            raise
        finally:
            _TRACE_CTX.reset(token)
            duration_ms = round((time.perf_counter() - start_perf) * 1000.0, 3)
            ended_dt = datetime.now(timezone.utc)
            ended_iso = ended_dt.isoformat()
            bounded_attrs, truncated = _sanitize_and_truncate_attrs(dict(ctx.get("attributes") or {}))
            final_task = ctx.get("task_id", resolved_task)
            final_session = ctx.get("session_id", resolved_session)
            final_conv = ctx.get("conversation_id", resolved_conv)
            final_approval = ctx.get("approval_id", resolved_approval)
            final_tool_call = ctx.get("tool_call_id", resolved_tool_call)
            final_model_req = ctx.get("model_request_id", resolved_model_req)
            record = TraceSpan(
                span_id=span_id,
                trace_id=resolved_trace,
                parent_span_id=resolved_parent,
                name=name,
                component=component,
                status=status,
                started_at=started_iso,
                ended_at=ended_iso,
                duration_ms=duration_ms,
                task_id=final_task,
                session_id=final_session,
                correlation_id=resolved_corr,
                attributes=bounded_attrs,
                error=error_msg,
                conversation_id=final_conv,
                approval_id=final_approval,
                tool_call_id=final_tool_call,
                model_request_id=final_model_req,
            )
            with self._lock:
                self._spans.append(record)
                self._persist_span_jsonl(record)
            if self._db is not None:
                try:
                    with self._db.transaction() as conn:
                        self._ensure_trace_row(conn, resolved_trace, started_at=started_iso, ctx=next_ctx)
                        conn.execute(
                            """
                            INSERT OR REPLACE INTO trace_spans (
                                span_id, trace_id, parent_span_id, name, component, status,
                                started_at, ended_at, duration_ms, task_id, session_id,
                                conversation_id, approval_id, tool_call_id, model_request_id,
                                correlation_id, attributes_json, error
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                span_id,
                                resolved_trace,
                                resolved_parent,
                                name,
                                component,
                                status,
                                started_iso,
                                ended_iso,
                                duration_ms,
                                final_task,
                                final_session,
                                final_conv,
                                final_approval,
                                final_tool_call,
                                final_model_req,
                                resolved_corr,
                                json.dumps(bounded_attrs, ensure_ascii=False, default=str),
                                error_msg,
                            ),
                        )
                        if truncated:
                            row = conn.execute(
                                "SELECT truncated_fields_json FROM traces WHERE trace_id = ?",
                                (resolved_trace,),
                            ).fetchone()
                            if row is not None:
                                existing = set(json.loads(row["truncated_fields_json"] or "[]"))
                                existing.update(truncated)
                                conn.execute(
                                    "UPDATE traces SET truncated_fields_json = ? WHERE trace_id = ?",
                                    (json.dumps(sorted(existing), ensure_ascii=False), resolved_trace),
                                )
                except Exception as persist_exc:
                    if self._logger is not None:
                        self._logger.error(
                            "trace.persist_failed",
                            f"Failed to persist span {component}.{name}: {persist_exc}",
                            correlation_id=resolved_corr,
                        )
                self._emit_live_update(
                    resolved_trace,
                    kind="span_recorded",
                    data={"span_id": span_id, "name": name, "component": component, "status": status},
                )
            if self._logger is not None:
                self._logger.debug(
                    "trace.span",
                    f"Span {component}.{name} ({status})",
                    data={"span_id": span_id, "duration_ms": duration_ms, "status": status},
                    correlation_id=resolved_corr,
                    task_id=final_task,
                    session_id=final_session,
                )

    def list_traces(
        self,
        *,
        limit: int = 100,
        status: str | None = None,
        channel: str | None = None,
        query: str | None = None,
    ) -> list[dict[str, Any]]:
        if self._db is None:
            return []
        clauses: list[str] = []
        params: list[Any] = []
        if status:
            clauses.append("t.status = ?")
            params.append(status)
        if channel:
            clauses.append("t.channel = ?")
            params.append(channel)
        if query:
            like = f"%{query}%"
            clauses.append("(t.title LIKE ? OR t.input_summary LIKE ? OR t.output_summary LIKE ? OR t.trace_id LIKE ?)")
            params.extend([like, like, like, like])
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT t.*,
                   (SELECT COUNT(*) FROM trace_spans s WHERE s.trace_id = t.trace_id) AS span_count,
                   (SELECT COUNT(*) FROM trace_spans s WHERE s.trace_id = t.trace_id AND s.status = 'error') AS error_span_count
            FROM traces t
            {where_sql}
            ORDER BY t.started_at DESC
            LIMIT ?
        """
        params.append(max(1, min(limit, 500)))
        with self._db.connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            trace_ids = [r["trace_id"] for r in rows]
            spans_by_trace: dict[str, list[dict[str, Any]]] = {tid: [] for tid in trace_ids}
            if trace_ids:
                placeholders = ",".join("?" for _ in trace_ids)
                sp_rows = conn.execute(
                    f"""
                    SELECT trace_id, name, component, status, attributes_json, error
                    FROM trace_spans
                    WHERE trace_id IN ({placeholders})
                    ORDER BY started_at ASC
                    """,
                    trace_ids,
                ).fetchall()
                for sr in sp_rows:
                    spans_by_trace.setdefault(sr["trace_id"], []).append({
                        "name": sr["name"],
                        "component": sr["component"],
                        "status": sr["status"],
                        "attributes": json.loads(sr["attributes_json"] or "{}"),
                        "error": sr["error"],
                    })
        items: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            item["metadata"] = json.loads(item.pop("metadata_json", "{}") or "{}")
            item["truncated_fields"] = json.loads(item.pop("truncated_fields_json", "[]") or "[]")
            item["semantics"] = derive_trace_semantics(
                {**item, "spans": spans_by_trace.get(item["trace_id"], [])}
            )
            items.append(item)
        return items

    def get_trace(self, trace_id: str) -> dict[str, Any] | None:
        if self._db is None:
            return None
        with self._db.connect() as conn:
            row = conn.execute("SELECT * FROM traces WHERE trace_id = ?", (trace_id,)).fetchone()
            if row is None:
                return None
            trace_dict = dict(row)
            trace_dict["metadata"] = json.loads(trace_dict.pop("metadata_json", "{}") or "{}")
            trace_dict["truncated_fields"] = json.loads(trace_dict.pop("truncated_fields_json", "[]") or "[]")

            span_rows = conn.execute(
                "SELECT * FROM trace_spans WHERE trace_id = ? ORDER BY started_at ASC",
                (trace_id,),
            ).fetchall()
            spans: list[dict[str, Any]] = []
            for s in span_rows:
                sd = dict(s)
                sd["attributes"] = json.loads(sd.pop("attributes_json", "{}") or "{}")
                spans.append(sd)

            task_id = trace_dict.get("task_id")
            evidences: list[dict[str, Any]] = []
            exec_logs: list[dict[str, Any]] = []
            task_info: dict[str, Any] | None = None
            if task_id:
                t_row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
                if t_row is not None:
                    task_info = dict(t_row)
                    task_info["metadata"] = json.loads(task_info.pop("metadata_json", "{}") or "{}")
                ev_rows = conn.execute(
                    "SELECT * FROM evidences WHERE task_id = ? ORDER BY timestamp ASC",
                    (task_id,),
                ).fetchall()
                for e in ev_rows:
                    ed = dict(e)
                    ed["metadata"] = json.loads(ed.pop("metadata_json", "{}") or "{}")
                    evidences.append(ed)
                log_rows = conn.execute(
                    "SELECT * FROM execution_logs WHERE task_id = ? ORDER BY created_at ASC",
                    (task_id,),
                ).fetchall()
                for l_row in log_rows:
                    ld = dict(l_row)
                    ld["details"] = json.loads(ld.pop("details_json", "{}") or "{}")
                    exec_logs.append(ld)

        trace_dict["spans"] = spans
        trace_dict["task"] = task_info
        trace_dict["evidences"] = evidences
        trace_dict["execution_logs"] = exec_logs
        trace_dict["semantics"] = derive_trace_semantics(trace_dict)
        trace_dict["stage_analysis"] = analyze_trace_stages(trace_dict)
        return trace_dict

    def list_spans(
        self,
        *,
        trace_id: str | None = None,
        task_id: str | None = None,
        correlation_id: str | None = None,
        component: str | None = None,
        limit: int = 200,
    ) -> list[TraceSpan]:
        if self._db is not None:
            clauses: list[str] = []
            params: list[Any] = []
            if trace_id is not None:
                clauses.append("trace_id = ?")
                params.append(trace_id)
            if task_id is not None:
                clauses.append("task_id = ?")
                params.append(task_id)
            if correlation_id is not None:
                clauses.append("correlation_id = ?")
                params.append(correlation_id)
            if component is not None:
                clauses.append("component = ?")
                params.append(component)
            where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
            with self._db.connect() as conn:
                rows = conn.execute(
                    f"SELECT * FROM trace_spans {where_sql} ORDER BY started_at DESC LIMIT ?",
                    [*params, max(1, limit)],
                ).fetchall()
            out: list[TraceSpan] = []
            for r in reversed(rows):
                out.append(
                    TraceSpan(
                        span_id=r["span_id"],
                        trace_id=r["trace_id"],
                        parent_span_id=r["parent_span_id"],
                        name=r["name"],
                        component=r["component"],
                        status=r["status"],
                        started_at=r["started_at"],
                        ended_at=r["ended_at"] or r["started_at"],
                        duration_ms=float(r["duration_ms"] or 0.0),
                        task_id=r["task_id"],
                        session_id=r["session_id"],
                        correlation_id=r["correlation_id"],
                        attributes=json.loads(r["attributes_json"] or "{}"),
                        error=r["error"],
                        conversation_id=r["conversation_id"],
                        approval_id=r["approval_id"],
                        tool_call_id=r["tool_call_id"],
                        model_request_id=r["model_request_id"],
                    )
                )
            return out

        with self._lock:
            items = list(self._spans)
        if trace_id is not None:
            items = [s for s in items if s.trace_id == trace_id]
        if task_id is not None:
            items = [s for s in items if s.task_id == task_id]
        if correlation_id is not None:
            items = [s for s in items if s.correlation_id == correlation_id]
        if component is not None:
            items = [s for s in items if s.component == component]
        return items[-max(1, limit) :]

    def summary(self) -> dict[str, Any]:
        if self._db is not None:
            with self._db.connect() as conn:
                row = conn.execute(
                    """
                    SELECT COUNT(*) AS total_spans,
                           SUM(CASE WHEN status = 'error' THEN 1 ELSE 0 END) AS error_spans,
                           AVG(duration_ms) AS avg_duration_ms
                    FROM trace_spans
                    """
                ).fetchone()
                comps = [
                    r["component"]
                    for r in conn.execute("SELECT DISTINCT component FROM trace_spans ORDER BY component").fetchall()
                ]
                t_row = conn.execute("SELECT COUNT(*) AS total_traces FROM traces").fetchone()
            total = int(row["total_spans"] or 0) if row else 0
            errors = int(row["error_spans"] or 0) if row else 0
            avg_ms = round(float(row["avg_duration_ms"]), 3) if row and row["avg_duration_ms"] is not None else None
            return {
                "total_traces": int(t_row["total_traces"] or 0) if t_row else 0,
                "total_spans": total,
                "error_spans": errors,
                "avg_duration_ms": avg_ms,
                "components": comps,
            }
        with self._lock:
            items = list(self._spans)
        total = len(items)
        errors = sum(1 for s in items if s.status == "error")
        avg_ms = round(sum(s.duration_ms for s in items) / total, 3) if total else None
        components = sorted({s.component for s in items})
        return {
            "total_spans": total,
            "error_spans": errors,
            "avg_duration_ms": avg_ms,
            "components": components,
        }


_OPERATIONAL_TOOLS = frozenset({
    "run_shell", "open_or_focus", "desktop_execute", "vault_write_note",
    "code_with_antigravity", "antigravity_execute", "terminal_execute",
    "terminal_workspace", "terminal_sensitive", "system_health",
})


def derive_trace_semantics(trace_dict: dict[str, Any]) -> dict[str, Any]:
    """Derive 6 independent semantic states + comparability + deterministic diagnostics."""
    spans = trace_dict.get("spans") or []
    meta = trace_dict.get("metadata") or {}
    trace_status = str(trace_dict.get("status") or "running")
    verif_status = str(trace_dict.get("verification_status") or "not_applicable")
    channel = str(trace_dict.get("channel") or "unknown")
    origin = str(trace_dict.get("origin") or "")

    ctx_span = next((s for s in spans if s.get("name") == "orchestrator.context_retrieval"), None)
    offered_tools = list(((ctx_span or {}).get("attributes") or {}).get("offered_tools") or [])
    turn_span = next((s for s in spans if s.get("name") == "chat.turn"), None)
    turn_attrs = (turn_span or {}).get("attributes") or {}
    tools_used = list(turn_attrs.get("tools_used") or [])

    tool_spans = [s for s in spans if str(s.get("name") or "").startswith("tool.")]
    bg_spans = [s for s in spans if str(s.get("name") or "").startswith("background.")]
    has_guardian_block = any(s.get("name") == "guardian.blocked" for s in spans)
    has_guardian_req = bool(trace_dict.get("approval_id")) or any(
        s.get("name") == "guardian.approval_requested" for s in spans
    )
    has_guardian_approved = any(s.get("name") == "guardian.approved" for s in spans)
    has_guardian_rejected = any(
        s.get("name") in ("guardian.rejected", "guardian.revoked") for s in spans
    )

    offered_operational = [t for t in offered_tools if t in _OPERATIONAL_TOOLS]
    has_dunst = any(s.get("name") == "orchestrator.dunst" for s in spans)
    explicit_intent = str(meta.get("intent") or "").strip().lower()
    flow_type = _infer_flow_type(trace_dict, spans)
    non_conv_flows = {
        "document_import",
        "data_mutation",
        "research",
        "configuration",
        "autonomous",
        "background",
        "direct_operation",
    }
    has_executed_op = bool(
        tool_spans
        or bg_spans
        or has_guardian_req
        or has_guardian_block
        or trace_dict.get("task_id")
        or has_dunst
        or any(t.get("name") in _OPERATIONAL_TOOLS for t in tools_used)
    )
    if has_executed_op or explicit_intent == "operational":
        request_intent = "operational"
    elif flow_type in non_conv_flows and explicit_intent != "conversational":
        request_intent = flow_type
    elif offered_operational and explicit_intent != "conversational":
        request_intent = "indeterminate"
    else:
        request_intent = "conversational"
    is_operational = request_intent == "operational"
    is_non_conv = request_intent in non_conv_flows
    has_blocked_span = has_guardian_block or any(s.get("status") == "blocked" for s in spans)
    has_failed_span = trace_status == "failed" or any(s.get("status") == "error" for s in spans)

    if has_blocked_span or any((t.get("status") == "blocked") for t in tools_used):
        execution_state = "blocked"
        authorization_state = "blocked_policy"
    elif trace_status == "awaiting_approval" or (has_guardian_req and not has_guardian_approved and not has_guardian_rejected):
        execution_state = "awaiting_approval"
        authorization_state = "pending"
    elif has_guardian_rejected or trace_status == "cancelled":
        execution_state = "not_executed"
        authorization_state = "rejected" if has_guardian_rejected else "not_applicable"
    elif tool_spans or bg_spans or has_dunst or any(t.get("name") in _OPERATIONAL_TOOLS for t in tools_used):
        any_failed = (
            trace_status == "failed"
            or any(s.get("status") == "error" for s in tool_spans + bg_spans)
            or any(t.get("status") == "failed" for t in tools_used)
        )
        execution_state = "failed" if any_failed else "executed"
        authorization_state = "approved" if has_guardian_approved else "not_applicable"
    elif is_non_conv:
        if has_failed_span:
            execution_state = "failed"
        elif spans:
            execution_state = "executed"
        else:
            execution_state = "not_executed"
        authorization_state = "approved" if has_guardian_approved else "not_applicable"
    elif is_operational:
        execution_state = "not_executed_no_tool_call"
        authorization_state = "not_triggered"
    elif request_intent == "indeterminate":
        execution_state = "indeterminate"
        authorization_state = "not_applicable"
    else:
        execution_state = "not_applicable"
        authorization_state = "not_applicable"

    has_evidence = bool(
        trace_dict.get("evidences")
        or any((s.get("attributes") or {}).get("effect_verified") is True for s in spans)
        or verif_status == "verified"
    )
    has_output = bool(
        str(trace_dict.get("output_summary") or "").strip()
        or any(str((s.get("attributes") or {}).get("output_summary") or "").strip() for s in spans)
    )

    if trace_status == "incomplete":
        goal_outcome = "incomplete"
    elif not spans and trace_status == "running":
        goal_outcome = "indeterminate"
    elif trace_status == "cancelled":
        goal_outcome = "cancelled"
    elif execution_state == "awaiting_approval":
        goal_outcome = "pending"
    elif execution_state in ("blocked", "failed", "not_executed_no_tool_call", "not_executed") or trace_status == "failed":
        goal_outcome = "not_achieved"
    elif execution_state == "indeterminate":
        goal_outcome = "indeterminate"
    elif verif_status == "unverified":
        goal_outcome = "unverified"
    elif is_non_conv and not has_evidence:
        goal_outcome = "unverified"
    elif request_intent == "conversational" and trace_status == "completed" and not has_output and spans:
        goal_outcome = "unverified"
    else:
        goal_outcome = "achieved"

    diagnostics: list[str] = []
    if execution_state == "not_executed_no_tool_call":
        diagnostics.append(
            f"Solicitação operacional com ferramentas oferecidas ({', '.join(offered_operational)}), mas nenhuma chamada foi emitida; Guardian não foi acionado."
        )
    elif execution_state == "indeterminate":
        diagnostics.append(
            f"Ferramentas operacionais disponíveis ({', '.join(offered_operational)}), sem chamada de ferramenta nem marcação explícita de intenção operacional."
        )
    elif execution_state == "not_executed" and is_operational and trace_status == "completed":
        diagnostics.append(
            "Solicitação operacional finalizada apenas com resposta textual, sem execução de ferramenta."
        )
    if verif_status == "unverified":
        diagnostics.append(
            "Execução realizada sem confirmação independente do efeito."
        )
    if trace_status == "incomplete":
        diagnostics.append("Trace interrompido antes da conclusão normal.")

    model_used = turn_attrs.get("model") or meta.get("model_used")
    provider_used = None
    for s in spans:
        if s.get("name") in ("model.infer", "model.stream_infer"):
            rd = ((s.get("attributes") or {}).get("routing_decision") or {})
            if rd.get("provider_name"):
                provider_used = rd.get("provider_name")
            if not model_used and rd.get("model_name"):
                model_used = f"{rd.get('provider_name', '')}:{rd.get('model_name')}".lstrip(":")
            break

    is_test = bool(
        meta.get("is_test")
        or channel in ("test", "bench")
        or origin in ("test", "bench", "pytest")
        or "fake" in str(model_used or "").casefold()
    )

    return {
        "request_intent": request_intent,
        "processing_state": trace_status,
        "execution_state": execution_state,
        "authorization_state": authorization_state,
        "verification_state": verif_status,
        "goal_outcome": goal_outcome,
        "is_test": is_test,
        "comparability": {
            "app_commit": meta.get("app_commit") or _BUILD_INFO.get("app_commit"),
            "git_dirty": meta.get("git_dirty") if "git_dirty" in meta else _BUILD_INFO.get("git_dirty"),
            "runtime_version": meta.get("runtime_version") or _BUILD_INFO.get("runtime_version"),
            "execution_config": meta.get("execution_config"),
            "model": model_used,
            "provider": provider_used,
            "runtime": turn_attrs.get("runtime"),
            "channel": channel,
            "origin": origin,
            "is_test": is_test,
        },
        "diagnostics": diagnostics,
    }


def analyze_trace_stages(trace_dict: dict[str, Any]) -> list[dict[str, str]]:
    """Classify expected vs executed/missing/interrupted stages without fabricating spans."""
    channel = str(trace_dict.get("channel") or "unknown")
    trace_status = str(trace_dict.get("status") or "running")
    spans = trace_dict.get("spans") or []
    span_names = {str(s.get("name") or "") for s in spans}
    has_error = any(s.get("status") == "error" for s in spans)
    has_tool = any(n.startswith("tool.") for n in span_names)
    has_approval = bool(trace_dict.get("approval_id")) or "guardian.approval_requested" in span_names
    sem = trace_dict.get("semantics") or derive_trace_semantics(trace_dict)
    flow_type = _infer_flow_type(trace_dict, spans)
    is_operational = sem.get("request_intent") == "operational"
    is_non_conv = flow_type in (
        "document_import",
        "data_mutation",
        "research",
        "configuration",
        "autonomous",
        "background",
        "direct_operation",
    )
    def _has_prefix(prefixes: tuple[str, ...]) -> bool:
        return any(any(n == p or n.startswith(p) for p in prefixes) for n in span_names)

    def _status_for(present: bool, *, applicable: bool = True, interrupted_if_missing: bool = False) -> str:
        if present:
            return "executed"
        if interrupted_if_missing:
            return "interrupted"
        if not applicable:
            return "not_applicable"
        if trace_status == "incomplete":
            return "interrupted"
        return "expected_missing"

    is_voice = channel in ("immersion_voice", "wake_daemon", "voice")
    has_ctx = _has_prefix(("orchestrator.context_retrieval", "voice.context_retrieval"))
    has_infer = _has_prefix(("model.infer", "model.stream_infer", "voice.llm_stream"))
    ctx_applicable = (not is_non_conv and not _has_prefix(("orchestrator.dunst",))) or has_ctx
    infer_applicable = (not is_non_conv and not _has_prefix(("orchestrator.dunst", "voice.confidence_gate"))) or has_infer

    stages: list[dict[str, str]] = []
    if is_voice:
        stt_span = next((s for s in spans if s.get("name") in ("voice.stt", "wake.stt")), None)
        stt_attrs = (stt_span or {}).get("attributes") or {}
        stt_status = "executed" if stt_span else _status_for(False)
        if stt_span and stt_attrs.get("raw_text") is None and stt_attrs.get("confidence") is None:
            stt_status = "unavailable_data"
        stages.append({"stage": "stt", "label": "STT / Transcrição", "status": stt_status})

    stages.append({
        "stage": "context",
        "label": "Contexto / Roteamento",
        "status": _status_for(has_ctx, applicable=ctx_applicable),
    })
    stages.append({
        "stage": "inference",
        "label": "Inferência LLM",
        "status": _status_for(has_infer, applicable=infer_applicable),
    })
    if is_non_conv:
        op_executed = bool(spans) and trace_status != "incomplete"
        stages.append({
            "stage": "operation",
            "label": "Operação Direta",
            "status": _status_for(op_executed, applicable=True, interrupted_if_missing=trace_status == "incomplete"),
        })
    stages.append({
        "stage": "tool_execution",
        "label": "Execução de Ferramenta",
        "status": _status_for(has_tool, applicable=has_tool or has_approval or is_operational),
    })
    stages.append({
        "stage": "approval",
        "label": "Aprovação Guardian / Tasks",
        "status": (
            "executed"
            if "guardian.approved" in span_names or "guardian.rejected" in span_names or "guardian.revoked" in span_names
            else ("expected_missing" if has_approval and trace_status == "awaiting_approval" else (
                "executed" if has_approval else "not_applicable"
            ))
        ),
    })
    stages.append({
        "stage": "background",
        "label": "Execução em Background",
        "status": _status_for(
            _has_prefix(("background.",)),
            applicable=bool(trace_dict.get("task_id")) and trace_status != "awaiting_approval",
        ),
    })
    has_persist = _has_prefix(("chat.persist", "voice.persist", "wake.persist", "task.outcome_delivered")) or (
        flow_type in ("data_mutation", "document_import", "configuration")
        and any(bool((s.get("attributes") or {}).get("persisted")) for s in spans)
    )
    persist_applicable = (
        (not is_non_conv or flow_type in ("data_mutation", "document_import", "configuration"))
        and trace_status not in ("incomplete", "cancelled")
        and not has_error
    )
    stages.append({
        "stage": "persistence",
        "label": "Persistência",
        "status": _status_for(
            has_persist,
            applicable=persist_applicable,
            interrupted_if_missing=trace_status == "incomplete",
        ),
    })
    if is_voice:
        stages.append({
            "stage": "tts",
            "label": "Síntese & Áudio TTS",
            "status": _status_for(
                _has_prefix(("voice.tts", "wake.tts")),
                applicable=trace_status not in ("cancelled",),
                interrupted_if_missing=trace_status == "cancelled",
            ),
        })
    return stages
