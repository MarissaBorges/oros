"""Deterministic local IBGE municipality resolver (official Localidades snapshot, zero network at runtime)."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from backend.contracts.common import BaseContract
from backend.spector.business.normalization import normalize_text, normalize_uf

DEFAULT_IBGE_CATALOG_PATH = Path(__file__).resolve().parent / "data" / "ibge_municipios.json"

_CACHE_LOCK = threading.Lock()
_CACHE: dict[tuple[str, float], tuple[dict[tuple[str, str], list[IBGEMunicipalityMatch]], dict[str, IBGEMunicipalityMatch]]] = {}


class IBGEMunicipalityMatch(BaseContract):
    """Canonical IBGE municipality record."""

    ibge_code: str
    uf: str
    canonical_name: str


def _load_index(
    catalog_path: Path | None = None,
) -> tuple[dict[tuple[str, str], list[IBGEMunicipalityMatch]], dict[str, IBGEMunicipalityMatch]]:
    target = Path(catalog_path) if catalog_path else DEFAULT_IBGE_CATALOG_PATH
    if not target.exists():
        return {}, {}
    mtime = target.stat().st_mtime
    cache_key = (str(target.resolve()), mtime)
    with _CACHE_LOCK:
        cached = _CACHE.get(cache_key)
        if cached is not None:
            return cached

    raw: dict[str, Any] = json.loads(target.read_text(encoding="utf-8"))
    by_name: dict[tuple[str, str], list[IBGEMunicipalityMatch]] = {}
    by_code: dict[str, IBGEMunicipalityMatch] = {}
    for row in raw.get("rows") or []:
        if not isinstance(row, (list, tuple)) or len(row) < 3:
            continue
        code = str(row[0]).strip()
        uf = normalize_uf(str(row[1]))
        name = str(row[2]).strip()
        if len(code) != 7 or not code.isdigit() or not uf or not name:
            continue
        match = IBGEMunicipalityMatch(ibge_code=code, uf=uf, canonical_name=name)
        by_code[code] = match
        norm_key = (uf, normalize_text(name))
        by_name.setdefault(norm_key, []).append(match)

    result = (by_name, by_code)
    with _CACHE_LOCK:
        _CACHE[cache_key] = result
    return result


def resolve_municipality_ibge(
    city: str,
    uf: str,
    *,
    catalog_path: Path | None = None,
) -> IBGEMunicipalityMatch | None:
    """Resolve (city, uf) strictly by exact normalized match against official local IBGE snapshot."""
    clean_uf = normalize_uf(uf)
    norm_city = normalize_text(city)
    if not clean_uf or not norm_city:
        return None
    by_name, _ = _load_index(catalog_path)
    hits = by_name.get((clean_uf, norm_city)) or []
    # Never guess on missing or ambiguous matches.
    if len(hits) != 1:
        return None
    return hits[0]


def resolve_by_ibge_code(
    code: str,
    *,
    catalog_path: Path | None = None,
) -> IBGEMunicipalityMatch | None:
    """Reverse-resolve a 7-digit IBGE municipality code to its canonical name and UF."""
    clean = (code or "").strip()
    if len(clean) != 7 or not clean.isdigit():
        return None
    _, by_code = _load_index(catalog_path)
    return by_code.get(clean)


def ibge_catalog_status(catalog_path: Path | None = None) -> dict[str, Any]:
    """Return read-only status of the local official IBGE snapshot."""
    target = Path(catalog_path) if catalog_path else DEFAULT_IBGE_CATALOG_PATH
    if not target.exists():
        return {"available": False, "path": str(target), "count": 0, "source": None, "fetched_at": None}
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
        rows = raw.get("rows") or []
        return {
            "available": len(rows) > 0,
            "path": str(target),
            "count": len(rows),
            "source": raw.get("source"),
            "fetched_at": raw.get("fetched_at"),
        }
    except Exception:
        return {"available": False, "path": str(target), "count": 0, "source": None, "fetched_at": None}
