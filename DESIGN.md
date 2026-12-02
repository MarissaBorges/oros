# OROS: Design & Interaction System

## 1. Design Philosophy

OROS follows a **quiet instrument** philosophy inspired by aerospace telemetry and precision audio hardware:
- **Zero visual clutter on the primary stage**: No oversized circular microphone buttons covering the canvas, and no loud internal debug strings (such as "Modelo local ativo") flashing across the hero or immersive voice view.
- **Restraint by default**: Controls fade into low-contrast surfaces until hovered or focused. Status feedback communicates through color, light, and physics rather than stacked badges.
- **Centered presence**: In immersive voice mode, the OROS Synaptic-Orbital Core (`oros-core.svg`) is dead-centered (`left: 50%; top: 50%`) and scaled generously (`min(92vmin, 960px)`), turning the Core itself into the primary interactive touchpoint.

## 2. Cognitive State Color System

Theme accents style only the `idle` state and UI chrome. Active cognitive states **always** maintain four unambiguous hues across both the SVG Core and surrounding glow accents:

| State | Primary Hex | RGB | Meaning |
| :--- | :--- | :--- | :--- |
| `idle` | Theme `--accent` | `var(--accent-rgb)` | Ready and standing by |
| `listening` | `#00ffaa` | `0, 255, 170` | Actively capturing the user's voice |
| `processing` | `#ffaa00` | `255, 170, 0` | Orchestrating LLM, tools, or CLI agent |
| `speaking` | `#b84dff` | `184, 77, 255` | Outputting real-time synthesized speech |

## 3. Real-Time Web Audio FFT Synchronization

To eliminate artificial out-of-sync pulsing during speech, `oros-core.svg` is driven directly by real audio energy:

1. **TTS Speech Output (`frontend/js/app.js`)**:
   - The shared `ttsPlayer` (`HTMLAudioElement`) connects through `AudioContext.createMediaElementSource` into an `AnalyserNode` (`fftSize = 256`, `smoothingTimeConstant = 0.42`) before routing to `audioContext.destination`.
   - When `ttsPlayer.onplay` fires, the Core switches to `speaking` and a 60 FPS `requestAnimationFrame` loop computes:
     - Time-domain RMS amplitude normalized to `[0, 1]`
     - Vocal frequency bands: `low` (chest/fundamental), `mid` (formants), and `high` (sibilants)
   - Values stream into `oros-core.svg` via `postMessage({ type: "OROS_AUDIO_LEVEL", active, level, low, mid, high })`.
2. **Microphone Input**:
   - During `listening`, the Adaptive VAD `AnalyserNode` streams the user's real microphone RMS and frequency bands through the same `OROS_AUDIO_LEVEL` channel.
3. **Physics Envelope (`frontend/oros-core.svg`)**:
   - Fast syllable attack (`lerp 0.48`) and crisp pause decay (`lerp 0.24`).
   - When real audio drops to silence (`active = false` or `level < 0.015`), `audioWave` cleanly settles to `0` with zero fake sinusoidal oscillation.
   - Vocal peaks (`audioWave > 0.42`) spawn synaptic bridges from peripheral nodes to the gyroscope rings.

## 4. Layout & Surface Rules

### Mission Control Dashboard (Home — 3 Columns, Artemis-7 Inspired)
- **Hero Banner**: Clean greeting (`Boa noite, Senhor.`), active theme pack badge, quick command input bar, and direct CTAs (`Câmara OROS`, `Antigravity`, `20 Temas`, `Nota do dia`).
- **Left Column**: Real-time `SYSTEM STATUS` KPI grid with directional severity blooms (`Alertas & Pendências`, `Notas no Cortex`, `Disco Raiz (/)`, `Projetos em /dev`) + `Pipeline de Projetos` + `SINCRONIZAR TELEMETRIA` action.
- **Center Column**: `OROS-PRIME` card with live radial readiness SVG ring, live session uptime clock, 4 subsystem cards (`Core`, `Voice`, `Wake`, `Code`), interactive multi-line SVG spline telemetry chart (`OrosTelemetryChart`), and proactive violet `AI SUGGESTION` card.
- **Right Column**: Dedicated mini `Núcleo OROS` chamber with `Órbita | Estados | Vault` tabs, interactive 3D core, 4 tactile cognitive state buttons, `EXPANDIR CÂMARA OROS` button, and a quick AI prompt + `EXECUTAR BRIEFING DO DIA` card.

### Dedicated OROS Core Chamber (`#view-core`)
- Full-stage space dedicated to OROS's live 3D synaptic-orbital representation (`#chamber-oros-core`), synchronized with real-time Web Audio FFT voice vibrations.
- Top floating HUD with live telemetry (`Sinapses`, `Alinhamento`, `Ressonância Hz`), audio toggle, and **Modo Zen** (collapses the right `Stream Neural` drawer and expands the centered Core to `min(90vmin, 920px)`).
- Bottom floating dock with cognitive state buttons (`1` to `4`), compact voice/prompt bar, and `PING` (`Space`).

### Immersive Voice Mode (`body.chat-immersive`)
- **Canvas**: Full-viewport (`100vw x 100vh`) with rail, sidebar, topbar, composer, and voice console hidden (`display: none !important`).
- **Core**: Fixed dead-center (`left: 50%; top: 50%; transform: translate(-50%, -50%)`), `width: min(92vmin, 960px)`, `z-index: 10`. Clean clicks (`dragDistance < 6px`) emit `OROS_CORE_CLICK` to toggle voice capture; dragging rotates the 3D sphere with inertia.
- **Live Caption (`#chat-live-caption`)**: Subtle translucent bar positioned at `bottom: 74px`, `z-index: 25`, showing the current spoken transcript or response.
- **Discreet Dock (`#immersive-dock`)**: Single 40px translucent pill centered at `bottom: 20px`, `z-index: 40`, resting at `opacity: 0.46` and brightening to `1.0` on hover/focus.

## 5. Unified Customization Studio

Located inside Settings (`#view-settings`), powered by four modular frontend libraries:
- `frontend/js/studio-themes.js`: **20 curated theme packs** (categorized into Futuristic, Modern & Catppuccin, Minimal & Light, Monochrome & Brutal), **7 font pairings**, **4 border geometries**, **4 motion physics presets**, and **5 notification styles**, plus full JSON preset Export/Import.
- `frontend/js/studio-backgrounds.js`: **16 interactive Canvas 2D modes** (including `orbital-blueprint`, `cyber-horizon`, `swiss-dots`, `brutalist-grid`, `aurora-plasma`, plus 10 procedural engines and Minimal mode) with speed, intensity, custom wallpaper, and **Admire Mode**.
- `frontend/js/studio-boots.js`: **14 startup sequences** (including `artemis-telemetry`, `monolith-slice`, and `brutalist-bios`).
- `frontend/js/studio-effects.js`: Procedural Web Audio micro-sound engine (`OrosSoundEngine`), delegated mouse-tracking spotlight glow (`initOrosSpotlight`), interactive SVG telemetry spline chart (`renderOrosTelemetryChart`), 5-style notification renderer, and **Command Palette (`Ctrl+K`)**.

## 6. Motion & Accessibility

- Standard easing: `cubic-bezier(0.16, 1, 0.3, 1)` (fast exponential ease-out, 160ms to 380ms).
- Reduced motion: `@media (prefers-reduced-motion: reduce)` disables ambient CSS animations and collapses transition durations.
- Keyboard shortcuts: `Alt+V` (toggle immersive voice), `Alt+K` (focus command input), `Escape` (exit immersive/admire mode).
