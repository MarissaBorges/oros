"""Always-on system-wide wake-word voice daemon for OROS (Arch/PipeWire/Hyprland).

Listens continuously to the PipeWire microphone via ``pw-record`` using
lightweight energy VAD (<0.5% CPU when silent), transcribes speech locally with
OpenJarvis Faster-Whisper, activates whenever the user says "OROS" (even with
the browser/UI closed), executes the local OpenJarvis orchestrator, and replies
out loud via neural PT-BR TTS + Hyprland desktop notifications.
"""

from __future__ import annotations

import io
import json
import math
import os
import re
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import wave
from collections import deque
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.desktop import find_window, focus_window, open_url  # noqa: E402
from backend.orchestrator import run_orchestrator, warmup_llm_async  # noqa: E402
from backend.speech.audio_features import measure_pcm_s16le  # noqa: E402
from backend.voice import (  # noqa: E402
    is_ui_voice_active,
    transcribe_audio,
    warmup_stt_async,
)
from backend.voice_manager import get_voice_manager  # noqa: E402

STATUS_FILE = ROOT / "data" / "wake-status.json"
PID_FILE = ROOT / "data" / "wake-daemon.pid"
CHAT_DB = ROOT / "data" / "chat-history.sqlite3"
_STATUS_LOCK = threading.Lock()

SAMPLE_RATE = 16000
CHANNELS = 1
SAMPLE_WIDTH = 2  # s16le
FRAME_MS = 100
FRAME_SAMPLES = SAMPLE_RATE * FRAME_MS // 1000
FRAME_BYTES = FRAME_SAMPLES * SAMPLE_WIDTH

# Phonetic PT-BR variants Faster-Whisper may emit for "OROS" (plus "Jarvis"),
# anchored to the start of the utterance (after optional brief greetings) so ambient
# mid-sentence mentions or common words do not trigger global mode.
WAKE_PATTERN = re.compile(
    r"^[\s.,!?;:—-]*"
    r"(?:(?:oi|ol[aá]|ei|hey|ok(?:ay)?|fala|escuta|[oô]|bom\s+dia|boa\s+tarde|boa\s+noite|e\s+a[ií])[\s,!.:;—-]+){0,2}"
    r"(?:oros|óros|orós|ôros|orus|órus|ôrus|horos|hóros|horóis|horois|horus|hórus|joros|auros|aorus|olá[\s\-]+los|jarvis)\b",
    re.IGNORECASE,
)

UI_OPEN_PATTERN = re.compile(
    r"\b(?:abrir|abre|abra|mostrar|mostre|mostra|exibir|focar|foca|aparecer)\b.*\b(?:interface|tela|janela|painel|oros|workspace)\b",
    re.IGNORECASE,
)

STOP_SESSION_PATTERN = re.compile(
    r"^(?:obrigad[oa]|valeu|tchau|encerrar|pode parar|sil[eê]ncio|nada n[aã]o|cancela[r]?)[.!? ]*$",
    re.IGNORECASE,
)


def extract_wake_command(text: str) -> tuple[bool, str]:
    """Return (wake_detected, remaining_command_text) from a Portuguese transcript."""
    clean = (text or "").strip()
    if not clean:
        return False, ""
    match = WAKE_PATTERN.match(clean)
    if not match:
        return False, clean
    after = clean[match.end():].lstrip(" ,.:;!?-—").strip()
    # If user said something before "OROS" like "Oi OROS" with nothing after, treat as wake-only
    return True, after


