"""Deterministic normalization and fuzzy matching helpers for Entity Resolution."""

from __future__ import annotations

import math
import re
import unicodedata
from typing import Any, Literal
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
    (re.compile(r"\bvinte\s+e\s+quatro\s+de\b", re.IGNORECASE), "24 de"),
    (re.compile(r"\btrinta\s+e\s+um\s+de\b", re.IGNORECASE), "31 de"),
    (re.compile(r"\bvinte\s+de\b", re.IGNORECASE), "20 de"),
    (re.compile(r"\bquinze\s+de\b", re.IGNORECASE), "15 de"),
    (re.compile(r"\btreze\s+de\b", re.IGNORECASE), "13 de"),
    (re.compile(r"\bnove\s+de\b", re.IGNORECASE), "9 de"),
    (re.compile(r"\bsete\s+de\b", re.IGNORECASE), "7 de"),
    (re.compile(r"\bprimeiro\s+de\b", re.IGNORECASE), "1 de"),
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

    street_clean = normalize_text(re.sub(r"\b\d{1,6}[a-z]?\b(?!\s+de\b)", " ", street_part))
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
    """Return True if URL/domain is an own institutional company domain."""
    if not url_or_domain or not str(url_or_domain).strip():
        return False
    raw = str(url_or_domain).strip()
    candidate = raw if "://" in raw else f"https://{raw}"
    return classify_digital_url(candidate).is_own_institutional_site


class NormalizedCNPJ(BaseContract):
    cnpj14: str
    formatted: str
    root8: str
    branch4: str
    is_headquarters: bool


def normalize_cnpj_parts(raw: str | None) -> NormalizedCNPJ | None:
    """Validate and split a Brazilian CNPJ into root (matriz/filial group) and branch."""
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


# ---------------------------------------------------------------------------
# Shared Brazilian geography, CNPJ & URL classification helpers
# ---------------------------------------------------------------------------

