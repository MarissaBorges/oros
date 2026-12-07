"""Level 2 automated benchmark measuring WER, CER, partial/final latency, CPU/RAM/VRAM across languages and noise."""

from __future__ import annotations

import argparse
import array
import io
import json
import os
import random
import statistics
import sys
import time
import wave
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend import voice as voice_mod
from backend.config.config_manager import ConfigManager
from backend.contracts.voice import AsrEventType
from backend.runtime.background.resource_manager import default_linux_probe
from backend.speech.metrics import compute_cer, compute_wer
from backend.speech.realtime import SimulatedAudioCapture, WindowedStreamingAsrEngine
from tests.benchmarks.benchmark_voice_models_f02 import _gpu_snapshot, _rss_mb

DEFAULT_MANIFEST = ROOT / "tests" / "benchmarks" / "corpus_manifest_v2.json"


def _inject_noise(wav_bytes: bytes, snr_db: float | None) -> bytes:
    if snr_db is None:
        return wav_bytes
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        rate, sw, ch = wf.getframerate(), wf.getsampwidth(), wf.getnchannels()
        raw = wf.readframes(wf.getnframes())
    if sw != 2 or ch != 1:
        return wav_bytes
    arr = array.array("h")
    arr.frombytes(raw)
    samples = list(arr)
    rms = (sum(s * s for s in samples) / max(1, len(samples))) ** 0.5
    noise_amp = rms / (10.0 ** (snr_db / 20.0))
    rng = random.Random(2026)
    noisy = [max(-32768, min(32767, int(s + rng.gauss(0.0, noise_amp)))) for s in samples]
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(array.array("h", noisy).tobytes())
    return buf.getvalue()


def run_level2_benchmark(
    *,
    manifest_path: Path = DEFAULT_MANIFEST,
    human_manifest_path: Path | None = None,
    model_size: str = "small",
) -> dict[str, Any]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    source_type = "synthetic_piper_corpus_v2"
    samples_spec = list(manifest.get("samples") or [])
    if human_manifest_path is not None:
        source_type = f"human_manifest:{human_manifest_path}"
        samples_spec = json.loads(human_manifest_path.read_text(encoding="utf-8"))

    cfg = ConfigManager(legacy_json_path=None)
    cfg.load()
    cfg.update({"speech": {"default_model": model_size}, "voice": {"asr": {"partial_interval_ms": 480}}})

    asr = WindowedStreamingAsrEngine(cfg)
    rss_before = _rss_mb()
    gpu_before = _gpu_snapshot()
    sys_before = default_linux_probe()

    rows: list[dict[str, Any]] = []
    for idx, item in enumerate(samples_spec, start=1):
        if "audio_path" in item:
            wav_bytes = Path(item["audio_path"]).expanduser().read_bytes()
        else:
            spoken = voice_mod.clean_for_speech(item["reference"], for_piper=True)
            wav_bytes, _, err = voice_mod.synthesize_speech_with_mime(spoken, voice=item["voice"])
            if err or not wav_bytes:
                raise RuntimeError(f"Synthesis failed for {item['id']}: {err}")
            wav_bytes = _inject_noise(wav_bytes, item.get("noise_snr_db"))

        sim = SimulatedAudioCapture(sample_rate=16000, frame_ms=20)
        sim.start()
        sim.push_wav_bytes(wav_bytes)
        sim.stop()

        lang_mode = "pt" if item.get("language") == "pt" else "auto"
        asr.start_turn(session_id="lvl2_bench", turn_id=idx, language=lang_mode)
        partial_lats: list[float] = []
        while True:
            frame = sim.read_frame(timeout=0.01)
            if frame is None:
                break
            for ev in asr.push_frame(frame):
                if ev.event_type == AsrEventType.PARTIAL:
                    partial_lats.append(ev.latency_ms)

        finals = asr.end_turn()
        final_ev = next((e for e in finals if e.event_type == AsrEventType.FINAL), None)
        hyp = final_ev.text if final_ev is not None else ""
        final_ms = final_ev.latency_ms if final_ev is not None else 0.0
        wer = compute_wer(item["reference"], hyp, fold_accents=True)
        cer = compute_cer(item["reference"], hyp, fold_accents=True)
        rows.append(
            {
                "id": item.get("id", f"sample_{idx}"),
                "language": item.get("language", "unknown"),
                "condition": item.get("condition", "unknown"),
                "detected_language": final_ev.language if final_ev else None,
                "reference": item["reference"],
                "hypothesis": hyp,
                "wer": wer,
                "cer": cer,
                "partial_latencies_ms": partial_lats,
                "final_latency_ms": final_ms,
            }
        )

    asr.unload()
    rss_after = _rss_mb()
    gpu_after = _gpu_snapshot()
    sys_after = default_linux_probe()

    by_lang: dict[str, dict[str, Any]] = {}
    for lang in sorted({r["language"] for r in rows}):
        subset = [r for r in rows if r["language"] == lang]
        by_lang[lang] = {
            "count": len(subset),
            "avg_wer": round(statistics.mean(r["wer"] for r in subset), 4),
            "avg_cer": round(statistics.mean(r["cer"] for r in subset), 4),
            "avg_final_latency_ms": round(statistics.mean(r["final_latency_ms"] for r in subset), 2),
        }

    by_condition: dict[str, dict[str, Any]] = {}
    for cond in sorted({r["condition"] for r in rows}):
        subset = [r for r in rows if r["condition"] == cond]
        by_condition[cond] = {
            "count": len(subset),
            "avg_wer": round(statistics.mean(r["wer"] for r in subset), 4),
            "avg_final_latency_ms": round(statistics.mean(r["final_latency_ms"] for r in subset), 2),
        }

    all_partials = [p for r in rows for p in r["partial_latencies_ms"]]
    all_finals = [r["final_latency_ms"] for r in rows]
    return {
        "benchmark_level": "level_2_automated",
        "manifest_version": manifest.get("manifest_version"),
        "source_type": source_type,
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "model": f"faster-whisper-{model_size}",
        "device": cfg.get().speech.device,
        "compute_type": cfg.get().speech.compute_type,
        "hardware": {
            "gpu_name": gpu_after.get("name"),
            "gpu_compute_cap": gpu_after.get("compute_cap"),
            "vram_used_mb": gpu_after.get("used_mib"),
            "rss_before_mb": rss_before,
            "rss_after_mb": rss_after,
            "cpu_percent_after": sys_after.cpu_percent,
            "ram_percent_before": sys_before.ram_percent,
            "ram_percent_after": sys_after.ram_percent,
        },
        "summary": {
            "samples": len(rows),
            "avg_wer": round(statistics.mean(r["wer"] for r in rows), 4),
            "avg_cer": round(statistics.mean(r["cer"] for r in rows), 4),
            "avg_partial_ms": round(statistics.mean(all_partials), 2) if all_partials else None,
            "avg_final_ms": round(statistics.mean(all_finals), 2) if all_finals else None,
            "by_language": by_lang,
            "by_condition": by_condition,
        },
        "details": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Level 2 automated voice benchmark.")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--human-manifest", type=Path, default=None)
    parser.add_argument("--model", default="small")
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()

    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    result = run_level2_benchmark(
        manifest_path=args.manifest,
        human_manifest_path=args.human_manifest,
        model_size=args.model,
    )
    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
