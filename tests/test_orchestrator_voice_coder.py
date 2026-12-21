from pathlib import Path
import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")

import django
django.setup()

from django.test import Client

from backend.coder import _parse_agy_output, _validate_project_dir, agy_status
from backend.memory import save_learning, search_memory
from backend.openjarvis_bridge import runtime_info
from backend.orchestrator import (
    _gather_live_grounding,
    _normalize_user_question,
    build_oros_tools,
    get_current_system_prompt,
    scan_projects,
    select_tools_for_query,
)
from backend.rag import select_best_chat_model
from backend.vault import Vault
from backend.voice import clean_for_speech, clean_transcript, voice_status
from backend.wake_daemon import extract_wake_command, generate_chime_wav, pcm16_to_wav_bytes


def _piper_audio_fixture(text: str) -> bytes:
    from backend.voice import _synthesize_piper_local

    return _synthesize_piper_local(clean_for_speech(text, for_piper=True), "pt_BR-cadu-medium")


def test_openjarvis_bridge_available() -> None:
    info = runtime_info()
    assert info["available"] is True
    assert info["modules"]["ollama_engine"] is True
    assert info["modules"]["orchestrator"] is True
    assert info["modules"]["faster_whisper"] is True


def test_orchestrator_tools_registered() -> None:
    tools = build_oros_tools()
    names = {tool.spec.name for tool in tools}
    assert "list_projects" in names
    assert "vault_read_or_search" in names
    assert "desktop_context" in names
    assert "code_with_antigravity" in names
    for tool in tools:
        # OROS-LEAN-02: to_openai_function removido (sem chamador de produção).
        # O contrato é ToolSpec{name, description, parameters, category}.
        assert tool.spec.name
        assert tool.spec.description
        assert tool.spec.parameters["type"] == "object"


def test_select_tools_for_query_routes_efficiently() -> None:
    all_tools = build_oros_tools()
    # Simple greeting needs zero tools for fast voice latency
    assert select_tools_for_query("Olá OROS, tudo bem?", all_tools) == []
    # Coding request routes to Antigravity CLI
    coding_names = {t.spec.name for t in select_tools_for_query("Use o antigravity para corrigir um bug no código", all_tools)}
    assert "code_with_antigravity" in coding_names
    # Project listing routes to list_projects
    proj_names = {t.spec.name for t in select_tools_for_query("Quais projetos eu tenho no dev?", all_tools)}
    assert "list_projects" in proj_names


def test_select_best_chat_model_skips_embeddings() -> None:
    installed = ["nomic-embed-text:latest", "deepseek-r1:1.5b", "qwen2.5:3b"]
    assert select_best_chat_model(installed) == "qwen2.5:3b"


def test_vault_list_notes_in_subdirectory(tmp_path: Path) -> None:
    vault = Vault(tmp_path)
    vault.write("Subpasta/Nota.md", "# Teste\nConteúdo")
    notes = vault.list_notes("Subpasta")
    assert len(notes) == 1
    assert notes[0]["path"] == "Subpasta/Nota.md"


def test_agy_validation_and_output_parsing() -> None:
    path, err = _validate_project_dir("/etc")
    assert path is None
    assert err is not None

    parsed = _parse_agy_output('{"result": "Código atualizado", "conversation_id": "abc"}', "", 0)
    assert parsed["ok"] is True
    assert parsed["result"] == "Código atualizado"
    assert parsed["conversation_id"] == "abc"


def test_voice_clean_for_speech_and_status() -> None:
    cleaned = clean_for_speech("# Olá!\nVeja **isso** e ```python\nprint(1)\n``` em https://example.com")
    assert "print(1)" not in cleaned
    assert "https://example.com" not in cleaned
    assert "Veja o código exibido na tela." in cleaned

    status = voice_status()
    assert status["ok"] is True
    assert status["stt"]["available"] is True
    assert status["tts"]["available"] is True
    assert status["tts"]["engines"]["piper_local"] is True
    assert status["tts"]["local_models_count"] >= 3

    wav_audio = _piper_audio_fixture("Teste local offline")
    assert wav_audio is not None and wav_audio[:4] == b"RIFF" and len(wav_audio) > 5000


def test_voice_and_code_api_endpoints() -> None:
    client = Client()
    assert client.get("/api/voice/status").status_code == 200
    assert client.get("/api/code/agy").status_code == 200
    assert client.get("/api/code/jobs").status_code == 200
    assert client.get("/api/capabilities/status").status_code == 200

    empty_stt = client.post("/api/voice/transcribe", data=b"", content_type="audio/webm")
    assert empty_stt.status_code == 200
    assert empty_stt.json()["empty"] is True


def test_scan_projects_finds_oros() -> None:
    projects = scan_projects(force=True)
    assert any(p["name"] == "oros" for p in projects)


def test_chat_history_delete_endpoint() -> None:
    client = Client()
    created = client.post("/api/chat/history", data={"title": "Temp Delete Test"}, content_type="application/json")
    cid = created.json()["conversation_id"]
    deleted = client.delete(f"/api/chat/history/{cid}")
    assert deleted.status_code == 200
    assert deleted.json()["ok"] is True
    missing = client.get(f"/api/chat/history/{cid}")
    assert missing.status_code == 404


def test_wake_word_extraction_and_audio_helpers() -> None:
    woke, cmd = extract_wake_command("OROS, quais projetos eu tenho?")
    assert woke is True
    assert cmd == "quais projetos eu tenho?"

    woke_variant, cmd_variant = extract_wake_command("Ei horóis, que horas são?")
    assert woke_variant is True
    assert cmd_variant == "que horas são?"

    woke_only, cmd_only = extract_wake_command("OROS")
    assert woke_only is True
    assert cmd_only == ""

    woke_no, raw = extract_wake_command("bom dia pessoal")
    assert woke_no is False
    assert raw == "bom dia pessoal"

    wav = pcm16_to_wav_bytes(b"\x00\x00" * 1600)
    assert wav[:4] == b"RIFF"
    chime = generate_chime_wav("wake")
    assert chime[:4] == b"RIFF" and len(chime) > 1000

    client = Client()
    res = client.get("/api/voice/wake/status")
    assert res.status_code == 200
    assert res.json()["ok"] is True


