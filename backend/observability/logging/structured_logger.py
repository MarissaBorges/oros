"""Thread-safe structured JSONL logging with correlation and secret redaction."""

from __future__ import annotations

import json
import logging
import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_LEVEL_ORDER = {
    "DEBUG": 10,
    "INFO": 20,
    "WARNING": 30,
    "ERROR": 40,
}

_SENSITIVE_KEY_TOKENS = (
    "api_key",
    "secret",
    "password",
    "token",
    "authorization",
    "auth_header",
    "private_key",
    "client_secret",
)

_INLINE_SECRET_RE = re.compile(
    r"(?i)("
    r"Bearer\s+[A-Za-z0-9._~+/=-]{8,}"
    r"|Basic\s+[A-Za-z0-9+/=]{8,}"
    r"|sk-[A-Za-z0-9_-]{12,}"
    r"|gsk_[A-Za-z0-9_-]{12,}"
    r"|AIza[0-9A-Za-z_-]{16,}"
    r"|ghp_[A-Za-z0-9]{16,}"
    r"|xox[baprs]-[A-Za-z0-9-]{12,}"
    r")"
)
_INLINE_KV_SECRET_RE = re.compile(
    r"(?i)\b(api_key|token|secret|password|authorization)\s*([=:])\s*([^\s,;\"']{6,})"
)


_SAFE_TOKEN_COUNT_KEYS = frozenset({
    "prompt_tokens",
    "completion_tokens",
    "total_tokens",
    "cached_input_tokens",
    "max_tokens",
    "tokens_per_second",
    "token_count",
})


def _redact_string(text: str) -> str:
    masked = _INLINE_SECRET_RE.sub("[REDACTED]", text)
    return _INLINE_KV_SECRET_RE.sub(r"\1\2[REDACTED]", masked)


def _redact_value(key: str, value: Any) -> Any:
    lowered = key.casefold()
    if lowered not in _SAFE_TOKEN_COUNT_KEYS and any(tok in lowered for tok in _SENSITIVE_KEY_TOKENS):
        return "[REDACTED]"
    return _redact_obj(value)


def _redact_obj(obj: Any) -> Any:
    if isinstance(obj, str):
        return _redact_string(obj)
    if isinstance(obj, dict):
        return {str(k): _redact_value(str(k), v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_redact_obj(item) for item in obj]
    if isinstance(obj, tuple):
        return [_redact_obj(item) for item in obj]
    return obj


class StructuredLogger:
    """JSONL structured logger for O.R.O.S. operational observability (FND-06)."""

    def __init__(
        self,
        log_dir: Path,
        *,
        component: str = "oros",
        filename_prefix: str = "oros",
        level: str = "INFO",
        default_context: dict[str, Any] | None = None,
        _lock: threading.Lock | None = None,
    ) -> None:
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.component = component
        self.filename_prefix = filename_prefix
        norm_level = level.upper()
        if norm_level not in _LEVEL_ORDER:
            raise ValueError(f"Unsupported log level: {level}")
        self.level = norm_level
        self._default_context = dict(default_context or {})
        self._lock = _lock or threading.Lock()
        self._py_logger = logging.getLogger(f"oros.{component}")

    def _current_file(self, dt: datetime) -> Path:
        stamp = dt.strftime("%Y%m%d")
        return self.log_dir / f"{self.filename_prefix}-{stamp}.jsonl"

    def with_context(self, **context: Any) -> "StructuredLogger":
        merged = dict(self._default_context)
        merged.update({k: v for k, v in context.items() if v is not None})
        component = str(merged.pop("component", self.component))
        return StructuredLogger(
            self.log_dir,
            component=component,
            filename_prefix=self.filename_prefix,
            level=self.level,
            default_context=merged,
            _lock=self._lock,
        )

    def log(
        self,
        level: str,
        event: str,
        message: str,
        *,
        data: dict[str, Any] | None = None,
        correlation_id: str | None = None,
        task_id: str | None = None,
        session_id: str | None = None,
    ) -> dict[str, Any] | None:
        norm_level = level.upper()
        if norm_level not in _LEVEL_ORDER:
            raise ValueError(f"Unsupported log level: {level}")
        if _LEVEL_ORDER[norm_level] < _LEVEL_ORDER[self.level]:
            return None

        now = datetime.now(timezone.utc)
        record: dict[str, Any] = {
            "timestamp": now.isoformat(),
            "level": norm_level,
            "component": self.component,
            "event": event,
            "message": message,
            "correlation_id": correlation_id or self._default_context.get("correlation_id"),
            "task_id": task_id or self._default_context.get("task_id"),
            "session_id": session_id or self._default_context.get("session_id"),
            "data": _redact_obj(data or {}),
        }
        extra_ctx = {
            k: v
            for k, v in self._default_context.items()
            if k not in ("correlation_id", "task_id", "session_id")
        }
        if extra_ctx:
            record["context"] = _redact_obj(extra_ctx)

        line = json.dumps(record, ensure_ascii=False, default=str)
        target_file = self._current_file(now)
        with self._lock:
            target_file.parent.mkdir(parents=True, exist_ok=True)
            with target_file.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")

        self._py_logger.log(_LEVEL_ORDER[norm_level], "%s %s", event, message)
        return record

    def debug(self, event: str, message: str, **kwargs: Any) -> dict[str, Any] | None:
        return self.log("DEBUG", event, message, **kwargs)

    def info(self, event: str, message: str, **kwargs: Any) -> dict[str, Any] | None:
        return self.log("INFO", event, message, **kwargs)

    def warning(self, event: str, message: str, **kwargs: Any) -> dict[str, Any] | None:
        return self.log("WARNING", event, message, **kwargs)

    def error(self, event: str, message: str, **kwargs: Any) -> dict[str, Any] | None:
        return self.log("ERROR", event, message, **kwargs)

    def read_recent(self, limit: int = 100) -> list[dict[str, Any]]:
        """Read the most recent structured JSONL log entries across rotated daily files."""
        bounded = max(1, min(int(limit), 2000))
        files = sorted(self.log_dir.glob(f"{self.filename_prefix}-*.jsonl"))
        records: list[dict[str, Any]] = []
        with self._lock:
            for path in reversed(files):
                try:
                    lines = path.read_text(encoding="utf-8").splitlines()
                except OSError:
                    continue
                for raw_line in reversed(lines):
                    if not raw_line.strip():
                        continue
                    try:
                        records.append(json.loads(raw_line))
                    except json.JSONDecodeError:
                        continue
                    if len(records) >= bounded:
                        return list(reversed(records))
        return list(reversed(records))
