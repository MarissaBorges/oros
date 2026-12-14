"""Tests for SPECTOR-BI-04 multi-source parallel discovery orchestrator."""

from __future__ import annotations

import threading
import time

from backend.spector.business.discovery import (
    CallableDiscoveryProvider,
    MultiSourceDiscoveryOrchestrator,
    parse_search_intent,
)
from backend.spector.business.entity_resolution import EntityCandidate


def test_parse_search_intent_examples_and_synonym_expansion() -> None:
    i1 = parse_search_intent("Encontre arquitetos em Catalão")
    assert i1.category_family == "architecture_design"
    assert i1.city == "Catalão"
    assert i1.state == "GO"
    assert "arquitetura de interiores" in i1.expanded_terms
    assert "escritórios de arquitetura" in i1.expanded_terms

    i2 = parse_search_intent("Encontre clínicas odontológicas sem presença digital identificada")
    assert i2.category_family == "dentistry"
    assert i2.objective == "no_website"
    assert i2.filters["only_offer_eligible"] is True

    i3 = parse_search_intent("Encontre restaurantes com sites que precisam de modernização")
    assert i3.category_family == "food_service"
    assert i3.objective == "modernize_website"

    i4 = parse_search_intent("Encontre empresas de engenharia abertas recentemente")
    assert i4.category_family == "engineering"
    assert i4.objective == "recently_opened"


def test_parallel_discovery_fault_isolation_dedup_streaming_and_pagination() -> None:
    events: list[tuple[str, dict]] = []

    def osm_fn(intent, limit, page):
        return [
            EntityCandidate(
                id="osm_1",
                source="openstreetmap",
                name="Letícia Rufino Interior Design",
                address="Rua Rosemar Paranhos, 24",
                city="Catalão",
                state="GO",
                category="interior_design",
            ),
            EntityCandidate(
                id="osm_2",
                source="openstreetmap",
                name="Studio Norte Arquitetura",
                address="Av. Raulina, 500",
                city="Catalão",
                state="GO",
                category="architect",
            ),
        ]

    def searx_fn(intent, limit, page):
        return [
            EntityCandidate(
                id="sx_1",
                source="searxng",
                name="Letícia Rufino Arquitetura Design",
                address="R. Rosemar Paranhos, nº 24",
                city="Catalão",
                state="GO",
                category="architect",
                website="https://leticiarufino.com.br",
            ),
            EntityCandidate(
                id="sx_2",
                source="searxng",
                name="Casa Viva Arquitetos",
                address="Rua Goiás, 100",
                city="Catalão",
                state="GO",
                category="architect",
            ),
        ]

    def failing_fn(intent, limit, page):
        raise ConnectionError("Provider offline")

    orch = MultiSourceDiscoveryOrchestrator(
        [
            CallableDiscoveryProvider("openstreetmap", osm_fn),
            CallableDiscoveryProvider("searxng", searx_fn),
            CallableDiscoveryProvider("broken_dir", failing_fn),
        ],
        max_workers=3,
    )

    result = orch.search(
        "Encontre arquitetos em Catalão",
        page=1,
        page_size=2,
        on_event=lambda etype, payload: events.append((etype, payload)),
    )

    assert result.provider_status["openstreetmap"] == "ok"
    assert result.provider_status["searxng"] == "ok"
    assert result.provider_status["broken_dir"] == "unavailable"
    assert "ConnectionError" in result.provider_errors["broken_dir"]
    assert result.total_discovered == 4
    # Deduplicated: 4 candidates -> 3 unique entities, paged to 2
    assert len(result.entities) == 2

    event_types = [e[0] for e in events]
    assert "discovery.started" in event_types
    assert "provider.unavailable" in event_types
    assert "business.discovered" in event_types
    assert "business.merged" in event_types

    # Page 2 returns the 3rd entity
    page2 = orch.search("Encontre arquitetos em Catalão", page=2, page_size=2)
    assert len(page2.entities) == 1


def test_discovery_cancellation_stops_execution() -> None:
    cancel = threading.Event()
    cancel.set()

    def slow_fn(intent, limit, page):
        time.sleep(0.1)
        return [{"name": "Nunca deve rodar", "city": "Catalão"}]

    orch = MultiSourceDiscoveryOrchestrator([CallableDiscoveryProvider("openstreetmap", slow_fn)])
    res = orch.search("arquitetos em Catalão", cancel_event=cancel)
    assert res.cancelled is True
    assert res.entities == []