BRAZILIAN_STATES: dict[str, dict[str, Any]] = {
    "AC": {"name": "Acre", "capital": "Rio Branco", "macro_region": "Norte", "lat": -9.9754, "lon": -67.8249},
    "AL": {"name": "Alagoas", "capital": "Maceió", "macro_region": "Nordeste", "lat": -9.6658, "lon": -35.7353},
    "AM": {"name": "Amazonas", "capital": "Manaus", "macro_region": "Norte", "lat": -3.1190, "lon": -60.0217},
    "AP": {"name": "Amapá", "capital": "Macapá", "macro_region": "Norte", "lat": 0.0349, "lon": -51.0694},
    "BA": {"name": "Bahia", "capital": "Salvador", "macro_region": "Nordeste", "lat": -12.9714, "lon": -38.5014},
    "CE": {"name": "Ceará", "capital": "Fortaleza", "macro_region": "Nordeste", "lat": -3.7319, "lon": -38.5267},
    "DF": {"name": "Distrito Federal", "capital": "Brasília", "macro_region": "Centro-Oeste", "lat": -15.7975, "lon": -47.8919},
    "ES": {"name": "Espírito Santo", "capital": "Vitória", "macro_region": "Sudeste", "lat": -20.3155, "lon": -40.3128},
    "GO": {"name": "Goiás", "capital": "Goiânia", "macro_region": "Centro-Oeste", "lat": -16.6869, "lon": -49.2648},
    "MA": {"name": "Maranhão", "capital": "São Luís", "macro_region": "Nordeste", "lat": -2.5307, "lon": -44.3068},
    "MG": {"name": "Minas Gerais", "capital": "Belo Horizonte", "macro_region": "Sudeste", "lat": -19.9167, "lon": -43.9345},
    "MS": {"name": "Mato Grosso do Sul", "capital": "Campo Grande", "macro_region": "Centro-Oeste", "lat": -20.4697, "lon": -54.6201},
    "MT": {"name": "Mato Grosso", "capital": "Cuiabá", "macro_region": "Centro-Oeste", "lat": -15.6014, "lon": -56.0979},
    "PA": {"name": "Pará", "capital": "Belém", "macro_region": "Norte", "lat": -1.4558, "lon": -48.5044},
    "PB": {"name": "Paraíba", "capital": "João Pessoa", "macro_region": "Nordeste", "lat": -7.1195, "lon": -34.8450},
    "PE": {"name": "Pernambuco", "capital": "Recife", "macro_region": "Nordeste", "lat": -8.0476, "lon": -34.8770},
    "PI": {"name": "Piauí", "capital": "Teresina", "macro_region": "Nordeste", "lat": -5.0892, "lon": -42.8019},
    "PR": {"name": "Paraná", "capital": "Curitiba", "macro_region": "Sul", "lat": -25.4284, "lon": -49.2733},
    "RJ": {"name": "Rio de Janeiro", "capital": "Rio de Janeiro", "macro_region": "Sudeste", "lat": -22.9068, "lon": -43.1729},
    "RN": {"name": "Rio Grande do Norte", "capital": "Natal", "macro_region": "Nordeste", "lat": -5.7793, "lon": -35.2009},
    "RO": {"name": "Rondônia", "capital": "Porto Velho", "macro_region": "Norte", "lat": -8.7612, "lon": -63.9004},
    "RR": {"name": "Roraima", "capital": "Boa Vista", "macro_region": "Norte", "lat": 2.8235, "lon": -60.6758},
    "RS": {"name": "Rio Grande do Sul", "capital": "Porto Alegre", "macro_region": "Sul", "lat": -30.0346, "lon": -51.2177},
    "SC": {"name": "Santa Catarina", "capital": "Florianópolis", "macro_region": "Sul", "lat": -27.5954, "lon": -48.5480},
    "SE": {"name": "Sergipe", "capital": "Aracaju", "macro_region": "Nordeste", "lat": -10.9472, "lon": -37.0731},
    "SP": {"name": "São Paulo", "capital": "São Paulo", "macro_region": "Sudeste", "lat": -23.5505, "lon": -46.6333},
    "TO": {"name": "Tocantins", "capital": "Palmas", "macro_region": "Norte", "lat": -10.1840, "lon": -48.3336},
}

_BLOCKED_WEB_DOMAINS = frozenset({
    "wikipedia.org", "pt.wikipedia.org", "en.wikipedia.org", "g1.globo.com", "uol.com.br",
    "folha.uol.com.br", "estadao.com.br", "r7.com", "cnnbrasil.com.br", "youtube.com",
    "youtu.be", "medium.com", "reddit.com", "quora.com", "tiktok.com", "brainly.com.br",
    "todamateria.com.br", "significados.com.br", "mundoeducacao.uol.com.br",
    "brasilescola.uol.com.br", "infoescola.com", "jusbrasil.com.br", "scielo.br",
    "researchgate.net", "bbc.com", "terra.com.br", "ig.com.br", "mercadolivre.com.br",
    "amazon.com.br", "shopee.com.br", "magazineluiza.com.br",
    "indeed.com", "catho.com.br", "infojobs.com.br", "vagas.com.br", "gupy.io",
    "glassdoor.com", "glassdoor.com.br", "jooble.org", "trabalhabrasil.com.br",
    "empregos.com.br", "bne.com.br", "reclameaqui.com.br", "consumidor.gov.br",
    "gov.br", "sebrae.com.br", "olx.com.br", "enjoei.com.br", "americanas.com.br",
    "submarino.com.br", "casasbahia.com.br", "kabum.com.br",
})

