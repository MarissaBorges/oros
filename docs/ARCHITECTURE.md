# OROS Architecture

## 1. Architectural Principle

OROS owns the user-facing experience, voice pipeline, local resource integration, and personalization. **OpenJarvis** (`vendor/OpenJarvis/src`) supplies the core agent, engine, tool, event bus, and voice backend primitives.

```text
User (Web UI / Always-On PipeWire Wake Daemon)
  -> Django HTTP API (backend/views.py) + SSE Stream
  -> OROS Orchestrator (backend/orchestrator.py)
     -> OpenJarvis OrchestratorAgent + OllamaEngine (qwen2.5:3b CUDA, num_ctx=4096)
     -> Dynamic Tool Router (0 tools for casual chat, targeted tools for actions)
     -> Autonomous Learning Memory (backend/memory.py: SQLite FTS5 + Markdown)
     -> Antigravity CLI Delegation (backend/coder.py: headless `agy`)
     -> Vault, Desktop/Hyprland, Shell/Guardian, Sentinel, Web Search
  -> Voice Pipeline (backend/voice.py)
     -> STT: OpenJarvis FasterWhisperBackend (local CPU int8)
     -> TTS: Edge Multilingual HD | Local Piper ONNX | OpenJarvis ElevenLabsTTSBackend
  -> Real-Time Web Audio FFT -> Synaptic Core SVG (frontend/oros-core.svg)
```

## 2. Backend Modules

- **`backend/openjarvis_bridge.py`**: Imports vendored `vendor/OpenJarvis/src` (`OllamaEngine`, `OrchestratorAgent`, `BaseTool`, `EventBus`, `FasterWhisperBackend`, `ElevenLabsTTSBackend`) and exposes runtime health checks.
- **`backend/orchestrator.py`**:
  - Builds a calibrated XML System Prompt (`<persona>`, `<contexto>`, `<regras_criticas>`, `<regras_de_conhecimento>`, `<exemplos_de_tom>`, `<modo_voz>`) instructing OROS to always address the user as **"Senhor"**, infer true intent even with voice typos, and never echo questions or deny access to available tools.
  - Performs fast read-only live grounding (`_gather_live_grounding`, <40ms) injecting real Arch Sentinel health, Guardian pending approvals, cached `/home/borges/dev` projects, active Hyprland windows, and SQLite FTS5 learned memory directly into `<dados_reais_ao_vivo>` and `<memoria_aprendida>` so 3B/4B local models respond accurately in a single turn.
  - Runs dynamic tool routing (`select_tools_for_query`) and injects active `<ferramentas_disponiveis>` per turn.
  - Tunes Ollama generation (`num_ctx=4096`, `temperature=0.18` with action tools / `0.32` conversational, sanitized short-term history) to stay 100% resident in 4 GB VRAM.
  - Streams live progress events (`step`, `tool_start`, `tool_done`, `done`) over SSE without exposing internal model-banner clutter.
- **`backend/memory.py`**: Zero-dependency SQLite FTS5 (`porter unicode61` + BM25) backed by human-readable Markdown notes in `data/learned_memory/` and indexed in `data/learned-memory.sqlite3`. Exposed to the agent via `memory_search` and `save_learning`.
- **`backend/coder.py`**: Headless wrapper around Antigravity CLI (`agy`) with project directory allowlisting (`/home/borges/dev`), JSON output parsing, and asynchronous job tracking.
- **`backend/voice.py`**:
  - **STT**: Local OpenJarvis `FasterWhisperBackend` upgraded to `faster-whisper` **`small`** (`int8`, CPU) with Silero `vad_filter=True`, `condition_on_previous_text=False`, `beam_size=5`, `temperature=0.0`, PT-BR `initial_prompt`, low-confidence segment filtering, and `clean_transcript()` anti-loop + phonetic normalizer.
  - **TTS (3 Engines)**:
    1. *Edge Multilingual HD* (default `en-US-AndrewMultilingualNeural`, plus Brian, William, Remy, Ava, Emma, Thalita, Antonio, Francisca).
    2. *Local Offline Piper ONNX* (`data/voices/pt_BR-{cadu,faber,jeff}-medium.onnx`, 100% offline WAV synthesis via `piper`).
    3. *ElevenLabs Studio* via OpenJarvis `ElevenLabsTTSBackend` (API key persisted at `~/.openjarvis/elevenlabs.key`, `chmod 600`).
  - Shared voice configuration persisted in `data/voice-settings.json` so both Web UI and the system wake daemon use the same voice.
