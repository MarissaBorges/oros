# O.R.O.S. v2 : Pasta de Teste Desacoplada (`frontend-v2-test/`)

Esta pasta contém uma implementação funcional **100% desacoplada do backend** baseada nos 14 módulos gerados no Google Stitch, já ajustada para a ordem canônica da sidebar e enriquecida com a identidade e contexto real do **O.R.O.S.** (`PRODUCT.md`, `DESIGN.md`, `PROJECT_CONTEXT.md`), sem alterar `frontend/` ou `backend/`.

## Como Executar e Validar

```bash
python3 -m http.server 8092 --directory /home/borges/dev/oros/frontend-v2-test
```

Depois abra no navegador: `http://127.0.0.1:8092`

## Ordem Exata dos 14 Módulos

1. `Dashboard` (`#dashboard`) : Presença do Senhor, Núcleo 3D compacto, widgets personalizáveis, comando rápido
2. `Immersion` (`#immersion`) : Núcleo 3D centralizado + 4 quadrantes colapsáveis + Modo Zen real
3. `Projects` (`#projects`) : Workspaces em `/home/borges/dev`, `pytest`, delegação `agy` e notas vinculadas
4. `Knowledge` (`#knowledge`) : Explorador Obsidian (`/home/borges/minha-mente`), Editor Markdown, Grafo de forças SVG e Canvas espacial
5. `Research` (`#research`) : Knowledge Mode com checkpoints SHA-256, citações verificadas e promoção ao Vault
6. `Focus` (`#focus`) : Timer interativo, objetivos, Escudo Cognitivo e áudio ambiente WebAudio offline
7. `Tasks` (`#tasks`) : Lista e Kanban 4 colunas, aprovações Guardian (`P2`/`P3`) e conclusão bloqueada sem `Evidence`
8. `Pulse` (`#pulse`) : Osciloscópio SVG ao vivo e stream reativo de eventos com `correlationId`
9. `Memory` (`#memory`) : Memória de Trabalho, Episódica e Learned Memory (SQLite FTS5)
10. `Command` (`#command`) : Terminal sandbox com bloqueio Guardian para comandos destrutivos (`rm`, `sudo`)
11. `Automations` (`#automations`) : Fluxos locais com alternância `Manual (UI)` e `Via O.R.O.S.`
12. `Chat` (`#chat`) : Threads com persona britânica do O.R.O.S. tratando o operador como **"Senhor"**
13. `System` (`#system`) : Telemetria coerente (`Arch Linux`, `Hyprland`, `GTX 1650 4 GB VRAM`, `qwen2.5:3b`) e serviços `systemd`
14. `Config` (`#config`) : OROS Studio (`Custom` + `Configurations`) com 6 temas OKLCH, fundos Canvas 2D, notificações e boot preview

## Atalhos de Teclado

- `Ctrl+K` / `Cmd+K` : Paleta global de comandos (módulos, notas, projetos, temas)
- `Ctrl+B` : Recolher ou expandir a barra lateral
- `Alt+V` : Abrir `Immersion` e alternar escuta por voz (aciona o Life State Engine)
- `Esc` : Fechar Paleta, Vault Dock, Popover ou Boot Preview

## Fronteira para Acoplamento Futuro

Toda a persistência atual usa `localStorage` (`oros_v2_test_state_v1`) via `js/store.js`. O objeto `OrosBackendAdapterContract` documenta os endpoints Django/SSE (`/api/foundation/health`, `/api/chat/stream`, `/api/voice/realtime/status`, `/api/approvals`, `/api/vault/notes`, `/api/code/agy`) para migração gradual posterior.
