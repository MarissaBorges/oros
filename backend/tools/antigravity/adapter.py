"""Independent, replaceable Antigravity CLI (agy) adapter with capability probing and session persistence."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Any, Iterator, Literal, Protocol, Sequence

from pydantic import Field, field_validator

from backend.cognition.tool_use import ToolRegistry
from backend.config.config_manager import ConfigManager
from backend.contracts.common import BaseContract, make_id, utc_now
from backend.contracts.tasks import Task
from backend.contracts.tools import ToolCallRequest
from backend.core.protocols import EvidenceStoreProtocol
from backend.runtime.background.cancellation_manager import (
    CancellationManager,
    CancellationToken,
)
from backend.security.execution_gateway import ExecutionGateway
from backend.tools.terminal.command_executor import (
    _read_bounded_stream,
    _terminate_process_group,
)

if TYPE_CHECKING:
    from backend.runtime.background.task_scheduler import BackgroundExecutionRuntime

_TOKEN_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/@-]{0,127}$")
_FLAG_RE = re.compile(r"(?<!\S)(--[a-z0-9][a-z0-9_-]*)")
_SUBCMD_RE = re.compile(r"^\s{2,}([a-z][a-z0-9-]+)\s{2,}")

_FORBIDDEN_FLAGS = frozenset(
    {
        "--dangerously-skip-permissions",
        "--remote-agent",
        "--remote-control",
    }
)
_ENV_ALLOW_PREFIXES = ("PATH", "HOME", "USER", "LOGNAME", "LANG", "LC_", "TERM", "COLORTERM", "XDG_", "DISPLAY", "WAYLAND_DISPLAY", "DBUS_SESSION_BUS_ADDRESS")


class AntigravityValidationError(ValueError):
    """Raised when an Antigravity CLI task fails capability or path policy checks."""


class AntigravityCapabilities(BaseContract):
    """Runtime-inspected capabilities of the installed ``agy`` CLI."""

    available: bool
    binary: str | None = None
    version: str = ""
    supported_modes: list[str] = Field(default_factory=list)
    supported_output_formats: list[str] = Field(default_factory=list)
    supported_efforts: list[str] = Field(default_factory=list)
    supports_print: bool = False
    supports_sandbox: bool = False
    supports_conversation_resume: bool = False
    supports_json_schema: bool = False
    supports_acp: bool = False
    discovered_flags: list[str] = Field(default_factory=list)
    discovered_subcommands: list[str] = Field(default_factory=list)
    probed_at: str = Field(default_factory=lambda: utc_now().isoformat())


class AntigravityTaskRequest(BaseContract):
    """Strict input contract for delegated Antigravity CLI execution."""

    prompt: str = Field(min_length=1, max_length=16000)
    project_dir: str = Field(min_length=1, max_length=1000)
    mode: Literal["plan", "accept-edits", "auto"] = "plan"
    output_format: Literal["json", "text", "stream-json"] = "json"
    conversation_id: str | None = Field(default=None, max_length=128)
    session_id: str | None = Field(default=None, max_length=128)
    model: str | None = Field(default=None, max_length=120)
    agent: str | None = Field(default=None, max_length=120)
    effort: Literal["low", "medium", "high", "xhigh", "max"] | None = None
    sandbox: bool = True
    disable_slash_commands: bool = False
    timeout_seconds: float = Field(default=120.0, gt=0.0, le=900.0)
    max_output_bytes: int = Field(default=131072, ge=512, le=524288)
    extra_dirs: list[str] = Field(default_factory=list, max_length=8)

    @field_validator("prompt")
    @classmethod
    def _validate_prompt(cls, value: str) -> str:
        clean = value.strip()
        if not clean:
            raise ValueError("Antigravity prompt cannot be empty")
        if "\x00" in clean:
            raise ValueError("Antigravity prompt cannot contain null bytes")
        return clean

    @field_validator("conversation_id", "session_id", "model", "agent")
    @classmethod
    def _validate_safe_identifier(cls, value: str | None) -> str | None:
        if value is None:
            return None
        clean = value.strip()
        if not clean:
            return None
        if clean.startswith("-") or not _TOKEN_RE.fullmatch(clean):
            raise ValueError(f"Invalid identifier value: '{value}'")
        return clean


class AntigravitySessionRecord(BaseContract):
    """Persistent session state tracked independently from CLI internals."""

    session_id: str
    conversation_id: str | None = None
    project_dir: str
    mode: str
    status: str
    pid: int | None = None
    task_id: str | None = None
    action_ref: str | None = None
    evidence_id: str | None = None
    last_prompt: str = ""
    last_exit_code: int | None = None
    log_path: str | None = None
    turns: int = 0
    created_at: str = Field(default_factory=lambda: utc_now().isoformat())
    updated_at: str = Field(default_factory=lambda: utc_now().isoformat())


class AntigravityExecutionResult(BaseContract):
    """Structured outcome returned by AntigravityAdapter."""

    ok: bool
    status: Literal[
        "completed",
        "failed",
        "timed_out",
        "cancelled",
        "blocked",
        "awaiting_approval",
    ]
    session_id: str | None = None
    conversation_id: str | None = None
    project_dir: str = ""
    mode: str = "plan"
    exit_code: int | None = None
    result_text: str = ""
    stdout: str = ""
    stderr: str = ""
    raw_json: dict[str, Any] | None = None
    stdout_truncated: bool = False
    stderr_truncated: bool = False
    duration_ms: float = 0.0
    pid: int | None = None
    log_path: str | None = None
    error: str | None = None
    command_preview: str = ""
    action_ref: str | None = None
    evidence_id: str | None = None
    approval_id: str | None = None
    requires_approval: bool = False


class ExternalAgentAdapter(Protocol):
    """Decoupled interface allowing Antigravity or another coding agent to be swapped."""

    def inspect_capabilities(self, *, force: bool = False) -> AntigravityCapabilities: ...

    def run_task(
        self,
        request: AntigravityTaskRequest,
        *,
        task_id: str | None = None,
        approval_id: str | None = None,
    ) -> AntigravityExecutionResult: ...

    def get_session(self, session_id: str) -> AntigravitySessionRecord | None: ...

    def list_sessions(self) -> list[AntigravitySessionRecord]: ...

    def cancel_session(self, session_id: str) -> bool: ...


def _atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def _parse_help_capabilities(help_text: str) -> tuple[list[str], list[str], dict[str, list[str]]]:
    flags = sorted(set(_FLAG_RE.findall(help_text)))
    subcommands: list[str] = []
    in_subcmds = False
    modes: list[str] = []
    formats: list[str] = []
    efforts: list[str] = []

    for line in help_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("Available subcommands:"):
            in_subcmds = True
            continue
        if in_subcmds:
            if not stripped:
                continue
            m = _SUBCMD_RE.match(line)
            if m:
                subcommands.append(m.group(1))
        if line.lstrip().startswith("--mode "):
            for candidate in ("plan", "accept-edits", "auto"):
                if candidate in line:
                    modes.append(candidate)
        if line.lstrip().startswith("--output-format "):
            for candidate in ("stream-json", "json", "text"):
                if candidate in line and candidate not in formats:
                    formats.append(candidate)
        if line.lstrip().startswith("--effort "):
            for candidate in ("low", "medium", "high", "xhigh", "max"):
                if candidate in line:
                    efforts.append(candidate)

    return flags, sorted(set(subcommands)), {
        "modes": modes,
        "formats": formats,
        "efforts": efforts,
    }


def _parse_agy_payload(stdout: str) -> tuple[str, str | None, dict[str, Any] | None]:
    raw = stdout.strip()
    parsed: dict[str, Any] | None = None
    if raw:
        try:
            candidate = json.loads(raw)
            if isinstance(candidate, dict):
                parsed = candidate
        except json.JSONDecodeError:
            for line in reversed(raw.splitlines()):
                s = line.strip()
                if s.startswith("{") and s.endswith("}"):
                    try:
                        candidate = json.loads(s)
                        if isinstance(candidate, dict):
                            parsed = candidate
                            break
                    except json.JSONDecodeError:
                        continue

    result_text = ""
    conversation_id: str | None = None
    if isinstance(parsed, dict):
        for key in ("result", "response", "text", "content", "message"):
            val = parsed.get(key)
            if isinstance(val, str) and val.strip():
                result_text = val.strip()
                break
        conv = parsed.get("conversation_id") or parsed.get("conversationId")
        if isinstance(conv, str) and conv.strip():
            conversation_id = conv.strip()
    if not result_text:
        result_text = raw[-16000:]
    return result_text, conversation_id, parsed


class AntigravityAdapter:
    """Controlled adapter encapsulating ``agy`` capability inspection, sessions, and ExecutionGateway dispatch."""

    def __init__(
        self,
        config_manager: ConfigManager,
        *,
        binary_path: str | None = None,
        sessions_dir: Path | str | None = None,
        tool_registry: ToolRegistry | None = None,
        execution_gateway: ExecutionGateway | None = None,
        evidences: EvidenceStoreProtocol | None = None,
        cancellation_manager: CancellationManager | None = None,
        background_runtime: "BackgroundExecutionRuntime | None" = None,
        capability_ttl_seconds: float = 300.0,
        max_concurrent: int = 2,
    ) -> None:
        self._config = config_manager
        self._binary_override = binary_path
        self._sessions_dir = Path(sessions_dir).expanduser().resolve() if sessions_dir else None
        self._tool_registry = tool_registry
        self._gateway = execution_gateway
        self._evidences = evidences
        self._cancellation_manager = cancellation_manager
        self._background_runtime = background_runtime
        self._cap_ttl = max(1.0, float(capability_ttl_seconds))
        self._semaphore = threading.Semaphore(max(1, max_concurrent))
        self._lock = threading.RLock()
        self._local = threading.local()
        self._cap_cache: tuple[float, AntigravityCapabilities] | None = None
        self._sessions: dict[str, AntigravitySessionRecord] = {}
        self._active_procs: dict[str, subprocess.Popen[bytes]] = {}
        if self._sessions_dir is not None:
            self._load_persisted_sessions()

    def attach_background_runtime(self, runtime: "BackgroundExecutionRuntime") -> None:
        self._background_runtime = runtime

    @contextmanager
    def bind_cancellation_token(self, token: CancellationToken | None) -> Iterator[None]:
        prev = getattr(self._local, "token", None)
        self._local.token = token
        try:
            yield
        finally:
            self._local.token = prev

    def _current_token(self, explicit: CancellationToken | None) -> CancellationToken | None:
        return explicit if explicit is not None else getattr(self._local, "token", None)

    def _sessions_file(self) -> Path | None:
        if self._sessions_dir is None:
            return None
        return self._sessions_dir / "sessions.json"

    def _load_persisted_sessions(self) -> None:
        path = self._sessions_file()
        if path is None or not path.is_file():
            return
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if not isinstance(raw, dict):
            return
        loaded: dict[str, AntigravitySessionRecord] = {}
        for sid, payload in raw.items():
            if isinstance(payload, dict):
                try:
                    loaded[sid] = AntigravitySessionRecord.model_validate(payload)
                except ValueError:
                    continue
        with self._lock:
            self._sessions = loaded

    def _save_persisted_sessions(self) -> None:
        path = self._sessions_file()
        if path is None:
            return
        with self._lock:
            serialized = {
                sid: rec.model_dump(mode="json") for sid, rec in self._sessions.items()
            }
        _atomic_write_text(
            path, json.dumps(serialized, indent=2, sort_keys=True, ensure_ascii=False)
        )

    def _upsert_session(self, record: AntigravitySessionRecord) -> AntigravitySessionRecord:
        with self._lock:
            self._sessions[record.session_id] = record
            self._save_persisted_sessions()
        return record

    def get_session(self, session_id: str) -> AntigravitySessionRecord | None:
        with self._lock:
            rec = self._sessions.get(session_id)
            return rec.model_copy(deep=True) if rec is not None else None

    def list_sessions(self) -> list[AntigravitySessionRecord]:
        with self._lock:
            items = [rec.model_copy(deep=True) for rec in self._sessions.values()]
        items.sort(key=lambda item: item.updated_at, reverse=True)
        return items

    def cancel_session(self, session_id: str) -> bool:
        with self._lock:
            proc = self._active_procs.get(session_id)
            rec = self._sessions.get(session_id)
        if proc is None:
            return False
        _terminate_process_group(proc)
        if rec is not None:
            self._upsert_session(
                rec.model_copy(
                    update={"status": "cancelled", "pid": None, "updated_at": utc_now().isoformat()}
                )
            )
        return True

    def _resolve_binary(self) -> str | None:
        if self._binary_override is not None:
            candidate = Path(self._binary_override).expanduser()
            if candidate.is_file() and os.access(candidate, os.X_OK):
                return str(candidate.resolve())
            return None
        return shutil.which("agy")

    def inspect_capabilities(self, *, force: bool = False) -> AntigravityCapabilities:
        """Probe ``agy --version`` and ``agy --help`` dynamically with caching."""
        now = time.monotonic()
        if not force:
            with self._lock:
                if self._cap_cache is not None and (now - self._cap_cache[0]) < self._cap_ttl:
                    return self._cap_cache[1].model_copy(deep=True)

        binary = self._resolve_binary()
        if binary is None:
            caps = AntigravityCapabilities(available=False, binary=None)
            with self._lock:
                self._cap_cache = (now, caps)
            return caps.model_copy(deep=True)

        env = self._build_env()
        version = ""
        help_text = ""
        try:
            ver_proc = subprocess.run(
                [binary, "--version"],
                shell=False,
                env=env,
                capture_output=True,
                text=True,
                timeout=5,
            )
            if ver_proc.returncode == 0:
                version = ver_proc.stdout.strip().splitlines()[0] if ver_proc.stdout.strip() else ""
        except (OSError, subprocess.TimeoutExpired):
            version = ""

        try:
            help_proc = subprocess.run(
                [binary, "--help"],
                shell=False,
                env=env,
                capture_output=True,
                text=True,
                timeout=5,
            )
            help_text = (help_proc.stdout or "") + "\n" + (help_proc.stderr or "")
        except (OSError, subprocess.TimeoutExpired):
            help_text = ""

        flags, subcommands, parsed = _parse_help_capabilities(help_text)
        flag_set = set(flags)
        caps = AntigravityCapabilities(
            available=True,
            binary=binary,
            version=version,
            supported_modes=parsed["modes"],
            supported_output_formats=parsed["formats"],
            supported_efforts=parsed["efforts"],
            supports_print=("--print" in flag_set),
            supports_sandbox=("--sandbox" in flag_set),
            supports_conversation_resume=("--conversation" in flag_set or "--resume" in flag_set),
            supports_json_schema=("--json-schema" in flag_set),
            supports_acp=("acp" in subcommands),
            discovered_flags=flags,
            discovered_subcommands=subcommands,
        )
        with self._lock:
            self._cap_cache = (now, caps)
        return caps.model_copy(deep=True)

    @staticmethod
    def _build_env() -> dict[str, str]:
        return {
            key: value
            for key, value in os.environ.items()
            if key.startswith(_ENV_ALLOW_PREFIXES)
        }

    def _allowed_dirs(self) -> list[Path]:
        perms = self._config.get().permissions
        raw = [*perms.allowed_project_dirs, *perms.allowed_shell_dirs]
        roots: list[Path] = []
        for item in raw:
            clean = str(item).strip()
            if clean:
                roots.append(Path(clean).expanduser().resolve(strict=False))
        if not roots:
            raise AntigravityValidationError("No allowed_project_dirs or allowed_shell_dirs configured")
        return roots

    def _resolve_allowed_dir(self, raw_dir: str, roots: list[Path], *, label: str) -> Path:
        try:
            resolved = Path(raw_dir).expanduser().resolve(strict=True)
        except OSError as exc:
            raise AntigravityValidationError(f"{label} does not exist: '{raw_dir}'") from exc
        if not resolved.is_dir():
            raise AntigravityValidationError(f"{label} is not a directory: '{raw_dir}'")
        if not any(resolved == r or resolved.is_relative_to(r) for r in roots):
            raise AntigravityValidationError(
                f"{label} '{resolved}' is outside allowed project/shell directories"
            )
        return resolved

    def validate_and_build_argv(
        self,
        request: AntigravityTaskRequest,
        *,
        allowed_modes: set[str] | None = None,
    ) -> tuple[list[str], Path, AntigravityCapabilities]:
        """Validate capabilities, directory confinement, and build a safe argv list."""
        if allowed_modes is not None and request.mode not in allowed_modes:
            raise AntigravityValidationError(
                f"Antigravity mode '{request.mode}' exceeds allowed tool modes {sorted(allowed_modes)}"
            )

        roots = self._allowed_dirs()
        resolved_project = self._resolve_allowed_dir(
            request.project_dir, roots, label="project_dir"
        )
        resolved_extra = [
            self._resolve_allowed_dir(item, roots, label="extra_dir")
            for item in request.extra_dirs
        ]

        caps = self.inspect_capabilities()
        if not caps.available or not caps.binary:
            raise AntigravityValidationError("Antigravity CLI (agy) binary is not available")
        if not caps.supports_print:
            raise AntigravityValidationError("Installed agy binary does not advertise --print support")
        if caps.supported_modes and request.mode not in caps.supported_modes:
            raise AntigravityValidationError(
                f"Mode '{request.mode}' is not supported by installed agy ({caps.supported_modes})"
            )
        if caps.supported_output_formats and request.output_format not in caps.supported_output_formats:
            raise AntigravityValidationError(
                f"Output format '{request.output_format}' is not supported ({caps.supported_output_formats})"
            )
        if request.sandbox and not caps.supports_sandbox:
            raise AntigravityValidationError("Installed agy binary does not support --sandbox")
        if request.conversation_id and not caps.supports_conversation_resume:
            raise AntigravityValidationError("Installed agy binary does not support --conversation resume")
        if request.effort and caps.supported_efforts and request.effort not in caps.supported_efforts:
            raise AntigravityValidationError(
                f"Effort '{request.effort}' is not supported by installed agy ({caps.supported_efforts})"
            )

        flag_set = set(caps.discovered_flags)
        timeout_arg = f"{max(1, int(round(request.timeout_seconds)))}s"
        argv: list[str] = [
            caps.binary,
            "--print",
            "--output-format",
            request.output_format,
            "--mode",
            request.mode,
            "--add-dir",
            str(resolved_project),
        ]
        if "--print-timeout" in flag_set:
            argv.extend(["--print-timeout", timeout_arg])
        for extra in resolved_extra:
            argv.extend(["--add-dir", str(extra)])
        if request.sandbox and "--sandbox" in flag_set:
            argv.append("--sandbox")
        if request.disable_slash_commands and "--disable-slash-commands" in flag_set:
            argv.append("--disable-slash-commands")
        if request.conversation_id:
            argv.extend(["--conversation", request.conversation_id])
        if request.model and "--model" in flag_set:
            argv.extend(["--model", request.model])
        if request.agent and "--agent" in flag_set:
            argv.extend(["--agent", request.agent])
        if request.effort and "--effort" in flag_set:
            argv.extend(["--effort", request.effort])
        argv.append(request.prompt)

        for forbidden in _FORBIDDEN_FLAGS:
            if forbidden in argv[:-1]:
                raise AntigravityValidationError(f"Forbidden flag detected: {forbidden}")
        return argv, resolved_project, caps

    def execute_direct(
        self,
        request: AntigravityTaskRequest,
        *,
        allowed_modes: set[str] | None = None,
        cancellation_token: CancellationToken | None = None,
        task_id: str | None = None,
    ) -> AntigravityExecutionResult:
        """Internal subprocess execution invoked by ExecutionGateway tool handlers."""
        session_id = request.session_id or make_id("agysess")
        prev = self.get_session(session_id)

        try:
            argv, resolved_project, _ = self.validate_and_build_argv(
                request, allowed_modes=allowed_modes
            )
        except AntigravityValidationError as exc:
            return AntigravityExecutionResult(
                ok=False,
                status="blocked",
                session_id=session_id,
                conversation_id=request.conversation_id,
                project_dir=request.project_dir,
                mode=request.mode,
                error=str(exc),
            )

        preview = " ".join(argv[:-1] + ["<prompt>"])
        log_file = (
            self._sessions_dir / f"{session_id}.log"
            if self._sessions_dir is not None
            else None
        )
        now_iso = utc_now().isoformat()
        running_rec = AntigravitySessionRecord(
            session_id=session_id,
            conversation_id=request.conversation_id or (prev.conversation_id if prev else None),
            project_dir=str(resolved_project),
            mode=request.mode,
            status="running",
            task_id=task_id,
            last_prompt=request.prompt[:500],
            log_path=str(log_file) if log_file else None,
            turns=(prev.turns if prev else 0),
            created_at=prev.created_at if prev else now_iso,
            updated_at=now_iso,
        )
        self._upsert_session(running_rec)

        token = self._current_token(cancellation_token)
        if token is not None and token.is_cancelled:
            self._upsert_session(
                running_rec.model_copy(update={"status": "cancelled", "updated_at": utc_now().isoformat()})
            )
            return AntigravityExecutionResult(
                ok=False,
                status="cancelled",
                session_id=session_id,
                conversation_id=running_rec.conversation_id,
                project_dir=str(resolved_project),
                mode=request.mode,
                exit_code=-15,
                log_path=str(log_file) if log_file else None,
                error=token.reason or "Antigravity task cancelled before start",
                command_preview=preview,
            )

        started = time.monotonic()
        with self._semaphore:
            if token is not None and token.is_cancelled:
                self._upsert_session(
                    running_rec.model_copy(
                        update={"status": "cancelled", "updated_at": utc_now().isoformat()}
                    )
                )
                return AntigravityExecutionResult(
                    ok=False,
                    status="cancelled",
                    session_id=session_id,
                    conversation_id=running_rec.conversation_id,
                    project_dir=str(resolved_project),
                    mode=request.mode,
                    exit_code=-15,
                    log_path=str(log_file) if log_file else None,
                    error=token.reason or "Antigravity task cancelled before launch",
                    command_preview=preview,
                )

            proc = subprocess.Popen(
                argv,
                shell=False,
                cwd=str(resolved_project),
                env=self._build_env(),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                start_new_session=True,
            )
            with self._lock:
                self._active_procs[session_id] = proc
            self._upsert_session(running_rec.model_copy(update={"pid": proc.pid}))

            assert proc.stdout is not None and proc.stderr is not None
            out_bucket: dict[str, Any] = {"data": b"", "truncated": False}
            err_bucket: dict[str, Any] = {"data": b"", "truncated": False}
            t_out = threading.Thread(
                target=_read_bounded_stream,
                args=(proc.stdout, request.max_output_bytes, out_bucket),
                daemon=True,
            )
            t_err = threading.Thread(
                target=_read_bounded_stream,
                args=(proc.stderr, request.max_output_bytes, err_bucket),
                daemon=True,
            )
            t_out.start()
            t_err.start()

            if token is not None:
                token.register_cleanup(lambda: _terminate_process_group(proc))

            deadline = started + float(request.timeout_seconds)
            timed_out = False
            cancelled = False
            try:
                while True:
                    rc = proc.poll()
                    if rc is not None:
                        break
                    if token is not None and token.is_cancelled:
                        cancelled = True
                        _terminate_process_group(proc)
                        break
                    if time.monotonic() >= deadline:
                        timed_out = True
                        _terminate_process_group(proc)
                        break
                    time.sleep(0.02)

                try:
                    proc.wait(timeout=1.0)
                except subprocess.TimeoutExpired:
                    _terminate_process_group(proc)
                    proc.wait(timeout=1.0)
                t_out.join(timeout=1.0)
                t_err.join(timeout=1.0)
            finally:
                with self._lock:
                    self._active_procs.pop(session_id, None)

        duration_ms = round((time.monotonic() - started) * 1000.0, 2)
        stdout_text = bytes(out_bucket.get("data", b"")).decode("utf-8", errors="replace")
        stderr_text = bytes(err_bucket.get("data", b"")).decode("utf-8", errors="replace")
        stdout_trunc = bool(out_bucket.get("truncated", False))
        stderr_trunc = bool(err_bucket.get("truncated", False))
        result_text, returned_conv_id, raw_json = _parse_agy_payload(stdout_text)
        effective_conv_id = returned_conv_id or running_rec.conversation_id

        if log_file is not None:
            log_file.parent.mkdir(parents=True, exist_ok=True)
            with log_file.open("a", encoding="utf-8") as fh:
                fh.write(
                    f"[{utc_now().isoformat()}] cmd={preview} rc={proc.returncode} "
                    f"timed_out={timed_out} cancelled={cancelled}\n"
                    f"--- STDOUT ---\n{stdout_text}\n--- STDERR ---\n{stderr_text}\n"
                )

        if cancelled:
            final_status: Literal[
                "completed", "failed", "timed_out", "cancelled", "blocked", "awaiting_approval"
            ] = "cancelled"
            ok = False
            final_rc = -15
            err_msg: str | None = token.reason if token and token.reason else "Antigravity CLI cancelled"
        elif timed_out:
            final_status = "timed_out"
            ok = False
            final_rc = -1
            err_msg = f"Antigravity CLI timed out after {request.timeout_seconds}s"
        else:
            final_rc = int(proc.returncode if proc.returncode is not None else -1)
            ok = final_rc == 0
            final_status = "completed" if ok else "failed"
            err_msg = None if ok else (stderr_text.strip() or f"Antigravity CLI exited with code {final_rc}")

        self._upsert_session(
            running_rec.model_copy(
                update={
                    "conversation_id": effective_conv_id,
                    "status": final_status,
                    "pid": None,
                    "last_exit_code": final_rc,
                    "turns": running_rec.turns + 1,
                    "updated_at": utc_now().isoformat(),
                }
            )
        )
        return AntigravityExecutionResult(
            ok=ok,
            status=final_status,
            session_id=session_id,
            conversation_id=effective_conv_id,
            project_dir=str(resolved_project),
            mode=request.mode,
            exit_code=final_rc,
            result_text=result_text,
            stdout=stdout_text,
            stderr=stderr_text,
            raw_json=raw_json,
            stdout_truncated=stdout_trunc,
            stderr_truncated=stderr_trunc,
            duration_ms=duration_ms,
            pid=proc.pid,
            log_path=str(log_file) if log_file else None,
            error=err_msg,
            command_preview=preview,
        )

    def _require_gateway(self) -> ExecutionGateway:
        if self._tool_registry is not None:
            gw = getattr(self._tool_registry, "_gateway", None)
            if gw is None:
                raise RuntimeError(
                    "AntigravityAdapter requires an ExecutionGateway-backed ToolRegistry"
                )
            return gw
        if self._gateway is not None:
            return self._gateway
        raise RuntimeError("AntigravityAdapter requires an ExecutionGateway")

    def run_task(
        self,
        request: AntigravityTaskRequest,
        *,
        task_id: str | None = None,
        approval_id: str | None = None,
        tool_override: str | None = None,
    ) -> AntigravityExecutionResult:
        """Route an Antigravity delegation strictly through ExecutionGateway with Evidence."""
        gateway = self._require_gateway()
        resolved_task = (task_id or "").strip() or make_id("agytask")
        selected_tool = tool_override or (
            "antigravity_plan" if request.mode == "plan" else "antigravity_execute"
        )
        allowed_modes = {"plan"} if selected_tool == "antigravity_plan" else {"plan", "accept-edits", "auto"}

        try:
            self.validate_and_build_argv(request, allowed_modes=allowed_modes)
        except AntigravityValidationError as exc:
            rejected = gateway.record_rejected_call(
                call_id=make_id("call"),
                tool_name=selected_tool,
                task_id=resolved_task,
                reason=str(exc),
                specialist="antigravity",
            )
            return AntigravityExecutionResult(
                ok=False,
                status="blocked",
                session_id=request.session_id,
                conversation_id=request.conversation_id,
                project_dir=request.project_dir,
                mode=request.mode,
                error=str(exc),
                action_ref=rejected.action_ref,
            )

        payload_args = request.model_dump(exclude_none=True)
        call_req = ToolCallRequest(
            call_id=make_id("call"),
            tool_name=selected_tool,
            arguments=payload_args,
            specialist="antigravity",
            task_id=resolved_task,
            approval_id=approval_id,
        )
        if self._tool_registry is not None:
            obs = self._tool_registry.execute(
                call_req,
                allowed_names={selected_tool},
                task_id=resolved_task,
                approval_id=approval_id,
                specialist="antigravity",
            )
            gw_status = obs.status
            raw_result = obs.result
            error = obs.error
            action_ref = obs.action_ref
            out_approval_id = obs.approval_id
            evidence_id = obs.evidence_id
        else:
            gw_out = gateway.execute_tool_request(call_req)
            gw_status = gw_out.status.value
            raw_result = gw_out.result
            error = gw_out.error
            action_ref = gw_out.action_ref
            out_approval_id = gw_out.approval_id
            evidence_id = gw_out.evidence_id

        decoded: dict[str, Any] | None = None
        if isinstance(raw_result, dict):
            decoded = raw_result
        elif isinstance(raw_result, str) and raw_result.strip():
            try:
                cand = json.loads(raw_result)
                if isinstance(cand, dict):
                    decoded = cand
            except json.JSONDecodeError:
                pass
        if decoded is None and evidence_id and self._evidences is not None:
            ev = self._evidences.get(evidence_id)
            if ev is not None and ev.observed_result:
                try:
                    cand = json.loads(ev.observed_result)
                    if isinstance(cand, dict):
                        decoded = cand
                except json.JSONDecodeError:
                    pass

        if decoded is not None:
            res = AntigravityExecutionResult.model_validate(
                {
                    **decoded,
                    "action_ref": action_ref,
                    "evidence_id": evidence_id,
                    "approval_id": out_approval_id,
                    "requires_approval": (gw_status == "awaiting_approval"),
                }
            )
            if res.session_id:
                rec = self.get_session(res.session_id)
                if rec is not None:
                    self._upsert_session(
                        rec.model_copy(
                            update={"action_ref": action_ref, "evidence_id": evidence_id}
                        )
                    )
            return res

        return AntigravityExecutionResult(
            ok=False,
            status=(
                "awaiting_approval"
                if gw_status == "awaiting_approval"
                else ("blocked" if gw_status == "blocked" else "failed")
            ),
            session_id=request.session_id,
            conversation_id=request.conversation_id,
            project_dir=request.project_dir,
            mode=request.mode,
            error=error,
            action_ref=action_ref,
            evidence_id=evidence_id,
            approval_id=out_approval_id,
            requires_approval=(gw_status == "awaiting_approval"),
        )

    def submit_background_task(
        self,
        request: AntigravityTaskRequest,
        *,
        approval_id: str | None = None,
        conversation_session_id: str | None = None,
        priority: int = 3,
    ) -> Task:
        """Schedule an Antigravity CLI task on BackgroundExecutionRuntime."""
        if self._background_runtime is None:
            raise RuntimeError("BackgroundExecutionRuntime is not attached to AntigravityAdapter")
        task = Task(
            description=f"Antigravity ({request.mode}): {request.prompt[:120]}",
            origin="tools.antigravity_adapter",
            priority=priority,
            session_id=conversation_session_id,
        )
        queued, _ = self._background_runtime.submit_task(
            task,
            handler_name="antigravity_task",
            handler_args={
                "request": request.model_dump(exclude_none=True),
                "approval_id": approval_id,
            },
            recoverable=True,
            idempotent=True,
            pausable=True,
        )
        return queued