def test_xml_system_prompt_and_learning_memory(tmp_path: Path) -> None:
    prompt = get_current_system_prompt(voice_mode=True)
    for tag in ("<persona>", "<regras_criticas>", "<regras_de_conhecimento>", "<exemplos_de_tom>", "<modo_voz>"):
        assert tag in prompt
    assert "Senhor" in prompt
    assert "marissa" not in prompt.lower()

    tools = {t.spec.name for t in build_oros_tools()}
    assert "memory_search" in tools
    assert "save_learning" in tools

    saved = save_learning(
        "Configurar CORS no FastAPI",
        "Use CORSMiddleware de fastapi.middleware.cors.",
        tags="fastapi,cors",
        memory_dir=tmp_path / "md",
        db_path=tmp_path / "mem.sqlite3",
    )
    assert saved["ok"] is True
    found = search_memory("CORS FastAPI", db_path=tmp_path / "mem.sqlite3")
    assert len(found) == 1
    assert "CORSMiddleware" in found[0]["content"]


def test_impeccable_ui_and_audio_sync_contracts() -> None:
    root = Path(__file__).resolve().parent.parent
    html = (root / "frontend" / "index.html").read_text(encoding="utf-8")
    tokens_css = (root / "frontend" / "css" / "tokens.css").read_text(encoding="utf-8")
    modules_css = (root / "frontend" / "css" / "modules.css").read_text(encoding="utf-8")
    core_js = (root / "frontend" / "js" / "core-engine.js").read_text(encoding="utf-8")
    orch = (root / "backend" / "orchestrator.py").read_text(encoding="utf-8")

    # Persona address & removal of noisy model banner
    assert "marissa" not in html.lower()
    assert "MODELO LOCAL" not in html
    assert "Modelo local ativo:" not in orch

    # Official v2 shell, 14 modules, command palette, vault dock & immersion core
    assert 'id="global-sidebar"' in html
    assert 'id="view-root"' in html
    assert 'id="cmd-backdrop"' in html
    assert 'id="vault-dock"' in html
    assert 'data-route="automations"' in html
    assert 'data-route="immersion"' in html
    assert ".immersion-stage" in modules_css
    assert "mountOrosCore" in core_js

    # Studio themes, backgrounds, boots & sound engine in v2 modular architecture
    themes_js = (root / "frontend" / "js" / "studio-catalog.js").read_text(encoding="utf-8")
    bgs_js = (root / "frontend" / "js" / "backgrounds.js").read_text(encoding="utf-8")
    boots_js = (root / "frontend" / "js" / "boot-welcome.js").read_text(encoding="utf-8")
    sound_js = (root / "frontend" / "js" / "sound.js").read_text(encoding="utf-8")
    for pack in ("synaptic", "aurora-glass", "eclipse-void", "solaris-gold", "minimal-light", "paper-ink", "cyber-telemetry"):
        assert f'id: "{pack}"' in themes_js
        assert f'data-theme="{pack}"' in tokens_css
    assert "BACKGROUND_MODES" in bgs_js
    assert "BOOT_STYLES" in boots_js
    assert "playSoundCue" in sound_js


def test_whisper_anti_hallucination_and_smart_grounding() -> None:
    # Anti-loop and phonetic normalization
    assert clean_transcript("E aí? E aí? E aí? E aí?") == ""
    assert clean_transcript("O que é isso? O que é isso? O que é isso?") == ""
    assert clean_transcript("Um, um, um...") == ""
    assert "horas" in clean_transcript("Que oras são?").lower()
    assert "OROS" in clean_transcript("Olá-los.")
    assert "Sentinel" in clean_transcript("alertas do cintinel")

    # Model preference prioritizes qwen3:4b-instruct over qwen2.5:3b and thinking qwen3:4b
    assert select_best_chat_model(["nomic-embed-text:latest", "qwen2.5:3b", "qwen3:4b", "qwen3:4b-instruct"]) == "qwen3:4b-instruct"

    # Normalization + live read-only grounding for small local models
    assert "horas" in _normalize_user_question("Que oras são?").lower()
    grounding, auto_tools = _gather_live_grounding("Analise a saúde do sistema e meus projetos")
    assert "<dados_reais_ao_vivo>" in grounding
    tool_names = {t["name"] for t in auto_tools}
    assert "system_health" in tool_names
    assert "list_projects" in tool_names


def test_dashboard_summary_and_backend_caches(tmp_path: Path, monkeypatch) -> None:
    from backend import coder as coder_mod
    from backend import sentinel as sentinel_mod

    # 1. Dashboard summary endpoint returns compact payload in one request
    client = Client()
    res = client.get("/api/dashboard/summary")
    assert res.status_code == 200
    payload = res.json()
    assert payload["ok"] is True
    for key in ("ollama", "voice", "wake_daemon", "agy", "vault", "projects", "desktop", "guardian", "sentinel", "conversations_count"):
        assert key in payload
    assert "voices" not in payload["voice"]["tts"]

    # 2. agy_status TTL caching avoids spawning subprocess repeatedly
    with monkeypatch.context() as m:
        m.setattr(coder_mod, "_AGY_STATUS_CACHE", {"timestamp": 0.0, "data": None})
        calls = []

        class FakeProc:
            returncode = 0
            stdout = "1.2.3"
            stderr = ""

        def fake_run(cmd, **kwargs):
            calls.append(cmd)
            return FakeProc()

        m.setattr(coder_mod, "agy_binary", lambda: "/usr/bin/agy")
        m.setattr(coder_mod.subprocess, "run", fake_run)
        first = coder_mod.agy_status()
        second = coder_mod.agy_status()
        assert first["available"] is True
        assert second == first
        assert len(calls) == 1

    # 3. Vault.list_notes prunes ignored dirs and invalidates cache on write/delete
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "ignored.md").write_text("skip", encoding="utf-8")
    vault = Vault(tmp_path)
    assert vault.list_notes() == []
    vault.write("Nota1.md", "# Um")
    assert [n["path"] for n in vault.list_notes()] == ["Nota1.md"]
    vault.delete("Nota1.md")
    assert vault.list_notes() == []

    # 4. sentinel.snapshot(quick=True) avoids slow package_state call when cache is cold
    monkeypatch.setattr(sentinel_mod, "_SENTINEL_CACHE", {"timestamp": 0.0, "data": None})
    monkeypatch.setattr(sentinel_mod, "_warm_full_snapshot_async", lambda: None)
    monkeypatch.setattr(sentinel_mod, "package_state", lambda: (_ for _ in ()).throw(AssertionError("Should not run in quick mode")))
    quick_snap = sentinel_mod.snapshot(quick=True)
    assert quick_snap["ok"] is True
    assert quick_snap["quick"] is True
    assert "disk" in quick_snap