_DIRECTORY_DOMAINS = (
    "google.com/maps", "maps.google.", "casadosdados.com.br", "cnpj.biz",
    "econodata.com.br", "empresite.com.br", "consultascnpj.com", "cnpja.com",
    "guiamais.com.br", "telelistas.net", "apontador.com.br", "solutudo.com.br",
    "infoplex.com.br", "serasaexperian.com.br", "situacaocadastral.com.br",
    "listapa.com.br", "guiatelefone.com", "empresafone.com.br", "leadjet.com.br",
    "empresaqui.com.br", "empresaaqui.com.br", "informecadastral.com.br",
    "cnpj.info", "cnpj.services", "cnpj.rocks", "consultacnpj.com",
    "speedio.com.br", "b2bleads.com.br", "hagah.com.br", "kekanto.com.br",
    "foursquare.com", "yelp.com", "yelp.com.br", "tripadvisor.com",
    "tripadvisor.com.br", "paginasamarelas.com.br", "achecerto.com.br",
    "guiadecidades.com.br", "encontra.com.br", "cybo.com", "infobel.com",
    "tuugo.com.br", "cylex.com.br", "hotfrog.com.br", "yalwa.com.br",
    "getninjas.com.br", "habitissimo.com.br", "starofservice.com.br",
    "doctoralia.com.br", "boaconsulta.com", "booking.com", "decolar.com",
    "airbnb.com", "expedia.com", "kompass.com", "dnb.com", "listamais.com.br",
    "telefones.com.br", "br.empresas.net", "achei.com.br", "encontre.com.br",
    "assistenciamedica.com.br", "catalogo.med.br", "catalogomed.com.br",
    "guiamedico.com.br", "medicos.com.br", "dentistas.com.br", "clinicas.com.br",
    "tavily.com", "zoominfo.com", "crunchbase.com", "rocketreach.co", "apollo.io",
    "opencorporates.com", "glassdoor.com", "glassdoor.com.br", "indeed.com",
)

_SOCIAL_LINK_DOMAINS = (
    "instagram.com", "facebook.com", "fb.com", "linktr.ee", "bio.link",
    "beacons.ai", "wa.me", "whatsapp.com", "ifood.com.br", "t.me",
    "tiktok.com", "linkedin.com", "twitter.com", "x.com",
)

DigitalPresenceCategory = Literal[
    "official_website",
    "social_network",
    "business_directory",
    "marketplace",
    "link_aggregator",
    "booking_platform",
    "commercial_profile",
    "unknown_url",
]


class URLClassification(BaseContract):
    """Deterministic classification of a business URL."""

    url: str
    domain: str | None = None
    category: DigitalPresenceCategory = "unknown_url"
    platform: str | None = None
    is_own_institutional_site: bool = False
    reason: str = ""


_SOCIAL_NETWORK_MAP: tuple[tuple[str, str], ...] = (
    ("instagram.com", "instagram"),
    ("facebook.com", "facebook"),
    ("fb.com", "facebook"),
    ("linkedin.com", "linkedin"),
    ("tiktok.com", "tiktok"),
    ("youtube.com", "youtube"),
    ("youtu.be", "youtube"),
    ("twitter.com", "twitter"),
    ("x.com", "x"),
    ("pinterest.com", "pinterest"),
    ("pinterest.com.br", "pinterest"),
)

_LINK_AGGREGATOR_MAP: tuple[tuple[str, str], ...] = (
    ("linktr.ee", "linktree"),
    ("bio.link", "bio_link"),
    ("beacons.ai", "beacons"),
    ("taplink.cc", "taplink"),
    ("heylink.me", "heylink"),
    ("instabio.cc", "instabio"),
    ("campsite.bio", "campsite"),
    ("linklist.bio", "linklist"),
    ("milkshake.app", "milkshake"),
    ("msha.ke", "milkshake"),
    ("solo.to", "solo_to"),
    ("flow.page", "flowpage"),
)

