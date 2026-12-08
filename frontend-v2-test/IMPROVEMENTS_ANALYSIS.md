# Análise do Protótipo Stitch & Plano de Evolução O.R.O.S. v2

Este documento resume o diagnóstico dos 14 arquivos exportados em `stitch_o.r.o.s._personal_operating_system/`, o que já foi corrigido na versão funcional desacoplada (`frontend-v2-test/`) e as melhorias recomendadas antes de substituir o `frontend/` atual.

---

## 1. Análise do Protótipo Google Stitch

### Pontos Fortes do Export Stitch
- **Arquitetura de 14 módulos planos**: elimina submenus escondidos e dá visibilidade direta a capacidades que hoje estão comprimidas em 7 views no `frontend/` atual (`Research`, `Focus`, `Tasks`, `Pulse`, `Memory`, `Command`, `Automations` e `System` ganham casa própria).
- **Spatial Immersion**: a grade 3x2 ao redor do Núcleo central (`Immersion`) resolve um problema real do O.R.O.S., permitindo exibir código, terminal, nota do Vault e transcrição ao vivo sem cobrir o Núcleo.
- **Knowledge unificado (Editor + Grafo + Canvas)**: reúne o que usuários avançados esperam de Obsidian + Notion em uma única superfície.
- **Dual-Mode em Automations (`Manual` vs `Via O.R.O.S.`)**: excelente abstração para ferramentas locais que podem ser operadas pelo usuário ou delegadas ao agente.

### Problemas Críticos Detectados no Stitch
1. **Desconexão completa entre telas**: cada módulo era um HTML estático isolado com links quebrados (`#projects`, `../config/Config.html`), sem estado compartilhado.
2. **Inconsistência na sidebar**: 11 de 14 telas chamavam o módulo 12 de `Conversations`, enquanto `Chat` e `System` o chamavam de `Chat`; `Immersion` e `Config` perderam o botão de recolher a sidebar e o drawer mobile.
3. **Conflito de tema e CSS frágil**: apenas `Dashboard` e `Config` tinham `data-oros-theme` (via overrides `!important` sobre Tailwind CDN). As outras 12 telas ignoravam tema claro e fonte escolhida.
4. **Placeholder genérico fora do domínio O.R.O.S.**:
   - Saudava como `"Bom dia"` / `"Você"` em vez de **"Senhor"** (regra explícita do `PRODUCT.md`).
   - Citava hardware fictício (`GPU 6.8/16 GB`, `RAM 64 GB`), `pnpm test` / `vitest` / `event-bus.ts` em vez da stack real (**Arch Linux + Hyprland + PipeWire**, **NVIDIA GTX 1650 4 GB VRAM**, `qwen2.5:3b` via Ollama CUDA, `llama.cpp sm_75`, Python/Django/`pytest`, Antigravity CLI `agy`, `/home/borges/minha-mente`).
   - Faltavam os dois pilares de governança do O.R.O.S.: **Guardian (`P0` a `P4`, aprovações de uso único)** e **bloqueio de conclusão de `Task` sem `Evidence`**.
5. **Bugs visuais e de interação**:
   - `Immersion` apenas aplicava `opacity-15` em "Imersão Pura" em vez de colapsar os cards e expandir o Núcleo.
   - `min-h-[1024px]` forçava scroll vertical desnecessário em telas 1080p/900p.
   - `Knowledge` somava sidebar global + sidebar do Vault (~500px fixos só de navegação).

---

## 2. Melhorias de Layout & Arquitetura de Informação

| Área | Melhoria aplicada em `frontend-v2-test/` | Próximo passo recomendado |
| :--- | :--- | :--- |
| **Viewport & Shell** | Substituído `min-h-[1024px]` por `min-height: 100dvh` e SPA modular com hash routing (`#dashboard` a `#config`). | Adicionar transições suaves entre views respeitando `prefers-reduced-motion`. |
| **Sidebar Inteligente** | Ordem canônica exata dos 14 módulos, nomenclatura unificada (`Chat`), e **auto-colapso** para barra de ícones ao abrir `Knowledge`. | Permitir reordenação drag-and-drop ou fixação de favoritos no topo da sidebar. |
| **Immersion Real** | "Modo Zen" oculta os 4 quadrantes (`display: none`) e expande o Núcleo central suavemente. | Integrar o `frontend/oros-core.svg` completo via `postMessage(OROS_AUDIO_LEVEL)` para vibrar com FFT real do microfone e Piper TTS. |
| **Formulários & Fluxo** | Substituição de modais bloqueantes por formulários expansíveis inline em `Projects`, `Knowledge`, `Tasks`, `Memory`, `Automations` e `Chat`. | Adicionar validação inline de campos e estado `loading` / `skeleton` quando acoplado ao backend SSE. |
| **Glassmorphism Disciplinado** | Removido `backdrop-blur` decorativo de dezenas de cards (ganho de FPS em Wayland/GTX 1650), mantendo blur apenas na Paleta `Ctrl+K`. | Testar renderização em 60 FPS no Zen Browser / Firefox sob Hyprland. |

