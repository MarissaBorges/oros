"""Policy-validated, bounded, cancellable subprocess command executor (OROS-F25)."""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, Literal

from pydantic import Field, field_validator

from backend.config.config_manager import ConfigManager
from backend.contracts.common import BaseContract
from backend.contracts.policies import PermissionLevel
from backend.runtime.background.cancellation_manager import CancellationManager, CancellationToken
from backend.security.command_policy import (
    FIND_BLOCKED_FLAGS as _FIND_BLOCKED_FLAGS,
    GIT_BLOCKED_FLAGS as _GIT_BLOCKED_FLAGS,
    GIT_READ_SUBCOMMANDS as _GIT_READ_SUBCOMMANDS,
    GIT_WRITE_SUBCOMMANDS as _GIT_WRITE_SUBCOMMANDS,
    P0_READ_COMMANDS as _P0_READ_COMMANDS,
    P1_WORKSPACE_COMMANDS as _P1_WORKSPACE_COMMANDS,
    P2_SHELL_COMMANDS as _P2_SHELL_COMMANDS,
    P3_DELETE_COMMANDS as _P3_DELETE_COMMANDS,
    PYTHON_ALLOWLISTED_MODULES as _PYTHON_SAFE_MODULES,
    READ_EXEC_BLOCKED_FLAGS as _READ_EXEC_BLOCKED_FLAGS,
    SHELL_METACHAR_TOKENS as _SHELL_METACHAR_TOKENS,
    match_command_rule,
)

_CMD_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$")
_SAFE_ENV_KEYS = ("PATH", "HOME", "USER", "LANG", "LC_ALL", "TERM", "VIRTUAL_ENV")


class CommandValidationError(ValueError):
    """Raised when a terminal command violates allowlist, directory, or argument safety rules."""


