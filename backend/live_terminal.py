"""Visible floating terminal orchestration (Hyprland + PTY) for interactive OROS tasks.

All privileged system actions (e.g. pacman updates requiring sudo passwords) and
visible Antigravity CLI sessions run inside a real PTY inside a floating Hyprland
terminal window so the user sees every command and types secrets/confirmations directly.
"""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import pty
import re
import selectors
import shlex
import shutil
import signal
import struct
import subprocess
import sys
import termios
import time
import tty
import uuid
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent
SESSIONS_DIR = ROOT / "data" / "terminal-sessions"
TERMINAL_CLASS = "oros-terminal"
_TERMINAL_CANDIDATES = ("kitty", "foot", "alacritty", "ghostty", "wezterm")

_ANSI_OSC_RE = re.compile(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")
_ANSI_CSI_RE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
_ANSI_ESC_RE = re.compile(r"\x1b(?:[@-Z\\-_]|[()#][0-9A-Za-z])")
_CTRL_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")

_PASSWORD_PATTERNS = (
    re.compile(r"\[sudo\]\s*(?:password|senha)\b", re.IGNORECASE),
    re.compile(r"(?:^|\s)(?:password|senha)\s*(?:for|para|de)?\s*[^:\n]{0,40}:\s*$", re.IGNORECASE),
    re.compile(r"(?:enter\s+passphrase|passphrase\s+for|digite\s+a\s+senha)\b.*:\s*$", re.IGNORECASE),
    re.compile(r"(?:verification\s+code|enter\s+pin|pin)\s*:\s*$", re.IGNORECASE),
)

_INPUT_PATTERNS = (
    re.compile(r"\[[sSyY]/[nN]\]\s*:?\s*$"),
    re.compile(r"\[[nN]/[sSyY]\]\s*:?\s*$"),
    re.compile(r"\([sSyY]/[nN]\)\s*:?\s*$"),
    re.compile(
        r"(?:prosseguir\s+com\s+a\s+instala|proceed\s+with\s+installation|"
        r"deseja\s+continuar|do\s+you\s+want\s+to\s+continue|"
        r"importar\s+a\s+chave\s+pgp|import\s+pgp\s+key|"
        r"substituir\s+.+\s+por\s+.+\?|replace\s+.+\s+with\s+.+\?|"
        r"press\s+enter|pressione\s+enter)",
        re.IGNORECASE,
    ),
    re.compile(r"::\s+.+\?\s*(?:\[[sSyYnN/]+\])?\s*$"),
)


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _read_json_safe(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _is_pid_alive(pid: int | None) -> bool:
    if not pid or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def _hyprland_env() -> dict[str, str]:
    """Build environment with live Hyprland/Wayland sockets even under systemd --user."""
    env = os.environ.copy()
    runtime_dir = Path(env.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}")
    try:
        if runtime_dir.is_dir():
            env.setdefault("XDG_RUNTIME_DIR", str(runtime_dir))
    except OSError:
        pass

    current_wayland = env.get("WAYLAND_DISPLAY", "").strip()
    try:
        if not current_wayland or not (runtime_dir / current_wayland).exists():
            sockets = sorted(
                p for p in runtime_dir.glob("wayland-*")
                if not p.name.endswith(".lock") and p.exists()
            )
            if sockets:
                env["WAYLAND_DISPLAY"] = sockets[0].name
    except OSError:
        pass

    hypr_dir = runtime_dir / "hypr"
    current_sig = env.get("HYPRLAND_INSTANCE_SIGNATURE", "").strip()
    try:
        has_valid_sig = bool(current_sig and (hypr_dir / current_sig / ".socket.sock").exists())
        if not has_valid_sig and hypr_dir.is_dir():
            candidates = sorted(
                (
                    p for p in hypr_dir.iterdir()
                    if p.is_dir() and (p / ".socket.sock").exists()
                ),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
            if candidates:
                env["HYPRLAND_INSTANCE_SIGNATURE"] = candidates[0].name
    except OSError:
        pass

    if not env.get("DISPLAY"):
        env["DISPLAY"] = ":0"
    return env


def find_terminal_emulator() -> str:
    """Return path to an available Wayland/Hyprland-friendly terminal emulator."""
    custom = os.getenv("OROS_TERMINAL_BIN", "").strip()
    if custom:
        resolved = shutil.which(custom)
        if resolved:
            return resolved
        if Path(custom).is_file() and os.access(custom, os.X_OK):
            return custom

    for candidate in _TERMINAL_CANDIDATES:
        resolved = shutil.which(candidate)
        if resolved:
            return resolved
    return ""


def can_launch_floating_terminal() -> bool:
    """True only when Hyprland IPC, graphical display, and a terminal binary are live."""
    if not find_terminal_emulator() or not shutil.which("hyprctl"):
        return False

    env = _hyprland_env()
    sig = env.get("HYPRLAND_INSTANCE_SIGNATURE", "").strip()
    runtime_dir = Path(env.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}")
    if not sig:
        return False

    try:
        if not (runtime_dir / "hypr" / sig / ".socket.sock").exists():
            return False
    except OSError:
        return False

    wayland = env.get("WAYLAND_DISPLAY", "").strip()
    try:
        if wayland and (runtime_dir / wayland).exists():
            return True
    except OSError:
        pass

    display = env.get("DISPLAY", "").strip()
    if display.startswith(":"):
        x_sock = Path(f"/tmp/.X11-unix/X{display.lstrip(':').split('.')[0]}")
        try:
            if x_sock.exists():
                return True
        except OSError:
            pass
    return False


def strip_ansi(text: str) -> str:
    """Strip ANSI escape sequences and collapse CR progress overwrites cleanly."""
    if not text:
        return ""
    cleaned = _ANSI_OSC_RE.sub("", text)
    cleaned = _ANSI_CSI_RE.sub("", cleaned)
    cleaned = _ANSI_ESC_RE.sub("", cleaned)
    cleaned = cleaned.replace("\r\n", "\n")

    resolved_lines: list[str] = []
    for raw_line in cleaned.split("\n"):
        if "\r" in raw_line:
            segments = raw_line.split("\r")
            line = ""
            for seg in segments:
                if seg:
                    line = seg
        else:
            line = raw_line

        if "\x08" in line:
            chars: list[str] = []
            for ch in line:
                if ch == "\x08":
                    if chars:
                        chars.pop()
                else:
                    chars.append(ch)
            line = "".join(chars)

        resolved_lines.append(_CTRL_RE.sub("", line))

    return "\n".join(resolved_lines)


def detect_terminal_prompt(tail_text: str) -> str | None:
    """Detect whether terminal output tail is pausing for password or confirmation input."""
    cleaned = strip_ansi(tail_text or "")
    if not cleaned.strip():
        return None

    lines = [line for line in cleaned.split("\n") if line.strip()]
    if not lines:
        return None
    last_line = lines[-1][-240:]

    for pattern in _PASSWORD_PATTERNS:
        if pattern.search(last_line):
            return "password"

    for pattern in _INPUT_PATTERNS:
        if pattern.search(last_line):
            return "input"

    return None


def _trim_output(text: str, max_chars: int = 24000) -> str:
    if len(text) <= max_chars:
        return text
    head = text[:2000].rstrip()
    tail = text[-(max_chars - 2100):].lstrip()
    return f"{head}\n\n... [saída intermediária truncada] ...\n\n{tail}"


def _build_terminal_argv(
    session_id: str,
    *,
    title: str = "OROS Terminal",
    terminal_bin: str = "",
) -> list[str]:
    term = terminal_bin or find_terminal_emulator()
    if not term:
        raise RuntimeError("Nenhum emulador de terminal suportado encontrado.")

    runner_cmd = [sys.executable, str(Path(__file__).resolve()), "--session", session_id]
    term_name = Path(term).name.lower()
    safe_title = (title or "OROS Terminal").strip()[:80]

    if "kitty" in term_name:
        return [
            term,
            "--class",
            TERMINAL_CLASS,
            "--title",
            safe_title,
            "-o",
            "confirm_os_window_close=0",
            *runner_cmd,
        ]
    if "foot" in term_name:
        return [term, "--app-id", TERMINAL_CLASS, "--title", safe_title, *runner_cmd]
    if "alacritty" in term_name:
        return [term, "--class", TERMINAL_CLASS, "--title", safe_title, "-e", *runner_cmd]
    if "ghostty" in term_name:
        return [term, f"--class={TERMINAL_CLASS}", f"--title={safe_title}", "-e", *runner_cmd]
    if "wezterm" in term_name:
        return [term, "start", "--class", TERMINAL_CLASS, "--", *runner_cmd]
    return [term, "-e", *runner_cmd]


def build_floating_terminal_launch_cmd(
    session_id: str,
    *,
    title: str = "OROS Terminal",
    terminal_bin: str = "",
) -> list[str]:
    """Build `hyprctl dispatch exec` argv opening a centered floating terminal for session_id."""
    term_cmd = _build_terminal_argv(session_id, title=title, terminal_bin=terminal_bin)
    rule = f"[float; size 980 620; center] {shlex.join(term_cmd)}"
    return ["hyprctl", "dispatch", "exec", rule]


def _focus_terminal_window(env: dict[str, str]) -> None:
    if not shutil.which("hyprctl"):
        return
    try:
        res = subprocess.run(
            ["hyprctl", "-j", "clients"],
            capture_output=True,
            text=True,
            timeout=3,
            env=env,
        )
        if res.returncode != 0 or not res.stdout.strip():
            return
        clients = json.loads(res.stdout)
        for client in clients:
            cls = str(client.get("class") or client.get("initialClass") or "").lower()
            if cls == TERMINAL_CLASS:
                addr = str(client.get("address") or "")
                if addr.startswith("0x"):
                    from backend.desktop import focus_window
                    focus_window(addr)
                return
    except Exception:
        return


def launch_floating_terminal(
    command: list[str],
    *,
    title: str = "OROS Terminal",
    cwd: str | Path = ROOT,
    session_id: str | None = None,
) -> dict[str, Any]:
    """Create session spec and spawn a centered floating Hyprland terminal."""
    if not command:
        return {"ok": False, "visible_terminal": False, "error": "Comando vazio."}
    if not can_launch_floating_terminal():
        return {
            "ok": False,
            "visible_terminal": False,
            "error": "Sessão gráfica Hyprland ou terminal não disponível para execução visível.",
        }

    sid = session_id or uuid.uuid4().hex[:12]
    session_dir = SESSIONS_DIR / sid
    session_dir.mkdir(parents=True, exist_ok=True)
    spec_path = session_dir / "spec.json"
    status_path = session_dir / "status.json"
    log_path = session_dir / "output.log"

    cwd_path = Path(cwd)
    if not cwd_path.is_dir():
        cwd_path = ROOT

    spec = {
        "session_id": sid,
        "command": [str(part) for part in command],
        "cwd": str(cwd_path),
        "title": title,
        "created_at": time.time(),
    }
    _write_json_atomic(spec_path, spec)
    _write_json_atomic(
        status_path,
        {
            "session_id": sid,
            "state": "starting",
            "runner_pid": None,
            "child_pid": None,
            "exit_code": None,
            "prompt_type": None,
            "prompt_text": "",
            "prompt_seq": 0,
            "updated_at": time.time(),
        },
    )

    env = _hyprland_env()
    try:
        dispatch_cmd = build_floating_terminal_launch_cmd(sid, title=title)
        proc = subprocess.run(dispatch_cmd, capture_output=True, text=True, timeout=8, env=env)
    except Exception as exc:
        return {"ok": False, "visible_terminal": False, "error": str(exc), "session_id": sid}

    if proc.returncode != 0:
        try:
            term_cmd = _build_terminal_argv(sid, title=title)
            subprocess.Popen(
                term_cmd,
                env=env,
                start_new_session=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception as exc2:
            err = (proc.stderr or proc.stdout or str(exc2) or "Falha ao abrir janela via hyprctl").strip()
            return {"ok": False, "visible_terminal": False, "error": err, "session_id": sid}

    time.sleep(0.15)
    _focus_terminal_window(env)

    return {
        "ok": True,
        "visible_terminal": True,
        "session_id": sid,
        "session_dir": str(session_dir),
        "status_path": str(status_path),
        "log_path": str(log_path),
    }


def _sync_winsize(src_fd: int, dst_fd: int) -> None:
    try:
        winsize = fcntl.ioctl(src_fd, termios.TIOCGWINSZ, b"\x00" * 8)
        fcntl.ioctl(dst_fd, termios.TIOCSWINSZ, winsize)
    except OSError:
        try:
            fcntl.ioctl(dst_fd, termios.TIOCSWINSZ, struct.pack("HHHH", 32, 110, 0, 0))
        except OSError:
            pass


def run_session_cli(session_id: str) -> int:
    """PTY runner executed inside the floating terminal for a given session_id."""
    session_dir = SESSIONS_DIR / session_id
    spec = _read_json_safe(session_dir / "spec.json")
    status_path = session_dir / "status.json"
    log_path = session_dir / "output.log"

    command = [str(part) for part in (spec.get("command") or [])]
    if not command:
        print(f"[OROS] Sessão inválida: {session_id}", file=sys.stderr)
        _write_json_atomic(
            status_path,
            {
                "session_id": session_id,
                "state": "failed",
                "runner_pid": os.getpid(),
                "exit_code": 2,
                "error": "Spec de sessão ausente ou comando vazio.",
                "updated_at": time.time(),
            },
        )
        time.sleep(1.5)
        return 2

    cwd = str(spec.get("cwd") or ROOT)
    title = str(spec.get("title") or "OROS Terminal")
    display_cmd = shlex.join(command)

    header = (
        f"\033[1;36m━━ OROS // {title} ━━\033[0m\n"
        f"\033[2mDiretório: {cwd}\033[0m\n"
        f"\033[33m$ {display_cmd}\033[0m\n"
        f"\033[2m{'─' * 64}\033[0m\n"
    )
    sys.stdout.write(header)
    sys.stdout.flush()

    master_fd, slave_fd = pty.openpty()
    try:
        stdin_fd = sys.stdin.fileno()
    except Exception:
        stdin_fd = -1
    try:
        stdout_fd = sys.stdout.fileno()
    except Exception:
        stdout_fd = -1
    stdin_is_tty = stdin_fd >= 0 and os.isatty(stdin_fd)
    old_tcattr = termios.tcgetattr(stdin_fd) if stdin_is_tty else None

    src_fd = stdin_fd if stdin_is_tty else stdout_fd
    if src_fd >= 0:
        _sync_winsize(src_fd, slave_fd)
    else:
        try:
            fcntl.ioctl(slave_fd, termios.TIOCSWINSZ, struct.pack("HHHH", 32, 110, 0, 0))
        except OSError:
            pass

    def _on_winch(_signum: int, _frame: Any) -> None:
        if src_fd >= 0:
            _sync_winsize(src_fd, master_fd)

    prev_sigwinch = signal.signal(signal.SIGWINCH, _on_winch)

    def _setup_child_tty() -> None:
        os.setsid()
        fcntl.ioctl(slave_fd, termios.TIOCSCTTY, 0)

    proc = subprocess.Popen(
        command,
        cwd=cwd if Path(cwd).is_dir() else str(ROOT),
        stdin=slave_fd,
        stdout=slave_fd,
        stderr=slave_fd,
        close_fds=True,
        preexec_fn=_setup_child_tty,
    )
    os.close(slave_fd)

    state_data: dict[str, Any] = {
        "session_id": session_id,
        "state": "running",
        "runner_pid": os.getpid(),
        "child_pid": proc.pid,
        "exit_code": None,
        "prompt_type": None,
        "prompt_text": "",
        "prompt_seq": 0,
        "started_at": time.time(),
        "updated_at": time.time(),
    }
    _write_json_atomic(status_path, state_data)

    def _update_state(**updates: Any) -> None:
        state_data.update(updates)
        state_data["updated_at"] = time.time()
        _write_json_atomic(status_path, state_data)

    def _emit_pty_bytes(chunk: bytes, log_file: Any) -> str:
        text_chunk = chunk.decode("utf-8", errors="replace")
        if stdout_fd >= 0:
            os.write(stdout_fd, chunk)
        else:
            sys.stdout.write(text_chunk)
            sys.stdout.flush()
        log_file.write(text_chunk)
        log_file.flush()
        return text_chunk

    tail_buf = ""
    pending_prompt: str | None = None
    last_output_ts = time.monotonic()

    selector = selectors.DefaultSelector()
    selector.register(master_fd, selectors.EVENT_READ, data="pty")
    if stdin_is_tty:
        selector.register(stdin_fd, selectors.EVENT_READ, data="stdin")

    try:
        if stdin_is_tty:
            tty.setraw(stdin_fd)

        with log_path.open("w", encoding="utf-8", errors="replace") as log_file:
            pty_eof = False
            while not pty_eof:
                events = selector.select(timeout=0.15)
                if not events:
                    if (
                        pending_prompt
                        and state_data["state"] == "running"
                        and (time.monotonic() - last_output_ts) >= 0.35
                    ):
                        lines = [ln for ln in strip_ansi(tail_buf).split("\n") if ln.strip()]
                        _update_state(
                            state=f"needs_{pending_prompt}",
                            prompt_type=pending_prompt,
                            prompt_text=lines[-1][-200:] if lines else "",
                            prompt_seq=int(state_data["prompt_seq"]) + 1,
                        )
                        pending_prompt = None
                    if proc.poll() is None:
                        continue

                for key, _mask in events:
                    if key.data == "pty":
                        try:
                            chunk = os.read(master_fd, 4096)
                        except OSError:
                            chunk = b""
                        if not chunk:
                            pty_eof = True
                            break

                        text_chunk = _emit_pty_bytes(chunk, log_file)
                        tail_buf = (tail_buf + text_chunk)[-4096:]
                        last_output_ts = time.monotonic()

                        detected = detect_terminal_prompt(tail_buf)
                        if detected == "password":
                            if state_data["state"] != "needs_password":
                                lines = [ln for ln in strip_ansi(tail_buf).split("\n") if ln.strip()]
                                _update_state(
                                    state="needs_password",
                                    prompt_type="password",
                                    prompt_text=lines[-1][-200:] if lines else "",
                                    prompt_seq=int(state_data["prompt_seq"]) + 1,
                                )
                            pending_prompt = None
                        elif detected == "input":
                            pending_prompt = "input"
                        else:
                            pending_prompt = None
                            if state_data["state"] in {"needs_password", "needs_input"}:
                                _update_state(state="running", prompt_type=None, prompt_text="")

                    elif key.data == "stdin":
                        try:
                            user_bytes = os.read(stdin_fd, 1024)
                        except OSError:
                            user_bytes = b""
                        if user_bytes:
                            os.write(master_fd, user_bytes)
                            if b"\r" in user_bytes or b"\n" in user_bytes:
                                pending_prompt = None
                                if state_data["state"] in {"needs_password", "needs_input"}:
                                    _update_state(state="running", prompt_type=None, prompt_text="")

                if pty_eof:
                    break
                if proc.poll() is not None and not events:
                    try:
                        chunk = os.read(master_fd, 4096)
                        if chunk:
                            _emit_pty_bytes(chunk, log_file)
                        else:
                            pty_eof = True
                    except OSError:
                        pty_eof = True
    finally:
        selector.close()
        try:
            os.close(master_fd)
        except OSError:
            pass
        signal.signal(signal.SIGWINCH, prev_sigwinch)
        if old_tcattr is not None:
            try:
                termios.tcsetattr(stdin_fd, termios.TCSADRAIN, old_tcattr)
            except termios.error:
                pass

    rc = proc.wait()
    _update_state(
        state="completed" if rc == 0 else "failed",
        exit_code=rc,
        prompt_type=None,
        prompt_text="",
        finished_at=time.time(),
    )

    color = "32" if rc == 0 else "31"
    sys.stdout.write(
        f"\n\033[2m{'─' * 64}\033[0m\n"
        f"\033[1;{color}m[OROS] Processo finalizado (código {rc}).\033[0m\n"
    )
    sys.stdout.flush()
    time.sleep(1.0 if rc == 0 else 1.8)
    return rc


def run_in_floating_terminal(
    command: list[str],
    *,
    title: str = "OROS Terminal",
    cwd: str | Path = ROOT,
    timeout: int = 900,
    on_event: Callable[[dict[str, Any]], None] | None = None,
    prompt_context: str = "execução do comando",
) -> dict[str, Any]:
    """Run command visibly in a floating terminal, emit prompt events live, and capture output."""
    started = time.monotonic()
    launch = launch_floating_terminal(command, title=title, cwd=cwd)
    if not launch.get("ok"):
        return launch

    session_id = str(launch["session_id"])
    status_path = Path(launch["status_path"])
    log_path = Path(launch["log_path"])
    env = _hyprland_env()

    deadline = started + max(15, int(timeout or 900))
    last_prompt_seq = 0
    password_prompted = False
    input_prompted = False
    window_closed = False
    final_status: dict[str, Any] = {}
    runner_seen = False

    while time.monotonic() < deadline:
        st = _read_json_safe(status_path)
        state = str(st.get("state") or "starting")
        runner_pid = st.get("runner_pid")
        if runner_pid:
            runner_seen = True

        if state in {"completed", "failed"}:
            final_status = st
            break

        if runner_seen and not _is_pid_alive(runner_pid):
            # Re-read once in case status.json finished updating just before process exited.
            st_retry = _read_json_safe(status_path)
            if str(st_retry.get("state") or "") in {"completed", "failed"}:
                final_status = st_retry
            else:
                window_closed = True
                final_status = st_retry or st
            break

        if not runner_seen and (time.monotonic() - started) > 6.0:
            window_closed = True
            final_status = st
            break

        prompt_seq = int(st.get("prompt_seq") or 0)
        if state in {"needs_password", "needs_input"} and prompt_seq > last_prompt_seq:
            last_prompt_seq = prompt_seq
            _focus_terminal_window(env)
            prompt_tail = str(st.get("prompt_text") or "").strip()

            if state == "needs_password":
                password_prompted = True
                msg = (
                    f"Senhor, abri o terminal flutuante para {prompt_context} e ele pediu sua senha. "
                    "Por favor digite a senha no terminal."
                )
                prompt_kind = "password"
            else:
                input_prompted = True
                msg = (
                    f"Senhor, o terminal flutuante para {prompt_context} está aguardando uma confirmação sua na janela."
                )
                prompt_kind = "input"

            if on_event is not None:
                try:
                    on_event({
                        "type": "prompt",
                        "prompt_type": prompt_kind,
                        "text": msg,
                        "session_id": session_id,
                        "tail": prompt_tail,
                    })
                except Exception:
                    pass

        time.sleep(0.2)
    else:
        return {
            "ok": False,
            "visible_terminal": True,
            "timed_out": True,
            "session_id": session_id,
            "log_path": str(log_path),
            "password_prompted": password_prompted,
            "input_prompted": input_prompted,
            "output": _trim_output(strip_ansi(log_path.read_text(encoding="utf-8", errors="replace")))
            if log_path.exists()
            else "",
            "error": f"Tempo limite ({timeout}s) excedido no terminal flutuante.",
            "duration_s": round(time.monotonic() - started, 2),
        }

    raw_output = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
    clean_output = _trim_output(strip_ansi(raw_output))
    exit_code = final_status.get("exit_code")
    if window_closed and exit_code is None:
        return {
            "ok": False,
            "visible_terminal": True,
            "window_closed": True,
            "session_id": session_id,
            "exit_code": -1,
            "output": clean_output,
            "log_path": str(log_path),
            "password_prompted": password_prompted,
            "input_prompted": input_prompted,
            "error": "A janela do terminal flutuante foi fechada antes da conclusão.",
            "duration_s": round(time.monotonic() - started, 2),
        }

    return {
        "ok": exit_code == 0,
        "visible_terminal": True,
        "window_closed": False,
        "session_id": session_id,
        "exit_code": exit_code,
        "state": str(final_status.get("state") or "completed"),
        "output": clean_output,
        "log_path": str(log_path),
        "password_prompted": password_prompted,
        "input_prompted": input_prompted,
        "duration_s": round(time.monotonic() - started, 2),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="OROS Floating Terminal PTY Runner")
    parser.add_argument("--session", required=True, help="Session ID under data/terminal-sessions")
    args = parser.parse_args(argv)
    return run_session_cli(args.session)


if __name__ == "__main__":
    raise SystemExit(main())
