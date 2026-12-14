"""Deterministic normalization and fuzzy matching helpers for Entity Resolution."""

from __future__ import annotations

import math
import re
import unicodedata
from urllib.parse import urlsplit

from pydantic import Field

from backend.contracts.common import BaseContract

try:
    from rapidfuzz import fuzz as _rapidfuzz_fuzz
except ImportError:  # pragma: no cover - optional runtime dependency
    _rapidfuzz_fuzz = None


_LEGAL_SUFFIXES = frozenset({
    "ltda", "limitada", "me", "epp", "eireli", "sa", "s/a", "s.a", "mei",
    "ss", "s/s", "sl", "cia", "companhia", "sociedade", "simples", "empresaria",
    "individual", "unipessoal", "holding",
})

_SEGMENT_DESCRIPTORS = frozenset({
    "arquitetura", "arquiteto", "arquiteta", "arquitetos", "urbanismo",
    "interior", "interiores", "design", "ambientacao", "decoracao",
    "escritorio", "studio", "atelie", "atelier", "consultorio", "clinica",
    "odontologia", "odontologica", "odontologico", "dentista", "medica", "medico",
    "restaurante", "bistro", "pizzaria", "lanchonete", "padaria", "panificadora",
    "cafeteria", "cafe", "bar", "academia", "fitness", "engenharia", "construtora",
    "servicos", "servico", "comercio", "comercial", "loja", "supermercado",
    "mercado", "farmacia", "drogaria", "oficina", "mecanica", "autocenter",
    "contabilidade", "advocacia", "imobiliaria", "petshop", "veterinaria",
    "ltda", "me", "epp", "eireli", "mei", "sa", "e", "de", "da", "do", "dos", "das",
})

_STOPWORDS = frozenset({"de", "da", "do", "dos", "das", "e", "em", "para", "com", "a", "o"})

_STREET_ABBREVS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\br\.?\s+", re.IGNORECASE), "rua "),
    (re.compile(r"\bav\.?\s+", re.IGNORECASE), "avenida "),
    (re.compile(r"\bal\.?\s+", re.IGNORECASE), "alameda "),
    (re.compile(r"\btv\.?\s+", re.IGNORECASE), "travessa "),
    (re.compile(r"\bp[cç]\.?\s+", re.IGNORECASE), "praca "),
    (re.compile(r"\brod\.?\s+", re.IGNORECASE), "rodovia "),
    (re.compile(r"\bestr\.?\s+", re.IGNORECASE), "estrada "),
    (re.compile(r"\bn[º°.]?\s*(?=\d)", re.IGNORECASE), ""),
    (re.compile(r"\bnum(?:ero)?\.?\s*(?=\d)", re.IGNORECASE), ""),
)

_RE_CEP = re.compile(r"\b(\d{5})-?(\d{3})\b")
_RE_NUMBER = re.compile(r"(?:,|\s)(\d{1,6}[a-zA-Z]?)\b")

_CATEGORY_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("architecture_design", ("arquitet", "interior", "design de interior", "urbanismo", "architect")),
    ("dentistry", ("odonto", "dentist", "ortodont", "endodont", "implantodont")),
    ("healthcare", ("clinic", "medic", "saude", "hospital", "laborat", "fisioterap", "psicolog", "doctors", "healthcare")),
    ("pharmacy", ("farmac", "drogaria", "pharmacy")),
    ("food_service", ("restauran", "bistro", "pizzar", "lanchon", "padaria", "panific", "cafe", "bar", "fast_food", "bakery")),
    ("fitness", ("academia", "fitness", "crossfit", "pilates", "gym", "sports_centre")),
    ("engineering", ("engenh", "construtor", "incorporad", "topograf")),
    ("legal", ("advocac", "advogad", "juridic", "lawyer")),
    ("accounting", ("contabil", "contador", "accountant")),
    ("automotive", ("oficina", "mecanica", "autopecas", "funilaria", "car_repair", "car_parts")),
    ("beauty", ("salao", "barbearia", "estetica", "beleza", "hairdresser", "beauty")),
    ("retail", ("supermercado", "mercado", "loja", "varejo", "comercio", "shop", "convenience")),
    ("hospitality", ("hotel", "pousada", "hostel", "guest_house", "motel")),
    ("technology", ("tecnologia", "software", "informatica", "sistemas", "digital", "office_it")),
    ("real_estate", ("imobiliar", "corretor", "estate_agent")),
    ("veterinary", ("veterin", "pet", "petshop")),
)


def normalize_text(text: str | None) -> str:
    """Fold accents, lowercase, strip punctuation, and collapse whitespace."""
    if not text:
        return ""
    folded = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode("ascii")
    cleaned = re.sub(r"[^a-zA-Z0-9\s]", " ", folded.casefold())
    return " ".join(cleaned.split())


