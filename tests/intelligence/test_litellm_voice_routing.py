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


def test_voice_turn_manager_uses_routing_groups_and_fails_over_cloud_providers(tmp_path, monkeypatch):
    import litellm as litellm_pkg
    from backend.contracts.voice import AsrEvent, AsrEventType, VoiceProfile
    from backend.speech.realtime import VoiceEventDispatcher, VoiceTurnManager

    monkeypatch.setenv("OROS_MASTER_KEY", "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA")
    app = create_application(db_path=tmp_path / "failover.sqlite3", legacy_json_path=None, auto_start=True, recover_on_start=False)
    try:
        mgr = app.context.credentials
        mgr.add_catalog_provider("groq")
        mgr.add_credential(provider_id="groq", key="groq-key")
        mgr.add_catalog_provider("gemini")
        mgr.add_credential(provider_id="gemini", key="gemini-key")

        app.context.config_manager.update({
            "intelligence": {
                "routing_groups": {
                    "oros-fast": ["groq:openai/gpt-oss-20b", "gemini:gemini-3.5-flash-lite"],
                }
            },
            "voice": {
                "profile": "hybrid",
                "llm": {"provider": "api", "api_provider": "groq", "api_model": "openai/gpt-oss-20b", "fallback": "local"},
            },
        }, persist=True, updated_by="test")
        app.voice_runtime.profile_manager.sync_from_config()
        assert app.voice_runtime.profile_manager.status().active_profile == VoiceProfile.HYBRID

        seen_models = []

        def fake_completion(**kwargs):
            seen_models.append(kwargs["model"])
            if kwargs["model"].startswith("groq/"):
                raise litellm_pkg.RateLimitError(message="429", llm_provider="groq", model=kwargs["model"])
            return iter([
                SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="Resposta "))]),
                SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="Gemini."))]),
            ])

        monkeypatch.setattr(litellm_client.litellm, "completion", fake_completion)
        turns = VoiceTurnManager(
            app.conversational_runtime,
            app.inference_runtime,
            app.voice_runtime.profile_manager,
            dispatcher=VoiceEventDispatcher(app.context.event_bus),
        )
        chunks = list(
            turns.stream_turn_response(
                AsrEvent(event_type=AsrEventType.FINAL, turn_id=1, session_id="s_failover", text="Teste failover", is_final=True)
            )
        )
        assert seen_models == ["groq/openai/gpt-oss-20b", "gemini/gemini-3.5-flash-lite"]
        assert "".join(c.delta for c in chunks) == "Resposta Gemini."
        assert app.voice_runtime.profile_manager.status().active_profile == VoiceProfile.HYBRID
    finally:
        app.stop()


def test_profile_manager_syncs_from_sqlite_and_persists_switch(tmp_path, monkeypatch):
    from backend.contracts.voice import VoiceProfile

    monkeypatch.setenv("OROS_MASTER_KEY", "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA")
    db_path = tmp_path / "persist.sqlite3"
    app1 = create_application(db_path=db_path, legacy_json_path=None, auto_start=True, recover_on_start=False)
    try:
        app1.context.credentials.add_catalog_provider("groq")
        app1.context.credentials.add_credential(provider_id="groq", key="groq-key")
        app1.context.config_manager.update({
            "intelligence": {"routing_groups": {"oros-fast": ["groq:openai/gpt-oss-20b"]}},
        }, persist=True, updated_by="test")
        status = app1.voice_runtime.switch_profile("hybrid", reason="test_persist")
        assert status.profile.active_profile == VoiceProfile.HYBRID
        assert app1.context.config_manager.get().voice.llm.api_provider == "groq"
        assert app1.context.config_manager.get().voice.llm.api_model == "openai/gpt-oss-20b"
    finally:
        app1.stop()

    # Restart application against same SQLite DB -> sync_from_config restores HYBRID
    app2 = create_application(db_path=db_path, legacy_json_path=None, auto_start=True, recover_on_start=False)
    try:
        assert app2.voice_runtime.profile_manager.status().active_profile == VoiceProfile.HYBRID
    finally:
        app2.stop()