def pcm16_to_wav_bytes(pcm_bytes: bytes, sample_rate: int = SAMPLE_RATE) -> bytes:
    """Wrap raw mono 16-bit signed PCM bytes into an in-memory WAV container."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(CHANNELS)
        wf.setsampwidth(SAMPLE_WIDTH)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def generate_chime_wav(kind: str = "wake") -> bytes:
    """Synthesize a subtle, futuristic JARVIS-like chime in pure numpy (no external files)."""
    sr = 24000
    if kind == "wake":
        notes = [(587.33, 0.085), (880.0, 0.14)]  # D5 -> A5 crisp rising tone
    elif kind == "ack":
        notes = [(783.99, 0.09)]
    else:
        notes = [(523.25, 0.08), (392.0, 0.12)]  # C5 -> G4 soft close

    segments: list[np.ndarray] = []
    for freq, dur in notes:
        t = np.linspace(0.0, dur, int(sr * dur), endpoint=False)
        env = np.sin(np.pi * t / dur) ** 0.65
        wave_data = (0.65 * np.sin(2 * np.pi * freq * t) + 0.25 * np.sin(4 * np.pi * freq * t)) * env * 0.22
        segments.append(wave_data)
    audio = np.concatenate(segments)
    pcm = np.clip(audio * 32767.0, -32768, 32767).astype(np.int16).tobytes()

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm)
    return buf.getvalue()


def play_audio_bytes(audio_bytes: bytes, fmt: str = "mp3") -> bool:
    """Play MP3 or WAV audio out loud via PipeWire/system audio players."""
    if not audio_bytes:
        return False
    suffix = f".{fmt.lstrip('.')}"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(audio_bytes)
        tmp_path = Path(tmp.name)

    try:
        cmd: list[str] | None = None
        if fmt == "wav":
            if shutil.which("pw-play"):
                cmd = ["pw-play", str(tmp_path)]
            elif shutil.which("paplay"):
                cmd = ["paplay", str(tmp_path)]
        if cmd is None:
            if shutil.which("mpv"):
                cmd = ["mpv", "--ao=pipewire,pulse", "--no-video", "--really-quiet", str(tmp_path)]
            elif shutil.which("ffplay"):
                cmd = ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", str(tmp_path)]
            elif shutil.which("mpg123") and fmt == "mp3":
                cmd = ["mpg123", "-o", "pulse", "-q", str(tmp_path)]
        if cmd is None:
            return False
        proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=90)
        return proc.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False
    finally:
        tmp_path.unlink(missing_ok=True)


def play_mp3_stream(chunks: Any, on_start: Any = None) -> bool:
    """Feed Edge audio to a player as it arrives instead of waiting for the whole reply."""
    mpv = shutil.which("mpv")
    ffplay = shutil.which("ffplay") if not mpv else None
    player = ([mpv, "--ao=pipewire,pulse", "--no-video", "--really-quiet", "-"] if mpv else
              [ffplay, "-nodisp", "-autoexit", "-loglevel", "quiet", "-"] if ffplay else None)
    if player is None:
        return False
    proc = None
    started = False
    try:
        for chunk in chunks:
            if not chunk:
                continue
            if proc is None:
                proc = subprocess.Popen(player, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                        stderr=subprocess.DEVNULL)
                if on_start:
                    on_start()
            assert proc.stdin is not None
            proc.stdin.write(chunk)
            proc.stdin.flush()
            started = True
        if proc is None:
            return False
        proc.stdin.close()
        return proc.wait(timeout=90) == 0 and started
    except (OSError, subprocess.TimeoutExpired):
        return False
    finally:
        if proc is not None and proc.poll() is None:
            proc.kill()
            proc.wait()


def speech_playback_features(audio_bytes: bytes) -> list[tuple[float, float]]:
    """Decode 80 ms audio windows for the global voice visualization."""
    if not audio_bytes or not shutil.which("ffmpeg"):
        return []
    try:
        decoded = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", "pipe:0", "-ac", "1", "-ar", "8000", "-f", "s16le", "pipe:1"],
            input=audio_bytes, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=12,
        )
        if decoded.returncode != 0:
            return []
        step = 8000 * 2 * 80 // 1000
        return [measure_pcm_s16le(decoded.stdout[pos:pos + step], 8000)
                for pos in range(0, len(decoded.stdout), step)]
    except (OSError, subprocess.TimeoutExpired):
        return []


def notify_desktop(title: str, body: str, urgency: str = "normal", timeout_ms: int = 4500) -> None:
    """Send a clean synchronous desktop notification on Hyprland/Dunst."""
    notify = shutil.which("notify-send")
    if not notify:
        return
    try:
        subprocess.run(
            [
                notify,
                "-a",
                "OROS",
                "-u",
                urgency,
                "-t",
                str(timeout_ms),
                "-h",
                "string:x-canonical-private-synchronous:oros-wake",
                title,
                body[:260],
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=3,
        )
    except (OSError, subprocess.TimeoutExpired):
        pass


def open_or_focus_oros_ui() -> bool:
    """Focus an existing OROS window in Hyprland or open http://127.0.0.1:8000."""
    existing = find_window("OROS")
    if existing and existing.get("address"):
        res = focus_window(existing["address"])
        if res.get("ok"):
            return True
    url = os.getenv("OROS_WEB_URL", "http://127.0.0.1:8000")
    return bool(open_url(url).get("ok"))


