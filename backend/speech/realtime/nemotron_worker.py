"""Isolated Nemotron ASR worker. Run with the dedicated `.venv-nemotron` interpreter.

Protocol (JSON lines): stdin {"id": n, "wav": "/path.wav", "lang": "pt-BR"}
stdout {"id": n, "text": "...", "ms": 123} | {"id": n, "error": "..."}; first line {"ready": true}.
"""

from __future__ import annotations

import json
import os
import sys
import time

MODEL_NAME = os.environ.get("OROS_NEMOTRON_MODEL", "nvidia/nemotron-3.5-asr-streaming-0.6b")


def _text(result) -> str:
    if isinstance(result, tuple):
        result = result[0]
    first = result[0] if isinstance(result, (list, tuple)) and result else result
    import re

    raw = str(getattr(first, "text", first) or "")
    return re.sub(r"<[a-z]{2,3}(?:-[A-Za-z]{2})?>", "", raw).strip()


def main() -> None:
    import nemo.collections.asr as nemo_asr
    import torch

    device = "cuda" if os.environ.get("OROS_NEMOTRON_DEVICE") == "cuda" and torch.cuda.is_available() else "cpu"
    model = nemo_asr.models.ASRModel.from_pretrained(model_name=MODEL_NAME, map_location=device)
    model.eval()
    last_lang = None
    print(json.dumps({"ready": True, "device": device}), flush=True)
    for line in sys.stdin:
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        rid = req.get("id")
        try:
            lang = req.get("lang") or "pt-BR"
            if lang != last_lang and hasattr(model, "set_inference_prompt"):
                model.set_inference_prompt(lang)
                last_lang = lang
            started = time.perf_counter()
            with torch.inference_mode():
                out = model.transcribe([req["wav"]])
            print(json.dumps({"id": rid, "text": _text(out), "ms": int((time.perf_counter() - started) * 1000)}), flush=True)
        except Exception as exc:  # noqa: BLE001
            print(json.dumps({"id": rid, "error": f"{type(exc).__name__}: {exc}"}), flush=True)


if __name__ == "__main__":
    main()