def test_frontend_bugfixes_and_performance_contracts() -> None:
    root = Path(__file__).resolve().parent.parent
    html = (root / "frontend" / "index.html").read_text(encoding="utf-8")
    shell_js = (root / "frontend" / "js" / "shell.js").read_text(encoding="utf-8")
    knowledge_js = (root / "frontend" / "js" / "views" / "knowledge.js").read_text(encoding="utf-8")
    immersion_js = (root / "frontend" / "js" / "views" / "immersion.js").read_text(encoding="utf-8")
    modules_css = (root / "frontend" / "css" / "modules.css").read_text(encoding="utf-8")

    # No undefined triggerImmersiveVoice crash
    assert "triggerImmersiveVoice" not in shell_js
    assert "triggerImmersiveVoice" not in immersion_js

    # Persistent sidebar collapse + immersion zen mode + full vault tree
    assert 'id="sidebar-collapse-btn"' in html
    assert 'id="imm-toggle-zen"' in immersion_js
    assert ".zen-mode" in modules_css
    assert "notes.slice(0, 80)" not in knowledge_js


def test_fast_stt_pronunciation_and_ui_voice_coordination(tmp_path: Path, monkeypatch) -> None:
    import time
    from piper import PiperVoice
    from backend import voice as voice_mod
    from backend import wake_daemon as wake_mod

    # 1. Pronunciation normalization: acronyms, Roman numeral collisions, paths & Piper phonetics
    cleaned = voice_mod.clean_for_speech(
        "Use a CLI para gerenciar UI/UX e CI/CD no OROS com agy em /home/borges/dev/oros/app.py e arquivos MD e ML, config_name."
    )
    assert "C-L-I" in cleaned
    assert "U-I e U-X" in cleaned
    assert "C-I e C-D" in cleaned
    assert "Óros" in cleaned
    assert "A-G-Y" in cleaned
    assert "M-D" in cleaned
    assert "M-L" in cleaned
    assert "app.py" in cleaned
    assert "/home/borges" not in cleaned
    assert "config name" in cleaned

    piper_cleaned = voice_mod.clean_for_speech("Hyprland com PipeWire e Whisper via CLI", for_piper=True)
    assert "Háiperlend" in piper_cleaned
    assert "Páipe Uáier" in piper_cleaned
    assert "Uísper" in piper_cleaned
    assert "C-L-I" in piper_cleaned

    pv = PiperVoice.load(str(voice_mod.VOICES_DIR / "pt_BR-cadu-medium.onnx"))
    phonemes = "".join(pv.phonemize(voice_mod.clean_for_speech("Use a CLI agora", for_piper=True))[0])
    assert "sĩŋkwˈẽntɐ" not in phonemes
    assert "sˈẽntw" not in phonemes

    # 2. Fast STT config & in-memory BytesIO path without ffmpeg
    monkeypatch.delenv("OROS_WHISPER_MODEL", raising=False)
    monkeypatch.delenv("OROS_WHISPER_THREADS", raising=False)
    monkeypatch.setattr(voice_mod, "VOICE_SETTINGS_FILE", tmp_path / "voice-settings.json")
    assert voice_mod._resolve_default_whisper_model() == "base"
    assert voice_mod._optimal_cpu_threads() <= 4

    wav_audio = _piper_audio_fixture("Olá OROS, liste meus projetos agora.")
    assert wav_audio

    monkeypatch.setattr(
        voice_mod,
        "_convert_to_wav_16k",
        lambda *_a, **_kw: (_ for _ in ()).throw(AssertionError("ffmpeg should not run when BytesIO succeeds")),
    )
    stt_res = voice_mod.transcribe_audio(wav_audio, mime_type="audio/wav", language="pt")
    assert stt_res["ok"] is True
    assert stt_res["processing_ms"] < 8000
    assert stt_res["text"]

    # 3. UI voice lock endpoint & WakeDaemon yield/echo suppression
    monkeypatch.setattr(voice_mod, "UI_VOICE_LOCK_FILE", tmp_path / "ui-voice-active.json")
    client = Client()
    on_res = client.post("/api/voice/ui-state", data={"active": True, "ttl": 10}, content_type="application/json")
    assert on_res.status_code == 200
    assert voice_mod.is_ui_voice_active() is True

    off_res = client.post("/api/voice/ui-state", data='{"active": false}', content_type="text/plain")
    assert off_res.status_code == 200
    assert voice_mod.is_ui_voice_active() is False

    daemon = wake_mod.WakeDaemon.__new__(wake_mod.WakeDaemon)
    daemon._active_until = 99999999.0
    daemon._last_reply = "O disco está saudável e sem alertas no Sentinel, Senhor."
    daemon._last_reply_at = time.monotonic()

    monkeypatch.setattr(wake_mod, "is_ui_voice_active", lambda: True)
    monkeypatch.setattr(
        wake_mod,
        "transcribe_audio",
        lambda *_a, **_kw: (_ for _ in ()).throw(AssertionError("WakeDaemon must yield when UI voice lock is active")),
    )
    daemon._process_utterance(b"\x01\x02" * 16000)
    assert daemon._active_until == 0.0

    assert daemon._is_echo_of_last_reply("disco saudável sem alertas") is True
    assert daemon._is_echo_of_last_reply("que horas são agora") is False

    # 4. Frontend voice lifecycle & latency contracts
    rt_js = (Path(__file__).resolve().parent.parent / "frontend" / "js" / "realtime-voice.js").read_text(encoding="utf-8")
    main_js = (Path(__file__).resolve().parent.parent / "frontend" / "js" / "main.js").read_text(encoding="utf-8")
    assert "notifyUiVoiceActive" in rt_js
    assert "stopSpeech" in rt_js
    assert "voiceQueue" in rt_js
    assert "pagehide" in main_js