class CommandRequest(BaseContract):
    """Strict validated specification for a controlled terminal invocation."""

    command: str = Field(min_length=1, max_length=64)
    args: list[str] = Field(default_factory=list, max_length=64)
    working_dir: str | None = Field(default=None, max_length=1000)
    timeout_seconds: float = Field(default=30.0, gt=0.0, le=300.0)
    max_output_bytes: int = Field(default=65536, ge=256, le=262144)

    @field_validator("command")
    @classmethod
    def _validate_command_token(cls, value: str) -> str:
        clean = value.strip()
        if not _CMD_RE.fullmatch(clean):
            raise ValueError(
                "Command must be a plain executable name without paths, spaces, or shell operators"
            )
        return clean

    @field_validator("args")
    @classmethod
    def _validate_args_clean(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for item in value:
            if not isinstance(item, str):
                raise ValueError("All command arguments must be strings")
            if "\x00" in item or "\n" in item or "\r" in item:
                raise ValueError("Command arguments cannot contain null bytes or newlines")
            cleaned.append(item)
        return cleaned


@dataclass(frozen=True)
class CommandClassification:
    """Resolved security classification and ExecutionGateway target tool."""

    executable: str
    domain: str
    permission: PermissionLevel
    tool_name: str
    reason: str
    resolved_working_dir: Path


class CommandExecutionResult(BaseContract):
    """Structured audited outcome produced by CommandExecutor."""

    ok: bool
    status: Literal["completed", "failed", "timed_out", "cancelled", "blocked"]
    command: str
    args: list[str] = Field(default_factory=list)
    working_dir: str = ""
    exit_code: int = -1
    stdout: str = ""
    stderr: str = ""
    stdout_truncated: bool = False
    stderr_truncated: bool = False
    duration_ms: float = 0.0
    pid: int | None = None
    error: str | None = None
    command_sha256: str = ""


def _read_bounded_stream(
    pipe: Any,
    max_bytes: int,
    bucket: dict[str, Any],
) -> None:
    """Drain a subprocess pipe keeping at most ``max_bytes`` in memory."""
    collected = bytearray()
    truncated = False
    try:
        while True:
            chunk = pipe.read(4096)
            if not chunk:
                break
            remaining = max_bytes - len(collected)
            if remaining > 0:
                collected.extend(chunk[:remaining])
            if len(chunk) > max(remaining, 0):
                truncated = True
    finally:
        try:
            pipe.close()
        except OSError:
            pass
    bucket["data"] = bytes(collected)
    bucket["truncated"] = truncated


def _terminate_process_group(proc: subprocess.Popen[bytes]) -> None:
    """Terminate an entire child session group cleanly (SIGTERM -> SIGKILL)."""
    if proc.poll() is not None:
        return
    try:
        pgid = os.getpgid(proc.pid)
        os.killpg(pgid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError, OSError):
        try:
            proc.terminate()
        except OSError:
            return
    deadline = time.monotonic() + 0.35
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            return
        time.sleep(0.02)
    try:
        pgid = os.getpgid(proc.pid)
        os.killpg(pgid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError, OSError):
        try:
            proc.kill()
        except OSError:
            pass


class CommandExecutor:
    """Allowlisted, bounded, cancellable terminal executor without shell=True."""

    def __init__(
        self,
        config_manager: ConfigManager,
        *,
        cancellation_manager: CancellationManager | None = None,
        max_concurrent: int = 4,
    ) -> None:
        self._config = config_manager
        self._cancellation_manager = cancellation_manager
        self._semaphore = threading.Semaphore(max(1, max_concurrent))
        self._local = threading.local()

    @contextmanager
    def bind_cancellation_token(self, token: CancellationToken | None) -> Iterator[None]:
        """Bind a task CancellationToken to the current thread for ExecutionGateway calls."""
        previous = getattr(self._local, "token", None)
        self._local.token = token
        try:
            yield
        finally:
            self._local.token = previous

    def _current_token(self, explicit: CancellationToken | None) -> CancellationToken | None:
        if explicit is not None:
            return explicit
        return getattr(self._local, "token", None)

    def _allowed_roots(self) -> list[Path]:
        raw_dirs = self._config.get().permissions.allowed_shell_dirs
        roots: list[Path] = []
        for entry in raw_dirs:
            text = str(entry).strip()
            if not text:
                continue
            roots.append(Path(text).expanduser().resolve(strict=False))
        if not roots:
            raise CommandValidationError("No allowed_shell_dirs configured")
        return roots

    @staticmethod
    def _is_within_roots(path: Path, roots: list[Path]) -> bool:
        return any(path == root or path.is_relative_to(root) for root in roots)

    def _resolve_working_dir(self, requested: str | None, roots: list[Path]) -> Path:
        if requested is not None and requested.strip():
            raw_path = Path(requested.strip()).expanduser()
            try:
                resolved = raw_path.resolve(strict=True)
            except OSError as exc:
                raise CommandValidationError(
                    f"Working directory does not exist: {requested}"
                ) from exc
            if not resolved.is_dir():
                raise CommandValidationError(f"Working directory is not a directory: {requested}")
            if not self._is_within_roots(resolved, roots):
                raise CommandValidationError(
                    f"Working directory '{resolved}' is outside allowed_shell_dirs"
                )
            return resolved

        for root in roots:
            if root.is_dir():
                return root
        raise CommandValidationError("No existing directory available in allowed_shell_dirs")

    def _check_blocked_patterns(self, command: str, args: list[str]) -> None:
        patterns = self._config.get().permissions.blocked_shell_patterns
        combined = f"{command} {' '.join(args)}".strip()
        targets = [combined, *args]
        for pattern in patterns:
            pat = str(pattern).strip()
            if not pat:
                continue
            folded_pat = pat.casefold()
            for item in targets:
                if folded_pat in item.casefold():
                    raise CommandValidationError(f"Blocked dangerous command pattern: '{pat}'")

    @staticmethod
    def _check_shell_metachars(args: list[str], *, skip_indices: set[int] = frozenset()) -> None:
        for idx, arg in enumerate(args):
            if idx in skip_indices:
                continue
            for token in _SHELL_METACHAR_TOKENS:
                if token in arg:
                    raise CommandValidationError(
                        f"Blocked shell chaining or injection token '{token}' in argument"
                    )

    def _validate_path_token(
        self,
        token: str,
        *,
        cwd: Path,
        roots: list[Path],
        forbid_root_target: bool = False,
    ) -> Path:
        if token == "~" or token.startswith("~/"):
            candidate = Path(token).expanduser()
        elif token.startswith("/"):
            candidate = Path(token)
        else:
            candidate = cwd / token
        resolved = candidate.resolve(strict=False)
        if not self._is_within_roots(resolved, roots):
            raise CommandValidationError(
                f"Path argument '{token}' resolves to '{resolved}', outside allowed_shell_dirs"
            )
        if forbid_root_target and resolved in roots:
            raise CommandValidationError(
                f"Destructive operation cannot target allowed root directory '{resolved}'"
            )
        return resolved

    def _validate_argument_paths(
        self,
        command: str,
        args: list[str],
        *,
        cwd: Path,
        roots: list[Path],
        skip_indices: set[int] = frozenset(),
    ) -> None:
        forbid_root = command == "rm"
        for idx, arg in enumerate(args):
            if idx in skip_indices or not arg:
                continue
            if arg.startswith("-"):
                if "=" in arg:
                    _, val = arg.split("=", 1)
                    if val and (
                        val.startswith(("/", "~", "./", "../"))
                        or ".." in Path(val).parts
                        or (cwd / val).exists()
                        or (cwd / val).is_symlink()
                    ):
                        self._validate_path_token(
                            val, cwd=cwd, roots=roots, forbid_root_target=forbid_root
                        )
                continue

            parts = Path(arg).parts
            looks_like_path = (
                arg.startswith(("/", "~", "./", "../"))
                or "/" in arg
                or "\\" in arg
                or ".." in parts
                or arg in {".", ".."}
            )
            disk_candidate = cwd / arg
            if looks_like_path or disk_candidate.exists() or disk_candidate.is_symlink():
                self._validate_path_token(
                    arg, cwd=cwd, roots=roots, forbid_root_target=forbid_root
                )

        if forbid_root:
            non_flag_targets = [arg for arg in args if arg and not arg.startswith("-")]
            if not non_flag_targets:
                raise CommandValidationError("rm requires at least one explicit path target")

    def classify_and_validate(self, request: CommandRequest) -> CommandClassification:
        """Validate allowlist, directory confinement, arguments, and permission tier."""
        roots = self._allowed_roots()
        cwd = self._resolve_working_dir(request.working_dir, roots)
        cmd = request.command
        args = list(request.args)

        self._check_blocked_patterns(cmd, args)

        python_code_indices: set[int] = set()
        if cmd in {"python", "python3"} and "-c" in args:
            c_idx = args.index("-c")
            if c_idx + 1 >= len(args):
                raise CommandValidationError(f"{cmd} -c requires an inline code string")
            python_code_indices.add(c_idx + 1)

        self._check_shell_metachars(args, skip_indices=python_code_indices)
        self._validate_argument_paths(
            cmd, args, cwd=cwd, roots=roots, skip_indices=python_code_indices
        )

        if cmd == "find":
            for arg in args:
                flag_head = arg.split("=", 1)[0]
                if flag_head in _FIND_BLOCKED_FLAGS:
                    raise CommandValidationError(f"Blocked dangerous find flag: '{flag_head}'")

        if cmd in _READ_EXEC_BLOCKED_FLAGS and _READ_EXEC_BLOCKED_FLAGS[cmd]:
            blocked_flags = _READ_EXEC_BLOCKED_FLAGS[cmd]
            for arg in args:
                flag_head = arg.split("=", 1)[0].casefold()
                if flag_head in blocked_flags:
                    raise CommandValidationError(f"Blocked dangerous {cmd} flag: '{flag_head}'")

        matched_rule, matched_mode = match_command_rule(
            cmd, args, str(cwd), self._config.get().permissions.command_rules
        )
        if matched_mode == "blocked":
            rule_id = getattr(matched_rule, "id", "blocked")
            raise CommandValidationError(f"Command blocked by Guard rule '{rule_id}'")

        if cmd in _P0_READ_COMMANDS:
            return CommandClassification(
                executable=cmd,
                domain="diagnostics",
                permission=PermissionLevel.P0,
                tool_name="terminal_read",
                reason="Read-only/diagnostic allowlisted command",
                resolved_working_dir=cwd,
            )

        if cmd in _P1_WORKSPACE_COMMANDS:
            return CommandClassification(
                executable=cmd,
                domain="terminal_workspace",
                permission=PermissionLevel.P1,
                tool_name="terminal_workspace",
                reason="Workspace modification command within allowed_shell_dirs",
                resolved_working_dir=cwd,
            )

        if cmd in _P2_SHELL_COMMANDS:
            return CommandClassification(
                executable=cmd,
                domain="shell",
                permission=PermissionLevel.P2,
                tool_name="terminal_execute",
                reason="Mutating workspace command requiring P2 shell policy",
                resolved_working_dir=cwd,
            )

        if cmd in _P3_DELETE_COMMANDS:
            return CommandClassification(
                executable=cmd,
                domain="files_delete",
                permission=PermissionLevel.P3,
                tool_name="terminal_sensitive",
                reason="Destructive file deletion requiring P3 explicit approval",
                resolved_working_dir=cwd,
            )

        if cmd == "git":
            return self._classify_git(args, cwd)

        if cmd in {"python", "python3"}:
            return self._classify_python(cmd, args, cwd, roots)

        if cmd == "uv":
            return self._classify_uv(args, cwd)

        raise CommandValidationError(
            f"Command '{cmd}' is not in the O.R.O.S. terminal allowlist (blocked P4)"
        )

    @staticmethod
    def _classify_git(args: list[str], cwd: Path) -> CommandClassification:
        subcommand: str | None = None
        for arg in args:
            flag_head = arg.split("=", 1)[0]
            if flag_head in _GIT_BLOCKED_FLAGS or (subcommand is None and arg.startswith("-c")):
                raise CommandValidationError(f"Blocked dangerous git flag: '{flag_head}'")
            if subcommand is None and not arg.startswith("-"):
                subcommand = arg
        if subcommand is None:
            if "--version" in args or "-v" in args:
                return CommandClassification(
                    executable="git",
                    domain="diagnostics",
                    permission=PermissionLevel.P0,
                    tool_name="terminal_read",
                    reason="git version check",
                    resolved_working_dir=cwd,
                )
            raise CommandValidationError("git requires an allowlisted subcommand")
        if subcommand in _GIT_READ_SUBCOMMANDS:
            if subcommand == "branch" and any(
                f in args for f in ("-d", "-D", "-m", "-M", "--delete", "--move")
            ):
                raise CommandValidationError("Mutating git branch flags are blocked in read mode")
            return CommandClassification(
                executable="git",
                domain="diagnostics",
                permission=PermissionLevel.P0,
                tool_name="terminal_read",
                reason=f"Read-only git subcommand '{subcommand}'",
                resolved_working_dir=cwd,
            )
        if subcommand in _GIT_WRITE_SUBCOMMANDS:
            return CommandClassification(
                executable="git",
                domain="shell",
                permission=PermissionLevel.P2,
                tool_name="terminal_execute",
                reason=f"Local repository git mutation '{subcommand}'",
                resolved_working_dir=cwd,
            )
        raise CommandValidationError(f"Blocked git subcommand: '{subcommand}'")

    def _classify_python(
        self,
        cmd: str,
        args: list[str],
        cwd: Path,
        roots: list[Path],
    ) -> CommandClassification:
        if not args:
            raise CommandValidationError("Interactive Python REPL is disabled")
        if args[0] in {"-V", "--version"} and len(args) == 1:
            return CommandClassification(
                executable=cmd,
                domain="diagnostics",
                permission=PermissionLevel.P0,
                tool_name="terminal_read",
                reason="Python version query",
                resolved_working_dir=cwd,
            )
        if "-c" in args:
            return CommandClassification(
                executable=cmd,
                domain="shell",
                permission=PermissionLevel.P2,
                tool_name="terminal_execute",
                reason="Inline Python execution requires P2 shell policy",
                resolved_working_dir=cwd,
            )
        if args[0] == "-m":
            if len(args) < 2 or args[1] not in _PYTHON_SAFE_MODULES:
                raise CommandValidationError(
                    f"Python module not allowlisted: '{args[1] if len(args) > 1 else ''}'"
                )
            return CommandClassification(
                executable=cmd,
                domain="shell",
                permission=PermissionLevel.P2,
                tool_name="terminal_execute",
                reason=f"Python module '-m {args[1]}' requires P2 shell authorization",
                resolved_working_dir=cwd,
            )
        script_arg = next((a for a in args if not a.startswith("-")), None)
        if script_arg is None or not script_arg.endswith(".py"):
            raise CommandValidationError(
                "Python execution requires a .py script inside allowed_shell_dirs or an allowlisted flag"
            )
        self._validate_path_token(script_arg, cwd=cwd, roots=roots)
        return CommandClassification(
            executable=cmd,
            domain="shell",
            permission=PermissionLevel.P2,
            tool_name="terminal_execute",
            reason=f"Workspace Python script '{script_arg}' requires P2 shell authorization",
            resolved_working_dir=cwd,
        )

    @staticmethod
    def _classify_uv(args: list[str], cwd: Path) -> CommandClassification:
        if not args:
            raise CommandValidationError("uv requires a subcommand")
        if args[0] in {"--version", "-V"} and len(args) == 1:
            return CommandClassification(
                executable="uv",
                domain="diagnostics",
                permission=PermissionLevel.P0,
                tool_name="terminal_read",
                reason="uv version check",
                resolved_working_dir=cwd,
            )
        if args[:2] == ["pip", "list"] or args[0] in {"run", "sync"}:
            return CommandClassification(
                executable="uv",
                domain="shell",
                permission=PermissionLevel.P2,
                tool_name="terminal_execute",
                reason=f"uv '{args[0]}' requires P2 shell policy",
                resolved_working_dir=cwd,
            )
        raise CommandValidationError(f"Blocked uv subcommand: '{args[0]}'")

    @staticmethod
    def _resolve_binary(executable: str) -> str:
        if executable in {"python", "python3"}:
            return sys.executable
        if executable == "pytest":
            venv_pytest = Path(sys.executable).parent / "pytest"
            if venv_pytest.is_file():
                return str(venv_pytest)
        found = shutil.which(executable)
        if not found:
            raise CommandValidationError(f"Executable '{executable}' not found in PATH")
        return found

    @staticmethod
    def _build_safe_env() -> dict[str, str]:
        env = {key: os.environ[key] for key in _SAFE_ENV_KEYS if key in os.environ}
        venv_bin = str(Path(sys.executable).parent)
        current_path = env.get("PATH", "")
        if venv_bin not in current_path.split(os.pathsep):
            env["PATH"] = f"{venv_bin}{os.pathsep}{current_path}" if current_path else venv_bin
        env["PYTHONUTF8"] = "1"
        return env

    def execute(
        self,
        request: CommandRequest,
        *,
        max_allowed_permission: PermissionLevel | None = None,
        cancellation_token: CancellationToken | None = None,
    ) -> CommandExecutionResult:
        """Validate, execute via argv-only Popen, enforce timeout/output/cancellation limits."""
        raw_sig = "\0".join([request.command, *request.args])
        cmd_digest = hashlib.sha256(raw_sig.encode("utf-8")).hexdigest()

        try:
            classification = self.classify_and_validate(request)
        except CommandValidationError as exc:
            return CommandExecutionResult(
                ok=False,
                status="blocked",
                command=request.command,
                args=list(request.args),
                working_dir=str(request.working_dir or ""),
                exit_code=-1,
                error=str(exc),
                command_sha256=cmd_digest,
            )

        if (
            max_allowed_permission is not None
            and classification.permission > max_allowed_permission
        ):
            return CommandExecutionResult(
                ok=False,
                status="blocked",
                command=request.command,
                args=list(request.args),
                working_dir=str(classification.resolved_working_dir),
                exit_code=-1,
                error=(
                    f"Command '{request.command}' requires {classification.permission.value}, "
                    f"exceeding tool ceiling {max_allowed_permission.value}"
                ),
                command_sha256=cmd_digest,
            )

        token = self._current_token(cancellation_token)
        if token is not None and token.is_cancelled:
            return CommandExecutionResult(
                ok=False,
                status="cancelled",
                command=request.command,
                args=list(request.args),
                working_dir=str(classification.resolved_working_dir),
                exit_code=-15,
                error=token.reason or "Command cancelled before launch",
                command_sha256=cmd_digest,
            )

        try:
            resolved_bin = self._resolve_binary(classification.executable)
        except CommandValidationError as exc:
            return CommandExecutionResult(
                ok=False,
                status="failed",
                command=request.command,
                args=list(request.args),
                working_dir=str(classification.resolved_working_dir),
                exit_code=127,
                error=str(exc),
                command_sha256=cmd_digest,
            )

        cfg_timeout = float(self._config.get().execution.default_timeout_seconds)
        effective_timeout = min(float(request.timeout_seconds), max(1.0, cfg_timeout))
        safe_env = self._build_safe_env()

        started = time.monotonic()
        with self._semaphore:
            if token is not None and token.is_cancelled:
                return CommandExecutionResult(
                    ok=False,
                    status="cancelled",
                    command=request.command,
                    args=list(request.args),
                    working_dir=str(classification.resolved_working_dir),
                    exit_code=-15,
                    error=token.reason or "Command cancelled before execution",
                    command_sha256=cmd_digest,
                )

            proc = subprocess.Popen(
                [resolved_bin, *request.args],
                shell=False,
                cwd=str(classification.resolved_working_dir),
                env=safe_env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                start_new_session=True,
            )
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

            deadline = started + effective_timeout
            timed_out = False
            cancelled = False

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

        duration_ms = round((time.monotonic() - started) * 1000.0, 2)
        stdout_text = bytes(out_bucket.get("data", b"")).decode("utf-8", errors="replace")
        stderr_text = bytes(err_bucket.get("data", b"")).decode("utf-8", errors="replace")
        stdout_trunc = bool(out_bucket.get("truncated", False))
        stderr_trunc = bool(err_bucket.get("truncated", False))

        if cancelled:
            return CommandExecutionResult(
                ok=False,
                status="cancelled",
                command=request.command,
                args=list(request.args),
                working_dir=str(classification.resolved_working_dir),
                exit_code=-15,
                stdout=stdout_text,
                stderr=stderr_text,
                stdout_truncated=stdout_trunc,
                stderr_truncated=stderr_trunc,
                duration_ms=duration_ms,
                pid=proc.pid,
                error=(token.reason if token and token.reason else "Command cancelled"),
                command_sha256=cmd_digest,
            )

        if timed_out:
            return CommandExecutionResult(
                ok=False,
                status="timed_out",
                command=request.command,
                args=list(request.args),
                working_dir=str(classification.resolved_working_dir),
                exit_code=-1,
                stdout=stdout_text,
                stderr=stderr_text,
                stdout_truncated=stdout_trunc,
                stderr_truncated=stderr_trunc,
                duration_ms=duration_ms,
                pid=proc.pid,
                error=f"Command timed out after {effective_timeout}s",
                command_sha256=cmd_digest,
            )

        final_rc = int(proc.returncode if proc.returncode is not None else -1)
        ok = final_rc == 0
        return CommandExecutionResult(
            ok=ok,
            status="completed" if ok else "failed",
            command=request.command,
            args=list(request.args),
            working_dir=str(classification.resolved_working_dir),
            exit_code=final_rc,
            stdout=stdout_text,
            stderr=stderr_text,
            stdout_truncated=stdout_trunc,
            stderr_truncated=stderr_trunc,
            duration_ms=duration_ms,
            pid=proc.pid,
            error=None if ok else f"Process exited with code {final_rc}",
            command_sha256=cmd_digest,
        )
