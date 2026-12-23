"""Multi-source parallel discovery orchestrator with intent parsing and deduplication."""

from __future__ import annotations

import re
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Callable, Literal, Protocol

from pydantic import Field

from backend.contracts.common import BaseContract

from .entity_resolution import (
    AmbiguousMatch,
    BranchRelation,
    EntityCandidate,
    EntityResolver,
    ResolvedEntity,
)
from .normalization import BRAZILIAN_STATES, normalize_category, normalize_text, normalize_uf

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
                    p_obj = self.providers[pname]
                    reported_status = str(getattr(p_obj, "last_status", "ok") or "ok")
                    reported_err = getattr(p_obj, "last_error", None)
                    provider_status[pname] = reported_status
                    if reported_err:
                        provider_errors[pname] = str(reported_err)[:200]
                    if reported_status == "unavailable" and on_event:
                        on_event(
                            "provider.unavailable",
                            {"provider": pname, "error": provider_errors.get(pname, "unavailable")},
                        )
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
