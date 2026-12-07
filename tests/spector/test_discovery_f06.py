"""F06 bounded discovery, provenance, deduplication and restart checks."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

from backend.app.bootstrap import create_application
from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.spector.discovery import DiscoveryEngine, StructuredSourceConnector
from backend.spector.models import Campaign, Company, Contact, Evidence, ProblemHypothesis
from backend.spector.repository import SpectorRepository


@pytest.fixture
def setup(tmp_path):
    db = SQLiteDatabase(tmp_path / "discovery.sqlite3")
    assert MigrationRunner(db, ALL_MIGRATIONS).apply_pending() == [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17]
    repo = SpectorRepository(db)
    campaign = repo.save(Campaign(name="Clínicas SP", status="active", target_business_types=["clínicas"],
                                  target_market="saúde", target_region="São Paulo"))
    return repo, campaign


def test_discovery_records_provenance_and_only_strong_company_identity(setup):
    repo, campaign = setup
    items = [
        {"name": "Clínica Alfa", "source_url": "https://directory.example.org/a", "website": "https://alfa.example.org",
         "city": "São Paulo", "country": "BR", "public_contact_name": "Ana", "quality": .8},
        {"name": "Clínica Alfa", "source_url": "https://directory.example.org/a", "website": "https://alfa.example.org"},
        {"name": "Clínica Beta", "source_url": "https://directory.example.org/b", "quality": .4},
        {"name": "Interna", "source_url": "http://127.0.0.1/private", "quality": .3},
        {"name": "Excluída", "source_url": "https://directory.example.org/x", "website": "https://excluded.example.org"},
    ]
    engine = DiscoveryEngine(repo, connectors=[StructuredSourceConnector("directory", lambda q, limit: items)])
    run_id = engine.start(campaign.id, sources=["directory"], max_candidates=10,
                          excluded_domains=["excluded.example.org"])
    result = engine.execute_next(run_id)
    assert result["status"] == "completed" and result["candidate_count"] == 2
    assert result["skipped_count"] == 1
    hits = engine.hits(run_id)
    assert [hit["decision"] for hit in hits] == ["created", "candidate"]
    assert hits[0]["source_url"] == "https://directory.example.org/a"
    assert hits[0]["public_contact_name"] == "Ana"
    assert hits[1]["company_id"] is None
    companies = repo.campaign_companies(campaign.id)
    assert len(companies) == 1 and companies[0].legal_name == "Clínica Alfa"
    assert len(repo.history(Company, companies[0].id)) == 1
    assert repo.list(Contact) == [] and repo.list(Evidence) == [] and repo.list(ProblemHypothesis) == []
    restarted = DiscoveryEngine(SpectorRepository(SQLiteDatabase(repo.db.db_path)))
    assert restarted.get_run(run_id)["status"] == "completed"
    assert len(restarted.hits(run_id)) == 2


def test_two_sources_link_same_company_without_merging_name_only(setup):
    repo, campaign = setup
    first = StructuredSourceConnector("directory", lambda q, limit: [{"name": "Alfa", "source_url": "https://dir.example.org/a",
                                                               "website": "https://alfa.example.org"}])
    second = StructuredSourceConnector("public_api", lambda q, limit: [{"name": "Alfa Ltda", "source_url": "https://api.example.org/a",
                                                                "website": "https://www.alfa.example.org/about"}])
    engine = DiscoveryEngine(repo, connectors=[first, second])
    run_id = engine.start(campaign.id, sources=["directory", "public_api"], max_queries=2)
    assert engine.execute_next(run_id)["status"] == "running"
    assert engine.execute_next(run_id)["status"] == "completed"
    hits = engine.hits(run_id)
    assert [hit["decision"] for hit in hits] == ["created", "linked"]
    assert hits[0]["company_id"] == hits[1]["company_id"]
    assert len(repo.campaign_companies(campaign.id)) == 1
    assert len(repo.list(Company)) == 1


def test_failure_resume_query_limits_pause_cancel_and_no_results(setup):
    repo, campaign = setup
    calls = 0

    def flaky(query, limit):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("source down")
        return []

    engine = DiscoveryEngine(repo, connectors=[StructuredSourceConnector("directory", flaky)])
    run_id = engine.start(campaign.id, sources=["directory"], max_queries=2)
    assert engine.execute_next(run_id)["status"] == "partial"
    assert engine.get_run(run_id)["queries"][0]["attempts"] == 1
    engine.resume(run_id)
    assert engine.execute_next(run_id)["status"] == "completed"
    assert engine.hits(run_id) == [] and calls == 2
    paused = engine.start(campaign.id, sources=["directory"])
    engine.pause(paused)
    with pytest.raises(ValueError, match="not executable"):
        engine.execute_next(paused)
    engine.resume(paused)
    engine.cancel(paused)
    with pytest.raises(ValueError, match="cannot be resumed"):
        engine.resume(paused)
    with pytest.raises(ValueError, match="limits"):
        engine.start(campaign.id, sources=["directory"], max_queries=21)
    with pytest.raises(ValueError, match="Unknown"):
        engine.start(campaign.id, sources=["missing"])
    exhausted = engine.start(campaign.id, sources=["directory"], max_queries=1)
    calls = 0
    assert engine.execute_next(exhausted)["status"] == "partial"
    with pytest.raises(ValueError, match="budget exhausted"):
        engine.resume(exhausted)


def test_stale_source_reply_cannot_persist_after_pause_and_resume(setup):
    repo, campaign = setup
    started, release = Event(), Event()
    calls = 0

    def search(query, limit):
        nonlocal calls
        calls += 1
        if calls == 1:
            started.set()
            assert release.wait(5)
            return [{"name": "Resposta antiga", "source_url": "https://directory.example.org/old"}]
        return [{"name": "Resposta nova", "source_url": "https://directory.example.org/new"}]

    engine = DiscoveryEngine(repo, connectors=[StructuredSourceConnector("directory", search)])
    run_id = engine.start(campaign.id, sources=["directory"])
    with ThreadPoolExecutor(max_workers=2) as pool:
        older = pool.submit(engine.execute_next, run_id)
        assert started.wait(5)
        engine.pause(run_id)
        engine.resume(run_id)
        assert engine.execute_next(run_id)["status"] == "completed"
        release.set()
        assert older.result(timeout=5)["status"] == "completed"
    assert [hit["company_name"] for hit in engine.hits(run_id)] == ["Resposta nova"]


def test_conflicting_strong_identifiers_remain_review_candidates(setup):
    repo, campaign = setup
    first = repo.save(Company(legal_name="Primeira", document_number="12345678000190"))
    second = repo.save(Company(legal_name="Segunda", website="https://second.example.org"))
    engine = DiscoveryEngine(repo, connectors=[StructuredSourceConnector("directory", lambda q, limit: [
        {"name": "Conflito", "source_url": "https://directory.example.org/conflict",
         "document_number": "12345678000190", "website": "https://second.example.org"}])])
    run_id = engine.start(campaign.id, sources=["directory"])
    assert engine.execute_next(run_id)["status"] == "completed"
    hit = engine.hits(run_id)[0]
    assert hit["decision"] == "conflict" and hit["company_id"] is None
    assert {company.id for company in repo.list(Company)} == {first.id, second.id}
    assert repo.campaign_companies(campaign.id) == []


def test_web_connector_is_governed_and_keeps_weak_hits_unlinked(tmp_path, monkeypatch):
    monkeypatch.setenv("OROS_CFG__SPECTOR__ENABLED", "true")
    monkeypatch.setenv("OROS_CFG__SYSTEM__OFFLINE_MODE", "hybrid")
    app = create_application(db_path=tmp_path / "oros.sqlite3", log_dir=tmp_path / "logs",
                             legacy_json_path=None, auto_start=False,
                             web_search_fn=lambda query, limit: [
                                 {"title": "Clínica Alfa - Início", "url": "https://alfa.example.org/about", "snippet": "Institucional"},
                                 {"title": "Local", "url": "http://127.0.0.1/", "snippet": "unsafe"}])
    app.start()
    try:
        campaign = app.spector_repository.save(Campaign(name="Clínicas", status="active", target_market="saúde"))
        run_id = app.spector_discovery.start(campaign.id, sources=["web_search"])
        result = app.spector_discovery.execute_next(run_id)
        assert result["status"] == "completed"
        hits = app.spector_discovery.hits(run_id)
        assert len(hits) == 1 and hits[0]["decision"] == "candidate" and hits[0]["company_id"] is None
        assert app.spector_repository.list(Company) == []
        assert app.migration_runner.applied_versions()[-1] == 17
    finally:
        app.stop()
