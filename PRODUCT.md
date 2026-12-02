# OROS: Product Specification

> Register: `product` (local-first desktop command deck and voice assistant)

## 1. Purpose

OROS is a personal, local-first JARVIS-style assistant built for Arch Linux (Hyprland + PipeWire) that combines an ultra-fast local orchestrator (`qwen2.5:3b` via Ollama CUDA + vendored OpenJarvis) with deep coding delegation through the Antigravity CLI (`agy`).

Instead of forcing a small local model to know everything, OROS uses a three-layer architecture:
1. **Local Orchestrator (Fast Router)**: Handles voice conversation, intent routing, and Python tool calls in 1 to 3 seconds inside 4 GB VRAM.
2. **CLI Coding Muscle**: Delegates complex code generation, debugging, and refactoring to Antigravity CLI (`agy`) in headless mode.
3. **Autonomous Learning Memory**: Persists newly researched answers to Markdown and SQLite FTS5 (`data/learned_memory/` + `data/learned-memory.sqlite3`) so OROS remembers them on future queries.

## 2. Persona & User Address

- **Identity**: OROS, a British-butler-inspired personal AI. Direct, competent, concise, with subtle dry wit.
- **Address Rule**: OROS **always** addresses the user as **"Senhor"** (never personal names).
- **Voice Discipline**: Maximum 1 to 2 short spoken sentences in voice mode. Technical precision in tool arguments always overrides humor.
- **Honesty & Learning Loop**: When OROS does not know an answer, it searches local memory (`memory_search`), then the web (`web_search`), and persists the distilled result with `save_learning`.

## 3. Core Capabilities

| Capability | Description | Entry Point |
| :--- | :--- | :--- |
| **Immersive Voice** | Cross-browser local STT (Faster-Whisper) + Adaptive VAD + 3-engine Neural/Offline TTS, with real-time Web Audio FFT sync on the centered Core | Click the Core, press `Alt+V`, or say **"OROS"** anywhere on the OS |
| **Always-On Wake Word** | System-wide PipeWire daemon listening for "OROS" even when the browser is closed | `oros-wake.service` (`systemd --user`) |
| **Antigravity Coding** | Delegates software engineering tasks to `agy` CLI with live job tracking | Tool `code_with_antigravity` / `/api/code/agy` |
| **Obsidian Vault** | Browse, edit, search, and create notes inside `/home/borges/minha-mente` with `.trash` safety | Vault view / `vault_read_or_search` |
| **Desktop & Sentinel** | Hyprland window discovery/focus, Wayland screenshots, Arch Linux disk/package health, War Room setup | Desktop view / `desktop_context` / `system_health` |
| **Guardian Approvals** | Allowlisted shell execution with destructive-command blocking and human approval queue | Guardian view / `/api/approvals` |
| **Customization Studio** | Full visual personalization: 12 themes, 10 interactive Canvas backgrounds, 10 boot sequences, accent, font, radius, intensity, and voice engine picker | Settings view (`Studio`) |

## 4. Target Environment

- **OS & Compositor**: Arch Linux + Hyprland (Wayland)
- **Audio**: PipeWire (Bluetooth headset sink + internal mic with adaptive noise floor calibration)
- **GPU**: NVIDIA GeForce GTX 1650 (4 GB VRAM, Ollama CUDA, `num_ctx = 4096`)
- **Primary Browser**: Zen Browser / Firefox (all voice capture and playback are 100% browser-agnostic, with zero Chrome-only Web Speech API dependency)
