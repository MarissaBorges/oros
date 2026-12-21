from backend.user_prefs import _sanitize_updates


def test_event_visual_preferences_reject_unknown_motion_values():
    assert _sanitize_updates({"eventLoaderVersion": "horizontal", "eventLoaderIndicator": "flux"}) == {
        "eventLoaderVersion": "horizontal", "eventLoaderIndicator": "flux",
    }
    assert _sanitize_updates({"eventLoaderVersion": "<script>", "eventLoaderIndicator": "invalid", "eventDisplayMonitor": 'HDMI\"; os.exit()'}) == {}
