"""Shared deterministic command policy, immutable safety floor, and rule evaluation."""

from __future__ import annotations

import re
import shlex
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Sequence

from backend.contracts.policies import PermissionLevel

SHELL_METACHARS = (";", "&&", "||", "|", "`", "$", "\n", "\r", ">", "<")
SHELL_METACHAR_TOKENS = (";", "&&", "||", "|", "`", "$(", ">", "<")

P0_READ_COMMANDS = frozenset(
    {
        "pwd",
        "ls",
        "cat",
        "head",
        "tail",
        "wc",
        "find",
        "rg",
        "grep",
        "stat",
        "uname",
        "df",
        "free",
        "whoami",
        "date",
        "echo",
        "tree",
    }
)
P1_WORKSPACE_COMMANDS = frozenset({"mkdir", "touch", "cp"})
P2_SHELL_COMMANDS = frozenset({"mv", "pytest"})
P3_DELETE_COMMANDS = frozenset({"rm"})

GIT_READ_SUBCOMMANDS = frozenset(
    {"status", "log", "diff", "show", "branch", "rev-parse", "ls-files", "describe"}
)
GIT_WRITE_SUBCOMMANDS = frozenset(
    {"init", "add", "commit", "checkout", "switch", "stash", "tag"}
)
GIT_BLOCKED_FLAGS = frozenset(
    {
        "-c",
        "--config",
        "--exec-path",
        "--upload-pack",
        "--receive-pack",
        "--git-dir",
        "--work-tree",
    }
)
FIND_BLOCKED_FLAGS = frozenset(
    {
        "-exec",
        "-execdir",
        "-ok",
        "-okdir",
        "-delete",
        "-fls",
        "-fprint",
        "-fprintf",
        "-fprint0",
    }
)
READ_EXEC_BLOCKED_FLAGS: dict[str, frozenset[str]] = {
    "rg": frozenset({"--pre", "--pre-glob"}),
    "grep": frozenset(),
    "find": frozenset(),
    "wc": frozenset({"--files0-from"}),
    "tail": frozenset({"--pid"}),
}
PYTHON_ALLOWLISTED_MODULES = frozenset({"compileall", "pytest", "unittest"})

ALLOWLISTED_EXECUTABLES = (
    P0_READ_COMMANDS
    | P1_WORKSPACE_COMMANDS
    | P2_SHELL_COMMANDS
    | P3_DELETE_COMMANDS
    | frozenset({"git", "python", "python3", "uv"})
)

IMMUTABLE_BLOCKED_EXECUTABLES = frozenset(
    {
        "mkfs",
        "mke2fs",
        "shred",
        "wipefs",
        "shutdown",
        "reboot",
        "poweroff",
        "halt",
        "sudo",
        "su",
        "doas",
        "bash",
        "sh",
        "zsh",
        "dash",
        "fish",
        "ksh",
        "csh",
        "tcsh",
        "curl",
        "wget",
        "nc",
        "ncat",
        "socat",
        "ssh",
        "scp",
        "dd",
    }
)
IMMUTABLE_BLOCKED_PHRASES = (
    "dd if=",
    ":(){",
    "git push",
    "pacman -r",
)
_ROOT_RM_RE = re.compile(r"(?:^|\s)rm\s+(?:-[A-Za-z]*[rR][A-Za-z]*\s+|.*\s)?/+(?:\*|\s|$)")
NEVER_TRUST_EXECUTABLES = IMMUTABLE_BLOCKED_EXECUTABLES | frozenset({"rm"})
INTERPRETER_OR_RUNNER_EXECUTABLES = frozenset({"python", "python3", "pytest", "uv"})


@dataclass(frozen=True)
class CommandPolicyOutcome:
    """Separates intrinsic risk/impact level from authorization decision."""

    decision: Literal["blocked", "requires_approval", "allowed_by_rule", "allowed_default"]
    permission: PermissionLevel
    risk_level: int
    reason: str
    matched_rule_id: str | None = None
    matched_rule_mode: str | None = None


def make_rule_id() -> str:
    return f"rule_{uuid.uuid4().hex[:8]}"


def split_command_tokens(command: str) -> list[str]:
    try:
        return shlex.split(command)
    except ValueError:
        return command.split()


def bare_executable(token: str) -> str:
    head = token.strip().rsplit("/", 1)[-1].casefold()
    return re.split(r"[\s;|&$`()<>]", head, maxsplit=1)[0]


