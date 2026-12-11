"""Contract tests for provider states and the terminal SSE event."""

import json

import pytest

from backend.research_runtime.providers.base import (
    ProviderSearchResult, ProviderStatus, RetryPolicy, SearchProvider, SearchResultSemantics as State,
)
from backend.research_runtime.providers.multi import MultiProvider
from backend.research_runtime.runtime import OROSResearchRuntime


class FixedProvider(SearchProvider):
    def __init__(self, name, state, results=None):
        super().__init__(name, retry_policy=RetryPolicy(max_retries=0))
        self.state = state
        self.results = results or []

    def health_check(self):
        return ProviderStatus.CLOSED

    def search(self, query, limit=5):
        return ProviderSearchResult(self.name, query, self.state, self.results[:limit])


DOC = {"title": "Paper", "url": "https://example.org/paper", "source": "openalex"}


@pytest.mark.parametrize("providers,expected,count", [
    ([FixedProvider("a", State.SUCCESS, [DOC])], State.SUCCESS, 1),
    ([FixedProvider("a", State.EMPTY)], State.EMPTY, 0),
    ([FixedProvider("a", State.SUCCESS, [DOC]), FixedProvider("b", State.ERROR)], State.PARTIAL, 1),
    ([FixedProvider("a", State.EMPTY), FixedProvider("b", State.ERROR)], State.PARTIAL, 0),
    ([FixedProvider("a", State.ERROR), FixedProvider("b", State.UNAVAILABLE)], State.UNAVAILABLE, 0),
])
def test_provider_states(providers, expected, count):
    result = MultiProvider(providers, timeout=2).search("paper")
    assert result.semantics == expected
    assert len(result.results) == count


def test_aggregator_internal_error_is_explicit():
    result = MultiProvider([object()]).search("paper")
    assert result.semantics == State.ERROR
    assert result.error_type == "internal"


@pytest.fixture
def client_runtime(monkeypatch):
    import backend.views as views
    from django.test import Client

    runtime = OROSResearchRuntime(max_parallel_queries=1, enable_adaptive=False)
    monkeypatch.setattr(views, "_research_runtime", runtime)
    return Client(), runtime


def stream_events(client):
    response = client.post(
        "/api/research/stream",
        data=json.dumps({"query": "paper", "save_to_vault": False}),
        content_type="application/json",
    )
    assert response.status_code == 200
    return [json.loads(chunk.decode().split("data: ", 1)[1]) for chunk in response.streaming_content]


def test_all_unavailable_reaches_sse(client_runtime):
    client, runtime = client_runtime
    runtime.multi_provider.providers = []
    events = stream_events(client)
    assert events[-1]["event"] == "completed"
    assert events[-1]["semantics"] == "unavailable"
    assert events[-1]["results"] == []


def test_internal_error_reaches_sse(client_runtime, monkeypatch):
    client, runtime = client_runtime

    def fail(*args, **kwargs):
        raise RuntimeError("synthetic internal failure")

    monkeypatch.setattr(runtime.multi_provider, "search_with_retry", fail)
    events = stream_events(client)
    assert events[-1]["event"] == "error"
    assert events[-1]["semantics"] == "error"


def test_interrupted_stream_reaches_terminal_error(client_runtime, monkeypatch):
    client, runtime = client_runtime
    monkeypatch.setattr(runtime, "_execute_stream", lambda session: iter(()))
    events = stream_events(client)
    assert events[-1]["event"] == "error"
    assert events[-1]["semantics"] == "error"
