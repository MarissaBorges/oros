"""Tests for Whisper Small pipeline, YAML vocabulary, conservative correction, gate & VRAM (OROS-F27, E2-09, E2-13)."""

from __future__ import annotations

import array
import io
import math
import time
import wave
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from backend import voice as voice_mod
from backend import wake_daemon as wake_mod
from backend.app.bootstrap import create_application
from backend.config.config_manager import ConfigManager
from backend.contracts.models import (
    ModelCapabilities,
    ModelMessage,
    ModelProfile,
    ModelRequest,
    ModelResponse,
)
from backend.core.model_router import DefaultModelRouter
from backend.infrastructure.models.inference_runtime import InferenceRuntime
from backend.infrastructure.models.provider import ModelProvider
from backend.speech import (
    ConservativePostCorrector,
    FasterWhisperEngine,
    SpeechPipeline,
    SpeechVocabulary,
    SpeechVramCoordinator,
    compute_cer,
    compute_incorrect_correction_rate,
    compute_key_term_recall,
    compute_wer,
    load_vocabulary,
)


def _tone_wav(ms: int = 800) -> bytes:
    rate = 16000
    n = int(rate * ms / 1000)
    samples = [int(8000 * math.sin(2.0 * math.pi * 220.0 * i / rate)) for i in range(n)]
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(array.array("h", samples).tobytes())
    return buf.getvalue()


@dataclass
class _FakeSeg:
    text: str
    start: float = 0.0
    end: float = 1.0
    avg_logprob: float = -0.22
    no_speech_prob: float = 0.05
    compression_ratio: float = 1.15


@dataclass
class _FakeInfo:
    language: str = "pt"
    duration: float = 1.5


class _FakeWhisperModel:
    def __init__(self, script_fn) -> None:
        self._script_fn = script_fn
        self.calls: list[dict[str, Any]] = []

    def transcribe(self, stream, **kwargs):
        self.calls.append(kwargs)
        segs, info = self._script_fn(stream.read(), kwargs)
        return iter(segs), info


class _StubLLMProvider(ModelProvider):
    def __init__(self) -> None:
        self.unloaded: list[str] = []

    def capabilities(self) -> ModelCapabilities:
        return ModelCapabilities(
            provider="local",
            model_name="qwen2.5:3b",
            supports_tools=True,
            supports_structured_output=True,
        )

    def infer(self, request: ModelRequest) -> ModelResponse:
        return ModelResponse(
            request_id=request.request_id,
            provider="local",
            model_name=request.model_name or "qwen2.5:3b",
            profile=request.profile,
            content="Resposta do LLM principal.",
        )

    def generate_structured(self, request: ModelRequest, schema: dict[str, Any]) -> ModelResponse:
        return self.infer(request)

    def generate_with_tools(self, request: ModelRequest, tools: list[dict[str, Any]]) -> ModelResponse:
        return self.infer(request)

    def unload(self, model_name: str | None = None) -> bool:
        if model_name:
            self.unloaded.append(model_name)
        return True


def test_configurable_yaml_vocabulary_and_custom_terms(tmp_path: Path):
    custom_vocab = tmp_path / "vocab.yaml"
    custom_vocab.write_text(
        "assistants:\n  - O.R.O.S.\nprojects:\n  - NOMOS\n  - SPECTOR\n  - CustomProj\n"
        "tools_and_libraries:\n  - FastAPI\n  - pytest\n"
        "dotfiles_and_paths:\n  - .cache\n  - .venv\n"
        "hotwords_exclude:\n  - .cache\n  - agy\n  - py\n"
        "phonetic_aliases:\n  CustomProj:\n    - custom proge\n",
        encoding="utf-8",
    )
    cfg = ConfigManager(legacy_json_path=None)
    cfg.load()
    cfg.update(
        {
            "speech": {
                "vocabulary_path": str(custom_vocab),
                "custom_terms": ["MeuProjetoX"],
            }
        }
    )

    vocab = load_vocabulary(cfg)
    terms = vocab.all_key_terms()
    assert "O.R.O.S." in terms
    assert "NOMOS" in terms
    assert "SPECTOR" in terms
    assert "CustomProj" in terms
    assert "MeuProjetoX" in terms

    prompt = vocab.build_initial_prompt()
    assert "NOMOS" in prompt and "SPECTOR" in prompt and "MeuProjetoX" in prompt
    hotwords = vocab.build_hotwords()
    assert "NOMOS" in hotwords and "SPECTOR" in hotwords
    # Collision-prone tokens remain excluded from Whisper hotwords
    assert ".cache" not in hotwords.split()
    assert "agy" not in hotwords.split()
    assert "py" not in hotwords.split()