- **`backend/wake_daemon.py`**: Always-on PipeWire listener (`pw-record --raw`, 16 kHz mono PCM) with adaptive median noise-floor calibration, fuzzy wake-word detection ("OROS" and phonetic variants), chime generation, local STT, orchestrator call, and playback via `mpv --ao=pipewire,pulse` / `pw-play`.
- **`backend/vault.py`**: Path-safe Obsidian vault operations under `/home/borges/minha-mente` with `.trash` soft-delete.
- **`backend/desktop.py`**: Hyprland window discovery/focus (`hyprctl`), Wayland screenshots (`grim`), clipboard context, and War Room layout.
- **`backend/shell.py`**: Allowlisted working directories, bounded timeouts, destructive command denylist, and Guardian approval workflow.
- **`backend/rag.py`**: Ollama model discovery (skipping embedding-only models) and local knowledge indexing.
- **`backend/views.py`**: REST + SSE endpoints for chat, history, voice, coding, vault, projects, desktop, sentinel, and approvals.
- **`backend/settings.py`**: Django configuration with `TIME_ZONE = "America/Sao_Paulo"`.

## 3. Frontend Architecture

- **`frontend/index.html`**: Single-page desktop shell containing Home, Chat (normal + immersive), Vault, Projects, Desktop, Guardian, and Settings (Customization Studio + Voice Studio).
- **`frontend/oros-core.svg`**: Standalone interactive 3D-projected SVG Synaptic Core + 4-ring Gyroscopic Astrolabe. Receives `OROS_COGNITIVE_STATE`, `OROS_AUDIO_LEVEL` (60 FPS Web Audio RMS + low/mid/high bands), `OROS_PING`, and `OROS_PAUSE`; emits `OROS_CORE_CLICK` on clean clicks.
- **`frontend/js/app.js`**: Application controller, SSE client, cross-browser MediaRecorder + Adaptive VAD capture, `ttsPlayer` Web Audio `AnalyserNode` FFT streamer, and state persistence.
- **`frontend/js/studio-themes.js`**: 12 color themes with dynamic CSS variable injection and dark/light `data-color-mode` support.
- **`frontend/js/studio-backgrounds.js`**: 10 interactive Canvas 2D background engines + minimal mode.
- **`frontend/js/studio-boots.js`**: 10 Canvas boot animations + instant mode.
- **`frontend/css/style.css`**: Tokenized layout, glass surfaces, cognitive state glow rules, centered immersive Core layout, and discreet `#immersive-dock`.

## 4. Background Services

- **`ollama.service`** (system unit): Serves locally installed models on `http://127.0.0.1:11434`.
- **`oros-server.service`** (`systemd --user`): Serves Django backend and static frontend on `http://127.0.0.1:8000` (with `OROS_WHISPER_MODEL=small`).
- **`oros-wake.service`** (`systemd --user`): Runs `backend/wake_daemon.py` continuously against the active PipeWire audio session.

## 5. Trust Boundaries

1. File access is restricted to configured project (`/home/borges/dev`) and vault (`/home/borges/minha-mente`) roots.
2. Shell commands enforce working-directory allowlists, timeouts, and destructive-pattern denylists; sensitive actions queue in Guardian approvals.
3. API keys (`~/.openjarvis/elevenlabs.key`) remain outside source control with `0600` permissions.
4. Destructive vault actions move notes to `.trash` rather than unlinking immediately.
