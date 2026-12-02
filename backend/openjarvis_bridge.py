"""Bridge that wires the vendored OpenJarvis runtime into OROS."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OPENJARVIS_SRC = ROOT / "vendor" / "OpenJarvis" / "src"


def ensure_openjarvis_path() -> bool:
    """Add vendored OpenJarvis src directory to sys.path if present."""
    if not OPENJARVIS_SRC.is_dir():
        return False
    src_str = str(OPENJARVIS_SRC)
    if src_str not in sys.path:
        sys.path.insert(0, src_str)
    return True


def runtime_info() -> dict:
    """Return diagnostic metadata about the vendored OpenJarvis runtime."""
    available = ensure_openjarvis_path()
    info = {
        "available": False,
        "source": str(OPENJARVIS_SRC.parent),
        "version": "",
        "modules": {},
    }
    if not available:
        return info

    try:
        import openjarvis

        info["version"] = getattr(openjarvis, "__version__", "vendored")
    except Exception:
        info["version"] = "vendored"

    for key, mod in (
        ("ollama_engine", "openjarvis.engine.ollama"),
        ("orchestrator", "openjarvis.agents.orchestrator"),
        ("faster_whisper", "openjarvis.speech.faster_whisper"),
        ("sqlite_memory", "openjarvis.tools.storage.sqlite"),
    ):
        try:
            __import__(mod)
            info["modules"][key] = True
        except Exception:
            info["modules"][key] = False

    info["available"] = bool(info["modules"].get("ollama_engine") and info["modules"].get("orchestrator"))
    return info