def normalize_command_text(command: str, args: Sequence[str] = ()) -> str:
    parts = [bare_executable(command), *(str(a).strip() for a in args if str(a).strip())]
    return " ".join(p for p in parts if p)


def check_immutable_command_safety(
    command: str,
    args: Sequence[str],
    *,
    blocked_patterns: Sequence[str] = (),
    allow_python_inline: bool = False,
) -> str | None:
    """Return a block reason if command+args violate the immutable safety floor."""
    bare = bare_executable(command)
    if not bare:
        return "Command is required"

    if bare in IMMUTABLE_BLOCKED_EXECUTABLES or bare.startswith("mkfs"):
        return f"Blocked dangerous command: {bare}"

    raw_first = command.strip().casefold()
    if any(m in raw_first for m in SHELL_METACHARS):
        return "Blocked shell operator; run one plain command"

    c_inline_idx: int | None = None
    if allow_python_inline and bare in {"python", "python3"} and "-c" in args:
        idx = list(args).index("-c")
        if idx + 1 < len(args):
            c_inline_idx = idx + 1

    for i, arg in enumerate(args):
        if i == c_inline_idx:
            continue
        if any(m in arg for m in SHELL_METACHARS):
            return "Blocked shell operator in command argument"

    combined = f"{bare} {' '.join(args)}".strip().casefold()
    if _ROOT_RM_RE.search(combined):
        return "Blocked dangerous command pattern: rm -rf /"
    for phrase in IMMUTABLE_BLOCKED_PHRASES:
        if phrase in combined:
            return f"Blocked dangerous command pattern: {phrase}"

    for pat in blocked_patterns:
        cleaned = str(pat).strip().casefold()
        if not cleaned:
            continue
        if cleaned == "rm -rf /":
            if _ROOT_RM_RE.search(combined):
                return f"Blocked dangerous command pattern: {pat}"
            continue
        if cleaned in combined or any(cleaned in a.casefold() for a in args):
            return f"Blocked dangerous command pattern: {pat}"

    if bare == "find":
        for arg in args:
            flag_head = arg.split("=", 1)[0].casefold()
            if flag_head in FIND_BLOCKED_FLAGS:
                return f"Blocked dangerous find flag: '{flag_head}'"

    if bare in READ_EXEC_BLOCKED_FLAGS and READ_EXEC_BLOCKED_FLAGS[bare]:
        blocked_flags = READ_EXEC_BLOCKED_FLAGS[bare]
        for arg in args:
            flag_head = arg.split("=", 1)[0].casefold()
            if flag_head in blocked_flags:
                return f"Blocked dangerous {bare} flag: '{flag_head}'"

    if bare == "git":
        subcommand: str | None = None
        for arg in args:
            flag_head = arg.split("=", 1)[0].casefold()
            if flag_head in GIT_BLOCKED_FLAGS or (subcommand is None and arg.startswith("-c")):
                return f"Blocked dangerous git flag: '{flag_head}'"
            if subcommand is None and not arg.startswith("-"):
                subcommand = arg.casefold()
        if subcommand == "push" or (subcommand is not None and subcommand not in (GIT_READ_SUBCOMMANDS | GIT_WRITE_SUBCOMMANDS)):
            return f"Blocked git subcommand: '{subcommand}'"
        if subcommand == "branch" and any(
            a in ("-d", "-D", "-m", "-M", "--delete", "--move") for a in args
        ):
            return "Mutating git branch flags are blocked"

    if bare in {"rm", "mv", "cp", "chmod", "chown", "truncate", "install"}:
        for arg in args:
            if arg.startswith("-"):
                continue
            if arg in {"/", "~", "."} or str(Path(arg).expanduser()) == "/":
                return "Blocked dangerous target path"

    return None


