# OROS Events Cinematic — Phase G4 Specification: Project Intelligence & Continuity

Status: **Approved for Phase G4 Implementation**  
G1, G2 & G3 Status: **A CONFIRMAR** (aguardando homologação visual humana em navegador `1920x1080`).  
Scope: G4.1–G4.11 (integração fiel de `OROS_Daily_Tasks_Blueprint_V3.html`, `OROS_Weekly_Focus_Pathfinder_V11.html`, `OROS_Progress_Pulse_V11.html` e `OROS_Motivation_Adaptive_V1.html`, reutilizando integralmente `backend/events/project_intelligence.py` e `SceneScope`).  
Out of scope: Modificar `OROS_DESIGN_SPEC/*`, alterar sequências `Cheguei`/`Bom dia`, adicionar mutações em projetos/tarefas/objetivos/Git, usar WebGL/Three.js, ou iniciar G5 automaticamente.

## Referências oficiais

- `OROS_DESIGN_SPEC/OROS_Daily_Tasks_Blueprint_V3.html` → `frontend/js/scenes/daily-tasks-blueprint.js`
- `OROS_DESIGN_SPEC/OROS_Weekly_Focus_Pathfinder_V11.html` → `frontend/js/scenes/weekly-focus-pathfinder.js`
- `OROS_DESIGN_SPEC/OROS_Progress_Pulse_V11.html` → `frontend/js/scenes/progress-pulse.js`
- `OROS_DESIGN_SPEC/OROS_Motivation_Adaptive_V1.html` → `frontend/js/scenes/motivation-adaptive.js`

## Matriz de adaptação dos quatro módulos

### G4.2 — Blueprint V3 (`daily_tasks`)

| Campo do protótipo | Campo real (`compose_daily_tasks`) | Observação |
| --- | --- | --- |
| `projects[]` | `groups[]` + `components[]` + `relations[]` | Se `architecture_available === false`, usa representação `"simplified"` identificada explicitamente |
| `nodes[]` | `components[]` (modeled) ou grupo por projeto (simplified) | Nunca inventa arquitetura detalhada |
| `edges[]` | `relations[]` (modeled) | Separa conexões arquitetônicas de dependências de tarefas |
| `tasks[]` | `tasks[]` (`id`, `title`, `state`, `priority`, `deadline`, `dependencies`, `blockers`, `eligible`, `ineligible_reason`) | Tarefas bloqueadas ou em `dependency_cycles` nunca aparecem como prontas |

### G4.3 — Pathfinder V1.1 (`weekly_focus`)

| Campo do protótipo | Campo real (`compose_weekly_focus`) | Observação |
| --- | --- | --- |
| `goals[]` | `objectives[]` (`id`, `description`, `project_name`, `milestones`, `next_milestone`, `blockers`, `progress_percent`, `progress_known`) | Quando `progress_known === false`, exibe `—` (nunca inventa `0%`) |
| `steps[]` | `milestones[]` (`title`, `completed`, `notes`) | Não cria marcos fictícios |
| `blocker` | `blockers[]` | Destaca impedimentos reais |

### G4.4 — Pulse V1.1 (`progress`)

| Campo do protótipo | Campo real (`compose_progress`) | Observação |
| --- | --- | --- |
| `projects[]` | Agrupado por `project_id` a partir de `daily[].items` + `objectives[]` | Altura representa contagem de atividades observadas, nunca produtividade |
| `events[]` | `daily[]` (`date`, `counts_by_type`, `items`) | Distingue dia sem registro de histórico indisponível (`availability`) |
| `done` / `total` | `tasks.completed` / `tasks.total` | Zero histórico fictício ou streaks de cobrança |

### G4.5 — Adaptive Journey (`motivation`)

| Campo do protótipo | Campo real (`compose_motivation`) | Observação |
| --- | --- | --- |
| `environment` | `data.environment` (`ascension`/`beyond`/`ignition`/`serenity`) | Seleção determinística existente |
| `segments` | `data.segments` | Controlado via `NarrationSync` (autoplay demo desativado) |
| `nextStep` | `data.next_step` | Somente ação elegível (nunca tarefa bloqueada) |
| `checkpoint` | `data.context.last_checkpoint` (`valid`/`age_exceeded`/`state_divergent`/`unverified`) | `age_exceeded` não é tratado automaticamente como inválido; `absent` exibido quando nulo |

## Coerência, segurança e lifecycle

- Os quatro módulos compartilham o snapshot `project_intelligence:*` no `EventRunner` (sem consultas Git/Knowledge/Activities duplicadas).
- Todas as cenas são somente leitura e tratam textos de projetos/notas/commits/sessões como dados não confiáveis (`createElement` + `textContent`).
- Autoplay demo desativado em produção; `SceneScope` limpa `rAF`, timers, listeners, `ResizeObserver` e canvas ao sair/destruir.
- Botão flutuante **Eventos** executa cada módulo individualmente sem boot completo, `PresentationWindow` ou blackout do 2º monitor.