def test_run_orchestrator_streams_litellm_tokens_without_ollama(tmp_path, monkeypatch):
    from backend import orchestrator as orch_mod

    monkeypatch.setenv("OROS_MASTER_KEY", "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA")
    app = create_application(db_path=tmp_path / "orch_litellm.sqlite3", legacy_json_path=None, auto_start=True, recover_on_start=False)
    orch_mod._components = None
    orch_mod._cognitive_engine = None
    try:
        app.context.credentials.add_catalog_provider("groq")
        app.context.credentials.add_credential(provider_id="groq", key="groq-key")
        app.context.config_manager.update({
            "intelligence": {"routing_groups": {"oros-primary": ["groq:qwen/qwen3.8-27b"]}},
        }, persist=True, updated_by="test")

        calls = []

        def fake_completion(**kwargs):
            calls.append(kwargs)
            return iter([
                SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="Tudo "))]),
                SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="fluido."))]),
            ])

        monkeypatch.setattr(litellm_client.litellm, "completion", fake_completion)
        monkeypatch.setattr("backend.app.bootstrap.get_application", lambda: app)
        monkeypatch.setattr(orch_mod, "get_ollama_models", lambda: (False, []))
        monkeypatch.setattr(orch_mod, "search_sources", lambda *_a, **_kw: [])
        monkeypatch.setattr(orch_mod, "_gather_live_grounding", lambda *_a, **_kw: ("", []))

        events = []
        res = orch_mod.run_orchestrator("Olá", on_event=events.append)
        assert res["runtime"] == "litellm"
        assert res["model"] == "groq:qwen/qwen3.8-27b"
        assert res["answer"] == "Tudo fluido."
        token_events = [e["text"] for e in events if e.get("type") == "token"]
        assert token_events == ["Tudo ", "fluido."]
        assert calls[0]["model"] == "groq/qwen/qwen3.8-27b"
    finally:
        orch_mod._components = None
        orch_mod._cognitive_engine = None
        app.stop()


def test_master_key_error_is_wrapped_in_litellm_error(tmp_path, monkeypatch):
    from backend.intelligence.credentials.crypto import MasterKeyError

    app = create_application(db_path=tmp_path / "mk_err.sqlite3", legacy_json_path=None, auto_start=False)
    app.migration_runner.apply_pending()
    app.context.credentials.add_catalog_provider("groq")

    def _raise_master_key(_provider_id):
        raise MasterKeyError("Token inválido ou chave mestra incorreta.")

    monkeypatch.setattr(app.context.credentials, "active_keys_for_provider", _raise_master_key)
    adapter = app.inference_runtime.providers["openai"]
    try:
        adapter._candidate_keys("groq")
        raise AssertionError("Expected LiteLLMError")
    except litellm_client.LiteLLMError as exc:
        assert "Credencial de groq indisponível" in str(exc)


