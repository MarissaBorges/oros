"""Thread-safe execution span tracing with JSONL persistence and secret redaction."""

from __future__ import annotations

import json
import threading
import time
import uuid
from collections import deque
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from backend.observability.logging.structured_logger import StructuredLogger, _redact_obj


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


class ExecutionTracer:
    """Capture bounded in-memory and daily JSONL execution spans."""

    def __init__(
        self,
        *,
        log_dir: Path | None = None,
        logger: StructuredLogger | None = None,
        max_spans: int = 2000,
    ) -> None:
        self.log_dir = Path(log_dir) if log_dir is not None else None
        if self.log_dir is not None:
            self.log_dir.mkdir(parents=True, exist_ok=True)
        self._logger = logger
        self._spans: deque[TraceSpan] = deque(maxlen=max(1, max_spans))
        self._lock = threading.Lock()

    def _persist_span(self, span: TraceSpan) -> None:
        if self.log_dir is None:
            return
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
        target = self.log_dir / f"traces-{stamp}.jsonl"
        line = json.dumps(asdict(span), ensure_ascii=False, default=str)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")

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
        correlation_id: str | None = None,
        attributes: dict[str, Any] | None = None,
    ) -> Iterator[dict[str, Any]]:
        span_id = uuid.uuid4().hex[:16]
        resolved_trace = trace_id or uuid.uuid4().hex
        ctx: dict[str, Any] = {
            "span_id": span_id,
            "trace_id": resolved_trace,
            "attributes": dict(attributes or {}),
        }
        started_dt = datetime.now(timezone.utc)
        start_perf = time.perf_counter()
        status = "ok"
        error_msg: str | None = None
        try:
            yield ctx
        except Exception as exc:
            status = "error"
            error_msg = str(exc)
            raise
        finally:
            duration_ms = round((time.perf_counter() - start_perf) * 1000.0, 3)
            ended_dt = datetime.now(timezone.utc)
            redacted = _redact_obj(dict(ctx.get("attributes") or {}))
            record = TraceSpan(
                span_id=span_id,
                trace_id=resolved_trace,
                parent_span_id=parent_span_id,
                name=name,
                component=component,
                status=status,
                started_at=started_dt.isoformat(),
                ended_at=ended_dt.isoformat(),
                duration_ms=duration_ms,
                task_id=task_id,
                session_id=session_id,
                correlation_id=correlation_id,
                attributes=redacted,
                error=error_msg,
            )
            with self._lock:
                self._spans.append(record)
                self._persist_span(record)
            if self._logger is not None:
                self._logger.debug(
                    "trace.span",
                    f"Span {component}.{name} ({status})",
                    data={"span_id": span_id, "duration_ms": duration_ms, "status": status},
                    correlation_id=correlation_id,
                    task_id=task_id,
                    session_id=session_id,
                )

    def list_spans(
        self,
        *,
        trace_id: str | None = None,
        task_id: str | None = None,
        correlation_id: str | None = None,
        component: str | None = None,
        limit: int = 200,
    ) -> list[TraceSpan]:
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
