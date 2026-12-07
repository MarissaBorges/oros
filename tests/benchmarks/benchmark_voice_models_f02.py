"""Real hardware benchmark for ASR, TTS, and joint memory budgets (Voice Runtime F02).

Measures each ASR and TTS model in an isolated subprocess so RSS and VRAM deltas
are uncontaminated by previously loaded models.
"""

from __future__ import annotations

import argparse
import array
import base64
import importlib.metadata
import io
import json
import os
import random
import shutil
import statistics
import subprocess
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
from backend.speech.asr.correction import ConservativePostCorrector, load_vocabulary
from backend.speech.asr.whisper.engine import default_cuda_ready
from backend.speech.metrics import compute_cer, compute_key_term_recall, compute_wer

VOICES_DIR = ROOT / "data" / "voices"


def _rss_mb() -> float:
    try:
        for line in Path("/proc/self/status").read_text(encoding="utf-8").splitlines():
            if line.startswith("VmRSS:"):
                return round(int(line.split()[1]) / 1024.0, 2)
    except (OSError, ValueError, IndexError):
        pass
    return 0.0


def _gpu_snapshot() -> dict[str, Any]:
    smi = shutil.which("nvidia-smi")
    if not smi:
        return {"available": False, "name": None, "total_mib": 0, "free_mib": 0, "used_mib": 0, "compute_cap": None}
    try:
        proc = subprocess.run(
            [
                smi,
                "--query-gpu=name,memory.total,memory.free,memory.used,driver_version,compute_cap",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=3,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            parts = [p.strip() for p in proc.stdout.strip().splitlines()[0].split(",")]
            return {
                "available": True,
                "name": parts[0],
                "total_mib": int(parts[1]),
                "free_mib": int(parts[2]),
                "used_mib": int(parts[3]),
                "driver_version": parts[4],
                "compute_cap": parts[5],
            }
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
        pass
    return {"available": False, "name": None, "total_mib": 0, "free_mib": 0, "used_mib": 0, "compute_cap": None}


def _probe_environment() -> dict[str, Any]:
    pkgs = {}
    for name in (
        "faster-whisper",
        "ctranslate2",
        "piper-tts",
        "onnxruntime",
        "onnxruntime-gpu",
        "torch",
        "kokoro",
        "kokoro-onnx",
        "qwen-asr",
        "openai",
        "sounddevice",
        "webrtcvad",
        "silero-vad",
    ):
        try:
            pkgs[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            pkgs[name] = None

    piper_voices = sorted(p.stem for p in VOICES_DIR.glob("*.onnx")) if VOICES_DIR.is_dir() else []
    en_piper_voices = [v for v in piper_voices if v.startswith("en_")]
    return {
        "python": sys.version.split()[0],
        "gpu": _gpu_snapshot(),
        "cuda_ctranslate2_ready": default_cuda_ready(),
        "packages": pkgs,
        "installed_piper_voices": piper_voices,
        "installed_en_piper_voices": en_piper_voices,
        "candidates_unavailable_offline": [
            name
            for name in ("qwen-asr", "kokoro", "kokoro-onnx", "torch", "onnxruntime-gpu")
            if pkgs.get(name) is None
        ],
    }


def _add_noise_snr(wav_bytes: bytes, snr_db: float) -> bytes:
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        rate = wf.getframerate()
        sampwidth = wf.getsampwidth()
        channels = wf.getnchannels()
        raw = wf.readframes(wf.getnframes())
    if sampwidth != 2 or channels != 1:
        return wav_bytes
    arr = array.array("h")
    arr.frombytes(raw)
    samples = list(arr)
    if not samples:
        return wav_bytes
    rms = (sum(s * s for s in samples) / len(samples)) ** 0.5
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


def _slice_wav_prefix(wav_bytes: bytes, max_ms: int = 1000) -> bytes:
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        rate = wf.getframerate()
        sampwidth = wf.getsampwidth()
        channels = wf.getnchannels()
        nframes = min(wf.getnframes(), int(rate * max_ms / 1000))
        raw = wf.readframes(nframes)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sampwidth)
        wf.setframerate(rate)
        wf.writeframes(raw)
    return buf.getvalue()


def _build_samples() -> list[dict[str, Any]]:
    specs = [
        ("pt_01", "pt", "clean", "OROS, conecte os projetos NOMOS e SPECTOR usando Antigravity.", "piper:pt_BR-cadu-medium", None),
        ("pt_02", "pt", "clean", "Verifique os logs do Sentinel e do Guardian no banco SQLite.", "piper:pt_BR-faber-medium", None),
        ("pt_03", "pt", "clean", "Inspecione a pasta .config e rode os testes com pytest no Hyprland.", "piper:pt_BR-jeff-medium", None),
        ("pt_04", "pt", "noise_16db", "Carregue o modelo local e preserve a memória da GPU.", "piper:pt_BR-cadu-medium", 16.0),
        ("mixed_01", "mixed", "clean", "OROS, abra o terminal e execute status check do sistema.", "piper:pt_BR-faber-medium", None),
        # Note: EN phrases synthesized with PT-BR Piper only stress acoustic fallback because no en_US Piper voice is installed
        ("en_01", "en", "ptbr_voice_proxy", "System status check and memory report.", "piper:pt_BR-cadu-medium", None),
    ]
    built: list[dict[str, Any]] = []
    for sid, lang, cond, ref, voice_id, snr in specs:
        spoken = voice_mod.clean_for_speech(ref, for_piper=True)
        wav_bytes, _, err = voice_mod.synthesize_speech_with_mime(spoken, voice=voice_id)
        if err or not wav_bytes:
            raise RuntimeError(f"Failed building sample {sid}: {err}")
        if snr is not None:
            wav_bytes = _add_noise_snr(wav_bytes, snr)
        built.append(
            {
                "id": sid,
                "language": lang,
                "condition": cond,
                "reference": ref,
                "wav_b64": base64.b64encode(wav_bytes).decode("ascii"),
            }
        )
    return built


def _run_asr_worker(model_size: str, samples: list[dict[str, Any]]) -> dict[str, Any]:
    from faster_whisper import WhisperModel

    cfg = ConfigManager(legacy_json_path=None)
    cfg.load()
    vocab = load_vocabulary(cfg)
    corrector = ConservativePostCorrector(vocab, conservative=True)
    key_terms = vocab.all_key_terms()
    initial_prompt = vocab.build_initial_prompt()
    hotwords = vocab.build_hotwords()
    cpu_threads = min(4, max(2, (os.cpu_count() or 4) // 2))

    rss_before = _rss_mb()
    gpu_before = _gpu_snapshot()
    t0 = time.perf_counter()
    model = WhisperModel(
        model_size,
        device="cpu",
        compute_type="int8",
        cpu_threads=cpu_threads,
        num_workers=1,
        local_files_only=True,
    )
    load_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    rss_after_load = _rss_mb()
    gpu_after = _gpu_snapshot()

    rows: list[dict[str, Any]] = []
    partial_latencies: list[float] = []
    final_latencies: list[float] = []
    pt_wers: list[float] = []
    all_wers: list[float] = []
    all_cers: list[float] = []
    matched_terms = 0
    expected_terms = 0

    for item in samples:
        wav_bytes = base64.b64decode(item["wav_b64"])
        prefix_wav = _slice_wav_prefix(wav_bytes, max_ms=1000)

        tp0 = time.perf_counter()
        p_segs, _ = model.transcribe(
            io.BytesIO(prefix_wav),
            language="pt" if item["language"] == "pt" else None,
            beam_size=1,
            best_of=1,
            without_timestamps=True,
            temperature=0.0,
            vad_filter=False,
            condition_on_previous_text=False,
        )
        _ = " ".join((s.text or "").strip() for s in p_segs).strip()
        partial_ms = round((time.perf_counter() - tp0) * 1000.0, 2)
        partial_latencies.append(partial_ms)

        tf0 = time.perf_counter()
        segs, info = model.transcribe(
            io.BytesIO(wav_bytes),
            language="pt" if item["language"] == "pt" else None,
            beam_size=2,
            best_of=2,
            without_timestamps=False,
            temperature=0.0,
            vad_filter=True,
            condition_on_previous_text=False,
            initial_prompt=initial_prompt,
            hotwords=hotwords,
        )
        raw_text = " ".join((s.text or "").strip() for s in segs if (s.text or "").strip()).strip()
        final_ms = round((time.perf_counter() - tf0) * 1000.0, 2)
        final_latencies.append(final_ms)

        corrected = corrector.process(raw_text).corrected_text
        wer = compute_wer(item["reference"], corrected, fold_accents=True)
        cer = compute_cer(item["reference"], corrected, fold_accents=True)
        m, exp, _ = compute_key_term_recall(item["reference"], corrected, key_terms)
        matched_terms += m
        expected_terms += exp
        all_wers.append(wer)
        all_cers.append(cer)
        if item["language"] == "pt":
            pt_wers.append(wer)

        rows.append(
            {
                "id": item["id"],
                "expected_language": item["language"],
                "detected_language": getattr(info, "language", None),
                "language_probability": round(float(getattr(info, "language_probability", 0.0) or 0.0), 3),
                "condition": item["condition"],
                "reference": item["reference"],
                "corrected": corrected,
                "wer": wer,
                "cer": cer,
                "partial_1s_ms": partial_ms,
                "final_ms": final_ms,
            }
        )

    rss_peak = _rss_mb()
    return {
        "model": model_size,
        "engine": "faster-whisper",
        "streaming_mode": "windowed_incremental",
        "device": "cpu",
        "compute_type": "int8",
        "cpu_threads": cpu_threads,
        "load_ms": load_ms,
        "rss_before_mb": rss_before,
        "rss_after_load_mb": rss_after_load,
        "rss_peak_mb": rss_peak,
        "rss_delta_mb": round(rss_peak - rss_before, 2),
        "vram_delta_mb": max(0, gpu_after.get("used_mib", 0) - gpu_before.get("used_mib", 0)),
        "avg_partial_1s_ms": round(statistics.mean(partial_latencies), 2),
        "avg_final_ms": round(statistics.mean(final_latencies), 2),
        "p95_final_ms": round(sorted(final_latencies)[max(0, (95 * len(final_latencies) + 99) // 100 - 1)], 2),
        "pt_avg_wer": round(statistics.mean(pt_wers), 4) if pt_wers else None,
        "overall_avg_wer": round(statistics.mean(all_wers), 4),
        "overall_avg_cer": round(statistics.mean(all_cers), 4),
        "key_term_recall": round(matched_terms / expected_terms, 4) if expected_terms else 1.0,
        "offline_capable": True,
        "details": rows,
    }


def _run_tts_worker(voice_stem: str) -> dict[str, Any]:
    from piper import PiperVoice, SynthesisConfig

    onnx_path = VOICES_DIR / f"{voice_stem}.onnx"
    rss_before = _rss_mb()
    gpu_before = _gpu_snapshot()
    t0 = time.perf_counter()
    voice = PiperVoice.load(str(onnx_path))
    load_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    rss_after_load = _rss_mb()
    gpu_after = _gpu_snapshot()

    syn_cfg = SynthesisConfig(length_scale=0.98, noise_scale=0.667, noise_w_scale=0.8)
    multi_sentence = (
        "Diagnóstico concluído Senhor. A memória livre está dentro da margem segura. "
        "Deseja iniciar o próximo módulo?"
    )
    segment_texts = [
        "Pronto Senhor.",
        "Diagnóstico concluído sem erros críticos.",
        "Todos os serviços locais responderam dentro do esperado.",
    ]

    # Measure TTFA using incremental sentence chunking + PiperVoice.synthesize()
    ttfa_t0 = time.perf_counter()
    first_chunk_ms = None
    total_audio_bytes = 0
    sample_rate = 22050
    for chunk in voice.synthesize(multi_sentence, syn_config=syn_cfg):
        if first_chunk_ms is None:
            first_chunk_ms = round((time.perf_counter() - ttfa_t0) * 1000.0, 2)
        sample_rate = int(chunk.sample_rate)
        total_audio_bytes += len(chunk.audio_int16_bytes)
    full_ms = round((time.perf_counter() - ttfa_t0) * 1000.0, 2)
    audio_dur_s = total_audio_bytes / (sample_rate * 2.0)

    seg_times_ms: list[float] = []
    for seg in segment_texts:
        st0 = time.perf_counter()
        _ = list(voice.synthesize(seg, syn_config=syn_cfg))
        seg_times_ms.append(round((time.perf_counter() - st0) * 1000.0, 2))

    # Measure cooperative cancellation responsiveness after first chunk
    ct0 = time.perf_counter()
    chunks_before_cancel = 0
    for _chunk in voice.synthesize(multi_sentence, syn_config=syn_cfg):
        chunks_before_cancel += 1
        break
    cancel_ms = round((time.perf_counter() - ct0) * 1000.0, 2)

    rss_peak = _rss_mb()
    return {
        "model": voice_stem,
        "engine": "piper-onnx",
        "streaming_mode": "windowed_incremental",
        "device": "cpu",
        "sample_rate": sample_rate,
        "model_size_mb": round(onnx_path.stat().st_size / (1024 * 1024), 2),
        "load_ms": load_ms,
        "rss_before_mb": rss_before,
        "rss_after_load_mb": rss_after_load,
        "rss_peak_mb": rss_peak,
        "rss_delta_mb": round(rss_peak - rss_before, 2),
        "vram_delta_mb": max(0, gpu_after.get("used_mib", 0) - gpu_before.get("used_mib", 0)),
        "ttfa_first_chunk_ms": first_chunk_ms,
        "multi_sentence_total_ms": full_ms,
        "avg_segment_ms": round(statistics.mean(seg_times_ms), 2),
        "rtf": round((full_ms / 1000.0) / max(0.001, audio_dur_s), 4),
        "cancel_after_chunk_ms": cancel_ms,
        "chunks_before_cancel": chunks_before_cancel,
        "offline_capable": True,
    }


def compute_joint_memory_budgets(
    asr_results: list[dict[str, Any]],
    tts_results: list[dict[str, Any]],
    *,
    free_vram_mb: int,
    max_vram_budget_mb: int = 3400,
) -> dict[str, Any]:
    """Compute realistic joint RAM/VRAM footprints using ADR-0003 LLM data + F02 ASR/TTS data."""
    asr_small = next((r for r in asr_results if r["model"] == "small"), asr_results[0])
    tts_cadu = next((r for r in tts_results if "cadu" in r["model"]), tts_results[0])

    # Verified ADR-0003 LLM footprints on this exact GTX 1650 hardware
    llm_qwen25_vram = 2200
    llm_qwen3_vram = 2666

    asr_vram = int(asr_small.get("vram_delta_mb", 0))
    tts_vram = int(tts_cadu.get("vram_delta_mb", 0))
    profile_a_vram = llm_qwen25_vram + asr_vram + tts_vram
    profile_a_alt_vram = llm_qwen3_vram + asr_vram + tts_vram
    profile_a_ram_delta = round(float(asr_small.get("rss_delta_mb", 0.0)) + float(tts_cadu.get("rss_delta_mb", 0.0)), 2)
    profile_b_vram = asr_vram + tts_vram

    return {
        "hardware_free_vram_mb": free_vram_mb,
        "configured_max_vram_mb": max_vram_budget_mb,
        "profile_a_local": {
            "asr": f"faster-whisper-{asr_small['model']} (cpu/int8)",
            "tts": f"piper:{tts_cadu['model']} (cpu/onnx)",
            "llm_primary": "qwen2.5:3b (GPU ~2200 MiB, 57.59 tok/s per ADR-0003)",
            "llm_alternative": "qwen3:4b-instruct (GPU ~2666 MiB Ollama / 2906 MiB llama.cpp Q8_0 KV)",
            "joint_vram_mb": profile_a_vram,
            "joint_vram_alt_mb": profile_a_alt_vram,
            "vram_headroom_mb": max(0, free_vram_mb - profile_a_vram),
            "fits_vram_budget": profile_a_vram <= max_vram_budget_mb,
            "voice_ram_delta_mb": profile_a_ram_delta,
        },
        "profile_b_hybrid": {
            "asr": f"faster-whisper-{asr_small['model']} (cpu/int8; GPU optional if libcublas.so.12 installed)",
            "tts": f"piper:{tts_cadu['model']} (cpu/onnx)",
            "llm_primary": "api (OpenAI Responses API streaming, 0 MiB local VRAM)",
            "llm_fallback": "qwen2.5:3b (local)",
            "joint_vram_mb": profile_b_vram,
            "vram_headroom_mb": max(0, free_vram_mb - profile_b_vram),
            "fits_vram_budget": True,
            "voice_ram_delta_mb": profile_a_ram_delta,
        },
    }


def _invoke_worker(args_list: list[str], stdin_payload: str | None = None) -> dict[str, Any]:
    env = dict(os.environ)
    env["HF_HUB_OFFLINE"] = "1"
    proc = subprocess.run(
        [sys.executable, __file__, *args_list],
        input=stdin_payload,
        capture_output=True,
        text=True,
        env=env,
        timeout=180,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Worker {args_list} failed ({proc.returncode}): {proc.stderr}")
    return json.loads(proc.stdout)


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark ASR & TTS models for OROS Voice Runtime F02.")
    parser.add_argument("--worker", choices=("asr", "tts"), default=None)
    parser.add_argument("--model", default="small")
    parser.add_argument("--voice", default="pt_BR-cadu-medium")
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()

    if args.worker == "asr":
        samples = json.loads(sys.stdin.read())
        print(json.dumps(_run_asr_worker(args.model, samples), ensure_ascii=False))
        return 0
    if args.worker == "tts":
        print(json.dumps(_run_tts_worker(args.voice), ensure_ascii=False))
        return 0

    env_info = _probe_environment()
    samples = _build_samples()
    samples_json = json.dumps(samples, ensure_ascii=False)

    asr_models = ["base", "small"]
    asr_results = [_invoke_worker(["--worker", "asr", "--model", m], samples_json) for m in asr_models]

    tts_voices = env_info["installed_piper_voices"]
    tts_results = [_invoke_worker(["--worker", "tts", "--voice", v]) for v in tts_voices]

    free_vram = int(env_info["gpu"].get("free_mib") or 0)
    budgets = compute_joint_memory_budgets(asr_results, tts_results, free_vram_mb=free_vram)

    report = {
        "benchmark_version": "f02_v1",
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "environment": env_info,
        "asr_results": asr_results,
        "tts_results": tts_results,
        "llm_reference_adr0003": [
            {
                "model": "qwen2.5:3b",
                "runtime": "local (Ollama)",
                "vram_mb": 2200,
                "tokens_per_second": 57.59,
                "quality_score": 0.85,
                "streaming": "token_streaming",
                "sm_75_compatible": True,
            },
            {
                "model": "qwen3:4b-instruct",
                "runtime": "local (Ollama) / llama_cpp (Q8_0 KV)",
                "vram_mb": "2666 / 2906",
                "tokens_per_second": "31.76 / 43.15",
                "quality_score": 1.0,
                "streaming": "token_streaming",
                "sm_75_compatible": True,
            },
        ],
        "joint_memory_budgets": budgets,
    }
    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
