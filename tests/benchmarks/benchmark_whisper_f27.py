"""Benchmark Whisper Base vs Small on a structured PT-BR corpus and optional mic manifest (OROS-F27)."""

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
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _rss_mb() -> float:
    try:
        for line in Path("/proc/self/status").read_text(encoding="utf-8").splitlines():
            if line.startswith("VmRSS:"):
                kb = int(line.split()[1])
                return round(kb / 1024.0, 1)
    except (OSError, ValueError, IndexError):
        pass
    return 0.0

from backend import voice as voice_mod
from backend.config.config_manager import ConfigManager
from backend.speech import (
    ConservativePostCorrector,
    VoiceActivityDetector,
    compute_cer,
    compute_incorrect_correction_rate,
    compute_key_term_recall,
    compute_wer,
    load_vocabulary,
)


@dataclass(frozen=True)
class CorpusSample:
    id: str
    category: str
    reference: str
    voice: str
    rate: str = "+0%"
    pause_ms: int = 0
    noise_snr_db: float | None = None
    audio_path: str | None = None


DEFAULT_CORPUS: tuple[CorpusSample, ...] = (
    # 1. Conversação natural
    CorpusSample("nat_01", "conversacao_natural", "Olá, OROS, como está o sistema hoje pela manhã?", "piper:pt_BR-cadu-medium"),
    CorpusSample("nat_02", "conversacao_natural", "Resuma as notas recentes sobre SQLite WAL e contexto.", "piper:pt_BR-faber-medium"),
    # 2. Fala rápida
    CorpusSample("fast_01", "fala_rapida", "Verifique o uso de memória e feche tarefas ociosas imediatamente.", "piper:pt_BR-cadu-medium", rate="+22%"),
    CorpusSample("fast_02", "fala_rapida", "Abra o relatório da pesquisa e confirme todas as fontes.", "piper:pt_BR-jeff-medium", rate="+22%"),
    # 3. Pausas
    CorpusSample("pause_01", "pausas", "Primeiro verifique o servidor local, depois rode os testes.", "piper:pt_BR-cadu-medium", pause_ms=500),
    CorpusSample("pause_02", "pausas", "Carregue o modelo especialista, mas preserve a memória da GPU.", "piper:pt_BR-faber-medium", pause_ms=600),
    # 4. Nomes próprios e projetos (§8.4 B)
    CorpusSample("names_01", "nomes_proprios", "OROS, conecte os projetos NOMOS e SPECTOR usando Antigravity.", "piper:pt_BR-cadu-medium"),
    CorpusSample("names_02", "nomes_proprios", "Compare as métricas do NOMOS com os registros do SPECTOR no Obsidian.", "piper:pt_BR-jeff-medium"),
    # 5. Termos técnicos
    CorpusSample("tech_01", "termos_tecnicos", "Inspecione a pasta .config e a pasta .venv usando pytest no Hyprland.", "piper:pt_BR-cadu-medium"),
    CorpusSample("tech_02", "termos_tecnicos", "Reinicie o serviço PipeWire e atualize os pacotes com pacman e FastAPI.", "piper:pt_BR-faber-medium"),
    # 6. Português brasileiro informal
    CorpusSample("inf_01", "ptbr_informal", "Cara, dá uma olhada se o servidor já subiu aí pra mim.", "piper:pt_BR-jeff-medium"),
    CorpusSample("inf_02", "ptbr_informal", "Beleza, manda rodar isso depois e me avisa quando terminar.", "piper:pt_BR-cadu-medium"),
    # 7. Ruído ambiente simulado
    CorpusSample("noise_01", "ruido_ambiente", "OROS, verifique os logs do Sentinel e do Guardian no banco.", "piper:pt_BR-cadu-medium", noise_snr_db=16.0),
    CorpusSample("noise_02", "ruido_ambiente", "Rode o diagnóstico do sistema sem bloquear a conversa atual.", "piper:pt_BR-faber-medium", noise_snr_db=16.0),
    # 8. Palavras semelhantes (guarda contra correção incorreta)
    CorpusSample("sim_01", "palavras_semelhantes", "Eu quero pagar a conta de luz antes do vencimento.", "piper:pt_BR-cadu-medium"),
    CorpusSample("sim_02", "palavras_semelhantes", "Liste os nomes corretos antes de avaliar o espectro do sinal.", "piper:pt_BR-faber-medium"),
    # 9. Comandos
    CorpusSample("cmd_01", "comandos", "Apague a pasta .cache do sistema usando comando controlado.", "piper:pt_BR-cadu-medium"),
    CorpusSample("cmd_02", "comandos", "Inicie uma pesquisa em segundo plano sobre Whisper e PipeWire.", "piper:pt_BR-jeff-medium"),
)