_BOOKING_PLATFORM_MAP: tuple[tuple[str, str], ...] = (
    ("doctoralia.com.br", "doctoralia"),
    ("doctoralia.com", "doctoralia"),
    ("boaconsulta.com", "boaconsulta"),
    ("calendly.com", "calendly"),
    ("booksy.com", "booksy"),
    ("trinks.com", "trinks"),
    ("gendo.com.br", "gendo"),
    ("avec.app", "avec"),
    ("setmore.com", "setmore"),
    ("acuityscheduling.com", "acuity"),
    ("simplybook.me", "simplybook"),
    ("fresha.com", "fresha"),
    ("mindbodyonline.com", "mindbody"),
)

_MARKETPLACE_MAP: tuple[tuple[str, str], ...] = (
    ("ifood.com.br", "ifood"),
    ("rappi.com.br", "rappi"),
    ("mercadolivre.com.br", "mercadolivre"),
    ("amazon.com.br", "amazon"),
    ("shopee.com.br", "shopee"),
    ("magazineluiza.com.br", "magalu"),
    ("americanas.com.br", "americanas"),
    ("submarino.com.br", "submarino"),
    ("casasbahia.com.br", "casasbahia"),
    ("kabum.com.br", "kabum"),
    ("olx.com.br", "olx"),
    ("enjoei.com.br", "enjoei"),
    ("elo7.com.br", "elo7"),
    ("booking.com", "booking"),
    ("airbnb.com", "airbnb"),
    ("airbnb.com.br", "airbnb"),
    ("decolar.com", "decolar"),
    ("expedia.com", "expedia"),
    ("getninjas.com.br", "getninjas"),
    ("habitissimo.com.br", "habitissimo"),
    ("starofservice.com.br", "starofservice"),
)

_COMMERCIAL_PROFILE_MAP: tuple[tuple[str, str], ...] = (
    ("wa.me", "whatsapp"),
    ("whatsapp.com", "whatsapp"),
    ("t.me", "telegram"),
    ("g.page", "google_business_profile"),
    ("business.site", "google_business_profile"),
    ("maps.app.goo.gl", "google_maps"),
)

_RE_ADDR_CITY_UF = re.compile(
    r"(?:^|[,;\-–\n]\s*)([A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ\s'’]{1,48}?)\s*[-–/]\s*([A-Za-z]{2})\s*(?:[,;\s]|$)"
)
_RE_TRAILING_COUNTRY = re.compile(r",?\s*\b(?:brasil|brazil)\b\s*$", re.IGNORECASE)


def _match_domain_map(host: str, mapping: tuple[tuple[str, str], ...]) -> str | None:
    for dom, platform in mapping:
        if host == dom or host.endswith("." + dom):
            return platform
    return None


def classify_digital_url(url: str | None) -> URLClassification:
    """Deterministically classify a business URL into one of 8 digital presence categories."""
    raw = str(url or "").strip()
    if not raw:
        return URLClassification(url="", category="unknown_url", reason="empty_url")
    candidate = raw if "://" in raw else f"https://{raw}"
    host = normalize_domain(candidate)
    if not host:
        return URLClassification(url=raw, category="unknown_url", reason="invalid_domain")
    lower = candidate.casefold()

    # Check Google Maps paths before generic domain checks.
    if "google.com/maps" in lower or "maps.google." in lower:
        return URLClassification(
            url=raw,
            domain=host,
            category="commercial_profile",
            platform="google_maps",
            is_own_institutional_site=False,
            reason="google_maps_profile",
        )

    for category, mapping in (
        ("social_network", _SOCIAL_NETWORK_MAP),
        ("link_aggregator", _LINK_AGGREGATOR_MAP),
        ("booking_platform", _BOOKING_PLATFORM_MAP),
        ("marketplace", _MARKETPLACE_MAP),
        ("commercial_profile", _COMMERCIAL_PROFILE_MAP),
    ):
        platform = _match_domain_map(host, mapping)
        if platform:
            return URLClassification(
                url=raw,
                domain=host,
                category=category,  # type: ignore[arg-type]
                platform=platform,
                is_own_institutional_site=False,
                reason=f"matched_{category}:{platform}",
            )

    for dom in _DIRECTORY_DOMAINS:
        if dom in ("google.com/maps", "maps.google."):
            continue
        if host == dom or host.endswith("." + dom) or (dom in lower and "/" in dom):
            return URLClassification(
                url=raw,
                domain=host,
                category="business_directory",
                platform=dom.split(".")[0],
                is_own_institutional_site=False,
                reason=f"matched_directory:{dom}",
            )

    if any(host == dom or host.endswith("." + dom) for dom in _BLOCKED_WEB_DOMAINS):
        return URLClassification(
            url=raw,
            domain=host,
            category="unknown_url",
            platform=host.split(".")[0],
            is_own_institutional_site=False,
            reason=f"blocked_generic_portal:{host}",
        )

    return URLClassification(
        url=raw,
        domain=host,
        category="official_website",
        platform=None,
        is_own_institutional_site=True,
        reason="public_own_domain",
    )