def test_user_json_persistence_and_voice_switching(tmp_path: Path, monkeypatch) -> None:
    import json
    from backend import user_prefs as prefs_mod
    from backend import voice as voice_mod

    monkeypatch.setattr(prefs_mod, "USER_PREFS_FILE", tmp_path / "user.json")
    monkeypatch.setattr(voice_mod, "VOICE_SETTINGS_FILE", tmp_path / "voice-settings.json")

    client = Client()

    # 1. Saving customizations persists to disk (user.json) and aligns voice-settings.json
    saved_res = client.post(
        "/api/user/preferences",
        data={
            "preferences": {
                "theme": "catppuccin-mocha",
                "bgMode": "aurora-plasma",
                "font": "outfit-fira",
                "sidebarCollapsed": True,
                "voice": "pt-BR-ThalitaMultilingualNeural",
            }
        },
        content_type="application/json",
    )
    assert saved_res.status_code == 200
    assert (tmp_path / "user.json").is_file()
    disk_prefs = json.loads((tmp_path / "user.json").read_text(encoding="utf-8"))
    assert disk_prefs["theme"] == "catppuccin-mocha"
    assert disk_prefs["bgMode"] == "aurora-plasma"
    assert disk_prefs["font"] == "outfit-fira"
    assert disk_prefs["sidebarCollapsed"] is True
    assert disk_prefs["voice"] == "pt-BR-ThalitaMultilingualNeural"

    disk_voice = json.loads((tmp_path / "voice-settings.json").read_text(encoding="utf-8"))
    assert disk_voice["voice"] == "pt-BR-ThalitaMultilingualNeural"

    fetched = client.get("/api/user/preferences")
    assert fetched.status_code == 200
    assert fetched.json()["preferences"]["theme"] == "catppuccin-mocha"

    # 2. Boot HTML injects window.__OROS_USER_PREFS__ with no-store cache headers
    home_res = client.get("/")
    assert home_res.status_code == 200
    assert "no-store" in home_res.headers.get("Cache-Control", "")
    html_body = home_res.content.decode("utf-8")
    assert "window.__OROS_USER_PREFS__" in html_body
    assert "catppuccin-mocha" in html_body
    assert "pt-BR-ThalitaMultilingualNeural" in html_body

    # Also supports text/plain sendBeacon payload & replace=True reset
    beacon_res = client.post(
        "/api/user/preferences",
        data=json.dumps({"preferences": {"glassBlur": 12}}),
        content_type="text/plain",
    )
    assert beacon_res.status_code == 200
    assert json.loads((tmp_path / "user.json").read_text(encoding="utf-8"))["glassBlur"] == 12

    reset_res = client.post(
        "/api/user/preferences",
        data={"preferences": {}, "replace": True},
        content_type="application/json",
    )
    assert reset_res.status_code == 200
    assert reset_res.json()["preferences"]["theme"] == "artemis-void"
    assert reset_res.json()["preferences"]["sidebarCollapsed"] is False

    # 3. A failed selected Edge voice must not become a Piper voice.
    voice_mod.save_voice_config(voice="pt-BR-ThalitaMultilingualNeural")

    with monkeypatch.context() as m:
        m.setattr(voice_mod, "_run_edge_tts_sync", lambda *_a, **_kw: (_ for _ in ()).throw(TimeoutError("timeout")))
        fb_audio, fb_mime, fb_err, fb_meta = voice_mod.synthesize_speech_detailed(
            "Teste cache isolado",
            voice="pt-BR-ThalitaMultilingualNeural",
        )
        assert fb_audio is None and fb_err
        assert fb_mime == "audio/mpeg"
        assert fb_meta["fallback"] is False
        assert fb_meta["used_voice"] == ""

        # The next sentence may retry the same selected Edge voice.
        m.setattr(voice_mod, "_run_edge_tts_sync", lambda *_a, **_kw: b"ID3FAKE_EDGE_MP3_BYTES")
        ok_audio, ok_mime, ok_err, ok_meta = voice_mod.synthesize_speech_detailed(
            "Teste cache isolado",
            voice="pt-BR-ThalitaMultilingualNeural",
        )
        assert ok_err is None
        assert ok_mime == "audio/mpeg"
        assert ok_audio == b"ID3FAKE_EDGE_MP3_BYTES"
        assert ok_meta["fallback"] is False
        assert ok_meta["used_voice"] == "pt-BR-ThalitaMultilingualNeural"

    # 4. Configuration changes determine synthesis and response headers.
    assert client.post("/api/voice/config", data={"voice": "piper:pt_BR-cadu-medium"},
                       content_type="application/json").status_code == 200
    res1 = client.post(
        "/api/voice/speak",
        data={"text": "Teste voz um"},
        content_type="application/json",
    )
    assert client.post("/api/voice/config", data={"voice": "piper:pt_BR-jeff-medium"},
                       content_type="application/json").status_code == 200
    res2 = client.post(
        "/api/voice/speak",
        data={"text": "Teste voz um"},
        content_type="application/json",
    )
    assert res1.status_code == 200 and res2.status_code == 200
    assert res1.headers.get("X-OROS-Voice-Used") == "piper:pt_BR-cadu-medium"
    assert res2.headers.get("X-OROS-Voice-Used") == "piper:pt_BR-jeff-medium"
    assert res1.headers.get("X-OROS-Voice-Fallback") == "0"
    assert res2.headers.get("X-OROS-Voice-Fallback") == "0"
    assert res1.content != res2.content


