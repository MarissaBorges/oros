"""Extração seletiva de conteúdo de páginas web para o Research Runtime.

Usa Trafilatura como extrator primário (foco em conteúdo relevante do artigo),
BeautifulSoup como fallback e deduplicação de trechos. O navegador (Playwright)
não é usado por padrão — apenas como último recurso.
"""

from __future__ import annotations

from typing import Any

from bs4 import BeautifulSoup

try:  # trafilatura é opcional; instalado via uv
    import trafilatura  # type: ignore

    _HAS_TRAFILATURA = True
except Exception:  # pragma: no cover - dependência opcional
    trafilatura = None  # type: ignore
    _HAS_TRAFILATURA = False

from backend.security.input_validation import isolate_external


def _validate_url(url: str) -> str:
    from backend.tools.web import validate_public_http_url

    return validate_public_http_url(url)


class ContentExtractor:
    """Extrai e limpa o texto relevante de uma URL pública."""

    def __init__(self, *, max_chars: int = 6000, timeout: float = 20.0) -> None:
        self.max_chars = max_chars
        self.timeout = timeout

    def extract(self, url: str) -> dict[str, Any]:
        """Retorna dict com ok, url, title, text e isolated_record."""
        safe_url = _validate_url(url)

        # Tenta Trafilatura (extração de artigo/notícia)
        if _HAS_TRAFILATURA:
            try:
                downloaded = trafilatura.fetch_url(safe_url)
                if downloaded:
                    result = trafilatura.extract(
                        downloaded,
                        include_comments=False,
                        include_tables=False,
                        no_fallback=False,
                    )
                    if result and result.strip():
                        text = result.strip()[: self.max_chars]
                        title = self._extract_title(downloaded) or safe_url
                        isolated = isolate_external(
                            f"web:{safe_url}", text or title, max_chars=min(self.max_chars, 6000)
                        )
                        return {
                            "ok": True,
                            "url": safe_url,
                            "title": title,
                            "text": text,
                            "isolated_record": isolated,
                            "extractor": "trafilatura",
                        }
            except Exception:  # noqa: BLE001
                pass

        # Fallback BeautifulSoup: extrai texto visível e meta title
        try:
            import urllib.request

            req = urllib.request.Request(
                safe_url, headers={"User-Agent": "Mozilla/5.0 OROSResearch/1.0"}
            )
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
            soup = BeautifulSoup(raw, "html.parser")
            # Remove scripts/styles/nav/aside/footer para ruído mínimo
            for tag in soup(["script", "style", "nav", "aside", "footer", "header"]):
                tag.decompose()
            title_tag = soup.find("title")
            title = title_tag.get_text(strip=True) if title_tag else safe_url
            text = " ".join(soup.get_text(separator=" ").split())[: self.max_chars]
            isolated = isolate_external(
                f"web:{safe_url}", text or title, max_chars=min(self.max_chars, 6000)
            )
            return {
                "ok": True,
                "url": safe_url,
                "title": title,
                "text": text,
                "isolated_record": isolated,
                "extractor": "beautifulsoup",
            }
        except Exception as exc:  # noqa: BLE001
            return {
                "ok": False,
                "url": safe_url,
                "error": f"{type(exc).__name__}: {exc}",
                "extractor": None,
            }

    @staticmethod
    def _extract_title(html_text: str) -> str | None:
        try:
            soup = BeautifulSoup(html_text, "html.parser")
            tag = soup.find("title")
            return tag.get_text(strip=True) if tag else None
        except Exception:
            return None


__all__ = ["ContentExtractor"]