def extract_location_from_address_components(
    components: list[dict[str, Any]] | None,
) -> tuple[str | None, str | None]:
    """Extract (city, uf) from Google Places API (New) addressComponents when present."""
    if not isinstance(components, list):
        return None, None
    city: str | None = None
    uf: str | None = None
    for comp in components:
        if not isinstance(comp, dict):
            continue
        types = {str(t) for t in (comp.get("types") or [])}
        short_text = str(comp.get("shortText") or comp.get("short_name") or "").strip()
        long_text = str(comp.get("longText") or comp.get("long_name") or "").strip()
        if "administrative_area_level_2" in types and (long_text or short_text):
            city = long_text or short_text
        elif "locality" in types and not city and (long_text or short_text):
            city = long_text or short_text
        elif "administrative_area_level_1" in types and (short_text or long_text):
            uf = normalize_uf(short_text) or normalize_uf(long_text) or None
    return city, uf


def parse_city_state_from_address(address: str | None) -> tuple[str | None, str | None]:
    """Deterministically parse Brazilian (city, UF) from formattedAddress."""
    raw = str(address or "").strip()
    if not raw:
        return None, None
    cleaned = _RE_TRAILING_COUNTRY.sub("", raw)
    cleaned = _RE_CEP.sub("", cleaned).strip(" ,;-–")
    matches = _RE_ADDR_CITY_UF.findall(cleaned)
    for city_raw, uf_raw in reversed(matches):
        uf = normalize_uf(uf_raw)
        city = " ".join(city_raw.strip(" ,;-–").split())
        if uf in BRAZILIAN_STATES and len(city) >= 2 and not city.isdigit():
            return city, uf
    return None, None


