# O.R.O.S. v2 : Command Deck Oficial (`frontend/`)

Interface oficial do **O.R.O.S.** servida diretamente pelo Django (`backend/views.py` -> `/` e assets em `/css/*`, `/js/*`).

## Como Executar

```bash
.venv/bin/python backend/manage.py runserver 127.0.0.1:8000
```

Abra no navegador: `http://127.0.0.1:8000`

## Ordem dos 14 Módulos

1. `Dashboard` (`#dashboard`) : Presença do Senhor, Núcleo 3D compacto, widgets personalizáveis, comando rápido
2. `Immersion` (`#immersion`) : Núcleo 3D centralizado + 4 quadrantes colapsáveis + Modo Zen + Voz full-duplex
3. `Projects` (`#projects`) : Workspaces em `/home/borges/dev`, `pytest`, delegação `agy` e War Room
4. `Knowledge` (`#knowledge`) : Explorador Obsidian (`/home/borges/minha-mente`), Editor Markdown, Templates, Livros, Bases, Grafo e Canvas (via Django Vault Bridge)
5. `Research` (`#research`) : Knowledge Mode (`/api/research`), citações e promoção ao Vault
6. `Focus` (`#focus`) : Timer interativo, objetivos, Escudo Cognitivo e áudio ambiente WebAudio offline
7. `Tasks` (`#tasks`) : Lista e Kanban 4 colunas, aprovações Guardian (`P0`–`P4`) e Runtime Background Tasks
8. `Memory` (`#memory`) : Memória de Trabalho, Episódica e Learned Memory (SQLite FTS5)
9. `Command` (`#command`) : Terminal integrado ao ExecutionGateway (`/api/terminal/run`) e Hyprland
10. `Automations` (`#automations`) : Padrão de plugins integrado a temas, incluindo **Spector** (QR WhatsApp, fontes, busca manual e envio aprovado) e módulos nativos do O.R.O.S.
11. `Chat` (`#chat`) : Threads persistidas (`/api/chat/history`) e streaming SSE (`/api/chat/stream`) com TTS
12. `Activity` (`#activity`) : Auditoria, execuções, decisões Guardian, notificações Runtime e eventos da sessão
13. `System` (`#system`) : Telemetria real (`Arch Sentinel`, `Ollama`, `Foundation Health`, `Voice`, `Google`)
14. `Config` (`#config`) : OROS Studio (`Custom` + `Configurations`) com 13 temas OKLCH, fundos Canvas 2D, notificações e boot preview

## Atalhos de Teclado

- `Ctrl+K` / `Cmd+K` : Paleta global de comandos (módulos, notas, projetos, temas)
- `Ctrl+B` : Recolher ou expandir a barra lateral
- `Alt+V` : Abrir `Immersion` e alternar escuta por voz
- `Esc` : Fechar Paleta, Vault Dock, Popover ou Boot Preview
