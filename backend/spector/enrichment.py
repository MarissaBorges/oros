"""Free Maps discovery & Brazilian corporate (CNPJ/Receita) enrichment for Spector."""

from __future__ import annotations

import json
import math
import re
import sqlite3
import unicodedata
from typing import Any, Callable, Literal
from urllib.parse import quote_plus, urlsplit

import httpx
from pydantic import Field

from backend.cognition.tool_use import ToolRegistry
from backend.config.config_manager import ConfigManager
from backend.contracts.common import BaseContract, make_id, utc_now
from backend.tools.web import validate_public_http_url

from .business.evidence import (
    SOURCE_RELIABILITY,
    merge_field_evidence,
    record_not_found,
    record_unavailable,
)
from .business.schemas import (
    BusinessDossierAttributes,
    FieldAttribute,
    FieldEvidence,
    FieldStatus,
)
from .discovery import DiscoveryCandidate
from .models import Company, Evidence
from .repository import SpectorRepository, _document_key, _domain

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

_EDITORIAL_TITLE_PREFIXES = (
    "top 10", "top 5", "os melhores", "as melhores", "melhores ", "como ",
    "o que é", "o que e ", "guia completo", "dicas de", "wikipédia", "wikipedia",
    "saiba como", "entenda o que", "lista de ", "ranking dos", "ranking das",
)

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
)

_SOCIAL_LINK_DOMAINS = (
    "instagram.com", "facebook.com", "fb.com", "linktr.ee", "bio.link",
    "beacons.ai", "wa.me", "whatsapp.com", "ifood.com.br", "t.me",
    "tiktok.com", "linkedin.com", "twitter.com", "x.com",
)

_OSM_CATEGORY_RULES: tuple[tuple[tuple[str, ...], list[tuple[str, str]]], ...] = (
    (("odonto", "dentista", "ortodont"), [("amenity", "dentist"), ("healthcare", "dentist")]),
    (("clínica", "clinica", "médic", "medic", "saúde", "saude", "hospital", "laborat"), [("amenity", "clinic"), ("amenity", "doctors"), ("healthcare", "clinic"), ("healthcare", "laboratory")]),
    (("farmácia", "farmacia", "drogaria"), [("amenity", "pharmacy")]),
    (("restaurante", "bistrô", "bistro", "churrascaria", "pizzaria", "lanchonete"), [("amenity", "restaurant"), ("amenity", "fast_food")]),
    (("padaria", "panificadora", "confeitaria", "café", "cafeteria"), [("shop", "bakery"), ("amenity", "cafe")]),
    (("advocacia", "advogado", "jurídic", "juridic"), [("office", "lawyer")]),
    (("contabil", "contador", "escritório", "escritorio", "consultoria"), [("office", "accountant"), ("office", "company"), ("office", "consulting")]),
    (("academia", "fitness", "crossfit", "pilates"), [("leisure", "fitness_centre"), ("leisure", "sports_centre")]),
    (("oficina", "mecânica", "mecanica", "autopeças", "autopecas", "funilaria"), [("shop", "car_repair"), ("shop", "car_parts"), ("craft", "car_repair")]),
    (("supermercado", "mercado", "minimercado", "mercearia", "loja", "varejo"), [("shop", "supermarket"), ("shop", "convenience")]),
    (("hotel", "pousada", "hospedagem"), [("tourism", "hotel"), ("tourism", "guest_house")]),
    (("indústria", "industria", "fábrica", "fabrica", "metalúrgica", "metalurgica"), [("man_works", "yes"), ("landuse", "industrial"), ("office", "company")]),
    (("tecnologia", "software", "informática", "informatica", "ti "), [("office", "it"), ("office", "telecommunication"), ("shop", "computer")]),
    (("salão", "salao", "barbearia", "estética", "estetica", "beleza"), [("shop", "hairdresser"), ("shop", "beauty")]),
    (("escola", "colégio", "colegio", "curso", "faculdade"), [("amenity", "school"), ("amenity", "college")]),
    (("pet", "veterinár", "veterinar"), [("shop", "pet"), ("amenity", "veterinary")]),
    (("imobiliária", "imobiliaria", "corretora"), [("office", "estate_agent")]),
)

_RE_CNPJ = re.compile(r"\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b")
_RE_PHONE_BR = re.compile(r"(?:\+?55\s?)?(?:\(?\d{2}\)?\s?)(?:9?\d{4}[-.\s]?\d{4})")
_RE_EMPLOYEES = re.compile(
    r"(?:(\d{1,5}(?:\s*(?:a|-|–)\s*\d{1,5})?|\+\s*\d{1,5})\s*(?:funcion[áa]rios?|colaboradores?|empregados?))"
    r"|(?:porte\s+de\s+(\d{1,5}(?:-\d{1,5})?)\s+funcion[áa]rios?)",
    re.IGNORECASE,
)
_RE_REVENUE = re.compile(
    r"(?:faturamento|receita)(?:\s+(?:brut[ao]|anual|mensal))*\s*(?:de|estimad[ao]\s+em|entre|até)?\s*"
    r"(R\$\s*[\d.,]+(?:\s*(?:milh[õo]es?|milh[ãa]o|mil|bi(?:lh[õo]es?)?))?(?:\s*(?:a|e|-)\s*R\$\s*[\d.,]+(?:\s*(?:milh[õo]es?|mil|bi))?)?)",
    re.IGNORECASE,
)
_RE_RATING = re.compile(
    r"(?:(?:avalia[çc][ãa]o|nota|classifica[çc][ãa]o|rating)\s*(?:de|:)?\s*([0-5](?:[.,]\d{1,2})?))"
    r"|(?:([0-5](?:[.,]\d{1,2})?)\s*(?:★|⭐|/5|estrelas?|stars?))",
    re.IGNORECASE,
)
_RE_REVIEWS_COUNT = re.compile(
    r"(?:(\d{1,3}(?:[.,]\d{3})*|\d+)\s*(?:avalia[çc][õo]es|coment[áa]rios|reviews|opini[õo]es))"
    r"|(?:\((\d{1,3}(?:[.,]\d{3})*|\d+)\))",
    re.IGNORECASE,
)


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


def _build_maps_url(name: str, address: str | None = None, city: str | None = None, state: str | None = None) -> str:
    parts = [p.strip() for p in (name, address, city, state, "Brasil") if p and p.strip()]
    return f"https://www.google.com/maps/search/?api=1&query={quote_plus(' '.join(parts))}"


class GeoSearchScope(BaseContract):
    """Structured geographic & business-profile filters for Spector discovery."""

    scope: Literal["regional", "estadual", "federal"] = "regional"
    city: str = ""
    state: str = ""
    region: str = ""
    radius_km: int = Field(default=30, ge=5, le=250)
    state_mode: Literal["all", "capital_only", "interior_only", "specific_cities"] = "all"
    specific_cities: list[str] = Field(default_factory=list)
    macro_region: str = ""
    states: list[str] = Field(default_factory=list)
    capitals_only: bool = False
    company_types: list[str] = Field(default_factory=list)
    company_sizes: list[str] = Field(default_factory=list)
    min_rating: float | None = Field(default=None, ge=0.0, le=5.0)
    min_reviews: int | None = Field(default=None, ge=0)
    website_filter: Literal["all", "without_website", "social_only", "with_website"] = "all"
    only_offer_eligible: bool = False
    offer_mode: bool = False

    def resolved_state(self) -> str:
        return normalize_uf(self.state)

    def build_location_label(self) -> str:
        uf = self.resolved_state()
        if self.scope == "regional":
            parts = [p.strip() for p in (self.city, self.region, uf) if p and p.strip()]
            return ", ".join(parts) if parts else "Brasil"
        if self.scope == "estadual":
            info = BRAZILIAN_STATES.get(uf)
            if self.state_mode == "capital_only" and info:
                return f"{info['capital']}, {uf}"
            if self.state_mode == "specific_cities" and self.specific_cities:
                return f"{', '.join(self.specific_cities[:3])}, {uf}".strip(", ")
            return f"{info['name']} ({uf})" if info else (uf or "Brasil")
        if self.states:
            return f"Brasil ({', '.join(normalize_uf(s) for s in self.states[:5] if normalize_uf(s))})"
        if self.macro_region:
            return f"Região {self.macro_region}, Brasil"
        return "Brasil (Capitais)" if self.capitals_only else "Brasil"

    def build_search_locations(self) -> list[dict[str, str]]:
        """Return concrete {city, state, label} targets for search connectors."""
        uf = self.resolved_state()
        if self.scope == "regional":
            city = self.city.strip()
            region = self.region.strip()
            label = " ".join(p for p in (city, region, uf) if p).strip() or "Brasil"
            return [{"city": city, "state": uf, "region": region, "label": label}]

        if self.scope == "estadual":
            info = BRAZILIAN_STATES.get(uf, {})
            state_name = info.get("name", uf)
            capital = info.get("capital", "")
            if self.state_mode == "capital_only" and capital:
                return [{"city": capital, "state": uf, "region": "", "label": f"{capital} {uf}".strip()}]
            if self.state_mode == "specific_cities" and self.specific_cities:
                return [
                    {"city": c.strip(), "state": uf, "region": "", "label": f"{c.strip()} {uf}".strip()}
                    for c in self.specific_cities if c.strip()
                ][:5]
            if self.state_mode == "interior_only" and uf:
                return [{"city": "", "state": uf, "region": "interior", "label": f"interior {state_name} {uf}".strip()}]
            return [{"city": "", "state": uf, "region": "", "label": f"{state_name} {uf}".strip() or "Brasil"}]

        selected_ufs = [normalize_uf(s) for s in self.states if normalize_uf(s) in BRAZILIAN_STATES]
        if not selected_ufs and self.macro_region:
            mr_fold = _strip_accents(self.macro_region).casefold()
            selected_ufs = [
                code for code, info in BRAZILIAN_STATES.items()
                if _strip_accents(info["macro_region"]).casefold() == mr_fold
            ]
        if selected_ufs:
            targets = []
            for code in selected_ufs[:5]:
                info = BRAZILIAN_STATES[code]
                city = info["capital"] if self.capitals_only else ""
                label = f"{city} {code}".strip() if city else f"{info['name']} {code}"
                targets.append({"city": city, "state": code, "region": "", "label": label})
            return targets
        if self.capitals_only:
            return [
                {"city": BRAZILIAN_STATES[code]["capital"], "state": code, "region": "", "label": f"{BRAZILIAN_STATES[code]['capital']} {code}"}
                for code in ("SP", "RJ", "MG", "PR", "BA")
            ]
        return [{"city": "", "state": "", "region": "", "label": "Brasil"}]


# ---------------------------------------------------------------------------
# Brazilian CNPJ & corporate helpers
# ---------------------------------------------------------------------------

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


