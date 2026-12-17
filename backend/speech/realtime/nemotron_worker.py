"""Isolated Nemotron ASR worker. Run with the dedicated `.venv-nemotron` interpreter.

Protocol (JSON lines):
- {"cmd": "start", "id": n, "lang": "pt-BR"}
- {"cmd": "chunk", "id": n, "pcm_b64": "...", "is_final": false}
- {"cmd": "transcribe_pcm", "id": n, "pcm_b64": "...", "lang": "pt-BR"}
- Legacy: {"id": n, "wav": "/path.wav", "lang": "pt-BR"}
"""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import time
import wave

MODEL_NAME = os.environ.get("OROS_NEMOTRON_MODEL", "nvidia/nemotron-3.5-asr-streaming-0.6b")
_LANG_TAG_RE = re.compile(r"<[a-z]{2,3}(?:-[A-Za-z]{2})?>")
_PROTO_OUT = sys.stdout
_ROOT = Path(__file__).resolve().parents[3]


def _emit(payload: dict) -> None:
    _PROTO_OUT.write(json.dumps(payload) + "\n")
    _PROTO_OUT.flush()


def _clean_text(raw: str) -> str:
    return _LANG_TAG_RE.sub("", raw or "").strip()


def _extract_text(result) -> str:
    if isinstance(result, tuple):
        result = result[0]
    first = result[0] if isinstance(result, (list, tuple)) and result else result
    return _clean_text(str(getattr(first, "text", first) or ""))


def _decode_pcm_b64(pcm_b64: str):
    import numpy as np

    pcm = base64.b64decode(pcm_b64) if pcm_b64 else b""
    if not pcm:
        return np.zeros(0, dtype=np.float32)
    return np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0


def _read_wav_f32(wav_path: str):
    import numpy as np

    with wave.open(wav_path, "rb") as wf:
        sr = wf.getframerate()
        ch = wf.getnchannels()
        pcm = wf.readframes(wf.getnframes())
    arr = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
    if ch > 1:
        arr = arr.reshape(-1, ch).mean(axis=1)
    if sr != 16000 and len(arr) > 0:
        x_old = np.linspace(0.0, 1.0, len(arr), endpoint=False)
        x_new = np.linspace(0.0, 1.0, max(1, int(round(len(arr) * 16000 / sr))), endpoint=False)
        arr = np.interp(x_new, x_old, arr).astype(np.float32)
    return arr


