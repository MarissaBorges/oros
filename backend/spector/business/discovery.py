"""Multi-source parallel discovery orchestrator with intent parsing and deduplication."""

from __future__ import annotations

import re
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Callable, Literal, Protocol

from pydantic import Field

from backend.contracts.common import BaseContract
from backend.research_runtime.connectors import SearchConnector
from backend.spector.enrichment import (
    BRAZILIAN_STATES,
    GoogleMapsWebConnector,
    MapsBusinessConnector,
    normalize_uf,
)

from .entity_resolution import (
    AmbiguousMatch,
    BranchRelation,
    EntityCandidate,
    EntityResolver,
    ResolvedEntity,
)
from .normalization import normalize_category, normalize_text

CATEGORY_SYNONYMS: dict[str, list[str]] = {
    "architecture_design": [
        "arquitetos",
        "escritórios de arquitetura",
        "arquitetura de interiores",
        "design de interiores",
        "arquitetura e urbanismo",
    ],
    "dentistry": [
        "clínicas odontológicas",
        "dentistas",
        "odontologia",
        "consultório odontológico",
    ],
    "food_service": [
        "restaurantes",
        "bistrôs",
        "pizzarias",
        "lanchonetes",
        "padarias",
    ],
    "engineering": [
        "empresas de engenharia",
        "escritórios de engenharia",
        "engenharia civil",
        "construtoras",
    ],
    "fitness": [
        "academias",
        "estúdio fitness",
        "pilates",
        "crossfit",
    ],
    "healthcare": [
        "clínicas médicas",
        "consultórios médicos",
        "saúde",
        "laboratórios",
    ],
    "legal": [
        "escritórios de advocacia",
        "advogados",
        "assessoria jurídica",
    ],
    "accounting": [
        "escritórios de contabilidade",
        "contadores",
        "contabilidade",
    ],
    "beauty": [
        "salões de beleza",
        "barbearias",
        "clínicas de estética",
    ],
    "retail": [
        "lojas",
        "comércio local",
        "supermercados",
    ],
}

_KNOWN_CITY_STATES: dict[str, str] = {
    "catalao": "GO",
    "goiandira": "GO",
    "ouvidor": "GO",
    "tres ranchos": "GO",
    "goiania": "GO",
    "anapolis": "GO",
    "uberlandia": "MG",
    "campinas": "SP",
    "sao paulo": "SP",
    "rio de janeiro": "RJ",
    "belo horizonte": "MG",
    "curitiba": "PR",
    "porto alegre": "RS",
    "florianopolis": "SC",
    "brasilia": "DF",
    "salvador": "BA",
    "recife": "PE",
    "fortaleza": "CE",
}
for _uf, _info in BRAZILIAN_STATES.items():
    _KNOWN_CITY_STATES.setdefault(normalize_text(_info["capital"]), _uf)


class ParsedSearchIntent(BaseContract):
    """Structured commercial discovery intent extracted deterministically."""

    raw_query: str
    category_family: str | None = None
    expanded_terms: list[str] = Field(default_factory=list)
    city: str = ""
    state: str = ""
    objective: Literal["general", "no_website", "modernize_website", "recently_opened"] = "general"
    filters: dict[str, Any] = Field(default_factory=dict)


