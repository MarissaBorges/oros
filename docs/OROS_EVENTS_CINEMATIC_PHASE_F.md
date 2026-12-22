# OROS Events Cinematic — Phase F Report: Real-time Intelligence & Operational Awareness

**Status:** Phase F backend providers, contracts, per-module floating `Eventos` launcher, and F5 Phase E residual consolidation implemented and verified (`126 passed`). Visual/cinematic prototype integration (Phase G) has **not** started. Real MPRIS/PipeWire session validation remains pending local physical session access (Tailscale access in effect).

---

## Floating `Eventos` Button (Per-Module Execution Without Blackout)

- Added `EventRunner.run_single_module(module_id, config)` (`backend/events/event_runner.py`) and `POST /api/events/modules/<module_id>/run` (`backend/views.py`, `backend/urls.py`).
- Updated `frontend/js/event-presentation.js` and `frontend/css/event-presentation.css` so the floating `Eventos` button lists all registered modules and executes each module individually inside the modal without invoking `PresentationWindow` or deactivating secondary monitors (temporary UI until voice-only event activation replaces it).

---

## Source Matrix & Limitations

| Module | Real Sources | Contracts / Endpoints | Limitations & Unverified Items |
| --- | --- | --- | --- |
| **Music — Harmonic Universe** | MPRIS2 via `playerctl`/`busctl` (`MprisMediaBridge`); PipeWire playback stream + `numpy` 4096-sample Hann FFT (`MusicStreamSession`, `compute_spectrum_frame`) | `EventRunner` (`music` module), `ExecutionGateway` (`music_control`, `PermissionLevel.P1`), `GET /api/events/music/status` | Physical D-Bus/PipeWire session not exercised (Tailscale/sandbox); `isolation_unavailable` reported explicitly without silent mic or global-monitor fallback. |
| **Cortex — Living Mind** | Read-only projection over `tasks`, `execution_logs`, `EventBus` (`CortexProjectionService`) | `EventRunner` (`cortex` module), `GET /api/events/cortex/snapshot` | Read-only; never invents causal edges or executes tools/approvals. |
| **Phase E Residual (F5)** | `project_intelligence.py` checkpoint classification | `valid`, `age_exceeded`, `state_divergent`, `unverified`, `absent` | Age >= 48h alone no longer marks a checkpoint invalid without distinguishing divergence. |

---

## Lifecycle, Buffering & Efficiency

- `MusicStreamSession`: starts only on first `subscribe()`, shares 1 capture per source, caps metadata at `<= 1 Hz` and spectrum at `<= 30 Hz`, uses a bounded `deque(maxlen=4)` (drop-oldest on slow consumers), stores zero raw audio, and releases resources on final `unsubscribe()` / `stop()`.
- `CortexProjectionService`: bounded (`max_operations=60`, `max_events=80`), assigns monotonic `revision`, detects gaps (`resync_required: true`), ignores duplicates and out-of-order events, redacts secrets/tokens, and adds `0` LLM calls.

---

## Verification Evidence

- `DJANGO_SECRET_KEY=phase_f_verify timeout -k 10s -s INT 180s .venv/bin/python -m pytest tests/events/ tests/integrations/ tests/contracts/test_integrations.py -q --tb=short -o faulthandler_timeout=30`: **126 passed in 12s** (includes all 5 new test suites in `tests/events/test_cinematic_phase_f.py` + Phases B/C/D/E/EVT-03).
- `node tests/frontend/test_event_presentation.mjs`: **7 passed**.
- `node --check frontend/js/event-presentation.js` and `git diff --check`: **exit 0**.

## Remaining / Unverified

- Physical MPRIS2 + PipeWire stream isolation and CPU/RAM measurement on the local desktop session (Tailscale/sandbox limitation).
- Phase D real Google OAuth consent and live Open-Meteo call remain open.
- Phase G (visual integration of prototypes) has not started.