def test_conservative_post_corrector_never_invents_words_or_corrupts_prose():
    cfg = ConfigManager(legacy_json_path=None)
    cfg.load()
    vocab = load_vocabulary(cfg)
    corrector = ConservativePostCorrector(vocab, conservative=True)

    # Normal PT-BR phrases remain untouched
    for phrase in (
        "Eu quero pagar a conta de luz hoje.",
        "Os nomes dos projetos estão na lista.",
        "Vou abrir o espectro de cores no editor.",
    ):
        res = corrector.process(phrase)
        assert res.corrected_text == phrase
        assert res.edits == []

    # Unambiguous technical phonetic aliases are fixed conservatively
    res_tech = corrector.process(
        "Horos, verifique os projetos nomus e espéctor usando pteste no hiperland."
    )
    assert "OROS" in res_tech.corrected_text
    assert "NOMOS" in res_tech.corrected_text
    assert "SPECTOR" in res_tech.corrected_text
    assert "pytest" in res_tech.corrected_text
    assert "Hyprland" in res_tech.corrected_text

    # Guard blocks any non-conservative alias rule that tries to expand/invent words
    bad_vocab = SpeechVocabulary(
        phonetic_aliases={"palavra inventada extra longa": ("teste",)},
    )
    strict_corr = ConservativePostCorrector(bad_vocab, conservative=True)
    guarded = strict_corr.process("Execute este teste agora.")
    assert guarded.conservative_guard_triggered is True
    assert guarded.corrected_text == "Execute este teste agora."

    # Ambient YouTube/Whisper hallucinations are filtered cleanly
    assert corrector.process("Obrigado por assistir!").hallucination_filtered is True
    assert corrector.process("E aí? E aí? E aí?").corrected_text == ""


def test_confidence_gate_and_pipeline_flow_with_sensitive_commands():
    cfg = ConfigManager(legacy_json_path=None)
    cfg.load()

    def _factory(model_size, device, compute_type, threads, strict_offline):
        def _run(_audio, _kw):
            return (
                [
                    _FakeSeg(
                        text="apagar a pasta ponto queix agora",
                        avg_logprob=-1.05,
                        no_speech_prob=0.55,
                    )
                ],
                _FakeInfo(),
            )

        return _FakeWhisperModel(_run)

    pipeline = SpeechPipeline(
        cfg,
        engine=FasterWhisperEngine(cfg, model_factory=_factory),
    )
    low_res = pipeline.transcribe(_tone_wav())
    assert low_res.ok is True
    assert low_res.text == "apagar a pasta .cache agora"
    assert low_res.requires_confirmation is True
    assert low_res.confidence < 0.65
    assert low_res.confirmation_prompt is not None
    assert ".cache" in low_res.confirmation_prompt

    # High-confidence query proceeds automatically without confirmation
    def _high_factory(model_size, device, compute_type, threads, strict_offline):
        return _FakeWhisperModel(
            lambda _a, _k: ([_FakeSeg(text="OROS, qual o status do NOMOS?", avg_logprob=-0.18, no_speech_prob=0.02)], _FakeInfo())
        )

    pipeline_ok = SpeechPipeline(
        cfg,
        engine=FasterWhisperEngine(cfg, model_factory=_high_factory),
    )
    ok_res = pipeline_ok.transcribe(_tone_wav())
    assert ok_res.ok is True
    assert ok_res.requires_confirmation is False
    assert ok_res.confidence >= 0.80


