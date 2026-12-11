"""Controlled, opt-in F07 check against public PSF pages; run as a script."""

from __future__ import annotations

import json
import tempfile
from datetime import timedelta
from pathlib import Path

import requests
from bs4 import BeautifulSoup

from backend.contracts.common import utc_now
from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.spector.models import Campaign, Company
from backend.spector.repository import SpectorRepository
from backend.spector.research import ResearchEngine, ResearchSource, StructuredResearchConnector


URLS = (
    "https://www.python.org/psf-landing/",
    "https://en.wikipedia.org/wiki/Python_Software_Foundation",
    "https://www.python.org/robots.txt",
)
NAME = "Python Software Foundation"
FETCHED_TEXT: dict[str, str] = {}


def fetch(url: str, max_chars: int) -> dict:
    response = requests.get(url, timeout=15, allow_redirects=False,
                            headers={"User-Agent": "OROS-F07-validation/1.0"})
    response.raise_for_status()
    text = BeautifulSoup(response.text, "html.parser").get_text(" ", strip=True)[:max_chars]
    FETCHED_TEXT[url] = text
    marker = text.find(NAME)
    if marker < 0:
        return {"title": url, "content": "", "claims": []}
    excerpt = text[marker:marker + len(NAME)]
    return {"title": NAME, "content": text, "claims": [{
        "claim_type": "company_name", "value": NAME, "excerpt": excerpt,
        "kind": "fact", "single_valued": True,
    }]}


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="oros-f07-live-") as tmp:
        db = SQLiteDatabase(Path(tmp) / "validation.sqlite3")
        MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
        repo = SpectorRepository(db)
        campaign = repo.save(Campaign(name="Validação pública F07", status="active", target_market="software"))
        company = repo.save(Company(legal_name=NAME, website=URLS[0]))
        repo.link_company(campaign.id, company.id)
        engine = ResearchEngine(repo, connectors=[StructuredResearchConnector("public_psf", fetch)])
        run_id = engine.start(campaign.id, company.id,
                              sources=[ResearchSource(connector_name="public_psf", url=url) for url in URLS],
                              max_requests=len(URLS), ttl_days=1,
                              expected_fields=["company_name", "products_services"])
        for _ in URLS:
            engine.execute_next(run_id)
        summary = engine.summary(run_id)
        future = engine.summary(run_id, as_of=utc_now() + timedelta(days=2))
        context = engine.agent_context(run_id)
        jobs = engine.get_run(run_id)["jobs"]
        result = {
            "run_status": summary["status"],
            "jobs": [{"url": job["source_url"], "status": job["status"],
                      "attempts": job["attempts"], "error": job["error"]} for job in jobs],
            "facts": [{"source_url": fact["source_url"], "status": fact["effective_status"],
                       "observed_at": fact["observed_at"], "expires_at": fact["expires_at"]}
                      for fact in summary["facts"]],
            "missing": summary["missing"],
            "not_found_sources": summary["not_found_sources"],
            "future_statuses": [fact["effective_status"] for fact in future["facts"]],
            "isolated_records": len(context["records"]),
            "untrusted_rule": bool(context["rule"]),
        }
        assert all(job["status"] in {"completed", "no_result"} for job in jobs), result
        assert len(summary["facts"]) == 2 and all(f["effective_status"] == "verified" for f in summary["facts"]), result
        assert "products_services" in summary["missing"] and "company_name" not in summary["missing"], result
        assert all(status == "outdated" for status in result["future_statuses"]), result
        assert result["untrusted_rule"] and result["isolated_records"] == 2, result

        # A controlled alias probe exercises conflict classification using only
        # literal text fetched above; it does not claim a real-world contradiction.
        def alias_fetch(url: str, _max_chars: int) -> dict:
            text = FETCHED_TEXT[url]
            value = "PSF" if "wikipedia.org" in url else NAME
            assert value in text
            return {"title": NAME, "content": text, "claims": [{
                "claim_type": "company_name", "value": value, "excerpt": value,
                "kind": "fact", "single_valued": True,
            }]}

        alias_engine = ResearchEngine(repo, connectors=[StructuredResearchConnector("public_alias", alias_fetch)])
        alias_id = alias_engine.start(campaign.id, company.id, sources=[
            ResearchSource(connector_name="public_alias", url=url) for url in URLS[:2]
        ], max_requests=2, expected_fields=["company_name"])
        alias_engine.execute_next(alias_id)
        alias_engine.execute_next(alias_id)
        result["controlled_alias_conflicts"] = len(alias_engine.summary(alias_id)["conflicts"])
        assert result["controlled_alias_conflicts"] == 2, result

        failure_url = "https://www.python.org/psf-landing/404-validation-nonexistent"
        failure_engine = ResearchEngine(repo, connectors=[StructuredResearchConnector("public_failure", fetch)])
        failure_id = failure_engine.start(campaign.id, company.id, sources=[
            ResearchSource(connector_name="public_failure", url=failure_url)
        ], max_requests=1, expected_fields=["company_name"])
        failure_engine.execute_next(failure_id)
        failure_job = failure_engine.get_run(failure_id)["jobs"][0]
        result["http_failure"] = {"status": failure_job["status"], "error": failure_job["error"]}
        assert failure_job["status"] == "failed" and failure_job["error"] == "HTTPError", result
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