def test_whisper_gpu_runtime_resolution_and_no_speech_loop_contracts(monkeypatch) -> None:
    import ctranslate2
    from backend import voice as voice_mod

    # CPU default stays CPU int8 even if GPU exists
    monkeypatch.setenv("OROS_WHISPER_DEVICE", "cpu")
    monkeypatch.delenv("OROS_WHISPER_COMPUTE", raising=False)
    assert voice_mod._resolve_whisper_runtime() == ("cpu", "int8")

    # Missing libcublas.so.12 falls back safely to CPU int8
    monkeypatch.setenv("OROS_WHISPER_DEVICE", "cuda")
    monkeypatch.setattr(ctranslate2, "get_cuda_device_count", lambda: 1)
    monkeypatch.setattr(voice_mod, "_cuda_cublas12_available", lambda: False)
    assert voice_mod._resolve_whisper_runtime() == ("cpu", "int8")

    # Low VRAM in 'auto' mode yields GPU to Ollama and picks CPU int8
    monkeypatch.setenv("OROS_WHISPER_DEVICE", "auto")
    monkeypatch.setattr(voice_mod, "_cuda_cublas12_available", lambda: True)
    monkeypatch.setattr(voice_mod, "_free_gpu_vram_mib", lambda: 880)
    assert voice_mod._resolve_whisper_runtime() == ("cpu", "int8")

    # Explicit 'cuda' (or ample VRAM in 'auto') picks CUDA int8_float16 when libcublas12 exists
    monkeypatch.setenv("OROS_WHISPER_DEVICE", "cuda")
    assert voice_mod._resolve_whisper_runtime() == ("cuda", "int8_float16")
    monkeypatch.setenv("OROS_WHISPER_DEVICE", "auto")
    monkeypatch.setattr(voice_mod, "_free_gpu_vram_mib", lambda: 2048)
    assert voice_mod._resolve_whisper_runtime() == ("cuda", "int8_float16")

    # Frontend realtime voice SSE & barge-in contracts
    rt_js = (Path(__file__).resolve().parent.parent / "frontend" / "js" / "realtime-voice.js").read_text(encoding="utf-8")
    for token in ("voice.asr_partial", "voice.asr_final", "voice.barge_in", "/api/voice/realtime/session/interrupt"):
        assert token in rt_js


def test_no_instant_ack_proactive_maintenance_and_no_comma_senhor(monkeypatch) -> None:
    from backend import orchestrator as orch_mod
    from backend import sentinel as sentinel_mod
    from backend import voice as voice_mod

    # Commands and greetings wait for their actual answer instead of a stock acknowledgment.
    # OROS-LEAN-02: build_instant_ack removido (stub sempre None, sem chamador de produção);
    # o contrato vigente é payload["ack"] == "" + ausência de evento SSE "ack" (assertido abaixo).

    # 2. Removal of awkward comma/semicolon before Senhor in answers & TTS normalization
    polished = orch_mod.polish_oros_answer("Claro, Senhor. Tinham 19 atualizações pendentes que já foram resolvidas, Senhor.")
    assert ", Senhor" not in polished
    assert "Claro Senhor" in polished
    assert "resolvidas Senhor" in polished

    tts_cleaned = voice_mod.clean_for_speech("Tudo certo, Senhor; o pacote da CLI está atualizado, senhor.")
    assert ", Senhor" not in tts_cleaned
    assert ", senhor" not in tts_cleaned
    assert "C-L-I" in tts_cleaned

    # 3. Proactive maintenance runs updates visibly in floating terminal (never sudo -n) and reports honestly when unavailable
    fake_before = {
        "ok": True,
        "disk": {"ok": True, "percent": "42%", "available_bytes": 100_000_000_000},
        "failed_services": {"ok": True, "services": []},
        "journal": {"ok": True, "entries": []},
        "packages": {"ok": True, "updates": [f"pkg{i} 1.0 -> 1.1" for i in range(19)], "updates_available": True, "orphaned_packages": []},
        "warnings": ["19 package updates available"],
    }
    fake_after = {
        **fake_before,
        "packages": {"ok": True, "updates": [], "updates_available": False, "orphaned_packages": []},
        "warnings": [],
    }
    assert not hasattr(sentinel_mod, "_sudo_non_interactive_allowed")
    with monkeypatch.context() as m:
        m.setattr(sentinel_mod.shutil, "which", lambda bin_name: f"/usr/bin/{bin_name}" if bin_name in {"sudo", "pacman"} else None)
        m.setattr(sentinel_mod, "can_launch_floating_terminal", lambda: True)
        term_calls = []

        def fake_floating(cmd, **_kwargs):
            term_calls.append(cmd)
            return {"ok": True, "visible_terminal": True, "exit_code": 0, "output": "success", "password_prompted": True, "session_id": "s1"}

        m.setattr(sentinel_mod, "run_in_floating_terminal", fake_floating)
        m.setattr(sentinel_mod, "snapshot", lambda force=False, quick=False: fake_after if force else fake_before)

        # V-03: privileged update now needs a consumed Guardian approval.
        import tempfile as _tempfile
        from backend.guardian import Guardian as _Guardian
        _gdb = Path(_tempfile.mkdtemp()) / "g.sqlite3"
        m.setattr(sentinel_mod, "Guardian", lambda: _Guardian(_gdb))
        _g = _Guardian(_gdb)
        _pend = _g.authorize("update system packages pacman -Syu", "pacman")
        _g.approve(_pend["id"])

        res_ok = sentinel_mod.run_proactive_maintenance(fake_before, approval_id=_pend["id"])
        assert len(res_ok["resolved_actions"]) == 1
        assert res_ok["resolved_actions"][0]["visible_terminal"] is True
        assert res_ok["resolved_actions"][0]["password_prompted"] is True
        assert "19 atualizações pendentes" in res_ok["resolved_actions"][0]["summary"]
        assert term_calls and term_calls[0] == ["sudo", "/usr/bin/pacman", "-Syu"]

    with monkeypatch.context() as m:
        m.setattr(sentinel_mod.shutil, "which", lambda bin_name: f"/usr/bin/{bin_name}" if bin_name in {"sudo", "pacman"} else None)
        m.setattr(sentinel_mod, "can_launch_floating_terminal", lambda: False)
        res_pending = sentinel_mod.run_proactive_maintenance(fake_before)
        assert not res_pending["resolved_actions"]
        assert res_pending["pending_actions"][0]["requires_terminal"] is True

    # 4. No stock acknowledgment is emitted before inference completes.
    with monkeypatch.context() as m:
        emitted: list[dict] = []
        m.setattr(orch_mod, "search_sources", lambda *_a, **_kw: [])
        m.setattr(orch_mod, "resolve_cloud_candidates_from_config", lambda *_a, **_kw: [])
        m.setattr(orch_mod, "get_ollama_models", lambda: (False, []))
        m.setattr(orch_mod, "ask_huggingface", lambda *_a, **_kw: ("Disco saudável, Senhor.", None))
        orch_res = orch_mod.run_orchestrator("analise a saúde do sistema", on_event=emitted.append)
        assert orch_res["ack"] == ""
        assert all(event["type"] != "ack" for event in emitted)
        assert ", Senhor" not in orch_res["answer"]
        assert "Disco saudável Senhor." in orch_res["answer"]

    chat_js = (Path(__file__).resolve().parent.parent / "frontend" / "js" / "views" / "chat.js").read_text(encoding="utf-8")
    rt_js = (Path(__file__).resolve().parent.parent / "frontend" / "js" / "realtime-voice.js").read_text(encoding="utf-8")
    assert 'type === "ack"' in chat_js
    assert "/api/chat/stream" in chat_js
    assert "enqueueSpeech" in rt_js
    assert "stopSpeech" in rt_js