def parse_search_intent(
    query: str,
    *,
    default_city: str = "",
    default_state: str = "",
) -> ParsedSearchIntent:
    """Parse natural PT-BR prospecting requests deterministically without LLM calls."""
    raw = (query or "").strip()
    norm = normalize_text(raw)

    objective: Literal["general", "no_website", "modernize_website", "recently_opened"] = "general"
    filters: dict[str, Any] = {}
    if any(tok in norm for tok in ("sem presenca digital", "sem site", "sem website", "nao tem site", "sem pagina")):
        objective = "no_website"
        filters["website_filter"] = "without_website"
        filters["only_offer_eligible"] = True
    elif any(tok in norm for tok in ("modernizacao", "modernizar", "site antigo", "desatualizado", "melhorar site", "presenca digital")):
        objective = "modernize_website"
        filters["website_filter"] = "with_website"
    elif any(tok in norm for tok in ("abertas recentemente", "aberto recentemente", "recem abertas", "recem inauguradas", "novas empresas")):
        objective = "recently_opened"
        filters["recently_opened"] = True

    city = default_city.strip()
    state = normalize_uf(default_state)

    loc_match = re.search(
        r"\b(?:em|na|no|de)\s+([A-ZÀ-ÿa-z][A-ZÀ-ÿa-z\s]{1,36}?)"
        r"(?:\s*[-,/]\s*([A-Za-z]{2}))?"
        r"(?=\s+(?:que|sem|com|abert\w*|para|em|no|na)\b|[.,;!?]|$)",
        raw,
        flags=re.IGNORECASE,
    )
    if loc_match:
        cand_city = loc_match.group(1).strip(" ,.-")
        cand_uf = normalize_uf(loc_match.group(2) or "")
        # Avoid capturing category modifiers like "de engenharia" or "de interiores" as city
        if cand_city and normalize_category(cand_city) not in CATEGORY_SYNONYMS:
            city = cand_city
            if cand_uf:
                state = cand_uf

    if not state and city:
        state = _KNOWN_CITY_STATES.get(normalize_text(city), "")

    # Strip leading verbs and location/objective clauses to detect category
    cleaned_for_cat = re.sub(
        r"^(?:encontre|busque|procure|listar?|quero|pesquise)\s+",
        "",
        norm,
    )
    cleaned_for_cat = re.sub(r"\b(?:empresas|escritorios)\s+de\s+", "", cleaned_for_cat)
    cat_family = normalize_category(cleaned_for_cat) or normalize_category(norm)

    expanded: list[str] = []
    if cat_family and cat_family in CATEGORY_SYNONYMS:
        expanded = list(CATEGORY_SYNONYMS[cat_family])
    elif raw:
        expanded = [raw]

    return ParsedSearchIntent(
        raw_query=raw,
        category_family=cat_family,
        expanded_terms=expanded,
        city=city,
        state=state,
        objective=objective,
        filters=filters,
    )


class DiscoveryProviderProtocol(Protocol):
    name: str

    def discover(
        self,
        intent: ParsedSearchIntent,
        *,
        limit: int,
        page: int = 1,
        cancel_event: threading.Event | None = None,
    ) -> list[EntityCandidate]: ...


class OSMProviderAdapter:
    """Wrap existing MapsBusinessConnector into EntityCandidate output."""

    name = "openstreetmap"

    def __init__(self, connector: MapsBusinessConnector) -> None:
        self.connector = connector

    def discover(
        self,
        intent: ParsedSearchIntent,
        *,
        limit: int,
        page: int = 1,
        cancel_event: threading.Event | None = None,
    ) -> list[EntityCandidate]:
        if cancel_event and cancel_event.is_set():
            return []
        term = intent.expanded_terms[0] if intent.expanded_terms else intent.raw_query
        geo = {
            "scope": "regional",
            "city": intent.city,
            "state": intent.state,
            "website_filter": intent.filters.get("website_filter", "all"),
            "only_offer_eligible": bool(intent.filters.get("only_offer_eligible", False)),
        }
        fetch_limit = min(100, limit * max(1, page))
        raw_items = self.connector.search(term, fetch_limit, task_id="spector_osm", geo=geo)
        offset = (max(1, page) - 1) * limit
        sliced = raw_items[offset : offset + limit]
        candidates: list[EntityCandidate] = []
        for idx, item in enumerate(sliced):
            candidates.append(
                EntityCandidate(
                    id=f"osm_{page}_{idx}",
                    source=self.name,
                    source_url=item.source_url,
                    name=item.name,
                    website=item.website,
                    phone=item.phone,
                    email=item.email,
                    address=item.address,
                    city=item.city or intent.city or None,
                    state=item.state or intent.state or None,
                    category=item.maps_category or intent.category_family,
                    social_profiles=dict(item.social_profiles),
                    extra={
                        "maps_url": item.maps_url,
                        "maps_rating": item.maps_rating,
                        "maps_reviews_count": item.maps_reviews_count,
                        "quality": item.quality,
                    },
                )
            )
        return candidates


