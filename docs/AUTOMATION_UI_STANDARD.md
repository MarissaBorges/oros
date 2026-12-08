# Padrão Oficial de Interface para Automações do O.R.O.S.

Este documento define o contrato obrigatório para criar novas interfaces de automação dentro do módulo **Automations** do O.R.O.S., garantindo que **qualquer automação se integre nativamente ao Command Deck e acompanhe automaticamente todas as trocas de tema, estilo de UI, densidade e modos de acessibilidade (alto contraste e daltonismo)**.

---

## 1. Arquitetura de Arquivos

```text
frontend/
├── css/
│   ├── tokens.css                 # Fonte única da verdade (13 temas OKLCH, fontes, raios, espaçamentos)
│   └── automations.css            # Classes padronizadas (.oros-auto-*) 100% baseadas em tokens
└── js/
    ├── views/automations.js       # Host do módulo Automations (lista + workspace + ThemeBridge)
    └── automations/
        ├── contract.js            # Validador, ThemeBridge (MutationObserver) e helpers visuais
        ├── qr-encoder.js          # Gerador SVG de QR Code ISO/IEC 18004 (sem deps externas)
        ├── registry.js            # Registro central de automações oficiais
        └── plugins/
            ├── spector.js         # Exemplo de referência completo (Spector)
            └── builtin-oros.js    # Módulos nativos (Wake, Sentinel, Vault, Guardian, Runtime)
```

---

## 2. Contrato do Plugin (`AUTOMATION_UI_CONTRACT_VERSION = "1.0"`)

Todo plugin registrado em `js/automations/registry.js` deve passar por `validateAutomationPlugin(plugin)` e expor:

| Propriedade / Método | Obrigatório | Descrição |
|---|---|---|
| `id` | Sim | Identificador único em kebab-case (`"spector"`, `"meu-modulo"`). |
| `name` | Sim | Nome exibido na barra lateral e cabeçalho. |
| `category` | Sim | Categoria operacional (ex: `"Prospecção Comercial"`). |
| `icon` | Sim | Nome de ícone do `Material Symbols Outlined`. |
| `description` | Sim | Descrição curta (1 frase) exibida no card lateral. |
| `capabilities` | Não | Lista opcional (`["customPanel", "qrPairing", "manualRun", "orosDelegate", "telemetry"]`). |
| `getStatus()` | Sim | Retorna `{ status, label, tone, trigger, lastRun, kind, summary }`. |
| `renderPanel(container, ctx)` | Sim | Monta o HTML no `container`. Pode retornar `{ onThemeChange(tokens), cleanup() }`. |
| `onDelegate(prompt, ctx)` | Não | Handler acionado quando o operador usa a aba **"Via O.R.O.S."**. |

### Contexto `ctx` recebido por `renderPanel(container, ctx)`
- `store`: Store reativo global do O.R.O.S. (`emitEvent`, `state`, `save`).
- `lifeState`: Motor de estado orgânico (`idle`, `thinking`, `executing`, `communicating`, `error`).
- `shell`: Shell global (`notifyUser`, `openVaultDock`, `applyPreferences`).
- `esc`: Função de escape XSS para HTML.
- `theme`: `ThemeBridge` com `theme.getTokens()` e `theme.subscribe(fn)`.
- `onStatusUpdated()`: Notifica o host para atualizar o status pill e timestamp do card na lista lateral.

---

## 3. Regras de Ouro de Tema e Acessibilidade

1. **ZERO cores hexadecimais hardcoded em CSS ou JS de automações.**
   - Nunca escreva `#ffffff`, `#38bdf8` ou `rgb(...)` fixos em `css/automations.css` ou em estilos inline de plugins.
   - Use exclusivamente os tokens de `css/tokens.css`:
     - Superfícies: `--bg`, `--surface-lowest`, `--surface-low`, `--surface`, `--surface-high`, `--surface-highest`
     - Texto: `--text`, `--text-soft`, `--text-muted`
     - Bordas: `--border`, `--border-strong`
     - Acentos: `--accent`, `--accent-soft`, `--on-accent`, `--secondary`, `--secondary-soft`
     - Estados semânticos: `--state-success`, `--state-warning`, `--state-danger`
     - Geometria e tipografia: `--radius-sm`, `--radius`, `--radius-md`, `--radius-lg`, `--space-1`..`--space-6`, `--font-sans`, `--font-display`, `--font-mono`
