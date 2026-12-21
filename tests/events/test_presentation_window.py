import json
from unittest.mock import Mock
from urllib.parse import unquote

from backend.events import presentation_window as window_module


def test_auto_selects_focused_screen_not_largest_and_keeps_other_windows(monkeypatch):
    monkeypatch.delenv("PYTEST_CURRENT_TEST")
    monkeypatch.setattr(window_module, "hyprland_env", lambda: {"XDG_RUNTIME_DIR": "/tmp"})
    monkeypatch.setattr(window_module.shutil, "which", lambda _: "/usr/bin/google-chrome-stable")
    monkeypatch.setattr(window_module, "load_user_preferences", lambda: {"eventDisplayMonitor": "auto", "eventFullscreen": True, "eventSuspendSecondary": False})
    monitors = [
        {"name": "eDP-1", "physicalWidth": 340, "physicalHeight": 190, "x": 0, "y": 0, "focused": True},
        {"name": "HDMI-A-1", "physicalWidth": 600, "physicalHeight": 340, "x": 1600, "y": 0, "focused": False},
    ]
    monkeypatch.setattr(window_module.PresentationWindow, "_hyprctl", lambda *_: json.dumps(monitors))
    positioned = Mock(return_value=True)
    monkeypatch.setattr(window_module.PresentationWindow, "_position", positioned)
    process = Mock(pid=123456)
    process.poll.return_value = None
    guard = Mock(pid=123457)
    guard.poll.return_value = None
    popen = Mock(side_effect=[process, guard])
    monkeypatch.setattr(window_module.subprocess, "Popen", popen)
    monkeypatch.setattr(window_module.threading, "Thread", lambda **_: Mock())
    monkeypatch.setattr(window_module.os, "killpg", lambda *_: None)

    manager = window_module.PresentationWindow()
    assert manager.open("exe_test") is True
    positioned.assert_called_once_with({"XDG_RUNTIME_DIR": "/tmp"}, process, "eDP-1", True)
    args = popen.call_args_list[0].args[0]
    assert "--start-fullscreen" in args
    assert "--window-position=0,0" in args
    assert any(arg.startswith("--user-data-dir=/tmp/oros-presentation-") for arg in args)
    assert manager.selected_monitor == "eDP-1"
    assert manager.monitor_selection_source == "focused"
    manager.close()


def test_monitor_priority_is_config_then_primary_then_focused_then_fallback():
    monitors = [
        {"name": "eDP-1", "focused": True},
        {"name": "DP-1", "primary": True},
    ]
    assert window_module.PresentationWindow._select_monitor(monitors, "DP-1", {}) == (monitors[1], "config")
    assert window_module.PresentationWindow._select_monitor(monitors, "auto", {}) == (monitors[1], "environment-primary")
    assert window_module.PresentationWindow._select_monitor([monitors[0]], "auto", {}) == (monitors[0], "focused")
    assert window_module.PresentationWindow._select_monitor([{"name": "DP-2"}], "auto", {}) == ({"name": "DP-2"}, "fallback")
    assert window_module.PresentationWindow._select_monitor(monitors, "auto", {"OROS_PRIMARY_MONITOR": "eDP-1"}) == (monitors[0], "environment-primary")


def test_cancel_before_window_launch_prevents_chrome_start(monkeypatch):
    monkeypatch.delenv("PYTEST_CURRENT_TEST")
    manager = window_module.PresentationWindow()
    manager.close_for("exe_cancelled")
    assert manager.open("exe_cancelled") is False


def test_secondary_blackout_is_visual_and_uses_a_separate_chrome_profile(monkeypatch):
    monkeypatch.delenv("PYTEST_CURRENT_TEST")
    monkeypatch.setattr(window_module, "hyprland_env", lambda: {"XDG_RUNTIME_DIR": "/tmp"})
    monkeypatch.setattr(window_module.shutil, "which", lambda _: "/usr/bin/google-chrome-stable")
    monkeypatch.setattr(window_module, "load_user_preferences", lambda: {"eventDisplayMonitor": "DP-1", "eventFullscreen": True, "eventSuspendSecondary": True})
    monitors = [
        {"name": "DP-1", "x": 0, "y": 0, "focused": True},
        {"name": "HDMI-A-1", "x": 1920, "y": 0, "dpmsStatus": True},
    ]
    commands = []
    def hyprctl(_env, *args):
        commands.append(args)
        return json.dumps(monitors)
    monkeypatch.setattr(window_module.PresentationWindow, "_hyprctl", hyprctl)
    positioned = Mock(return_value=True)
    monkeypatch.setattr(window_module.PresentationWindow, "_position", positioned)
    browser = Mock(pid=32001)
    browser.poll.return_value = None
    blackout = Mock(pid=32002)
    blackout.poll.return_value = None
    guards = [Mock(pid=32003), Mock(pid=32004)]
    for guard in guards:
        guard.poll.return_value = None
    popen = Mock(side_effect=[blackout, guards[0], browser, guards[1]])
    monkeypatch.setattr(window_module.subprocess, "Popen", popen)
    monkeypatch.setattr(window_module.threading, "Thread", lambda **_: Mock())
    killpg = Mock()
    monkeypatch.setattr(window_module.os, "killpg", killpg)

    manager = window_module.PresentationWindow()
    assert manager.open("exe_blackout") is True
    positioned.assert_has_calls([
        (({"XDG_RUNTIME_DIR": "/tmp"}, blackout, "HDMI-A-1", True),),
        (({"XDG_RUNTIME_DIR": "/tmp"}, browser, "DP-1", True),),
    ])
    blackout_args = popen.call_args_list[0].args[0]
    browser_args = popen.call_args_list[2].args[0]
    assert browser_args != blackout_args
    assert "--start-fullscreen" in blackout_args
    assert "--window-position=1920,0" in blackout_args
    assert "background:#000" in unquote(next(arg for arg in blackout_args if arg.startswith("--app=data:")))
    blackout_profile = next(arg for arg in blackout_args if arg.startswith("--user-data-dir="))
    browser_profile = next(arg for arg in browser_args if arg.startswith("--user-data-dir="))
    assert blackout_profile.startswith("--user-data-dir=/tmp/oros-blackout-")
    assert browser_profile.startswith("--user-data-dir=/tmp/oros-presentation-")
    assert blackout_profile != browser_profile
    assert len([call for call in popen.call_args_list if "--app=" in call.args[0][1]]) == 2
    assert not hasattr(window_module.PresentationWindow, "_dpms")
    assert all("dpms" not in " ".join(map(str, args)).lower() for args in commands)
    manager.close()
    assert killpg.call_count == 2