def _inject_pause_or_noise(
    wav_bytes: bytes, *, pause_ms: int = 0, noise_snr_db: float | None = None
) -> bytes:
    if pause_ms <= 0 and noise_snr_db is None:
        return wav_bytes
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

    if pause_ms > 0 and len(samples) > 400:
        mid = len(samples) // 2
        gap = [0] * int(rate * pause_ms / 1000)
        samples = [*samples[:mid], *gap, *samples[mid:]]

    if noise_snr_db is not None and samples:
        signal_rms = (sum(s * s for s in samples) / len(samples)) ** 0.5
        noise_amp = signal_rms / (10.0 ** (noise_snr_db / 20.0))
        rng = random.Random(2026)
        samples = [
            max(-32768, min(32767, int(s + rng.gauss(0.0, noise_amp))))
            for s in samples
        ]

    out = io.BytesIO()
    with wave.open(out, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(array.array("h", samples).tobytes())
    return out.getvalue()


def _materialize_corpus(manifest_path: Path | None) -> list[tuple[CorpusSample, bytes]]:
    if manifest_path is not None:
        raw_items = json.loads(manifest_path.read_text(encoding="utf-8"))
        out: list[tuple[CorpusSample, bytes]] = []
        for idx, item in enumerate(raw_items):
            p = Path(item["audio_path"]).expanduser()
            sample = CorpusSample(
                id=str(item.get("id") or f"real_{idx}"),
                category=str(item.get("category") or "real_recording"),
                reference=str(item["reference"]),
                voice="mic",
                audio_path=str(p),
            )
            out.append((sample, p.read_bytes()))
        return out

    materialized: list[tuple[CorpusSample, bytes]] = []
    for sample in DEFAULT_CORPUS:
        speech_text = voice_mod.clean_for_speech(sample.reference, for_piper=True)
        wav_bytes, _, err = voice_mod.synthesize_speech_with_mime(
            speech_text, voice=sample.voice, rate=sample.rate
        )
        if err or not wav_bytes:
            raise RuntimeError(f"Piper synthesis failed for {sample.id}: {err}")
        processed = _inject_pause_or_noise(
            wav_bytes, pause_ms=sample.pause_ms, noise_snr_db=sample.noise_snr_db
        )
        materialized.append((sample, processed))
    return materialized


def _evaluate_model(
    model_size: str,
    corpus: list[tuple[CorpusSample, bytes]],
    cfg_manager: ConfigManager,
) -> dict[str, Any]:
    from faster_whisper import WhisperModel

    vocab = load_vocabulary(cfg_manager)
    corrector = ConservativePostCorrector(vocab, conservative=True)
    vad = VoiceActivityDetector(cfg_manager)
    key_terms = vocab.all_key_terms()
    initial_prompt = vocab.build_initial_prompt()
    hotwords = vocab.build_hotwords()
    cpu_threads = min(4, max(2, (os.cpu_count() or 4) // 2))

    ram_before_mb = _rss_mb()
    t_load0 = time.perf_counter()
    try:
        model = WhisperModel(
            model_size,
            device="cpu",
            compute_type="int8",
            cpu_threads=cpu_threads,
            num_workers=1,
            local_files_only=True,
        )
    except Exception:
        model = WhisperModel(
            model_size,
            device="cpu",
            compute_type="int8",
            cpu_threads=cpu_threads,
            num_workers=1,
            local_files_only=False,
        )
    load_ms = round((time.perf_counter() - t_load0) * 1000.0, 2)
    ram_after_mb = _rss_mb()

    rows: list[dict[str, Any]] = []
    correction_pairs: list[tuple[str, str, str]] = []
    latencies_ms: list[float] = []
    raw_wers: list[float] = []
    corr_wers: list[float] = []
    corr_cers: list[float] = []
    total_matched_terms = 0
    total_expected_terms = 0

    for sample, wav_bytes in corpus:
        vad_res = vad.analyze_wav_bytes(wav_bytes)
        t0 = time.perf_counter()
        segs, _info = model.transcribe(
            io.BytesIO(wav_bytes),
            language="pt",
            beam_size=2,
            best_of=2,
            without_timestamps=True,
            temperature=0.0,
            vad_filter=True,
            vad_parameters=vad_res.vad_parameters,
            condition_on_previous_text=False,
            no_speech_threshold=0.68,
            compression_ratio_threshold=2.3,
            log_prob_threshold=-1.25,
            initial_prompt=initial_prompt,
            hotwords=hotwords,
        )
        raw_text = " ".join(
            (s.text or "").strip() for s in segs if (s.text or "").strip()
        ).strip()
        lat_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        post = corrector.process(raw_text)
        corr_text = post.corrected_text
        wer_raw = compute_wer(sample.reference, raw_text, fold_accents=True)
        wer_corr = compute_wer(sample.reference, corr_text, fold_accents=True)
        cer_corr = compute_cer(sample.reference, corr_text, fold_accents=True)
        matched, expected, _ = compute_key_term_recall(
            sample.reference, corr_text, key_terms
        )

        latencies_ms.append(lat_ms)
        raw_wers.append(wer_raw)
        corr_wers.append(wer_corr)
        corr_cers.append(cer_corr)
        total_matched_terms += matched
        total_expected_terms += expected
        correction_pairs.append((sample.reference, raw_text, corr_text))
        rows.append(
            {
                "id": sample.id,
                "category": sample.category,
                "reference": sample.reference,
                "raw": raw_text,
                "corrected": corr_text,
                "wer_raw": wer_raw,
                "wer_corrected": wer_corr,
                "cer_corrected": cer_corr,
                "latency_ms": lat_ms,
                "vad_has_speech": vad_res.has_speech,
                "edits": len(post.edits),
            }
        )

    icr = compute_incorrect_correction_rate(correction_pairs)
    term_recall = (
        round(total_matched_terms / total_expected_terms, 4)
        if total_expected_terms
        else 1.0
    )
    return {
        "model": model_size,
        "device": "cpu",
        "compute_type": "int8",
        "load_ms": load_ms,
        "ram_before_mb": ram_before_mb,
        "ram_after_mb": ram_after_mb,
        "ram_delta_mb": round(ram_after_mb - ram_before_mb, 1),
        "samples": len(corpus),
        "avg_wer_raw": round(statistics.mean(raw_wers), 4),
        "avg_wer_corrected": round(statistics.mean(corr_wers), 4),
        "avg_cer_corrected": round(statistics.mean(corr_cers), 4),
        "key_term_matched": total_matched_terms,
        "key_term_expected": total_expected_terms,
        "key_term_recall": term_recall,
        "incorrect_corrections": icr["incorrect_corrections"],
        "incorrect_correction_rate": icr["incorrect_correction_rate"],
        "avg_latency_ms": round(statistics.mean(latencies_ms), 2),
        "p95_latency_ms": round(sorted(latencies_ms)[max(0, (95 * len(latencies_ms) + 99) // 100 - 1)], 2),
        "details": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark Whisper base vs small in PT-BR.")
    parser.add_argument("--manifest", type=Path, default=None, help="Optional JSON manifest of real mic WAVs")
    parser.add_argument("--models", nargs="+", default=["base", "small"])
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()

    cfg = ConfigManager(legacy_json_path=None)
    cfg.load()
    corpus = _materialize_corpus(args.manifest)
    results = [_evaluate_model(m, corpus, cfg) for m in args.models]
    payload = {
        "corpus_size": len(corpus),
        "source": str(args.manifest) if args.manifest else "piper_ptbr_synthetic_corpus_v1",
        "results": results,
    }
    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