2. **Use `color-mix(in oklch, ...)`** para tintas suaves e estados ativos derivando de `--accent` ou `--state-*`.
3. **Exceção funcional para QR Code**: apenas o *quiet-zone* interno de leitura óptica (`.oros-auto-qr-frame`) utiliza `oklch(99% 0 0)` e `oklch(10% 0 0)` para garantir contraste legível por câmeras de celular mesmo em temas claros/escuros, mantendo a moldura e glow sincronizados com `--accent`.
4. **Implemente `onThemeChange(tokens)`** caso seu plugin desenhe em `<canvas>`, manipule SVG dinâmico ou exiba o nome do tema ativo.
5. **Implemente `cleanup()`** para limpar timers (`setInterval`, `setTimeout`), `EventSource` ou listeners globais ao trocar de automação.
6. **Escape toda saída externa** com `escHtml(...)` (nunca injete dados de terceiros sem sanitização).

---

## 4. Classes Utilitárias Padronizadas (`.oros-auto-*`)

Reutilize os blocos prontos de `css/automations.css`:
- `.oros-auto-workspace`: coluna principal com espaçamento consistente.
- `.oros-auto-header` / `.oros-auto-header-actions`: cabeçalho padrão com título, kicker e botões.
- `.oros-auto-kpis` / `.oros-auto-kpi-card`: faixa responsiva de indicadores numéricos/timestamps.
- `.oros-auto-grid-2` / `.oros-auto-grid-3`: grids responsivos que colapsam automaticamente em telas menores.
- `.oros-auto-section`: bloco de seção respeitando `--surface-low`, `--border` e `--radius-md`.
- `.oros-auto-status-pill` (`.is-active`, `.is-warning`, `.is-danger`, `.is-muted`): pílula de status semântica.
- `.oros-auto-alert` (`.is-success`, `.is-warning`, `.is-danger`): alertas contextuais.
- `.oros-auto-qr-card` / `.oros-auto-qr-frame`: card e moldura para pareamento via QR Code.

---

## 5. Template Pronto para Nova Automação

```javascript
/* frontend/js/automations/plugins/minha-automacao.js */
import {
  escHtml,
  formatRelativeBr,
  renderKpiStrip,
  renderSectionHeader,
  renderStatusPill,
} from "../contract.js";

export function createMinhaAutomacaoPlugin({ store, lifeState, shell } = {}) {
  let state = { active: true, lastRun: null };

  return {
    id: "minha-automacao",
    name: "Minha Automação",
    category: "Produtividade",
    icon: "bolt",
    description: "Descrição objetiva do que esta automação faz.",
    capabilities: ["customPanel", "manualRun", "orosDelegate"],

    getStatus() {
      return {
        status: state.active ? "active" : "paused",
        label: state.active ? "ATIVO" : "PAUSADO",
        tone: state.active ? "active" : "muted",
        trigger: "MANUAL / CRON",
        lastRun: formatRelativeBr(state.lastRun),
        kind: "O.R.O.S. · Plugin",
      };
    },

    renderPanel(container, ctx) {
      let currentTheme = ctx.theme.getTokens().theme;

      function draw() {
        container.innerHTML = `
          <div class="oros-auto-workspace">
            <header class="oros-auto-header">
              <div>
                <span class="kicker">MÓDULO · TEMA ${escHtml(currentTheme.toUpperCase())}</span>
                <div style="display:flex;align-items:center;gap:8px;margin-top:4px;">
                  <h2 class="panel-title" style="margin:0;">Minha Automação</h2>
                  ${renderStatusPill({ label: state.active ? "ATIVO" : "PAUSADO", tone: state.active ? "active" : "muted" })}
                </div>
              </div>
              <button type="button" id="ma-run" class="btn btn-sm btn-primary">Executar</button>
            </header>
            ${renderKpiStrip([
              { label: "Estado", value: state.active ? "Ativo" : "Pausado" },
              { label: "Última Execução", value: formatRelativeBr(state.lastRun) },
            ])}
            <section class="oros-auto-section">
              ${renderSectionHeader({ kicker: "CONTROLE", title: "Painel Operacional" })}
              <p class="oros-auto-card-desc">Conteúdo integrado ao tema ativo.</p>
            </section>
          </div>`;

        container.querySelector("#ma-run")?.addEventListener("click", () => {
          state.lastRun = new Date().toISOString();
          lifeState?.set?.("executing", { source: "AUTOMATIONS", reason: "Minha Automação", durationMs: 800 });
          ctx.onStatusUpdated?.();
          draw();
        });
      }

      draw();
      return {
        onThemeChange(tokens) {
          currentTheme = tokens.theme;
          draw();
        },
        cleanup() {},
      };
    },
  };
}
```

---

## 6. Checklist de Validação para Novos Plugins

- [ ] Registrado em `js/automations/registry.js` e validado por `validateAutomationPlugin()`.
- [ ] Nenhuma cor hexadecimal hardcoded em CSS ou template HTML.
- [ ] Testado visualmente em tema escuro (`synaptic`), tema claro (`daylight`/`paper`), `data-contrast="high"` e `data-reduce-transparency="on"`.
- [ ] `cleanup()` encerra qualquer `setInterval` / `EventSource`.
- [ ] Sintaxe validada com `node --check`.
