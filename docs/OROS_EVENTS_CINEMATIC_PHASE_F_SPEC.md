# OROS Events Cinematic — Phase F Specification: Real-time Intelligence & Operational Awareness

Status: **Drafted & Approved for Phase F Implementation**  
Scope: F0–F6 (Music Media Bridge + PipeWire Spectral Analysis, Cortex Operational Awareness Projection, Shared Streaming/Snapshot Contracts, Lifecycle & F5 Phase E Residual Checkpoint Classification).  
Out of scope: Visual/cinematic prototype integration (Phase G), LLM-based classification, modifying `Cheguei` / `Bom dia` event sequences, or live Google OAuth consent.

---

## F0 — Audited Infrastructure & Constraints

| Subsystem | Existing OROS / System Capability | Status / Gaps for Phase F |
| --- | --- | --- |
| **MPRIS / D-Bus** | `playerctl` & `busctl` binaries available in host; no `dbus`/`dbus-next` Python wheel in `.venv` | Use structured `busctl`/`playerctl` subprocesses (`shell=False`, bounded timeout) with injectable transport for deterministic testing. |
| **PipeWire Audio** | `pw-record`, `pw-cli`, `pactl` binaries + `numpy` (`numpy.fft.rfft`) in `.venv`; `backend/speech/realtime/` handles mic/wake/TTS | Capture playback stream via `pw-record` targeted to selected player stream ID when isolated; never capture microphone; never silently fall back to global monitor without explicit config. |
| **EventBus & SSE** | `EventBus` (`backend/core/event_bus.py`), `/api/observability/events/stream` (`backend/views.py`) | Reuse `EventBus` (`music.*`, `cortex.*` events) and existing SSE stream; no separate WebSocket/event-sourcing engine. |
| **ExecutionGateway & Guardian** | `backend/security/execution_gateway.py` | Playback controls (`play`, `pause`, `play_pause`, `next`, `previous`, `seek`) routed through registered gateway actions (`PermissionLevel.P1`, or explicit authorization). |
| **Observability & Runtime** | `TaskSupervisor`, `ExecutionLogStore`, `EvidenceStore`, `TaskStore`, `FocusObjectiveStore`, `Knowledge` | Read-only Cortex projection normalizes existing operational states without inventing causal edges or leaking secrets. |

---

## F1 — Music / Harmonic Universe (`backend/integrations/music_mpris.py`)

### F1.1 — Media Bridge
- Lists MPRIS2 players (`org.mpris.MediaPlayer2.*`), distinguishing `available` players from `playing` players.
- Deterministic selection policy: explicit `selected_player` if present → first `Playing` player (sorted alphabetically) → first `Paused` player → first available player.
- Normalized metadata: `player_id`, `track_id`, `title`, `artist`, `album`, `art_url`, `duration_us`, `position_us`, `playback_status` (`Playing` | `Paused` | `Stopped` | `Unknown`), `capabilities` (`can_play`, `can_pause`, `can_go_next`, `can_go_previous`, `can_seek`), `source`, `updated_at`.
- No scraping (Spotify/YouTube) or paid APIs.

### F1.2 — Playback Controls
- Registered on `ExecutionGateway` (`music_control`, `PermissionLevel.P1`) supporting `play`, `pause`, `play_pause`, `next`, `previous`, `seek` (bounded `position_us`), checking `capabilities` before invoking MPRIS. Never auto-starts playback during collection.

### F1.3 & F1.4 — PipeWire Spectral Analysis & Lifecycle
- Pure `numpy` FFT (`4096` samples default, Hann window) computing **6 bands** (`20-60`, `60-250`, `250-500`, `500-2000`, `2000-4000`, `4000-20000` Hz), normalized `bands`, `rms`, `peak`, `clipping`, and `beat_estimate` (explicitly marked `estimated: true`).
- Stream isolation: resolves PipeWire playback node for selected player; if unisolatable, reports `isolation_unavailable` and only uses global monitor when `allow_global_monitor=True` is explicitly configured. Never uses microphone.
- Demand-driven lifecycle: `MusicStreamSession` starts capture only when >= 1 subscriber is attached, shares 1 capture per source, enforces bounded drop-oldest ring buffer (`maxlen=4`), caps position updates at `<= 1 Hz` and spectrum at `<= 30 Hz`, stores **zero** raw audio, and releases subprocess/threads on last unsubscribe or `stop()`.

---

## F2 — Cortex / Living Mind (`backend/observability/cortex_projection.py`)

### F2.1 & F2.2 — Operational Projection & Symbolic Neural Model
- Read-only projection mapping existing OROS components/operations deterministically to 9 functional regions: `cognitive`, `executive`, `autonomous`, `memory`, `exploratory`, `project`, `guardian`, `sensory`, `neural_stem`, plus explicit `unknown` for unrecognized types (zero LLM classification).
- Distinguishes permanent `components` from transient `operations`, verified `structural_relations` from `observed_flows`, and preserves `correlation_id` / `trace_id`. Temporal proximity never creates causal edges.

### F2.3, F2.4 & F2.5 — States, Snapshots, Incremental Updates & Privacy
- Normalized states: `available`, `processing`, `delegating`, `awaiting_intervention`, `completed`, `failed`, `cancelled`, `unknown`, `stale` (retaining `original_state`). Disappearance never implies `completed`.
- `CortexProjectionService` builds bounded snapshots (`max_operations`, `max_events`), assigns monotonic `revision` integers, detects gaps/restarts (`resync_required: true`), handles duplicate/out-of-order events, filters by `user_id`/scope when provided, and redacts tokens/credentials/env vars/full prompts/message bodies/CLI logs. Strictly read-only (no tool execution or approval via Cortex).

---

## F3 — Shared Contracts & F4 — Lifecycle

- Register `music` and `cortex` in `EventRunner` (`PresentationPayload` v1 with `availability`, `data_completeness`, `data_schema_version=1`) without adding them to `Cheguei` or `Bom dia`.
- Add `/api/events/music/status`, `/api/events/cortex/snapshot`, and `/api/events/modules/<module_id>/run` (individual execution without secondary-monitor blackout).

---

## F5 — Phase E Residual Consolidation

- **Checkpoint classification (`project_intelligence.py`):** Replace 48h-only `outdated` rule with explicit evaluation distinguishing `valid`, `age_exceeded`, `state_divergent` (subsequent commits/tasks after checkpoint), `unverified`, and `absent`.
- **Shared snapshot concurrency:** Confirmed no nested `_shared_snapshot` calls and `RLock()` protection; add explicit regression test for concurrent `_shared_snapshot` deadlock prevention.
- **Newsletter persistence:** `NewsletterPresentationStore` reuses existing SQLite DB and never marks `presented` on `collected`/`selected`.
