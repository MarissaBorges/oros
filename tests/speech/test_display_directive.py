from backend.display import DisplayDirectiveFilter, sanitize_presentation


def test_filter_strips_directive_across_chunks_and_emits_presentation():
    f = DisplayDirectiveFilter()
    out, shows = "", []
    parts = ["Claro, Senhor. <te", 'la>{"layout":"story","slides":[{"title":"A","body":"um dois tres"}]}</tel', "a> Pronto.", " fim"]
    for d in parts:
        t, s = f.feed(d)
        out += t
        shows += s
    out += f.flush()
    assert out == "Claro, Senhor.  Pronto. fim"
    assert len(shows) == 1 and shows[0]["slides"][0]["title"] == "A"
    assert shows[0]["slides"][0]["duration_s"] >= 5


def test_sanitize_rejects_unsafe_and_limits():
    p = sanitize_presentation({"slides": [{"title": "x", "image_url": "javascript:alert(1)", "url": "https://ok.dev"}] * 20, "layout": "weird"})
    assert p["layout"] == "story" and len(p["slides"]) == 12
    assert p["slides"][0]["image_url"] == "" and p["slides"][0]["url"] == "https://ok.dev"
    assert sanitize_presentation({"slides": []}) is None
    assert sanitize_presentation({"action": "close"}) == {"action": "close"}