class NormalizedName(BaseContract):
    raw: str
    normalized: str
    core: str
    brand_core: str
    tokens: list[str] = Field(default_factory=list)


def normalize_company_name(name: str | None) -> NormalizedName:
    """Normalize a Brazilian business name into full, legal-stripped, and brand-core forms."""
    raw = (name or "").strip()
    normalized = normalize_text(raw)
    if not normalized:
        return NormalizedName(raw=raw, normalized="", core="", brand_core="", tokens=[])

    words = normalized.split()
    core_words = [w for w in words if w not in _LEGAL_SUFFIXES]
    if not core_words:
        core_words = words

    brand_words = [w for w in core_words if w not in _SEGMENT_DESCRIPTORS]
    if not brand_words:
        brand_words = [w for w in core_words if w not in _STOPWORDS] or core_words

    return NormalizedName(
        raw=raw,
        normalized=normalized,
        core=" ".join(core_words),
        brand_core=" ".join(brand_words),
        tokens=brand_words,
    )


class NormalizedAddress(BaseContract):
    raw: str
    normalized: str
    street: str = ""
    number: str = ""
    neighborhood: str = ""
    cep: str = ""


def normalize_address(address: str | None) -> NormalizedAddress:
    """Normalize street abbreviations, extract house number and CEP."""
    raw = (address or "").strip()
    if not raw:
        return NormalizedAddress(raw="", normalized="")

    folded = unicodedata.normalize("NFKD", raw).encode("ascii", "ignore").decode("ascii").casefold()
    cep = ""
    cep_match = _RE_CEP.search(folded)
    if cep_match:
        cep = f"{cep_match.group(1)}{cep_match.group(2)}"
        folded = _RE_CEP.sub(" ", folded)

    for pattern, repl in _STREET_ABBREVS:
        folded = pattern.sub(repl, folded)

    # Split neighborhood if comma/dash separated after street/number
    parts = [p.strip() for p in re.split(r"[,;\-–]+", folded) if p.strip()]
    street_part = parts[0] if parts else folded
    number = ""
    num_match = _RE_NUMBER.search(f" {folded}")
    if num_match:
        number = num_match.group(1).casefold()

    # Check second part if it's purely a number
    if not number and len(parts) > 1 and re.fullmatch(r"\d{1,6}[a-z]?", parts[1]):
        number = parts[1]
        neighborhood = normalize_text(parts[2]) if len(parts) > 2 else ""
    else:
        neighborhood = normalize_text(parts[1]) if len(parts) > 1 else ""

    street_clean = normalize_text(re.sub(r"\b\d{1,6}[a-z]?\b", " ", street_part))
    norm_full = normalize_text(folded)
    return NormalizedAddress(
        raw=raw,
        normalized=norm_full,
        street=street_clean,
        number=number,
        neighborhood=neighborhood,
        cep=cep,
    )


class NormalizedPhone(BaseContract):
    raw: str
    digits: str
    ddd: str = ""
    subscriber: str = ""
    e164: str = ""
    is_mobile: bool = False


def normalize_phone(phone: str | None) -> NormalizedPhone | None:
    """Normalize a Brazilian phone number and classify mobile vs landline."""
    raw = (phone or "").strip()
    if not raw:
        return None
    digits = re.sub(r"\D+", "", raw)
    if digits.startswith("00"):
        digits = digits[2:]
    if digits.startswith("55") and len(digits) in (12, 13):
        national = digits[2:]
    elif len(digits) in (10, 11):
        national = digits
    elif len(digits) == 8 or len(digits) == 9:
        return NormalizedPhone(
            raw=raw,
            digits=digits,
            subscriber=digits,
            e164="",
            is_mobile=(len(digits) == 9 and digits.startswith("9")),
        )
    else:
        return None

    ddd = national[:2]
    subscriber = national[2:]
    is_mobile = len(subscriber) == 9 and subscriber.startswith("9")
    return NormalizedPhone(
        raw=raw,
        digits=national,
        ddd=ddd,
        subscriber=subscriber,
        e164=f"+55{national}",
        is_mobile=is_mobile,
    )


def normalize_domain(url_or_domain: str | None) -> str | None:
    """Extract canonical domain (without scheme, www, path, or trailing dot)."""
    if not url_or_domain or not str(url_or_domain).strip():
        return None
    raw = str(url_or_domain).strip()
    candidate = raw if "://" in raw else f"https://{raw}"
    parsed = urlsplit(candidate)
    host = (parsed.hostname or "").lower().rstrip(".")
    if not host or "." not in host:
        return None
    if host.startswith("www."):
        host = host[4:]
    return host


