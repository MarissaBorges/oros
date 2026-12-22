"""Fixtures for deterministic Phase C contracts; no live external providers."""

from datetime import datetime, timezone
from types import SimpleNamespace

from backend.contracts.event_execution import EventModule
from backend.contracts.integrations import NewsItem
from backend.contracts.tasks import TaskState
from backend.events.event_runner import EventRunner
from backend.integrations.newsletters import (
    classify_technology,
    curate,
    deduplicate_news_items,
    newsletter_destinations,
    normalize_news_items,
    route_newsletter,
)


def _runner(tasks=(), objectives=()):
    runner = object.__new__(EventRunner)
    runner.context = SimpleNamespace(
        tasks=SimpleNamespace(list_all=lambda limit: list(tasks)[:limit]),
        focus=SimpleNamespace(list_active=lambda: list(objectives), list_all=lambda: list(objectives)),
    )
    return runner


def _task(ident, state, *, description=None, depends_on=None, completed_at=None):
    return SimpleNamespace(
        id=ident, description=description or ident, state=state, origin="user", priority=3,
        deadline=None, dependencies=depends_on or [], depends_on=depends_on, completed_at=completed_at,
    )


def test_welcome_name_and_event_specific_greetings(monkeypatch):
    import backend.user_prefs

    monkeypatch.setattr(backend.user_prefs, "load_user_preferences", lambda: {"operatorName": "Ada"})
    runner = _runner()
    for event_id, expected in (("cheguei", "Bem-vindo de volta"), ("bom_dia", "Bom dia"), ("custom_event", "Olá")):
        result = runner._execute_module(EventModule(id="welcome"), SimpleNamespace(event_id=event_id), "fixture")
        assert result.data["title"] == expected
        assert result.data["operator_name"] == "Ada"
        assert "Ada" in result.narration[0]["text"]
        assert result.data["local_datetime"]
    monkeypatch.setattr(backend.user_prefs, "load_user_preferences", lambda: {"operatorName": ""})
    result = runner._execute_module(EventModule(id="welcome"), SimpleNamespace(event_id="custom_event"), "fixture")
    assert result.data["operator_name"] is None
    assert result.narration[0]["text"] == "Olá."


def test_motivation_context_rules_and_dependency_filter(monkeypatch):
    from backend.events import event_runner as event_runner_module

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            value = cls(2026, 12, 21, 10, tzinfo=timezone.utc)
            return value.astimezone(tz) if tz else value

    monkeypatch.setattr(event_runner_module, "datetime", Clock)
    objectives = [SimpleNamespace(id="obj-1", next_action="Review the open issue")]
    active = _task("task-1", TaskState.CREATED)
    result = _runner([active], objectives)._execute_module(EventModule(id="motivation"), SimpleNamespace(event_id="bom_dia"), "fixture")
    assert result.data["environment"] == "ignition"
    assert result.data["task_id"] == "task-1"
    assert result.data["next_step"] == "task-1"

    blocked = _task("blocked", TaskState.CREATED, depends_on=["unfinished"])
    result = _runner([blocked], [])._execute_module(EventModule(id="motivation"), SimpleNamespace(event_id="cheguei"), "fixture")
    assert result.data["environment"] == "beyond"
    assert result.data["task_id"] is None
    assert result.data["next_step"] is None

    completed = _task("done", TaskState.COMPLETED, completed_at=Clock(2026, 12, 21, 9, tzinfo=timezone.utc))
    result = _runner([completed], [])._execute_module(EventModule(id="motivation"), SimpleNamespace(event_id="custom"), "fixture")
    assert result.data["environment"] == "ascension"

    class Evening(datetime):
        @classmethod
        def now(cls, tz=None):
            value = cls(2026, 12, 21, 23, tzinfo=timezone.utc)
            return value.astimezone(tz) if tz else value

    monkeypatch.setattr(event_runner_module, "datetime", Evening)
    result = _runner([active], objectives)._execute_module(EventModule(id="motivation"), SimpleNamespace(event_id="custom"), "fixture")
    assert result.data["environment"] == "serenity"


