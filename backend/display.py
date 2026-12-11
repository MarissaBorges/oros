"""On-screen presentations (story cards) that O.R.O.S. can show autonomously.

The model emits either the `present_on_screen` tool call (chat) or an inline
`<tela>{json}</tela>` directive (voice). Both end up as a sanitized `voice.display`
event delivered over the realtime SSE stream.
"""

from __future__ import annotations

import json
import re
import uuid
from typing import Any

MAX_SLIDES = 12
KINDS = {"card", "article", "news", "image", "quote"}
LAYOUTS = {"story", "side_by_side"}
_WORDS_PER_SEC = 3.3

TELA_OPEN = "<tela>"
TELA_CLOSE = "</tela>"

DISPLAY_PROMPT = (
    " Você pode exibir conteúdo na tela de imersão do Senhor. Para isso inclua UMA vez na resposta, "
    "fora do texto falado, o bloco <tela>{JSON}</tela> com o formato "
    '{"layout":"story|side_by_side","slides":[{"kind":"card|article|news|image|quote",'
    '"title":"...","subtitle":"...","body":"markdown curto","image_url":"https://...","source":"fonte","url":"https://..."}]}. '
    'Para fechar o que está na tela use <tela>{"action":"close"}</tela>. '
    "Use no máximo 8 slides curtos; os slides avançam sozinhos conforme o tempo de leitura. "
    "Nunca leia o bloco em voz alta nem explique o JSON; fale apenas o que for natural."
)


def _clip(value: Any, limit: int) -> str:
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(value or "")).strip()[:limit]


def _safe_url(value: Any) -> str:
    url = str(value or "").strip()
    return url[:600] if re.match(r"^https?://", url, re.IGNORECASE) else ""


def reading_seconds(*texts: str) -> float:
    words = sum(len(t.split()) for t in texts)
    return round(max(5.0, min(45.0, 2.5 + words / _WORDS_PER_SEC)), 1)


def sanitize_presentation(raw: Any) -> dict[str, Any] | None:
    """Validate/normalize a model-provided presentation. Returns None when unusable."""
    if not isinstance(raw, dict):
        return None
    if str(raw.get("action") or "").lower() == "close":
        return {"action": "close"}
    slides_in = raw.get("slides")
    if not isinstance(slides_in, list):
        return None
    slides: list[dict[str, Any]] = []
    for item in slides_in[:MAX_SLIDES]:
        if not isinstance(item, dict):
            continue
        kind = str(item.get("kind") or "card").lower()
        slide = {
            "kind": kind if kind in KINDS else "card",
            "title": _clip(item.get("title"), 140),
            "subtitle": _clip(item.get("subtitle"), 200),
            "body": _clip(item.get("body"), 3000),
            "image_url": _safe_url(item.get("image_url")),
            "source": _clip(item.get("source"), 120),
            "url": _safe_url(item.get("url")),
        }
        if not (slide["title"] or slide["body"] or slide["image_url"]):
            continue
        try:
            dur = float(item.get("duration_s"))
        except (TypeError, ValueError):
            dur = 0.0
        slide["duration_s"] = round(max(3.0, min(60.0, dur)), 1) if dur else reading_seconds(
            slide["title"], slide["subtitle"], slide["body"]
        )
        slides.append(slide)
    if not slides:
        return None
    layout = str(raw.get("layout") or "story").lower()
    return {
        "action": "show",
        "id": uuid.uuid4().hex[:12],
        "layout": layout if layout in LAYOUTS else "story",
        "slides": slides,
    }


class DisplayDirectiveFilter:
    """Streaming filter that removes `<tela>…</tela>` blocks from text deltas."""

    def __init__(self) -> None:
        self._buf = ""
        self._inside = False
        self._payload = ""

    def feed(self, delta: str) -> tuple[str, list[dict[str, Any]]]:
        self._buf += delta or ""
        out: list[str] = []
        found: list[dict[str, Any]] = []
        while True:
            if self._inside:
                end = self._buf.find(TELA_CLOSE)
                if end < 0:
                    keep = 0
                    for n in range(min(len(TELA_CLOSE) - 1, len(self._buf)), 0, -1):
                        if TELA_CLOSE.startswith(self._buf[-n:]):
                            keep = n
                            break
                    self._payload += self._buf[: len(self._buf) - keep]
                    self._buf = self._buf[len(self._buf) - keep:]
                    break
                self._payload += self._buf[:end]
                self._buf = self._buf[end + len(TELA_CLOSE):]
                self._inside = False
                parsed = self._parse(self._payload)
                self._payload = ""
                if parsed:
                    found.append(parsed)
                continue
            start = self._buf.find(TELA_OPEN)
            if start >= 0:
                out.append(self._buf[:start])
                self._buf = self._buf[start + len(TELA_OPEN):]
                self._inside = True
                continue
            # keep a possible partial "<tela" prefix for the next delta
            keep = 0
            for n in range(min(len(TELA_OPEN) - 1, len(self._buf)), 0, -1):
                if TELA_OPEN.startswith(self._buf[-n:]):
                    keep = n
                    break
            out.append(self._buf[: len(self._buf) - keep])
            self._buf = self._buf[len(self._buf) - keep:]
            break
        return "".join(out), found

    def flush(self) -> str:
        rest = "" if self._inside else self._buf
        self._buf = ""
        self._payload = ""
        self._inside = False
        return rest

    @staticmethod
    def _parse(payload: str) -> dict[str, Any] | None:
        text = payload.strip()
        text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.MULTILINE).strip()
        try:
            return sanitize_presentation(json.loads(text))
        except (json.JSONDecodeError, ValueError):
            return None


def publish_presentation(presentation: dict[str, Any], session_id: str = "display") -> bool:
    """Publish to the realtime SSE stream (works for chat tool calls and voice)."""
    try:
        from backend.app.bootstrap import get_application

        get_application().voice_runtime.dispatcher.publish(
            "voice.display", session_id=session_id, payload=presentation, source="display", persistent=False
        )
        return True
    except Exception:
        return False