def main() -> None:
    sys.stdout = sys.stderr
    # NeMo unpacks the ~2.5GB .nemo archive into TMPDIR on load; fallback to data/models/.nemo_tmp
    # if /tmp (often a small tmpfs) has insufficient free space.
    fallback_tmp = _ROOT / "data" / "models" / ".nemo_tmp"
    unpacked_dir = _ROOT / "data" / "models" / "nemotron-0.6b-unpacked"
    try:
        if shutil.disk_usage(tempfile.gettempdir()).free < 3_500_000_000:
            fallback_tmp.mkdir(parents=True, exist_ok=True)
            os.environ["TMPDIR"] = str(fallback_tmp)
            tempfile.tempdir = str(fallback_tmp)
    except OSError:
        pass
    import nemo.collections.asr as nemo_asr
    from nemo.core.connectors.save_restore_connector import SaveRestoreConnector
    import numpy as np
    import torch

    torch.set_num_threads(min(4, os.cpu_count() or 4))
    device = "cuda" if os.environ.get("OROS_NEMOTRON_DEVICE") == "cuda" and torch.cuda.is_available() else "cpu"
    if (unpacked_dir / "model_config.yaml").is_file() and (unpacked_dir / "model_weights.ckpt").is_file():
        connector = SaveRestoreConnector()
        connector.model_extracted_dir = str(unpacked_dir)
        model = nemo_asr.models.ASRModel.restore_from(
            restore_path=str(unpacked_dir),
            map_location=device,
            save_restore_connector=connector,
        )
    else:
        if fallback_tmp.is_dir():
            for orphan in fallback_tmp.glob("tmp*"):
                if orphan.is_dir():
                    shutil.rmtree(orphan, ignore_errors=True)
        model = nemo_asr.models.ASRModel.from_pretrained(model_name=MODEL_NAME, map_location=device)
    model.eval()
    if hasattr(model.encoder, "set_default_att_context_size"):
        model.encoder.set_default_att_context_size([56, 6])
    model.encoder.setup_streaming_params()
    scfg = model.encoder.streaming_cfg
    c0 = scfg.chunk_size[0] if isinstance(scfg.chunk_size, list) else scfg.chunk_size
    c1 = scfg.chunk_size[1] if isinstance(scfg.chunk_size, list) else scfg.chunk_size
    s0 = scfg.shift_size[0] if isinstance(scfg.shift_size, list) else scfg.shift_size
    s1 = scfg.shift_size[1] if isinstance(scfg.shift_size, list) else scfg.shift_size
    p1 = scfg.pre_encode_cache_size[1] if isinstance(scfg.pre_encode_cache_size, list) else scfg.pre_encode_cache_size
    drop_extra = int(getattr(scfg, "drop_extra_pre_encoded", 0) or 0)

    last_lang: str | None = None
    turn_pcm = bytearray()
    caches = model.encoder.get_initial_cache_state(batch_size=1)
    prev_hyp = None
    consumed_mel = 0
    step_idx = 0
    last_text = ""

    def _set_lang(lang: str) -> None:
        nonlocal last_lang
        if lang != last_lang and hasattr(model, "set_inference_prompt"):
            model.set_inference_prompt(lang)
            last_lang = lang

    def _reset_turn(lang: str) -> None:
        nonlocal turn_pcm, caches, prev_hyp, consumed_mel, step_idx, last_text
        _set_lang(lang)
        turn_pcm = bytearray()
        caches = model.encoder.get_initial_cache_state(batch_size=1)
        prev_hyp = None
        consumed_mel = 0
        step_idx = 0
        last_text = ""

    def _run_stream_chunk(pcm_bytes: bytes, is_final: bool) -> tuple[str, str]:
        nonlocal caches, prev_hyp, consumed_mel, step_idx, last_text
        if pcm_bytes:
            turn_pcm.extend(pcm_bytes)
        if not turn_pcm:
            return last_text, "stream"
        arr = np.frombuffer(bytes(turn_pcm), dtype=np.int16).astype(np.float32) / 32768.0
        if len(arr) < 320:
            return last_text, "stream"

        try:
            with torch.inference_mode():
                sig = torch.from_numpy(arr).unsqueeze(0).to(device)
                sig_len = torch.tensor([len(arr)], dtype=torch.long, device=device)
                proc_sig, proc_len = model.preprocessor(input_signal=sig, length=sig_len)
                total_mel = int(proc_len.item())
                while True:
                    csz = c0 if step_idx == 0 else c1
                    ssz = s0 if step_idx == 0 else s1
                    pre = 0 if step_idx == 0 else p1
                    drop = 0 if step_idx == 0 else drop_extra
                    if not is_final and (total_mel - consumed_mel) < csz:
                        break
                    if is_final and consumed_mel >= total_mel:
                        break
                    start = max(0, consumed_mel - pre)
                    end = min(total_mel, consumed_mel + csz)
                    if end - start < 9:
                        if is_final and step_idx == 0:
                            out = model.transcribe([arr], use_lhotse=False, verbose=False)
                            last_text = _extract_text(out)
                            return last_text, "in_memory_fallback"
                        break
                    feat = proc_sig[:, :, start:end]
                    flen = torch.tensor([feat.shape[-1]], dtype=torch.long, device=device)
                    _, _, c_ch, c_tm, c_len, best_hyp = model.conformer_stream_step(
                        processed_signal=feat,
                        processed_signal_length=flen,
                        cache_last_channel=caches[0],
                        cache_last_time=caches[1],
                        cache_last_channel_len=caches[2],
                        keep_all_outputs=(is_final and end >= total_mel),
                        previous_hypotheses=prev_hyp,
                        drop_extra_pre_encoded=drop,
                        return_transcription=True,
                    )
                    caches = (c_ch, c_tm, c_len)
                    prev_hyp = best_hyp
                    if best_hyp:
                        last_text = _clean_text(str(getattr(best_hyp[0], "text", best_hyp[0]) or ""))
                    consumed_mel += ssz
                    step_idx += 1
                if is_final and step_idx == 0:
                    out = model.transcribe([arr], use_lhotse=False, verbose=False)
                    last_text = _extract_text(out)
                    return last_text, "in_memory_fallback"
                return last_text, "stream"
        except Exception:
            if not is_final:
                raise
            with torch.inference_mode():
                out = model.transcribe([arr], use_lhotse=False, verbose=False)
            last_text = _extract_text(out)
            return last_text, "in_memory_fallback"

    _emit({"ready": True, "device": device})
    for line in sys.stdin:
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        rid = req.get("id")
        cmd = req.get("cmd")
        try:
            if cmd == "start":
                lang = str(req.get("lang") or "pt-BR")
                _reset_turn(lang)
                _emit({"id": rid, "ok": True, "text": ""})
            elif cmd == "chunk":
                started = time.perf_counter()
                pcm_bytes = base64.b64decode(req.get("pcm_b64") or "")
                is_final = bool(req.get("is_final", False))
                text, mode = _run_stream_chunk(pcm_bytes, is_final)
                _emit({"id": rid, "text": text, "mode": mode, "ms": int((time.perf_counter() - started) * 1000)})
            elif cmd == "transcribe_pcm":
                lang = str(req.get("lang") or "pt-BR")
                _set_lang(lang)
                arr = _decode_pcm_b64(str(req.get("pcm_b64") or ""))
                started = time.perf_counter()
                text = ""
                if len(arr) >= 320:
                    with torch.inference_mode():
                        out = model.transcribe([arr], use_lhotse=False, verbose=False)
                    text = _extract_text(out)
                _emit({"id": rid, "text": text, "mode": "in_memory", "ms": int((time.perf_counter() - started) * 1000)})
            else:
                lang = str(req.get("lang") or "pt-BR")
                _set_lang(lang)
                arr = _read_wav_f32(req["wav"])
                started = time.perf_counter()
                text = ""
                if len(arr) >= 320:
                    with torch.inference_mode():
                        out = model.transcribe([arr], use_lhotse=False, verbose=False)
                    text = _extract_text(out)
                _emit({"id": rid, "text": text, "mode": "in_memory", "ms": int((time.perf_counter() - started) * 1000)})
        except Exception as exc:  # noqa: BLE001
            _emit({"id": rid, "error": f"{type(exc).__name__}: {exc}"})


if __name__ == "__main__":
    main()