def resolve_verified_location(
    *,
    raw_city: str | None = None,
    raw_state: str | None = None,
    formatted_address: str | None = None,
    address_components: list[dict[str, Any]] | None = None,
    fallback_city: str | None = None,
    fallback_state: str | None = None,
) -> dict[str, Any]:
    """Resolve and IBGE-validate (city, UF) without silently overwriting conflicts."""
    from backend.spector.providers.ibge_municipality import resolve_municipality_ibge

    comp_city, comp_uf = extract_location_from_address_components(address_components)
    addr_city, addr_uf = parse_city_state_from_address(formatted_address)
    exp_city = str(raw_city or "").strip() or None
    exp_uf = normalize_uf(raw_state) or None
    fb_city = str(fallback_city or "").strip() or None
    fb_uf = normalize_uf(fallback_state) or None

    chosen_city: str | None = None
    chosen_uf: str | None = None
    source = "none"

    for src_name, c_val, u_val in (
        ("address_components", comp_city, comp_uf),
        ("formatted_address", addr_city, addr_uf),
        ("explicit", exp_city, exp_uf),
        ("search_context", fb_city, fb_uf),
    ):
        if c_val and u_val:
            chosen_city, chosen_uf, source = c_val, u_val, src_name
            break
        if (c_val or u_val) and source == "none":
            chosen_city, chosen_uf, source = c_val, u_val, src_name
        elif source != "none":
            if not chosen_city and c_val:
                chosen_city = c_val
            if not chosen_uf and u_val:
                chosen_uf = u_val

    # Detect conflicts without overwriting the higher-priority place-level source.
    conflict = False
    place_city, place_uf = comp_city or addr_city, comp_uf or addr_uf
    for other_c, other_u in ((exp_city, exp_uf), (fb_city, fb_uf)):
        if place_city and other_c and normalize_text(place_city) != normalize_text(other_c):
            conflict = True
        if place_uf and other_u and place_uf != other_u:
            conflict = True

    ibge_match = resolve_municipality_ibge(chosen_city, chosen_uf) if (chosen_city and chosen_uf) else None
    if ibge_match is not None:
        return {
            "city": ibge_match.canonical_name,
            "state": ibge_match.uf,
            "ibge_code": ibge_match.ibge_code,
            "ibge_verified": True,
            "source": source,
            "conflict": conflict,
        }
    return {
        "city": chosen_city,
        "state": chosen_uf,
        "ibge_code": None,
        "ibge_verified": False,
        "source": source,
        "conflict": conflict,
    }

_RE_CNPJ = re.compile(r"\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b")
_RE_PHONE_BR = re.compile(r"(?:\+?55\s?)?(?:\(?\d{2}\)?\s?)(?:9?\d{4}[-.\s]?\d{4})")


def _strip_accents(value: str) -> str:
    norm = unicodedata.normalize("NFD", value)
    return "".join(ch for ch in norm if unicodedata.category(ch) != "Mn")


def normalize_uf(value: str | None) -> str:
    """Resolve a Brazilian UF code or full state name to uppercase 2-letter UF."""
    cleaned = (value or "").strip()
    if not cleaned:
        return ""
    upper = cleaned.upper()
    if upper in BRAZILIAN_STATES:
        return upper
    fold = _strip_accents(cleaned).casefold()
    for uf, info in BRAZILIAN_STATES.items():
        if _strip_accents(info["name"]).casefold() == fold:
            return uf
    return upper if len(upper) == 2 and upper.isalpha() else ""


def normalize_cnpj(raw: str | None) -> str | None:
    if not raw:
        return None
    digits = re.sub(r"\D", "", raw)
    return digits if len(digits) == 14 else None


def is_valid_cnpj(cnpj: str | None) -> bool:
    digits = normalize_cnpj(cnpj)
    if not digits or len(set(digits)) == 1:
        return False

    def _calc_digit(base: str, weights: tuple[int, ...]) -> str:
        total = sum(int(d) * w for d, w in zip(base, weights))
        rem = total % 11
        return "0" if rem < 2 else str(11 - rem)

    w1 = (5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)
    w2 = (6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)
    d1 = _calc_digit(digits[:12], w1)
    d2 = _calc_digit(digits[:12] + d1, w2)
    return digits[12:] == d1 + d2


def format_cnpj(cnpj: str | None) -> str:
    digits = normalize_cnpj(cnpj)
    if not digits:
        return cnpj or ""
    return f"{digits[:2]}.{digits[2:5]}.{digits[5:8]}/{digits[8:12]}-{digits[12:]}"


def extract_cnpjs_from_text(text: str | None) -> list[str]:
    if not text:
        return []
    found: list[str] = []
    for match in _RE_CNPJ.findall(text):
        digits = normalize_cnpj(match)
        if digits and is_valid_cnpj(digits) and digits not in found:
            found.append(digits)
    return found


def is_social_or_directory_url(url: str | None) -> bool:
    """Return True when URL points to social media, link-in-bio, messaging, booking, marketplace, or directory."""
    if not url:
        return False
    cls = classify_digital_url(url)
    return cls.category not in ("official_website", "unknown_url")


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
