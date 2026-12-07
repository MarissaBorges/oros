"""F04 persistence, constraints, history, deduplication and restart checks."""

from concurrent.futures import ThreadPoolExecutor
import sqlite3

import pytest
from pydantic import ValidationError

from backend.app.bootstrap import create_application
from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.spector import models as m
from backend.spector.repository import SpectorRepository


@pytest.fixture
def repo(tmp_path):
    db = SQLiteDatabase(tmp_path / "oros.sqlite3")
    assert MigrationRunner(db, ALL_MIGRATIONS).apply_pending() == [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17]
    return SpectorRepository(db)


def base(repo):
    service = repo.save(m.Service(name="Automação", slug="automacao", problems_solved=["fila longa"]))
    campaign = repo.save(m.Campaign(name="Clínicas", service_ids=[service.id]))
    company = repo.save(m.Company(legal_name="Clínica Alfa", document_number="12.345.678/0001-90",
                                website="https://www.Example.org/path"))
    return service, campaign, company


def test_all_entities_round_trip_relations_and_history(repo):
    service, campaign, company = base(repo)
    assert repo.link_company(campaign.id, company.id) is True
    assert repo.link_company(campaign.id, company.id) is False
    assert repo.campaign_companies(campaign.id) == [company]
    evidence = repo.save(m.Evidence(company_id=company.id, campaign_id=campaign.id,
                                    source_type="website", evidence_type="observation", confidence=.8,
                                    source_url="https://example.org", verification_status="observed"))
    contact = repo.save(m.Contact(company_id=company.id, name="Ana", source_id=evidence.id))
    hypothesis = repo.save(m.ProblemHypothesis(company_id=company.id, campaign_id=campaign.id,
                                               title="Fila de atendimento", confidence=.5,
                                               supporting_evidence=[evidence.id]))
    qualification = repo.save(m.LeadQualification(company_id=company.id, campaign_id=campaign.id,
        fit_score=80, need_score=60, timing_score=40, evidence_score=75, overall_score=64))
    draft = repo.save(m.OutreachDraft(company_id=company.id, contact_id=contact.id,
        campaign_id=campaign.id, service_id=service.id, problem_hypothesis_id=hypothesis.id,
        message="Olá Ana", channel="test"))
    conversation = repo.save(m.Conversation(company_id=company.id, contact_id=contact.id,
        campaign_id=campaign.id, channel="test", external_conversation_id="ext-1"))
    message = repo.save(m.ConversationMessage(conversation_id=conversation.id, direction="inbound",
        content="Tenho interesse", sender_type="contact", external_message_id="msg-1"))
    handoff = repo.save(m.Handoff(conversation_id=conversation.id, reason="interesse"))
    expected = [service, campaign, company, evidence, contact, hypothesis, qualification, draft,
                conversation, message, handoff]
    for record in expected:
        assert repo.get(type(record), record.id) == record
    assert repo.list(m.Evidence, parent_field="company_id", parent_id=company.id) == [evidence]
    assert repo.list(m.ConversationMessage, parent_field="conversation_id", parent_id=conversation.id) == [message]
    assert repo.get(m.Campaign, campaign.id).service_ids == [service.id]
    assert repo.get(m.ProblemHypothesis, hypothesis.id).supporting_evidence == [evidence.id]
    versions = repo.list(m.ServiceVersion, parent_field="service_id", parent_id=service.id)
    assert len(versions) == 1 and versions[0].version == 1
    updated = repo.save(service.model_copy(update={"name": "Automação clínica"}))
    assert updated.name == "Automação clínica"
    assert sorted(v.version for v in repo.list(m.ServiceVersion, parent_field="service_id", parent_id=service.id)) == [1, 2]
    assert [h["action"] for h in repo.history(m.Service, service.id)] == ["created", "updated"]
    assert repo.get(m.Company, company.id).legal_name == "Clínica Alfa"


def test_company_dedup_uses_document_and_domain_not_similar_names(repo):
    _, _, company = base(repo)
    assert repo.find_company(document_number="12345678000190").id == company.id
    assert repo.find_company(website="https://example.org/new").id == company.id
    repo.save(m.Company(legal_name="Clínica Alfa", city="Outra cidade"))
    assert len(repo.list(m.Company)) == 2
    with pytest.raises(sqlite3.IntegrityError):
        repo.save(m.Company(legal_name="Outra", document_number="12345678000190"))
    with pytest.raises(sqlite3.IntegrityError):
        repo.save(m.Company(legal_name="Outra", website="https://WWW.EXAMPLE.ORG"))
    candidate = repo.save(m.Company(legal_name="Clínica Alfa", city="São Paulo", state="SP", country="BR"))
    assert repo.company_candidates(legal_name="clínica alfa", city="são paulo", state="sp", country="br") == [candidate]


