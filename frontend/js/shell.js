/* O.R.O.S. v2 Shell Controller: Router com Transições, Life State Engine, Vault Dock, Ctrl+K & Notificações com Personalidade */

import { MODULES } from "./store.js";
import { LIFE_STATES } from "./life-state.js";
import { playBootSequence, openWelcomeScreen } from "./boot-welcome.js";
import { BACKGROUND_MODES } from "./backgrounds.js";
import { THEMES, FONT_GOOGLE_URLS, getThemePackPatch, getThemeDashboardPatch } from "./studio-catalog.js";
import { playSoundCue } from "./sound.js";
import { scrambleReveal, typewriteOnce } from "./text-fx.js";
import { attachViewContentFx } from "./view-content-fx.js";
import { IMMERSION_FX_MODES } from "./immersion-fx.js";
import {
  isMotionDisabled,
  transitionView,
  animateToastExit,
  attachCardPhysics,
  attachCursorFx,
  attachSidebarChoreography,
  attachInteractiveMicroFx,
  triggerRouteBar,
  KINETIC_PRESETS,
  OPTICS_PRESETS,
} from "./motion.js";

export function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export class OrosShell {
  constructor({ store, lifeState, bgEngine, views }) {
    this.store = store;
    this.lifeState = lifeState;
    this.bgEngine = bgEngine;
    this.views = views;
    this.currentRoute = "dashboard";
    this.currentCleanup = null;
    this.sidebarManualCompact = false;
    this.sidebarKnowledgeExpanded = false;
    this.activeToastGroup = null;
    this.pendingConfigTab = null;
    this._bannerTimer = null;
    this._stopHeaderFx = [];
    this._stopPresenceFx = null;
    this._lastPresenceText = "";

    this.elSidebar = document.getElementById("global-sidebar");
    this.elSidebarExpandIcon = document.getElementById("sidebar-expand-icon");
    this.elSidebarCollapseIcon = document.getElementById("sidebar-collapse-icon");
    this.elSidebarResizeHandle = document.getElementById("sidebar-resize-handle");
    this.elBackdrop = document.getElementById("sidebar-backdrop");
    this.elViewRoot = document.getElementById("view-root");
    this.elHeaderTitle = document.getElementById("header-title");
    this.elHeaderSub = document.getElementById("header-subtitle");
    this.elTasksBadge = document.getElementById("sidebar-tasks-badge");
    this.elNotifBadge = document.getElementById("notif-unread-badge");
    this.elNotifPopover = document.getElementById("notif-popover");
    this.elHeaderPill = document.getElementById("header-pill-slot");
    this.elHeaderLifePill = document.getElementById("header-life-pill");
    this.elSystemStatus = document.getElementById("header-system-status");
    this.elSystemStatusLabel = document.getElementById("header-system-status-label");
    this.elBannerSlot = document.getElementById("notif-banner-slot");
    this.elToastStack = document.getElementById("toast-stack");
    this.elDock = document.getElementById("vault-dock");
    this.elDockTrigger = document.getElementById("vault-dock-trigger");
    this.elDockResizeHandle = document.getElementById("dock-resize-handle");
    this.elDockBackdrop = document.getElementById("vault-dock-backdrop");
    this.elDockTitle = document.getElementById("dock-note-title");
    this.elDockSelect = document.getElementById("dock-note-select");
    this.elDockBody = document.getElementById("dock-note-body");
    this.elCmdBackdrop = document.getElementById("cmd-backdrop");
    this.elCmdInput = document.getElementById("cmd-input");
    this.elCmdResults = document.getElementById("cmd-results");
    this.elPresenceLabel = document.getElementById("sidebar-presence-label");
    this.elNav = document.getElementById("global-nav");
    this.elRouteBar = document.getElementById("route-progress-bar");
    this.elCursorLight = document.getElementById("cursor-light");
    this.elCursorCanvas = document.getElementById("cursor-fx-canvas");
    this.elCursorReticle = document.getElementById("cursor-reticle");
    this.elAmbientLayer = document.getElementById("ambient-fx-layer");
    this.elBellBtn = document.getElementById("notif-bell-btn");
    this._cmdActiveIdx = 0;
    this._cmdFiltered = [];
    this._cmdCloseTimer = null;
    this._lastBgKey = null;
    this._lastBgThemeKey = null;

    this._detachPointerLight = attachCardPhysics(document.body, this.store);
    this._detachCursorAura = attachCursorFx({
      auraEl: this.elCursorLight,
      canvasEl: this.elCursorCanvas,
      reticleEl: this.elCursorReticle,
      store: this.store,
    });
    this._sidebarChoreo = attachSidebarChoreography(this.elNav, this.elSidebar, this.store);
    this._detachMicroFx = attachInteractiveMicroFx(document.body, this.store);
    this._detachViewContentFx = null;
    this._hasRenderedView = false;
    this._bindEvents();
    this.applyPreferences();
    this.syncShellIndicators();

    this.store.subscribe((_state, topic) => {
      if (topic === "prefs" || topic === "reset") {
        this.applyPreferences();
      }
      this.syncShellIndicators();
    });

    this.lifeState.subscribe((nextState) => {
      this.bgEngine.setLifeState(nextState);
      this.syncShellIndicators();
    });
  }

  _bindEvents() {
    window.addEventListener("hashchange", () => this.navigateFromHash());

    document.getElementById("sidebar-collapse-btn")?.addEventListener("click", () => {
      this.setSidebarCompact(true);
    });
    document.getElementById("sidebar-expand-btn")?.addEventListener("click", () => {
      this.setSidebarCompact(false);
    });
    this._bindResizeHandles();

    document.getElementById("sidebar-open-mobile")?.addEventListener("click", () => {
      this.elSidebar.classList.add("mobile-open");
      this.elBackdrop.classList.add("open");
    });

    const closeMobile = () => {
      this.elSidebar.classList.remove("mobile-open");
      this.elBackdrop.classList.remove("open");
    };
    document.getElementById("sidebar-close-mobile")?.addEventListener("click", closeMobile);
    this.elBackdrop?.addEventListener("click", closeMobile);

    document.querySelectorAll("#global-nav .nav-item").forEach((link) => {
      link.addEventListener("click", closeMobile);
    });

    // Notifications Popover
    const bellBtn = this.elBellBtn || document.getElementById("notif-bell-btn");
    bellBtn?.addEventListener("click", (e) => {
      e.stopPropagation();
      const willOpen = this.elNotifPopover.classList.contains("hidden");
      this.elNotifPopover.classList.toggle("hidden", !willOpen);
      if (willOpen) {
        this.elNotifPopover.classList.remove("pop-open");
        void this.elNotifPopover.offsetWidth;
        this.elNotifPopover.classList.add("pop-open");
        this.lifeState.pulseAttention("Central de notificações");
        this._renderNotifPopover();
      }
    });
    document.addEventListener("click", (e) => {
      if (!this.elNotifPopover.contains(e.target) && e.target !== bellBtn) {
        this.elNotifPopover.classList.add("hidden");
      }
    });

    // Vault Dock, Boas-Vindas & Admirar Fundo
    document.getElementById("welcome-trigger-btn")?.addEventListener("click", () => this.openWelcome());
    document.getElementById("admire-exit-btn")?.addEventListener("click", () => this.toggleAdmireBg(false));
    this.elDockTrigger?.addEventListener("click", () => {
      if (this.elDock.classList.contains("open")) this.closeVaultDock();
      else this.openVaultDock();
    });
    document.getElementById("vault-dock-close")?.addEventListener("click", () => this.closeVaultDock());
    this.elDockBackdrop?.addEventListener("click", () => this.closeVaultDock());
    this.elDockSelect?.addEventListener("change", () => {
      this.store.state.activeDockNoteId = this.elDockSelect.value;
      this.store.save();
      this._fillDockFields();
    });
    document.getElementById("dock-save-note")?.addEventListener("click", () => {
      const note = this.store.state.notes.find((n) => n.id === this.store.state.activeDockNoteId);
      if (!note) return;
      note.content = this.elDockBody.value;
      note.updated = "agora";
      this.lifeState.set("executing", { source: "VAULT", reason: `Salvando ${note.title}`, durationMs: 900 });
      this.store.emitEvent("VAULT", "vault.note.saved", { note: note.title, via: "dock" }, 4.2);
      this.store.notify("notes");
      this.notifyUser({
        title: "Nota salva no Vault",
        detail: `${note.title} atualizada localmente com segurança.`,
        module: "Knowledge",
        statusLabel: "Concluído",
        level: "success",
        actions: [{ label: "Abrir no Knowledge", onClick: () => this.navigate("knowledge") }],
      });
    });
    document.getElementById("dock-open-knowledge")?.addEventListener("click", () => {
      this.closeVaultDock();
      this.navigate("knowledge");
    });

    // Command Palette
    document.getElementById("cmd-palette-trigger")?.addEventListener("click", () => this.openCommandPalette());
    this.elCmdBackdrop?.addEventListener("click", (e) => {
      if (e.target === this.elCmdBackdrop) this.closeCommandPalette();
    });
    this.elCmdInput?.addEventListener("input", () => {
      this._cmdActiveIdx = 0;
      this._renderCommandResults(this.elCmdInput.value);
    });
    this.elCmdInput?.addEventListener("keydown", (e) => {
      if (!this._cmdFiltered.length) return;
      if (e.key === "ArrowDown") {
        e.preventDefault();
        this._cmdActiveIdx = (this._cmdActiveIdx + 1) % this._cmdFiltered.length;
        this._syncCmdActive();
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        this._cmdActiveIdx = (this._cmdActiveIdx - 1 + this._cmdFiltered.length) % this._cmdFiltered.length;
        this._syncCmdActive();
      } else if (e.key === "Enter") {
        e.preventDefault();
        const chosen = this._cmdFiltered[this._cmdActiveIdx];
        if (chosen) {
          this.closeCommandPalette();
          chosen.action?.();
        }
      }
    });

    // Global Keyboard Shortcuts (sem Alt+1..4 para troca artificial de estados)
    document.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        if (this.elCmdBackdrop.classList.contains("hidden")) this.openCommandPalette();
        else this.closeCommandPalette();
      } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "b") {
        e.preventDefault();
        this.toggleSidebarCompact();
      } else if (e.altKey && e.key.toLowerCase() === "v") {
        e.preventDefault();
        this.navigate("immersion");
        const app = window.orosTestApp;
        if (app?.remoteVoice) app.remoteVoice.toggle();
        else app?.rtVoice?.toggleSession?.();
      } else if (e.key === "Escape") {
        this.toggleAdmireBg(false);
        this.closeCommandPalette();
        this.closeVaultDock();
        this.elNotifPopover.classList.add("hidden");
        document.getElementById("boot-skip-btn")?.click();
      }
    });
  }

  setSidebarCompact(compact) {
    if (this.currentRoute === "knowledge") {
      this.sidebarKnowledgeExpanded = !compact;
    } else {
      this.sidebarManualCompact = Boolean(compact);
    }
    this._syncSidebarCompact();
  }

  toggleSidebarCompact() {
    const currentlyCompact = this.elSidebar.classList.contains("compact");
    this.setSidebarCompact(!currentlyCompact);
  }

  _syncSidebarCompact() {
    const shouldCompact = this.currentRoute === "knowledge" ? !this.sidebarKnowledgeExpanded : this.sidebarManualCompact;
    this.elSidebar.classList.toggle("compact", shouldCompact);
    requestAnimationFrame(() => this._sidebarChoreo?.syncActiveBar());
  }

  _bindResizeHandles() {
    const attachResize = ({ handle, min, max, defaultVal, prefKey, cssVar, isDock }) => {
      if (!handle) return;

      handle.addEventListener("pointerdown", (e) => {
        if (e.button !== undefined && e.button !== 0) return;
        if (typeof window !== "undefined" && window.innerWidth < 1024) return;
        if (!isDock && this.elSidebar.classList.contains("compact")) return;
        if (isDock && !this.elDock.classList.contains("open")) return;

        e.preventDefault();
        const startX = e.clientX;
        const startWidth = Number(this.store.state.prefs[prefKey] || defaultVal);
        const scale = Math.max(0.8, Math.min(1.3, Number(this.store.state.prefs.uiScale || 100) / 100));
        const isRight = this.store.state.prefs.sidebarSide === "right";
        const sign = isDock ? (isRight ? 1 : -1) : (isRight ? -1 : 1);
        let currentWidth = startWidth;

        document.body.classList.add("is-resizing");
        handle.classList.add("dragging");

        const onMove = (ev) => {
          const next = startWidth + ((ev.clientX - startX) * sign) / scale;
          currentWidth = Math.round(Math.max(min, Math.min(max, next)));
          document.documentElement.style.setProperty(cssVar, `${currentWidth}px`);
        };

        const onEnd = () => {
          document.removeEventListener("pointermove", onMove);
          document.removeEventListener("pointerup", onEnd);
          document.removeEventListener("pointercancel", onEnd);
          document.body.classList.remove("is-resizing");
          handle.classList.remove("dragging");
          if (currentWidth !== startWidth) {
            this.store.updatePrefs({ [prefKey]: currentWidth });
          }
        };

        document.addEventListener("pointermove", onMove);
        document.addEventListener("pointerup", onEnd);
        document.addEventListener("pointercancel", onEnd);
      });

      handle.addEventListener("dblclick", () => {
        if (typeof window !== "undefined" && window.innerWidth < 1024) return;
        document.documentElement.style.setProperty(cssVar, `${defaultVal}px`);
        this.store.updatePrefs({ [prefKey]: defaultVal });
      });
    };

    attachResize({
      handle: this.elSidebarResizeHandle,
      min: 180,
      max: 420,
      defaultVal: 244,
      prefKey: "sidebarWidth",
      cssVar: "--sidebar-w",
      isDock: false,
    });
    attachResize({
      handle: this.elDockResizeHandle,
      min: 260,
      max: 640,
      defaultVal: 380,
      prefKey: "vaultDockWidth",
      cssVar: "--dock-w",
      isDock: true,
    });
  }

  applyPreferences() {
    const p = this.store.state.prefs;
    const root = document.documentElement;
    root.setAttribute("data-theme", p.theme || "synaptic");
    root.setAttribute("data-ui-style", p.uiStyle || "aerospace");
    root.setAttribute("data-sidebar-side", p.sidebarSide || "left");
    root.setAttribute("data-font", p.font || "space");
    root.setAttribute("data-radius", p.radius || "default");
    root.setAttribute("data-density", p.density || "comfortable");
    root.setAttribute("data-ticks", p.cornerTicks ? "on" : "off");
    root.setAttribute("data-scanlines", p.scanlines ? "on" : "off");
    root.setAttribute("data-pointer-light", p.pointerLight === false ? "off" : "on");
    root.setAttribute("data-contrast", p.highContrast ? "high" : "normal");
    root.setAttribute("data-reduced-motion", p.reducedMotion ? "on" : "off");
    root.setAttribute("data-reduce-transparency", p.reduceTransparency ? "on" : "off");
    root.setAttribute("data-enhanced-focus", p.enhancedFocus ? "on" : "off");
    root.setAttribute("data-readable-typo", p.readableTypography ? "on" : "off");
    root.setAttribute("data-large-targets", p.largeTargets ? "on" : "off");
    root.setAttribute("data-colorblind", p.colorblindMode || "none");
    root.setAttribute("data-anim-level", p.animLevel || "normal");
    root.setAttribute("data-card-hover", p.cardHoverFx || "tilt-3d");
    root.setAttribute("data-view-entrance", p.viewEntrance || "orbital-wave");
    const effectiveCursorFx =
      (p.cursorFx || "aura") === "aura" && p.ambientCursorAura === false ? "none" : p.cursorFx || "aura";
    root.setAttribute("data-cursor-fx", effectiveCursorFx);
    root.setAttribute("data-cursor-aura", effectiveCursorFx === "none" ? "off" : "on");
    root.setAttribute("data-ambient-fx", p.ambientFx || "none");
    root.setAttribute("data-theme-transition", p.themeTransition || "radial-wave");
    root.setAttribute("data-immersion-fx", p.immersionFx || "holodeck-halo");

    const themeMeta = THEMES.find((t) => t.id === p.theme);
    root.setAttribute("data-scheme", themeMeta?.mode === "light" ? "light" : "dark");

    const animSpeed = Math.max(0.5, Math.min(2.0, Number(p.animSpeed || 1)));
    root.style.setProperty("--spd", (1 / animSpeed).toFixed(3));

    // Theme-independent Blur, Glass & Glow Optics
    const blurPx = Math.max(0, Math.min(36, Number(p.surfaceBlur ?? 14)));
    const surfAlpha = Math.max(35, Math.min(100, Number(p.surfaceOpacity ?? 78)));
    const chromeAlpha = Math.max(30, Math.min(100, surfAlpha - 4));
    const satPct = Math.max(100, Math.min(220, Number(p.surfaceSaturate ?? 145)));
    const glowPct = Math.max(0, Math.min(100, Number(p.glowIntensity ?? 55)));
    const blurTargets = blurPx <= 0 ? "off" : p.blurTargets || "all";
    const glowStyle = glowPct <= 0 ? "off" : p.glowStyle || "dual";

    root.setAttribute("data-blur-targets", blurTargets);
    root.setAttribute("data-glow-style", glowStyle);
    root.style.setProperty("--fx-blur", `${blurPx}px`);
    root.style.setProperty("--fx-saturate", `${satPct}%`);
    root.style.setProperty("--fx-surface-alpha", `${surfAlpha}%`);
    root.style.setProperty("--fx-chrome-alpha", `${chromeAlpha}%`);
    root.style.setProperty("--fx-glow", (glowPct / 100).toFixed(2));
    root.style.setProperty("--fx-glow-px", `${Math.round((glowPct / 100) * 34)}px`);
    root.style.setProperty("--fx-glow-alpha", `${Math.round(glowPct * 0.48)}%`);
    root.style.setProperty("--fx-glow-soft-alpha", `${Math.round(glowPct * 0.24)}%`);
    root.style.setProperty("--fx-glow-color", p.glowColorOverride || "var(--accent)");
    root.style.setProperty("--fx-glow-color2", p.glowColorOverride || "var(--secondary)");

    const scaleNum = Math.max(0.8, Math.min(1.3, Number(p.uiScale || 100) / 100));
    root.style.setProperty("--ui-scale", String(scaleNum));

    const sidebarW = Math.max(180, Math.min(420, Number(p.sidebarWidth || 244)));
    const dockW = Math.max(260, Math.min(640, Number(p.vaultDockWidth || 380)));
    root.style.setProperty("--sidebar-w", `${sidebarW}px`);
    root.style.setProperty("--dock-w", `${dockW}px`);

    const isRight = p.sidebarSide === "right";
    if (this.elSidebarCollapseIcon) {
      this.elSidebarCollapseIcon.textContent = isRight ? "dock_to_right" : "dock_to_left";
    }
    if (this.elSidebarExpandIcon) {
      this.elSidebarExpandIcon.textContent = isRight ? "dock_to_left" : "dock_to_right";
    }

    if (p.pointerLight === false) {
      document.querySelectorAll(".panel").forEach((panel) => {
        panel.style.removeProperty("--mx");
        panel.style.removeProperty("--my");
      });
    }

    if (this.elToastStack) {
      this.elToastStack.setAttribute("data-pos", p.notifPosition || "bottom-right");
    }

    // Load optional Google Fonts (Syne, Outfit, Fira Code, DM Sans / Instrument Serif) on demand
    const fontHref = FONT_GOOGLE_URLS[p.font];
    if (fontHref && typeof document !== "undefined" && document.head) {
      const fid = `oros-font-${p.font}`;
      if (!document.getElementById(fid)) {
        const link = document.createElement("link");
        link.id = fid;
        link.rel = "stylesheet";
        link.href = fontHref;
        document.head.appendChild(link);
      }
    }

    if (p.accent) {
      root.setAttribute("data-custom-accent", "on");
      root.style.setProperty("--custom-accent", p.accent);
    } else {
      root.removeAttribute("data-custom-accent");
      root.style.removeProperty("--custom-accent");
    }

    if (p.secondary) {
      root.setAttribute("data-custom-secondary", "on");
      root.style.setProperty("--custom-secondary", p.secondary);
    } else {
      root.removeAttribute("data-custom-secondary");
      root.style.removeProperty("--custom-secondary");
    }

    const bgKey = `${p.bgMode || "grid"}|${p.bgIntensity ?? 55}|${p.bgSpeed ?? 1}`;
    const bgThemeKey = `${p.theme || ""}|${p.accent || ""}|${p.secondary || ""}|${Boolean(p.reducedMotion)}|${p.animLevel || "normal"}`;
    if (bgKey !== this._lastBgKey) {
      this._lastBgKey = bgKey;
      this._lastBgThemeKey = bgThemeKey;
      this.bgEngine.setConfig(p.bgMode, p.bgIntensity, p.bgSpeed);
    } else if (bgThemeKey !== this._lastBgThemeKey) {
      this._lastBgThemeKey = bgThemeKey;
      this.bgEngine.refresh?.();
    }
  }

  syncShellIndicators() {
    const state = this.store.state;
    const lifeId = this.lifeState.getState();
    const meta = LIFE_STATES[lifeId] || LIFE_STATES.idle;

    // Passive life indicator (hidden in normal idle)
    if (this.elHeaderLifePill) {
      if (meta.showPill) {
        this.elHeaderLifePill.classList.remove("hidden");
        this.elHeaderLifePill.innerHTML = `<span class="header-life-dot"></span><span>${esc(meta.label.toUpperCase())}</span>`;
      } else {
        this.elHeaderLifePill.classList.add("hidden");
        this.elHeaderLifePill.innerHTML = "";
      }
    }

    if (this.elPresenceLabel) {
      const nextPresence = lifeId === "offline" ? "NÚCLEO OFFLINE" : "CORE 14.8 Hz · WAKE ATIVO";
      if (nextPresence !== this._lastPresenceText) {
        this._lastPresenceText = nextPresence;
        this._stopPresenceFx?.();
        this._stopPresenceFx = scrambleReveal(this.elPresenceLabel, nextPresence, { store: this.store, durationMs: 220 });
      }
    }

    const pendingCount = this.store.getPendingTasksCount();
    if (this.elTasksBadge) {
      this.elTasksBadge.textContent = String(pendingCount);
      this.elTasksBadge.classList.toggle("hidden", pendingCount === 0);
    }

    const unread = state.notifications.filter((n) => n.unread).length;
    if (this.elNotifBadge) {
      this.elNotifBadge.textContent = String(unread);
      this.elNotifBadge.classList.toggle("hidden", unread === 0);
    }
  }

  setSystemFeedback(state, detail = "") {
    const labels = {
      checking: "Verificando sistema",
      online: "Sistema conectado",
      degraded: "Sistema parcial",
      offline: "Sistema indisponível",
      error: "Falha na verificação",
    };
    const label = labels[state] || "Sistema · aguardando";
    if (!this.elSystemStatus) return;
    this.elSystemStatus.dataset.state = state || "unknown";
    this.elSystemStatus.title = detail || label;
    if (this.elSystemStatusLabel) this.elSystemStatusLabel.textContent = label;
  }

  _renderNotifPopover() {
    const notifs = this.store.state.notifications;
    this.elNotifPopover.innerHTML = `
      <div class="panel-head">
        <span class="kicker">CENTRAL O.R.O.S. (${notifs.length})</span>
        <button type="button" id="mark-notifs-read" class="btn btn-sm btn-ghost">Marcar lidas</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:8px;max-height:300px;overflow-y:auto;">
        ${notifs
          .map(
            (n) => `
          <button type="button" data-notif-route="${esc(n.route || "dashboard")}" class="panel-quiet" style="text-align:left;display:flex;flex-direction:column;gap:3px;">
            <div style="display:flex;justify-content:space-between;gap:8px;width:100%;">
              <span class="mono" style="font-size:10px;color:var(--accent);">O.R.O.S. · ${esc(n.module || "Sistema")} · ${esc(n.time)}</span>
              <span class="badge ${n.level === "warning" ? "badge-warning" : n.level === "success" ? "badge-success" : ""}">${esc(n.statusLabel || n.level)}</span>
            </div>
            <strong style="font-size:var(--text-xs);">${esc(n.title)}</strong>
            <span style="font-size:var(--text-xs);color:var(--text-soft);">${esc(n.detail)}</span>
          </button>`
          )
          .join("")}
      </div>
    `;
    this.elNotifPopover.querySelector("#mark-notifs-read")?.addEventListener("click", () => {
      this.store.markAllNotificationsRead();
      this._renderNotifPopover();
    });
    this.elNotifPopover.querySelectorAll("[data-notif-route]").forEach((btn) => {
      btn.addEventListener("click", () => {
        this.elNotifPopover.classList.add("hidden");
        this.navigate(btn.getAttribute("data-notif-route"));
      });
    });
  }

  openVaultDock(noteId) {
    if (noteId) this.store.state.activeDockNoteId = noteId;
    this.lifeState.pulseAttention("Vault Dock");
    this._fillDockFields();
    const isMobile = typeof window !== "undefined" && window.innerWidth < 1024;
    this.elDockBackdrop?.classList.toggle("hidden", !isMobile);
    this.elDock.classList.add("open");
    this.elDock.setAttribute("aria-hidden", "false");
    this.elDockTrigger?.setAttribute("aria-pressed", "true");
  }

  closeVaultDock() {
    this.elDockBackdrop?.classList.add("hidden");
    this.elDock.classList.remove("open");
    this.elDock.setAttribute("aria-hidden", "true");
    this.elDockTrigger?.setAttribute("aria-pressed", "false");
  }

  _fillDockFields() {
    const notes = this.store.state.notes;
    this.elDockSelect.innerHTML = notes
      .map((n) => `<option value="${esc(n.id)}">${esc(n.folder)}/${esc(n.title)}</option>`)
      .join("");
    const active = notes.find((n) => n.id === this.store.state.activeDockNoteId) || notes[0];
    if (!active) return;
    this.store.state.activeDockNoteId = active.id;
    this.elDockSelect.value = active.id;
    this.elDockTitle.textContent = active.title;
    this.elDockBody.value = active.content;
  }

  applyThemePatch(patch, originEvent = null) {
    if (!patch || typeof patch !== "object") return;
    if (isMotionDisabled(this.store)) {
      this.store.updatePrefs(patch);
      return;
    }

    const root = document.documentElement;
    const mode = this.store.state.prefs.themeTransition || "radial-wave";
    if (mode !== "smooth-fade" && typeof document.startViewTransition === "function" && typeof root.animate === "function") {
      const w = window.innerWidth || 1280;
      const h = window.innerHeight || 720;
      const x = Number.isFinite(originEvent?.clientX) ? originEvent.clientX : w / 2;
      const y = Number.isFinite(originEvent?.clientY) ? originEvent.clientY : h / 2;
      const endRadius = Math.hypot(Math.max(x, w - x), Math.max(y, h - y));

      let keyframes = {
        clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${endRadius.toFixed(1)}px at ${x}px ${y}px)`],
      };
      let dur = 460;
      if (mode === "orbital-iris") {
        const cx = Math.round(w / 2);
        const cy = Math.round(h / 2);
        const r = Math.hypot(cx, cy);
        keyframes = {
          clipPath: [`circle(0px at ${cx}px ${cy}px)`, `circle(${r.toFixed(1)}px at ${cx}px ${cy}px)`],
        };
      } else if (mode === "curtain-wipe") {
        keyframes = {
          clipPath: ["inset(0 100% 0 0)", "inset(0 0% 0 0)"],
        };
        dur = 420;
      } else if (mode === "shutter-split") {
        keyframes = {
          clipPath: ["inset(50% 0 50% 0)", "inset(0% 0 0% 0)"],
        };
        dur = 400;
      } else if (mode === "prism-blur") {
        keyframes = [
          { opacity: 0.15, filter: "blur(10px) saturate(1.6)" },
          { opacity: 1, filter: "blur(0px) saturate(1)" },
        ];
        dur = 420;
      }

      try {
        const vt = document.startViewTransition(() => {
          this.store.updatePrefs(patch);
        });
        vt.ready
          .then(() => {
            root.animate(keyframes, {
              duration: dur,
              easing: "cubic-bezier(0.16, 1, 0.3, 1)",
              pseudoElement: "::view-transition-new(root)",
            });
          })
          .catch(() => {});
        return;
      } catch {
        // Fallback to class transition below
      }
    }

    root.classList.add("theme-anim");
    this.store.updatePrefs(patch);
    clearTimeout(this._themeAnimTimer);
    this._themeAnimTimer = setTimeout(() => root.classList.remove("theme-anim"), 420);
  }

  openCommandPalette() {
    clearTimeout(this._cmdCloseTimer);
    this.elCmdBackdrop.classList.remove("closing");
    this.lifeState.pulseAttention("Paleta Ctrl+K");
    this.elCmdBackdrop.classList.remove("hidden");
    this.elCmdInput.value = "";
    this._cmdActiveIdx = 0;
    this._renderCommandResults("");
    requestAnimationFrame(() => this.elCmdInput.focus());
  }

  closeCommandPalette() {
    if (this.elCmdBackdrop.classList.contains("hidden")) return;
    if (isMotionDisabled(this.store)) {
      this.elCmdBackdrop.classList.add("hidden");
      this.elCmdBackdrop.classList.remove("closing");
      return;
    }
    this.elCmdBackdrop.classList.add("closing");
    clearTimeout(this._cmdCloseTimer);
    this._cmdCloseTimer = setTimeout(() => {
      this.elCmdBackdrop.classList.add("hidden");
      this.elCmdBackdrop.classList.remove("closing");
    }, 160);
  }

  _syncCmdActive() {
    const btns = this.elCmdResults?.querySelectorAll("[data-cmd-idx]") || [];
    btns.forEach((btn, idx) => {
      const on = idx === this._cmdActiveIdx;
      btn.classList.toggle("active", on);
      if (on) btn.scrollIntoView({ block: "nearest" });
    });
  }

  _renderCommandResults(query) {
    const q = query.trim().toLowerCase();
    const items = [];

    MODULES.forEach((m, i) => {
      items.push({
        group: "MÓDULO",
        label: `${String(i + 1).padStart(2, "0")}. ${m.label}`,
        hint: m.subtitle,
        action: () => this.navigate(m.id),
      });
    });
    this.store.state.notes.forEach((n) => {
      items.push({
        group: "VAULT",
        label: n.title,
        hint: `${n.folder}/ · ${n.status}`,
        action: () => this.openVaultDock(n.id),
      });
    });
    this.store.state.projects.forEach((p) => {
      items.push({
        group: "PROJETO",
        label: p.name,
        hint: `${p.branch} · ${p.statusLabel}`,
        action: () => this.navigate("projects"),
      });
    });
    items.push({
      group: "SISTEMA",
      label: "Abrir Tela Inicial de Boas-Vindas (JARVIS)",
      hint: "Cockpit com relógio, núcleo e briefing tático",
      action: () => this.openWelcome(),
    });
    items.push({
      group: "SISTEMA",
      label: "Reproduzir Sequência de Boot",
      hint: `Estilo atual: ${this.store.state.prefs.bootStyle || "jarvis-hud"}`,
      action: () => this.previewBoot(this.store.state.prefs.bootStyle),
    });
    items.push({
      group: "SISTEMA",
      label: "Admirar Fundo Animado (Modo Limpo)",
      hint: "Oculta a interface temporariamente para visualizar o Canvas 2D",
      action: () => this.toggleAdmireBg(true),
    });
    THEMES.forEach((t) => {
      items.push({
        group: "PACOTE",
        label: `Pacote: ${t.name}`,
        hint: `${t.cat} · ${t.desc}`,
        action: () => {
          const asPack = this.store.state.prefs.applyThemeAsPack !== false;
          this.store.updatePrefs(asPack ? getThemePackPatch(t.id) : { theme: t.id, accent: "", secondary: "" });
          if (asPack) {
            const dashPatch = getThemeDashboardPatch(t.id);
            if (dashPatch) this.store.updateDashboardConfig(dashPatch);
          }
        },
      });
    });
    BACKGROUND_MODES.forEach((b) => {
      items.push({
        group: "FUNDO",
        label: `Fundo: ${b.name}`,
        hint: `${b.cat} · ${b.desc}`,
        action: () => this.store.updatePrefs({ bgMode: b.id }),
      });
    });
    KINETIC_PRESETS.forEach((kp) => {
      items.push({
        group: "CINÉTICO",
        label: `Preset Cinético: ${kp.name}`,
        hint: kp.desc,
        action: () => this.applyThemePatch(kp.patch),
      });
    });
    IMMERSION_FX_MODES.forEach((im) => {
      items.push({
        group: "CINÉTICO",
        label: `Imersão FX: ${im.name}`,
        hint: im.desc,
        action: () => {
          this.store.updatePrefs({ immersionFx: im.id });
          this.navigate("immersion");
        },
      });
    });
    OPTICS_PRESETS.forEach((op) => {
      items.push({
        group: "ÓPTICA",
        label: `Vidro & Glow: ${op.name}`,
        hint: op.desc,
        action: () => this.store.updatePrefs(op.patch),
      });
    });

    const filtered = q
      ? items.filter((it) => it.label.toLowerCase().includes(q) || it.hint.toLowerCase().includes(q) || it.group.toLowerCase().includes(q))
      : items.slice(0, 14);
    this._cmdFiltered = filtered;
    this._cmdActiveIdx = Math.min(this._cmdActiveIdx, Math.max(0, filtered.length - 1));

    if (!filtered.length) {
      this.elCmdResults.innerHTML = `<p style="padding:16px;text-align:center;color:var(--text-muted);font-size:var(--text-xs);">Nenhum resultado para "${esc(query)}".</p>`;
      return;
    }

    this.elCmdResults.innerHTML = filtered
      .map(
        (it, idx) => `
      <button type="button" class="cmd-item ${idx === 0 ? "active" : ""}" data-cmd-idx="${idx}">
        <span>
          <strong style="font-size:var(--text-sm);display:block;">${esc(it.label)}</strong>
          <small style="color:var(--text-muted);font-size:var(--text-xs);">${esc(it.hint)}</small>
        </span>
        <span class="badge">${esc(it.group)}</span>
      </button>`
      )
      .join("");

    this.elCmdResults.querySelectorAll("[data-cmd-idx]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const idx = Number(btn.getAttribute("data-cmd-idx"));
        this.closeCommandPalette();
        filtered[idx]?.action();
      });
    });
  }

  /**
   * Notificações com personalidade do O.R.O.S. (9 estilos + 5 posições + Web Audio):
   */
  _setToastCompact(card, compact) {
    const nextState = compact ? "compact" : "expanded";
    if (card.dataset.toastState === nextState) return;
    if (isMotionDisabled(this.store)) {
      card.dataset.toastState = nextState;
      card.style.height = "";
      return;
    }
    const fromHeight = card.getBoundingClientRect().height;
    card.style.height = `${fromHeight}px`;
    card.dataset.toastState = nextState;
    const targetHeight = compact ? 44 : card.scrollHeight;
    clearTimeout(card._toastResizeTimer);
    requestAnimationFrame(() => {
      if (card.isConnected) card.style.height = `${targetHeight}px`;
    });
    card._toastResizeTimer = setTimeout(() => {
      if (card.isConnected) card.style.height = "";
    }, 260);
  }

  _syncToastStack() {
    if (!this.elToastStack) return;
    const cards = [...this.elToastStack.children].filter((card) => !card.dataset.toastExiting);
    const newest = cards.at(-1);
    cards.forEach((card) => this._setToastCompact(card, card !== newest));
  }

  notifyUser(arg1, detailArg = "", levelArg = "info") {
    const opts =
      typeof arg1 === "object" && arg1 !== null
        ? arg1
        : { title: arg1, detail: detailArg, level: levelArg };

    const prefs = this.store.state.prefs;
    const title = opts.title || "Comunicação do O.R.O.S.";
    const detail = opts.detail || "";
    const level = opts.level || "info";
    const moduleName = opts.module || MODULES.find((m) => m.id === this.currentRoute)?.label || "Sistema";
    const statusLabel =
      opts.statusLabel || (level === "success" ? "Concluído" : level === "warning" ? "Atenção" : level === "danger" ? "Crítico" : "Aviso");
    const actions = Array.isArray(opts.actions) ? opts.actions : [];
    const forcePreview = Boolean(opts.forcePreview);

    this.store.pushNotification({
      title,
      detail,
      level,
      route: opts.route || this.currentRoute,
      module: moduleName,
      statusLabel,
    });

    if (this.elBellBtn && !isMotionDisabled(this.store)) {
      this.elBellBtn.classList.remove("ring");
      void this.elBellBtn.offsetWidth;
      this.elBellBtn.classList.add("ring");
    }
    if (this.elNotifBadge && !isMotionDisabled(this.store)) {
      this.elNotifBadge.classList.remove("pop");
      void this.elNotifBadge.offsetWidth;
      this.elNotifBadge.classList.add("pop");
    }

    playSoundCue(`notif-${level}`, prefs);

    // Respect Focus Cognitive Shield when in active deep work unless previewing
    const focus = this.store.state.focus;
    if (!forcePreview && focus.running && focus.shieldMuteNotifs && level !== "warning" && level !== "danger") {
      return;
    }

    let mode = opts.styleOverride || prefs.notifStyle || "cosmic-pill";
    if (mode === "toast-br") mode = "hud-telemetry";
    if (mode === "pill") mode = "dynamic-island";
    if (mode === "glass-modern") mode = "spatial-glass";
    if (mode === "silent" && !forcePreview) return;
    if (mode === "silent" && forcePreview) mode = "cosmic-pill";

    const durationMs = Math.max(2500, Math.min(10000, Number(prefs.notifDurationMs || 5200)));
    const toneColor =
      level === "success"
        ? "var(--state-success)"
        : level === "warning"
          ? "var(--state-warning)"
          : level === "danger"
            ? "var(--state-danger)"
            : "var(--accent)";
    const badgeCls =
      level === "warning" ? "badge-warning" : level === "danger" ? "badge-danger" : level === "success" ? "badge-success" : "badge-accent";
    const iconName =
      level === "success" ? "check_circle" : level === "warning" ? "warning" : level === "danger" ? "error" : "bolt";

    if (mode === "banner" && this.elBannerSlot) {
      clearTimeout(this._bannerTimer);
      this.elBannerSlot.className = "notif-banner";
      this.elBannerSlot.innerHTML = `
        <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
          <span class="material-symbols-outlined" style="color:${toneColor};" aria-hidden="true">${iconName}</span>
          <span class="badge ${badgeCls}">${esc(statusLabel)}</span>
          <span><strong>O.R.O.S. · ${esc(moduleName)}:</strong> ${esc(title)} ${detail ? `<span style="color:var(--text-soft);">· ${esc(detail)}</span>` : ""}</span>
        </div>
        <div class="chip-row">
          ${actions.map((a, i) => `<button type="button" class="btn btn-sm btn-primary" data-banner-act="${i}">${esc(a.label)}</button>`).join("")}
          <button type="button" class="btn btn-sm btn-ghost" id="close-banner-notif">Fechar</button>
        </div>
      `;
      actions.forEach((a, i) => {
        this.elBannerSlot.querySelector(`[data-banner-act="${i}"]`)?.addEventListener("click", () => {
          this.elBannerSlot.className = "hidden";
          a.onClick?.();
        });
      });
      this.elBannerSlot.querySelector("#close-banner-notif")?.addEventListener("click", () => {
        this.elBannerSlot.className = "hidden";
      });
      this._bannerTimer = setTimeout(() => {
        this.elBannerSlot.className = "hidden";
      }, durationMs + 1200);
      return;
    }

    if (!this.elToastStack) return;
    this.elToastStack.setAttribute("data-pos", prefs.notifPosition || "bottom-right");

    const card = document.createElement("div");
    card.className = "oros-notif-card";
    card.setAttribute("data-notif-style", mode);
    card.style.setProperty("--notif-tone", toneColor);
    card.style.setProperty("--notif-dur", `${durationMs}ms`);

    const prefixMeta = mode === "terminal-log" ? `[O.R.O.S.://${moduleName.toUpperCase()}]` : `O.R.O.S. · ${moduleName}`;
    const actionsHtml = `
      <div class="oros-notif-actions">
        ${actions.map((a, i) => `<button type="button" class="btn btn-sm btn-primary" data-toast-act="${i}">${esc(a.label)}</button>`).join("")}
        <button type="button" class="btn btn-sm btn-ghost" data-toast-dismiss>${actions.length ? "Mais tarde" : "Fechar"}</button>
      </div>
    `;

    if (mode === "cosmic-pill") {
      card.innerHTML = `
        <div class="oros-notif-row">
          <div class="oros-notif-icon-badge" aria-hidden="true">
            <span class="material-symbols-outlined" style="font-size:16px;">${iconName}</span>
          </div>
          <div style="flex:1;min-width:0;display:flex;flex-direction:column;gap:2px;">
            <div class="oros-notif-meta">
              <strong class="oros-notif-origin" style="color:var(--text);">${esc(prefixMeta)}</strong>
              <span>·</span>
              <span style="color:${toneColor};">${esc(statusLabel)}</span>
            </div>
            <strong style="font-size:var(--text-sm);">${esc(title)}</strong>
            ${detail ? `<span style="font-size:var(--text-xs);color:var(--text-soft);">${esc(detail)}</span>` : ""}
          </div>
          <span class="material-symbols-outlined" style="font-size:17px;color:var(--text-muted);" aria-hidden="true">chevron_right</span>
        </div>
        ${actionsHtml}
        <div class="oros-notif-progress" aria-hidden="true"></div>
      `;
    } else if (mode === "minimal-dot") {
      card.innerHTML = `
        <div class="oros-notif-row" style="align-items:flex-start;">
          <span class="oros-notif-dot" style="margin-top:5px;" aria-hidden="true"></span>
          <div style="flex:1;min-width:0;display:flex;flex-direction:column;gap:3px;">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
              <strong style="font-size:var(--text-sm);">${esc(title)}</strong>
              <span class="mono" style="font-size:10px;color:var(--text-muted);">Agora</span>
            </div>
            ${detail ? `<span style="font-size:var(--text-xs);color:var(--text-soft);">${esc(detail)}</span>` : ""}
            <span class="mono oros-notif-origin" style="font-size:10px;color:var(--text-muted);">${esc(prefixMeta)}</span>
          </div>
        </div>
        ${actionsHtml}
        <div class="oros-notif-progress" aria-hidden="true"></div>
      `;
    } else {
      card.innerHTML = `
        <div class="oros-notif-head">
          <div class="oros-notif-meta">
            <span class="material-symbols-outlined" style="font-size:15px;color:${toneColor};" aria-hidden="true">${iconName}</span>
            <strong class="oros-notif-origin" style="color:var(--text);">${esc(prefixMeta)}</strong>
            <span>·</span>
            <span>Agora</span>
          </div>
          <span class="badge ${badgeCls}">${esc(statusLabel)}</span>
        </div>
        <strong style="font-size:var(--text-sm);">${esc(title)}</strong>
        ${detail ? `<span style="font-size:var(--text-xs);color:var(--text-soft);">${esc(detail)}</span>` : ""}
        ${actionsHtml}
        <div class="oros-notif-progress" aria-hidden="true"></div>
      `;
    }

    card.insertAdjacentHTML("afterbegin", `
      <button type="button" class="oros-notif-compact" data-toast-compact-open aria-label="Ver notificação: ${esc(title)}">
        <span class="material-symbols-outlined" aria-hidden="true">${iconName}</span>
        <span class="oros-notif-compact-title">${esc(title)}</span>
        <span class="material-symbols-outlined oros-notif-compact-arrow" aria-hidden="true">chevron_right</span>
      </button>
    `);

    let closed = false;
    let timerId;
    const dismiss = (overflow = false) => {
      if (closed) return;
      closed = true;
      clearTimeout(timerId);
      clearTimeout(card._toastResizeTimer);
      card.dataset.toastExiting = "true";
      if (overflow && !isMotionDisabled(this.store)) {
        const rect = card.getBoundingClientRect();
        const ghost = card.cloneNode(true);
        Object.assign(ghost.style, {
          position: "fixed", left: `${rect.left}px`, top: `${rect.top}px`,
          width: `${rect.width}px`, height: `${rect.height}px`,
          margin: "0", pointerEvents: "none", zIndex: "71",
        });
        document.body.appendChild(ghost);
        card.remove();
        this._syncToastStack();
        animateToastExit(ghost, this.store, () => ghost.remove());
        return;
      }
      this._syncToastStack();
      animateToastExit(card, this.store, () => {
        card.remove();
        this._syncToastStack();
      });
    };
    card._toastDismiss = dismiss;
    actions.forEach((a, i) => {
      card.querySelector(`[data-toast-act="${i}"]`)?.addEventListener("click", () => {
        dismiss(false);
        a.onClick?.();
      });
    });
    card.querySelector("[data-toast-dismiss]")?.addEventListener("click", () => dismiss(false));
    card.querySelector("[data-toast-compact-open]")?.addEventListener("click", (event) => {
      event.stopPropagation();
      if (!this.elNotifPopover) return;
      this._renderNotifPopover();
      this.elNotifPopover.classList.remove("hidden");
    });
    this.elToastStack.appendChild(card);
    this._syncToastStack();
    while (this.elToastStack.children.length > 5) {
      this.elToastStack.firstElementChild?._toastDismiss?.(true);
    }
    const originEl = card.querySelector(".oros-notif-origin");
    if (originEl) scrambleReveal(originEl, prefixMeta, { store: this.store, durationMs: 180 });
    timerId = setTimeout(() => dismiss(false), durationMs);
  }

  openWelcome() {
    return openWelcomeScreen({
      overlayEl: document.getElementById("welcome-overlay"),
      store: this.store,
      lifeState: this.lifeState,
      onEnter: (route) => {
        if (route && route !== this.currentRoute) {
          this.navigate(route);
        } else {
          this.navigateFromHash();
        }
      },
    });
  }

  toggleAdmireBg(forceState) {
    const active = typeof forceState === "boolean" ? forceState : !document.body.classList.contains("admire-bg");
    document.body.classList.toggle("admire-bg", active);
    document.getElementById("admire-exit-btn")?.classList.toggle("hidden", !active);
    return active;
  }

  openConfigSection(sectionId) {
    this.pendingConfigTab = sectionId || "arquitetura";
    if (this.currentRoute === "config") {
      this.navigate("config", false);
    } else {
      this.navigate("config");
    }
  }

  async previewBoot(bootId, fast = false) {
    const p = this.store.state.prefs;
    await playBootSequence({
      overlayEl: document.getElementById("boot-overlay"),
      bootStyle: bootId || p.bootStyle || "jarvis-hud",
      speed: p.bootSpeed || "balanced",
      store: this.store,
      fast,
    });
  }

  navigateFromHash() {
    const raw = (window.location.hash || "#dashboard").replace(/^#/, "").trim();
    if (raw === "logs" || raw === "pulse" || raw === "atividade") {
      window.location.replace("#activity");
      return;
    }
    const match = MODULES.find((m) => m.id === raw);
    this.navigate(match ? match.id : "dashboard", false);
  }

  navigate(routeId, updateHash = true) {
    const mod = MODULES.find((m) => m.id === routeId) || MODULES[0];
    if (mod.id === this.currentRoute && this.elViewRoot?.childElementCount) return;
    if (updateHash && window.location.hash !== `#${mod.id}`) {
      window.location.hash = `#${mod.id}`;
      return;
    }
    const initialPageLoad = !this._hasRenderedView;
    if (!initialPageLoad) {
      this._detachViewContentFx?.();
      this._detachViewContentFx = null;
    }

    const prevIdx = MODULES.findIndex((m) => m.id === this.currentRoute);
    const nextIdx = MODULES.findIndex((m) => m.id === mod.id);
    const navDirection = prevIdx < 0 || nextIdx >= prevIdx ? 1 : -1;

    if (mod.id === "knowledge" && this.currentRoute !== "knowledge") {
      this.sidebarKnowledgeExpanded = false;
    }
    this.currentRoute = mod.id;
    document.documentElement.setAttribute("data-route", mod.id);
    this.elViewRoot?.setAttribute("aria-busy", "true");
    this._syncSidebarCompact();
    triggerRouteBar(this.elRouteBar, this.store);
    playSoundCue("nav", this.store.state.prefs);

    document.title = `O.R.O.S. v2 : ${mod.label}`;
    this._stopHeaderFx.forEach((fn) => fn?.());
    const terminalTitle = ["cyber-terminal", "crt-phosphor"].includes(this.store.state.prefs.uiStyle)
      || this.store.state.prefs.theme === "terminal-zsh";
    this._stopHeaderFx = [
      initialPageLoad && terminalTitle
        ? typewriteOnce(this.elHeaderTitle, mod.label, { store: this.store, speedMs: 26, keepCursor: false })
        : scrambleReveal(this.elHeaderTitle, mod.label, { store: this.store, durationMs: 220 }),
      scrambleReveal(this.elHeaderSub, mod.subtitle, { store: this.store, durationMs: 260 }),
    ];

    document.querySelectorAll("#global-nav .nav-item").forEach((link) => {
      const active = link.getAttribute("data-route") === mod.id;
      if (active) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    });
    requestAnimationFrame(() => this._sidebarChoreo?.syncActiveBar());

    const renderer = this.views[mod.id];
    transitionView(
      this.elViewRoot,
      () => {
        if (typeof this.currentCleanup === "function") {
          try {
            this.currentCleanup();
          } catch (err) {
            console.error("[View cleanup error]", err);
          }
          this.currentCleanup = null;
        }
        if (typeof renderer === "function") {
          try {
            this.currentCleanup =
              renderer(this.elViewRoot, {
                store: this.store,
                lifeState: this.lifeState,
                shell: this,
                esc,
              }) || null;
          } catch (err) {
            console.error("[View render error]", err);
            this.elViewRoot.innerHTML = `<section class="panel" role="alert"><h2 class="panel-title">Não foi possível abrir ${esc(mod.label)}</h2><p style="color:var(--text-soft);">O módulo encontrou um erro ao iniciar. Tente reabrir ou escolha outro módulo.</p></section>`;
          }
        }
        if (initialPageLoad) this._detachViewContentFx = attachViewContentFx(this.elViewRoot, this.store);
        this._hasRenderedView = true;
        this.elViewRoot?.setAttribute("aria-busy", "false");
        this.elViewRoot?.blur?.();
      },
      this.store,
      { direction: navDirection }
    );
  }
}