def is_corporate_domain(url_or_domain: str | None) -> bool:
    """Return True if URL/domain is an own company domain (not social media or directory)."""
    from backend.spector.enrichment import is_social_or_directory_url

    dom = normalize_domain(url_or_domain)
    if not dom:
        return False
    return not is_social_or_directory_url(f"https://{dom}")


class NormalizedCNPJ(BaseContract):
    cnpj14: str
    formatted: str
    root8: str
    branch4: str
    is_headquarters: bool


def normalize_cnpj_parts(raw: str | None) -> NormalizedCNPJ | None:
    """Validate and split a Brazilian CNPJ into root (matriz/filial group) and branch."""
    from backend.spector.enrichment import format_cnpj, is_valid_cnpj, normalize_cnpj

    cnpj14 = normalize_cnpj(raw)
    if not cnpj14 or not is_valid_cnpj(cnpj14):
        return None
    branch4 = cnpj14[8:12]
    return NormalizedCNPJ(
        cnpj14=cnpj14,
        formatted=format_cnpj(cnpj14),
        root8=cnpj14[:8],
        branch4=branch4,
        is_headquarters=(branch4 == "0001"),
    )


def normalize_coordinates(lat: Any, lon: Any) -> tuple[float, float] | None:
    """Validate geographic coordinates."""
    if lat is None or lon is None:
        return None
    try:
        flat = float(lat)
        flon = float(lon)
    except (TypeError, ValueError):
        return None
    if not (-90.0 <= flat <= 90.0 and -180.0 <= flon <= 180.0):
        return None
    return (round(flat, 6), round(flon, 6))


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return distance in meters between two WGS84 coordinates."""
    r = 6_371_000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def normalize_category(category: str | None) -> str | None:
    """Map heterogeneous OSM/Google/CNAE category labels to a canonical commercial family."""
    norm = normalize_text(category)
    if not norm:
        return None
    for family, keywords in _CATEGORY_GROUPS:
        if any(kw in norm for kw in keywords):
            return family
    return norm


def _levenshtein_ratio(s1: str, s2: str) -> float:
    if not s1 and not s2:
        return 100.0
    if not s1 or not s2:
        return 0.0
    if s1 == s2:
        return 100.0
    len1, len2 = len(s1), len(s2)
    if len1 < len2:
        s1, s2 = s2, s1
        len1, len2 = len2, len1
    prev = list(range(len2 + 1))
    for i, c1 in enumerate(s1, start=1):
        curr = [i]
        for j, c2 in enumerate(s2, start=1):
            cost = 0 if c1 == c2 else 1
            curr.append(min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr
    dist = prev[-1]
    return round(((len1 + len2 - dist) / (len1 + len2)) * 100.0, 2)


def fuzzy_ratio(a: str | None, b: str | None) -> float:
    """Deterministic similarity score (0..100), using RapidFuzz when available."""
    na, nb = normalize_text(a), normalize_text(b)
    if not na or not nb:
        return 0.0
    if _rapidfuzz_fuzz is not None:
        return float(_rapidfuzz_fuzz.ratio(na, nb))
    return _levenshtein_ratio(na, nb)


def fuzzy_token_sort_ratio(a: str | None, b: str | None) -> float:
    """Order-insensitive token similarity (0..100)."""
    na, nb = normalize_text(a), normalize_text(b)
    if not na or not nb:
        return 0.0
    if _rapidfuzz_fuzz is not None:
        return float(_rapidfuzz_fuzz.token_sort_ratio(na, nb))
    ta = " ".join(sorted(na.split()))
    tb = " ".join(sorted(nb.split()))
    return _levenshtein_ratio(ta, tb)


def fuzzy_token_set_ratio(a: str | None, b: str | None) -> float:
    """Token-set overlap similarity (0..100)."""
    na, nb = normalize_text(a), normalize_text(b)
    if not na or not nb:
        return 0.0
    if _rapidfuzz_fuzz is not None:
        return float(_rapidfuzz_fuzz.token_set_ratio(na, nb))
    sa, sb = set(na.split()), set(nb.split())
    inter = sorted(sa & sb)
    diff_a = sorted(sa - sb)
    diff_b = sorted(sb - sa)
    joined_inter = " ".join(inter)
    combined_a = " ".join([joined_inter, *diff_a]).strip()
    combined_b = " ".join([joined_inter, *diff_b]).strip()
    return max(
        _levenshtein_ratio(joined_inter, combined_a) if joined_inter else 0.0,
        _levenshtein_ratio(joined_inter, combined_b) if joined_inter else 0.0,
        _levenshtein_ratio(combined_a, combined_b),
    )
