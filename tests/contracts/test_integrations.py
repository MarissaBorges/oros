from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from backend.contracts.integrations import IntegrationState, IntegrationStatus, NewsItem


def test_status_states_and_serialization():
    for state in IntegrationState:
        status = IntegrationStatus(provider="fixture", state=state)
        assert status.model_dump(mode="json")["state"] == state.value
    status = IntegrationStatus(provider="gmail", state="unauthorized", authorization_required=True)
    assert status.authorization_required is True


def test_news_item_allows_unknown_optional_data_and_stale_status_is_explicit():
    now = datetime.now(timezone.utc)
    item = NewsItem(id="rss:1", title="Headline", source="BBC", url="https://example.org", published_at=now)
    assert item.summary is None and item.image_url is None
    stale = IntegrationStatus(provider="rss", state="stale", source="bbc_news", collected_at=now, valid_until=now, cached=True)
    assert stale.state == IntegrationState.STALE and stale.cached


def test_invalid_provider_and_relevance_are_rejected():
    with pytest.raises(ValidationError):
        IntegrationStatus(provider="", state="error")
    with pytest.raises(ValidationError):
        NewsItem(id="1", title="x", source="s", url="u", relevance=1.1)


def test_provider_error_is_sanitized_code_only():
    status = IntegrationStatus(provider="gmail", state="error", error_code="http_503")
    assert "token" not in status.model_dump_json().lower()