def test_constraints_relationships_and_append_only_records(repo):
    service, campaign, company = base(repo)
    other = repo.save(m.Company(legal_name="Outra empresa"))
    evidence = repo.save(m.Evidence(company_id=company.id, campaign_id=campaign.id,
                                    source_type="website", evidence_type="signal", confidence=.7))
    with pytest.raises(ValidationError):
        m.Evidence(company_id=company.id, source_type="web", evidence_type="signal", confidence=1.1)
    with pytest.raises(sqlite3.IntegrityError):
        repo.save(m.Contact(company_id="missing", name="Ana"))
    with pytest.raises(ValueError, match="same company"):
        repo.save(m.Contact(company_id=other.id, name="Ana", source_id=evidence.id))
    with pytest.raises(ValueError, match="match company and campaign"):
        repo.save(m.ProblemHypothesis(company_id=other.id, campaign_id=campaign.id,
            title="Hipótese", confidence=.4, supporting_evidence=[evidence.id]))
    with pytest.raises(ValueError, match="supporting evidence"):
        repo.save(m.ProblemHypothesis(company_id=company.id, campaign_id=campaign.id,
            title="Hipótese", confidence=.4, verification_status="verified"))
    with pytest.raises(ValueError, match="governed"):
        repo.save(m.OutreachDraft(company_id=company.id, campaign_id=campaign.id,
            service_id=service.id, message="Olá", channel="test", approval_status="approved"))
    updated_evidence = repo.save(evidence.model_copy(update={"confidence": .9}))
    assert updated_evidence.confidence == .9
    assert [h["action"] for h in repo.history(m.Evidence, evidence.id)] == ["created", "updated"]
    with repo.db.connect() as conn:
        count = conn.execute("SELECT COUNT(*) FROM spector_outreach_draft").fetchone()[0]
    assert count == 0


def test_database_triggers_reject_cross_company_links_and_history_tampering(repo):
    service, campaign, company = base(repo)
    other = repo.save(m.Company(legal_name="Other"))
    evidence = repo.save(m.Evidence(company_id=company.id, campaign_id=campaign.id,
                                    source_type="website", evidence_type="signal", confidence=.8))
    contact = repo.save(m.Contact(company_id=company.id, name="Ana"))
    with repo.db.transaction() as conn:
        with pytest.raises(sqlite3.IntegrityError, match="contact source company mismatch"):
            conn.execute("INSERT INTO spector_contact (id,company_id,name,source_id,created_at,updated_at) VALUES (?,?,?,?,?,?)",
                         ("bad_contact", other.id, "Outra", evidence.id, "now", "now"))
        with pytest.raises(sqlite3.IntegrityError, match="conversation contact mismatch"):
            conn.execute("INSERT INTO spector_conversation (id,company_id,contact_id,campaign_id,channel,created_at,updated_at) VALUES (?,?,?,?,?,?,?)",
                         ("bad_conv", other.id, contact.id, campaign.id, "test", "now", "now"))
        with pytest.raises(sqlite3.IntegrityError, match="history is immutable"):
            conn.execute("DELETE FROM spector_record_history WHERE entity_type='Service' AND entity_id=?", (service.id,))
    version = repo.list(m.ServiceVersion, parent_field="service_id", parent_id=service.id)[0]
    with repo.db.transaction() as conn:
        with pytest.raises(sqlite3.IntegrityError, match="service version is immutable"):
            conn.execute("UPDATE spector_service_version SET change_description='tampered' WHERE id=?", (version.id,))


def test_concurrent_dedup_and_restart(repo):
    def create_one(idx):
        try:
            return repo.save(m.Company(legal_name=f"Org {idx}", website="https://same.example.org"))
        except sqlite3.IntegrityError:
            return None
    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(create_one, range(8)))
    assert sum(item is not None for item in outcomes) == 1
    restarted = SpectorRepository(SQLiteDatabase(repo.db.db_path))
    found = restarted.find_company(website="https://www.same.example.org/path")
    assert found is not None
    assert len(restarted.history(m.Company, found.id)) == 1
    assert MigrationRunner(restarted.db, ALL_MIGRATIONS).apply_pending() == []


def test_bootstrap_shares_core_database(tmp_path):
    app = create_application(db_path=tmp_path / "oros.sqlite3", log_dir=tmp_path / "logs",
                             legacy_json_path=None, auto_start=False)
    app.start()
    try:
        assert app.spector_repository.db.db_path == app.db.db_path
        assert app.migration_runner.applied_versions()[-1] == 17
    finally:
        app.stop()