def validate_guard_rule_spec(
    *,
    mode: str,
    pattern: str,
    match: str,
    allowed_dirs: Sequence[str] = (),
    configured_allowed_dirs: Sequence[str] | None = None,
) -> str:
    """Validate and normalize a Guard rule pattern; raise ValueError on unsafe rules."""
    cleaned = " ".join(str(pattern or "").strip().split())
    if not cleaned or len(cleaned) > 240:
        raise ValueError("Rule pattern must have between 1 and 240 characters")
    if any(m in cleaned for m in SHELL_METACHARS):
        raise ValueError("Rule pattern cannot contain shell operators or newlines")

    tokens = split_command_tokens(cleaned)
    if not tokens:
        raise ValueError("Rule pattern must specify an executable")
    head = bare_executable(tokens[0])
    args = tokens[1:]

    if mode == "trusted":
        if match == "executable" and args:
            raise ValueError("Match mode 'executable' only accepts a bare executable name")
        if head not in ALLOWLISTED_EXECUTABLES:
            raise ValueError(
                f"Trusted rule rejected: '{head}' is outside the allowlisted command set"
            )
        if head in NEVER_TRUST_EXECUTABLES or head.startswith("mkfs"):
            raise ValueError(f"Trusted rule rejected by immutable safety floor: '{head}'")
        if head in INTERPRETER_OR_RUNNER_EXECUTABLES:
            if match == "executable":
                raise ValueError(
                    f"Interpreters, test runners, and package managers ('{head}') cannot be trusted by executable name alone; use 'prefix' or 'exact'"
                )
            if head in {"python", "python3"} and "-c" in args:
                raise ValueError("Inline python -c execution cannot be marked trusted")
        safety_err = check_immutable_command_safety(head, args)
        if safety_err:
            raise ValueError(f"Trusted rule rejected: {safety_err}")

    if configured_allowed_dirs is not None and allowed_dirs:
        roots = [Path(d).expanduser().resolve(strict=False) for d in configured_allowed_dirs if str(d).strip()]
        for d in allowed_dirs:
            resolved = Path(d).expanduser().resolve(strict=False)
            if not any(resolved == r or resolved.is_relative_to(r) for r in roots):
                raise ValueError(f"Rule directory '{d}' is outside allowed_shell_dirs")

    return normalize_command_text(head, args) if mode == "trusted" else cleaned


def _rule_dir_matches(working_dir: str | None, rule_dirs: Sequence[str]) -> bool:
    if not rule_dirs:
        return True
    if not working_dir:
        return False
    wd = Path(working_dir).expanduser().resolve(strict=False)
    for raw_dir in rule_dirs:
        rdir = Path(raw_dir).expanduser().resolve(strict=False)
        if wd == rdir or wd.is_relative_to(rdir):
            return True
    return False


def _rule_command_matches(
    bare_cmd: str,
    args: Sequence[str],
    rule_pattern: str,
    match_mode: str,
) -> bool:
    norm_cmd = normalize_command_text(bare_cmd, args).casefold()
    pat_tokens = split_command_tokens(rule_pattern)
    if not pat_tokens:
        return False
    pat_head = bare_executable(pat_tokens[0])
    norm_pat = normalize_command_text(pat_head, pat_tokens[1:]).casefold()
    if match_mode == "executable":
        return bare_cmd.casefold() == pat_head.casefold()
    if match_mode == "exact":
        return norm_cmd == norm_pat
    return norm_cmd == norm_pat or norm_cmd.startswith(norm_pat + " ")


def match_command_rule(
    bare_cmd: str,
    args: Sequence[str],
    working_dir: str | None,
    rules: Sequence[Any],
) -> tuple[Any | None, str]:
    """Return highest-precedence matching rule: blocked > require_approval > trusted."""
    for mode in ("blocked", "require_approval", "trusted"):
        for rule in rules:
            r_mode = getattr(rule, "mode", None) or (rule.get("mode") if isinstance(rule, dict) else None)
            if r_mode != mode:
                continue
            r_pattern = getattr(rule, "pattern", None) or (rule.get("pattern") if isinstance(rule, dict) else "")
            r_match = getattr(rule, "match", None) or (rule.get("match") if isinstance(rule, dict) else "prefix")
            r_dirs = getattr(rule, "allowed_dirs", None)
            if r_dirs is None and isinstance(rule, dict):
                r_dirs = rule.get("allowed_dirs") or ()
            if not _rule_dir_matches(working_dir, r_dirs or ()):
                continue
            if mode == "trusted":
                try:
                    validate_guard_rule_spec(
                        mode="trusted",
                        pattern=r_pattern,
                        match=r_match,
                        allowed_dirs=r_dirs or (),
                    )
                except ValueError:
                    continue
                if bare_cmd in INTERPRETER_OR_RUNNER_EXECUTABLES and "-c" in args:
                    continue
            if _rule_command_matches(bare_cmd, args, r_pattern, r_match):
                return rule, mode
    return None, ""