def test_motivation_reuses_task_and_focus_snapshots_in_event():
    calls = {"tasks": 0, "focus": 0}
    task = _task("task-1", TaskState.QUEUED)
    objective = SimpleNamespace(id="objective", description="Objective fixture", progress=0, next_action=None, deadline=None)
    runner = object.__new__(EventRunner)
    runner.context = SimpleNamespace(
        tasks=SimpleNamespace(list_all=lambda limit: (calls.__setitem__("tasks", calls["tasks"] + 1) or [task])),
        focus=SimpleNamespace(list_active=lambda: (calls.__setitem__("focus", calls["focus"] + 1) or [objective])),
    )
    shared = {"lock": __import__("threading").Lock(), "values": {}}
    activation = SimpleNamespace(event_id="cheguei")
    runner._execute_module_with_snapshots(EventModule(id="weekly_focus"), activation, "fixture", shared)
    runner._execute_module_with_snapshots(EventModule(id="daily_tasks"), activation, "fixture", shared)
    runner._execute_module_with_snapshots(EventModule(id="motivation"), activation, "fixture", shared)
    assert calls == {"tasks": 1, "focus": 1}


def test_news_normalization_dedup_preserves_cross_source_provenance():
    records = [
        {"id": "rss-1", "title": "A major software release arrives", "feed": "feed-a", "url": "https://example.org/story", "snippet": "Summary from RSS", "published_at": "2026-12-20T12:00:00+00:00", "source_type": "rss"},
        {"id": "mail-1", "title": "A major software release arrives", "source": "Tech Letter", "url": "https://example.org/story?utm_source=mail", "summary": "Summary from newsletter", "message_id": "msg-1", "newsletter_id": "msg-1", "sender": "tech@example.org", "labels": ["INBOX"], "source_type": "newsletter"},
        {"id": "web-1", "title": "A major software release arrives", "source": "example.org", "url": "https://example.org/story", "source_ref": "web:https://example.org/story", "source_type": "web_search"},
    ]
    normalized = normalize_news_items(records)
    deduped = deduplicate_news_items(normalized)
    assert len(deduped) == 1
    provenance = deduped[0].metadata["provenance"]
    assert {entry["type"] for entry in provenance} == {"rss", "newsletter", "web_search"}
    assert any(entry.get("message_id") == "msg-1" and entry.get("sender") == "tech@example.org" for entry in provenance)


