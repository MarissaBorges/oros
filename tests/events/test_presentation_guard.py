from backend.events import presentation_guard


def test_guard_cleans_up_window_groups_after_backend_exit(monkeypatch):
    monkeypatch.setattr(presentation_guard.sys, "argv", ["presentation_guard", "10", "20", "20", "30"])
    monkeypatch.setattr(presentation_guard, "alive", lambda pid: pid != 10)
    stopped = []
    monkeypatch.setattr(presentation_guard, "stop_group", stopped.append)
    presentation_guard.main()
    assert stopped == [20, 30]


def test_guard_cleans_up_blackout_when_main_chrome_exits(monkeypatch):
    monkeypatch.setattr(presentation_guard.sys, "argv", ["presentation_guard", "10", "20", "20", "30"])
    monkeypatch.setattr(presentation_guard, "alive", lambda pid: pid == 10)
    stopped = []
    monkeypatch.setattr(presentation_guard, "stop_group", stopped.append)
    presentation_guard.main()
    assert stopped == [20, 30]