def classify_company_type(
    natureza_juridica: str | None,
    opcao_pelo_mei: bool | None = None,
    porte: str | None = None,
) -> str:
    if opcao_pelo_mei:
        return "MEI"
    nat = _strip_accents(natureza_juridica or "").casefold()
    if "sociedade limitada unipessoal" in nat or "slu" in nat:
        return "SLU"
    if "empresario (individual)" in nat or "empresario individual" in nat:
        if "microempreendedor" in nat or _strip_accents(porte or "").upper() == "MEI":
            return "MEI"
        return "EI"
    if "eireli" in nat:
        return "EIRELI"
    if "sociedade anonima" in nat or "s/a" in nat or "s.a." in nat:
        return "S/A"
    if "sociedade empresaria limitada" in nat or "limitada" in nat or "ltda" in nat:
        return "LTDA"
    if "cooperativa" in nat:
        return "Cooperativa"
    if "associacao" in nat or "fundacao" in nat:
        return "Associação/ONG"
    return (natureza_juridica or "").strip()[:40] or "Não informado"


def classify_company_size(porte: str | None, opcao_pelo_mei: bool | None = None) -> str:
    if opcao_pelo_mei:
        return "MEI"
    p = _strip_accents(porte or "").upper()
    if "MEI" in p or "MICROEMPREENDEDOR" in p:
        return "MEI"
    if p in ("ME", "MICRO EMPRESA", "MICROEMPRESA") or "01" == p:
        return "ME"
    if p in ("EPP", "EMPRESA DE PEQUENO PORTE") or "03" == p:
        return "EPP"
    if "DEMAIS" in p or "GRANDE" in p or "MEDIO" in p or "05" == p:
        return "Médio/Grande Porte"
    return (porte or "").strip() or "Não informado"


def estimate_revenue_by_size(company_size: str | None, share_capital: float | None = None) -> str:
    size = (company_size or "").upper()
    if size == "MEI":
        base = "Até R$ 81 mil/ano (teto legal MEI)"
    elif size == "ME":
        base = "Até R$ 360 mil/ano (teto legal ME)"
    elif size == "EPP":
        base = "De R$ 360 mil a R$ 4,8 milhões/ano (faixa legal EPP)"
    elif "MÉDIO" in size or "MEDIO" in size or "GRANDE" in size:
        base = "Acima de R$ 4,8 milhões/ano (faixa legal Demais/Médio-Grande)"
    else:
        base = "Não informado publicamente"
    if share_capital and share_capital > 0:
        cap = f"R$ {share_capital:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        return f"{base} · Capital Social: {cap}"
    return base


def extract_owner_full_name(
    legal_name: str | None,
    company_type: str | None,
    partners: list[dict[str, str]] | None = None,
) -> str | None:
    if partners:
        for p in partners:
            name = (p.get("name") or "").strip()
            if name:
                return name
    if company_type in ("MEI", "EI") and legal_name:
        cleaned = re.sub(r"\b\d{8,11}\b", "", legal_name).strip(" -.")
        if cleaned:
            return cleaned
    return None


def extract_employee_signal(text: str | None) -> str | None:
    if not text:
        return None
    match = _RE_EMPLOYEES.search(text)
    if not match:
        return None
    val = (match.group(1) or match.group(2) or "").strip()
    return f"{val} funcionários (sinal público)" if val else None


def extract_revenue_signal(text: str | None) -> str | None:
    if not text:
        return None
    match = _RE_REVENUE.search(text)
    if not match:
        return None
    val = re.sub(r"\s+", " ", match.group(1)).strip()
    return f"{val} (sinal público)" if val else None


_GENERIC_OSM_NAMES = frozenset({
    "odontologia", "dentista", "farmacia", "drogaria", "restaurante", "lanchonete",
    "mercado", "supermercado", "minimercado", "padaria", "clinica", "hospital",
    "loja", "bar", "cafe", "hotel", "pousada", "oficina", "mecanica", "academia",
    "escola", "colegio", "igreja", "praca", "posto", "caixa", "banco", "loterica",
    "correios", "comercio", "servicos", "empresa", "empresas", "escritorio",
})

_RE_NON_BUSINESS_TITLE = re.compile(
    r"(?:^\d+\s+melhores\b|\btop\s+\d+\b|"
    r"\bmelhores\s+(?:empresas|lojas|restaurantes|clinicas|servicos|estabelecimentos)\b|"
    r"\b(?:listas?\s+de\s+)?empresas\s+(?:em|de|na|no|da|do)\b|"
    r"\blista\s+telefonica\b|\blista\s+com\s+cnpj\b|\blistas?\s+de\s+empresas\b|"
    r"\bguia\s+(?:de\s+telefones|comercial|de\s+empresas|de\s+servicos)\b|"
    r"\bvagas?\s+(?:de|em|para)\b|\bempregos?\s+(?:em|de)\b|"
    r"\b\d[\d.,]*\s+empresas\b|"
    r"\breclamar\s+contra\b|\breclame\s+aqui\b|\bavalie\s+seu\s+perfil\b|"
    r"\bcomercio\s+e\s+varejo\s+em\b|\btelefones?,?\s*enderecos?\b|"
    r"^[a-z\s]{2,40},\s*[a-z]{2}\s*[\|\-–]\s*(?:guia|lista|empresas|telefones|vagas))",
    re.IGNORECASE,
)

_RE_NON_BUSINESS_PATH = re.compile(
    r"(?:/empresas-em-|/lista-cidade/|/listas-de-empresas/|/servicos/reclamar|"
    r"/vagas(?:/|$|-)|-vagas\.html|/empresas/)",
    re.IGNORECASE,
)


def _is_generic_osm_name(name: str) -> bool:
    cleaned = name.strip()
    if len(cleaned) < 3:
        return True
    fold = _strip_accents(cleaned).casefold()
    return fold in _GENERIC_OSM_NAMES


def _coords_to_bbox(lat: float, lon: float, radius_km: float) -> tuple[float, float, float, float]:
    dlat = radius_km / 111.0
    dlon = radius_km / max(111.0 * math.cos(math.radians(lat)), 15.0)
    return (
        round(lat - dlat, 5),
        round(lon - dlon, 5),
        round(lat + dlat, 5),
        round(lon + dlon, 5),
    )


def _normalize_osm_social_url(key: str, raw: str) -> str | None:
    val = raw.strip()
    if not val:
        return None
    if val.startswith(("http://", "https://")):
        try:
            return validate_public_http_url(val)
        except ValueError:
            return None
    handle = val.lstrip("@").strip("/")
    if not handle or " " in handle:
        return None
    k = key.lower()
    if "instagram" in k:
        candidate = f"https://instagram.com/{handle}"
    elif "facebook" in k:
        candidate = f"https://facebook.com/{handle}"
    elif "whatsapp" in k:
        digits = re.sub(r"\D+", "", val)
        if len(digits) < 10:
            return None
        if not digits.startswith("55") and len(digits) in (10, 11):
            digits = f"55{digits}"
        candidate = f"https://wa.me/{digits}"
    else:
        return None
    try:
        return validate_public_http_url(candidate)
    except ValueError:
        return None


def is_non_business_listing(url: str, title: str, *, cnpj: str | None = None) -> bool:
    """Return True when URL/title represents a directory, job board, complaint site, or editorial listicle."""
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower().removeprefix("www.")
    if any(host == blocked or host.endswith("." + blocked) for blocked in _BLOCKED_WEB_DOMAINS):
        return True
    if host.endswith((".gov.br", ".leg.br", ".jus.br", ".mp.br")):
        return True

    fold_title = _strip_accents(title.strip()).casefold()
    if any(fold_title.startswith(_strip_accents(prefix)) for prefix in _EDITORIAL_TITLE_PREFIXES):
        return True
    if _RE_NON_BUSINESS_TITLE.search(fold_title):
        return True

    has_valid_cnpj = bool(cnpj and is_valid_cnpj(cnpj))
    lower_url = url.lower()
    is_maps_url = "google.com/maps" in lower_url or "maps.google." in host
    if not is_maps_url and any(marker in lower_url for marker in _DIRECTORY_DOMAINS):
        if not has_valid_cnpj:
            return True
    if not has_valid_cnpj and not is_maps_url and _RE_NON_BUSINESS_PATH.search(parsed.path or ""):
        return True
    return False


def is_social_or_directory_url(url: str | None) -> bool:
    """Return True when URL points to social media, link-in-bio, messaging, or business directories."""
    if not url:
        return False
    lower = url.lower()
    if any(marker in lower for marker in _DIRECTORY_DOMAINS):
        return True
    host = (urlsplit(url).hostname or "").lower().removeprefix("www.")
    return any(host == dom or host.endswith("." + dom) for dom in _SOCIAL_LINK_DOMAINS)


def extract_rating_and_reviews(text: str | None) -> tuple[float | None, int | None]:
    """Extract star rating (0.0-5.0) and review count from Maps/web snippet text."""
    if not text:
        return None, None
    rating: float | None = None
    rm = _RE_RATING.search(text)
    if rm:
        raw_r = (rm.group(1) or rm.group(2) or "").replace(",", ".").strip()
        try:
            parsed = float(raw_r)
            if 0.0 <= parsed <= 5.0:
                rating = round(parsed, 2)
        except ValueError:
            rating = None

    reviews: int | None = None
    cm = _RE_REVIEWS_COUNT.search(text)
    if cm:
        raw_c = (cm.group(1) or cm.group(2) or "").replace(".", "").replace(",", "").strip()
        try:
            parsed_c = int(raw_c)
            if parsed_c >= 0:
                reviews = parsed_c
        except ValueError:
            reviews = None
    return rating, reviews


def evaluate_offer_eligibility(
    website_status: str,
    maps_rating: float | None,
    maps_reviews_count: int | None,
    *,
    min_rating: float | None = None,
    min_reviews: int | None = None,
    good_rating_threshold: float = 4.0,
) -> tuple[bool, str]:
    """Evaluate whether a company should enter Spector's 'Lista para Oferecer' (website offer)."""
    if website_status == "has_website":
        return False, "Já possui site próprio ativo"
    if website_status not in ("no_website", "social_only", "broken_website"):
        return False, "Situação de site ainda não verificada"

    if min_rating is not None and maps_rating is not None and maps_rating < min_rating:
        return False, f"Avaliação abaixo do mínimo exigido ({min_rating:.1f}★)"
    if min_rating is None and maps_rating is not None and maps_rating < good_rating_threshold:
        return False, f"Avaliação abaixo do corte ({good_rating_threshold:.1f}★)"
    if min_reviews is not None and (maps_reviews_count or 0) < min_reviews:
        return False, f"Menos de {min_reviews} avaliações"

    site_desc = {
        "no_website": "Sem site próprio",
        "social_only": "Apenas redes sociais (sem site próprio)",
        "broken_website": "Site fora do ar ou com erro",
    }[website_status]

    if maps_rating is not None:
        rev_part = f" · {maps_reviews_count} avaliações" if maps_reviews_count is not None else ""
        return True, f"{site_desc} · Boa avaliação ({maps_rating:.1f}★{rev_part})"
    return True, f"{site_desc} · Avaliação não informada publicamente"


def _is_offline_strict(config: ConfigManager | None) -> bool:
    if config is None:
        return False
    try:
        return config.get().system.offline_mode == "strict"
    except Exception:
        return False


_GENERIC_COMMERCIAL_TERMS = frozenset({
    "empresa", "empresas", "empresas locais", "empresas b2b locais",
    "comercio", "estabelecimentos", "negocios", "lojas",
})


