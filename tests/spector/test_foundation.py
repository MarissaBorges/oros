import os

import django
from django.test import Client

from backend.config.config_manager import ConfigManager

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")
django.setup()


def test_spector_disabled_by_default():
    assert ConfigManager().load().spector.enabled is False
    response = Client().get("/api/spector/status")
    assert response.status_code == 200
    assert response.json() == {"module": "spector", "enabled": False}


def test_spector_enabled_via_config(monkeypatch):
    monkeypatch.setenv("OROS_CFG__SPECTOR__ENABLED", "true")
    assert ConfigManager().load().spector.enabled is True
    assert Client().get("/api/spector/status").json()["enabled"] is True