def test_visible_floating_terminal_updates_error_diagnosis_and_agy(monkeypatch) -> None:
    from backend import coder as coder_mod
    from backend import live_terminal as lt_mod
    from backend import orchestrator as orch_mod
    from backend import sentinel as sentinel_mod

    # 1. ANSI stripping & interactive password / confirmation prompt detection
    raw = "\x1b[1;34m::\x1b[0m \x1b[1mSincronizando...\x1b[0m\r\n[sudo] password for borges: "
    cleaned = lt_mod.strip_ansi(raw)
    assert "\x1b" not in cleaned
    assert lt_mod.detect_terminal_prompt(raw) == "password"
    assert lt_mod.detect_terminal_prompt("Senha para borges: ") == "password"
    assert lt_mod.detect_terminal_prompt(":: Prosseguir com a instalação? [S/n] ") == "input"
    assert lt_mod.detect_terminal_prompt("Compilando pacotes...\nConcluído.") is None

    # 2. Floating Hyprland terminal argv generation preserves safe floating geometry & session ID
    launch_cmd = lt_mod.build_floating_terminal_launch_cmd(
        "abc123",
        title="OROS · pacman",
        terminal_bin="/usr/bin/kitty",
    )
    assert launch_cmd[:3] == ["hyprctl", "dispatch", "exec"]
    assert "[float; size 980 620; center]" in launch_cmd[3]
    assert "--class oros-terminal" in launch_cmd[3]
    assert "--session abc123" in launch_cmd[3]

    # 3. pacman error classification covers PGP, db.lck, mirrors, disk space & file conflicts
    pgp_diag = sentinel_mod.diagnose_pacman_errors(
        "error: linux: signature from 'Jan Alexander' is unknown trust\nerror: failed to commit transaction (invalid or corrupted package (PGP signature))"
    )
    assert pgp_diag["code"] == "pgp_keyring"
    assert pgp_diag["auto_fixable"] is True
    assert "archlinux-keyring" in " ".join(pgp_diag["fix_command"] or [])

    lock_diag = sentinel_mod.diagnose_pacman_errors("error: failed to init transaction (unable to lock database) /var/lib/pacman/db.lck")
    assert lock_diag["code"] == "db_lock"
    assert lock_diag["auto_fixable"] is False

    conflict_diag = sentinel_mod.diagnose_pacman_errors("error: /usr/lib/foo exists in filesystem")
    assert conflict_diag["code"] == "file_conflict"
    assert conflict_diag["auto_fixable"] is False

    # 4. End-to-end visible pacman update: first run asks password & fails with PGP error -> auto-retries fix visibly
    fake_before = {
        "ok": True,
        "disk": {"ok": True, "percent": "35%", "available_bytes": 120_000_000_000},
        "failed_services": {"ok": True, "services": []},
        "journal": {"ok": True, "entries": []},
        "packages": {"ok": True, "updates": ["pkg1 1.0 -> 1.1", "pkg2 2.0 -> 2.1"], "updates_available": True, "orphaned_packages": []},
        "warnings": ["2 package updates available"],
    }
    fake_after = {
        **fake_before,
        "packages": {"ok": True, "updates": [], "updates_available": False, "orphaned_packages": []},
        "warnings": [],
    }
    with monkeypatch.context() as m:
        calls = []
        prompt_events = []
        m.setattr(sentinel_mod.shutil, "which", lambda b: f"/usr/bin/{b}" if b in {"sudo", "pacman"} else None)
        m.setattr(sentinel_mod, "can_launch_floating_terminal", lambda: True)
        m.setattr(sentinel_mod, "snapshot", lambda force=False, quick=False: fake_after if force else fake_before)

        def fake_floating_retry(cmd, on_event=None, **_kwargs):
            calls.append(cmd)
            if len(calls) == 1:
                if on_event:
                    on_event({"type": "prompt", "prompt_type": "password", "text": "Senhor, digite a senha no terminal."})
                return {
                    "ok": False,
                    "visible_terminal": True,
                    "exit_code": 1,
                    "password_prompted": True,
                    "session_id": "s-fail",
                    "output": "error: signature from 'Maintainer' is invalid (PGP signature)",
                }
            return {
                "ok": True,
                "visible_terminal": True,
                "exit_code": 0,
                "password_prompted": False,
                "session_id": "s-fix",
                "output": ":: Completada a atualização completa do sistema.",
            }

        m.setattr(sentinel_mod, "run_in_floating_terminal", fake_floating_retry)
        # V-03: update consumes one approval; the fix retry now needs its
        # own and must NOT run on the same approval (no bash -lc either).
        import tempfile as _tempfile2
        from backend.guardian import Guardian as _Guardian2
        _gdb2 = Path(_tempfile2.mkdtemp()) / "g.sqlite3"
        m.setattr(sentinel_mod, "Guardian", lambda: _Guardian2(_gdb2))
        _g2 = _Guardian2(_gdb2)
        _pend2 = _g2.authorize("update system packages pacman -Syu", "pacman")
        _g2.approve(_pend2["id"])
        maint = sentinel_mod.run_proactive_maintenance(
            fake_before, on_event=prompt_events.append, approval_id=_pend2["id"],
        )
        assert len(calls) == 1
        assert calls[0] == ["sudo", "/usr/bin/pacman", "-Syu"]
        assert all("bash" not in str(c) for c in calls)
        assert any(ev.get("type") == "prompt" for ev in prompt_events)
        # D2 (REPAIR-04): unauthorized retry is a PENDING action, never resolved.
        assert maint["resolved_actions"] == []
        assert len(maint["pending_actions"]) == 1
        _pending = maint["pending_actions"][0]
        assert _pending["requires_approval"] is True
        assert _pending["requires_terminal"] is False
        assert _pending["pending_retry"]["code"] == "pgp_keyring"
        assert "archlinux-keyring" in " ".join(_pending["pending_retry"]["command"])
        assert _pending["pending_retry"]["approval"]["status"] == "pending"
        assert _pending["diagnosis"]["code"] == "pgp_keyring"

    # 5. Antigravity CLI defaults to visible floating terminal and never falls back to hidden execution
    with monkeypatch.context() as m:
        agy_calls = []
        m.setattr(coder_mod, "agy_binary", lambda: "/usr/bin/agy")
        m.setattr(coder_mod, "_validate_project_dir", lambda p: (Path(p), None))
        m.setattr(
            coder_mod,
            "run_in_floating_terminal",
            lambda cmd, **kw: agy_calls.append((cmd, kw)) or {
                "ok": True,
                "visible_terminal": True,
                "exit_code": 0,
                "output": "Arquivo corrigido no projeto.",
                "session_id": "agy1",
                "log_path": "/tmp/agy.log",
                "duration_s": 1.2,
            },
        )
        agy_res = coder_mod.run_antigravity_task("Corrija bug X", "/home/borges/dev/oros")
        assert agy_res["ok"] is True
        assert agy_res["visible_terminal"] is True
        assert agy_calls and "--output-format" not in agy_calls[0][0]
        assert agy_calls[0][0][0] == "/usr/bin/agy"

    with monkeypatch.context() as m:
        m.setattr(coder_mod, "agy_binary", lambda: "/usr/bin/agy")
        m.setattr(coder_mod, "_validate_project_dir", lambda p: (Path(p), None))
        m.setattr(
            coder_mod,
            "run_in_floating_terminal",
            lambda *_a, **_kw: {"ok": False, "visible_terminal": False, "error": "Sem Hyprland"},
        )
        blocked_agy = coder_mod.run_antigravity_task("Corrija bug X", "/home/borges/dev/oros")
        assert blocked_agy["ok"] is False
        assert blocked_agy["visible_terminal"] is False

    # 6. Coding also waits for the real result; frontend prompt queue remains available.
    # (OROS-LEAN-02: build_instant_ack removido — ver nota em test_no_instant_ack_*)

    root = Path(__file__).resolve().parent.parent
    js = (root / "frontend" / "js" / "realtime-voice.js").read_text(encoding="utf-8")
    css = (root / "frontend" / "css" / "shell.css").read_text(encoding="utf-8")
    for token in ("onPrompt", "enqueueSpeech", "voiceQueue"):
        assert token in js
    assert "oros-prompt-note" in (root / "frontend" / "js" / "views" / "chat.js").read_text(encoding="utf-8")
    assert ".oros-prompt-note" in css

    # 7. Real PTY runner writes spec/status/output log cleanly end-to-end
    import shutil
    import sys
    import uuid

    tmp_sid = f"testpty-{uuid.uuid4().hex[:8]}"
    sess_dir = lt_mod.SESSIONS_DIR / tmp_sid
    try:
        lt_mod._write_json_atomic(
            sess_dir / "spec.json",
            {
                "session_id": tmp_sid,
                "command": [sys.executable, "-c", "print('\\x1b[32mOK_PTY_RUN\\x1b[0m')"],
                "cwd": str(root),
                "title": "OROS PTY Smoke",
            },
        )
        rc = lt_mod.run_session_cli(tmp_sid)
        assert rc == 0
        st = lt_mod._read_json_safe(sess_dir / "status.json")
        assert st["state"] == "completed"
        assert st["exit_code"] == 0
        assert "OK_PTY_RUN" in lt_mod.strip_ansi((sess_dir / "output.log").read_text(encoding="utf-8"))
    finally:
        shutil.rmtree(sess_dir, ignore_errors=True)