def test_vram_coordination_preserves_primary_llm_availability():
    cfg = ConfigManager(legacy_json_path=None)
    cfg.load()
    stub_llm = _StubLLMProvider()
    runtime = InferenceRuntime(
        stub_llm,
        DefaultModelRouter(cfg),
        providers={"local": stub_llm},
    )
    runtime.infer(
        ModelRequest(
            messages=[ModelMessage(role="user", content="Olá")],
            profile=ModelProfile.GENERAL,
        )
    )
    assert runtime.active_state()[0] == "qwen2.5:3b"

    # 1. Default cpu/int8 keeps resident LLM untouched
    coord_cpu = SpeechVramCoordinator(
        cfg,
        inference_runtime=runtime,
        vram_probe=lambda: 1500,
        cuda_probe=lambda: True,
    )
    plan_cpu = coord_cpu.plan()
    assert plan_cpu.selected_device == "cpu"
    assert plan_cpu.selected_compute_type == "int8"
    assert plan_cpu.estimated_vram_mb == 0
    assert stub_llm.unloaded == []

    # 2. Requesting auto GPU with active exclusive LLM & tight VRAM falls back to CPU to preserve LLM
    plan_tight = coord_cpu.plan(requested_device="auto", allow_llm_unload=False)
    assert plan_tight.selected_device == "cpu"
    assert plan_tight.llm_unloaded is False
    assert stub_llm.unloaded == []

    # 3. With explicit allow_llm_unload=True and CUDA ready + sufficient headroom after unload, GPU is unlocked
    free_readings = iter([900, 3200])
    coord_unload = SpeechVramCoordinator(
        cfg,
        inference_runtime=runtime,
        vram_probe=lambda: next(free_readings, 3200),
        cuda_probe=lambda: True,
    )
    plan_unload = coord_unload.plan(requested_device="auto", allow_llm_unload=True)
    assert plan_unload.llm_unloaded is True
    assert plan_unload.selected_device == "cuda"
    assert stub_llm.unloaded == ["qwen2.5:3b"]


def test_strict_offline_failure_concurrency_metrics_and_bootstrap(tmp_path: Path):
    cfg = ConfigManager(legacy_json_path=None)
    cfg.load()
    cfg.update({"system": {"offline_mode": "strict"}})

    def _failing_strict_factory(model_size, device, compute_type, threads, strict_offline):
        assert strict_offline is True
        raise FileNotFoundError("Snapshot local ausente em strict offline mode")

    offline_pipe = SpeechPipeline(
        cfg,
        engine=FasterWhisperEngine(cfg, model_factory=_failing_strict_factory),
    )
    fail_res = offline_pipe.transcribe(_tone_wav())
    assert fail_res.ok is False
    assert "Snapshot local ausente" in (fail_res.error or "")

    # Thread-safe concurrent transcription calls through SpeechPipeline
    cfg.update({"system": {"offline_mode": "hybrid"}})

    def _conc_factory(model_size, device, compute_type, threads, strict_offline):
        def _run(_audio, _kw):
            time.sleep(0.01)
            return ([_FakeSeg(text="Abrir SPECTOR e NOMOS no terminal")], _FakeInfo())

        return _FakeWhisperModel(_run)

    conc_pipe = SpeechPipeline(
        cfg,
        engine=FasterWhisperEngine(cfg, model_factory=_conc_factory),
    )
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: conc_pipe.transcribe(_tone_wav()), range(8)))
    assert all(r.ok and "SPECTOR" in r.text and r.model == cfg.get().speech.default_model for r in results)

    # Metrics helpers accuracy
    assert compute_wer("OROS rode pytest no NOMOS", "OROS rode pytest no NOMOS") == 0.0
    assert compute_wer("OROS rode pytest", "OROS rode pteste") > 0.0
    assert compute_cer("NOMOS", "NOMOS") == 0.0
    matched, expected, recall = compute_key_term_recall(
        "OROS integre NOMOS e SPECTOR", "OROS integre NOMOS e espector", ["OROS", "NOMOS", "SPECTOR"]
    )
    assert matched == 2 and expected == 3 and recall < 1.0
    icr = compute_incorrect_correction_rate(
        [
            ("Eu quero pagar a conta", "Eu quero pagar a conta", "Eu quero pagar a conta"),
            ("Verifique NOMOS", "Verifique nomus", "Verifique NOMOS"),
        ]
    )
    assert icr["incorrect_corrections"] == 0
    assert icr["incorrect_correction_rate"] == 0.0

    # OrosApplication bootstrap exposes SpeechPipeline lazily without crashing or loading model eagerly
    app = create_application(
        db_path=tmp_path / "oros.sqlite3",
        log_dir=tmp_path / "logs",
        legacy_json_path=None,
        recover_on_start=False,
    )
    try:
        assert app.speech_pipeline is not None
        st = app.speech_pipeline.status()
        assert st["default_model"] == "base"
        assert st["loaded"] is False
    finally:
        app.stop()