def intrinsic_permission_for_command(bare_cmd: str, args: Sequence[str]) -> PermissionLevel | None:
    """Compute intrinsic impact PermissionLevel (independent of trusted rules)."""
    if bare_cmd in P0_READ_COMMANDS:
        return PermissionLevel.P0
    if bare_cmd in P1_WORKSPACE_COMMANDS:
        return PermissionLevel.P1
    if bare_cmd in P2_SHELL_COMMANDS:
        return PermissionLevel.P2
    if bare_cmd in P3_DELETE_COMMANDS:
        return PermissionLevel.P3
    if bare_cmd == "git":
        sub = next((a.casefold() for a in args if not a.startswith("-")), None)
        if sub is None:
            return PermissionLevel.P0 if ("--version" in args or "-v" in args) else None
        if sub in GIT_READ_SUBCOMMANDS:
            return PermissionLevel.P0
        if sub in GIT_WRITE_SUBCOMMANDS:
            return PermissionLevel.P2
        return None
    if bare_cmd in {"python", "python3"}:
        if len(args) == 1 and args[0] in {"-V", "--version"}:
            return PermissionLevel.P0
        if not args:
            return None
        return PermissionLevel.P2
    if bare_cmd == "uv":
        if len(args) == 1 and args[0] in {"-V", "--version"}:
            return PermissionLevel.P0
        if args and args[0] in {"pip", "run", "sync"}:
            return PermissionLevel.P2
        return None
    return None


def permission_to_risk_level(level: PermissionLevel) -> int:
    if level == PermissionLevel.P0:
        return 0
    if level == PermissionLevel.P1:
        return 1
    return 2


def evaluate_shell_policy(
    command: str,
    args: Sequence[str],
    working_dir: str | None,
    *,
    rules: Sequence[Any] = (),
    blocked_patterns: Sequence[str] = (),
    max_auto_permission: PermissionLevel = PermissionLevel.P1,
) -> CommandPolicyOutcome:
    """Evaluate a shell command separating intrinsic risk from authorization decision."""
    bare = bare_executable(command)
    safety_err = check_immutable_command_safety(
        bare,
        args,
        blocked_patterns=blocked_patterns,
        allow_python_inline=True,
    )
    if safety_err:
        return CommandPolicyOutcome(
            decision="blocked",
            permission=PermissionLevel.P4,
            risk_level=2,
            reason=safety_err,
        )

    matched_rule, matched_mode = match_command_rule(bare, args, working_dir, rules)
    rule_id = (
        getattr(matched_rule, "id", None)
        if matched_rule is not None and not isinstance(matched_rule, dict)
        else (matched_rule.get("id") if isinstance(matched_rule, dict) else None)
    )
    if matched_mode == "blocked":
        return CommandPolicyOutcome(
            decision="blocked",
            permission=PermissionLevel.P4,
            risk_level=2,
            reason=f"Blocked by Guard rule '{rule_id}'",
            matched_rule_id=rule_id,
            matched_rule_mode="blocked",
        )

    intrinsic = intrinsic_permission_for_command(bare, args)
    if intrinsic is None:
        return CommandPolicyOutcome(
            decision="blocked",
            permission=PermissionLevel.P4,
            risk_level=2,
            reason=f"Command '{bare}' is not in the O.R.O.S. terminal allowlist (blocked P4)",
        )

    risk_level = permission_to_risk_level(intrinsic)
    if matched_mode == "require_approval":
        return CommandPolicyOutcome(
            decision="requires_approval",
            permission=intrinsic,
            risk_level=risk_level,
            reason=f"Approval required by Guard rule '{rule_id}'",
            matched_rule_id=rule_id,
            matched_rule_mode="require_approval",
        )

    if matched_mode == "trusted":
        return CommandPolicyOutcome(
            decision="allowed_by_rule",
            permission=intrinsic,
            risk_level=risk_level,
            reason=f"Authorized by trusted Guard rule '{rule_id}'",
            matched_rule_id=rule_id,
            matched_rule_mode="trusted",
        )

    if intrinsic <= max_auto_permission:
        return CommandPolicyOutcome(
            decision="allowed_default",
            permission=intrinsic,
            risk_level=risk_level,
            reason=f"Permitted at level {intrinsic.value}",
        )

    return CommandPolicyOutcome(
        decision="requires_approval",
        permission=intrinsic,
        risk_level=risk_level,
        reason=f"Level {intrinsic.value} exceeds automatic limit {max_auto_permission.value}",
    )