class SearXNGProviderAdapter:
    """Wrap SearchConnector or GoogleMapsWebConnector for online presence discovery."""

    name = "searxng"

    def __init__(
        self,
        *,
        search_connector: SearchConnector | None = None,
        web_connector: GoogleMapsWebConnector | None = None,
    ) -> None:
        self.search_connector = search_connector
        self.web_connector = web_connector

    def discover(
        self,
        intent: ParsedSearchIntent,
        *,
        limit: int,
        page: int = 1,
        cancel_event: threading.Event | None = None,
    ) -> list[EntityCandidate]:
        if cancel_event and cancel_event.is_set():
            return []
        terms = intent.expanded_terms[:2] or [intent.raw_query]
        loc = " ".join(p for p in (intent.city, intent.state) if p).strip()
        candidates: list[EntityCandidate] = []

        if self.web_connector is not None:
            for idx, term in enumerate(terms):
                if cancel_event and cancel_event.is_set():
                    break
                raw_items = self.web_connector.search(
                    term,
                    limit,
                    task_id=f"spector_searx_{page}_{idx}",
                    geo={"scope": "regional", "city": intent.city, "state": intent.state},
                )
                for j, item in enumerate(raw_items):
                    candidates.append(
                        EntityCandidate(
                            id=f"sx_{page}_{idx}_{j}",
                            source=self.name,
                            source_url=item.source_url,
                            name=item.name,
                            cnpj=item.document_number,
                            website=item.website,
                            phone=item.phone,
                            email=item.email,
                            address=item.address,
                            city=item.city or intent.city or None,
                            state=item.state or intent.state or None,
                            category=item.maps_category or intent.category_family,
                            social_profiles=dict(item.social_profiles),
                            extra={"snippet": item.snippet, "maps_url": item.maps_url},
                        )
                    )
            return candidates[:limit]

        if self.search_connector is not None:
            for idx, term in enumerate(terms):
                if cancel_event and cancel_event.is_set():
                    break
                q = f"{term} {loc}".strip()
                results = self.search_connector.search(q, limit=limit)
                for j, res in enumerate(results):
                    candidates.append(
                        EntityCandidate(
                            id=f"sx_{page}_{idx}_{j}",
                            source=self.name,
                            source_url=res.url,
                            name=res.title,
                            website=res.url,
                            city=intent.city or None,
                            state=intent.state or None,
                            category=intent.category_family,
                            extra={"snippet": res.snippet},
                        )
                    )
        return candidates[:limit]


class CallableDiscoveryProvider:
    """Generic provider adapter for cnpj_local, permitted directories, or google_places."""

    def __init__(
        self,
        name: str,
        fn: Callable[[ParsedSearchIntent, int, int], list[EntityCandidate | dict[str, Any]]],
    ) -> None:
        self.name = name
        self._fn = fn

    def discover(
        self,
        intent: ParsedSearchIntent,
        *,
        limit: int,
        page: int = 1,
        cancel_event: threading.Event | None = None,
    ) -> list[EntityCandidate]:
        if cancel_event and cancel_event.is_set():
            return []
        raw = self._fn(intent, limit, page)
        out: list[EntityCandidate] = []
        for item in raw[:limit]:
            if isinstance(item, EntityCandidate):
                out.append(item)
            else:
                out.append(EntityCandidate.model_validate({"source": self.name, **item}))
        return out


