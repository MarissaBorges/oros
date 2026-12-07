#!/usr/bin/env python3
"""Interactive Level 3 real-hardware (or --simulate) voice session test CLI."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.bootstrap import create_application
from backend.speech.realtime.interactive_session import InteractiveVoiceRunner


def main() -> int:
    parser = argparse.ArgumentParser(description="O.R.O.S. Interactive Realtime Voice Session Test (Level 3)")
    parser.add_argument("--profile", choices=("local", "hybrid"), default=None)
    parser.add_argument("--language", choices=("auto", "pt", "en"), default="auto")
    parser.add_argument("--input-device", default=None)
    parser.add_argument("--output-device", default=None)
    parser.add_argument("--simulate", action="store_true", help="Run deterministic simulated session without mic/speaker")
    parser.add_argument("--duration", type=float, default=15.0, help="Live listening duration in seconds")
    parser.add_argument("--persist-audio", action="store_true", help="Persist recorded PCM WAV (requires --consent)")
    parser.add_argument("--consent", action="store_true", help="Explicit user consent for audio persistence")
    parser.add_argument("--audio-out", type=Path, default=None)
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()

    if args.persist_audio and not args.consent:
        print("Erro: --persist-audio exige --consent explícito.", file=sys.stderr)
        return 2

    app = create_application(auto_start=True, recover_on_start=False)
    try:
        vr = app.voice_runtime
        if args.profile is not None:
            vr.switch_profile(args.profile, reason="cli_flag")

        def _hud(ev: dict) -> None:
            etype = ev.get("event_type", "")
            payload = ev.get("payload") or {}
            if etype == "voice.state_changed":
                print(f"[STATE] -> {payload.get('state')} ({payload.get('reason', '')})", flush=True)
            elif etype == "voice.asr_partial":
                print(f"[PARTIAL] {payload.get('text', '')}", flush=True)
            elif etype == "voice.asr_final":
                print(f"[FINAL] ({payload.get('language')}) {payload.get('text', '')}", flush=True)
            elif etype == "voice.barge_in":
                print(f"[BARGE-IN] {payload.get('latency_ms')} ms", flush=True)
            elif etype == "voice.error":
                print(f"[ERROR] {payload.get('error')}", flush=True)

        runner = InteractiveVoiceRunner(
            vr,
            persist_audio=args.persist_audio,
            consent=args.consent,
            audio_out_path=args.audio_out,
            on_hud_event=_hud,
        )
        if args.simulate:
            report = runner.run_simulated_session(language=args.language)
        else:
            sub_id, sub_q = vr.dispatcher.subscribe(maxsize=256)
            vr.start_session(
                input_device=args.input_device,
                output_device=args.output_device,
                language=args.language,
            )
            print(f"Sessão ao vivo iniciada ({args.duration:.1f}s). Pressione Ctrl+C para encerrar.", flush=True)
            events = []
            deadline = time.monotonic() + max(1.0, args.duration)
            try:
                while time.monotonic() < deadline:
                    ev = sub_q.get(timeout=0.2)
                    if ev is not None:
                        events.append(ev)
                        _hud(ev)
            except KeyboardInterrupt:
                pass
            finally:
                status = vr.stop_session()
                vr.dispatcher.unsubscribe(sub_id)
            report = {
                "mode": "live_hardware",
                "audio_persisted": False,
                "status": status.model_dump(mode="json"),
                "metrics": vr.metrics_snapshot(),
                "events_captured": len(events),
                "events": events,
            }

        if args.json_out is not None:
            args.json_out.parent.mkdir(parents=True, exist_ok=True)
            args.json_out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(json.dumps({"mode": report["mode"], "events_captured": report["events_captured"]}, ensure_ascii=False))
        return 0
    finally:
        app.stop()


if __name__ == "__main__":
    raise SystemExit(main())
