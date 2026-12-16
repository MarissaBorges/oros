"""Policy-gated terminal operations for OROS."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable

from backend.security.command_policy import (
    SHELL_METACHARS as _SHELL_METACHARS,
    bare_executable as _bare_executable,
    check_immutable_command_safety,
    match_command_rule,
    split_command_tokens as _tokens,
)

_DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "oros.json"
CONFIG_PATH = _DEFAULT_CONFIG_PATH


def load_config() -> dict:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def _active_command_rules() -> list[Any]:
    if CONFIG_PATH != _DEFAULT_CONFIG_PATH:
        return list(load_config().get("command_rules") or ())
    try:
        from backend.app import bootstrap

        if bootstrap._APP_SINGLETON is not None:
            return list(bootstrap._APP_SINGLETON.context.config_manager.get().permissions.command_rules)
    except Exception:
        pass
    return list(load_config().get("command_rules") or ())


def _shell_config_manager():
    from backend.config.config_manager import ConfigManager

    if CONFIG_PATH == _DEFAULT_CONFIG_PATH:
        try:
            from backend.app import bootstrap

            if bootstrap._APP_SINGLETON is not None:
                return bootstrap._APP_SINGLETON.context.config_manager
        except Exception:
            pass
    return ConfigManager(legacy_json_path=CONFIG_PATH)


def is_allowed_directory(directory: str, allowed_dirs: Iterable[str]) -> bool:
    path = Path(directory).expanduser().resolve()
    return any(path == Path(item).resolve() or path.is_relative_to(Path(item).resolve()) for item in allowed_dirs)


def _command_head(command: str) -> str:
    """Executable name with shell expansions glued to it removed (AUD-03)."""
    tokens = _tokens(command)
    if not tokens:
        return ""
    return _bare_executable(tokens[0])


def validate_command(command: str, *, working_dir: str | None = None) -> str | None:
    if any(m in command for m in _SHELL_METACHARS):
        return "Blocked shell operator; run one plain command"
    tokens = _tokens(command)
    if not tokens:
        return "Command is required"
    config = load_config()
    head = _bare_executable(tokens[0])
    args = tokens[1:]
    blocked = check_immutable_command_safety(
        tokens[0],
        args,
        blocked_patterns=config.get("blocked_shell_patterns", ()),
        allow_python_inline=False,
    )
    if blocked:
        return blocked
    matched_rule, matched_mode = match_command_rule(
        head, args, working_dir, _active_command_rules()
    )
    if matched_mode == "blocked":
        rule_id = getattr(matched_rule, "id", None) or (
            matched_rule.get("id") if isinstance(matched_rule, dict) else "blocked"
        )
        return f"Blocked by Guard rule '{rule_id}'"
    return None


def run_command(command: str, working_dir: str = "/home/borges/dev", timeout: int = 60) -> dict:
    """Run one allowlisted argv command; never shell=True (AUD-03, V-04).

    Delegates to the hardened CommandExecutor: explicit allowlist, path
    confinement inside allowed_shell_dirs, argv-only execution. Unknown
    executables (python -c, curl, wget, tar, chmod, install, …) are
    blocked, never executed — approval does not widen the allowlist.
    """
    if not command.strip():
        return {"ok": False, "error": "Command is required"}
    blocked = validate_command(command, working_dir=working_dir)
    if blocked:
        return {"ok": False, "error": blocked}
    tokens = _tokens(command)
    if not tokens:
        return {"ok": False, "error": "Command is required"}
    if any(m in tok for tok in tokens for m in _SHELL_METACHARS):
        return {"ok": False, "error": "Shell operators are not allowed; run one command without chaining"}
    head = tokens[0]
    # Path-qualified executables (.venv/bin/pytest, /usr/bin/git) are a
    # legitimate legacy spelling: reduce to the bare name for the executor,
    # which re-resolves it safely. Bare names pass through unchanged.
    bare = head.rsplit("/", 1)[-1] if "/" in head else head
    args = tokens[1:]
    try:
        from backend.config.config_manager import ConfigManager
        from backend.tools.terminal.command_executor import (
            CommandExecutor,
            CommandRequest,
            CommandValidationError,
        )
    except Exception as exc:  # pragma: no cover - import failure is a hard stop
        return {"ok": False, "error": f"Terminal executor unavailable: {exc}"}
    executor = CommandExecutor(_shell_config_manager())
    try:
        request = CommandRequest(
            command=bare,
            args=args,
            working_dir=working_dir,
            timeout_seconds=float(max(1, min(timeout, 300))),
            max_output_bytes=262144,
        )
        result = executor.execute(request)
    except (ValueError, CommandValidationError) as exc:
        return {"ok": False, "error": str(exc), "returncode": -1, "stdout": "", "stderr": ""}
    return {
        "ok": result.ok,
        "returncode": result.exit_code,
        "stdout": result.stdout,
        "stderr": result.stderr.strip() or (result.error or ""),
        "status": result.status,
        "permission": result.permission.value if getattr(result, "permission", None) else None,
    }
