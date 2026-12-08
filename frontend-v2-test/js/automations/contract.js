/* O.R.O.S. Automation UI Plugin Contract v1.0
 * Padrão oficial para módulos de automação integrados à interface e aos temas do O.R.O.S.
 */

import { renderQrSvg } from "./qr-encoder.js";

export const AUTOMATION_UI_CONTRACT_VERSION = "1.0";

export function escHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

/**
 * Valida que um plugin de automação segue o contrato oficial v1.0.
 * Lança erro descritivo se algum campo ou método obrigatório estiver ausente.
 */
export function validateAutomationPlugin(plugin) {
  if (!plugin || typeof plugin !== "object") {
    throw new Error("Automation plugin must be an object");
  }
  const requiredStrings = ["id", "name", "category", "icon", "description"];
  for (const key of requiredStrings) {
    if (typeof plugin[key] !== "string" || !plugin[key].trim()) {
      throw new Error(`Automation plugin '${plugin.id || "?"}' missing required string '${key}'`);
    }
  }
  if (typeof plugin.getStatus !== "function") {
    throw new Error(`Automation plugin '${plugin.id}' must implement getStatus()`);
  }
  if (typeof plugin.renderPanel !== "function") {
    throw new Error(`Automation plugin '${plugin.id}' must implement renderPanel(container, ctx)`);
  }
  return plugin;
}

/**
 * Lê os tokens CSS ativos no root do O.R.O.S. para que qualquer componente canvas/SVG/JS
 * acompanhe instantaneamente trocas de tema, estilo de UI, densidade e acessibilidade.
 */
export function readActiveThemeTokens() {
  const root = document.documentElement;
  const cs = getComputedStyle(root);
  return {
    theme: root.getAttribute("data-theme") || "synaptic",
    uiStyle: root.getAttribute("data-ui-style") || "aerospace",
    density: root.getAttribute("data-density") || "comfortable",
    contrast: root.getAttribute("data-contrast") || "normal",
    colorblind: root.getAttribute("data-colorblind") || "none",
    colorScheme: cs.colorScheme || "dark",
    accent: cs.getPropertyValue("--accent").trim(),
    accentHex: cs.getPropertyValue("--accent-hex").trim(),
    secondary: cs.getPropertyValue("--secondary").trim(),
    surface: cs.getPropertyValue("--surface").trim(),
    surfaceLow: cs.getPropertyValue("--surface-low").trim(),
    text: cs.getPropertyValue("--text").trim(),
    fontSans: cs.getPropertyValue("--font-sans").trim(),
    fontMono: cs.getPropertyValue("--font-mono").trim(),
  };
}

/**
 * Ponte reativa de tema para plugins de automação: observa mutações de atributos no <html>
 * e mudanças no store, notificando plugins montados via callback onThemeChange(tokens).
 */
export function createThemeBridge(store) {
  const listeners = new Set();
  let lastKey = "";

  function emit() {
    const tokens = readActiveThemeTokens();
    const key = JSON.stringify(tokens);
    if (key === lastKey) return;
    lastKey = key;
    listeners.forEach((fn) => {
      try {
        fn(tokens);
      } catch {
        // isolate plugin theme callback failures
      }
    });
  }

  const observer =
    typeof MutationObserver !== "undefined"
      ? new MutationObserver(() => emit())
      : null;

  if (observer) {
    observer.observe(document.documentElement, {
      attributes: true,
      attributeFilter: [
        "data-theme",
        "data-ui-style",
        "data-density",
        "data-contrast",
        "data-colorblind",
        "data-scheme",
        "data-radius",
        "style",
      ],
    });
  }

  const unsubStore =
    store && typeof store.subscribe === "function" ? store.subscribe(() => emit()) : () => {};

  return {
    getTokens: readActiveThemeTokens,
    subscribe(fn) {
      listeners.add(fn);
      return () => listeners.delete(fn);
    },
    destroy() {
      observer?.disconnect();
      unsubStore();
      listeners.clear();
    },
  };
}

export function formatRelativeBr(isoStr) {
  if (!isoStr) return "nunca";
  const dt = new Date(isoStr);
  if (Number.isNaN(dt.getTime())) return String(isoStr);
  const diffSec = Math.max(0, Math.floor((Date.now() - dt.getTime()) / 1000));
  const hhmm = dt.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  const ddmm = dt.toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit" });
  if (diffSec < 60) return `${ddmm} ${hhmm} (agora)`;
  if (diffSec < 3600) return `${ddmm} ${hhmm} (há ${Math.floor(diffSec / 60)} min)`;
  if (diffSec < 86400) return `${ddmm} ${hhmm} (há ${Math.floor(diffSec / 3600)} h)`;
  return `${ddmm} ${hhmm}`;
}

export function renderStatusPill({ label, tone = "muted" }) {
  const allowed = new Set(["active", "warning", "danger", "muted"]);
  const safeTone = allowed.has(tone) ? tone : "muted";
  return `<span class="oros-auto-status-pill is-${safeTone}"><span class="oros-auto-dot" aria-hidden="true"></span><span>${escHtml(label)}</span></span>`;
}

export function renderKpiStrip(items = []) {
  return `
    <div class="oros-auto-kpis">
      ${items
        .map(
          (item) => `
        <div class="oros-auto-kpi-card">
          <span class="oros-auto-kpi-label">${escHtml(item.label)}</span>
          <strong class="oros-auto-kpi-value tabular">${escHtml(item.value)}</strong>
          ${item.sub ? `<span class="oros-auto-kpi-sub">${escHtml(item.sub)}</span>` : ""}
        </div>`
        )
        .join("")}
    </div>
  `;
}

export function renderSectionHeader({ kicker = "", title, actionsHtml = "" }) {
  return `
    <div class="oros-auto-section-head">
      <div>
        ${kicker ? `<span class="kicker">${escHtml(kicker)}</span>` : ""}
        <h3 class="oros-auto-section-title">${escHtml(title)}</h3>
      </div>
      ${actionsHtml ? `<div class="oros-auto-header-actions">${actionsHtml}</div>` : ""}
    </div>
  `;
}

export function renderTimestampRow(items = []) {
  return `
    <div class="oros-auto-timeline">
      ${items
        .map(
          (it) => `
        <div class="oros-auto-timeline-item">
          <span>${escHtml(it.label)}</span>
          <strong class="mono">${escHtml(formatRelativeBr(it.value))}</strong>
        </div>`
        )
        .join("")}
    </div>
  `;
}

export function renderQrSvgFromText(payload, opts = {}) {
  if (!payload) return "";
  const trimmed = String(payload).trim();
  if (trimmed.startsWith("<svg")) return trimmed;
  if (trimmed.startsWith("data:image/")) {
    return `<img src="${escHtml(trimmed)}" alt="${escHtml(opts.ariaLabel || "QR Code WhatsApp")}">`;
  }
  return renderQrSvg(trimmed, opts);
}