---

## 3. Melhorias de Personalização (Ponte com o OROS Studio)

O `frontend/` atual já possui 4 bibliotecas poderosas em `frontend/js/studio-*.js` (20 temas, 16 fundos Canvas 2D, 14 boots, Web Audio micro-sounds e spotlight). O Stitch reduziu isso a 4 presets fixos.

Recomendações implementadas e futuras:
1. **Tokens OKLCH Semânticos (`css/tokens.css`)**: em vez de sobrescrever classes Tailwind com `!important`, todo tema (incluindo o claro `Papel & Tinta`) redefine `--bg`, `--surface-*`, `--text*`, `--border*` e `--accent` em OKLCH. Assim todos os 14 módulos mudam de tema sem exceções.
2. **Efeitos Reais no Config**: trocar Notificações (`Toast`, `Banner`, `Pílula`, `Silencioso`), Fundo Canvas (`Grade`, `Constelação`, `Partículas`, `Sólido`) e Boot (`Preview`) agora dispara efeitos reais no shell inteiro, não apenas na página de Config.
3. **Ponte com os 20 Temas do Studio**: na etapa de integração final com `frontend/`, importar diretamente `window.OROS_THEMES`, `window.OROS_BACKGROUNDS`, `window.OROS_BOOTS` e `OrosSoundEngine` para alimentar o novo `Config` sem perder nenhum preset já criado.

---

## 4. Trazer a Identidade do O.R.O.S. para a Interface

1. **Persona "Senhor" e Voz Concisa**: todas as saudações (`Dashboard`), respostas (`Chat`, `Immersion`), alertas (`Tasks`) e mensagens de erro respeitam o tratamento formal **"Senhor"** e a disciplina de clareza operacional.
2. **Preservação das 4 Cores Cognitivas**: `idle` herda o tema escolhido (`--accent`), enquanto `listening` (`#00ffaa`), `processing` (`#ffaa00`) e `speaking` (`#b84dff`) permanecem invariáveis tanto no header global quanto no Núcleo 3D.
3. **Guardian & Evidências Visíveis**:
   - `Tasks` separa claramente ações `P0`/`P1` de `P2`/`P3` (`awaiting_approval`) com botões explícitos **Aprovar Uso Único / Rejeitar** e bloqueia transição para `completed` sem preenchimento de `Evidence`.
   - `Command` demonstra o `ExecutionGateway` (`shell=False`) bloqueando comandos destrutivos como `rm -rf` com encaminhamento para aprovação.
4. **Hardware e Stack Fiéis ao Projeto**:
   - `System` e `Dashboard` exibem **Arch Linux · Hyprland**, **GTX 1650 (4 GB VRAM)** com `qwen2.5:3b` (`num_ctx=4096`), `oros-server.service`, `oros-wake.service`, `ollama.service`, Faster-Whisper e Piper PT-BR (`faber`/`jeff`/`cadu`).
   - `Knowledge` aponta para `/home/borges/minha-mente` com proteção `.trash`.

---

## 5. Roteiro Seguro de Acoplamento ao Backend (Sem Regressões)

1. **Fase A (Atual)** : Validar layout, fluxos e personalização em `frontend-v2-test/` via servidor local estático.
2. **Fase B (Adapter Layer)** : Criar `js/api-adapter.js` conectando gradualmente:
   - `System` + `Dashboard` -> `/api/foundation/health`
   - `Chat` + `Immersion` -> `/api/chat/stream` (SSE) e `/api/voice/realtime/*` (FFT real)
   - `Tasks` -> `/api/approvals` e `/api/runtime/*`
   - `Knowledge` -> `/api/vault/notes`
   - `Projects` / `Command` -> `/api/code/agy`
3. **Fase C (Cutover)** : Somente após validação completa dos endpoints, promover os módulos para `frontend/` mantendo backup de rollback.