def test_intelligence_routing_endpoint_and_orchestrator_modes(tmp_path, monkeypatch):
    from django.test import Client
    from backend import orchestrator as orch_mod
    from backend.intelligence import api_views as intel_views

    monkeypatch.setenv("OROS_MASTER_KEY", "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA")
    db_path = tmp_path / "routing_modes.sqlite3"
    app = create_application(db_path=db_path, legacy_json_path=None, auto_start=True, recover_on_start=False)
    orch_mod._components = None
    orch_mod._cognitive_engine = None
    try:
        app.context.credentials.add_catalog_provider("groq")
        app.context.credentials.add_credential(provider_id="groq", key="groq-key")
        app.context.credentials.add_catalog_provider("gemini")
        app.context.credentials.add_credential(provider_id="gemini", key="gemini-key")
        app.context.config_manager.update({
            "intelligence": {
                "routing_groups": {
                    "oros-fast": ["groq:openai/gpt-oss-20b"],
                    "oros-primary": ["groq:qwen/qwen3.8-27b", "gemini:gemini-3.5-flash-lite"],
                    "oros-backup": ["gemini:gemini-3.1-flash-lite"],
                    "oros-local": ["qwen2.5:3b", "qwen3:4b-instruct"],
                }
            }
        }, persist=True, updated_by="test")

        monkeypatch.setattr(intel_views, "_DB_PATH", db_path)
        monkeypatch.setattr("backend.app.bootstrap.get_application", lambda: app)
        monkeypatch.setattr("backend.rag.get_ollama_models", lambda **_kw: (True, ["qwen2.5:3b", "qwen3:4b-instruct"]))
        monkeypatch.setattr(orch_mod, "get_ollama_models", lambda **_kw: (True, ["qwen2.5:3b", "qwen3:4b-instruct"]))
        monkeypatch.setattr(orch_mod, "search_sources", lambda *_a, **_kw: [])
        monkeypatch.setattr(orch_mod, "_gather_live_grounding", lambda *_a, **_kw: ("", []))

        client = Client()
        get_resp = client.get("/api/intelligence/routing")
        assert get_resp.status_code == 200
        get_body = get_resp.json()
        assert get_body["litellm_ready"] is True
        assert get_body["routing"]["execution_mode"] == "cloud"
        assert "qwen3:4b-instruct" in get_body["local_models"]

        # 1. Fixed cloud model via LiteLLM
        post_fixed = client.post(
            "/api/intelligence/routing",
            data=json.dumps({
                "execution_mode": "cloud",
                "cloud_strategy": "fixed",
                "cloud_provider": "gemini",
                "cloud_model": "gemini-3.5-flash-lite",
                "allow_local_fallback": True,
            }),
            content_type="application/json",
        )
        assert post_fixed.status_code == 200, post_fixed.content
        assert post_fixed.json()["routing"]["cloud_provider"] == "gemini"
        assert app.context.config_manager.get().voice.profile == "hybrid"

        seen_cloud = []

        def fake_completion(**kwargs):
            seen_cloud.append(kwargs["model"])
            return iter([SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="OK nuvem."))])])

        monkeypatch.setattr(litellm_client.litellm, "completion", fake_completion)
        res_fixed = orch_mod.run_orchestrator("Olá")
        assert res_fixed["runtime"] == "litellm"
        assert seen_cloud == ["gemini/gemini-3.5-flash-lite"]

        # 2. Switch to LiteLLM Auto -> uses oros-primary first
        post_auto = client.post(
            "/api/intelligence/routing",
            data=json.dumps({"execution_mode": "cloud", "cloud_strategy": "litellm_auto"}),
            content_type="application/json",
        )
        assert post_auto.status_code == 200
        res_auto = orch_mod.run_orchestrator("Olá")
        assert res_auto["runtime"] == "litellm"
        assert seen_cloud[-1] == "groq/qwen/qwen3.8-27b"

        # 3. Switch to Local with specific local_model -> does NOT call LiteLLM
        post_local = client.post(
            "/api/intelligence/routing",
            data=json.dumps({
                "execution_mode": "local",
                "local_provider": "local",
                "local_model": "qwen3:4b-instruct",
            }),
            content_type="application/json",
        )
        assert post_local.status_code == 200
        assert post_local.json()["routing"]["execution_mode"] == "local"
        assert app.context.config_manager.get().voice.profile == "local"

        orch_mod._ensure_oros_components()
        local_models_called = []

        class _LocalOnlyProvider:
            def infer(self, req):
                local_models_called.append(req.model_name)
                from backend.contracts.models import ModelResponse
                return ModelResponse(request_id=req.request_id, provider="local", model_name=req.model_name or "qwen3:4b-instruct", text="OK local.")

        orch_mod._components.inference_runtime.provider = _LocalOnlyProvider()
        orch_mod._components.inference_runtime.providers["local"] = orch_mod._components.inference_runtime.provider
        calls_before = len(seen_cloud)
        res_local = orch_mod.run_orchestrator("Olá")
        assert len(seen_cloud) == calls_before
        assert local_models_called == ["qwen3:4b-instruct"]
        assert res_local["model"] == "qwen3:4b-instruct"
    finally:
        orch_mod._components = None
        orch_mod._cognitive_engine = None
        app.stop()
