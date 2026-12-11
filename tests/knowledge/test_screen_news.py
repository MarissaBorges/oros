from backend.research_runtime import chat_bridge


def test_wants_screen_news_detection():
    assert chat_bridge.wants_screen_news("Me mostre na tela as principais notícias do mês")
    assert chat_bridge.wants_screen_news("exiba as manchetes de hoje")
    assert not chat_bridge.wants_screen_news("qual a hora?")
    assert not chat_bridge.wants_screen_news("notícias são ruins")


def test_screen_news_turn_builds_presentation_from_real_sources(monkeypatch):
    import os
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")
    from backend import views

    published = []
    monkeypatch.setattr(views, "_research_for_chat", lambda q, cid, on_event=None: {
        "session_id": "s1", "semantics": "success",
        "sources": [{"title": "Manchete A", "url": "https://ex.com/a", "source": "Ex", "snippet": "Texto A"}],
    })
    monkeypatch.setattr("backend.display.publish_presentation", lambda p, session_id="display": published.append(p) or True)
    res = views._screen_news_turn("Me mostre na tela as principais notícias do mês", None)
    assert res["presentation"]["slides"][0]["title"] == "Manchete A"
    assert published and "Exibi 1 notícias" in res["answer"]


def test_screen_news_turn_reports_empty_honestly(monkeypatch):
    import os
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")
    from backend import views

    monkeypatch.setattr(views, "_research_for_chat", lambda q, cid, on_event=None: {"session_id": "s", "semantics": "empty", "sources": []})
    res = views._screen_news_turn("mostre as notícias", None)
    assert res["presentation"] is None and "não encontrei" in res["answer"]