def test_legacy_transcription_uses_modular_pipeline(monkeypatch):
    cfg = ConfigManager(legacy_json_path=None)
    cfg.load()
    model = _FakeWhisperModel(
        lambda _a, _k: ([_FakeSeg(text="apagar pasta .cache", avg_logprob=-1.05, no_speech_prob=0.55)], _FakeInfo())
    )
    pipeline = SpeechPipeline(cfg, engine=FasterWhisperEngine(cfg, model_factory=lambda *_: model))
    monkeypatch.setattr(voice_mod, "load_voice_config", lambda: {"asr_engine": "faster-whisper", "stt_model": "base"})
    monkeypatch.setattr(voice_mod, "_get_speech_pipeline", lambda: pipeline)
    result = voice_mod.transcribe_audio(_tone_wav(), mime_type="audio/wav")
    assert result["ok"] is True
    assert result["requires_confirmation"] is True
    assert result["text"] == "apagar pasta .cache"
    assert model.calls[0]["vad_filter"] is True
    assert model.calls[0]["initial_prompt"] == "Conversa em português do Brasil."


def test_wake_daemon_holds_uncertain_command(monkeypatch):
    daemon = wake_mod.WakeDaemon.__new__(wake_mod.WakeDaemon)
    daemon._active_until = 0.0
    handled = []
    spoken = []
    monkeypatch.setattr(wake_mod, "is_ui_voice_active", lambda: False)
    monkeypatch.setattr(wake_mod, "transcribe_audio", lambda *_a, **_kw: {
        "ok": True, "empty": False, "text": "OROS apague a pasta .cache",
        "requires_confirmation": True, "confirmation_prompt": "Confirme o comando.",
    })
    monkeypatch.setattr(wake_mod, "notify_desktop", lambda *_a, **_kw: None)
    daemon._speak = lambda message: spoken.append(message)
    daemon._handle_command = lambda command: handled.append(command)
    daemon._process_utterance(b"\x01\x02" * 16000)
    assert handled == []
    assert spoken == ["Confirme o comando."]


def test_wake_daemon_ignores_uncertain_ambient_speech_without_wake_word(monkeypatch):
    daemon = wake_mod.WakeDaemon.__new__(wake_mod.WakeDaemon)
    daemon._active_until = 0.0
    notified = []
    handled = []
    spoken = []
    monkeypatch.setattr(wake_mod, "is_ui_voice_active", lambda: False)
    monkeypatch.setattr(wake_mod, "transcribe_audio", lambda *_a, **_kw: {
        "ok": True, "empty": False, "text": "a gente precisa revisar o orçamento hoje",
        "requires_confirmation": True, "confirmation_prompt": "Confirme o comando.",
    })
    monkeypatch.setattr(wake_mod, "notify_desktop", lambda *a, **kw: notified.append((a, kw)))
    daemon._speak = lambda message, **_kw: spoken.append(message)
    daemon._handle_command = lambda command: handled.append(command)
    daemon._process_utterance(b"\x01\x02" * 16000)
    assert notified == []
    assert spoken == []
    assert handled == []
    assert daemon._active_until == 0.0