def _extract_core_search_term(raw_term: str, targets: list[dict[str, str]]) -> str:
    """Strip location tokens/punctuation and deduplicate words; return '' for generic/empty terms."""
    cleaned = raw_term.strip()
    if not cleaned:
        return ""
    tokens_to_strip: list[str] = ["Brasil"]
    for t in targets:
        for field in ("city", "state", "region", "label"):
            val = str(t.get(field) or "").strip()
            if not val:
                continue
            tokens_to_strip.append(val)
            for piece in re.split(r"[,;/]+", val):
                piece_clean = piece.strip()
                if len(piece_clean) >= 2:
                    tokens_to_strip.append(piece_clean)
        uf = str(t.get("state") or "").strip().upper()
        if uf in BRAZILIAN_STATES:
            tokens_to_strip.append(BRAZILIAN_STATES[uf]["name"])

    # Remove longer pieces first to avoid partial remnants
    for part in sorted(set(tokens_to_strip), key=len, reverse=True):
        if len(part) >= 2:
            cleaned = re.sub(rf"(?<!\w){re.escape(part)}(?!\w)", " ", cleaned, flags=re.IGNORECASE)

    cleaned = re.sub(r"[^\w\sÀ-ÿ]", " ", cleaned)
    deduped: list[str] = []
    seen_toks: set[str] = set()
    for tok in cleaned.split():
        fold = _strip_accents(tok).casefold()
        if fold not in seen_toks:
            seen_toks.add(fold)
            deduped.append(tok)
    core = " ".join(deduped).strip()
    if _strip_accents(core).casefold() in _GENERIC_COMMERCIAL_TERMS:
        return ""
    return core


def _match_osm_filters(query: str) -> list[tuple[str, str]]:
    if not query.strip():
        return []
    fold = _strip_accents(query).casefold()
    for keywords, tags in _OSM_CATEGORY_RULES:
        if any(_strip_accents(kw) in fold for kw in keywords):
            return tags
    return []


# ---------------------------------------------------------------------------
# Stage 1A: OpenStreetMap Nominatim + Overpass (100% Free, Zero API Key)
# ---------------------------------------------------------------------------

class MapsBusinessConnector:
    """Discover real physical/commercial businesses via OpenStreetMap Overpass/Nominatim."""

    name = "google_maps_places"

    def __init__(
        self,
        *,
        config: ConfigManager | None = None,
        http_client: httpx.Client | None = None,
        timeout: float = 10.0,
    ) -> None:
        self.config = config
        self.http_client = http_client
        self.timeout = timeout

    def _client(self) -> tuple[httpx.Client, bool]:
        if self.http_client is not None:
            return self.http_client, False
        return httpx.Client(timeout=self.timeout, headers={"User-Agent": "OROS-Spector/1.0"}), True

    @staticmethod
    def _pick_best_geocode_item(items: list[dict[str, Any]]) -> dict[str, Any]:
        places = [item for item in items if isinstance(item, dict) and item.get("class") == "place"]
        pool = places or [item for item in items if isinstance(item, dict)]

        def _bbox_area(item: dict[str, Any]) -> tuple[int, float]:
            bb = item.get("boundingbox")
            if isinstance(bb, (list, tuple)) and len(bb) == 4:
                try:
                    south, north, west, east = (float(bb[0]), float(bb[1]), float(bb[2]), float(bb[3]))
                    return (0, abs(north - south) * abs(east - west))
                except (TypeError, ValueError):
                    pass
            return (1, float("inf"))

        return min(pool, key=_bbox_area)

    def _geocode(self, client: httpx.Client, place: str, state: str = "") -> tuple[float, float] | None:
        url = validate_public_http_url("https://nominatim.openstreetmap.org/search")
        uf = normalize_uf(state)
        queries: list[str] = []
        if uf and uf.casefold() not in place.casefold():
            queries.append(f"{place}, {uf}, Brasil")
        queries.append(f"{place}, Brasil")
        if uf in BRAZILIAN_STATES:
            state_name = BRAZILIAN_STATES[uf]["name"]
            if state_name.casefold() not in place.casefold():
                queries.append(f"{place}, {state_name}, Brasil")

        for q in dict.fromkeys(queries):
            resp = client.get(
                url,
                params={"q": q, "format": "json", "countrycodes": "br", "limit": 5},
                headers={"User-Agent": "OROS-Spector/1.0"},
            )
            resp.raise_for_status()
            items = resp.json()
            if isinstance(items, list) and items:
                best = self._pick_best_geocode_item(items)
                return float(best["lat"]), float(best["lon"])
        return None

    def _build_overpass_query(
        self,
        *,
        term: str,
        tags: list[tuple[str, str]],
        scope: GeoSearchScope,
        target: dict[str, str],
        coords: tuple[float, float] | None,
        limit: int,
    ) -> str:
        safe_term = re.sub(r'["\\]', "", term).strip()
        fetch_limit = min(max(limit * 4, 40), 100)
        clauses: list[str] = []
        eff_coords = coords
        uf = target.get("state") or scope.resolved_state()
        if eff_coords is None and uf in BRAZILIAN_STATES and not tags and not safe_term:
            info = BRAZILIAN_STATES[uf]
            eff_coords = (info["lat"], info["lon"])

        if eff_coords is not None:
            lat, lon = eff_coords
            if tags or safe_term:
                eff_radius_km = min(max(scope.radius_km, 5), 40)
                s, w, n, e = _coords_to_bbox(lat, lon, eff_radius_km)
                bbox = f"{s},{w},{n},{e}"
                for key, val in tags:
                    clauses.append(f'nwr["{key}"="{val}"]["name"]({bbox});')
                if safe_term:
                    clauses.append(f'nwr["name"~"{safe_term}",i]({bbox});')
            else:
                eff_radius_km = min(max(scope.radius_km, 5), 18)
                s, w, n, e = _coords_to_bbox(lat, lon, eff_radius_km)
                bbox = f"{s},{w},{n},{e}"
                clauses.extend([
                    f'node["shop"]["name"]({bbox});',
                    f'node["amenity"~"^(restaurant|cafe|bakery|fast_food|bar|pharmacy|clinic|dentist|doctors|veterinary|car_wash|fuel)$"]["name"]({bbox});',
                    f'node["office"]["name"]({bbox});',
                    f'node["craft"]["name"]({bbox});',
                    f'node["healthcare"]["name"]({bbox});',
                    f'node["tourism"~"^(hotel|motel|guest_house|hostel)$"]["name"]({bbox});',
                ])
            return f"[out:json][timeout:12];({''.join(clauses)});out center {fetch_limit};"

        if uf in BRAZILIAN_STATES:
            for key, val in tags:
                clauses.append(f'nwr["{key}"="{val}"]["name"](area.searchArea);')
            if safe_term:
                clauses.append(f'nwr["name"~"{safe_term}",i](area.searchArea);')
            return (
                f'[out:json][timeout:12];area["ISO3166-2"="BR-{uf}"]->.searchArea;'
                f"({''.join(clauses)});out center {fetch_limit};"
            )
        return ""

    def search(
        self,
        query: str,
        limit: int,
        *,
        task_id: str,
        geo: GeoSearchScope | dict[str, Any] | None = None,
    ) -> list[DiscoveryCandidate]:
        if self.http_client is None and _is_offline_strict(self.config):
            raise RuntimeError("Maps discovery disabled in strict offline mode")

        scope = geo if isinstance(geo, GeoSearchScope) else GeoSearchScope.model_validate(geo or {})
        raw_term = query.strip()
        targets = scope.build_search_locations()
        core_term = _extract_core_search_term(raw_term, targets)
        tags = _match_osm_filters(core_term) if core_term else []

        client, should_close = self._client()
        candidates: list[DiscoveryCandidate] = []
        collect_limit = max(limit * 3, 30)
        seen: set[str] = set()
        overpass_urls = (
            validate_public_http_url("https://overpass.openstreetmap.fr/api/interpreter"),
            validate_public_http_url("https://maps.mail.ru/osm/tools/overpass/api/interpreter"),
            validate_public_http_url("https://overpass-api.de/api/interpreter"),
            validate_public_http_url("https://overpass.kumi.systems/api/interpreter"),
        )

        def _run_target(target: dict[str, str]) -> None:
            coords: tuple[float, float] | None = None
            place_query = target.get("city") or target.get("label") or ""
            if target.get("city") or scope.scope == "regional":
                try:
                    if place_query and place_query.casefold() != "brasil":
                        coords = self._geocode(client, place_query, state=target.get("state", ""))
                except Exception:
                    coords = None
            if coords is None and target.get("state") in BRAZILIAN_STATES:
                info = BRAZILIAN_STATES[target["state"]]
                coords = (info["lat"], info["lon"])

            ql = self._build_overpass_query(
                term=core_term,
                tags=tags,
                scope=scope,
                target=target,
                coords=coords,
                limit=limit,
            )
            if not ql:
                return

            elements: list[dict[str, Any]] = []
            for endpoint in overpass_urls:
                try:
                    resp = client.post(endpoint, data={"data": ql})
                    resp.raise_for_status()
                    data = resp.json()
                    if not isinstance(data, dict):
                        continue
                    elements = data.get("elements") or []
                    remark = str(data.get("remark") or "").lower()
                    if not elements and any(tok in remark for tok in ("error", "timeout", "runtime")):
                        continue
                    break
                except Exception:
                    continue

            for el in elements:
                if len(candidates) >= collect_limit:
                    break
                el_tags = el.get("tags") or {}
                name = str(el_tags.get("name") or "").strip()
                if not name or _is_generic_osm_name(name):
                    continue
                street = str(el_tags.get("addr:street") or "").strip()
                number = str(el_tags.get("addr:housenumber") or "").strip()
                suburb = str(el_tags.get("addr:suburb") or el_tags.get("addr:neighbourhood") or "").strip()
                city = str(el_tags.get("addr:city") or target.get("city") or "").strip() or None
                state = normalize_uf(el_tags.get("addr:state") or target.get("state") or scope.state) or None
                addr_parts = [p for p in (f"{street} {number}".strip(), suburb) if p]
                address = ", ".join(addr_parts) or None
                phone = str(
                    el_tags.get("contact:phone")
                    or el_tags.get("phone")
                    or el_tags.get("contact:mobile")
                    or el_tags.get("mobile")
                    or el_tags.get("contact:whatsapp")
                    or ""
                ).strip() or None
                email = str(el_tags.get("contact:email") or el_tags.get("email") or "").strip() or None
                website_raw = str(
                    el_tags.get("contact:website") or el_tags.get("website") or el_tags.get("url") or ""
                ).strip() or None
                website: str | None = None
                if website_raw:
                    candidate_url = website_raw if "://" in website_raw else f"https://{website_raw}"
                    try:
                        website = validate_public_http_url(candidate_url)
                    except ValueError:
                        website = None

                social_profiles: dict[str, str] = {}
                for raw_key, prof_key in (
                    ("contact:instagram", "instagram"),
                    ("instagram", "instagram"),
                    ("contact:facebook", "facebook"),
                    ("facebook", "facebook"),
                    ("contact:whatsapp", "whatsapp"),
                ):
                    if prof_key in social_profiles:
                        continue
                    raw_val = str(el_tags.get(raw_key) or "").strip()
                    if raw_val:
                        norm_social = _normalize_osm_social_url(raw_key, raw_val)
                        if norm_social:
                            social_profiles[prof_key] = norm_social

                maps_url = _build_maps_url(name, address, city, state)
                category = str(
                    el_tags.get("healthcare")
                    or el_tags.get("amenity")
                    or el_tags.get("shop")
                    or el_tags.get("office")
                    or el_tags.get("craft")
                    or el_tags.get("tourism")
                    or ""
                ).strip() or None

                dedup_key = f"{name.casefold()}:{(city or '').casefold()}"
                osm_id_key = f"osm:{el.get('type', 'node')}:{el.get('id')}" if el.get("id") is not None else ""
                if dedup_key in seen or (osm_id_key and osm_id_key in seen):
                    continue
                seen.add(dedup_key)
                if osm_id_key:
                    seen.add(osm_id_key)

                candidates.append(
                    DiscoveryCandidate(
                        name=name[:300],
                        source_url=maps_url,
                        website=website,
                        city=city,
                        state=state,
                        country="BR",
                        address=address,
                        phone=phone,
                        email=email,
                        social_profiles=social_profiles,
                        maps_url=maps_url,
                        maps_category=category,
                        quality=0.82 if (website or address or phone or email or social_profiles) else 0.72,
                    )
                )

        try:
            for target in targets:
                if len(candidates) >= collect_limit:
                    break
                _run_target(target)

            if not candidates and scope.scope == "regional" and scope.region.strip():
                base_city = _strip_accents(scope.city.strip()).casefold()
                base_uf = scope.resolved_state()
                neighbors = [
                    n.strip()
                    for n in re.split(r"[,;/]+", scope.region)
                    if n.strip() and _strip_accents(n.strip()).casefold() != base_city
                ]
                for neighbor in neighbors[:2]:
                    if len(candidates) >= limit:
                        break
                    _run_target({"city": neighbor, "state": base_uf, "region": "", "label": f"{neighbor} {base_uf}".strip()})
        finally:
            if should_close:
                client.close()

        if scope.only_offer_eligible or scope.website_filter in ("without_website", "social_only"):
            candidates.sort(
                key=lambda c: (
                    1 if (c.website is None or is_social_or_directory_url(c.website)) else 0,
                    1 if (c.phone or c.email or c.social_profiles) else 0,
                    1 if c.address else 0,
                    c.quality,
                ),
                reverse=True,
            )
        return candidates[:limit]