def test_stt_spelling_dotfiles_and_model_switch(monkeypatch, tmp_path: Path) -> None:
    from backend import user_prefs as prefs_mod
    from backend import voice as voice_mod

    # 1. Exact user regression case & scoped false-positive guards
    assert voice_mod.clean_transcript("Eu quero pagar a pasta quando queix.") == "Eu quero apagar a pasta .cache."
    assert voice_mod.clean_transcript("Eu quero pagar a conta de luz.") == "Eu quero pagar a conta de luz."
    assert voice_mod.clean_transcript("E a pasta de hoje é o sistema.") == "E a pasta de hoje é o sistema."
    assert voice_mod.clean_transcript("Que horas são agora?") == "Que horas são agora?"
    # STT-FIX-01: glued "passaponto-cache" and spaced variants, context-bound.
    assert voice_mod.clean_transcript("quero apagar a passaponto-cache agora.") == "quero apagar a pasta .cache agora."
    assert voice_mod.clean_transcript("Quero apagar a pasta ponto cache agora.") == "Quero apagar a pasta .cache agora."
    assert voice_mod.clean_transcript("Quero apagar a pasta ponto-cache agora.") == "Quero apagar a pasta .cache agora."
    assert voice_mod.clean_transcript("Abra a pasta .cache.") == "Abra a pasta .cache."
    # Legitimate prose: "ponto" + "cache" without a directory noun stays put.
    assert voice_mod.clean_transcript("O ponto de cache da rede ficou lento.") == "O ponto de cache da rede ficou lento."
    assert voice_mod.clean_transcript("Chegamos ao ponto, o cache esvaziou.") == "Chegamos ao ponto, o cache esvaziou."

    # 2. Dotfiles, extensions, Unix paths & phonetic tech terms
    assert ".env" in voice_mod.clean_transcript("Abra o arquivo ponto em no projeto OROS")
    assert voice_mod.clean_transcript("Verifique a pasta.config do applende") == "Verifique a pasta .config do Hyprland"
    assert voice_mod.clean_transcript("Limpe o caixe do Pac-Man e a passa .local") == "Limpe o cache do pacman e a pasta .local"
    assert voice_mod.clean_transcript("Rode os testes no ponto vem usando pteste") == "Rode os testes no .venv usando pytest"
    files_cleaned = voice_mod.clean_transcript("Crie o arquivo teste ponto py e user ponto json")
    assert "teste.py" in files_cleaned
    assert "user.json" in files_cleaned
    assert "/home/borges/dev" in voice_mod.clean_transcript("Abra barra home barra borges barra dev")

    # 3. Letter-by-letter spelling ("soletragem")
    assert voice_mod.clean_transcript("quero apagar a pasta ponto c a c h e") == "quero apagar a pasta .cache"
    assert voice_mod.clean_transcript("apagar a pasta ponto c, a, c, h, e") == "apagar a pasta .cache"
    assert voice_mod.clean_transcript("apagar a pasta ponto cê a cê agá ê") == "apagar a pasta .cache"
    assert voice_mod.clean_transcript("abra o Antigravity C, L, I") == "abra o Antigravity CLI"
    assert voice_mod.clean_transcript("soletrando b, o, r, g, e, s") == "soletrando borges"

    # 4. Persistent STT model switch & hot-swap between small and base
    monkeypatch.delenv("OROS_WHISPER_MODEL", raising=False)
    monkeypatch.setattr(voice_mod, "VOICE_SETTINGS_FILE", tmp_path / "voice-settings.json")
    monkeypatch.setattr(prefs_mod, "USER_PREFS_FILE", tmp_path / "user.json")
    monkeypatch.setattr(voice_mod, "warmup_stt_async", lambda: True)

    voice_mod.save_voice_config(stt_model="base")
    assert voice_mod._resolve_default_whisper_model() == "base"
    assert prefs_mod.load_user_preferences()["sttModel"] == "base"

    voice_mod.save_voice_config(stt_model="small")
    assert voice_mod._resolve_default_whisper_model() == "small"
    assert prefs_mod.load_user_preferences()["sttModel"] == "small"

    # 5. Live Faster-Whisper small transcription accuracy check on ".cache" phrase
    wav_cache = _piper_audio_fixture("Quero apagar a pasta ponto cache agora.")
    assert wav_cache
    live_stt = voice_mod.transcribe_audio(wav_cache, mime_type="audio/wav", language="pt")
    assert live_stt["ok"] is True
    assert live_stt["model"] == "small"
    folded_live = live_stt["text"].casefold()
    assert "apagar" in folded_live
    assert ".cache" in folded_live
    assert "agora" in folded_live

    # 6. Frontend UI controls & API wiring contracts
    root = Path(__file__).resolve().parent.parent
    config_js = (root / "frontend" / "js" / "views" / "config.js").read_text(encoding="utf-8")
    rt_js = (root / "frontend" / "js" / "realtime-voice.js").read_text(encoding="utf-8")
    store_js = (root / "frontend" / "js" / "store.js").read_text(encoding="utf-8")
    assert "stt-model-select" in config_js
    assert "stt-model-select" in rt_js
    assert "stt_model" in rt_js
    assert "sttModel" in store_js