def test_rss_missing_image_and_safe_metadata_are_optional(monkeypatch):
    from backend.events.rss_source import RssSource
    import backend.events.rss_source as rss_module

    xml = b"""<rss><channel><item><title>Fixture headline about research</title><link>https://example.org/story</link><pubDate>Sun, 20 Dec 2026 12:00:00 GMT</pubDate><category>Research</category></item></channel></rss>"""
    class Response:
        status_code = 200
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def raise_for_status(self): pass
        def iter_bytes(self): yield xml
    class Client:
        def __init__(self, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def stream(self, *args, **kwargs): return Response()
    monkeypatch.setattr(rss_module.httpx, "Client", Client)
    items = RssSource._fetch("fixture", "https://example.org/feed", datetime(2026, 12, 21, tzinfo=timezone.utc))
    assert items[0]["category"] == "Research"
    assert "image_url" not in items[0]
    item = normalize_news_items(items)[0]
    assert item.original_url == "https://example.org/story"
    assert item.image_url is None

    xml = b"""<rss xmlns:media="http://search.yahoo.com/mrss/"><channel><item><title>Fixture headline with image metadata</title><link>https://example.org/image-story</link><pubDate>Sun, 20 Dec 2026 12:00:00 GMT</pubDate><media:content url="https://example.org/cover.jpg" type="image/jpeg"/></item></channel></rss>"""
    items = RssSource._fetch("fixture", "https://example.org/feed", datetime(2026, 12, 21, tzinfo=timezone.utc))
    assert items[0]["image_url"] == "https://example.org/cover.jpg"


def test_news_partial_rss_result_keeps_available_items(monkeypatch):
    import backend.user_prefs

    monkeypatch.setattr(backend.user_prefs, "load_user_preferences", lambda: {"newsPublicSource": "fixture"})
    runner = _runner()
    runner.rss_source = SimpleNamespace(collect=lambda *args, **kwargs: ([{
        "title": "Partial fixture headline", "url": "https://example.org/partial", "feed": "fixture", "source_type": "rss", "snippet": "Fixture only",
    }], False, ["second RSS source failed"]))
    runner.tool_registry = None
    result = runner._execute_module(EventModule(id="news"), SimpleNamespace(event_id="fixture"), "fixture")
    assert result.status == "completed" and result.availability == "available"
    assert result.data_completeness == "partial"
    assert result.data["items"][0]["trust"] == "untrusted"
    assert "image_url" not in result.data["items"][0]


def test_technology_categories_and_neutral_fallback():
    cases = (
        ("Neural model research update", "AI"), ("New GPU hardware", "Hardware"),
        ("Linux software release", "Software"), ("Robotics actuator launch", "Robotics"),
        ("CVE-2026-1234 security update", "Cybersecurity"), ("New arXiv study", "Research"),
        ("Unclear technology bulletin", "Other"),
    )
    for title, category in cases:
        item = NewsItem(id=title, title=title, source="fixture", url="https://example.org/" + str(len(title)))
        assert classify_technology(item).category == category


def test_newsletter_routing_uses_existing_senders_rules_and_relay_exclusion():
    rules = [{"senders": ["updates@example.org"], "labels": ["technology"], "categories": ["research"], "destinations": ["news", "technology", "email"], "exclude_from_relay": True}]
    assert newsletter_destinations(sender="The News <news@example.org>", legacy_senders={"news@example.org": "news"}) == ["news"]
    assert newsletter_destinations(sender="updates@example.org", labels=["Technology"], category="Research", rules=rules, message_id="m-1", presented_message_ids={"m-1"}) == ["news", "technology"]
    assert newsletter_destinations(sender="unknown@example.org") == ["email"]
    message_fixture = {"id": "m-1", "title": "Fixture technology newsletter headline", "source": "Tech Letter", "url": "https://example.org/story", "message_id": "m-1", "sender": "tech@example.org", "source_type": "newsletter"}
    item = route_newsletter(
        message_fixture,
        {"techDropsSender": "tech@example.org", "theNewsSender": "", "newsletterRules": [], "excludePresentedNewslettersFromRelay": True},
        presented_message_ids={"m-1"},
    )
    assert item.destinations == ["technology"]
    assert item.message_id == "m-1" and item.url == "https://example.org/story"
    assert "destinations" not in message_fixture and message_fixture["id"] == "m-1"


def test_newsletter_preference_rules_are_bounded_and_validated():
    from backend.user_prefs import _sanitize_updates

    value = _sanitize_updates({
        "operatorName": "  Ada Lovelace  ",
        "newsletterRules": [{"senders": ["tech@example.org"], "labels": ["technology"], "categories": ["AI"], "destinations": ["news", "technology"], "exclude_from_relay": True}],
        "excludePresentedNewslettersFromRelay": True,
    })
    assert value["operatorName"] == "Ada Lovelace"
    assert value["newsletterRules"][0]["destinations"] == ["news", "technology"]
    assert value["excludePresentedNewslettersFromRelay"] is True
    assert _sanitize_updates({"newsletterRules": [{"destinations": ["arbitrary"]}]})["newsletterRules"] == []


def test_eventrunner_does_not_access_gmail_without_configured_account(monkeypatch):
    import backend.integrations.google_flows
    from backend.user_prefs import load_user_preferences

    def forbidden(*args, **kwargs):
        raise AssertionError("real Gmail access is deferred to Phase D")

    monkeypatch.setattr(backend.integrations.google_flows, "collect_readonly", forbidden)
    monkeypatch.setattr(backend.integrations.google_flows, "collect_news_readonly", forbidden)
    monkeypatch.setattr("backend.user_prefs.load_user_preferences", lambda: {"operatorName": "", "newsPublicSource": "fixture", "technologyPublicSource": "off"})
    runner = _runner()
    runner.rss_source = SimpleNamespace(collect=lambda *args, **kwargs: ([], True, []))
    runner.tool_registry = None
    email = runner._execute_module(EventModule(id="email"), SimpleNamespace(event_id="fixture"), "fixture")
    news = runner._execute_module(EventModule(id="news"), SimpleNamespace(event_id="fixture"), "fixture")
    assert email.availability == "not_configured"
    assert email.data["state"] == "not_configured" and email.data["messages"] == []
    assert news.availability in {"unavailable", "not_configured"}