# ---------------------------------------------------------------------------
# Stage 1B: Google Maps & Corporate Directory Web Search (Governed)
# ---------------------------------------------------------------------------

class GoogleMapsWebConnector:
    """Governed web_search targeting Google Maps places and Brazilian business directories."""

    name = "google_maps_web"

    def __init__(
        self,
        tools: ToolRegistry | None = None,
        *,
        search_fn: Callable[[str, int], list[dict[str, Any]]] | None = None,
    ) -> None:
        if tools is not None and not tools.is_governed:
            raise ValueError("GoogleMapsWebConnector requires a governed ToolRegistry")
        if tools is None and search_fn is None:
            raise ValueError("Provide a governed ToolRegistry or search_fn")
        self.tools = tools
        self.search_fn = search_fn

    def _run_search(self, query: str, limit: int, task_id: str) -> list[dict[str, Any]]:
        if self.search_fn is not None:
            return self.search_fn(query, limit)
        assert self.tools is not None
        call = {
            "type": "function",
            "function": {
                "name": "web_search",
                "arguments": json.dumps({"query": query, "max_results": min(limit, 20)}),
            },
        }
        obs = self.tools.execute(call, allowed_names={"web_search"}, task_id=task_id, specialist="knowledge")
        if obs.status not in ("completed", "partially_completed") or not obs.allowed:
            raise RuntimeError(obs.error or f"web_search gateway status: {obs.status}")
        payload = json.loads(obs.result) if isinstance(obs.result, str) else obs.result
        if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
            raise ValueError("Invalid web search response")
        if payload.get("error"):
            raise RuntimeError(str(payload["error"]))
        return payload["results"]

    @staticmethod
    def _is_editorial_or_blocked(url: str, title: str, *, cnpj: str | None = None) -> bool:
        return is_non_business_listing(url, title, cnpj=cnpj)

    @staticmethod
    def _clean_business_name(title: str) -> str:
        cleaned = re.sub(r"^(?:P[áa]gina Inicial|Home|In[íi]cio)\s*[\|\-–:]\s*", "", title.strip(), flags=re.IGNORECASE)
        cleaned = re.split(
            r"\s+(?:-|–|\|)\s+(?:CNPJ|Google Maps|Econodata|Casa dos Dados|Empresite|GuiaMais|Apontador|Guia Telefone|Listapa|Reclame AQUI|Instagram|Facebook)\b",
            cleaned,
            maxsplit=1,
            flags=re.IGNORECASE,
        )[0]
        cleaned = re.sub(r"\bCNPJ\s*\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b", "", cleaned, flags=re.IGNORECASE)
        return cleaned.strip(" -|–")[:300]

    def search(
        self,
        query: str,
        limit: int,
        *,
        task_id: str,
        geo: GeoSearchScope | dict[str, Any] | None = None,
    ) -> list[DiscoveryCandidate]:
        scope = geo if isinstance(geo, GeoSearchScope) else GeoSearchScope.model_validate(geo or {})
        targets = scope.build_search_locations()
        core_term = _extract_core_search_term(query, targets)
        per_target = max(3, min(10, limit))
        candidates: list[DiscoveryCandidate] = []
        seen_urls: set[str] = set()

        for target in targets[:3]:
            if len(candidates) >= limit:
                break
            loc = " ".join(p for p in (target.get("city"), target.get("state")) if p).strip() or target.get("label") or "Brasil"
            if core_term:
                primary_q = (
                    f"{core_term} {loc} avaliações google maps -vagas -lista -guia".strip()
                    if scope.min_rating is not None
                    else f"{core_term} {loc} telefone endereço -vagas -lista -guia".strip()
                )
                fallback_q = f"{core_term} {loc} -vagas -lista -guia".strip()
            else:
                primary_q = f"site:google.com/maps/place {loc}".strip()
                fallback_q = f"restaurante clinica loja {loc} -lista -guia -vagas -melhores".strip()
            results = self._run_search(primary_q, per_target, task_id)
            if not results and fallback_q != primary_q:
                results = self._run_search(fallback_q, per_target, task_id)
            for item in results:
                if len(candidates) >= limit:
                    break
                if not isinstance(item, dict) or not item.get("url") or not item.get("title"):
                    continue
                try:
                    url = validate_public_http_url(str(item["url"]))
                except ValueError:
                    continue
                if url in seen_urls:
                    continue
                title = str(item["title"])
                snippet = str(item.get("snippet") or item.get("text") or "")
                cnpjs = extract_cnpjs_from_text(f"{title} {snippet} {url}")
                cnpj = cnpjs[0] if cnpjs else None
                if self._is_editorial_or_blocked(url, title, cnpj=cnpj):
                    continue
                name = self._clean_business_name(title)
                if not name:
                    continue
                phone_m = _RE_PHONE_BR.search(snippet)
                phone = phone_m.group(0).strip() if phone_m else None
                rating, reviews_count = extract_rating_and_reviews(f"{title} {snippet}")
                is_dir_or_social = is_social_or_directory_url(url)
                website = None if is_dir_or_social else url
                maps_url = url if "google.com/maps" in url.lower() else _build_maps_url(name, None, target.get("city"), target.get("state"))
                seen_urls.add(url)
                candidates.append(
                    DiscoveryCandidate(
                        name=name,
                        source_url=url,
                        website=website,
                        document_number=format_cnpj(cnpj) if cnpj else None,
                        city=target.get("city") or None,
                        state=target.get("state") or scope.resolved_state() or None,
                        country="BR",
                        phone=phone,
                        maps_url=maps_url,
                        maps_rating=rating,
                        maps_reviews_count=reviews_count,
                        snippet=snippet[:400] or None,
                        quality=0.75 if (cnpj or "google.com/maps" in url.lower()) else 0.60,
                    )
                )
        return candidates


# ---------------------------------------------------------------------------
# Stage 2: Corporate CNPJ / Receita / Size / Revenue Enrichment Service
# ---------------------------------------------------------------------------