class MultiSourceDiscoveryResult(BaseContract):
    intent: ParsedSearchIntent
    entities: list[ResolvedEntity] = Field(default_factory=list)
    ambiguous_pairs: list[AmbiguousMatch] = Field(default_factory=list)
    branch_links: list[BranchRelation] = Field(default_factory=list)
    provider_status: dict[str, str] = Field(default_factory=dict)
    provider_errors: dict[str, str] = Field(default_factory=dict)
    total_discovered: int = 0
    cancelled: bool = False
    page: int = 1
    page_size: int = 20


class MultiSourceDiscoveryOrchestrator:
    """Execute independent discovery providers in parallel with progressive deduplication."""

    def __init__(
        self,
        providers: list[DiscoveryProviderProtocol],
        *,
        resolver: EntityResolver | None = None,
        max_workers: int = 4,
    ) -> None:
        self.providers = {p.name: p for p in providers}
        self.resolver = resolver or EntityResolver()
        self.max_workers = max(1, min(max_workers, 8))

    def search(
        self,
        query: str,
        *,
        default_city: str = "",
        default_state: str = "",
        page: int = 1,
        page_size: int = 20,
        max_candidates: int = 50,
        max_per_provider: int = 25,
        cancel_event: threading.Event | None = None,
        on_event: Callable[[str, dict[str, Any]], None] | None = None,
    ) -> MultiSourceDiscoveryResult:
        intent = parse_search_intent(query, default_city=default_city, default_state=default_state)
        if on_event:
            on_event(
                "discovery.started",
                {"query": query, "intent": intent.model_dump(mode="json"), "providers": list(self.providers)},
            )

        provider_status: dict[str, str] = {}
        provider_errors: dict[str, str] = {}
        all_candidates: list[EntityCandidate] = []

        if cancel_event and cancel_event.is_set():
            return MultiSourceDiscoveryResult(
                intent=intent,
                provider_status={name: "cancelled" for name in self.providers},
                cancelled=True,
                page=page,
                page_size=page_size,
            )

        with ThreadPoolExecutor(max_workers=min(self.max_workers, max(1, len(self.providers)))) as pool:
            futures = {
                pool.submit(
                    provider.discover,
                    intent,
                    limit=max_per_provider,
                    page=page,
                    cancel_event=cancel_event,
                ): name
                for name, provider in self.providers.items()
            }
            for future in as_completed(futures):
                pname = futures[future]
                if cancel_event and cancel_event.is_set():
                    provider_status[pname] = "cancelled"
                    continue
                try:
                    items = future.result()
                    provider_status[pname] = "ok"
                    for item in items:
                        if cancel_event and cancel_event.is_set():
                            break
                        all_candidates.append(item)
                        if on_event:
                            on_event(
                                "business.discovered",
                                {
                                    "provider": pname,
                                    "candidate_id": item.id,
                                    "name": item.name,
                                    "city": item.city,
                                },
                            )
                except Exception as exc:
                    provider_status[pname] = "unavailable"
                    provider_errors[pname] = f"{type(exc).__name__}: {str(exc)[:200]}"
                    if on_event:
                        on_event(
                            "provider.unavailable",
                            {"provider": pname, "error": provider_errors[pname]},
                        )

        cancelled = bool(cancel_event and cancel_event.is_set())
        report = self.resolver.resolve_batch(all_candidates)
        for entity in report.entities:
            if len(entity.members) > 1 and on_event:
                on_event(
                    "business.merged",
                    {
                        "entity_id": entity.entity_id,
                        "canonical_name": entity.canonical_name,
                        "aliases": entity.aliases,
                        "sources": entity.sources,
                    },
                )

        start_idx = max(0, (page - 1) * page_size)
        limited_entities = report.entities[:max_candidates]
        paged_entities = limited_entities[start_idx : start_idx + page_size] if page > 1 else limited_entities[:page_size]

        return MultiSourceDiscoveryResult(
            intent=intent,
            entities=paged_entities,
            ambiguous_pairs=report.ambiguous_pairs,
            branch_links=report.branch_links,
            provider_status=provider_status,
            provider_errors=provider_errors,
            total_discovered=len(all_candidates),
            cancelled=cancelled,
            page=page,
            page_size=page_size,
        )