def _create_voice_conversation() -> int | None:
    """Open a new Chat thread for each explicit wake-word activation."""
    try:
        CHAT_DB.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(CHAT_DB, timeout=15)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id INTEGER NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                payload TEXT,
                created_at REAL NOT NULL,
                FOREIGN KEY(conversation_id) REFERENCES conversations(id)
            )
        """)
        now = time.time()
        title = f"OROS · Voz Global · {time.strftime('%d/%m %H:%M', time.localtime(now))}"
        cur = conn.execute(
            "INSERT INTO conversations(title, created_at, updated_at) VALUES(?,?,?)",
            (title, now, now),
        )
        cid = int(cur.lastrowid)
        conn.commit()
        conn.close()
        return cid
    except sqlite3.Error:
        return None


def _load_recent_voice_history(conversation_id: int | None, limit: int = 8) -> list[dict[str, str]]:
    if not conversation_id:
        return []
    try:
        conn = sqlite3.connect(CHAT_DB, timeout=15)
        rows = conn.execute(
            "SELECT role, content FROM messages WHERE conversation_id=? ORDER BY id DESC LIMIT ?",
            (conversation_id, limit),
        ).fetchall()
        conn.close()
        return [{"role": r[0], "content": r[1]} for r in reversed(rows)]
    except sqlite3.Error:
        return []


def _save_voice_turn(
    conversation_id: int | None,
    user_text: str,
    result: dict[str, Any],
    *,
    user_payload: dict[str, Any] | None = None,
) -> None:
    if not conversation_id:
        return
    try:
        conn = sqlite3.connect(CHAT_DB, timeout=15)
        now = time.time()
        conn.execute(
            "INSERT INTO messages(conversation_id,role,content,payload,created_at) VALUES(?,?,?,?,?)",
            (conversation_id, "user", user_text, json.dumps(user_payload, ensure_ascii=False) if user_payload else None, now),
        )
        conn.execute(
            "INSERT INTO messages(conversation_id,role,content,payload,created_at) VALUES(?,?,?,?,?)",
            (conversation_id, "assistant", result.get("answer", ""), json.dumps(result, ensure_ascii=False), now + 0.001),
        )
        conn.execute("UPDATE conversations SET updated_at=? WHERE id=?", (now, conversation_id))
        conn.commit()
        conn.close()
    except sqlite3.Error:
        pass


def write_wake_status(
    state: str,
    *,
    last_heard: str = "",
    last_reply: str = "",
    error: str = "",
    audio_level: float = 0.0,
    pitch_hz: float = 0.0,
) -> None:
    with _STATUS_LOCK:
        STATUS_FILE.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "running": state != "stopped",
            "pid": os.getpid() if state != "stopped" else None,
            "state": state,
            "wake_word": "OROS",
            "last_heard": last_heard,
            "last_reply": last_reply[:300],
            "error": error,
            "audio_level": max(0.0, min(1.0, audio_level)),
            "pitch_hz": max(0.0, pitch_hz),
            "updated_at": time.time(),
        }
        tmp = STATUS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, STATUS_FILE)


def read_wake_status() -> dict[str, Any]:
    """Read live status of the always-on wake daemon and verify its PID is alive."""
    default = {
        "running": False,
        "pid": None,
        "state": "stopped",
        "wake_word": "OROS",
        "last_heard": "",
        "last_reply": "",
        "error": "",
        "audio_level": 0.0,
        "pitch_hz": 0.0,
        "updated_at": None,
    }
    if not STATUS_FILE.is_file():
        return default
    try:
        data = json.loads(STATUS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default

    pid = data.get("pid")
    alive = False
    if isinstance(pid, int) and pid > 0:
        try:
            os.kill(pid, 0)
            alive = True
        except OSError:
            alive = False
    if not alive:
        data["running"] = False
        data["state"] = "stopped"
        data["pid"] = None
    else:
        data["running"] = True
    return {**default, **data}


class WakeDaemon:
    """Continuous PipeWire microphone listener that wakes whenever 'OROS' is spoken."""

    def __init__(self) -> None:
        self._stop = False
        self._recorder: subprocess.Popen[bytes] | None = None
        self._min_rms = float(os.getenv("OROS_WAKE_MIN_RMS", "0.014"))
        self._silence_frames = int(float(os.getenv("OROS_WAKE_SILENCE_S", "0.7")) * 1000 / FRAME_MS)
        self._max_utterance_frames = int(14.0 * 1000 / FRAME_MS)
        self._active_until = 0.0
        self._followup_seconds = max(0.0, float(os.getenv("OROS_WAKE_FOLLOWUP_S", "30")))
        self._cooldown_until = 0.0
        self._last_heard = ""
        self._last_reply = ""
        self._last_reply_at = 0.0
        self._speak_lock = threading.Lock()
        self._wake_chime = generate_chime_wav("wake")
        self._ack_chime = generate_chime_wav("ack")
        self._conversation_id = None
        self._session_id: str | None = None

    def _apply_followup_window(self) -> None:
        """Optionally keep a brief follow-up window after a reply when explicitly configured."""
        followup = float(getattr(self, "_followup_seconds", 0.0))
        self._active_until = (time.monotonic() + followup) if followup > 0.0 else 0.0

    def _is_echo_of_last_reply(self, text: str) -> bool:
        """Ignore speaker echo picked up by the microphone right after OROS finishes speaking."""
        last_reply = str(getattr(self, "_last_reply", "") or "")
        last_reply_at = float(getattr(self, "_last_reply_at", 0.0))
        if not last_reply or (time.monotonic() - last_reply_at) > 10.0:
            return False
        heard_tokens = {tok for tok in re.findall(r"[0-9a-zA-ZÀ-ÿ]+", (text or "").casefold()) if len(tok) >= 3}
        if len(heard_tokens) < 2:
            return False
        reply_tokens = {tok for tok in re.findall(r"[0-9a-zA-ZÀ-ÿ]+", last_reply.casefold()) if len(tok) >= 3}
        if not reply_tokens:
            return False
        overlap = sum(1 for tok in heard_tokens if tok in reply_tokens)
        return (overlap / len(heard_tokens)) >= 0.55

    def stop(self, *_args: Any) -> None:
        self._stop = True
        self._stop_recorder()

    def _start_recorder(self) -> subprocess.Popen[bytes]:
        pw_record = shutil.which("pw-record")
        if pw_record:
            cmd = [pw_record, "--raw", "--rate=16000", "--channels=1", "--format=s16", "-"]
        elif shutil.which("parecord"):
            cmd = ["parecord", "--rate=16000", "--channels=1", "--format=s16le", "--raw"]
        else:
            raise RuntimeError("Nenhum gravador PipeWire/PulseAudio (pw-record ou parecord) encontrado.")
        return subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            bufsize=FRAME_BYTES * 2,
        )

    def _stop_recorder(self) -> None:
        if self._recorder is not None:
            try:
                self._recorder.terminate()
                self._recorder.wait(timeout=2)
            except Exception:
                try:
                    self._recorder.kill()
                except Exception:
                    pass
            self._recorder = None

    def _drain_recorder_buffer(self, *, settle_s: float = 0.45, cooldown_s: float = 0.85) -> None:
        """Restart recorder cleanly after speaking so buffered echo audio is discarded."""
        self._stop_recorder()
        if settle_s > 0:
            time.sleep(settle_s)
        self._cooldown_until = time.monotonic() + cooldown_s

    def _speak(self, text: str, *, drain: bool = True) -> None:
        if is_ui_voice_active():
            return
        with self._speak_lock:
            if is_ui_voice_active():
                return
            write_wake_status("synthesizing", last_heard=self._last_heard, last_reply=text)
            self._stop_recorder()
            try:
                manager = get_voice_manager()
                stream_edge = (manager.config.get().provider_id == "edge" and
                               (shutil.which("mpv") or shutil.which("ffplay")))
                if stream_edge:
                    played = play_mp3_stream(
                        manager.stream(text),
                        on_start=lambda: write_wake_status("speaking", last_heard=self._last_heard,
                                                           last_reply=text),
                    )
                    if not played:
                        write_wake_status("error", last_heard=self._last_heard,
                                          last_reply="Falha ao reproduzir a voz.")
                    if played:
                        self._last_reply_at = time.monotonic()
                    if drain:
                        self._drain_recorder_buffer()
                    return
                result = manager.synthesize(text)
            except Exception as exc:
                write_wake_status("error", last_heard=self._last_heard, last_reply=str(exc))
                result = None
            if result is not None and result.audio and not is_ui_voice_active():
                audio, mime = result.audio, result.mime_type
                fmt = "wav" if "wav" in mime else "mp3"
                features = speech_playback_features(audio)
                monitor_done = threading.Event()
                write_wake_status("speaking", last_heard=self._last_heard, last_reply=text)

                def _monitor_voice() -> None:
                    started = time.monotonic()
                    while not monitor_done.is_set():
                        index = int((time.monotonic() - started) / 0.08)
                        if index >= len(features):
                            break
                        level, pitch = features[index]
                        write_wake_status("speaking", last_heard=self._last_heard,
                                          last_reply=text, audio_level=level, pitch_hz=pitch)
                        monitor_done.wait(0.08)

                monitor = threading.Thread(target=_monitor_voice, name="oros-wake-voice-level", daemon=True)
                if features:
                    monitor.start()
                try:
                    play_audio_bytes(audio, fmt=fmt)
                finally:
                    monitor_done.set()
                    if features:
                        monitor.join(timeout=0.2)
                    write_wake_status("speaking", last_heard=self._last_heard, last_reply=text)
                self._last_reply_at = time.monotonic()
            if drain:
                self._drain_recorder_buffer()

    def _handle_command(self, command: str, *, stt_info: dict[str, Any] | None = None) -> None:
        from contextlib import nullcontext
        from backend.observability.tracing import get_active_tracer, trace_scope

        self._last_heard = command
        if STOP_SESSION_PATTERN.match(command):
            self._active_until = 0.0
            write_wake_status("listening", last_heard=command, last_reply=self._last_reply)
            return

        if UI_OPEN_PATTERN.search(command):
            open_or_focus_oros_ui()
            reply = "Interface do OROS aberta na tela."
            self._last_reply = reply
            notify_desktop("OROS", reply)
            self._speak(reply)
            self._apply_followup_window()
            return

        write_wake_status("processing", last_heard=command, last_reply=self._last_reply)
        history = _load_recent_voice_history(self._conversation_id)
        if self._conversation_id and not self._session_id:
            self._session_id = f"wake_{self._conversation_id}"

        tracer = get_active_tracer()
        if tracer is None:
            try:
                from backend.app.bootstrap import get_application

                tracer = get_application().tracer
            except Exception:
                tracer = None

        trace_id: str | None = None
        if tracer is not None:
            trace_id = tracer.start_trace(
                channel="wake_daemon",
                origin="wake_daemon",
                title=command[:140],
                input_summary=command,
                conversation_id=self._conversation_id,
                session_id=self._session_id,
                metadata={"wake_pid": os.getpid()},
            )

        def _on_orch_event(ev: dict[str, Any]) -> None:
            if ev.get("type") == "prompt" and ev.get("text"):
                prompt_text = str(ev["text"])
                notify_desktop("OROS · Terminal", prompt_text, urgency="critical", timeout_ms=7000)
                self._speak(prompt_text, drain=False)

        notify_desktop("OROS · Processando", command, timeout_ms=4000)
        scope_cm = (
            trace_scope(
                trace_id=trace_id,
                channel="wake_daemon",
                origin="wake_daemon",
                conversation_id=self._conversation_id,
                session_id=self._session_id,
            )
            if tracer is not None and trace_id
            else nullcontext()
        )
        with scope_cm:
            if tracer is not None and trace_id and stt_info is not None:
                with tracer.span(
                    "wake.stt",
                    component="wake_daemon",
                    session_id=self._session_id,
                    conversation_id=self._conversation_id,
                    attributes={
                        "raw_text": stt_info.get("raw_text"),
                        "normalized_text": stt_info.get("text"),
                        "confidence": stt_info.get("confidence"),
                        "asr_engine": stt_info.get("engine") or stt_info.get("asr_engine"),
                        "latency_ms": stt_info.get("latency_ms"),
                    },
                ):
                    pass

            try:
                try:
                    from backend.app.bootstrap import get_application

                    _app = get_application()
                    if getattr(_app.context.config_manager, "_repository", None) is not None:
                        _app.context.config_manager.reload()
                except Exception:
                    pass
                result = run_orchestrator(
                    command,
                    history=history,
                    voice_mode=True,
                    on_event=_on_orch_event,
                    origin="wake_daemon",
                    conversation_id=self._conversation_id,
                    session_id=self._session_id,
                )
            except Exception as exc:
                print(f"[OROS Wake] Orchestrator error: {exc}", flush=True)
                if tracer is not None and trace_id:
                    tracer.finish_trace(trace_id, status="failed", error=str(exc))
                write_wake_status("error", last_heard=command, last_reply=self._last_reply, error=str(exc))
                notify_desktop("OROS · Erro", str(exc)[:180], urgency="critical", timeout_ms=6000)
                self._speak("Ocorreu um erro ao processar o pedido. Verifique o serviço ou tente novamente.", drain=True)
                self._apply_followup_window()
                write_wake_status("listening", last_heard=self._last_heard, last_reply=self._last_reply, error=str(exc))
                return

            answer = (result.get("answer") or "Não consegui processar isso agora. Pode repetir?").strip()
            self._last_reply = answer
            user_meta = {
                **({"trace_id": trace_id} if trace_id else {}),
                **(
                    {
                        "raw_text": stt_info.get("raw_text"),
                        "confidence": stt_info.get("confidence"),
                        "asr_engine": stt_info.get("engine") or stt_info.get("asr_engine"),
                    }
                    if stt_info
                    else {}
                ),
            } or None
            persist_cm = (
                tracer.span("wake.persist", component="wake_daemon", conversation_id=self._conversation_id)
                if tracer is not None and trace_id
                else nullcontext()
            )
            with persist_cm:
                _save_voice_turn(self._conversation_id, command, result, user_payload=user_meta)

            notify_desktop("OROS", answer, timeout_ms=7000)
            pending_approvals = result.get("pending_approvals") or []
            if pending_approvals:
                labels = ", ".join(str(p.get("action") or p.get("resource") or "") for p in pending_approvals[:2])
                notify_desktop("OROS · Aprovação Pendente", f"Aprove em Tasks: {labels}", timeout_ms=7000)

            tts_cm = (
                tracer.span("wake.tts", component="wake_daemon", attributes={"text_len": len(answer)})
                if tracer is not None and trace_id
                else nullcontext()
            )
            with tts_cm:
                self._speak(answer, drain=True)

            if tracer is not None and trace_id:
                tools_used = result.get("tools_used") or []
                if pending_approvals:
                    tracer.update_trace(
                        trace_id,
                        status="awaiting_approval",
                        task_id=pending_approvals[0].get("task_id"),
                        approval_id=pending_approvals[0].get("id"),
                        output_summary=answer,
                    )
                elif result.get("error"):
                    tracer.finish_trace(trace_id, status="failed", output_summary=answer, error=str(result.get("error")))
                elif any(t.get("verification_status") == "unverified" for t in tools_used):
                    tracer.finish_trace(trace_id, status="unverified", verification_status="unverified", output_summary=answer)
                else:
                    tracer.finish_trace(trace_id, status="completed", output_summary=answer)

            self._apply_followup_window()
            write_wake_status("listening", last_heard=self._last_heard, last_reply=self._last_reply)

    def _process_utterance(self, pcm_bytes: bytes) -> None:
        if is_ui_voice_active():
            self._active_until = 0.0
            return
        if len(pcm_bytes) < SAMPLE_RATE * SAMPLE_WIDTH * 0.35:
            return
        wav_bytes = pcm16_to_wav_bytes(pcm_bytes)
        stt = transcribe_audio(wav_bytes, mime_type="audio/wav", language="pt", wake_mode=True)
        if is_ui_voice_active():
            self._active_until = 0.0
            return
        if not stt.get("ok") or stt.get("empty"):
            print(
                f"[OROS Wake] STT skipped: ok={stt.get('ok')} empty={stt.get('empty')} "
                f"dur={stt.get('duration_s')} err={stt.get('error', '')}",
                flush=True,
            )
            return
        text = (stt.get("text") or "").strip()
        if len(text) < 2:
            return

        print(f"[OROS Wake] Heard: {text!r}", flush=True)
        now = time.monotonic()
        in_active_window = now < self._active_until
        woke, command = extract_wake_command(text)

        if not woke and not in_active_window:
            return

        if not woke and self._is_echo_of_last_reply(text):
            print(f"[OROS Wake] Ignored speaker echo: {text!r}", flush=True)
            return

        if stt.get("requires_confirmation"):
            if woke and (not command or len(command) < 2):
                print(f"[OROS Wake] Accepted bare wake with low ASR confidence: {text!r}", flush=True)
            else:
                prompt = stt.get("confirmation_prompt") or "Não entendi com segurança. Repita o comando."
                notify_desktop("OROS · Confirmação necessária", prompt, timeout_ms=7000)
                self._speak(prompt)
                self._active_until = time.monotonic() + 10.0
                return

        if woke:
            self._conversation_id = _create_voice_conversation()
            self._session_id = f"wake_{self._conversation_id or os.getpid()}"
            self._last_heard = text
            print(f"[OROS Wake] Triggered! command={command!r}", flush=True)
            if command and len(command) >= 2:
                self._active_until = 0.0
                play_audio_bytes(self._wake_chime, fmt="wav")
                self._handle_command(command, stt_info=stt)
            else:
                # User called "OROS" and paused -> confirm activation and listen for command
                write_wake_status("activated", last_heard=text, last_reply=self._last_reply)
                play_audio_bytes(self._wake_chime, fmt="wav")
                notify_desktop("OROS ativado", "Pode falar seu comando...", timeout_ms=5000)
                self._active_until = time.monotonic() + 10.0
                self._drain_recorder_buffer(settle_s=0.0, cooldown_s=0.15)
        elif in_active_window:
            self._active_until = 0.0
            play_audio_bytes(self._ack_chime, fmt="wav")
            self._handle_command(text, stt_info=stt)

    def run(self) -> None:
        signal.signal(signal.SIGINT, self.stop)
        signal.signal(signal.SIGTERM, self.stop)

        PID_FILE.parent.mkdir(parents=True, exist_ok=True)
        PID_FILE.write_text(str(os.getpid()), encoding="utf-8")

        write_wake_status("warming")
        warmup_stt_async()
        warmup_llm_async()
        write_wake_status("listening")
        notify_desktop("OROS · Escuta Global Ativa", 'Diga "OROS" a qualquer momento para conversar.', timeout_ms=4000)

        pre_buffer: deque[bytes] = deque(maxlen=6)  # 600ms rolling pre-roll
        speech_frames: list[bytes] = []
        capturing = False
        silent_count = 0
        voiced_streak = 0
        noise_floor = 0.02
        calibration_samples: list[float] = []
        calibrated = False
        last_level_update = 0.0

        try:
            while not self._stop:
                if self._recorder is None or self._recorder.poll() is not None:
                    self._recorder = self._start_recorder()
                    pre_buffer.clear()
                    speech_frames.clear()
                    capturing = False
                    silent_count = 0
                    voiced_streak = 0
                    calibration_samples = []
                    calibrated = False

                assert self._recorder.stdout is not None
                chunk = self._recorder.stdout.read(FRAME_BYTES)
                if not chunk or len(chunk) < FRAME_BYTES:
                    time.sleep(0.05)
                    continue

                if is_ui_voice_active():
                    if capturing:
                        write_wake_status("listening", last_heard=self._last_heard, last_reply=self._last_reply)
                    pre_buffer.clear()
                    speech_frames.clear()
                    capturing = False
                    silent_count = 0
                    voiced_streak = 0
                    self._active_until = 0.0
                    continue

                if time.monotonic() < self._cooldown_until:
                    continue

                if self._active_until and time.monotonic() >= self._active_until:
                    self._active_until = 0.0
                    if read_wake_status().get("state") == "activated":
                        write_wake_status("listening", last_heard=self._last_heard, last_reply=self._last_reply)

                samples = np.frombuffer(chunk, dtype=np.int16).astype(np.float32) / 32768.0
                rms = float(math.sqrt(float(np.mean(samples * samples))) + 1e-9)

                # Calibrate real room noise floor over the first 400ms (4 frames)
                if not calibrated:
                    calibration_samples.append(rms)
                    if len(calibration_samples) >= 4:
                        noise_floor = min(0.04, float(np.median(calibration_samples)))
                        calibrated = True
                        print(f"[OROS Wake] Calibrated noise_floor={noise_floor:.4f}", flush=True)
                    continue

                start_threshold = max(self._min_rms, noise_floor * 1.90)
                keep_threshold = max(self._min_rms * 0.8, noise_floor * 1.35)

                if not capturing:
                    pre_buffer.append(chunk)
                    if rms > start_threshold:
                        voiced_streak += 1
                        if voiced_streak >= 2:
                            capturing = True
                            speech_frames = list(pre_buffer)
                            silent_count = 0
                            write_wake_status("hearing", last_heard=self._last_heard, last_reply=self._last_reply)
                    else:
                        voiced_streak = 0
                        noise_floor = noise_floor * 0.92 + rms * 0.08
                else:
                    speech_frames.append(chunk)
                    if time.monotonic() - last_level_update >= 0.10:
                        level = min(1.0, max(0.0, (rms - noise_floor) * 10.0))
                        write_wake_status("hearing", last_heard=self._last_heard, last_reply=self._last_reply, audio_level=level)
                        last_level_update = time.monotonic()
                    if rms > keep_threshold:
                        silent_count = 0
                    else:
                        silent_count += 1

                    if silent_count >= self._silence_frames or len(speech_frames) >= self._max_utterance_frames:
                        utterance = b"".join(speech_frames)
                        speech_frames = []
                        pre_buffer.clear()
                        capturing = False
                        silent_count = 0
                        voiced_streak = 0
                        try:
                            write_wake_status("recognizing", last_heard=self._last_heard, last_reply=self._last_reply)
                            self._process_utterance(utterance)
                            if read_wake_status().get("state") == "recognizing":
                                write_wake_status("listening", last_heard=self._last_heard, last_reply=self._last_reply)
                        except Exception as exc:
                            print(f"[OROS Wake] Error: {exc}", flush=True)
                            write_wake_status("listening", last_heard=self._last_heard, error=str(exc))
        finally:
            self._stop_recorder()
            write_wake_status("stopped", last_heard=self._last_heard, last_reply=self._last_reply)
            PID_FILE.unlink(missing_ok=True)


def start_wake_daemon_process() -> dict[str, Any]:
    """Spawn the wake daemon as a detached background process if not already running."""
    status = read_wake_status()
    if status.get("running"):
        return {"ok": True, "already_running": True, **status}
    python_bin = str(ROOT / ".venv" / "bin" / "python")
    if not Path(python_bin).is_file():
        python_bin = sys.executable
    log_path = ROOT / "data" / "wake-daemon.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_file = open(log_path, "ab")
    subprocess.Popen(
        [python_bin, "-m", "backend.wake_daemon"],
        cwd=str(ROOT),
        stdout=log_file,
        stderr=log_file,
        start_new_session=True,
    )
    time.sleep(0.5)
    return {"ok": True, "already_running": False, **read_wake_status()}


def stop_wake_daemon_process() -> dict[str, Any]:
    """Stop the running wake daemon process cleanly."""
    status = read_wake_status()
    pid = status.get("pid")
    if not status.get("running") or not pid:
        return {"ok": True, "running": False, "state": "stopped"}
    try:
        os.kill(int(pid), signal.SIGTERM)
        for _ in range(20):
            time.sleep(0.1)
            try:
                os.kill(int(pid), 0)
            except OSError:
                break
    except OSError:
        pass
    return {"ok": True, **read_wake_status()}


def main() -> None:
    WakeDaemon().run()


if __name__ == "__main__":
    main()
