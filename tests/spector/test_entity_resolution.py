"""Tests for SPECTOR-BI-03 normalization and Entity Resolution Engine."""

from __future__ import annotations

from pathlib import Path

from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.spector.business.entity_resolution import (
    EntityCandidate,
    EntityResolver,
    MatchDecision,
)
from backend.spector.business.normalization import (
    normalize_address,
    normalize_category,
    normalize_company_name,
    normalize_phone,
)


def test_leticia_rufino_two_names_same_address_consolidate() -> None:
    osm = EntityCandidate(
        id="c_osm",
        source="openstreetmap",
        source_entity_id="node/123",
        name="Letícia Rufino Interior Design",
        address="Rua Rosemar Paranhos, 24",
        city="Catalão",
        state="GO",
        category="interior_design",
    )
    gmaps = EntityCandidate(
        id="c_gmaps",
        source="google_maps_web",
        source_entity_id="place/456",
        name="Letícia Rufino Arquitetura Design",
        address="R. Rosemar Paranhos, nº 24",
        city="Catalao",
        state="GO",
        category="architect",
        website="https://leticiarufino.com.br",
        phone="(64) 3441-2776",
    )

    resolver = EntityResolver()
    comp = resolver.compare(osm, gmaps)
    assert comp.decision == MatchDecision.STRONG_MATCH
    assert comp.score >= 0.85

    report = resolver.resolve_batch([osm, gmaps])
    assert len(report.entities) == 1
    assert len(report.ambiguous_pairs) == 0
    assert len(report.branch_links) == 0

    entity = report.entities[0]
    assert entity.aliases == [
        "Letícia Rufino Interior Design",
        "Letícia Rufino Arquitetura Design",
    ]
    assert entity.sources == ["openstreetmap", "google_maps_web"]
    assert entity.field_attributes["website"].value == "https://leticiarufino.com.br"


def test_homonyms_are_never_merged() -> None:
    resolver = EntityResolver()

    # Same name in different cities
    a = EntityCandidate(
        id="h1",
        source="openstreetmap",
        name="Clínica Saúde Total",
        address="Rua Brasil, 100",
        city="Catalão",
        state="GO",
    )
    b = EntityCandidate(
        id="h2",
        source="openstreetmap",
        name="Clínica Saúde Total",
        address="Rua Brasil, 100",
        city="Goiânia",
        state="GO",
    )
    assert resolver.compare(a, b).decision == MatchDecision.DISTINCT

    # Same name in same city at clearly different addresses without shared contact
    c = EntityCandidate(
        id="h3",
        source="openstreetmap",
        name="Clínica Saúde Total",
        address="Avenida Raulina Fonseca Paschoal, 900",
        city="Catalão",
        state="GO",
    )
    assert resolver.compare(a, c).decision == MatchDecision.DISTINCT

    # Same name in same city with different phones and no address match
    d = EntityCandidate(
        id="h4",
        source="web_search",
        name="Clínica Saúde Total",
        city="Catalão",
        state="GO",
        phone="(64) 3441-1000",
    )
    e = EntityCandidate(
        id="h5",
        source="openstreetmap",
        name="Clínica Saúde Total",
        city="Catalão",
        state="GO",
        phone="(64) 3442-9999",
    )
    assert resolver.compare(d, e).decision == MatchDecision.DISTINCT


def test_headquarters_and_branch_remain_separate_entities() -> None:
    resolver = EntityResolver()

    hq = EntityCandidate(
        id="hq",
        source="brasilapi",
        name="Rede Exemplo Arquitetura Ltda",
        cnpj="11.222.333/0001-81",
        address="Rua A, 10",
        city="Catalão",
        state="GO",
    )
    branch = EntityCandidate(
        id="filial",
        source="brasilapi",
        name="Rede Exemplo Arquitetura Ltda",
        cnpj="11.222.333/0002-62",
        address="Avenida B, 200",
        city="Goiânia",
        state="GO",
    )
    report = resolver.resolve_batch([hq, branch])
    assert len(report.entities) == 2
    assert len(report.branch_links) == 1
    assert report.branch_links[0].root_cnpj == "11222333"

    # Same corporate website in different cities also stays separate as branch
    web_hq = EntityCandidate(
        id="whq",
        source="openstreetmap",
        name="Studio Beta",
        website="https://studiobeta.com.br",
        address="Rua 1, 50",
        city="Catalão",
        state="GO",
    )
    web_branch = EntityCandidate(
        id="wbr",
        source="openstreetmap",
        name="Studio Beta Filial",
        website="https://www.studiobeta.com.br",
        address="Rua 2, 500",
        city="Uberlândia",
        state="MG",
    )
    assert resolver.compare(web_hq, web_branch).decision == MatchDecision.RELATED_BRANCH


def test_ambiguous_matches_routed_to_review_and_persisted(tmp_path: Path) -> None:
    db = SQLiteDatabase(tmp_path / "resolution.sqlite3")
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()

    a = EntityCandidate(
        id="amb_1",
        source="openstreetmap",
        name="Studio Alfa Arquitetura",
        city="Catalão",
        state="GO",
    )
    b = EntityCandidate(
        id="amb_2",
        source="web_search",
        name="Studio Alfa Arquitetura e Design",
        city="Catalão",
        state="GO",
    )

    resolver = EntityResolver()
    report = resolver.resolve_batch([a, b])
    assert len(report.entities) == 2
    assert len(report.ambiguous_pairs) == 1
    assert report.ambiguous_pairs[0].score <= 0.60

    resolver.persist_resolution(db, report)
    with db.connect() as conn:
        aliases_cnt = conn.execute("SELECT COUNT(*) FROM spector_entity_alias").fetchone()[0]
        reviews = conn.execute("SELECT decision, status FROM spector_entity_review").fetchall()
    assert aliases_cnt == 2
    assert len(reviews) == 1
    assert reviews[0]["decision"] == "AMBIGUOUS"
    assert reviews[0]["status"] == "pending"

    # Optional LLM ambiguity hook only activates for AMBIGUOUS, never overrides DISTINCT
    called = {"count": 0}

    def hook(ca, cb, res):
        called["count"] += 1
        return MatchDecision.STRONG_MATCH.value

    resolver_with_hook = EntityResolver(ambiguity_resolver=hook)
    assert resolver_with_hook.compare(a, b).decision == MatchDecision.STRONG_MATCH
    assert called["count"] == 1

    diff_city = b.model_copy(update={"city": "Brasília", "state": "DF"})
    assert resolver_with_hook.compare(a, diff_city).decision == MatchDecision.DISTINCT
    assert called["count"] == 1


def test_normalization_helpers_address_name_category_and_phone() -> None:
    n1 = normalize_company_name("Letícia Rufino Interior Design Ltda")
    n2 = normalize_company_name("Letícia Rufino Arquitetura Design")
    assert n1.brand_core == "leticia rufino"
    assert n2.brand_core == "leticia rufino"

    addr = normalize_address("R. Rosemar Paranhos, nº 24, Centro, 75701-000")
    assert addr.street == "rua rosemar paranhos"
    assert addr.number == "24"
    assert addr.cep == "75701000"

    assert normalize_category("interior_design") == "architecture_design"
    assert normalize_category("architect") == "architecture_design"

    landline = normalize_phone("(64) 3441-2776")
    assert landline is not None
    assert landline.is_mobile is False
    assert landline.e164 == "+556434412776"

    mobile = normalize_phone("+55 (64) 99988-7766")
    assert mobile is not None
    assert mobile.is_mobile is True
    assert mobile.e164 == "+5564999887766"