def test_wake_daemon_accepts_low_confidence_bare_wake_word(monkeypatch):
    daemon = wake_mod.WakeDaemon.__new__(wake_mod.WakeDaemon)
    daemon._active_until = 0.0
    daemon._last_reply = ""
    daemon._wake_chime = b""
    notified = []
    handled = []
    spoken = []
    monkeypatch.setattr(wake_mod, "is_ui_voice_active", lambda: False)
    monkeypatch.setattr(wake_mod, "transcribe_audio", lambda *_a, **_kw: {
        "ok": True, "empty": False, "text": "OROS",
        "requires_confirmation": True, "confirmation_prompt": "Confirme o comando.",
    })
    monkeypatch.setattr(wake_mod, "notify_desktop", lambda *a, **kw: notified.append((a, kw)))
    monkeypatch.setattr(wake_mod, "write_wake_status", lambda *_a, **_kw: None)
    monkeypatch.setattr(wake_mod, "play_audio_bytes", lambda *_a, **_kw: True)
    daemon._speak = lambda message, **_kw: spoken.append(message)
    daemon._handle_command = lambda command: handled.append(command)
    daemon._drain_recorder_buffer = lambda **_kw: None
    daemon._process_utterance(b"\x01\x02" * 16000)
    assert notified
    assert spoken == []
    assert handled == []
    assert daemon._active_until > 0.0


def test_wake_daemon_does_not_open_followup_window_when_disabled(monkeypatch):
    daemon = wake_mod.WakeDaemon.__new__(wake_mod.WakeDaemon)
    daemon._active_until = 0.0
    daemon._followup_seconds = 0.0
    daemon._last_heard = ""
    daemon._last_reply = ""
    daemon._last_reply_at = 0.0
    daemon._conversation_id = None
    daemon._wake_chime = b""
    daemon._ack_chime = b""
    spoken = []
    orchestrated = []

    monkeypatch.setattr(wake_mod, "is_ui_voice_active", lambda: False)
    monkeypatch.setattr(wake_mod, "write_wake_status", lambda *_a, **_kw: None)
    monkeypatch.setattr(wake_mod, "notify_desktop", lambda *_a, **_kw: None)
    monkeypatch.setattr(wake_mod, "play_audio_bytes", lambda *_a, **_kw: True)
    monkeypatch.setattr(wake_mod, "_load_recent_voice_history", lambda _cid: [])
    monkeypatch.setattr(wake_mod, "_save_voice_turn", lambda *_a, **_kw: None)
    monkeypatch.setattr(
        wake_mod,
        "run_orchestrator",
        lambda cmd, **_kw: orchestrated.append(cmd) or {"answer": "São 17 horas, Senhor."},
    )
    daemon._speak = lambda message, **_kw: spoken.append(message)

    transcripts = iter([
        {"ok": True, "empty": False, "text": "OROS, que horas são?", "requires_confirmation": False},
        {"ok": True, "empty": False, "text": "que dia é hoje?", "requires_confirmation": False},
    ])
    monkeypatch.setattr(wake_mod, "transcribe_audio", lambda *_a, **_kw: next(transcripts))

    daemon._process_utterance(b"\x01\x02" * 16000)
    assert daemon._active_until == 0.0
    assert orchestrated == ["que horas são?"]

    daemon._process_utterance(b"\x01\x02" * 16000)
    assert orchestrated == ["que horas são?"]
    assert spoken == ["São 17 horas, Senhor."]


def test_extract_wake_command_anchors_wake_word_and_rejects_false_positives():
    assert wake_mod.extract_wake_command("OROS, liste os arquivos") == (True, "liste os arquivos")
    assert wake_mod.extract_wake_command("Olá, OROS, tudo bem?") == (True, "tudo bem?")
    assert wake_mod.extract_wake_command("Ei horóis, que horas são?") == (True, "que horas são?")
    assert wake_mod.extract_wake_command("OROS") == (True, "")

    assert wake_mod.extract_wake_command("paguei 50 euros") == (False, "paguei 50 euros")
    assert wake_mod.extract_wake_command("carta de ouros") == (False, "carta de ouros")
    assert wake_mod.extract_wake_command("eu falei sobre o OROS ontem") == (False, "eu falei sobre o OROS ontem")