def test_william_hd_default_and_edge_resilience(monkeypatch, tmp_path: Path) -> None:
    from backend import user_prefs as prefs_mod
    from backend import voice as voice_mod

    root = Path(__file__).resolve().parent.parent
    expected = "en-AU-WilliamMultilingualNeural"

    # 1. William HD is the canonical default across backend modules, startup scripts & UI
    monkeypatch.delenv("OROS_TTS_VOICE", raising=False)
    monkeypatch.setattr(voice_mod, "VOICE_SETTINGS_FILE", tmp_path / "voice-settings.json")
    assert voice_mod.DEFAULT_TTS_VOICE == expected
    assert voice_mod.EDGE_VOICES[0]["id"] == expected
    assert voice_mod.load_voice_config()["voice"] == expected
    assert prefs_mod.DEFAULT_USER_PREFS["voice"] == expected

    rt_js = (root / "frontend" / "js" / "realtime-voice.js").read_text(encoding="utf-8")
    store_js = (root / "frontend" / "js" / "store.js").read_text(encoding="utf-8")
    start_sh = (root / "scripts" / "start-oros.sh").read_text(encoding="utf-8")
    wake_sh = (root / "scripts" / "start-wake-daemon.sh").read_text(encoding="utf-8")
    assert f"OROS_TTS_VOICE:-{expected}" in start_sh
    assert f"OROS_TTS_VOICE:-{expected}" in wake_sh
    assert "/api/voice/speak" in rt_js
    assert "speechRate: 1.02" in store_js

    # 2. A transient Edge failure reports unavailability, then retries William.
    voice_mod.save_voice_config(voice=expected)
    with voice_mod._TTS_CACHE_LOCK:
        voice_mod._TTS_CACHE.clear()
    with voice_mod._EDGE_COOLDOWN_LOCK:
        voice_mod._EDGE_COOLDOWN_UNTIL.clear()
        voice_mod._EDGE_CONSECUTIVE_FAILS.clear()

    with monkeypatch.context() as m:
        calls = {"n": 0}

        def flake_once_then_ok(*_a, **_kw):
            calls["n"] += 1
            if calls["n"] == 1:
                raise TimeoutError("transient glitch")
            return b"ID3WILLIAM_OK_MP3"

        m.setattr(voice_mod, "_run_edge_tts_sync", flake_once_then_ok)

        a1, m1, e1, meta1 = voice_mod.synthesize_speech_detailed("Primeiro aviso Senhor.", voice=expected)
        assert a1 is None and e1 and m1 == "audio/mpeg"
        assert meta1["fallback"] is False

        # Immediate next sentence still uses William HD.
        a2, m2, e2, meta2 = voice_mod.synthesize_speech_detailed("Segundo aviso Senhor.", voice=expected)
        assert e2 is None and m2 == "audio/mpeg" and a2 == b"ID3WILLIAM_OK_MP3"
        assert meta2["fallback"] is False
        assert meta2["used_voice"] == expected

    # 3. Repeated failures never change the requested voice.
    with monkeypatch.context() as m:
        m.setattr(voice_mod, "_run_edge_tts_sync", lambda *_a, **_kw: (_ for _ in ()).throw(TimeoutError("offline")))
        for text in ("Offline um", "Offline dois"):
            audio, _mime, error, meta = voice_mod.synthesize_speech_detailed(text, voice=expected)
            assert audio is None and error and meta["used_voice"] == ""
