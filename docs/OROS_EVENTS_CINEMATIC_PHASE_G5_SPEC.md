# OROS Events Cinematic — Phase G5 Specification: Harmonic Universe V1.2 & Cortex V1.1 Living Mind

Status: **Approved for Phase G5 Implementation**  
G1, G2, G3 & G4 Status: **A CONFIRMAR**  
Scope: G5.1–G5.5 (auditoria Phase F, transporte incremental real via SSE existente, `Music` V1.2 **sem Orbit**, `Cortex` V1.1 somente leitura, `ExecutionGateway` para controles de mídia, `SceneScope` cleanup e validação).  
Out of scope: Modificar `OROS_DESIGN_SPEC/*`, alterar `Cheguei`/`Bom dia`, reabrir Google OAuth / `standard_tier_not_confirmed`, capturar microfone/STT/TTS/áudio global, criar novo servidor WebSocket, adicionar LLM obrigatório ou iniciar G6 automaticamente.

## G5.1 — Auditoria e transporte incremental

| Componente | Estado Phase F | Lacuna fechada na G5 |
| --- | --- | --- |
| `MprisMediaBridge` | Live com Spotify | Exposto em `GET /api/events/music/stream` (SSE `<=1 Hz`, encerra no disconnect) |
| `MusicStreamSession` | Implementado (`deque(maxlen=4)`, isolamento PipeWire) | Inscrito sob demanda no stream e liberado no encerramento (`finally: session.unsubscribe`) |
| `register_music_controls` | Registrado (`music_control` P1) | Acionado por `POST /api/events/music/control` via `ExecutionGateway` |
| `CortexProjectionService` | Implementado (9 regiões, sanitização, `revision`) | Conectado ao SSE existente `/api/observability/events/stream` em `cortex-living-mind.js` |

## G5.2 — Harmonic Universe V1.2 (sem `Orbit`)

- Referência: `OROS_DESIGN_SPEC/OROS_Music_Harmonic_V11.html` adaptado para **V1.2**: modo **`Orbit` integralmente removido** de opções, pesos e renderizador.
- Modos preservados: `hybrid`, `resonance`, `frequency`, `spectrum`.
- Integração real: metadados MPRIS2 (título, artista, álbum, capa, duração, posição, estado), controles (`play_pause`, `next`, `previous`, `seek`) via `POST /api/events/music/control` → `ExecutionGateway`.
- **Regras obrigatórias:** zero espectro simulado quando captura isolada estiver indisponível; zero captura de microfone/STT/TTS/monitor global; zero autoplay; nunca pausar/parar música ao fechar a cena.

## G5.3 — Cortex Living Mind V1.1

- Referência: `OROS_DESIGN_SPEC/OROS_Cortex_Living_Mind_V11.html`.
- Modos preservados: `whole`, `split`, `slice`, `bands`, `focus`, `neurons` com rotação, drag e zoom.
- As 9 regiões oficiais do `CortexProjectionService` (`cognitive`, `executive`, `autonomous`, `memory`, `exploratory`, `project`, `guardian`, `sensory`, `neural_stem`) + fallback `unknown`.
- Somente leitura: zero botões de execução, cancelamento ou aprovação; zero operações/fluxos inventados; animações ambientais separadas de telemetria real.

## G5.4 — Segurança, lifecycle e ressincronização

- `SceneScope` fecha `EventSource`, cancela `rAF`, remove listeners, desconecta `ResizeObserver` e limpa canvas ao sair/destruir.
- Reconexão e `resync_required` no Cortex disparam novo snapshot `GET /api/events/cortex/snapshot`; eventos duplicados ou fora de ordem são descartados.
- Execução individual via botão **Eventos** sem blackout de 2º monitor e sem `PresentationWindow`.
