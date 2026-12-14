"""Cloud voice uses the routed LiteLLM adapter and a server-side key."""

from types import SimpleNamespace
import json
import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")
import django
django.setup()
from django.test import RequestFactory

from backend.app.bootstrap import create_application
from backend.contracts.models import ModelMessage, ModelRequest
from backend.intelligence.gateway import litellm_client
from backend.intelligence.credentials.api import voice_llm_selection
from backend.intelligence.credentials import api as credentials_api


def test_registered_key_reaches_litellm_without_entering_request(tmp_path, monkeypatch):
    monkeypatch.setenv("OROS_MASTER_KEY", "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA")
    app = create_application(db_path=tmp_path / "routing.sqlite3", legacy_json_path=None, auto_start=False)
    app.migration_runner.apply_pending()
    manager = app.context.credentials
    manager.add_catalog_provider("groq")
    manager.add_credential(provider_id="groq", key="private-test-key")
    calls = []

    def completion(**kwargs):
        calls.append(kwargs)
        return iter([
            SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="Olá"))]),
            SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="!"))]),
        ])

    monkeypatch.setattr(litellm_client.litellm, "completion", completion)
    request = ModelRequest(
        messages=[ModelMessage(role="user", content="Oi")],
        model_name="llama-3.1-8b-instant", max_tokens=8,
        metadata={"preferred_runtime": "openai", "api_provider": "groq"},
    )
    decision = app.inference_runtime.router.route(request)
    assert decision.provider_name == "groq"
    assert app.inference_runtime.providers["openai"] is app.inference_runtime.execution_adapter.resolve("litellm", "default")
    chunks = list(app.inference_runtime.stream_infer(request))
    assert "".join(chunk.delta for chunk in chunks) == "Olá!"
    assert calls[0]["model"] == "groq/llama-3.1-8b-instant"
    assert calls[0]["api_key"] == "private-test-key"
    assert "private-test-key" not in str(request.model_dump())


def test_voice_provider_selection_keeps_local_stt_and_tts(tmp_path, monkeypatch):
    from backend import voice_manager as voice_manager_module
    from backend.voice_manager import VoiceConfigurationManager

    selected_voice = VoiceConfigurationManager(tmp_path / "active_voice.json", legacy_path=None)
    monkeypatch.setattr(voice_manager_module, "get_voice_configuration_manager", lambda: selected_voice)
    monkeypatch.setenv("OROS_MASTER_KEY", "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA")
    app = create_application(db_path=tmp_path / "selection.sqlite3", legacy_json_path=None, auto_start=False)
    app.migration_runner.apply_pending()
    app.context.credentials.add_catalog_provider("groq")
    app.context.credentials.add_credential(provider_id="groq", key="private-test-key")
    from backend.infrastructure.persistence.repositories.configs import SQLiteConfigRepository
    app.context.config_manager.attach_repository(SQLiteConfigRepository(app.db))
    monkeypatch.setattr(credentials_api, "_DB_PATH", tmp_path / "selection.sqlite3")
    monkeypatch.setattr("backend.app.bootstrap.get_application", lambda: app)
    request = RequestFactory().post(
        "/api/intelligence/voice-llm",
        data=json.dumps({"api_provider": "groq", "api_model": "llama-3.1-8b-instant"}),
        content_type="application/json",
    )
    response = voice_llm_selection(request)
    assert response.status_code == 200, response.content
    assert json.loads(response.content)["tts_voice"].startswith("piper:")
    voice = app.context.config_manager.get().voice
    assert voice.profile == "hybrid"
    assert voice.llm.api_provider == "groq"
    assert voice.asr.provider == "local"
    assert voice.tts.provider == "local"


def test_second_instance_uses_its_own_key_and_litellm_prefix(tmp_path, monkeypatch):
    monkeypatch.delenv("OROS_MASTER_KEY", raising=False)
    app = create_application(db_path=tmp_path / "instances.sqlite3", legacy_json_path=None, auto_start=False)
    app.migration_runner.apply_pending()
    manager = app.context.credentials
    manager.add_catalog_provider("openai")
    second = manager.add_catalog_provider("openai")
    manager.add_credential(provider_id="openai", key="first-secret")
    manager.add_credential(provider_id=second.provider_id, key="second-secret")
    request = ModelRequest(messages=[ModelMessage(role="user", content="Oi")], model_name="gpt-4o-mini",
                           metadata={"preferred_runtime": "openai", "api_provider": second.provider_id})
    adapter = app.inference_runtime.providers["openai"]
    kwargs = adapter._completion_kwargs(request)
    assert kwargs["model"] == "openai/gpt-4o-mini"
    assert kwargs["api_key"] == "second-secret"