class CorporateEnrichmentService:
    """Enrich discovered companies via BrasilAPI / CNPJa / ReceitaWS and public web signals."""

    def __init__(
        self,
        repository: SpectorRepository,
        *,
        tool_registry: ToolRegistry | None = None,
        config: ConfigManager | None = None,
        http_client: httpx.Client | None = None,
        search_fn: Callable[[str, int], list[dict[str, Any]]] | None = None,
        extract_fn: Callable[[str, int], dict[str, Any]] | None = None,
        timeout: float = 10.0,
    ) -> None:
        self.repository = repository
        self.tool_registry = tool_registry
        self.config = config
        self.http_client = http_client
        self.search_fn = search_fn
        self.extract_fn = extract_fn
        self.timeout = timeout

    def _client(self) -> tuple[httpx.Client, bool]:
        if self.http_client is not None:
            return self.http_client, False
        return httpx.Client(timeout=self.timeout, headers={"User-Agent": "OROS-Spector/1.0"}), True

    def _web_search(
        self,
        query: str,
        limit: int,
        task_id: str,
        *,
        _web_state: dict[str, int] | None = None,
        _status_out: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        if _web_state is not None and _web_state.get("consecutive_empty", 0) >= 4:
            if _status_out is not None:
                _status_out["unavailable"] = True
                _status_out["reason"] = "circuit_breaker"
            return []

        results: list[dict[str, Any]] = []
        unavailable = False
        reason = ""
        if self.search_fn is not None:
            try:
                results = list(self.search_fn(query, limit) or [])
            except Exception as exc:
                results = []
                unavailable = True
                reason = f"search_fn_error:{type(exc).__name__}"
        elif self.tool_registry is not None and self.tool_registry.is_governed and not _is_offline_strict(self.config):
            call = {
                "type": "function",
                "function": {
                    "name": "web_search",
                    "arguments": json.dumps({"query": query, "max_results": min(limit, 10)}),
                },
            }
            try:
                obs = self.tool_registry.execute(call, allowed_names={"web_search"}, task_id=task_id, specialist="knowledge")
                if obs.status in ("completed", "partially_completed") and obs.allowed:
                    payload = json.loads(obs.result) if isinstance(obs.result, str) else obs.result
                    if isinstance(payload, dict):
                        if payload.get("error"):
                            unavailable = True
                            reason = str(payload.get("error"))[:120]
                        else:
                            results = list(payload.get("results") or [])
                    else:
                        unavailable = True
                        reason = "invalid_payload"
                else:
                    unavailable = True
                    reason = f"tool_status:{obs.status}"
            except Exception as exc:
                results = []
                unavailable = True
                reason = f"tool_exception:{type(exc).__name__}"
        else:
            unavailable = True
            reason = "offline_or_unconfigured"

        if _status_out is not None:
            _status_out["unavailable"] = unavailable
            if reason:
                _status_out["reason"] = reason

        if _web_state is not None and not unavailable:
            _web_state["consecutive_empty"] = 0 if results else (_web_state.get("consecutive_empty", 0) + 1)
        return results

    def _web_extract(self, url: str, max_chars: int, task_id: str) -> dict[str, Any]:
        if self.extract_fn is not None:
            return self.extract_fn(url, max_chars)
        if self.tool_registry is None or not self.tool_registry.is_governed or _is_offline_strict(self.config):
            return {}
        call = {
            "type": "function",
            "function": {
                "name": "web_extract",
                "arguments": json.dumps({"url": url, "max_chars": max_chars}),
            },
        }
        try:
            obs = self.tool_registry.execute(call, allowed_names={"web_extract"}, task_id=task_id, specialist="knowledge")
            if obs.status not in ("completed", "partially_completed") or not obs.allowed:
                return {}
            payload = json.loads(obs.result) if isinstance(obs.result, str) else obs.result
            return payload if isinstance(payload, dict) else {}
        except Exception:
            return {}

    def _find_cnpj_for_candidate(
        self,
        name: str,
        city: str | None,
        state: str | None,
        website: str | None,
        task_id: str,
        *,
        _web_state: dict[str, int] | None = None,
    ) -> tuple[str | None, str | None]:
        if website:
            extracted = self._web_extract(website, 4000, task_id)
            text = str(extracted.get("text") or "")
            cnpjs = extract_cnpjs_from_text(text)
            if cnpjs:
                return cnpjs[0], website

        loc = " ".join(p for p in (city, state) if p).strip()
        q = f'"{name}" {loc} CNPJ'.strip() if loc else f'"{name}" CNPJ'
        results = self._web_search(q, 6, task_id, _web_state=_web_state)
        if not results and len(name.split()) >= 2:
            q_unquoted = f"{name} {loc} CNPJ".strip() if loc else f"{name} CNPJ"
            if q_unquoted != q:
                results = self._web_search(q_unquoted, 6, task_id, _web_state=_web_state)
        name_tokens = {t for t in _strip_accents(name).casefold().split() if len(t) >= 3}
        best_cnpj: str | None = None
        best_url: str | None = None
        best_score = -1
        for item in results:
            title = str(item.get("title") or "")
            snippet = str(item.get("snippet") or item.get("text") or "")
            url = str(item.get("url") or "")
            cnpjs = extract_cnpjs_from_text(f"{title} {snippet} {url}")
            if not cnpjs:
                continue
            haystack = _strip_accents(f"{title} {snippet}").casefold()
            overlap = sum(1 for tok in name_tokens if tok in haystack)
            if overlap > best_score:
                best_score = overlap
                best_cnpj = cnpjs[0]
                best_url = url or None
        return best_cnpj, best_url

    def _fetch_cnpj_record(self, cnpj14: str) -> tuple[dict[str, Any] | None, str | None, str | None]:
        if self.http_client is None and _is_offline_strict(self.config):
            return None, None, None
        endpoints = (
            ("brasilapi", validate_public_http_url(f"https://brasilapi.com.br/api/cnpj/v1/{cnpj14}")),
            ("cnpja", validate_public_http_url(f"https://open.cnpja.com/office/{cnpj14}")),
            ("receitaws", validate_public_http_url(f"https://receitaws.com.br/v1/cnpj/{cnpj14}")),
        )
        client, should_close = self._client()
        try:
            for source_name, url in endpoints:
                try:
                    resp = client.get(url)
                    if resp.status_code != 200:
                        continue
                    data = resp.json()
                    if not isinstance(data, dict):
                        continue
                    if source_name == "receitaws" and data.get("status") == "ERROR":
                        continue
                    return self._normalize_corporate_payload(source_name, data, cnpj14), source_name, url
                except Exception:
                    continue
        finally:
            if should_close:
                client.close()
        return None, None, None

    @staticmethod
    def _normalize_corporate_payload(source: str, data: dict[str, Any], cnpj14: str) -> dict[str, Any]:
        if source == "brasilapi":
            legal_name = str(data.get("razao_social") or "").strip()
            trade_name = str(data.get("nome_fantasia") or "").strip() or None
            natureza = str(data.get("natureza_juridica") or "").strip() or None
            is_mei = bool(data.get("opcao_pelo_mei"))
            is_simples = bool(data.get("opcao_pelo_simples"))
            porte = str(data.get("porte") or "").strip() or None
            capital = float(data["capital_social"]) if data.get("capital_social") not in (None, "") else None
            partners = [
                {
                    "name": str(q.get("nome_socio") or "").strip(),
                    "role": str(q.get("qualificacao_socio") or "Sócio").strip(),
                }
                for q in (data.get("qsa") or [])
                if isinstance(q, dict) and q.get("nome_socio")
            ]
            cnae_main = str(data.get("cnae_fiscal") or "").strip() or None
            cnae_desc = str(data.get("cnae_fiscal_descricao") or "").strip() or None
            reg_status = str(data.get("descricao_situacao_cadastral") or "").strip() or None
            founded_at = str(data.get("data_inicio_atividade") or "").strip() or None
            addr = ", ".join(
                p for p in (
                    f"{data.get('logradouro', '')} {data.get('numero', '')}".strip(),
                    str(data.get("bairro") or "").strip(),
                ) if p
            ) or None
            city = str(data.get("municipio") or "").strip() or None
            state = normalize_uf(data.get("uf")) or None
            phone = str(data.get("ddd_telefone_1") or "").strip() or None
            email = str(data.get("email") or "").strip() or None
        elif source == "cnpja":
            company_obj = data.get("company") if isinstance(data.get("company"), dict) else {}
            legal_name = str(company_obj.get("name") or data.get("name") or "").strip()
            trade_name = str(data.get("alias") or "").strip() or None
            nat_obj = company_obj.get("nature") if isinstance(company_obj.get("nature"), dict) else {}
            natureza = str(nat_obj.get("text") or "").strip() or None
            simples_obj = company_obj.get("simples") if isinstance(company_obj.get("simples"), dict) else {}
            simei_obj = company_obj.get("simei") if isinstance(company_obj.get("simei"), dict) else {}
            is_mei = bool(simei_obj.get("optant"))
            is_simples = bool(simples_obj.get("optant"))
            size_obj = company_obj.get("size") if isinstance(company_obj.get("size"), dict) else {}
            porte = str(size_obj.get("acronym") or size_obj.get("text") or "").strip() or None
            capital = float(company_obj["equity"]) if company_obj.get("equity") not in (None, "") else None
            partners = [
                {
                    "name": str((m.get("person") or {}).get("name") or "").strip(),
                    "role": str((m.get("role") or {}).get("text") or "Sócio").strip(),
                }
                for m in (company_obj.get("members") or [])
                if isinstance(m, dict) and (m.get("person") or {}).get("name")
            ]
            main_act = data.get("mainActivity") if isinstance(data.get("mainActivity"), dict) else {}
            cnae_main = str(main_act.get("id") or "").strip() or None
            cnae_desc = str(main_act.get("text") or "").strip() or None
            st_obj = data.get("status") if isinstance(data.get("status"), dict) else {}
            reg_status = str(st_obj.get("text") or "").strip() or None
            founded_at = str(data.get("founded") or "").strip() or None
            addr_obj = data.get("address") if isinstance(data.get("address"), dict) else {}
            addr = ", ".join(
                p for p in (
                    f"{addr_obj.get('street', '')} {addr_obj.get('number', '')}".strip(),
                    str(addr_obj.get("district") or "").strip(),
                ) if p
            ) or None
            city = str(addr_obj.get("city") or "").strip() or None
            state = normalize_uf(addr_obj.get("state")) or None
            phones = data.get("phones") or []
            phone = (
                f"{phones[0].get('area', '')}{phones[0].get('number', '')}".strip()
                if phones and isinstance(phones[0], dict) else None
            )
            emails = data.get("emails") or []
            email = (
                str(emails[0].get("address") or "").strip()
                if emails and isinstance(emails[0], dict) else None
            )
        else:  # receitaws
            legal_name = str(data.get("nome") or "").strip()
            trade_name = str(data.get("fantasia") or "").strip() or None
            natureza = str(data.get("natureza_juridica") or "").strip() or None
            simei = data.get("simei") if isinstance(data.get("simei"), dict) else {}
            simples = data.get("simples") if isinstance(data.get("simples"), dict) else {}
            is_mei = bool(simei.get("optante"))
            is_simples = bool(simples.get("optante"))
            porte = str(data.get("porte") or "").strip() or None
            raw_cap = str(data.get("capital_social") or "").replace(",", ".").strip()
            try:
                capital = float(raw_cap) if raw_cap else None
            except ValueError:
                capital = None
            partners = [
                {
                    "name": str(q.get("nome") or "").strip(),
                    "role": str(q.get("qual") or "Sócio").strip(),
                }
                for q in (data.get("qsa") or [])
                if isinstance(q, dict) and q.get("nome")
            ]
            ativ = data.get("atividade_principal") or []
            cnae_main = str(ativ[0].get("code") or "").strip() if ativ and isinstance(ativ[0], dict) else None
            cnae_desc = str(ativ[0].get("text") or "").strip() if ativ and isinstance(ativ[0], dict) else None
            reg_status = str(data.get("situacao") or "").strip() or None
            founded_at = str(data.get("abertura") or "").strip() or None
            addr = ", ".join(
                p for p in (
                    f"{data.get('logradouro', '')} {data.get('numero', '')}".strip(),
                    str(data.get("bairro") or "").strip(),
                ) if p
            ) or None
            city = str(data.get("municipio") or "").strip() or None
            state = normalize_uf(data.get("uf")) or None
            phone = str(data.get("telefone") or "").strip() or None
            email = str(data.get("email") or "").strip() or None

        company_type = classify_company_type(natureza, is_mei, porte)
        company_size = classify_company_size(porte, is_mei)
        tax_regime = "MEI" if is_mei else ("Simples Nacional" if is_simples else "Regime Normal")
        owner_full_name = extract_owner_full_name(legal_name, company_type, partners)
        revenue_info = estimate_revenue_by_size(company_size, capital)

        return {
            "legal_name": legal_name,
            "trade_name": trade_name,
            "document_number": format_cnpj(cnpj14),
            "company_type": company_type,
            "legal_nature": natureza,
            "tax_regime": tax_regime,
            "company_size": company_size,
            "share_capital": capital,
            "partners": partners,
            "owner_full_name": owner_full_name,
            "cnae_main": cnae_main,
            "cnae_description": cnae_desc,
            "registration_status": reg_status,
            "founded_at": founded_at,
            "address": addr,
            "city": city,
            "state": state,
            "phone": phone,
            "email": email,
            "revenue_info": revenue_info,
            "revenue_source": "estimativa_porte" if company_size != "Não informado" else "nao_informado",
        }

    def _search_public_size_and_revenue(
        self,
        name: str,
        city: str | None,
        state: str | None,
        task_id: str,
        *,
        _web_state: dict[str, int] | None = None,
    ) -> dict[str, Any]:
        loc = " ".join(p for p in (city, state) if p).strip()
        q = f'"{name}" {loc} funcionários faturamento'.strip() if loc else f'"{name}" funcionários faturamento'
        results = self._web_search(q, 5, task_id, _web_state=_web_state)
        emp_info: str | None = None
        rev_info: str | None = None
        emp_url: str | None = None
        rev_url: str | None = None
        for item in results:
            text = f"{item.get('title', '')} {item.get('snippet', '') or item.get('text', '')}"
            url = str(item.get("url") or "") or None
            if emp_info is None:
                found_emp = extract_employee_signal(text)
                if found_emp:
                    emp_info = found_emp
                    emp_url = url
            if rev_info is None:
                found_rev = extract_revenue_signal(text)
                if found_rev:
                    rev_info = found_rev
                    rev_url = url
        return {
            "employee_count_info": emp_info,
            "employee_url": emp_url,
            "revenue_info": rev_info,
            "revenue_url": rev_url,
        }

    def _probe_website_active(self, url: str) -> bool | None:
        """Probe whether a public non-social website responds (< 400 or anti-bot 401/403/405/429)."""
        try:
            safe_url = validate_public_http_url(url)
        except ValueError:
            return False
        if self.http_client is None and _is_offline_strict(self.config):
            return None
        client, should_close = self._client()
        try:
            for method in ("HEAD", "GET"):
                try:
                    resp = client.request(method, safe_url, follow_redirects=True, timeout=4.0)
                    if resp.status_code < 400:
                        return True
                    if method == "HEAD" and resp.status_code in (401, 403, 405, 429, 501):
                        continue
                    if method == "GET" and resp.status_code in (401, 403, 405, 429):
                        return True
                    return False
                except httpx.RequestError:
                    if method == "HEAD":
                        continue
                    return False
                except Exception:
                    return False
            return False
        finally:
            if should_close:
                client.close()

    def verify_company_website(
        self,
        *,
        name: str,
        city: str | None,
        state: str | None,
        website: str | None,
        task_id: str,
        social_url: str | None = None,
        address: str | None = None,
        category: str | None = None,
        _web_state: dict[str, int] | None = None,
    ) -> dict[str, Any]:
        """Verify whether the company has an active own website vs social-only/broken/none/unavailable."""
        from .business.normalization import normalize_address, normalize_company_name, normalize_text

        checked_at = utc_now().isoformat()
        candidate_site: str | None = None

        if website:
            if is_social_or_directory_url(website):
                social_url = social_url or website
            else:
                candidate_site = website

        if candidate_site:
            active = self._probe_website_active(candidate_site)
            if active is True:
                return {
                    "website_status": "has_website",
                    "website": candidate_site,
                    "social_url": social_url,
                    "checked_at": checked_at,
                    "field_status": FieldStatus.VERIFIED.value,
                    "confidence": 0.9,
                    "evidence": [
                        FieldEvidence(
                            source="http_probe",
                            source_url=candidate_site,
                            retrieved_at=checked_at,
                            method="http_probe",
                            observed_value=candidate_site,
                            source_reliability=SOURCE_RELIABILITY["http_probe"],
                        ).model_dump(mode="json")
                    ],
                    "checked_sources": ["http_probe"],
                }
            if active is None:
                return {
                    "website_status": "has_website",
                    "website": candidate_site,
                    "social_url": social_url,
                    "checked_at": checked_at,
                    "field_status": FieldStatus.UNVERIFIED.value,
                    "confidence": 0.65,
                    "evidence": [],
                    "checked_sources": [],
                }
            return {
                "website_status": "broken_website",
                "website": candidate_site,
                "social_url": social_url,
                "checked_at": checked_at,
                "field_status": FieldStatus.UNAVAILABLE.value,
                "confidence": 0.0,
                "evidence": [
                    FieldEvidence(
                        source="http_probe",
                        source_url=candidate_site,
                        retrieved_at=checked_at,
                        method="http_probe",
                        observed_value=candidate_site,
                        match_score=0.0,
                        source_reliability=SOURCE_RELIABILITY["http_probe"],
                        notes="website_probe_unavailable",
                    ).model_dump(mode="json")
                ],
                "checked_sources": ["http_probe"],
            }

        loc = " ".join(p for p in (city, state) if p).strip()
        norm_name = normalize_company_name(name)
        brand_core = norm_name.brand_core
        brand_token_set = set(norm_name.tokens)
        brand_display = " ".join(
            w for w in name.strip().split()
            if normalize_text(w) in brand_token_set
        ) or brand_core
        brand_tokens = {t for t in norm_name.tokens if len(t) >= 3}
        name_tokens = {t for t in _strip_accents(name).casefold().split() if len(t) >= 3}
        match_tokens = brand_tokens or name_tokens
        compact_brand = "".join(norm_name.tokens)

        queries: list[str] = [f'"{name}" {loc} site oficial'.strip() if loc else f'"{name}" site oficial']
        if brand_display and brand_display.casefold() != name.strip().casefold():
            queries.append(f'"{brand_display}" {loc} site oficial'.strip() if loc else f'"{brand_display}" site oficial')
        if brand_display and (category or city):
            cat_hint = str(category or "").replace("_", " ").strip()
            city_hint = (city or "").strip()
            q_cat = f'"{brand_display}" {cat_hint} {city_hint}'.strip()
            if q_cat:
                queries.append(" ".join(q_cat.split()))
        if address and brand_display:
            addr_street = normalize_address(address).street
            if addr_street:
                queries.append(f'"{brand_display}" "{addr_street}"')
        queries = list(dict.fromkeys(queries))

        circuit_open = bool(_web_state is not None and _web_state.get("consecutive_empty", 0) >= 4)
        any_search_ok = False
        had_circuit_skip = circuit_open
        last_unavail_reason = "circuit_breaker" if circuit_open else ""
        best_site: str | None = None
        best_score = 0

        if not circuit_open:
            for q in queries:
                status_out: dict[str, Any] = {}
                results = self._web_search(
                    q, 5, task_id, _web_state=_web_state, _status_out=status_out
                )
                if not status_out.get("unavailable"):
                    any_search_ok = True
                else:
                    reason = str(status_out.get("reason") or "")
                    if reason == "circuit_breaker":
                        had_circuit_skip = True
                        break
                    if reason:
                        last_unavail_reason = reason

                for item in results:
                    raw_url = str(item.get("url") or "").strip()
                    if not raw_url:
                        continue
                    try:
                        safe_url = validate_public_http_url(raw_url)
                    except ValueError:
                        continue
                    host = (urlsplit(safe_url).hostname or "").lower().removeprefix("www.")
                    if any(host == b or host.endswith("." + b) for b in _BLOCKED_WEB_DOMAINS):
                        continue
                    if is_social_or_directory_url(safe_url):
                        if social_url is None and not any(m in safe_url.lower() for m in _DIRECTORY_DOMAINS):
                            social_url = safe_url
                        continue
                    title = str(item.get("title") or "")
                    snippet = str(item.get("snippet") or item.get("text") or "")
                    haystack = _strip_accents(f"{title} {snippet} {host}").casefold()
                    compact_host = re.sub(r"[^a-z0-9]", "", host.split(".")[0])
                    overlap = sum(1 for tok in match_tokens if tok in haystack)
                    if compact_brand and len(compact_brand) >= 5 and compact_brand in compact_host:
                        overlap += 2
                    if overlap > best_score:
                        best_score = overlap
                        best_site = safe_url
                if best_site:
                    break

        if best_site:
            active = self._probe_website_active(best_site)
            is_verified = active is True
            status = "has_website" if (active is True or active is None) else "broken_website"
            field_status = (
                FieldStatus.VERIFIED.value
                if is_verified
                else (FieldStatus.UNVERIFIED.value if active is None else FieldStatus.UNAVAILABLE.value)
            )
            ev_list = [
                FieldEvidence(
                    source="web_search",
                    source_url=best_site,
                    retrieved_at=checked_at,
                    method="identity_match",
                    observed_value=best_site,
                    match_score=min(1.0, max(0.6, best_score / max(1, len(match_tokens) + 1))),
                    source_reliability=SOURCE_RELIABILITY["web_search"],
                ).model_dump(mode="json")
            ]
            if active is True:
                ev_list.append(
                    FieldEvidence(
                        source="official_website",
                        source_url=best_site,
                        retrieved_at=checked_at,
                        method="http_probe",
                        observed_value=best_site,
                        match_score=1.0,
                        source_reliability=SOURCE_RELIABILITY["official_website"],
                    ).model_dump(mode="json")
                )
            return {
                "website_status": status,
                "website": best_site,
                "social_url": social_url,
                "checked_at": checked_at,
                "field_status": field_status,
                "confidence": 0.92 if is_verified else (0.6 if active is None else 0.0),
                "evidence": ev_list,
                "checked_sources": ["web_search", "http_probe"],
            }

        if not any_search_ok and not had_circuit_skip and not social_url:
            return {
                "website_status": "unknown",
                "website": None,
                "social_url": None,
                "checked_at": checked_at,
                "field_status": FieldStatus.UNAVAILABLE.value,
                "confidence": 0.0,
                "evidence": [
                    FieldEvidence(
                        source="web_search",
                        retrieved_at=checked_at,
                        method="provider_error",
                        observed_value=None,
                        match_score=0.0,
                        source_reliability=SOURCE_RELIABILITY["web_search"],
                        notes=last_unavail_reason or "web_search_unavailable",
                    ).model_dump(mode="json")
                ],
                "checked_sources": ["web_search"],
            }

        return {
            "website_status": "social_only" if social_url else "no_website",
            "website": None,
            "social_url": social_url,
            "checked_at": checked_at,
            "field_status": FieldStatus.NOT_FOUND.value,
            "confidence": 0.15,
            "evidence": [
                FieldEvidence(
                    source="web_search",
                    retrieved_at=checked_at,
                    method="web_search",
                    observed_value=None,
                    match_score=0.0,
                    source_reliability=SOURCE_RELIABILITY["web_search"],
                    notes="not_found_in_web_search",
                ).model_dump(mode="json")
            ],
            "checked_sources": ["web_search"],
        }

    def _find_public_rating(
        self,
        name: str,
        city: str | None,
        state: str | None,
        task_id: str,
        *,
        _web_state: dict[str, int] | None = None,
    ) -> tuple[float | None, int | None, str | None]:
        loc = " ".join(p for p in (city, state) if p).strip()
        q = f'"{name}" {loc} avaliações google maps'.strip() if loc else f'"{name}" avaliações google maps'
        results = self._web_search(q, 5, task_id, _web_state=_web_state)
        name_tokens = {t for t in _strip_accents(name).casefold().split() if len(t) >= 3}
        for item in results:
            title = str(item.get("title") or "")
            snippet = str(item.get("snippet") or item.get("text") or "")
            haystack = _strip_accents(f"{title} {snippet}").casefold()
            if name_tokens and not any(tok in haystack for tok in name_tokens):
                continue
            rating, reviews = extract_rating_and_reviews(f"{title} {snippet}")
            if rating is not None:
                return rating, reviews, str(item.get("url") or "") or None
        return None, None, None

    def _save_evidence(
        self,
        *,
        company_id: str,
        campaign_id: str | None,
        source_url: str | None,
        source_type: str,
        title: str,
        content: str,
        evidence_type: str,
        confidence: float,
    ) -> None:
        if not content:
            return
        safe_url = None
        if source_url:
            try:
                safe_url = validate_public_http_url(source_url)
            except ValueError:
                safe_url = None
        self.repository.save(
            Evidence(
                company_id=company_id,
                campaign_id=campaign_id,
                source_url=safe_url,
                source_type=source_type,
                title=title[:200],
                extracted_content=content[:1000],
                relevant_excerpt=content[:500],
                evidence_type=evidence_type,
                confidence=confidence,
                verification_status="observed",
            )
        )

    @staticmethod
    def _build_field_attributes(
        *,
        existing: Company | None,
        candidate: dict[str, Any],
        corp: dict[str, Any],
        corp_source: str | None,
        corp_url: str | None,
        cnpj14: str | None,
        cnpj_hint_url: str | None,
        site_check: dict[str, Any],
        social_profiles: dict[str, str],
        maps_rating: Any,
        maps_reviews: Any,
        rating_url: str | None,
    ) -> dict[str, Any]:
        attrs: dict[str, FieldAttribute] = {}
        if existing is not None and existing.field_attributes:
            for k, v in existing.field_attributes.items():
                if isinstance(v, dict):
                    attrs[k] = FieldAttribute.model_validate({"field": k, **v})
                elif isinstance(v, FieldAttribute):
                    attrs[k] = v

        def _merge(
            field: str,
            val: Any,
            *,
            source: str,
            method: str,
            source_url: str | None = None,
            verified: bool = False,
        ) -> None:
            if val is None or val == "" or val == [] or val == {}:
                return
            ev = FieldEvidence(
                source=source,
                source_url=source_url,
                method=method,
                observed_value=val,
                source_reliability=SOURCE_RELIABILITY.get(source.casefold(), 0.7),
            )
            attrs[field] = merge_field_evidence(
                attrs.get(field), field, val, ev, verified=verified
            )

        cand_source = str(candidate.get("source_name") or "discovery")
        cand_method = "osm_tag" if cand_source in ("openstreetmap", "google_maps_places") else "web_search"
        cand_url = candidate.get("source_url") or candidate.get("maps_url")
        raw_name = str(candidate.get("company_name") or candidate.get("legal_name") or candidate.get("name") or "").strip()

        if raw_name:
            _merge("trade_name" if corp else "legal_name", raw_name, source=cand_source, method=cand_method, source_url=cand_url)
        for field, key in (
            ("address", "address"),
            ("city", "city"),
            ("state", "state"),
            ("phone", "phone"),
            ("email", "email"),
            ("category", "maps_category"),
        ):
            _merge(field, candidate.get(key), source=cand_source, method=cand_method, source_url=cand_url)

        if corp:
            c_src = corp_source or "brasilapi"
            for field, key in (
                ("legal_name", "legal_name"),
                ("trade_name", "trade_name"),
                ("cnpj", "document_number"),
                ("company_size", "company_size"),
                ("legal_nature", "legal_nature"),
                ("tax_regime", "tax_regime"),
                ("share_capital", "share_capital"),
                ("cnae_main", "cnae_main"),
                ("registration_status", "registration_status"),
                ("founded_at", "founded_at"),
                ("partners", "partners"),
                ("address", "address"),
                ("city", "city"),
                ("state", "state"),
                ("phone", "phone"),
                ("email", "email"),
            ):
                _merge(field, corp.get(key), source=c_src, method="cnpj_registry", source_url=corp_url, verified=True)
        elif cnpj14:
            _merge("cnpj", format_cnpj(cnpj14), source="web_search", method="web_search", source_url=cnpj_hint_url, verified=False)

        site_status = site_check.get("field_status")
        site_val = site_check.get("website")
        site_evs = [FieldEvidence.model_validate(e) for e in (site_check.get("evidence") or [])]
        if site_val and site_status in (FieldStatus.VERIFIED.value, FieldStatus.UNVERIFIED.value):
            for ev in site_evs or [FieldEvidence(source=cand_source, method="identity_match", observed_value=site_val)]:
                attrs["website"] = merge_field_evidence(
                    attrs.get("website"),
                    "website",
                    site_val,
                    ev,
                    verified=(site_status == FieldStatus.VERIFIED.value),
                )
        elif site_status == FieldStatus.UNAVAILABLE.value:
            src_name = (site_check.get("checked_sources") or ["web_search"])[0]
            attrs["website"] = record_unavailable(
                attrs.get("website"),
                "website",
                source=src_name,
                notes=site_evs[0].notes if site_evs else "unavailable",
            )
        elif site_status == FieldStatus.NOT_FOUND.value:
            attrs["website"] = record_not_found(
                attrs.get("website"),
                "website",
                source="web_search",
                method="web_search",
            )

        if social_profiles:
            _merge("social_profiles", social_profiles, source=cand_source, method=cand_method, source_url=cand_url)
            if social_profiles.get("whatsapp"):
                _merge("whatsapp", social_profiles["whatsapp"], source=cand_source, method=cand_method, source_url=social_profiles["whatsapp"])

        if maps_rating is not None:
            r_src = "web_search" if rating_url else cand_source
            _merge("rating", float(maps_rating), source=r_src, method="web_search" if rating_url else cand_method, source_url=rating_url or cand_url)
        if maps_reviews is not None:
            r_src = "web_search" if rating_url else cand_source
            _merge("reviews_count", int(maps_reviews), source=r_src, method="web_search" if rating_url else cand_method, source_url=rating_url or cand_url)

        return BusinessDossierAttributes(attributes=attrs).ensure_standard_fields().to_dict()

    def enrich_company_candidate(
        self,
        candidate: dict[str, Any],
        *,
        campaign_id: str | None = None,
        task_id: str = "spector_enrich",
        min_rating: float | None = None,
        min_reviews: int | None = None,
        batch_mode: bool = False,
        _web_state: dict[str, int] | None = None,
    ) -> dict[str, Any]:
        """Enrich a Maps/web candidate or existing Company with CNPJ, Receita, size, rating & website check."""
        raw_name = str(candidate.get("company_name") or candidate.get("legal_name") or candidate.get("name") or "").strip()
        if not raw_name:
            raise ValueError("Company name required for enrichment")

        city = (candidate.get("city") or "").strip() or None
        state = normalize_uf(candidate.get("state")) or None
        website = candidate.get("website") or None
        if website:
            try:
                website = validate_public_http_url(str(website))
            except ValueError:
                website = None

        raw_cand_social = candidate.get("social_profiles")
        cand_social: dict[str, str] = {}
        if isinstance(raw_cand_social, dict):
            for sk, sv in raw_cand_social.items():
                if isinstance(sv, str) and sv.strip():
                    try:
                        cand_social[str(sk)] = validate_public_http_url(sv.strip())
                    except ValueError:
                        continue

        enrichment_sources: list[str] = []
        if candidate.get("source_name"):
            enrichment_sources.append(str(candidate["source_name"]))

        cnpj14 = normalize_cnpj(candidate.get("document_number"))
        if cnpj14 and not is_valid_cnpj(cnpj14):
            cnpj14 = None
        cnpj_hint_url: str | None = None
        if cnpj14 is None:
            cnpj14, cnpj_hint_url = self._find_cnpj_for_candidate(
                raw_name, city, state, website, task_id, _web_state=_web_state
            )

        corp: dict[str, Any] = {}
        corp_source: str | None = None
        corp_url: str | None = None
        if cnpj14:
            fetched, corp_source, corp_url = self._fetch_cnpj_record(cnpj14)
            if fetched:
                corp = fetched
                if corp_source and corp_source not in enrichment_sources:
                    enrichment_sources.append(corp_source)

        search_name = corp.get("trade_name") or corp.get("legal_name") or raw_name
        eff_city = corp.get("city") or city
        eff_state = corp.get("state") or state
        if not batch_mode or corp:
            signals = self._search_public_size_and_revenue(
                search_name, eff_city, eff_state, task_id, _web_state=_web_state
            )
        else:
            signals = {"employee_count_info": None, "employee_url": None, "revenue_info": None, "revenue_url": None}

        emp_info = signals["employee_count_info"] or candidate.get("employee_count_info") or "Não informado publicamente"
        emp_source: Literal["observado", "nao_informado"] = (
            "observado" if signals["employee_count_info"] else "nao_informado"
        )
        rev_info = signals["revenue_info"] or corp.get("revenue_info") or candidate.get("revenue_info") or "Não informado publicamente"
        rev_source: Literal["observado", "estimativa_porte", "nao_informado"] = (
            "observado"
            if signals["revenue_info"]
            else corp.get("revenue_source") or "nao_informado"
        )
        if signals["employee_count_info"] or signals["revenue_info"]:
            if "web_signals" not in enrichment_sources:
                enrichment_sources.append("web_signals")

        company_id = (candidate.get("company_id") or "").strip() or None
        existing: Company | None = self.repository.get(Company, company_id) if company_id else None
        doc_key = _document_key(corp.get("document_number") or (format_cnpj(cnpj14) if cnpj14 else None))
        own_site_for_lookup = None if is_social_or_directory_url(website) else website
        domain = _domain(own_site_for_lookup)

        if existing is None and (doc_key or domain):
            try:
                existing = self.repository.find_company(
                    document_number=corp.get("document_number") or (format_cnpj(cnpj14) if cnpj14 else None),
                    website=own_site_for_lookup,
                )
            except ValueError:
                existing = None

        maps_rating = candidate.get("maps_rating")
        maps_reviews = candidate.get("maps_reviews_count")
        if maps_rating is None and existing is not None:
            maps_rating = existing.maps_rating
            if maps_reviews is None:
                maps_reviews = existing.maps_reviews_count
        rating_url: str | None = None
        if maps_rating is None:
            found_rating, found_reviews, rating_url = self._find_public_rating(
                search_name, eff_city, eff_state, task_id, _web_state=_web_state
            )
            if found_rating is not None:
                maps_rating = found_rating
                maps_reviews = found_reviews

        known_social_url = next(iter(cand_social.values()), None)
        if known_social_url is None and existing is not None and existing.social_profiles:
            known_social_url = next(iter(existing.social_profiles.values()), None)

        site_check = self.verify_company_website(
            name=search_name,
            city=eff_city,
            state=eff_state,
            website=website or (existing.website if existing else None),
            task_id=task_id,
            social_url=known_social_url,
            address=corp.get("address") or candidate.get("address") or (existing.address if existing else None),
            category=candidate.get("maps_category") or (existing.maps_category if existing else None),
            _web_state=_web_state,
        )
        verified_website = site_check["website"]
        website_status = site_check["website_status"]
        website_checked_at = site_check["checked_at"]
        if "website_check" not in enrichment_sources:
            enrichment_sources.append("website_check")

        good_threshold = 4.0
        if self.config is not None:
            try:
                good_threshold = float(self.config.get().spector.default_min_rating)
            except Exception:
                good_threshold = 4.0

        offer_eligible, offer_reason = evaluate_offer_eligibility(
            website_status,
            float(maps_rating) if maps_rating is not None else None,
            int(maps_reviews) if maps_reviews is not None else None,
            min_rating=min_rating,
            min_reviews=min_reviews,
            good_rating_threshold=good_threshold,
        )

        status: Literal["pending", "maps_only", "partial", "enriched"]
        if corp:
            status = "enriched"
        elif cnpj14 or signals["employee_count_info"] or signals["revenue_info"] or maps_rating is not None:
            status = "partial"
        elif candidate.get("maps_url") or candidate.get("address") or candidate.get("phone") or candidate.get("email") or cand_social:
            status = "maps_only"
        else:
            status = "pending"

        legal_name = corp.get("legal_name") or (existing.legal_name if existing else raw_name)
        maps_url = candidate.get("maps_url") or (existing.maps_url if existing else None) or _build_maps_url(
            raw_name, corp.get("address") or candidate.get("address"), eff_city, eff_state
        )

        social_profiles = {**(existing.social_profiles if existing else {}), **cand_social}
        if site_check.get("social_url"):
            s_url = str(site_check["social_url"])
            s_key = "instagram" if "instagram.com" in s_url.lower() else ("facebook" if "facebook.com" in s_url.lower() else "social")
            social_profiles[s_key] = s_url

        field_attributes = self._build_field_attributes(
            existing=existing,
            candidate=candidate,
            corp=corp,
            corp_source=corp_source,
            corp_url=corp_url,
            cnpj14=cnpj14,
            cnpj_hint_url=cnpj_hint_url,
            site_check=site_check,
            social_profiles=social_profiles,
            maps_rating=maps_rating,
            maps_reviews=maps_reviews,
            rating_url=rating_url,
        )

        merged = Company(
            id=existing.id if existing else make_id("spc"),
            created_at=existing.created_at if existing else utc_now(),
            legal_name=legal_name,
            trade_name=corp.get("trade_name") or (existing.trade_name if existing else None) or (raw_name if raw_name != legal_name else None),
            document_number=corp.get("document_number") or (format_cnpj(cnpj14) if cnpj14 else (existing.document_number if existing else None)),
            website=verified_website,
            industry=corp.get("cnae_description") or (existing.industry if existing else None),
            address=corp.get("address") or candidate.get("address") or (existing.address if existing else None),
            city=eff_city or (existing.city if existing else None),
            state=eff_state or (existing.state if existing else None),
            country="BR",
            phone=corp.get("phone") or candidate.get("phone") or (existing.phone if existing else None),
            email=corp.get("email") or candidate.get("email") or (existing.email if existing else None),
            social_profiles=social_profiles,
            source_status="verified" if corp else ("observed" if status != "pending" else "unknown"),
            company_type=corp.get("company_type") or (existing.company_type if existing else None),
            legal_nature=corp.get("legal_nature") or (existing.legal_nature if existing else None),
            company_size=corp.get("company_size") or (existing.company_size if existing else None),
            tax_regime=corp.get("tax_regime") or (existing.tax_regime if existing else None),
            share_capital=corp.get("share_capital") if corp.get("share_capital") is not None else (existing.share_capital if existing else None),
            revenue_info=rev_info,
            revenue_source=rev_source,
            employee_count_info=emp_info,
            employee_count_source=emp_source,
            owner_full_name=corp.get("owner_full_name") or (existing.owner_full_name if existing else None),
            partners=corp.get("partners") or (existing.partners if existing else []),
            cnae_main=corp.get("cnae_main") or (existing.cnae_main if existing else None),
            cnae_description=corp.get("cnae_description") or (existing.cnae_description if existing else None),
            registration_status=corp.get("registration_status") or (existing.registration_status if existing else None),
            founded_at=corp.get("founded_at") or (existing.founded_at if existing else None),
            maps_url=maps_url,
            maps_category=candidate.get("maps_category") or (existing.maps_category if existing else None),
            enrichment_status=status,
            enrichment_sources=list(dict.fromkeys([*(existing.enrichment_sources if existing else []), *enrichment_sources])),
            maps_rating=float(maps_rating) if maps_rating is not None else None,
            maps_reviews_count=int(maps_reviews) if maps_reviews is not None else None,
            website_status=website_status,
            website_checked_at=website_checked_at,
            offer_eligible=offer_eligible,
            offer_reason=offer_reason,
            field_attributes=field_attributes,
        )
        saved = self.repository.save(merged)

        if campaign_id:
            self.repository.link_company(campaign_id, saved.id)

        hit_id = candidate.get("hit_id") or candidate.get("id")
        if hit_id:
            with self.repository.db.transaction() as conn:
                conn.execute(
                    "UPDATE spector_discovery_hit SET company_id=? WHERE id=? AND company_id IS NULL",
                    (saved.id, str(hit_id)),
                )

        if corp and corp_url:
            self._save_evidence(
                company_id=saved.id,
                campaign_id=campaign_id,
                source_url=corp_url,
                source_type=corp_source or "cnpj_api",
                title=f"Cadastro CNPJ {saved.document_number} — {saved.legal_name}",
                content=f"Razão Social: {saved.legal_name} | Tipo: {saved.company_type} | Porte: {saved.company_size} | Situação: {saved.registration_status}",
                evidence_type="cnpj_registry",
                confidence=0.9,
            )
        elif cnpj14 and cnpj_hint_url:
            self._save_evidence(
                company_id=saved.id,
                campaign_id=campaign_id,
                source_url=cnpj_hint_url,
                source_type="web_search",
                title=f"CNPJ observado para {saved.legal_name}",
                content=f"CNPJ {format_cnpj(cnpj14)} identificado em fonte pública",
                evidence_type="cnpj_hint",
                confidence=0.6,
            )
        if signals["employee_count_info"] and signals["employee_url"]:
            self._save_evidence(
                company_id=saved.id,
                campaign_id=campaign_id,
                source_url=signals["employee_url"],
                source_type="web_signals",
                title=f"Funcionários observados — {saved.legal_name}",
                content=signals["employee_count_info"],
                evidence_type="employee_count",
                confidence=0.55,
            )
        if signals["revenue_info"] and signals["revenue_url"]:
            self._save_evidence(
                company_id=saved.id,
                campaign_id=campaign_id,
                source_url=signals["revenue_url"],
                source_type="web_signals",
                title=f"Faturamento observado — {saved.legal_name}",
                content=signals["revenue_info"],
                evidence_type="revenue_signal",
                confidence=0.55,
            )
        self._save_evidence(
            company_id=saved.id,
            campaign_id=campaign_id,
            source_url=saved.website or site_check.get("social_url") or saved.maps_url,
            source_type="website_check",
            title=f"Verificação de site — {saved.legal_name}",
            content=f"Status: {saved.website_status} | Elegível oferta: {'Sim' if saved.offer_eligible else 'Não'} ({saved.offer_reason})",
            evidence_type="website_verification",
            confidence=0.8 if saved.website_status in ("has_website", "broken_website") else 0.65,
        )
        if saved.maps_rating is not None and (rating_url or saved.maps_url):
            self._save_evidence(
                company_id=saved.id,
                campaign_id=campaign_id,
                source_url=rating_url or saved.maps_url,
                source_type="maps_reviews",
                title=f"Avaliação pública — {saved.legal_name}",
                content=f"Nota: {saved.maps_rating:.1f}★ | Avaliações: {saved.maps_reviews_count if saved.maps_reviews_count is not None else 'n/d'}",
                evidence_type="maps_rating",
                confidence=0.7,
            )

        out = saved.model_dump(mode="json")
        out["company_id"] = saved.id
        out["company_name"] = saved.trade_name or saved.legal_name
        out["recipient"] = saved.phone or saved.email or ""
        return out

    def enrich_batch(
        self,
        candidates: list[dict[str, Any]],
        *,
        campaign_id: str | None = None,
        task_id: str = "spector_batch",
        company_types: list[str] | None = None,
        company_sizes: list[str] | None = None,
        min_rating: float | None = None,
        min_reviews: int | None = None,
        website_filter: str = "all",
        only_offer_eligible: bool = False,
        max_items: int = 10,
        batch_mode: bool = True,
    ) -> list[dict[str, Any]]:
        enriched: list[dict[str, Any]] = []
        type_filter = {t.strip().upper() for t in (company_types or []) if t and t.strip()}
        size_filter = {s.strip().upper() for s in (company_sizes or []) if s and s.strip()}
        web_state = {"consecutive_empty": 0}
        scan_cap = max(max_items * 2, max_items)

        for item in candidates[:scan_cap]:
            if len(enriched) >= max_items:
                break
            try:
                record = self.enrich_company_candidate(
                    item,
                    campaign_id=campaign_id,
                    task_id=task_id,
                    min_rating=min_rating,
                    min_reviews=min_reviews,
                    batch_mode=batch_mode,
                    _web_state=web_state,
                )
            except (ValueError, sqlite3.IntegrityError):
                continue
            if type_filter and (record.get("company_type") or "").upper() not in type_filter:
                continue
            if size_filter and (record.get("company_size") or "").upper() not in size_filter:
                continue
            w_status = record.get("website_status") or "unknown"
            if website_filter == "without_website" and w_status not in ("no_website", "social_only", "broken_website"):
                continue
            if website_filter == "social_only" and w_status != "social_only":
                continue
            if website_filter == "with_website" and w_status != "has_website":
                continue
            if min_rating is not None and record.get("maps_rating") is not None and float(record["maps_rating"]) < min_rating:
                continue
            if min_reviews is not None and (record.get("maps_reviews_count") or 0) < min_reviews:
                continue
            if only_offer_eligible and not record.get("offer_eligible"):
                continue
            enriched.append(record)

        enriched.sort(
            key=lambda r: (
                1 if r.get("offer_eligible") else 0,
                float(r["maps_rating"]) if r.get("maps_rating") is not None else -1.0,
                int(r.get("maps_reviews_count") or 0),
            ),
            reverse=True,
        )
        return enriched

    def detect_approximate_location(self) -> dict[str, Any]:
        """Suggest approximate operator city/state/region without auto-persisting."""
        if self.http_client is None and _is_offline_strict(self.config):
            return {"detected": False, "city": "", "state": "", "region": "", "country": "BR", "source": "offline"}

        endpoints = (
            ("ipwho", validate_public_http_url("https://ipwho.is/")),
            ("ipapi", validate_public_http_url("https://ipapi.co/json/")),
        )
        client, should_close = self._client()
        try:
            for source, url in endpoints:
                try:
                    resp = client.get(url, timeout=4.0)
                    if resp.status_code != 200:
                        continue
                    data = resp.json()
                    if not isinstance(data, dict):
                        continue
                    if source == "ipwho" and data.get("success") is False:
                        continue
                    city = str(data.get("city") or "").strip()
                    uf = normalize_uf(str(data.get("region_code") or data.get("region") or ""))
                    region_name = str(data.get("region") or "").strip()
                    country = str(data.get("country_code") or "BR").strip() or "BR"
                    if city or uf:
                        return {
                            "detected": True,
                            "city": city,
                            "state": uf,
                            "region": region_name,
                            "country": country,
                            "source": source,
                        }
                except Exception:
                    continue
        finally:
            if should_close:
                client.close()
        return {"detected": False, "city": "", "state": "", "region": "", "country": "BR", "source": "unavailable"}


__all__ = [
    "BRAZILIAN_STATES",
    "CorporateEnrichmentService",
    "GeoSearchScope",
    "GoogleMapsWebConnector",
    "MapsBusinessConnector",
    "classify_company_size",
    "classify_company_type",
    "estimate_revenue_by_size",
    "evaluate_offer_eligibility",
    "extract_cnpjs_from_text",
    "extract_employee_signal",
    "extract_owner_full_name",
    "extract_rating_and_reviews",
    "extract_revenue_signal",
    "format_cnpj",
    "is_non_business_listing",
    "is_social_or_directory_url",
    "is_valid_cnpj",
    "normalize_cnpj",
    "normalize_uf",
]
