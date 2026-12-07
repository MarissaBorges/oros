document.addEventListener("DOMContentLoaded", () => {
  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

  const state = {
    view: "home",
    conversationId: null,
    conversations: [],
    currentNote: null,
    recentNotes: [],
    recentProjects: [],
    projects: [],
    notes: [],
    windows: [],
    voiceReply: false,
    coreState: "idle",
    activeModel: "local",
    notificationsPaused: false,
    currentAudio: null,
    currentAudioUrl: null,
    lastHomeReply: "",
    voiceWarmed: false,
    studioInitialized: false,
    loadedAt: { summary: 0, chat: 0, vault: 0, projects: 0, desktop: 0 },
    inFlight: {},
  };

  const CACHE_TTL_MS = 30000;
  const isStale = (key) => !state.loadedAt[key] || (Date.now() - state.loadedAt[key]) > CACHE_TTL_MS;
  let voiceController = null;

  const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#039;",
  }[char]));

  const toast = (message, icon = "sparkle", opts = {}) => {
    const region = $("#toast-region");
    if (!region) return;
    const style = preferences?.notificationStyle || "aerospace-alert";
    const level = opts.level || (icon === "warning-circle" ? "warning" : icon === "palette" ? "ai" : "info");
    window.orosSound?.playNotify?.(level);
    let item;
    if (window.createOrosNotificationEl) {
      item = window.createOrosNotificationEl({
        title: opts.title || message,
        message: opts.title ? message : (opts.detail || ""),
        icon,
        level,
        code: opts.code || "",
        style,
        duration: opts.duration || 3600,
      });
    } else {
      item = document.createElement("div");
      item.className = "toast";
      item.innerHTML = `<i class="ph ph-${icon}"></i><span>${escapeHtml(message)}</span>`;
    }
    region.appendChild(item);
    while (region.children.length > 4) region.firstElementChild?.remove();
    setTimeout(() => item.remove(), opts.duration || 3600);
  };

  function getCoreFrames() {
    return $$("#oros-core-frame,#chat-oros-core,#chamber-oros-core").filter((f) => f.getAttribute("src"));
  }

  function ensureCoreFrameLoaded(frameId) {
    const frame = $(`#${frameId}`);
    if (!frame) return;
    if (!frame.getAttribute("src") && frame.dataset.src) {
      frame.addEventListener(
        "load",
        () => {
          setOrosCoreState(state.coreState || "idle");
          syncCorePlayback();
        },
        { once: true },
      );
      frame.setAttribute("src", frame.dataset.src);
    }
  }

  function warmupVoiceOnce() {
    if (state.voiceWarmed) return;
    state.voiceWarmed = true;
    fetch("/api/voice/warmup", { method: "POST" }).catch(() => {});
  }

  function fireAllCorePings() {
    window.orosSound?.playPing?.();
    getCoreFrames().forEach((frame) => {
      frame.contentWindow?.postMessage({ type: "OROS_PING" }, "*");
    });
  }

  function syncCorePlayback() {
    const hidden = document.hidden;
    const pairs = [
      ["#oros-core-frame", "home"],
      ["#chat-oros-core", "chat"],
      ["#chamber-oros-core", "core"],
    ];
    pairs.forEach(([sel, targetView]) => {
      const frame = $(sel);
      if (frame?.getAttribute("src")) {
        frame.contentWindow?.postMessage({ type: "OROS_PAUSE", paused: hidden || state.view !== targetView }, "*");
      }
    });
  }

  function emitCoreAudioLevel(level = 0, low = 0, mid = 0, high = 0, active = false) {
    getCoreFrames().forEach((frame) => {
      frame.contentWindow?.postMessage(
        { type: "OROS_AUDIO_LEVEL", level, low, mid, high, active },
        "*",
      );
    });
  }

  function setOrosCoreState(cognitiveState, playTone = false) {
    const prev = state.coreState;
    state.coreState = cognitiveState;
    document.body.dataset.coreState = cognitiveState || "idle";
    if (playTone && prev !== cognitiveState) {
      window.orosSound?.playStateChange?.(cognitiveState);
    }
    const labels = {
      idle: "STATE // IDLE",
      listening: "STATE // LISTENING",
      processing: "STATE // PROCESSING",
      speaking: "STATE // SPEAKING",
    };
    const hudLabels = {
      idle: "ESTADO // REPOUSO_ESTÁVEL",
      listening: "ESTADO // CAPTANDO_VOZ",
      processing: "ESTADO // ORQUESTRAÇÃO_LOCAL",
      speaking: "ESTADO // MODULAÇÃO_VOCAL",
    };
    if ($("#core-hud-label")) {
      $("#core-hud-label").textContent = labels[cognitiveState] || "STATE // IDLE";
    }
    if ($("#chamber-state-hud")) {
      $("#chamber-state-hud").textContent = hudLabels[cognitiveState] || hudLabels.idle;
    }
    const dockLabels = {
      idle: "Clique no núcleo para falar",
      listening: "Ouvindo...",
      processing: "Processando...",
      speaking: "Falando...",
    };
    if ($("#immersive-state-pill")) {
      $("#immersive-state-pill").textContent = dockLabels[cognitiveState] || "Pronto";
    }
    const isListening = cognitiveState === "listening";
    const isSpeaking = cognitiveState === "speaking";
    $("#immersive-mic-btn")?.classList.toggle("active", isListening);
    $("#chamber-mic-btn")?.classList.toggle("listening", isListening);
    $("#global-voice-button")?.classList.toggle("listening", isListening);
    $("#home-command-mic")?.classList.toggle("listening", isListening);
    const stopAudioBtn = $("#chamber-stop-audio");
    if (stopAudioBtn) {
      stopAudioBtn.hidden = !(isListening || isSpeaking);
    }
    $$("[data-set-state]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.setState === cognitiveState);
    });

    const syncTheme = preferences?.syncCoreToTheme !== false;
    const accent = syncTheme ? getComputedStyle(document.documentElement).getPropertyValue("--accent").trim() : "#00f0ff";
    const accent2 = syncTheme ? getComputedStyle(document.documentElement).getPropertyValue("--accent-2").trim() : "#3b82f6";
    getCoreFrames().forEach((frame) => {
      frame.contentWindow?.postMessage(
        { type: "OROS_COGNITIVE_STATE", state: cognitiveState, accent, accent2 },
        "*",
      );
    });
  }

  function setChatLiveCaption(text, mode = "") {
    const clean = String(text || "").replace(/[#*_`]/g, "").trim().slice(0, 260);
    ["#chat-live-caption", "#chamber-caption"].forEach((sel) => {
      const caption = $(sel);
      if (!caption) return;
      caption.textContent = clean;
      caption.classList.toggle("visible", Boolean(clean));
      caption.dataset.mode = mode;
    });
  }

  const setView = (view) => {
    const names = {
      home: "Painel",
      core: "Câmara OROS",
      chat: "Conversas",
      vault: "Meu vault",
      projects: "Projetos",
      desktop: "Desktop",
      settings: "Estúdio",
    };
    state.view = view;
    if (view !== "chat") {
      document.body.classList.remove("chat-immersive");
      $("#immersive-chat-toggle")?.setAttribute("aria-pressed", "false");
    }
    document.body.classList.toggle("module-mode", view !== "home");
    $$(".view").forEach((item) => item.classList.toggle("active", item.id === `view-${view}`));
    $$(".rail-button[data-view]").forEach((item) => item.classList.toggle("active", item.dataset.view === view));
    $$(".context-nav button").forEach((item) => item.classList.toggle("active", item.dataset.view === view));
    $("#breadcrumbs").innerHTML = `<span>Workspace</span><i class="ph ph-caret-right"></i><strong>${names[view] || view}</strong>`;

    if (view === "core") {
      ensureCoreFrameLoaded("chamber-oros-core");
      warmupVoiceOnce();
      setTimeout(() => setOrosCoreState(state.coreState || "idle"), 70);
    } else if (view === "chat") {
      ensureCoreFrameLoaded("chat-oros-core");
      warmupVoiceOnce();
      if (isStale("chat")) loadConversations();
    } else if (view === "vault") {
      if (isStale("vault")) loadVaultNotes();
    } else if (view === "projects") {
      if (isStale("projects")) loadProjects();
    } else if (view === "desktop") {
      if (isStale("desktop")) loadDesktop();
    } else if (view === "settings") {
      initStudioGridsOnce();
    } else if (view === "home") {
      if (!state.loadedAt.summary) loadDashboardSummary();
    }
    if (view !== "core" && view !== "chat" && voiceController?.isRecording?.()) {
      voiceController.pauseOnLeave();
    }
    syncCorePlayback();
  };

  document.body.classList.remove("chat-immersive");
  localStorage.setItem("oros-hands-free", "false");

  $$("[data-view]").forEach((button) => button.addEventListener("click", () => {
    window.orosSound?.playClick?.();
    setView(button.dataset.view);
  }));
  $('[data-action="home"]')?.addEventListener("click", () => {
    window.orosSound?.playClick?.();
    setView("home");
  });
  document.addEventListener("visibilitychange", () => {
    syncCorePlayback();
    if (document.hidden) {
      voiceController?.pauseOnLeave?.();
    }
  });
  window.addEventListener("pagehide", () => {
    flushPendingPreferencesBeacon?.();
    voiceController?.stopAllAudio?.(true);
  });
  window.addEventListener("beforeunload", () => {
    flushPendingPreferencesBeacon?.();
    voiceController?.stopAllAudio?.(true);
  });

  const sidebarCollapse = $("#sidebar-collapse");
  const sidebarToggleTop = $("#sidebar-toggle-top");
  const defaultPreferences = {
    theme: "artemis-void",
    font: "space-jetbrains",
    radius: "spatial",
    intensity: 78,
    bgMode: "orbital-blueprint",
    bgSpeed: 100,
    bootMode: "synaptic",
    bootOnLoad: false,
    accent: "#00f0ff",
    accent2: "#3b82f6",
    customAccent: false,
    customAccent2: false,
    glassBlur: 18,
    glassOpacity: 68,
    glowIntensity: 85,
    cornerTicks: true,
    spotlightCards: true,
    scanlines: false,
    syncCoreToTheme: true,
    uiScale: 100,
    motion: "fluid-spring",
    soundEnabled: false,
    notificationStyle: "aerospace-alert",
    notificationPosition: "top-right",
    background: "",
    sidebarCollapsed: false,
    voice: "en-AU-WilliamMultilingualNeural",
    sttModel: "small",
    voiceContinuous: true,
    autoSpeak: true,
  };

  const serverPrefsRaw = (window.__OROS_USER_PREFS__ && typeof window.__OROS_USER_PREFS__ === "object")
    ? { ...window.__OROS_USER_PREFS__ }
    : null;
  const needsFullPrefsHydration = !serverPrefsRaw || Boolean(serverPrefsRaw.__hasLargeBackground);
  if (serverPrefsRaw) delete serverPrefsRaw.__hasLargeBackground;

  let localPrefs = {};
  try {
    localPrefs = JSON.parse(localStorage.getItem("oros-preferences") || "{}");
  } catch {
    localPrefs = {};
  }
  let preferences = {
    ...defaultPreferences,
    ...localPrefs,
    ...(serverPrefsRaw || {}),
  };
  if (typeof preferences.sidebarCollapsed !== "boolean") {
    preferences.sidebarCollapsed = localStorage.getItem("oros-sidebar-collapsed") === "true";
  }
  if (preferences.voice === "pt-BR-FabioNeural") {
    preferences.voice = "en-AU-WilliamMultilingualNeural";
  }

  let bgEngine = null;
  let activeThemeCategory = "all";
  let voiceChangedLocally = false;
  let prefsSaveTimer = null;
  let pendingPrefsPayload = null;
  const bootPlayer = window.OrosBootPlayer
    ? new window.OrosBootPlayer($("#boot"), $("#boot-canvas"), $("#boot-caption"), $("#boot-skip"))
    : null;

  const persistLocalPreferencesCache = () => {
    try {
      localStorage.setItem("oros-preferences", JSON.stringify(preferences));
    } catch {
      try {
        localStorage.setItem("oros-preferences", JSON.stringify({ ...preferences, background: "" }));
      } catch {}
    }
  };

  function postPreferencesPayload(payload) {
    return fetch("/api/user/preferences", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      keepalive: true,
    })
      .then(() => {
        if (pendingPrefsPayload === payload) pendingPrefsPayload = null;
      })
      .catch(() => {});
  }

  function flushPendingPreferencesBeacon() {
    if (prefsSaveTimer) {
      clearTimeout(prefsSaveTimer);
      prefsSaveTimer = null;
    }
    if (!pendingPrefsPayload) return;
    const payloadStr = JSON.stringify(pendingPrefsPayload);
    pendingPrefsPayload = null;
    if (navigator.sendBeacon) {
      try {
        navigator.sendBeacon("/api/user/preferences", new Blob([payloadStr], { type: "application/json" }));
        return;
      } catch {}
    }
    fetch("/api/user/preferences", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: payloadStr,
      keepalive: true,
    }).catch(() => {});
  }

  const savePreferences = ({ immediate = false, replace = false } = {}) => {
    persistLocalPreferencesCache();
    const payload = { preferences: { ...preferences }, replace: Boolean(replace) };
    pendingPrefsPayload = payload;
    if (prefsSaveTimer) {
      clearTimeout(prefsSaveTimer);
      prefsSaveTimer = null;
    }
    if (immediate || replace) {
      postPreferencesPayload(payload);
      return;
    }
    prefsSaveTimer = setTimeout(() => {
      prefsSaveTimer = null;
      if (pendingPrefsPayload) {
        postPreferencesPayload(pendingPrefsPayload);
      }
    }, 180);
  };

  function syncVoiceSelectUI(voiceId) {
    const sel = $("#voice-select");
    if (!sel || !voiceId) return;
    if (![...sel.options].some((o) => o.value === voiceId)) {
      const opt = document.createElement("option");
      opt.value = voiceId;
      opt.textContent = voiceId.startsWith("elevenlabs:")
        ? `ElevenLabs · Personalizada (${voiceId.slice(11, 19)}...)`
        : voiceId;
      sel.appendChild(opt);
    }
    sel.value = voiceId;
  }

  function setSidebarCollapsed(collapsed, persist = true) {
    const shell = document.querySelector(".app-shell");
    if (!shell) return;
    const isCollapsed = Boolean(collapsed);
    shell.classList.toggle("sidebar-collapsed", isCollapsed);
    try { localStorage.setItem("oros-sidebar-collapsed", String(isCollapsed)); } catch {}
    const label = isCollapsed ? "Abrir barra lateral (Ctrl+B)" : "Recolher barra lateral (Ctrl+B)";
    [sidebarCollapse, sidebarToggleTop].forEach((btn) => {
      if (!btn) return;
      btn.setAttribute("aria-expanded", String(!isCollapsed));
      btn.title = label;
    });
    sidebarToggleTop?.classList.toggle("active", isCollapsed);
    if (persist) {
      preferences.sidebarCollapsed = isCollapsed;
      savePreferences({ immediate: true });
    }
  }
  setSidebarCollapsed(Boolean(preferences.sidebarCollapsed), false);
  const toggleSidebar = () => {
    window.orosSound?.playClick?.();
    const shell = document.querySelector(".app-shell");
    setSidebarCollapsed(!shell?.classList.contains("sidebar-collapsed"), true);
  };
  sidebarCollapse?.addEventListener("click", toggleSidebar);
  sidebarToggleTop?.addEventListener("click", toggleSidebar);
  $("#user-avatar-btn")?.addEventListener("click", () => setView("settings"));
  $("#privacy-status-btn")?.addEventListener("click", () => {
    toast("Execução 100% local via Ollama, Faster-Whisper e Guardian.", "shield-check", {
      title: "Runtime Privado",
      code: "LOCAL // SAFE",
      level: "success",
    });
  });

  const applyPreferences = () => {
    const activeTheme = window.applyOrosTheme
      ? window.applyOrosTheme(preferences.theme, {
          accentOverride: preferences.customAccent ? preferences.accent : "",
          accent2Override: preferences.customAccent2 ? preferences.accent2 : "",
          font: preferences.font,
          radius: preferences.radius,
          glassBlur: Number(preferences.glassBlur),
          glassOpacity: Number(preferences.glassOpacity),
          glowIntensity: Number(preferences.glowIntensity),
          uiScale: Number(preferences.uiScale),
          motion: preferences.motion,
          cornerTicks: preferences.cornerTicks,
          spotlightCards: preferences.spotlightCards,
          scanlines: preferences.scanlines,
        })
      : null;

    // Background image wallpaper support
    if (preferences.background) {
      document.documentElement.style.setProperty("--bg-image", `url("${preferences.background}")`);
    } else {
      document.documentElement.style.setProperty("--bg-image", "none");
    }

    // Sound engine sync
    if (window.orosSound) window.orosSound.enabled = Boolean(preferences.soundEnabled);

    // Notification viewport position
    const toastRegion = $("#toast-region");
    if (toastRegion) {
      toastRegion.className = `toast-region pos-${preferences.notificationPosition || "top-right"}`;
    }

    const effAccent = preferences.customAccent ? preferences.accent : (activeTheme?.vars?.["--accent"] || "#00f0ff");
    const effAccent2 = preferences.customAccent2 ? preferences.accent2 : (activeTheme?.vars?.["--accent-2"] || "#3b82f6");

    if ($("#accent-color")) $("#accent-color").value = effAccent;
    if ($("#accent-color-hex")) $("#accent-color-hex").textContent = effAccent;
    if ($("#accent-color-2")) $("#accent-color-2").value = effAccent2;
    if ($("#accent-color-2-hex")) $("#accent-color-2-hex").textContent = effAccent2;
    if ($("#home-active-theme-badge") && activeTheme) {
      $("#home-active-theme-badge").textContent = activeTheme.badge || activeTheme.name;
    }

    if (bgEngine) {
      bgEngine.setConfig({
        mode: preferences.bgMode || "orbital-blueprint",
        speed: (Number(preferences.bgSpeed) || 100) / 100,
        intensity: (Number(preferences.intensity) || 78) / 100,
      });
    }

    // Sync sliders & labels
    if ($("#bg-intensity-val")) $("#bg-intensity-val").textContent = `${preferences.intensity}%`;
    if ($("#effect-intensity")) $("#effect-intensity").value = preferences.intensity;
    if ($("#bg-speed-val")) $("#bg-speed-val").textContent = `${((Number(preferences.bgSpeed) || 100) / 100).toFixed(1)}x`;
    if ($("#bg-speed")) $("#bg-speed").value = preferences.bgSpeed;
    if ($("#glass-blur-val")) $("#glass-blur-val").textContent = `${preferences.glassBlur}px`;
    if ($("#glass-blur")) $("#glass-blur").value = preferences.glassBlur;
    if ($("#glass-opacity-val")) $("#glass-opacity-val").textContent = `${preferences.glassOpacity}%`;
    if ($("#glass-opacity")) $("#glass-opacity").value = preferences.glassOpacity;
    if ($("#glow-intensity-val")) $("#glow-intensity-val").textContent = `${preferences.glowIntensity}%`;
    if ($("#glow-intensity")) $("#glow-intensity").value = preferences.glowIntensity;
    if ($("#ui-scale-val")) $("#ui-scale-val").textContent = `${preferences.uiScale}%`;
    if ($("#ui-scale")) $("#ui-scale").value = preferences.uiScale;
    if ($("#boot-on-load")) $("#boot-on-load").checked = Boolean(preferences.bootOnLoad);

    // Sync active buttons across Studio
    $$(".studio-theme-card").forEach((card) => card.classList.toggle("active", card.dataset.theme === preferences.theme));
    $$(".studio-bg-card").forEach((card) => card.classList.toggle("active", card.dataset.bg === preferences.bgMode));
    $$(".studio-boot-card").forEach((card) => card.classList.toggle("active", card.dataset.boot === preferences.bootMode));
    $$("[data-geo]").forEach((btn) => btn.classList.toggle("active", btn.dataset.geo === preferences.radius));
    $$("[data-font-id]").forEach((btn) => btn.classList.toggle("active", btn.dataset.fontId === preferences.font));
    $$("[data-motion-id]").forEach((btn) => btn.classList.toggle("active", btn.dataset.motionId === preferences.motion));
    $$("[data-notif-style]").forEach((btn) => btn.classList.toggle("active", btn.dataset.notifStyle === preferences.notificationStyle));
    $$("[data-notif-pos]").forEach((btn) => btn.classList.toggle("active", btn.dataset.notifPos === preferences.notificationPosition));
    $$("[data-hud-toggle]").forEach((btn) => btn.classList.toggle("active", Boolean(preferences[btn.dataset.hudToggle])));
    $$("#accent-swatches-primary .accent-swatch").forEach((sw) => sw.classList.toggle("active", sw.dataset.hex.toLowerCase() === effAccent.toLowerCase()));
    $$("#accent-swatches-secondary .accent-swatch").forEach((sw) => sw.classList.toggle("active", sw.dataset.hex.toLowerCase() === effAccent2.toLowerCase()));

    setTimeout(() => setOrosCoreState(state.coreState || "idle"), 0);
  };

  function selectThemePack(themeId, applyDefaults = true) {
    const meta = window.getOrosThemeById?.(themeId);
    if (!meta) return;
    preferences.theme = meta.id;
    preferences.customAccent = false;
    preferences.customAccent2 = false;
    if (applyDefaults && meta.defaults) {
      const d = meta.defaults;
      if (d.font) preferences.font = d.font;
      if (d.bgMode) preferences.bgMode = d.bgMode;
      if (d.motion) preferences.motion = d.motion;
      if (d.bootMode) preferences.bootMode = d.bootMode;
      if (d.notificationStyle) preferences.notificationStyle = d.notificationStyle;
      if (d.radius) preferences.radius = d.radius;
      if (typeof d.glassBlur === "number") preferences.glassBlur = d.glassBlur;
      if (typeof d.glassOpacity === "number") preferences.glassOpacity = d.glassOpacity;
      if (typeof d.glowIntensity === "number") preferences.glowIntensity = d.glowIntensity;
      if (typeof d.scanlines === "boolean") preferences.scanlines = d.scanlines;
      if (typeof d.cornerTicks === "boolean") preferences.cornerTicks = d.cornerTicks;
      if (typeof d.spotlightCards === "boolean") preferences.spotlightCards = d.spotlightCards;
    }
    savePreferences({ immediate: true });
    applyPreferences();
    toast(meta.subtitle, "palette", { title: `Pacote ${meta.name}`, code: meta.badge, level: "ai" });
  }

  function renderThemeCards(category = "all") {
    const themeGrid = $("#studio-theme-grid");
    const themes = window.OROS_THEMES || [];
    if (!themeGrid || !themes.length) return;
    const filtered = category === "all" ? themes : themes.filter((t) => t.category === category);
    themeGrid.innerHTML = filtered.map((t) => {
      const bg = t.vars["--bg"];
      const surf = t.vars["--surface"];
      const acc = t.vars["--accent"];
      const acc2 = t.vars["--accent-2"];
      const acc3 = t.vars["--accent-3"] || acc2;
      const txt = t.vars["--text"];
      return `
        <button class="studio-theme-card spotlight-card ${preferences.theme === t.id ? "active" : ""}" data-theme="${escapeHtml(t.id)}">
          <div class="theme-swatch-stage" style="background:radial-gradient(circle at 82% 20%, ${acc}38, transparent 56%), radial-gradient(circle at 18% 88%, ${acc2}2c, transparent 58%), linear-gradient(145deg, ${surf}, ${bg});">
            <div class="swatch-mini-bar">
              <span class="swatch-dots">
                <i style="background:${acc}"></i>
                <i style="background:${acc2}"></i>
                <i style="background:${acc3}"></i>
              </span>
              <span class="swatch-mode-pill" style="background:${acc}24;color:${acc};border:1px solid ${acc}55;">${escapeHtml(t.badge)}</span>
            </div>
            <div class="swatch-mock-lines">
              <span style="width:52%;background:${acc};opacity:.9"></span>
              <span style="width:30%;background:${acc2};opacity:.72"></span>
              <span style="width:18%;background:${txt};opacity:.28"></span>
            </div>
          </div>
          <div class="theme-card-copy">
            <strong>${escapeHtml(t.name)}</strong>
            <small>${escapeHtml(t.subtitle)}</small>
          </div>
        </button>`;
    }).join("");

    $$(".studio-theme-card", themeGrid).forEach((card) => {
      card.addEventListener("click", () => selectThemePack(card.dataset.theme, true));
    });
  }

  function initStudioGridsOnce() {
    if (state.studioInitialized) return;
    state.studioInitialized = true;

    const themes = window.OROS_THEMES || [];
    const backgrounds = window.OROS_BACKGROUNDS || [];
    const boots = window.OROS_BOOTS || [];
    const swatches = window.OROS_ACCENT_SWATCHES || [];
    const geometries = window.OROS_GEOMETRIES || [];
    const fonts = window.OROS_FONT_PAIRINGS || [];
    const motions = window.OROS_MOTIONS || [];
    const notifStyles = window.OROS_NOTIFICATION_STYLES || [];

    if ($("#studio-theme-count")) $("#studio-theme-count").textContent = themes.length;
    if ($("#studio-bg-count")) $("#studio-bg-count").textContent = backgrounds.length;
    if ($("#studio-boot-count")) $("#studio-boot-count").textContent = boots.length;

    renderThemeCards(activeThemeCategory);

    // Primary & Secondary Accent Swatches
    const renderSwatches = (hostSel, keyFlag, keyHex) => {
      const host = $(hostSel);
      if (!host) return;
      host.innerHTML = swatches.map((hex) =>
        `<button type="button" class="accent-swatch" data-hex="${hex}" style="background:${hex}" title="${hex}"></button>`
      ).join("");
      $$(".accent-swatch", host).forEach((sw) => {
        sw.addEventListener("click", () => {
          window.orosSound?.playClick?.();
          preferences[keyHex] = sw.dataset.hex;
          preferences[keyFlag] = true;
          savePreferences({ immediate: true });
          applyPreferences();
        });
      });
    };
    renderSwatches("#accent-swatches-primary", "customAccent", "accent");
    renderSwatches("#accent-swatches-secondary", "customAccent2", "accent2");

    // Geometry buttons
    const geoGrid = $("#geometry-grid");
    if (geoGrid && geometries.length) {
      geoGrid.innerHTML = geometries.map((g) =>
        `<button type="button" class="geo-btn" data-geo="${g.id}" style="border-radius:${g.control}">${escapeHtml(g.label)}</button>`
      ).join("");
      $$("[data-geo]", geoGrid).forEach((btn) => {
        btn.addEventListener("click", () => {
          window.orosSound?.playClick?.();
          preferences.radius = btn.dataset.geo;
          savePreferences({ immediate: true });
          applyPreferences();
        });
      });
    }

    // Font Pairings
    const fontList = $("#font-pairing-list");
    if (fontList && fonts.length) {
      fontList.innerHTML = fonts.map((fp) => `
        <button type="button" class="choice-card" data-font-id="${fp.id}">
          <div class="choice-card-top"><strong>${escapeHtml(fp.name)}</strong><span>${escapeHtml(fp.tag)}</span></div>
          <div class="choice-sample" style="font-family:${fp.display}">${escapeHtml(fp.sample)}</div>
          <small style="font-family:${fp.mono}">0123456789 // SYNAPSE_FREQ: 14.8 Hz</small>
        </button>`).join("");
      $$("[data-font-id]", fontList).forEach((btn) => {
        btn.addEventListener("click", () => {
          window.orosSound?.playClick?.();
          preferences.font = btn.dataset.fontId;
          savePreferences({ immediate: true });
          applyPreferences();
        });
      });
    }

    // Motion Presets
    const motionList = $("#motion-preset-list");
    if (motionList && motions.length) {
      motionList.innerHTML = motions.map((m) => `
        <button type="button" class="choice-card" data-motion-id="${m.id}">
          <div class="choice-card-top"><strong>${escapeHtml(m.name)}</strong><span>${escapeHtml(m.duration)}</span></div>
          <small>${escapeHtml(m.desc)}</small>
        </button>`).join("");
      $$("[data-motion-id]", motionList).forEach((btn) => {
        btn.addEventListener("click", () => {
          window.orosSound?.playClick?.();
          preferences.motion = btn.dataset.motionId;
          savePreferences({ immediate: true });
          applyPreferences();
        });
      });
    }

    // Notification Styles
    const notifList = $("#notification-style-list");
    if (notifList && notifStyles.length) {
      notifList.innerHTML = notifStyles.map((ns) => `
        <button type="button" class="choice-card" data-notif-style="${ns.id}">
          <div class="choice-card-top"><strong>${escapeHtml(ns.name)}</strong></div>
          <small>${escapeHtml(ns.desc)}</small>
        </button>`).join("");
      $$("[data-notif-style]", notifList).forEach((btn) => {
        btn.addEventListener("click", () => {
          preferences.notificationStyle = btn.dataset.notifStyle;
          savePreferences({ immediate: true });
          applyPreferences();
          toast("Preview do estilo selecionado.", "bell-ringing", { title: btn.querySelector("strong")?.textContent || "Alerta", level: "ai" });
        });
      });
    }

    // Render 16 Interactive Backgrounds
    const bgGrid = $("#studio-bg-grid");
    if (bgGrid && backgrounds.length) {
      bgGrid.innerHTML = backgrounds.map((b) => `
        <article class="studio-item-card studio-bg-card spotlight-card ${preferences.bgMode === b.id ? "active" : ""}" data-bg="${escapeHtml(b.id)}" role="button" tabindex="0">
          <div class="studio-item-head">
            <span class="studio-item-tag">${escapeHtml(b.category)}</span>
            <i class="ph ph-sparkle" style="color:var(--accent)"></i>
          </div>
          <h3>${escapeHtml(b.name)}</h3>
          <p>${escapeHtml(b.desc)}</p>
          <div class="studio-item-foot">
            <span>Interativo 60 FPS</span>
            <button type="button" class="studio-preview-btn" data-admire-bg="${escapeHtml(b.id)}"><i class="ph ph-eye"></i> Admirar</button>
          </div>
        </article>`).join("");

      $$(".studio-bg-card", bgGrid).forEach((card) => {
        card.addEventListener("click", (e) => {
          if (e.target.closest("[data-admire-bg]")) return;
          window.orosSound?.playClick?.();
          preferences.bgMode = card.dataset.bg;
          savePreferences({ immediate: true });
          applyPreferences();
          const meta = backgrounds.find((x) => x.id === card.dataset.bg);
          toast(meta?.desc || "", "planet", { title: `Fundo: ${meta?.name || card.dataset.bg}` });
        });
      });
      $$("[data-admire-bg]", bgGrid).forEach((btn) => {
        btn.addEventListener("click", (e) => {
          e.stopPropagation();
          preferences.bgMode = btn.dataset.admireBg;
          savePreferences({ immediate: true });
          applyPreferences();
          document.body.classList.add("admire-bg");
        });
      });
    }

    // Render 14 Boot Animations
    const bootGrid = $("#studio-boot-grid");
    if (bootGrid && boots.length) {
      bootGrid.innerHTML = boots.map((bt) => `
        <article class="studio-item-card studio-boot-card spotlight-card ${preferences.bootMode === bt.id ? "active" : ""}" data-boot="${escapeHtml(bt.id)}" role="button" tabindex="0">
          <div class="studio-item-head">
            <span class="studio-item-tag">${escapeHtml(bt.tag)}</span>
            <i class="ph ph-lightning" style="color:var(--accent)"></i>
          </div>
          <h3>${escapeHtml(bt.name)}</h3>
          <p>${escapeHtml(bt.desc)}</p>
          <div class="studio-item-foot">
            <span>Sequência de início</span>
            <button type="button" class="studio-preview-btn" data-test-boot="${escapeHtml(bt.id)}"><i class="ph ph-play"></i> Testar</button>
          </div>
        </article>`).join("");

      $$(".studio-boot-card", bootGrid).forEach((card) => {
        card.addEventListener("click", (e) => {
          if (e.target.closest("[data-test-boot]")) return;
          window.orosSound?.playClick?.();
          preferences.bootMode = card.dataset.boot;
          savePreferences({ immediate: true });
          applyPreferences();
          const meta = boots.find((x) => x.id === card.dataset.boot);
          toast(`Boot selecionado: ${meta?.name || card.dataset.boot}`, "lightning");
        });
      });
      $$("[data-test-boot]", bootGrid).forEach((btn) => {
        btn.addEventListener("click", (e) => {
          e.stopPropagation();
          const id = btn.dataset.testBoot;
          preferences.bootMode = id;
          savePreferences({ immediate: true });
          applyPreferences();
          if (id === "none") {
            toast("Modo instantâneo selecionado (sem animação de boot)", "lightning");
          } else {
            bootPlayer?.play(id, 2100);
          }
        });
      });
    }

    applyPreferences();
  }

  function initCustomizationStudio() {
    const themes = window.OROS_THEMES || [];
    const backgrounds = window.OROS_BACKGROUNDS || [];
    const boots = window.OROS_BOOTS || [];

    if ($("#studio-theme-count")) $("#studio-theme-count").textContent = themes.length;
    if ($("#studio-bg-count")) $("#studio-bg-count").textContent = backgrounds.length;
    if ($("#studio-boot-count")) $("#studio-boot-count").textContent = boots.length;

    // Theme category filters
    $$("[data-theme-cat]").forEach((pill) => {
      pill.addEventListener("click", () => {
        window.orosSound?.playClick?.();
        activeThemeCategory = pill.dataset.themeCat;
        $$("[data-theme-cat]").forEach((p) => p.classList.toggle("active", p === pill));
        renderThemeCards(activeThemeCategory);
      });
    });

    $$("[data-notif-pos]").forEach((btn) => {
      btn.addEventListener("click", () => {
        preferences.notificationPosition = btn.dataset.notifPos;
        savePreferences({ immediate: true });
        applyPreferences();
        toast("Posição de alertas atualizada.", "arrows-out-cardinal", { title: "Alertas OROS" });
      });
    });
    $("#test-notification-btn")?.addEventListener("click", () => {
      toast("Todos os subsistemas operando em sincronia nominal, Senhor.", "sparkle", {
        title: "Telemetria OROS",
        code: "SYS // NOMINAL",
        level: "ai",
      });
    });

    // HUD toggles (cornerTicks, spotlightCards, scanlines, syncCoreToTheme, soundEnabled)
    $$("[data-hud-toggle]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const key = btn.dataset.hudToggle;
        preferences[key] = !preferences[key];
        savePreferences({ immediate: true });
        applyPreferences();
        if (key === "soundEnabled" && preferences.soundEnabled) {
          window.orosSound?.playPing?.();
        } else {
          window.orosSound?.playClick?.();
        }
      });
    });

    // Surface Sliders
    const bindSlider = (sel, prefKey) => {
      const el = $(sel);
      if (!el) return;
      el.addEventListener("input", (e) => {
        preferences[prefKey] = Number(e.target.value);
        applyPreferences();
      });
      el.addEventListener("change", savePreferences);
    };
    bindSlider("#glass-blur", "glassBlur");
    bindSlider("#glass-opacity", "glassOpacity");
    bindSlider("#glow-intensity", "glowIntensity");
    bindSlider("#ui-scale", "uiScale");

    // Studio Tabs
    $$("[data-studio-tab]").forEach((tab) => {
      tab.addEventListener("click", () => {
        window.orosSound?.playClick?.();
        initStudioGridsOnce();
        const target = tab.dataset.studioTab;
        $$("[data-studio-tab]").forEach((t) => t.classList.toggle("active", t === tab));
        $$(".studio-pane").forEach((pane) => pane.classList.toggle("active", pane.id === `studio-pane-${target}`));
      });
    });

    // Export / Import JSON Preset
    $("#studio-export-btn")?.addEventListener("click", () => {
      const exportData = { ...preferences };
      delete exportData.background;
      const json = JSON.stringify(exportData, null, 2);
      navigator.clipboard?.writeText(json).catch(() => {});
      toast("Preset JSON copiado para a área de transferência.", "export", { title: "Preset Exportado", level: "success" });
    });
    $("#studio-import-toggle")?.addEventListener("click", () => {
      const drawer = $("#studio-import-drawer");
      if (drawer) drawer.hidden = !drawer.hidden;
    });
    $("#studio-import-apply")?.addEventListener("click", () => {
      const raw = ($("#studio-import-text")?.value || "").trim();
      try {
        const parsed = JSON.parse(raw);
        if (!parsed || typeof parsed !== "object") throw new Error("Inválido");
        preferences = { ...defaultPreferences, ...parsed };
        savePreferences({ immediate: true, replace: true });
        applyPreferences();
        syncVoiceSelectUI(preferences.voice);
        syncAutoSpeakUI();
        if ($("#voice-continuous")) $("#voice-continuous").value = String(Boolean(preferences.voiceContinuous));
        if ($("#stt-model-select")) $("#stt-model-select").value = preferences.sttModel || "small";
        setSidebarCollapsed(Boolean(preferences.sidebarCollapsed), false);
        if (state.studioInitialized) renderThemeCards(activeThemeCategory);
        if ($("#studio-import-drawer")) $("#studio-import-drawer").hidden = true;
        if ($("#studio-import-text")) $("#studio-import-text").value = "";
        toast("Todas as bibliotecas visuais foram atualizadas.", "check-circle", { title: "Preset Importado", level: "success" });
      } catch {
        toast("Verifique a sintaxe do JSON antes de aplicar.", "warning-circle", { title: "JSON Inválido", level: "warning" });
      }
    });

    // Header actions & Admire Mode
    $("#studio-admire-btn")?.addEventListener("click", () => document.body.classList.add("admire-bg"));
    $("#admire-exit")?.addEventListener("click", () => document.body.classList.remove("admire-bg"));
    $("#admire-next")?.addEventListener("click", () => {
      const playable = backgrounds.filter((b) => b.id !== "none");
      const idx = playable.findIndex((b) => b.id === preferences.bgMode);
      const next = playable[(idx + 1) % playable.length];
      preferences.bgMode = next.id;
      savePreferences({ immediate: true });
      applyPreferences();
      toast(`Fundo: ${next.name}`, "planet");
    });
    $("#studio-replay-boot")?.addEventListener("click", () => {
      const mode = preferences.bootMode === "none" ? "synaptic" : preferences.bootMode;
      bootPlayer?.play(mode, 2100);
    });
    $("#studio-reset-btn")?.addEventListener("click", () => {
      preferences = { ...defaultPreferences };
      savePreferences({ immediate: true, replace: true });
      applyPreferences();
      syncVoiceSelectUI(preferences.voice);
      syncAutoSpeakUI();
      if ($("#voice-continuous")) $("#voice-continuous").value = String(Boolean(preferences.voiceContinuous));
      if ($("#stt-model-select")) $("#stt-model-select").value = preferences.sttModel || "small";
      setSidebarCollapsed(false, false);
      if (state.studioInitialized) renderThemeCards(activeThemeCategory);
      toast("Personalização restaurada para Artemis Void.", "arrow-counter-clockwise", { title: "Padrão Restaurado" });
    });
  }

  // Topbar quick theme cycler across all 20 themes
  $("#theme-button")?.addEventListener("click", () => {
    const list = (window.OROS_THEMES || []).map((t) => t.id);
    if (!list.length) return;
    const nextId = list[(list.indexOf(preferences.theme) + 1) % list.length];
    selectThemePack(nextId, true);
  });

  if ($("#effect-intensity")) {
    $("#effect-intensity").value = preferences.intensity;
    $("#effect-intensity").addEventListener("input", (event) => {
      preferences.intensity = Number(event.target.value);
      applyPreferences();
    });
    $("#effect-intensity").addEventListener("change", savePreferences);
  }
  if ($("#bg-speed")) {
    $("#bg-speed").value = preferences.bgSpeed ?? 100;
    $("#bg-speed").addEventListener("input", (event) => {
      preferences.bgSpeed = Number(event.target.value);
      applyPreferences();
    });
    $("#bg-speed").addEventListener("change", savePreferences);
  }
  if ($("#boot-on-load")) {
    $("#boot-on-load").checked = preferences.bootOnLoad !== false;
    $("#boot-on-load").addEventListener("change", (event) => {
      preferences.bootOnLoad = Boolean(event.target.checked);
      savePreferences();
    });
  }
  if ($("#accent-color")) {
    $("#accent-color").value = preferences.accent;
    $("#accent-color").addEventListener("input", (event) => {
      preferences.accent = event.target.value;
      preferences.customAccent = true;
      applyPreferences();
    });
    $("#accent-color").addEventListener("change", savePreferences);
  }
  if ($("#accent-color-2")) {
    $("#accent-color-2").value = preferences.accent2;
    $("#accent-color-2").addEventListener("input", (event) => {
      preferences.accent2 = event.target.value;
      preferences.customAccent2 = true;
      applyPreferences();
    });
    $("#accent-color-2").addEventListener("change", savePreferences);
  }
  $("#reset-theme-accent")?.addEventListener("click", () => {
    preferences.customAccent = false;
    preferences.customAccent2 = false;
    savePreferences();
    applyPreferences();
    toast("Cores originais do tema restauradas.", "palette");
  });
  if ($("#voice-select")) {
    syncVoiceSelectUI(preferences.voice || "en-AU-WilliamMultilingualNeural");
    $("#voice-select").addEventListener("change", async (event) => {
      const chosen = event.target.value;
      preferences.voice = chosen;
      voiceChangedLocally = true;
      stopSpeaking(false);
      savePreferences({ immediate: true });
      try {
        await api("/api/voice/config", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ voice: chosen }),
        });
      } catch {}
      if ($("#cap-voice-detail")) {
        const currentText = $("#cap-voice-detail").textContent || "";
        const prefix = currentText.includes("+") ? currentText.split("+")[0].trim() : "Faster-Whisper (base)";
        $("#cap-voice-detail").textContent = `${prefix} + ${chosen}`;
      }
      const label = event.target.selectedOptions?.[0]?.textContent || chosen;
      toast(`Voz selecionada: ${label}`, "speaker-high");
    });
  }
  $("#voice-test-btn")?.addEventListener("click", () => {
    unlockAudio();
    const selectedVoice = $("#voice-select")?.value || preferences.voice || "en-AU-WilliamMultilingualNeural";
    preferences.voice = selectedVoice;
    speakText("Olá Senhor. Núcleo OROS calibrado e à sua disposição com a elegância de sempre.", { voice: selectedVoice });
  });
  $("#save-elevenlabs-btn")?.addEventListener("click", async () => {
    const apiKey = ($("#elevenlabs-key")?.value || "").trim();
    const customVoiceId = ($("#elevenlabs-voice-id")?.value || "").trim() || "JBFqnCBsd6RMkjVDRZzb";
    const voiceTarget = `elevenlabs:${customVoiceId}`;
    try {
      await api("/api/voice/config", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          voice: voiceTarget,
          elevenlabs_api_key: apiKey || undefined,
          elevenlabs_voice_id: customVoiceId,
        }),
      });
      preferences.voice = voiceTarget;
      voiceChangedLocally = true;
      savePreferences({ immediate: true });
      syncVoiceSelectUI(voiceTarget);
      if ($("#elevenlabs-key")) $("#elevenlabs-key").value = "";
      toast("ElevenLabs configurado e ativado!", "key");
    } catch (error) {
      toast(error.message, "warning-circle");
    }
  });
  if ($("#voice-continuous")) {
    $("#voice-continuous").value = String(Boolean(preferences.voiceContinuous));
    $("#voice-continuous").addEventListener("change", (event) => {
      preferences.voiceContinuous = event.target.value === "true";
      savePreferences({ immediate: true });
      toast(preferences.voiceContinuous ? "Conversa contínua ativada" : "Modo um turno por clique", "microphone");
    });
  }
  if ($("#stt-model-select")) {
    $("#stt-model-select").value = preferences.sttModel || "small";
    $("#stt-model-select").addEventListener("change", async (event) => {
      const chosen = event.target.value || "small";
      preferences.sttModel = chosen;
      savePreferences({ immediate: true });
      try {
        await api("/api/voice/config", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ stt_model: chosen }),
        });
      } catch {}
      if ($("#cap-voice-detail")) {
        $("#cap-voice-detail").textContent = `Faster-Whisper (${chosen}) + ${preferences.voice || "en-AU-WilliamMultilingualNeural"}`;
      }
      toast(`Reconhecimento de voz alterado para Whisper ${chosen === "small" ? "Small (Preciso)" : "Base (Ultra-rápido)"}`, "waveform");
    });
  }
  $("#background-image")?.addEventListener("change", (event) => {
    const file = event.target.files?.[0];
    if (!file) return;
    if (!["image/png", "image/jpeg", "image/webp"].includes(file.type)) {
      toast("Use PNG, JPEG ou WebP", "warning-circle");
      return;
    }
    if (file.size > 5 * 1024 * 1024) {
      toast("Imagem maior que 5 MB", "warning-circle");
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      preferences.background = reader.result;
      savePreferences({ immediate: true });
      applyPreferences();
      toast("Fundo personalizado ativado", "image");
    };
    reader.readAsDataURL(file);
  });
  $("#clear-background")?.addEventListener("click", () => {
    preferences.background = "";
    savePreferences({ immediate: true });
    applyPreferences();
    toast("Imagem de fundo removida", "broom");
  });

  // Boot sequence + interactive background engine + spotlight initialization
  window.initOrosSpotlight?.();
  initCustomizationStudio();
  if ($("#holo-canvas") && window.OrosBackgroundEngine) {
    bgEngine = new window.OrosBackgroundEngine($("#holo-canvas"));
  }
  applyPreferences();

  // Live session uptime clock on Mission Control
  const sessionStartedAt = Date.now();
  const updateUptimeClock = () => {
    if (document.hidden || state.view !== "home") return;
    const el = $("#home-uptime-clock");
    if (!el) return;
    const secs = Math.floor((Date.now() - sessionStartedAt) / 1000);
    const h = String(Math.floor(secs / 3600)).padStart(2, "0");
    const m = String(Math.floor((secs % 3600) / 60)).padStart(2, "0");
    const s = String(secs % 60).padStart(2, "0");
    el.innerHTML = `<span>${h}</span>:<b>${m}</b>:<b>${s}</b>`;
  };
  updateUptimeClock();
  setInterval(updateUptimeClock, 1000);

  if (preferences.bootOnLoad === true && preferences.bootMode !== "none" && bootPlayer) {
    bootPlayer.play(preferences.bootMode || "synaptic", 1450);
  } else {
    $("#boot")?.classList.add("done");
  }

  const updateClock = () => {
    const now = new Date();
    const day = now.toLocaleDateString("pt-BR", { weekday: "long" });
    const timeStr = now.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
    const greeting = now.getHours() < 12 ? "Bom dia" : now.getHours() < 18 ? "Boa tarde" : "Boa noite";
    const homeGreeting = $("#home-greeting");
    if (homeGreeting) homeGreeting.innerHTML = `${greeting}, <em>Senhor.</em>`;
    const homeEyebrow = $("#home-eyebrow");
    if (homeEyebrow) homeEyebrow.innerHTML = `<span></span> ${day} · ${timeStr}`;
  };
  updateClock();
  setInterval(updateClock, 30000);

  function formatRelativeTime(unixSeconds) {
    if (!unixSeconds) return "recente";
    const diff = Math.max(0, Math.floor(Date.now() / 1000 - unixSeconds));
    if (diff < 120) return "agora";
    if (diff < 3600) return `há ${Math.floor(diff / 60)} min`;
    if (diff < 86400) return `há ${Math.floor(diff / 3600)}h`;
    const days = Math.floor(diff / 86400);
    if (days === 1) return "ontem";
    if (days < 30) return `há ${days}d`;
    return new Date(unixSeconds * 1000).toLocaleDateString("pt-BR", { day: "2-digit", month: "short" });
  }

  async function api(path, options = {}) {
    const response = await fetch(path, options);
    const contentType = response.headers.get("content-type") || "";
    let payload;
    if (contentType.includes("application/json")) {
      try {
        payload = await response.json();
      } catch {
        payload = null;
      }
    } else {
      const text = await response.text();
      try {
        payload = JSON.parse(text);
      } catch {
        payload = { error: text || "Resposta inválida do servidor." };
      }
    }
    if (!response.ok) {
      throw new Error(payload?.error || `Falha na operação (${response.status})`);
    }
    if (!payload || typeof payload !== "object") {
      throw new Error("O servidor retornou uma resposta vazia ou inválida.");
    }
    return payload;
  }

  async function loadDashboardSummary(force = false) {
    if (!force && state.inFlight.summary) return state.inFlight.summary;
    const job = (async () => {
      try {
        const data = await api(`/api/dashboard/summary${force ? "?refresh=1" : ""}`);
        state.loadedAt.summary = Date.now();
        state.recentNotes = data.vault?.recent || [];
        state.recentProjects = data.projects?.recent || [];

        const ollama = data.ollama || {};
        const activeModel = ollama.active_model || ollama.model || "local";
        state.activeModel = activeModel;
        $("#chat-status").textContent = ollama.ok ? "OROS pronto" : "Ollama offline";
        if ($("#chat-count")) $("#chat-count").textContent = data.conversations_count ?? 0;

        const wake = data.wake_daemon || {};
        const wakeUp = Boolean(wake.running);
        const projectsCount = data.projects?.count ?? 0;
        const gitCount = data.projects?.git_count ?? 0;
        const notesCount = data.vault?.count ?? 0;
        const winCount = data.desktop?.window_count ?? 0;

        if ($("#home-wake-status")) {
          $("#home-wake-status").textContent = wakeUp ? "Escuta Ativa" : "Pausada";
        }
        if ($("#home-subtitle")) {
          $("#home-subtitle").textContent = `${projectsCount} projetos (${gitCount} Git) e ${notesCount} notas no Vault à sua disposição.`;
        }
        if ($("#window-submeta")) {
          $("#window-submeta").textContent = data.desktop?.active_window?.class
            ? `Foco: ${data.desktop.active_window.class}`
            : "janelas ativas";
        }
        if ($("#cap-model-detail")) {
          $("#cap-model-detail").textContent = ollama.ok
            ? `Modelo ${activeModel} · ${ollama.installed_count ?? 1} modelos locais`
            : "Servidor Ollama offline em 127.0.0.1:11434";
        }
        if ($("#cap-model-badge")) {
          $("#cap-model-badge").textContent = ollama.ok ? "ATIVO" : "OFF";
          $("#cap-model-badge").className = `cap-badge ${ollama.ok ? "ok" : "warn"}`;
        }
        const backendVoice = data.voice?.tts?.active_voice;
        if (backendVoice && !voiceChangedLocally && !serverPrefsRaw?.voice && backendVoice !== preferences.voice) {
          preferences.voice = backendVoice;
          savePreferences();
          syncVoiceSelectUI(backendVoice);
        }
        const backendSttModel = data.voice?.stt?.stt_model || data.voice?.stt?.model || preferences.sttModel || "small";
        if (!serverPrefsRaw?.sttModel && data.voice?.stt?.stt_model && data.voice.stt.stt_model !== preferences.sttModel) {
          preferences.sttModel = data.voice.stt.stt_model;
          if ($("#stt-model-select")) $("#stt-model-select").value = preferences.sttModel;
        }
        if ($("#cap-voice-detail")) {
          $("#cap-voice-detail").textContent = `Faster-Whisper (${backendSttModel}) + ${preferences.voice || "en-AU-WilliamMultilingualNeural"}`;
        }
        if ($("#cap-wake-badge")) {
          $("#cap-wake-badge").textContent = wakeUp ? (wake.state === "speaking" ? "FALANDO" : "OUVINDO") : "PAUSADO";
          $("#cap-wake-badge").className = `cap-badge ${wakeUp ? "ok" : "warn"}`;
          if ($("#cap-wake-detail")) {
            $("#cap-wake-detail").textContent = wakeUp
              ? (wake.last_heard ? `Último: "${wake.last_heard.slice(0, 38)}"` : 'Diga "OROS" mesmo sem abrir o navegador')
              : "Clique para ativar a escuta global por voz";
          }
        }
        if ($("#cap-agy-detail")) {
          $("#cap-agy-detail").textContent = data.agy?.available
            ? `Antigravity CLI v${data.agy.version || "pronto"} em /usr/bin/agy`
            : "agy não encontrado no PATH";
        }
        if ($("#cap-agy-badge")) {
          $("#cap-agy-badge").textContent = data.agy?.available ? "ONLINE" : "OFF";
          $("#cap-agy-badge").className = `cap-badge ${data.agy?.available ? "ok" : "warn"}`;
        }
        const pendingCount = data.guardian?.pending_count ?? 0;
        if ($("#cap-guardian-badge")) {
          $("#cap-guardian-badge").textContent = `${pendingCount} pend.`;
          $("#cap-guardian-badge").className = `cap-badge ${pendingCount ? "warn" : "ok"}`;
        }
        if ($("#int-agy-badge")) {
          $("#int-agy-badge").textContent = data.agy?.available
            ? `Conectado (${data.agy.version || "agy"})`
            : "Indisponível";
        }

        const sentinelData = data.sentinel || {};
        const diskPct = sentinelData.disk?.percent || "0%";
        const diskNum = Math.min(100, Math.max(0, parseInt(diskPct, 10) || 0));
        const updatesLen = sentinelData.packages?.updates?.length || 0;
        const warnCount = sentinelData.warnings?.length || 0;
        const totalAlerts = warnCount + pendingCount;

        if ($("#home-disk-percent")) $("#home-disk-percent").textContent = diskPct;
        if ($("#home-disk-spec")) $("#home-disk-spec").textContent = diskPct;
        if ($("#home-active-window")) {
          $("#home-active-window").textContent = data.desktop?.active_window?.title || "Hyprland ativo";
        }
        if ($("#home-updates-count")) {
          $("#home-updates-count").textContent = sentinelData.quick
            ? "Verificando pacotes..."
            : (updatesLen ? `${updatesLen} atualizações` : "Arch em dia");
        }
        if ($("#home-updates-delta")) {
          $("#home-updates-delta").textContent = updatesLen ? `${updatesLen} UPD` : "NOMINAL";
        }
        if ($("#home-windows-delta")) {
          $("#home-windows-delta").textContent = `${winCount} WIN`;
        }
        if ($("#home-alerts-count")) $("#home-alerts-count").textContent = totalAlerts;
        if ($("#kpi-alerts-delta")) {
          $("#kpi-alerts-delta").textContent = totalAlerts ? `${totalAlerts} ATENÇÃO` : "NOMINAL";
        }
        if ($("#home-system-status")) {
          $("#home-system-status").textContent = totalAlerts ? "ATENÇÃO" : "NOMINAL";
        }
        if ($("#home-wake-chip")) {
          $("#home-wake-chip").textContent = wakeUp ? "ESCUTA ATIVA" : "ESCUTA PAUSADA";
        }

        const checks = [
          Boolean(ollama.ok),
          Boolean(data.voice?.stt?.available),
          Boolean(data.agy?.available),
          wakeUp,
          notesCount > 0,
        ];
        const readinessPct = Math.round((checks.filter(Boolean).length / checks.length) * 100);
        if ($("#home-readiness-pct")) $("#home-readiness-pct").textContent = `${readinessPct}%`;
        if ($("#home-readiness-ring")) {
          const dash = ((readinessPct / 100) * 138.2).toFixed(1);
          $("#home-readiness-ring").setAttribute("stroke-dasharray", `${dash} 138.2`);
        }

        const freeDiskScore = Math.max(15, 100 - diskNum);
        const vaultScore = Math.min(98, 45 + notesCount * 2);
        const voiceScore = data.voice?.stt?.available ? (wakeUp ? 96 : 82) : 35;
        const coreScore = ollama.ok ? 95 : 20;
        window.renderOrosTelemetryChart?.($("#home-telemetry-chart"), {
          labels: ["-4h", "-3h", "-2h", "-1h", "AGORA"],
          series: [
            { id: "core", label: "Orquestrador", color: "#38bdf8", values: [72, 80, 86, 91, coreScore] },
            { id: "voice", label: "Voz Local", color: "#10b981", values: [68, 76, 84, 90, voiceScore] },
            { id: "vault", label: "Cortex Vault", color: "#a855f7", values: [Math.max(30, vaultScore - 16), Math.max(35, vaultScore - 11), Math.max(40, vaultScore - 7), Math.max(45, vaultScore - 3), vaultScore] },
            { id: "health", label: "Disco Livre", color: "#f59e0b", values: [Math.min(99, freeDiskScore + 2), freeDiskScore + 1, freeDiskScore, freeDiskScore, freeDiskScore] },
          ],
        });

        if ($("#ai-sug-title") && $("#ai-sug-desc")) {
          if (pendingCount > 0) {
            $("#ai-sug-title").textContent = `${pendingCount} ação(ões) aguardando aprovação no Guardian`;
            $("#ai-sug-desc").textContent = "Revise comandos sensíveis antes da execução local.";
          } else if (warnCount > 0) {
            $("#ai-sug-title").textContent = `${warnCount} alerta(s) detectado(s) no Arch Sentinel`;
            $("#ai-sug-desc").textContent = (sentinelData.warnings?.[0] || "Verifique disco e pacotes do sistema.").slice(0, 120);
          } else if (updatesLen > 25) {
            $("#ai-sug-title").textContent = `${updatesLen} atualizações acumuladas no Arch Linux`;
            $("#ai-sug-desc").textContent = "Posso preparar um diagnóstico seguro de atualização para o Senhor.";
          } else {
            $("#ai-sug-title").textContent = "Todos os sistemas em prontidão operacional, Senhor";
            $("#ai-sug-desc").textContent = `${projectsCount} projetos e ${notesCount} notas indexadas prontos para comando.`;
          }
        }

        $("#note-count").textContent = notesCount;
        $("#project-count").textContent = projectsCount;
        $("#window-count").textContent = winCount;
        renderRecentNotes();
        renderRecentProjects();
        renderContinue();
      } catch (error) {
        toast(error.message, "warning-circle");
      } finally {
        state.inFlight.summary = null;
      }
    })();
    state.inFlight.summary = job;
    return job;
  }

  function renderRecentNotes() {
    const recent = state.recentNotes.length ? state.recentNotes : state.notes;
    $("#recent-notes").innerHTML = recent.slice(0, 7).map((note) => `
      <button class="recent-note" data-note="${escapeHtml(note.path)}">
        <i class="ph ph-file-text"></i><span>${escapeHtml(note.name)}</span>
      </button>
    `).join("") || `<div class="recent-note"><i class="ph ph-files"></i><span>Nenhuma nota</span></div>`;
    $$(".recent-note[data-note]").forEach((button) => button.addEventListener("click", () => openNote(button.dataset.note)));
  }

  function openProjectInChat(projectPath, projectName) {
    setView("chat");
    const input = $("#chat-input");
    input.value = `Analise o projeto ${projectName} em ${projectPath} e me diga o status atual.`;
    input.focus();
  }

  function renderRecentProjects() {
    const host = $("#recent-projects");
    if (!host) return;
    const recent = state.recentProjects.length ? state.recentProjects : state.projects;
    host.innerHTML = recent.slice(0, 3).map((project, idx) => {
      const pct = project.git ? (idx === 0 ? 88 : idx === 1 ? 72 : 64) : 45;
      return `
      <button class="pipeline-item" data-project="${escapeHtml(project.path)}" data-name="${escapeHtml(project.name)}">
        <div class="pipeline-item-head">
          <strong>${escapeHtml(project.name)}</strong>
          <span>${escapeHtml(project.language || "Local")}</span>
        </div>
        <div class="pipeline-item-meta">
          <span>${project.git ? `branch: ${escapeHtml(project.branch || "main")}` : "diretório local"}</span>
          <span>${escapeHtml(formatRelativeTime(project.modified))}</span>
        </div>
        <div class="pipeline-bar-track"><div class="pipeline-bar-fill" style="width:${pct}%"></div></div>
      </button>`;
    }).join("") || `<div class="pipeline-item"><strong>Nenhum projeto encontrado em /dev</strong></div>`;
    $$(".pipeline-item[data-project]", host).forEach((btn) => {
      btn.addEventListener("click", () => openProjectInChat(btn.dataset.project, btn.dataset.name));
    });
  }

  function renderContinue() {
    const notePool = state.recentNotes.length ? state.recentNotes : state.notes;
    const projPool = state.recentProjects.length ? state.recentProjects : state.projects;
    const items = [
      notePool[0] ? { icon: "notebook", title: notePool[0].name, meta: "Vault · Markdown", note: notePool[0].path } : null,
      projPool[0] ? { icon: "code", title: projPool[0].name, meta: `${projPool[0].language || "Projeto"} · ${projPool[0].branch || "local"}`, project: projPool[0].path } : null,
      { icon: "microphone", title: "Conversar por voz com OROS", meta: "OpenJarvis · Faster-Whisper + Ollama", voice: true },
    ].filter(Boolean);
    $("#continue-list").innerHTML = items.map((item, index) => `
      <button class="continue-item" data-index="${index}">
        <span class="continue-icon"><i class="ph ph-${item.icon}"></i></span>
        <span><strong>${escapeHtml(item.title)}</strong><small>${escapeHtml(item.meta)}</small></span>
        <i class="ph ph-arrow-right"></i>
      </button>
    `).join("");
    $$(".continue-item").forEach((button, index) => button.addEventListener("click", () => {
      const item = items[index];
      if (item.note) openNote(item.note);
      else if (item.project) setView("projects");
      else if (item.voice) {
        setView("core");
        voiceController?.handleMicClick(false, true);
      } else setView("chat");
    }));
  }

  function renderConversationList(filter = "") {
    const query = filter.trim().toLowerCase();
    const list = query
      ? state.conversations.filter((item) => item.title.toLowerCase().includes(query))
      : state.conversations;
    $("#conversation-list").innerHTML = list.map((item) => `
      <div class="conversation-row">
        <button class="conversation-item ${item.id === state.conversationId ? "active" : ""}" data-conversation="${item.id}">
          <i class="ph ph-chat-circle"></i><span>${escapeHtml(item.title)}</span>
        </button>
        <button class="conversation-delete" data-delete-conversation="${item.id}" title="Apagar conversa">
          <i class="ph ph-trash"></i>
        </button>
      </div>
    `).join("") || `<div class="conversation-item"><i class="ph ph-chats"></i><span>Sem conversas</span></div>`;

    $$(".conversation-item[data-conversation]").forEach((button) => {
      button.addEventListener("click", () => openConversation(Number(button.dataset.conversation)));
    });
    $$(".conversation-delete[data-delete-conversation]").forEach((button) => {
      button.addEventListener("click", async (event) => {
        event.stopPropagation();
        const id = Number(button.dataset.deleteConversation);
        try {
          await api(`/api/chat/history/${id}`, { method: "DELETE" });
          if (state.conversationId === id) {
            state.conversationId = null;
            $("#chat-title").textContent = "Nova conversa";
            resetChatMessages();
          }
          await loadConversations(true);
          state.loadedAt.summary = 0;
          toast("Conversa removida", "trash");
        } catch (error) {
          toast(error.message, "warning-circle");
        }
      });
    });
  }

  async function loadConversations(force = false) {
    if (!force && state.inFlight.chat) return state.inFlight.chat;
    const job = (async () => {
      try {
        const payload = await api("/api/chat/history");
        state.conversations = payload.conversations || [];
        state.loadedAt.chat = Date.now();
        $("#chat-count").textContent = state.conversations.length;
        renderConversationList($("#conversation-search")?.value || "");
      } catch (error) {
        toast(error.message, "warning-circle");
      } finally {
        state.inFlight.chat = null;
      }
    })();
    state.inFlight.chat = job;
    return job;
  }

  $("#conversation-search")?.addEventListener("input", (event) => {
    renderConversationList(event.target.value);
  });

  function welcomeHtml() {
    return `
      <div class="welcome-state">
        <h2>OROS pronto, Senhor</h2>
        <p>Clique no núcleo para falar ou digite uma instrução abaixo.</p>
        <div class="suggestions">
          <button data-prompt="Quais projetos eu tenho no meu diretório dev e em qual branch estão?">Meus projetos</button>
          <button data-prompt="Verifique a saúde atual do meu Arch Linux">Saúde do sistema</button>
          <button data-prompt="Veja minha tela atual e me diga o que está aberto">Ver desktop</button>
          <button data-prompt="Liste minhas notas recentes no Obsidian">Notas do Vault</button>
        </div>
      </div>`;
  }

  function chatCoreFrameHtml() {
    const attr = state.view === "chat" ? 'src="/oros-core.svg?v=9"' : 'data-src="/oros-core.svg?v=9"';
    return `<iframe id="chat-oros-core" class="chat-oros-core" ${attr} title="Núcleo orbital do OROS"></iframe>`;
  }

  function resetChatMessages() {
    const messages = $("#chat-messages");
    messages.innerHTML = `${chatCoreFrameHtml()}${welcomeHtml()}`;
    messages.classList.remove("conversation-active");
    bindSuggestions();
    setTimeout(() => {
      setOrosCoreState("idle");
      syncCorePlayback();
    }, 60);
  }

  async function createConversation() {
    const payload = await api("/api/chat/history", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title: "Nova conversa" }),
    });
    state.conversationId = payload.conversation_id;
    $("#chat-title").textContent = "Nova conversa";
    resetChatMessages();
    setChatLiveCaption("", "idle");
    if (state.view === "chat") {
      await loadConversations(true);
    } else {
      state.loadedAt.chat = 0;
    }
  }

  function bindSuggestions() {
    $$(".suggestions button").forEach((button) => button.addEventListener("click", () => {
      $("#chat-input").value = button.dataset.prompt;
      sendMessage();
    }));
  }

  async function openConversation(id) {
    try {
      const payload = await api(`/api/chat/history/${id}`);
      state.conversationId = id;
      $("#chat-title").textContent = payload.conversation.title;
      const rendered = payload.messages.map(renderMessage).join("");
      $("#chat-messages").innerHTML = `${chatCoreFrameHtml()}${rendered || welcomeHtml()}`;
      $("#chat-messages").classList.toggle("conversation-active", payload.messages.length > 0);
      bindMessageActions();
      bindSuggestions();
      const lastAssistant = [...payload.messages].reverse().find((message) => message.role === "assistant");
      setChatLiveCaption(lastAssistant?.content || "", "oros");
      setTimeout(() => {
        setOrosCoreState("idle");
        syncCorePlayback();
      }, 60);
      await loadConversations(true);
      $("#chat-messages").scrollTop = $("#chat-messages").scrollHeight;
    } catch (error) {
      toast(error.message, "warning-circle");
    }
  }

  function renderMarkdown(content) {
    if (!window.marked || !window.DOMPurify) return escapeHtml(content).replace(/\n/g, "<br>");
    marked.setOptions({ breaks: true, gfm: true });
    return DOMPurify.sanitize(marked.parse(content));
  }

  function renderMessage(message) {
    const user = message.role === "user";
    const assistant = message.role === "assistant";
    let body = escapeHtml(message.content).replace(/\n/g, "<br>");
    let metaExtra = "";
    if (assistant) {
      const data = message.payload || {};
      const answerText = data.answer || message.content || "";
      const ackHtml = data.ack ? `<p class="oros-ack-note"><i class="ph ph-lightning"></i>${escapeHtml(data.ack)}</p>` : "";
      body = ackHtml + renderMarkdown(answerText);
      const tools = (data.tools_used || []).map((t) =>
        `<span class="tool-pill"><i class="ph ${t.ok ? "ph-check" : "ph-warning"}"></i>${escapeHtml(t.name)}</span>`
      ).join("");
      if (tools) body += `<div class="tool-pills">${tools}</div>`;
      const sources = (data.sources || []).map((source) =>
        `<a href="${escapeHtml(source.url || "#")}" target="_blank" rel="noreferrer"><i class="ph ph-link"></i>${escapeHtml(source.title)}</a>`
      ).join("");
      if (sources) body += `<div class="sources-inline">${sources}</div>`;
      const encodedSpeak = encodeURIComponent(answerText);
      metaExtra = `<button class="message-speak-btn" data-speak="${encodedSpeak}" title="Ouvir resposta"><i class="ph ph-speaker-high"></i></button>`;
    }
    return `
      <article class="message ${user ? "user" : "assistant"}">
        <div class="message-avatar"><i class="ph ${user ? "ph-user" : "ph-sparkle"}"></i></div>
        <div class="message-body">
          <div class="message-meta">
            <strong>${user ? "Você" : "OROS"}</strong>
            <span>${message.payload?.model ? escapeHtml(message.payload.model) : "Agora"}</span>
            ${metaExtra}
          </div>
          <div class="message-content">${body}</div>
        </div>
      </article>`;
  }

  function bindMessageActions() {
    $$(".message-speak-btn[data-speak]").forEach((btn) => {
      if (btn.dataset.bound) return;
      btn.dataset.bound = "1";
      btn.addEventListener("click", () => {
        const text = decodeURIComponent(btn.dataset.speak || "");
        if (text) speakText(text);
      });
    });
  }

  const ttsPlayer = new Audio();
  ttsPlayer.preload = "auto";
  ttsPlayer.crossOrigin = "anonymous";
  let audioUnlocked = false;
  let ttsAudioCtx = null;
  let ttsSourceNode = null;
  let ttsAnalyser = null;
  let ttsSyncFrame = null;

  function ensureTtsAnalyser() {
    if (ttsAnalyser) {
      if (ttsAudioCtx?.state === "suspended") ttsAudioCtx.resume().catch(() => {});
      return ttsAnalyser;
    }
    try {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return null;
      ttsAudioCtx = new Ctx();
      ttsSourceNode = ttsAudioCtx.createMediaElementSource(ttsPlayer);
      ttsAnalyser = ttsAudioCtx.createAnalyser();
      ttsAnalyser.fftSize = 256;
      ttsAnalyser.smoothingTimeConstant = 0.42;
      ttsSourceNode.connect(ttsAnalyser);
      ttsAnalyser.connect(ttsAudioCtx.destination);
      if (ttsAudioCtx.state === "suspended") ttsAudioCtx.resume().catch(() => {});
      return ttsAnalyser;
    } catch {
      return null;
    }
  }

  function stopTtsAudioSync() {
    if (ttsSyncFrame) cancelAnimationFrame(ttsSyncFrame);
    ttsSyncFrame = null;
    emitCoreAudioLevel(0, 0, 0, 0, false);
  }

  function startTtsAudioSync() {
    stopTtsAudioSync();
    const analyserNode = ensureTtsAnalyser();
    if (!analyserNode) return;
    const timeBuf = new Uint8Array(analyserNode.fftSize);
    const freqBuf = new Uint8Array(analyserNode.frequencyBinCount);

    const tick = () => {
      if (ttsPlayer.paused || ttsPlayer.ended) {
        stopTtsAudioSync();
        return;
      }
      analyserNode.getByteTimeDomainData(timeBuf);
      analyserNode.getByteFrequencyData(freqBuf);

      let sumSq = 0;
      for (let i = 0; i < timeBuf.length; i++) {
        const v = (timeBuf[i] - 128) / 128;
        sumSq += v * v;
      }
      const rms = Math.sqrt(sumSq / timeBuf.length);
      // Normalize speech RMS (~0.02..0.28) cleanly into 0..1 envelope
      const level = Math.min(1, Math.max(0, (rms - 0.012) * 4.4));

      // Vocal frequency bands: low (chest), mid (formants), high (sibilants)
      let lowSum = 0, midSum = 0, highSum = 0;
      for (let i = 1; i < 8; i++) lowSum += freqBuf[i];
      for (let i = 8; i < 32; i++) midSum += freqBuf[i];
      for (let i = 32; i < 72; i++) highSum += freqBuf[i];
      const low = (lowSum / 7) / 255;
      const mid = (midSum / 24) / 255;
      const high = (highSum / 40) / 255;

      emitCoreAudioLevel(level, low, mid, high, true);
      ttsSyncFrame = requestAnimationFrame(tick);
    };
    ttsSyncFrame = requestAnimationFrame(tick);
  }

  function unlockAudio() {
    try {
      ensureTtsAnalyser();
      if (ttsAudioCtx) {
        if (ttsAudioCtx.state === "suspended") {
          ttsAudioCtx.resume().catch(() => {});
        }
        if (!audioUnlocked) {
          const buf = ttsAudioCtx.createBuffer(1, 1, 22050);
          const src = ttsAudioCtx.createBufferSource();
          src.buffer = buf;
          src.connect(ttsAudioCtx.destination);
          src.start(0);
          audioUnlocked = true;
        }
      }
    } catch {}
  }

  function syncAutoSpeakUI() {
    const on = Boolean(preferences.autoSpeak);
    const title = on ? "Voz automática ligada (clique para silenciar)" : "Voz automática desligada (clique para ativar)";
    const iconHtml = `<i class="ph ${on ? "ph-speaker-high" : "ph-speaker-slash"}"></i>`;
    [$("#auto-speak-toggle"), $("#chamber-auto-speak")].forEach((btn) => {
      if (!btn) return;
      btn.classList.toggle("active", on);
      btn.setAttribute("aria-pressed", String(on));
      btn.innerHTML = iconHtml;
      btn.title = title;
    });
  }
  syncAutoSpeakUI();
  $("#auto-speak-toggle")?.addEventListener("click", () => {
    unlockAudio();
    preferences.autoSpeak = !preferences.autoSpeak;
    savePreferences({ immediate: true });
    syncAutoSpeakUI();
    if (!preferences.autoSpeak) stopSpeaking();
    toast(preferences.autoSpeak ? "Respostas por voz ativadas" : "Respostas por voz silenciadas", preferences.autoSpeak ? "speaker-high" : "speaker-slash");
  });

  let speechRunId = 0;
  let speechAbortController = null;
  let activePlayResolve = null;
  let uiVoiceLockTimer = null;
  let lastSpeechStoppedByUser = false;

  function notifyUiVoiceState(active, { ttl = 18, beacon = false } = {}) {
    if (uiVoiceLockTimer) {
      clearInterval(uiVoiceLockTimer);
      uiVoiceLockTimer = null;
    }
    const body = JSON.stringify({ active: Boolean(active), ttl, source: "ui" });
    if (beacon && navigator.sendBeacon) {
      try {
        navigator.sendBeacon("/api/voice/ui-state", new Blob([body], { type: "application/json" }));
        return;
      } catch {}
    }
    fetch("/api/voice/ui-state", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body,
      keepalive: true,
    }).catch(() => {});

    if (active && !beacon) {
      uiVoiceLockTimer = setInterval(() => {
        if (document.hidden) {
          notifyUiVoiceState(false, { beacon: true });
          return;
        }
        fetch("/api/voice/ui-state", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body,
          keepalive: true,
        }).catch(() => {});
      }, 8000);
    }
  }

  function stopSpeaking(releaseLock = false, internal = false) {
    lastSpeechStoppedByUser = !internal;
    speechRunId += 1;
    if (speechAbortController) {
      try { speechAbortController.abort(); } catch {}
      speechAbortController = null;
    }
    stopTtsAudioSync();
    const resolvePending = activePlayResolve;
    activePlayResolve = null;
    if (state.currentAudio && state.currentAudio !== ttsPlayer) {
      try {
        state.currentAudio.onplay = null;
        state.currentAudio.onended = null;
        state.currentAudio.onerror = null;
        state.currentAudio.pause();
        state.currentAudio.currentTime = 0;
      } catch {}
    }
    try {
      ttsPlayer.onplay = null;
      ttsPlayer.onended = null;
      ttsPlayer.onerror = null;
      ttsPlayer.pause();
      ttsPlayer.currentTime = 0;
    } catch {}
    state.currentAudio = null;
    if (state.currentAudioUrl) {
      URL.revokeObjectURL(state.currentAudioUrl);
      state.currentAudioUrl = null;
    }
    if ("speechSynthesis" in window) {
      try { window.speechSynthesis.cancel(); } catch {}
    }
    resolvePending?.();
    if (releaseLock && !voiceController?.isActive?.()) {
      notifyUiVoiceState(false);
    }
  }

  function splitSpeechSentences(text) {
    const cleaned = String(text || "")
      .replace(/```[\s\S]*?```/g, " Veja o código exibido na tela. ")
      .replace(/[#*_`>|~]+/g, " ")
      .replace(/\s+/g, " ")
      .trim();
    if (!cleaned) return [];
    if (cleaned.length <= 280) return [cleaned];
    const raw = cleaned.split(/(?<=[.!?])\s+|\n+/).map((s) => s.trim()).filter(Boolean);
    const merged = [];
    for (const part of raw) {
      if (merged.length && (merged[merged.length - 1].length + part.length + 1) <= 280) {
        merged[merged.length - 1] = `${merged[merged.length - 1]} ${part}`;
      } else {
        merged.push(part);
      }
    }
    return merged.slice(0, 6);
  }

  let lastFallbackNoticeAt = 0;

  async function fetchSpeechBlob(sentence, voice, signal) {
    const response = await fetch("/api/voice/speak", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: sentence, voice }),
      signal,
    });
    if (!response.ok) throw new Error("Neural TTS indisponível");
    if (response.headers.get("X-OROS-Voice-Fallback") === "1") {
      const now = Date.now();
      if (now - lastFallbackNoticeAt > 45000) {
        lastFallbackNoticeAt = now;
        const used = response.headers.get("X-OROS-Voice-Used") || "Piper local";
        toast(`Voz online indisponível no momento; usando fallback local (${used}).`, "warning-circle");
      }
    }
    const blob = await response.blob();
    if (!blob || blob.size < 100) throw new Error("Áudio TTS vazio");
    return blob;
  }

  async function playSpeechBlob(blob, runId) {
    if (runId !== speechRunId) return;
    if (state.currentAudioUrl) {
      URL.revokeObjectURL(state.currentAudioUrl);
      state.currentAudioUrl = null;
    }
    const url = URL.createObjectURL(blob);
    state.currentAudioUrl = url;

    ensureTtsAnalyser();
    if (ttsAudioCtx?.state === "suspended") {
      try { await ttsAudioCtx.resume(); } catch {}
    }
    const useRoutedAnalyser = Boolean(ttsAudioCtx && ttsAudioCtx.state === "running" && ttsAnalyser);
    const player = useRoutedAnalyser ? ttsPlayer : new Audio();
    player.src = url;
    state.currentAudio = player;

    await new Promise((resolve) => {
      if (runId !== speechRunId) { resolve(); return; }
      const settle = () => {
        player.onplay = null;
        player.onended = null;
        player.onerror = null;
        if (activePlayResolve === settle) activePlayResolve = null;
        stopTtsAudioSync();
        resolve();
      };
      activePlayResolve = settle;
      player.onplay = () => {
        if (runId !== speechRunId) return;
        setOrosCoreState("speaking");
        if (useRoutedAnalyser) startTtsAudioSync();
      };
      player.onended = settle;
      player.onerror = settle;
      const playPromise = player.play();
      if (playPromise && playPromise.catch) {
        playPromise.catch((err) => {
          console.warn("OROS audio playback blocked:", err);
          toast("Clique no ícone de alto-falante para liberar o áudio no navegador", "speaker-high");
          settle();
        });
      }
    });
  }

  async function speakText(text, opts = {}) {
    stopSpeaking(false, true);
    lastSpeechStoppedByUser = false;
    const clean = String(text || "").trim();
    if (!clean) return;
    const runId = speechRunId;
    const abortCtrl = new AbortController();
    speechAbortController = abortCtrl;
    const voice = opts.voice || preferences.voice || $("#voice-select")?.value || "en-AU-WilliamMultilingualNeural";
    setChatLiveCaption(clean, "oros");
    notifyUiVoiceState(true, { ttl: 20 });

    const sentences = splitSpeechSentences(clean);
    if (!sentences.length) {
      if (!opts.keepUiLock && !voiceController?.isActive?.()) notifyUiVoiceState(false);
      return;
    }

    let playedAny = false;
    try {
      // Double-buffered sentence pipeline: plays chunk N while prefetching chunk N+1 in parallel
      let pendingPromise = fetchSpeechBlob(sentences[0], voice, abortCtrl.signal);
      for (let i = 0; i < sentences.length; i++) {
        if (runId !== speechRunId) return;
        const blob = await pendingPromise;
        if (runId !== speechRunId) return;
        const nextPromise = i + 1 < sentences.length
          ? fetchSpeechBlob(sentences[i + 1], voice, abortCtrl.signal)
          : null;
        playedAny = true;
        await playSpeechBlob(blob, runId);
        pendingPromise = nextPromise;
      }
      if (runId === speechRunId) {
        stopSpeaking(!opts.keepUiLock, true);
        setOrosCoreState(opts.keepStateOnEnd || "idle");
      }
    } catch (err) {
      if (err?.name === "AbortError" || runId !== speechRunId) return;
      stopTtsAudioSync();
      if (!playedAny && !document.hidden && "speechSynthesis" in window) {
        setOrosCoreState("speaking");
        await new Promise((resolve) => {
          const spoken = clean.replace(/[#*_`\[\]]/g, " ").slice(0, 900);
          const utterance = new SpeechSynthesisUtterance(spoken);
          utterance.lang = "pt-BR";
          utterance.rate = 1.02;
          utterance.onend = () => resolve();
          utterance.onerror = () => resolve();
          window.speechSynthesis.cancel();
          window.speechSynthesis.speak(utterance);
        });
      }
      if (runId === speechRunId) setOrosCoreState(opts.keepStateOnEnd || "idle");
    } finally {
      if (runId === speechRunId && !opts.keepUiLock && !voiceController?.isActive?.()) {
        notifyUiVoiceState(false);
      }
    }
  }

  async function sendChatWithStream(message, voiceMode, onStatus, onAck, onPrompt) {
    let receivedEvent = false;
    try {
      const response = await fetch("/api/chat/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message,
          conversation_id: state.conversationId,
          voice_mode: voiceMode,
        }),
      });
      if (!response.ok || !response.body) {
        throw new Error("Stream indisponível");
      }
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let finalPayload = null;

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const parts = buffer.split("\n\n");
        buffer = parts.pop() || "";
        for (const chunk of parts) {
          const line = chunk.split("\n").find((l) => l.startsWith("data:"));
          if (!line) continue;
          try {
            const event = JSON.parse(line.slice(5).trim());
            receivedEvent = true;
            if (event.type === "ack" && event.text) onAck?.(event.text);
            else if (event.type === "prompt" && event.text) onPrompt?.(event);
            else if (event.type === "step") onStatus?.(event.detail || event.label);
            else if (event.type === "tool_start") onStatus?.(`Usando ${event.tool}...`);
            else if (event.type === "tool_done") onStatus?.(`Concluiu ${event.tool}`);
            else if (event.type === "approval_required") onStatus?.("Ação requer aprovação no Guardian");
            else if (event.type === "done") finalPayload = event;
            else if (event.type === "error") {
              const serverErr = new Error(event.error || "Erro no stream");
              serverErr.fromServerEvent = true;
              throw serverErr;
            }
          } catch (parseErr) {
            if (parseErr instanceof SyntaxError) continue;
            throw parseErr;
          }
        }
      }
      if (finalPayload) return finalPayload;
    } catch (err) {
      if (err?.fromServerEvent || receivedEvent) throw err;
    }
    return api("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message,
        conversation_id: state.conversationId,
        voice_mode: voiceMode,
      }),
    });
  }

  function showHomeReplyLoading(promptText) {
    const tray = $("#home-reply-tray");
    if (!tray) return;
    tray.hidden = false;
    state.lastHomeReply = "";
    if ($("#home-reply-title")) $("#home-reply-title").textContent = "OROS · Orquestrando...";
    if ($("#home-reply-prompt")) $("#home-reply-prompt").textContent = `Você: ${promptText}`;
    if ($("#home-reply-body")) {
      $("#home-reply-body").innerHTML = `<div class="typing"><i></i><i></i><i></i><span class="typing-status" id="home-typing-status">Analisando...</span></div>`;
    }
    if ($("#home-reply-speak")) $("#home-reply-speak").disabled = true;
  }

  function updateHomeReplyStatus(statusText) {
    if ($("#home-reply-title")) $("#home-reply-title").textContent = `OROS · ${statusText}`;
    if ($("#home-typing-status")) $("#home-typing-status").textContent = statusText;
  }

  function showHomeReplyResult(payload) {
    const tray = $("#home-reply-tray");
    if (!tray) return;
    tray.hidden = false;
    const answerText = payload.answer || "";
    state.lastHomeReply = answerText;
    if ($("#home-reply-title")) {
      $("#home-reply-title").textContent = `OROS · ${payload.model || state.activeModel || "local"}`;
    }
    const ackHtml = payload.ack ? `<p class="oros-ack-note"><i class="ph ph-lightning"></i>${escapeHtml(payload.ack)}</p>` : "";
    let body = ackHtml + renderMarkdown(answerText);
    const tools = (payload.tools_used || []).map((t) =>
      `<span class="tool-pill"><i class="ph ${t.ok ? "ph-check" : "ph-warning"}"></i>${escapeHtml(t.name)}</span>`
    ).join("");
    if (tools) body += `<div class="tool-pills">${tools}</div>`;
    const sources = (payload.sources || []).map((source) =>
      `<a href="${escapeHtml(source.url || "#")}" target="_blank" rel="noreferrer"><i class="ph ph-link"></i>${escapeHtml(source.title)}</a>`
    ).join("");
    if (sources) body += `<div class="sources-inline">${sources}</div>`;
    if ($("#home-reply-body")) $("#home-reply-body").innerHTML = body;
    if ($("#home-reply-speak")) $("#home-reply-speak").disabled = !answerText;
  }

  function showHomeReplyError(errorMessage) {
    const tray = $("#home-reply-tray");
    if (!tray) return;
    tray.hidden = false;
    state.lastHomeReply = "";
    if ($("#home-reply-title")) $("#home-reply-title").textContent = "OROS · Atenção";
    if ($("#home-reply-body")) $("#home-reply-body").innerHTML = `<p>${escapeHtml(errorMessage)}</p>`;
    if ($("#home-reply-speak")) $("#home-reply-speak").disabled = true;
  }

  function showChamberTyping() {
    const list = $("#chamber-stream-list");
    if (!list) return;
    list.querySelector(".chamber-empty")?.remove();
    list.querySelector("#chamber-typing")?.remove();
    const wrap = document.createElement("div");
    wrap.id = "chamber-typing";
    wrap.className = "chamber-bubble assistant";
    wrap.innerHTML = `<div class="chamber-typing"><div class="typing"><i></i><i></i><i></i></div><span class="typing-status" id="chamber-typing-status">Orquestrando...</span></div>`;
    list.appendChild(wrap);
    list.scrollTop = list.scrollHeight;
  }

  function updateChamberTyping(statusText) {
    const el = $("#chamber-typing-status");
    if (el && statusText) el.textContent = statusText;
  }

  function removeChamberTyping() {
    $("#chamber-typing")?.remove();
  }

  function appendChamberMessage(role, text, metaText = "", toolsUsed = [], ackNote = "") {
    const list = $("#chamber-stream-list");
    if (!list) return;
    list.querySelector(".chamber-empty")?.remove();
    const wrap = document.createElement("div");
    wrap.className = `chamber-bubble ${role === "user" ? "user" : "assistant"}`;
    const nowStr = new Date().toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
    if (role === "assistant") {
      const ackHtml = ackNote ? `<p class="oros-ack-note"><i class="ph ph-lightning"></i>${escapeHtml(ackNote)}</p>` : "";
      let body = `<div class="chamber-bubble-content">${ackHtml}${renderMarkdown(text)}</div>`;
      if (Array.isArray(toolsUsed) && toolsUsed.length) {
        const pills = toolsUsed.map((t) =>
          `<span class="tool-pill"><i class="ph ${t.ok ? "ph-check" : "ph-warning"}"></i>${escapeHtml(t.name)}</span>`
        ).join("");
        body += `<div class="tool-pills">${pills}</div>`;
      }
      const encodedSpeak = encodeURIComponent(text || "");
      wrap.innerHTML = `
        ${body}
        <div class="chamber-bubble-foot">
          <span class="chamber-bubble-meta">OROS · ${nowStr}${metaText ? ` · ${escapeHtml(metaText)}` : ""}</span>
          <button type="button" class="message-speak-btn" data-speak="${encodedSpeak}" title="Ouvir resposta"><i class="ph ph-speaker-high"></i></button>
        </div>`;
      bindMessageActions();
    } else {
      wrap.innerHTML = `<div>${escapeHtml(text)}</div><div class="chamber-bubble-foot"><span class="chamber-bubble-meta">Senhor · ${nowStr}${metaText ? ` · ${escapeHtml(metaText)}` : ""}</span></div>`;
    }
    list.appendChild(wrap);
    list.scrollTop = list.scrollHeight;
    if ($("#chamber-msg-count")) {
      $("#chamber-msg-count").textContent = `${list.querySelectorAll(".chamber-bubble:not(#chamber-typing)").length} msgs`;
    }
  }

  let sendBusy = false;

  function setSendButtonsDisabled(disabled) {
    ["#send-message", "#home-command-send", "#chamber-send-btn"].forEach((sel) => {
      const btn = $(sel);
      if (btn) btn.disabled = disabled;
    });
  }

  async function sendMessage(overrideText = null, options = {}) {
    if (sendBusy) return null;
    const input = $("#chat-input");
    const message = (overrideText !== null ? overrideText : input.value).trim();
    if (!message) return null;

    const target = options.target || state.view;
    sendBusy = true;
    lastSpeechStoppedByUser = false;
    unlockAudio();
    const shouldSpeak = Boolean(options.speak || state.voiceReply || preferences.autoSpeak);
    state.voiceReply = false;

    try {
      if (!state.conversationId) {
        await createConversation();
      }
      setChatLiveCaption(message, "you");
      appendChamberMessage("user", message);
      showChamberTyping();
      if (target === "home") {
        showHomeReplyLoading(message);
      }

      const messages = $("#chat-messages");
      messages.querySelector(".welcome-state")?.remove();
      messages.classList.add("conversation-active");
      messages.insertAdjacentHTML("beforeend", renderMessage({ role: "user", content: message }));
      messages.insertAdjacentHTML(
        "beforeend",
        `<article class="message assistant" id="typing-message"><div class="message-avatar"><i class="ph ph-sparkle"></i></div><div class="message-body"><div class="message-meta"><strong>OROS</strong></div><div class="typing"><i></i><i></i><i></i><span class="typing-status" id="typing-status">Orquestrando...</span></div></div></article>`,
      );
      if (overrideText === null) {
        input.value = "";
        input.style.height = "42px";
      }
      messages.scrollTop = messages.scrollHeight;
      setSendButtonsDisabled(true);
      $("#chat-status").textContent = "Processando...";
      setOrosCoreState("processing", true);

      let ackText = "";
      let ackSpeakPromise = null;
      let voiceQueue = Promise.resolve();
      const enqueueSpeech = (speechText, speechOpts = {}) => {
        if (!shouldSpeak || !speechText) return voiceQueue;
        voiceQueue = voiceQueue
          .catch(() => {})
          .then(async () => {
            if (lastSpeechStoppedByUser || document.hidden) return;
            await speakText(speechText, speechOpts);
            await new Promise((r) => setTimeout(r, 120));
          });
        return voiceQueue;
      };

      const appendPromptBanner = (promptText) => {
        const html = `<p class="oros-prompt-note"><i class="ph ph-terminal-window"></i>${escapeHtml(promptText)}</p>`;
        const typingBody = $("#typing-message .message-body");
        if (typingBody) typingBody.insertAdjacentHTML("beforeend", html);
        const chamberTyping = $("#chamber-typing");
        if (chamberTyping) chamberTyping.insertAdjacentHTML("beforeend", html);
        if (target === "home") {
          const homeBody = $("#home-reply-body");
          if (homeBody) homeBody.insertAdjacentHTML("beforeend", html);
        }
      };

      const payload = await sendChatWithStream(
        message,
        shouldSpeak,
        (statusText) => {
          const label = $("#typing-status");
          if (label) label.textContent = statusText;
          $("#chat-status").textContent = statusText;
          updateChamberTyping(statusText);
          if (target === "home") updateHomeReplyStatus(statusText);
          if (document.body.classList.contains("chat-immersive") && statusText && !statusText.toLowerCase().includes("modelo local")) {
            if ($("#immersive-state-pill")) $("#immersive-state-pill").textContent = statusText;
          }
        },
        (ack) => {
          ackText = ack;
          setChatLiveCaption(ack, "oros");
          if ($("#typing-status")) $("#typing-status").textContent = ack;
          const typingBody = $("#typing-message .message-body");
          if (typingBody && !typingBody.querySelector(".oros-ack-note")) {
            typingBody.insertAdjacentHTML("afterbegin", `<p class="oros-ack-note"><i class="ph ph-lightning"></i>${escapeHtml(ack)}</p>`);
          }
          updateChamberTyping(ack);
          const chamberTyping = $("#chamber-typing");
          if (chamberTyping && !chamberTyping.querySelector(".oros-ack-note")) {
            chamberTyping.insertAdjacentHTML("afterbegin", `<p class="oros-ack-note"><i class="ph ph-lightning"></i>${escapeHtml(ack)}</p>`);
          }
          if (target === "home") {
            updateHomeReplyStatus(ack);
            const homeBody = $("#home-reply-body");
            if (homeBody && !homeBody.querySelector(".oros-ack-note")) {
              homeBody.insertAdjacentHTML("afterbegin", `<p class="oros-ack-note"><i class="ph ph-lightning"></i>${escapeHtml(ack)}</p>`);
            }
          }
          if (shouldSpeak && !ackSpeakPromise) {
            ackSpeakPromise = enqueueSpeech(ack, { keepStateOnEnd: "processing", keepUiLock: true });
          }
        },
        (promptEvent) => {
          const promptText = String(promptEvent?.text || "").trim();
          if (!promptText) return;
          if ($("#typing-status")) $("#typing-status").textContent = promptText;
          $("#chat-status").textContent = promptText;
          updateChamberTyping(promptText);
          if (target === "home") updateHomeReplyStatus(promptText);
          if (document.body.classList.contains("chat-immersive") && $("#immersive-state-pill")) {
            $("#immersive-state-pill").textContent = promptText;
          }
          setChatLiveCaption(promptText, "oros");
          appendPromptBanner(promptText);
          showToast(promptText, "info");
          enqueueSpeech(promptText, { keepStateOnEnd: "processing", keepUiLock: true });
        },
      );

      if (ackText && !payload.ack) payload.ack = ackText;
      $("#typing-message")?.remove();
      removeChamberTyping();
      messages.insertAdjacentHTML("beforeend", renderMessage({ role: "assistant", content: payload.answer, payload }));
      const toolsList = payload.tools_used || [];
      const toolsUsed = toolsList.map((t) => t.name).join(", ");
      appendChamberMessage("assistant", payload.answer || "", toolsUsed, toolsList, payload.ack || ackText);
      if (target === "home") {
        showHomeReplyResult(payload);
      }
      bindMessageActions();
      setChatLiveCaption(payload.answer, "oros");
      if (payload.conversation_id) state.conversationId = payload.conversation_id;
      if (state.view === "chat") {
        await loadConversations(true);
      } else {
        state.loadedAt.chat = 0;
        state.loadedAt.summary = 0;
      }
      messages.scrollTop = messages.scrollHeight;

      if (shouldSpeak && payload.answer) {
        await enqueueSpeech(payload.answer, {});
        if (lastSpeechStoppedByUser || document.hidden) {
          setOrosCoreState("idle");
          return payload;
        }
      } else {
        await voiceQueue.catch(() => {});
        setOrosCoreState("idle");
      }
      return payload;
    } catch (error) {
      $("#typing-message")?.remove();
      removeChamberTyping();
      const errText = `Não consegui concluir a ação: ${error.message}`;
      $("#chat-messages").insertAdjacentHTML(
        "beforeend",
        renderMessage({ role: "assistant", content: errText }),
      );
      appendChamberMessage("assistant", errText);
      if (target === "home") showHomeReplyError(errText);
      setOrosCoreState("idle");
      return null;
    } finally {
      sendBusy = false;
      setSendButtonsDisabled(false);
      $("#chat-status").textContent = "OROS pronto";
      $("#chat-messages").scrollTop = $("#chat-messages").scrollHeight;
    }
  }

  $("#send-message")?.addEventListener("click", () => sendMessage());
  $("#chat-input")?.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      sendMessage();
    }
  });
  $("#chat-input")?.addEventListener("input", (event) => {
    event.target.style.height = "42px";
    event.target.style.height = `${Math.min(event.target.scrollHeight, 160)}px`;
  });
  $("#new-chat")?.addEventListener("click", createConversation);
  $("#immersive-chat-toggle")?.addEventListener("click", () => {
    document.body.classList.toggle("chat-immersive");
    const immersive = document.body.classList.contains("chat-immersive");
    $("#immersive-chat-toggle")?.setAttribute("aria-pressed", String(immersive));
    setTimeout(() => setOrosCoreState(immersive ? "listening" : "idle"), 80);
  });
  bindSuggestions();

  $("#home-command-send")?.addEventListener("click", () => {
    const command = $("#home-command").value.trim();
    if (!command) return;
    $("#home-command").value = "";
    sendMessage(command, { target: "home" });
  });
  $("#home-command")?.addEventListener("keydown", (event) => {
    if (event.key === "Enter") $("#home-command-send").click();
  });
  $("#home-reply-close")?.addEventListener("click", () => {
    const tray = $("#home-reply-tray");
    if (tray) tray.hidden = true;
  });
  $("#home-reply-speak")?.addEventListener("click", () => {
    unlockAudio();
    if (state.lastHomeReply) speakText(state.lastHomeReply);
  });
  $("#home-reply-chamber")?.addEventListener("click", () => setView("core"));
  $("#home-reply-chat")?.addEventListener("click", () => setView("chat"));

  // Hero & Mission Control Deck quick actions
  $("#hero-talk-btn")?.addEventListener("click", () => {
    fireAllCorePings();
    setView("core");
  });
  $("#home-core-chamber")?.addEventListener("click", () => {
    fireAllCorePings();
  });
  $("#home-core-chamber")?.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      fireAllCorePings();
    }
  });
  $("#hero-agy-btn")?.addEventListener("click", () => {
    setView("chat");
    const input = $("#chat-input");
    input.value = "Use o Antigravity CLI no projeto /home/borges/dev/oros para ";
    input.focus();
  });

  // Mini-Chamber tabs (Órbita | Estados | Vault) on Home
  $$("[data-core-tab]").forEach((tab) => {
    tab.addEventListener("click", () => {
      window.orosSound?.playClick?.();
      const target = tab.dataset.coreTab;
      $$("[data-core-tab]").forEach((t) => t.classList.toggle("active", t === tab));
      $$(".core-tab-pane").forEach((pane) => pane.classList.toggle("active", pane.id === `core-pane-${target}`));
    });
  });

  // Manual Cognitive State buttons (Home Mini-Chamber + Dedicated Core Chamber)
  $$("[data-set-state]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const next = btn.dataset.setState;
      setOrosCoreState(next, true);
    });
  });

  // Sync Telemetry button on Home
  $("#home-sync-telemetry")?.addEventListener("click", async () => {
    const btn = $("#home-sync-telemetry");
    btn?.classList.add("spinning");
    fireAllCorePings();
    await loadDashboardSummary(true);
    setTimeout(() => {
      btn?.classList.remove("spinning");
      toast("Telemetria local sincronizada.", "arrows-clockwise", {
        title: "Telemetria Sincronizada",
        code: "SYNC // OK",
        level: "success",
      });
    }, 450);
  });

  // Quick AI Prompt chips + Briefing buttons on Home
  $$("[data-home-prompt]").forEach((chip) => {
    chip.addEventListener("click", () => {
      window.orosSound?.playClick?.();
      sendMessage(chip.dataset.homePrompt, { target: "home" });
    });
  });
  $("#home-run-briefing")?.addEventListener("click", () => {
    sendMessage("Faça um briefing operacional curto do meu ambiente Arch Linux, projetos e notas recentes.", { target: "home" });
  });
  $("#ai-sug-action")?.addEventListener("click", () => {
    sendMessage("Analise a saúde atual do sistema, alertas do Sentinel e sugira a próxima ação prioritária.", { target: "home" });
  });

  // Dedicated Core Chamber Controls (Closable Side Chat Drawer + Zen Mode)
  const syncChamberDrawerUI = () => {
    const shell = $("#chamber-shell");
    if (!shell) return;
    const isZen = shell.classList.contains("zen-mode");
    const closed = shell.classList.contains("drawer-closed") || isZen;
    const toggleBtn = $("#chamber-drawer-toggle");
    if (toggleBtn) {
      toggleBtn.classList.toggle("active", !closed);
      toggleBtn.setAttribute("aria-expanded", String(!closed));
      toggleBtn.innerHTML = closed
        ? `<i class="ph ph-chat-teardrop-text"></i><span>ABRIR CHAT</span>`
        : `<i class="ph ph-sidebar-simple"></i><span>FECHAR CHAT</span>`;
    }
    const zenBtn = $("#chamber-zen-toggle");
    if (zenBtn) {
      zenBtn.classList.toggle("active", isZen);
      zenBtn.innerHTML = isZen
        ? `<i class="ph ph-eye"></i><span>SAIR DO ZEN</span>`
        : `<i class="ph ph-eye-slash"></i><span>MODO ZEN</span>`;
    }
  };
  const setChamberDrawerOpen = (open) => {
    const shell = $("#chamber-shell");
    if (!shell) return;
    shell.classList.toggle("drawer-closed", !open);
    if (open) shell.classList.remove("zen-mode");
    localStorage.setItem("oros-chamber-drawer", open ? "open" : "closed");
    syncChamberDrawerUI();
  };
  if (localStorage.getItem("oros-chamber-drawer") === "closed") {
    $("#chamber-shell")?.classList.add("drawer-closed");
  }
  syncChamberDrawerUI();

  $("#chamber-drawer-close")?.addEventListener("click", () => {
    window.orosSound?.playClick?.();
    setChamberDrawerOpen(false);
  });
  $("#chamber-drawer-toggle")?.addEventListener("click", () => {
    window.orosSound?.playClick?.();
    const shell = $("#chamber-shell");
    const isClosed = shell?.classList.contains("drawer-closed") || shell?.classList.contains("zen-mode");
    setChamberDrawerOpen(Boolean(isClosed));
  });
  $("#chamber-zen-toggle")?.addEventListener("click", () => {
    window.orosSound?.playClick?.();
    const shell = $("#chamber-shell");
    if (!shell) return;
    const isZen = shell.classList.toggle("zen-mode");
    if (!isZen) {
      shell.classList.toggle("drawer-closed", localStorage.getItem("oros-chamber-drawer") === "closed");
    }
    syncChamberDrawerUI();
  });
  $("#chamber-auto-speak")?.addEventListener("click", () => {
    $("#auto-speak-toggle")?.click();
  });
  $("#chamber-ping-btn")?.addEventListener("click", fireAllCorePings);
  $("#chamber-form")?.addEventListener("submit", (event) => {
    event.preventDefault();
    const inp = $("#chamber-input");
    const text = (inp?.value || "").trim();
    if (!text) return;
    inp.value = "";
    const shell = $("#chamber-shell");
    if (shell && shell.classList.contains("drawer-closed") && !shell.classList.contains("zen-mode")) {
      setChamberDrawerOpen(true);
    }
    sendMessage(text, { target: "core" });
  });
  $$("[data-chamber-prompt]").forEach((chip) => {
    chip.addEventListener("click", () => {
      window.orosSound?.playClick?.();
      sendMessage(chip.dataset.chamberPrompt, { target: "core" });
    });
  });
  $("#hero-garden-btn")?.addEventListener("click", async () => {
    try {
      const res = await api("/api/vault/garden");
      if (res.daily_note) {
        await openNote(res.daily_note);
        toast("Nota do dia pronta no Vault", "notebook");
      }
    } catch (error) {
      toast(error.message, "warning-circle");
    }
  });
  $("#cap-orchestrator")?.addEventListener("click", () => setView("chat"));
  $("#cap-voice")?.addEventListener("click", () => {
    setView("core");
    voiceController?.handleMicClick(false, true);
  });
  $("#cap-wake")?.addEventListener("click", async () => {
    try {
      const res = await api("/api/voice/wake/toggle", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "toggle" }),
      });
      const active = Boolean(res.running);
      if ($("#cap-wake-badge")) {
        $("#cap-wake-badge").textContent = active ? "OUVINDO" : "PAUSADO";
        $("#cap-wake-badge").className = `cap-badge ${active ? "ok" : "warn"}`;
      }
      if ($("#home-wake-status")) {
        $("#home-wake-status").textContent = active ? "Ativa" : "Pausada";
      }
      toast(active ? 'Escuta global ativada — diga "OROS" a qualquer momento' : "Escuta global pausada", active ? "ear" : "microphone-slash");
    } catch (error) {
      toast(error.message, "warning-circle");
    }
  });
  $("#cap-agy")?.addEventListener("click", () => $("#hero-agy-btn")?.click());
  $("#home-quick-capture")?.addEventListener("click", () => { setView("desktop"); captureScreen(); });
  $("#home-quick-warroom")?.addEventListener("click", () => $("#warroom-project")?.click());

  // ---- Vault ----
  async function loadVaultNotes(query = "", force = false) {
    if (!query && !force && state.inFlight.vault) return state.inFlight.vault;
    const job = (async () => {
      try {
        const payload = await api(`/api/vault/notes${query ? `?query=${encodeURIComponent(query)}` : ""}`);
        state.notes = payload.notes || [];
        if (!query) state.loadedAt.vault = Date.now();
        renderVaultTree(Boolean(query));
        $("#note-count").textContent = state.notes.length;
      } catch (error) {
        toast(error.message, "warning-circle");
      } finally {
        if (!query) state.inFlight.vault = null;
      }
    })();
    if (!query) state.inFlight.vault = job;
    return job;
  }

  function renderVaultTree(expandAll = false) {
    const folders = new Map();
    state.notes.forEach((note) => {
      const parts = note.path.split("/");
      const folder = parts.length > 1 ? parts.slice(0, -1).join("/") : "Raiz";
      if (!folders.has(folder)) folders.set(folder, []);
      folders.get(folder).push(note);
    });
    $("#vault-tree").innerHTML = [...folders.entries()].map(([folder, notes], index) => {
      const isOpen = expandAll || index < 2;
      return `
      <div class="tree-group">
        <button class="tree-folder ${isOpen ? "open" : ""}" data-folder="${escapeHtml(folder)}">
          <i class="ph ph-caret-right"></i><i class="ph ph-folder"></i><span>${escapeHtml(folder)}</span><b class="tree-folder-count">${notes.length}</b>
        </button>
        <div class="tree-children ${isOpen ? "open" : ""}">
          ${notes.map((note) => `<button class="tree-note ${state.currentNote === note.path ? "active" : ""}" data-note="${escapeHtml(note.path)}"><i class="ph ph-file-text"></i><span>${escapeHtml(note.name || note.title)}</span></button>`).join("")}
        </div>
      </div>`;
    }).join("") || `<div class="recent-note"><i class="ph ph-files"></i><span>Nenhuma nota encontrada</span></div>`;
    $$(".tree-folder").forEach((button) => button.addEventListener("click", () => {
      button.classList.toggle("open");
      button.nextElementSibling.classList.toggle("open");
    }));
    $$(".tree-note").forEach((button) => button.addEventListener("click", () => openNote(button.dataset.note)));
  }

  async function openNote(path) {
    setView("vault");
    try {
      const payload = await api(`/api/vault/note?path=${encodeURIComponent(path)}`);
      state.currentNote = path;
      $("#note-path").textContent = path;
      $("#note-editor").value = payload.content;
      updatePreview();
      $$(".tree-note").forEach((item) => item.classList.toggle("active", item.dataset.note === path));
      toast("Nota aberta", "file-text");
    } catch (error) {
      toast(error.message, "warning-circle");
    }
  }

  function updatePreview() {
    $("#note-preview").innerHTML = renderMarkdown($("#note-editor").value);
  }

  $("#note-editor")?.addEventListener("input", () => {
    updatePreview();
    $("#save-note")?.classList.add("pending");
  });
  $("#vault-search")?.addEventListener("input", (event) => {
    clearTimeout(window.vaultSearchTimer);
    window.vaultSearchTimer = setTimeout(() => loadVaultNotes(event.target.value.trim()), 220);
  });
  $("#save-note")?.addEventListener("click", async () => {
    if (!state.currentNote) { toast("Selecione uma nota", "warning-circle"); return; }
    try {
      await api("/api/vault/note", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path: state.currentNote, content: $("#note-editor").value, mode: "write" }),
      });
      $("#save-note").classList.remove("pending");
      state.loadedAt.vault = 0;
      state.loadedAt.summary = 0;
      toast("Nota salva", "check-circle");
    } catch (error) {
      toast(error.message, "warning-circle");
    }
  });
  $("#preview-toggle")?.addEventListener("click", () => $(".editor-layout")?.classList.toggle("preview-off"));
  $("#delete-note")?.addEventListener("click", async () => {
    if (!state.currentNote) return;
    if (!confirm(`Mover "${state.currentNote}" para a lixeira?`)) return;
    try {
      const res = await api(`/api/vault/note?path=${encodeURIComponent(state.currentNote)}&approved=1`, {
        method: "DELETE",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ approved: true }),
      });
      if (res.requires_approval) {
        toast("Ação pendente de aprovação no Guardian", "shield-warning");
        return;
      }
      state.currentNote = null;
      $("#note-editor").value = "";
      $("#note-preview").innerHTML = "";
      $("#note-path").textContent = "Nenhuma nota selecionada";
      state.loadedAt.summary = 0;
      await loadVaultNotes("", true);
      toast("Nota movida para a lixeira", "trash");
    } catch (error) {
      toast(error.message, "warning-circle");
    }
  });

  async function newVaultNote() {
    setView("vault");
    const name = prompt("Nome da nota", "Nova nota");
    if (!name) return;
    const safeName = name.replace(/[\/\\]/g, "-").replace(/\.md$/i, "");
    const path = `00 Entrada/${safeName}.md`;
    try {
      await api("/api/vault/note", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path, content: `# ${safeName}\n\n`, mode: "write" }),
      });
      state.loadedAt.summary = 0;
      await loadVaultNotes("", true);
      await openNote(path);
      toast("Nota criada", "file-plus");
    } catch (error) {
      toast(error.message, "warning-circle");
    }
  }
  $("#new-vault-note")?.addEventListener("click", newVaultNote);
  $("#new-note")?.addEventListener("click", newVaultNote);

  // ---- Projects ----
  async function loadProjects(force = false) {
    if (!force && state.inFlight.projects) return state.inFlight.projects;
    const grid = $("#project-grid");
    grid?.classList.add("fx-loading");
    grid?.setAttribute("aria-busy", "true");
    const job = (async () => {
      try {
        const payload = await api("/api/projects");
        state.projects = payload.projects || [];
        state.loadedAt.projects = Date.now();
        $("#git-project-count").textContent = state.projects.filter((project) => project.git).length;
        $("#ready-project-count").textContent = state.projects.filter((project) => project.language).length;
        $("#project-count").textContent = state.projects.length;
        renderProjectGrid();
      } catch (error) {
        toast(error.message, "warning-circle");
      } finally {
        state.inFlight.projects = null;
        grid?.classList.remove("fx-loading");
        grid?.setAttribute("aria-busy", "false");
      }
    })();
    state.inFlight.projects = job;
    return job;
  }

  function renderProjectGrid() {
    const grid = $("#project-grid");
    const layout = $$("#project-layout button.active")[0]?.dataset.layout || "grid";
    if (!grid) return;

    const cardMarkup = (project, extraClass = "") => `
      <article class="project-card ${extraClass}" data-project="${escapeHtml(project.path)}" data-name="${escapeHtml(project.name)}">
        <div class="project-card-head">
          <span class="project-code"><i class="ph ph-code"></i></span>
          ${project.git ? `<span class="git-status"><i></i>Git</span>` : ""}
        </div>
        <h3>${escapeHtml(project.name)}</h3>
        <p>${escapeHtml(project.path)}</p>
        <div class="project-card-foot">
          <span>${escapeHtml(project.language || "Projeto")} · ${escapeHtml(project.branch || "local")}</span>
          <button class="project-open-btn" data-project="${escapeHtml(project.path)}" data-name="${escapeHtml(project.name)}" title="Abrir War Room"><i class="ph ph-arrow-square-out"></i></button>
        </div>
      </article>
    `;

    grid.className = `project-grid ${layout}`;
    if (layout === "kanban") {
      const columns = [
        { title: "Planejado", items: state.projects.filter((_, index) => index % 3 === 0) },
        { title: "Em desenvolvimento", items: state.projects.filter((_, index) => index % 3 === 1) },
        { title: "Ativo", items: state.projects.filter((_, index) => index % 3 === 2) },
      ];
      grid.innerHTML = columns.map((column) => `
        <section class="kanban-column">
          <header class="kanban-column-header"><span><i></i>${column.title}</span><b>${column.items.length}</b></header>
          ${column.items.map((project) => cardMarkup(project, "kanban-card")).join("")}
        </section>
      `).join("");
    } else if (layout === "gallery") {
      grid.innerHTML = state.projects.map((project) => cardMarkup(project, "gallery-card")).join("");
    } else {
      grid.innerHTML = state.projects.map((project) => cardMarkup(project)).join("");
    }

    $$(".project-card", grid).forEach((card, index) => {
      card.classList.add("fx-enter-scale");
      card.style.animationDelay = `${Math.min(index * 24, 240)}ms`;
      card.addEventListener("click", (event) => {
        if (event.target.closest(".project-open-btn")) return;
        openProjectInChat(card.dataset.project, card.dataset.name);
      });
    });

    $$(".project-open-btn", grid).forEach((btn) => {
      btn.addEventListener("click", async (event) => {
        event.stopPropagation();
        try {
          const result = await api("/api/war-room", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ project: btn.dataset.project }),
          });
          toast(result.ok ? `War Room aberto: ${btn.dataset.name}` : `War Room parcial: ${btn.dataset.name}`, "scan");
        } catch (error) {
          toast(error.message, "warning-circle");
        }
      });
    });
  }

  $$(".segmented button").forEach((button) => button.addEventListener("click", () => {
    $$(".segmented button").forEach((item) => item.classList.remove("active"));
    button.classList.add("active");
    renderProjectGrid();
  }));
  $("#open-terminal")?.addEventListener("click", () => {
    setView("chat");
    $("#chat-input").value = "Execute `git status` no projeto /home/borges/dev/oros";
    $("#chat-input").focus();
  });

  // ---- Desktop ----
  async function loadDesktop(force = false) {
    if (!force && state.inFlight.desktop) return state.inFlight.desktop;
    const job = (async () => {
      try {
        const [contextPayload, sentinelPayload] = await Promise.all([
          api("/api/context/active"),
          api("/api/sentinel/status"),
        ]);
        state.loadedAt.desktop = Date.now();
        state.windows = contextPayload.windows || [];
        $("#window-count").textContent = state.windows.length;
        $("#window-list").innerHTML = state.windows.map((win) => `
          <div class="window-item">
            <span class="window-icon"><i class="ph ${win.class?.toLowerCase().includes("chrome") || win.class?.toLowerCase().includes("zen") || win.class?.toLowerCase().includes("firefox") ? "ph-browser" : "ph-window"}"></i></span>
            <span><strong>${escapeHtml(win.title || "Sem título")}</strong><small>${escapeHtml(win.class || "Janela")} · Workspace ${escapeHtml(win.workspace || "?")}</small></span>
            <button class="window-focus-btn" data-address="${escapeHtml(win.address)}" title="Focar janela"><i class="ph ph-crosshair"></i></button>
          </div>
        `).join("") || `<div class="screen-empty"><i class="ph ph-monitor"></i><span>Nenhuma janela detectada</span></div>`;

        $$(".window-focus-btn[data-address]").forEach((btn) => {
          btn.addEventListener("click", async () => {
            try {
              await api("/api/capabilities/windows/focus", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ address: btn.dataset.address }),
              });
              toast("Janela focada no Hyprland", "crosshair");
            } catch (error) {
              toast(error.message, "warning-circle");
            }
          });
        });

        const activeTitle = contextPayload.active_window?.title || "Nenhuma janela ativa";
        $("#active-context-title").textContent = activeTitle;
        const traceCount = contextPayload.trace?.locations?.length || 0;
        $("#active-context").innerHTML = `
          <div><strong>Janela:</strong> ${escapeHtml(contextPayload.active_window?.class || "desconhecida")}</div>
          <div><strong>Projeto:</strong> ${escapeHtml(contextPayload.project?.name || "não identificado")}</div>
          <div><strong>Clipboard:</strong> ${contextPayload.clipboard?.available ? `${traceCount ? "trace detectado" : "conteúdo disponível"}` : "indisponível"}</div>
        `;
        const diskPercent = sentinelPayload.disk?.percent || "0%";
        $("#sentinel-title").textContent = sentinelPayload.warnings?.length ? `${sentinelPayload.warnings.length} alertas` : "Sistema saudável";
        $("#sentinel-status").innerHTML = `
          <div><strong>Disco:</strong> ${escapeHtml(diskPercent)}</div>
          <div><strong>Pacotes:</strong> ${sentinelPayload.packages?.updates?.length || 0} atualizações</div>
          ${sentinelPayload.warnings?.length ? `<div class="warning">${sentinelPayload.warnings.map(escapeHtml).join("<br>")}</div>` : "<div>Sem warnings críticos</div>"}
        `;
      } catch (error) {
        toast(error.message, "warning-circle");
      } finally {
        state.inFlight.desktop = null;
      }
    })();
    state.inFlight.desktop = job;
    return job;
  }

  async function captureScreen() {
    try {
      toast("Capturando tela", "camera");
      await api("/api/capabilities/screen/capture", { method: "POST" });
      $("#screen-frame").innerHTML = `<img src="/api/capabilities/screen/image?t=${Date.now()}" alt="Captura atual da tela">`;
      await loadDesktop(true);
    } catch (error) {
      toast(error.message, "warning-circle");
    }
  }

  $("#capture-button")?.addEventListener("click", () => { setView("desktop"); captureScreen(); });
  $("#desktop-capture")?.addEventListener("click", captureScreen);
  $("#desktop-refresh")?.addEventListener("click", () => loadDesktop(true));

  $("#warroom-project")?.addEventListener("click", async () => {
    if (!state.projects.length) await loadProjects();
    const target = state.projects[0];
    if (!target) {
      toast("Nenhum projeto disponível", "warning-circle");
      return;
    }
    try {
      const result = await api("/api/war-room", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ project: target.path }),
      });
      toast(result.ok ? "War Room organizado" : "War Room iniciou parcialmente", result.ok ? "scan" : "warning-circle");
    } catch (error) {
      toast(error.message, "warning-circle");
    }
  });

  $("#notifications-toggle")?.addEventListener("click", async () => {
    const nextPaused = !state.notificationsPaused;
    try {
      await api("/api/terminal/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          command: `dunstctl set-paused ${nextPaused ? "true" : "false"}`,
          working_dir: "/home/borges/dev",
          approved: true,
        }),
      });
      state.notificationsPaused = nextPaused;
      $("#notifications-toggle").innerHTML = nextPaused
        ? `<i class="ph ph-bell"></i> Reativar notificações`
        : `<i class="ph ph-bell-slash"></i> Silenciar notificações`;
      toast(nextPaused ? "Notificações silenciadas" : "Notificações reativadas", nextPaused ? "bell-slash" : "bell");
    } catch (error) {
      toast(error.message, "warning-circle");
    }
  });

  $("#attach-screen")?.addEventListener("click", async () => {
    setView("chat");
    await captureScreen();
    $("#chat-input").value = "Analise o contexto atual do meu desktop e janela ativa.";
    $("#chat-input").focus();
  });

  $("#int-obsidian")?.addEventListener("click", () => setView("vault"));
  $("#int-google")?.addEventListener("click", async () => {
    try {
      const res = await api("/api/google/status");
      const count = (res.configured_connectors || []).length;
      if ($("#int-google-badge")) $("#int-google-badge").textContent = count ? `${count} ativos` : "Configurar";
      toast(count ? `Google: ${res.configured_connectors.join(", ")}` : res.setup, "google-logo");
    } catch (error) {
      toast(error.message, "warning-circle");
    }
  });
  $("#int-agy")?.addEventListener("click", async () => {
    try {
      const res = await api("/api/code/agy");
      toast(res.available ? `Antigravity CLI pronto (${res.version || "agy"})` : "agy não encontrado no PATH", "terminal-window");
    } catch (error) {
      toast(error.message, "warning-circle");
    }
  });

  // Background canvas is now powered by studio-backgrounds.js (OrosBackgroundEngine)

  function encodePcmToWavBlob(chunks, inputSampleRate = 48000) {
    let totalLen = 0;
    for (const c of chunks) totalLen += c.length;
    if (!totalLen) return null;

    const merged = new Float32Array(totalLen);
    let offset = 0;
    for (const c of chunks) {
      merged.set(c, offset);
      offset += c.length;
    }

    const targetRate = 16000;
    const outRate = inputSampleRate > targetRate ? targetRate : inputSampleRate;
    let resampled = merged;
    if (inputSampleRate > targetRate) {
      const ratio = inputSampleRate / targetRate;
      const outLen = Math.max(1, Math.floor(totalLen / ratio));
      resampled = new Float32Array(outLen);
      for (let i = 0; i < outLen; i++) {
        const srcIdx = i * ratio;
        const lo = Math.floor(srcIdx);
        const hi = Math.min(totalLen - 1, lo + 1);
        const frac = srcIdx - lo;
        resampled[i] = merged[lo] * (1 - frac) + merged[hi] * frac;
      }
    }

    const pcmBytesLen = resampled.length * 2;
    const buffer = new ArrayBuffer(44 + pcmBytesLen);
    const view = new DataView(buffer);
    const writeStr = (off, str) => {
      for (let i = 0; i < str.length; i++) view.setUint8(off + i, str.charCodeAt(i));
    };

    writeStr(0, "RIFF");
    view.setUint32(4, 36 + pcmBytesLen, true);
    writeStr(8, "WAVE");
    writeStr(12, "fmt ");
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true);
    view.setUint16(22, 1, true);
    view.setUint32(24, outRate, true);
    view.setUint32(28, outRate * 2, true);
    view.setUint16(32, 2, true);
    view.setUint16(34, 16, true);
    writeStr(36, "data");
    view.setUint32(40, pcmBytesLen, true);

    let pos = 44;
    for (let i = 0; i < resampled.length; i++) {
      const s = Math.max(-1, Math.min(1, resampled[i]));
      view.setInt16(pos, s < 0 ? s * 0x8000 : s * 0x7fff, true);
      pos += 2;
    }
    return new Blob([buffer], { type: "audio/wav" });
  }

  // ---- Cross-Browser Local Voice Pipeline (PCM Pre-Roll VAD + Faster-Whisper + Neural TTS) ----
  function initVoiceInterface() {
    const voiceButton = $("#voice-button");
    const voiceConsole = $("#voice-console");
    const voiceState = $("#voice-state");
    const voiceTranscript = $("#voice-transcript");
    const voiceStop = $("#voice-stop");
    const bars = $("#voice-bars");
    bars.innerHTML = Array.from({ length: 24 }, (_, index) =>
      `<i style="animation-delay:${(index % 7) * -0.09}s"></i>`
    ).join("");

    let voiceSessionActive = false;
    let isRecording = false;
    let isTranscribing = false;
    let cancelledOnLeave = false;
    let hadSpeechInTurn = false;
    let manualSendRequested = false;
    let emptyTurnsStreak = 0;
    let mediaStream = null;
    let mediaRecorder = null;
    let audioContext = null;
    let analyser = null;
    let sourceNode = null;
    let scriptProcessor = null;
    let silentGain = null;
    let vadFrame = null;
    let vadWatchdog = null;
    let recordedChunks = [];
    let activeFinishRecording = null;

    function pickMimeType() {
      if (typeof MediaRecorder === "undefined") return "";
      const candidates = [
        "audio/webm;codecs=opus",
        "audio/ogg;codecs=opus",
        "audio/webm",
        "audio/mp4",
      ];
      return candidates.find((type) => MediaRecorder.isTypeSupported(type)) || "";
    }

    function cleanupAudioStream() {
      if (vadFrame) cancelAnimationFrame(vadFrame);
      vadFrame = null;
      if (vadWatchdog) clearInterval(vadWatchdog);
      vadWatchdog = null;
      activeFinishRecording = null;
      if (scriptProcessor) {
        try { scriptProcessor.onaudioprocess = null; scriptProcessor.disconnect(); } catch {}
        scriptProcessor = null;
      }
      if (silentGain) {
        try { silentGain.disconnect(); } catch {}
        silentGain = null;
      }
      if (sourceNode) {
        try { sourceNode.disconnect(); } catch {}
        sourceNode = null;
      }
      if (mediaRecorder && mediaRecorder.state !== "inactive") {
        try { mediaRecorder.stop(); } catch {}
      }
      mediaRecorder = null;
      if (mediaStream) {
        mediaStream.getTracks().forEach((track) => track.stop());
      }
      mediaStream = null;
      if (audioContext && audioContext.state !== "closed") {
        audioContext.close().catch(() => {});
      }
      audioContext = null;
      analyser = null;
      isRecording = false;
    }

    function clearListeningIndicators() {
      voiceConsole.classList.remove("active", "listening");
      voiceButton?.classList.remove("listening");
      $("#global-voice-button")?.classList.remove("listening");
      $("#chamber-mic-btn")?.classList.remove("listening");
      $("#home-command-mic")?.classList.remove("listening");
      $("#immersive-mic-btn")?.classList.remove("active");
    }

    function cancelIdleListening() {
      cancelledOnLeave = true;
      voiceSessionActive = false;
      hadSpeechInTurn = false;
      manualSendRequested = false;
      recordedChunks = [];
      cleanupAudioStream();
      clearListeningIndicators();
      localStorage.setItem("oros-hands-free", "false");
      voiceState.textContent = "Voz local disponível";
      voiceTranscript.textContent = "Toque no microfone para falar";
      setChatLiveCaption("", "idle");
      setOrosCoreState("idle");
      notifyUiVoiceState(false);
    }

    function pauseOnLeave() {
      const hadMicSession = isRecording || voiceSessionActive;
      if (hadMicSession) {
        cancelledOnLeave = true;
        voiceSessionActive = false;
        hadSpeechInTurn = false;
        manualSendRequested = false;
        recordedChunks = [];
        cleanupAudioStream();
        clearListeningIndicators();
        localStorage.setItem("oros-hands-free", "false");
        if (state.coreState !== "speaking") {
          setOrosCoreState("idle");
          setChatLiveCaption("", "idle");
        }
      }
      if (state.coreState !== "speaking") {
        notifyUiVoiceState(false, { beacon: true });
      }
    }

    function stopVoiceSession(exitImmersive = true) {
      cancelledOnLeave = true;
      voiceSessionActive = false;
      hadSpeechInTurn = false;
      manualSendRequested = false;
      recordedChunks = [];
      stopSpeaking(false, true);
      cleanupAudioStream();
      localStorage.setItem("oros-hands-free", "false");
      clearListeningIndicators();
      voiceState.textContent = "Voz local disponível";
      voiceTranscript.textContent = "Toque no microfone para falar";
      setChatLiveCaption("", "idle");
      if (exitImmersive) {
        document.body.classList.remove("chat-immersive");
        $("#immersive-chat-toggle")?.setAttribute("aria-pressed", "false");
      }
      setOrosCoreState("idle");
      notifyUiVoiceState(false);
    }

    function stopAllAudio(useBeacon = false) {
      cancelledOnLeave = true;
      voiceSessionActive = false;
      hadSpeechInTurn = false;
      manualSendRequested = false;
      recordedChunks = [];
      stopSpeaking(false);
      cleanupAudioStream();
      localStorage.setItem("oros-hands-free", "false");
      clearListeningIndicators();
      setChatLiveCaption("", "idle");
      setOrosCoreState("idle");
      notifyUiVoiceState(false, { beacon: Boolean(useBeacon) });
    }

    async function processRecordedAudio(blob, mimeType) {
      if (isTranscribing || cancelledOnLeave || document.hidden) return;
      const minSize = mimeType.includes("wav") ? 1600 : 400;
      if (!blob || blob.size < minSize) {
        if (voiceSessionActive && preferences.voiceContinuous && !document.hidden && !cancelledOnLeave) {
          setTimeout(() => {
            if (voiceSessionActive && preferences.voiceContinuous && !document.hidden && !cancelledOnLeave) {
              startListeningTurn({ isFollowUp: true });
            }
          }, 300);
        } else {
          stopVoiceSession(false);
        }
        return;
      }

      isTranscribing = true;
      voiceState.textContent = "Transcrevendo áudio local...";
      voiceTranscript.textContent = "Faster-Whisper processando sua fala";
      setChatLiveCaption("Transcrevendo...", "processing");
      setOrosCoreState("processing");
      notifyUiVoiceState(true, { ttl: 20 });

      const form = new FormData();
      const ext = mimeType.includes("wav") ? "wav" : mimeType.includes("ogg") ? "ogg" : mimeType.includes("mp4") ? "mp4" : "webm";
      form.append("audio", blob, `oros-voice.${ext}`);
      form.append("language", "pt");

      try {
        const response = await fetch("/api/voice/transcribe", { method: "POST", body: form });
        const result = await response.json();
        if (!response.ok || !result.ok) {
          throw new Error(result.error || "Falha na transcrição local");
        }
        if (cancelledOnLeave || document.hidden) return;
        const text = (result.text || "").trim();
        if (!text) {
          emptyTurnsStreak += 1;
          if (emptyTurnsStreak < 4 && voiceSessionActive && preferences.voiceContinuous && !document.hidden && !cancelledOnLeave) {
            voiceState.textContent = "Mãos livres ativo";
            voiceTranscript.textContent = "Não entendi — pode falar novamente";
            setChatLiveCaption("Não entendi — pode falar novamente.", "listening");
            setOrosCoreState("listening");
            setTimeout(() => {
              if (voiceSessionActive && preferences.voiceContinuous && !document.hidden && !cancelledOnLeave) {
                startListeningTurn({ isFollowUp: true });
              }
            }, 350);
            return;
          }
          voiceState.textContent = "Não ouvi fala clara";
          voiceTranscript.textContent = "Toque no microfone para falar";
          stopVoiceSession(false);
          setChatLiveCaption("Não ouvi fala clara — toque no microfone para falar.", "idle");
          return;
        }

        emptyTurnsStreak = 0;
        if (result.requires_confirmation && !window.confirm(result.confirmation_prompt || `Você disse: "${text}"?`)) {
          voiceState.textContent = "Comando não confirmado";
          voiceTranscript.textContent = text;
          stopVoiceSession(false);
          return;
        }
        voiceState.textContent = "OROS processando...";
        voiceTranscript.textContent = text;
        await sendMessage(text, { speak: true, target: state.view });

        if (voiceSessionActive && preferences.voiceContinuous && !document.hidden && !cancelledOnLeave && !lastSpeechStoppedByUser) {
          setTimeout(() => {
            if (voiceSessionActive && preferences.voiceContinuous && !document.hidden && !cancelledOnLeave && !lastSpeechStoppedByUser) {
              startListeningTurn({ isFollowUp: true });
            }
          }, 450);
        } else if (voiceSessionActive) {
          stopVoiceSession(false);
        }
      } catch (error) {
        voiceState.textContent = "Erro na transcrição";
        voiceTranscript.textContent = error.message;
        setChatLiveCaption(`Erro de voz: ${error.message}`, "idle");
        toast(error.message, "warning-circle");
        stopVoiceSession(false);
      } finally {
        isTranscribing = false;
        if (!voiceSessionActive && state.coreState !== "speaking") {
          notifyUiVoiceState(false);
        }
      }
    }

    async function startListeningTurn({ isFollowUp = false } = {}) {
      if (document.hidden) return;
      cancelledOnLeave = false;
      hadSpeechInTurn = false;
      manualSendRequested = false;
      warmupVoiceOnce();
      if (!navigator.mediaDevices?.getUserMedia || (typeof AudioContext === "undefined" && typeof MediaRecorder === "undefined")) {
        voiceConsole.classList.add("active");
        voiceState.textContent = "Microfone indisponível";
        voiceTranscript.textContent = "Acesse por localhost/127.0.0.1 e permita o microfone";
        setChatLiveCaption("Microfone indisponível neste navegador.", "idle");
        toast("API de microfone indisponível neste navegador", "microphone-slash");
        return;
      }

      stopSpeaking(false, true);
      lastSpeechStoppedByUser = false;
      cleanupAudioStream();
      notifyUiVoiceState(true, { ttl: 20 });

      try {
        mediaStream = await navigator.mediaDevices.getUserMedia({
          audio: {
            echoCancellation: true,
            noiseSuppression: true,
            autoGainControl: true,
          },
        });
      } catch (error) {
        voiceConsole.classList.add("active");
        voiceState.textContent = "Permissão negada";
        voiceTranscript.textContent = "Permita o acesso ao microfone no navegador";
        setChatLiveCaption("Permita o acesso ao microfone no navegador.", "idle");
        toast("Permita o microfone para conversar com o OROS", "microphone-slash");
        stopVoiceSession(false);
        return;
      }

      if (document.hidden || cancelledOnLeave) {
        cleanupAudioStream();
        notifyUiVoiceState(false, { beacon: true });
        return;
      }

      const continuousMode = Boolean(preferences.voiceContinuous);
      const SILENCE_MS = 650;
      const MIN_SPEECH_MS = 220;
      const IDLE_NO_SPEECH_MS = isFollowUp ? 7500 : 10000;
      const MAX_SPEECH_MS = 15000;

      isRecording = true;
      voiceConsole.classList.add("active", "listening");
      voiceButton?.classList.add("listening");
      voiceState.textContent = "Calibrando microfone...";
      voiceTranscript.textContent = continuousMode ? "Mãos livres calibrando..." : "Pode começar a falar (toque no mic para enviar já)";
      setChatLiveCaption("Calibrando microfone...", "listening");
      setOrosCoreState("listening");

      const barNodes = $$("#voice-bars i");

      try {
        audioContext = new AudioContext();
        if (audioContext.state === "suspended") {
          await audioContext.resume().catch(() => {});
        }
        const sampleRate = audioContext.sampleRate || 48000;
        analyser = audioContext.createAnalyser();
        analyser.fftSize = 256;
        sourceNode = audioContext.createMediaStreamSource(mediaStream);
        sourceNode.connect(analyser);

        if (typeof audioContext.createScriptProcessor === "function") {
          // Primary path: lightweight PCM ring pre-roll in standby (zero continuous recording growth / zero false timeouts)
          const bufSize = 2048;
          const maxPreRollChunks = Math.max(4, Math.ceil((0.65 * sampleRate) / bufSize));
          let preRollChunks = [];
          let capturedChunks = [];
          const startedAt = performance.now();
          let noiseFloor = 0.015;
          let calibrationValues = [];
          let calibrated = false;
          let speechDetected = false;
          let speechStreakStartAt = 0;
          let speechStartedAt = 0;
          let peakRms = 0;
          let lastLoudAt = 0;
          let lastVoiceAt = startedAt;
          let finished = false;

          scriptProcessor = audioContext.createScriptProcessor(bufSize, 1, 1);
          silentGain = audioContext.createGain();
          silentGain.gain.value = 0;
          sourceNode.connect(scriptProcessor);
          scriptProcessor.connect(silentGain);
          silentGain.connect(audioContext.destination);

          const finishPcmCaptureNow = () => {
            if (finished) return;
            finished = true;
            isRecording = false;
            const shouldSend = voiceSessionActive
              && !cancelledOnLeave
              && !document.hidden
              && (hadSpeechInTurn || manualSendRequested);
            const chunks = (hadSpeechInTurn || capturedChunks.length)
              ? capturedChunks.slice()
              : preRollChunks.slice();
            preRollChunks = [];
            capturedChunks = [];
            cleanupAudioStream();
            if (shouldSend && chunks.length) {
              const wavBlob = encodePcmToWavBlob(chunks, sampleRate);
              if (wavBlob) {
                processRecordedAudio(wavBlob, "audio/wav");
                return;
              }
            }
            voiceSessionActive = false;
            hadSpeechInTurn = false;
            manualSendRequested = false;
            clearListeningIndicators();
            localStorage.setItem("oros-hands-free", "false");
            if (state.coreState !== "speaking") {
              setOrosCoreState("idle");
              setChatLiveCaption("", "idle");
            }
            notifyUiVoiceState(false, { beacon: document.hidden });
          };
          activeFinishRecording = finishPcmCaptureNow;

          scriptProcessor.onaudioprocess = (ev) => {
            if (!isRecording || finished) return;
            if (document.hidden) {
              pauseOnLeave();
              return;
            }
            const input = ev.inputBuffer.getChannelData(0);
            const copy = new Float32Array(input.length);
            copy.set(input);

            let sumSquares = 0;
            for (let i = 0; i < copy.length; i++) {
              const v = copy[i];
              sumSquares += v * v;
            }
            const rms = Math.sqrt(sumSquares / copy.length);
            const nowMs = performance.now();

            if (!calibrated) {
              preRollChunks.push(copy);
              if (preRollChunks.length > maxPreRollChunks) preRollChunks.shift();
              calibrationValues.push(rms);
              if (nowMs - startedAt >= 180 || calibrationValues.length >= 4) {
                calibrationValues.sort((a, b) => a - b);
                noiseFloor = calibrationValues[Math.floor(calibrationValues.length / 2)] || 0.015;
                calibrated = true;
                voiceState.textContent = continuousMode ? "Mãos livres ativo" : "Ouvindo você...";
                voiceTranscript.textContent = continuousMode
                  ? "Pode falar quando quiser — escuta contínua"
                  : "Fale agora — envio automático ao pausar";
                setChatLiveCaption(
                  continuousMode ? "Mãos livres ativo — pode falar..." : "Ouvindo você...",
                  "listening",
                );
              }
              return;
            }

            const speechThreshold = Math.max(0.020, noiseFloor * 1.95);
            const peakThreshold = Math.max(0.025, noiseFloor * 2.2);
            const silenceThreshold = Math.max(0.013, noiseFloor * 1.35);

            if (!speechDetected) {
              preRollChunks.push(copy);
              if (preRollChunks.length > maxPreRollChunks) preRollChunks.shift();

              if (rms > speechThreshold) {
                if (!speechStreakStartAt) {
                  speechStreakStartAt = nowMs;
                  peakRms = rms;
                } else {
                  peakRms = Math.max(peakRms, rms);
                }
                lastLoudAt = nowMs;
                lastVoiceAt = nowMs;
                if ((nowMs - speechStreakStartAt) >= MIN_SPEECH_MS && peakRms >= peakThreshold) {
                  speechDetected = true;
                  hadSpeechInTurn = true;
                  speechStartedAt = nowMs;
                  capturedChunks = preRollChunks.slice();
                  preRollChunks = [];
                  voiceState.textContent = "Captando sua voz...";
                  voiceTranscript.textContent = "Continue falando — enviarei ao pausar";
                  setChatLiveCaption("Captando sua voz...", "listening");
                }
              } else {
                if (speechStreakStartAt && (nowMs - lastLoudAt) > 130) {
                  speechStreakStartAt = 0;
                  peakRms = 0;
                }
                noiseFloor = noiseFloor * 0.94 + rms * 0.06;
              }
              if (!speechDetected && !continuousMode && (nowMs - startedAt) > IDLE_NO_SPEECH_MS) {
                cancelIdleListening();
              }
            } else {
              capturedChunks.push(copy);
              if (rms > silenceThreshold) {
                lastVoiceAt = nowMs;
              } else if ((nowMs - lastVoiceAt) > SILENCE_MS) {
                finishPcmCaptureNow();
                return;
              }
              if ((nowMs - speechStartedAt) > MAX_SPEECH_MS) {
                finishPcmCaptureNow();
              }
            }
          };

          const freqData = new Uint8Array(analyser.frequencyBinCount);
          const timeData = new Uint8Array(analyser.fftSize);
          vadWatchdog = setInterval(() => {
            if (!isRecording || finished) return;
            if (document.hidden) {
              pauseOnLeave();
              return;
            }
            const nowMs = performance.now();
            if (!speechDetected && !continuousMode && (nowMs - startedAt) > IDLE_NO_SPEECH_MS) {
              cancelIdleListening();
              return;
            }
            if (speechDetected && (nowMs - speechStartedAt) > MAX_SPEECH_MS) {
              finishPcmCaptureNow();
            }
          }, 250);

          const renderVisuals = () => {
            if (!isRecording || !analyser || finished) return;
            analyser.getByteTimeDomainData(timeData);
            analyser.getByteFrequencyData(freqData);
            let sumSq = 0;
            for (let i = 0; i < timeData.length; i++) {
              const v = (timeData[i] - 128) / 128;
              sumSq += v * v;
            }
            const rms = Math.sqrt(sumSq / timeData.length);
            const normMic = Math.min(1, Math.max(0, (rms - noiseFloor) * 5.2));
            emitCoreAudioLevel(normMic, normMic * 0.7, normMic, normMic * 0.5, true);
            barNodes.forEach((bar, index) => {
              const level = freqData[index % freqData.length] / 255;
              bar.style.height = `${4 + level * 28}px`;
              bar.style.opacity = String(0.35 + level * 0.65);
            });
            vadFrame = requestAnimationFrame(renderVisuals);
          };
          vadFrame = requestAnimationFrame(renderVisuals);
          return;
        }
      } catch (audioErr) {
        console.warn("Web Audio PCM pipeline unavailable; using MediaRecorder fallback:", audioErr);
        if (scriptProcessor || audioContext) {
          try { scriptProcessor?.disconnect(); } catch {}
          scriptProcessor = null;
        }
      }

      // Secondary fallback: MediaRecorder with VAD
      if (typeof MediaRecorder === "undefined") {
        stopVoiceSession(false);
        toast("Gravador de áudio indisponível neste navegador", "microphone-slash");
        return;
      }

      const mimeType = pickMimeType();
      recordedChunks = [];
      mediaRecorder = mimeType ? new MediaRecorder(mediaStream, { mimeType }) : new MediaRecorder(mediaStream);

      mediaRecorder.ondataavailable = (event) => {
        if (event.data && event.data.size > 0) recordedChunks.push(event.data);
      };

      mediaRecorder.onstop = () => {
        emitCoreAudioLevel(0, 0, 0, 0, false);
        const finalType = mediaRecorder?.mimeType || mimeType || "audio/webm";
        const chunks = recordedChunks.slice();
        recordedChunks = [];
        const canProcess = voiceSessionActive
          && !cancelledOnLeave
          && !document.hidden
          && chunks.length > 0
          && (hadSpeechInTurn || manualSendRequested);
        cleanupAudioStream();
        if (canProcess) {
          const blob = new Blob(chunks, { type: finalType });
          processRecordedAudio(blob, finalType);
        } else {
          voiceSessionActive = false;
          hadSpeechInTurn = false;
          manualSendRequested = false;
          clearListeningIndicators();
          localStorage.setItem("oros-hands-free", "false");
          if (state.coreState !== "speaking") {
            setOrosCoreState("idle");
            setChatLiveCaption("", "idle");
          }
          notifyUiVoiceState(false, { beacon: document.hidden });
        }
      };

      const finishRecordingNow = () => {
        if (mediaRecorder && mediaRecorder.state === "recording") {
          isRecording = false;
          mediaRecorder.stop();
        }
      };
      activeFinishRecording = finishRecordingNow;
      mediaRecorder.start(100);

      if (!analyser) {
        setChatLiveCaption("Gravando áudio — clique no microfone para enviar.", "listening");
        manualSendRequested = true;
        setTimeout(() => {
          if (isRecording) finishRecordingNow();
        }, 10000);
        return;
      }

      const timeData = new Uint8Array(analyser.fftSize);
      const freqData = new Uint8Array(analyser.frequencyBinCount);
      const startedAt = performance.now();
      let noiseFloor = 0.02;
      let calibrationValues = [];
      let calibrated = false;
      let speechDetected = false;
      let speechStreakStartAt = 0;
      let speechStartedAt = 0;
      let lastLoudAt = 0;
      let lastVoiceAt = startedAt;

      vadWatchdog = setInterval(() => {
        if (!isRecording) return;
        if (document.hidden) {
          pauseOnLeave();
          return;
        }
        const elapsed = performance.now() - startedAt;
        if (!speechDetected && !preferences.voiceContinuous && elapsed > IDLE_NO_SPEECH_MS) {
          cancelIdleListening();
          return;
        }
        if (speechDetected && (performance.now() - speechStartedAt) > MAX_SPEECH_MS) {
          finishRecordingNow();
        }
      }, 250);

      const monitor = () => {
        if (!isRecording || !analyser) return;
        if (document.hidden) {
          pauseOnLeave();
          return;
        }
        analyser.getByteTimeDomainData(timeData);
        analyser.getByteFrequencyData(freqData);
        let sumSquares = 0;
        for (let i = 0; i < timeData.length; i++) {
          const v = (timeData[i] - 128) / 128;
          sumSquares += v * v;
        }
        const rms = Math.sqrt(sumSquares / timeData.length);
        const normMic = Math.min(1, Math.max(0, (rms - noiseFloor) * 5.2));
        emitCoreAudioLevel(normMic, normMic * 0.7, normMic, normMic * 0.5, true);
        barNodes.forEach((bar, index) => {
          const level = freqData[index % freqData.length] / 255;
          bar.style.height = `${4 + level * 28}px`;
          bar.style.opacity = String(0.35 + level * 0.65);
        });
        const nowMs = performance.now();
        if (!calibrated) {
          calibrationValues.push(rms);
          if (nowMs - startedAt >= 180 || calibrationValues.length >= 8) {
            calibrationValues.sort((a, b) => a - b);
            noiseFloor = calibrationValues[Math.floor(calibrationValues.length / 2)] || 0.02;
            calibrated = true;
            voiceState.textContent = preferences.voiceContinuous ? "Mãos livres ativo" : "Ouvindo você...";
            voiceTranscript.textContent = preferences.voiceContinuous
              ? "Pode falar quando quiser — escuta contínua"
              : "Fale agora — envio automático ao pausar";
            setChatLiveCaption(preferences.voiceContinuous ? "Mãos livres ativo — pode falar..." : "Ouvindo você...", "listening");
          }
          vadFrame = requestAnimationFrame(monitor);
          return;
        }
        const speechThreshold = Math.max(0.022, noiseFloor * 1.95);
        const silenceThreshold = Math.max(0.014, noiseFloor * 1.35);
        if (!speechDetected) {
          if (rms > speechThreshold) {
            if (!speechStreakStartAt) speechStreakStartAt = nowMs;
            lastLoudAt = nowMs;
            lastVoiceAt = nowMs;
            if (nowMs - speechStreakStartAt >= MIN_SPEECH_MS) {
              speechDetected = true;
              hadSpeechInTurn = true;
              speechStartedAt = nowMs;
              voiceState.textContent = "Captando sua voz...";
              voiceTranscript.textContent = "Continue falando — enviarei ao pausar";
              setChatLiveCaption("Captando sua voz...", "listening");
            }
          } else {
            if (speechStreakStartAt && (nowMs - lastLoudAt) > 130) {
              speechStreakStartAt = 0;
            }
            noiseFloor = noiseFloor * 0.94 + rms * 0.06;
          }
          if (!speechDetected && !preferences.voiceContinuous && (nowMs - startedAt) > IDLE_NO_SPEECH_MS) {
            cancelIdleListening();
            return;
          }
        } else {
          if (rms > silenceThreshold) {
            lastVoiceAt = nowMs;
          } else if (nowMs - lastVoiceAt > SILENCE_MS) {
            finishRecordingNow();
            return;
          }
          if (nowMs - speechStartedAt > MAX_SPEECH_MS) {
            finishRecordingNow();
            return;
          }
        }
        vadFrame = requestAnimationFrame(monitor);
      };
      vadFrame = requestAnimationFrame(monitor);
    }

    function handleMicButtonClick(enterImmersive = false, keepCurrentView = false) {
      warmupVoiceOnce();
      unlockAudio();
      if (!keepCurrentView) {
        setView("chat");
        if (enterImmersive) {
          document.body.classList.add("chat-immersive");
          $("#immersive-chat-toggle")?.setAttribute("aria-pressed", "true");
        }
      }

      // Barge-in: if OROS is speaking, interrupt immediately and start listening
      if (state.coreState === "speaking") {
        stopSpeaking(false, true);
        lastSpeechStoppedByUser = false;
        voiceSessionActive = true;
        startListeningTurn();
        return;
      }

      // If currently listening: finish & send if speaking, otherwise toggle hands-free standby off
      if (isRecording) {
        if (hadSpeechInTurn) {
          manualSendRequested = true;
          activeFinishRecording?.();
        } else {
          stopVoiceSession(false);
        }
        return;
      }

      // Otherwise start a new voice session
      voiceSessionActive = true;
      localStorage.setItem("oros-hands-free", "true");
      startListeningTurn();
    }

    voiceButton?.addEventListener("click", () => handleMicButtonClick(false, false));
    $("#global-voice-button")?.addEventListener("click", () => {
      if (state.view === "core" || state.view === "chat") {
        handleMicButtonClick(false, true);
      } else {
        setView("core");
        handleMicButtonClick(false, true);
      }
    });
    $("#immersive-mic-btn")?.addEventListener("click", () => handleMicButtonClick(true, false));
    $("#chamber-mic-btn")?.addEventListener("click", () => handleMicButtonClick(false, true));
    $("#chamber-stop-audio")?.addEventListener("click", stopAllAudio);
    $("#home-command-mic")?.addEventListener("click", () => {
      setView("core");
      handleMicButtonClick(false, true);
    });
    $("#immersive-stop-btn")?.addEventListener("click", () => {
      stopAllAudio();
    });
    window.addEventListener("message", (event) => {
      if (event.data?.type === "OROS_CORE_CLICK") {
        if (state.view === "home") {
          window.orosSound?.playPing?.();
        } else if (state.view === "chat") {
          handleMicButtonClick(document.body.classList.contains("chat-immersive"), false);
        } else if (state.view === "core") {
          handleMicButtonClick(false, true);
        }
      }
      if (event.data?.type === "OROS_TELEMETRY") {
        if ($("#chamber-tele-synapses")) {
          $("#chamber-tele-synapses").textContent = `${String(event.data.synapses ?? 14).padStart(2, "0")} / 48`;
        }
        if ($("#chamber-tele-alignment")) {
          $("#chamber-tele-alignment").textContent = `${Number(event.data.alignment ?? 34.2).toFixed(1)}%`;
        }
        if ($("#chamber-tele-freq")) {
          $("#chamber-tele-freq").textContent = `${Number(event.data.frequency ?? 14.8).toFixed(1)} Hz`;
        }
      }
    });
    $("#voice-send-now")?.addEventListener("click", () => {
      if (isRecording) {
        manualSendRequested = true;
        activeFinishRecording?.();
      }
    });
    voiceStop?.addEventListener("click", () => stopVoiceSession(true));
    $("#immersive-exit-btn")?.addEventListener("click", () => stopVoiceSession(true));

    return {
      handleMicClick: handleMicButtonClick,
      stopSession: stopVoiceSession,
      stopAllAudio,
      pauseOnLeave,
      isRecording: () => isRecording,
      isActive: () => voiceSessionActive,
    };
  }

  voiceController = initVoiceInterface();

  // Command Palette (Ctrl+K) & Global Keyboard Shortcuts
  const cmdBackdrop = $("#cmd-palette");
  const cmdInput = $("#cmd-palette-input");
  const cmdList = $("#cmd-palette-list");
  let cmdItems = [];
  let cmdIdx = 0;

  function buildCommandItems(query = "") {
    const q = query.trim().toLowerCase();
    const base = [
      { icon: "squares-four", label: "Ir para Painel de Controle", tag: "VIEW", run: () => setView("home") },
      { icon: "atom", label: "Abrir Câmara OROS (Núcleo 3D)", tag: "VIEW", run: () => setView("core") },
      { icon: "chat-circle-dots", label: "Abrir Conversas", tag: "VIEW", run: () => setView("chat") },
      { icon: "notebook", label: "Abrir Obsidian Vault", tag: "VIEW", run: () => setView("vault") },
      { icon: "code-block", label: "Abrir Projetos", tag: "VIEW", run: () => setView("projects") },
      { icon: "monitor", label: "Abrir Desktop & Sentinel", tag: "VIEW", run: () => setView("desktop") },
      { icon: "palette", label: "Abrir Estúdio de Personalização", tag: "STUDIO", run: () => setView("settings") },
      { icon: "sidebar-simple", label: "Alternar Barra Lateral", tag: "UI", run: toggleSidebar },
      { icon: "microphone", label: "Falar com OROS agora", tag: "VOZ", run: () => { setView("core"); voiceController?.handleMicClick(false, true); } },
      { icon: "broadcast", label: "Disparar Ping Sináptico no Núcleo", tag: "CORE", run: () => fireAllCorePings() },
      { icon: "eye", label: "Admirar Fundo Animado", tag: "VISUAL", run: () => document.body.classList.add("admire-bg") },
      ...(window.OROS_THEMES || []).map((t) => ({
        icon: "palette",
        label: `Tema: ${t.name}`,
        tag: t.badge,
        run: () => selectThemePack(t.id, true),
      })),
      ...(window.OROS_BACKGROUNDS || []).map((b) => ({
        icon: "planet",
        label: `Fundo: ${b.name}`,
        tag: b.category,
        run: () => {
          preferences.bgMode = b.id;
          savePreferences();
          applyPreferences();
          toast(`Fundo: ${b.name}`, "planet");
        },
      })),
    ];
    return q ? base.filter((item) => item.label.toLowerCase().includes(q) || item.tag.toLowerCase().includes(q)) : base.slice(0, 14);
  }

  function renderCommandPalette(query = "") {
    cmdItems = buildCommandItems(query);
    cmdIdx = 0;
    if (!cmdList) return;
    cmdList.innerHTML = cmdItems.map((it, idx) => `
      <button type="button" class="cmd-item ${idx === 0 ? "selected" : ""}" data-cmd-idx="${idx}">
        <i class="ph ph-${it.icon}"></i>
        <span>${escapeHtml(it.label)}</span>
        <small>${escapeHtml(it.tag)}</small>
      </button>`).join("") || `<div class="cmd-item"><i class="ph ph-magnifying-glass"></i><span>Nenhum comando encontrado</span></div>`;
    $$(".cmd-item[data-cmd-idx]", cmdList).forEach((btn) => {
      btn.addEventListener("click", () => {
        const item = cmdItems[Number(btn.dataset.cmdIdx)];
        closeCommandPalette();
        item?.run?.();
      });
    });
  }

  function openCommandPalette() {
    if (!cmdBackdrop) return;
    window.orosSound?.playClick?.();
    cmdBackdrop.hidden = false;
    if (cmdInput) {
      cmdInput.value = "";
      cmdInput.focus();
    }
    renderCommandPalette("");
  }
  function closeCommandPalette() {
    if (cmdBackdrop) cmdBackdrop.hidden = true;
  }

  $("#cmd-palette-trigger")?.addEventListener("click", openCommandPalette);
  $("#quick-search")?.addEventListener("click", openCommandPalette);
  $("#workspace-switcher-btn")?.addEventListener("click", openCommandPalette);
  $("#focus-oros")?.addEventListener("click", () => setView("core"));
  cmdBackdrop?.addEventListener("click", (e) => {
    if (e.target === cmdBackdrop) closeCommandPalette();
  });
  cmdInput?.addEventListener("input", (e) => renderCommandPalette(e.target.value));
  cmdInput?.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      cmdIdx = (cmdIdx + 1) % Math.max(1, cmdItems.length);
      $$(".cmd-item", cmdList).forEach((el, i) => el.classList.toggle("selected", i === cmdIdx));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      cmdIdx = (cmdIdx - 1 + Math.max(1, cmdItems.length)) % Math.max(1, cmdItems.length);
      $$(".cmd-item", cmdList).forEach((el, i) => el.classList.toggle("selected", i === cmdIdx));
    } else if (e.key === "Enter") {
      e.preventDefault();
      const item = cmdItems[cmdIdx];
      closeCommandPalette();
      item?.run?.();
    }
  });

  document.addEventListener("keydown", (event) => {
    const target = event.target;
    const inInput = target && (target.tagName === "INPUT" || target.tagName === "TEXTAREA");

    if (event.key === "Escape") {
      if (cmdBackdrop && !cmdBackdrop.hidden) {
        closeCommandPalette();
        return;
      }
      if (bootPlayer?.active) {
        bootPlayer.finish();
        return;
      }
      if (document.body.classList.contains("admire-bg")) {
        document.body.classList.remove("admire-bg");
        return;
      }
      if (state.view === "core" && $("#chamber-shell")?.classList.contains("zen-mode")) {
        $("#chamber-zen-toggle")?.click();
        return;
      }
      if (voiceController?.isActive() || document.body.classList.contains("chat-immersive")) {
        voiceController?.stopSession(true);
      }
      return;
    }

    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
      event.preventDefault();
      if (cmdBackdrop?.hidden) openCommandPalette();
      else closeCommandPalette();
      return;
    }
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "b") {
      event.preventDefault();
      toggleSidebar();
      return;
    }
    if (event.metaKey || event.ctrlKey) {
      if (event.key === "1" || event.key.toLowerCase() === "h") { event.preventDefault(); setView("home"); }
      if (event.key === "2") { event.preventDefault(); setView("core"); }
      if (event.key.toLowerCase() === "v" && !inInput) { event.preventDefault(); setView("vault"); }
      return;
    }

    // Dedicated Core Chamber shortcuts: 1-4 states + Space Ping
    if (!inInput && state.view === "core") {
      if (event.key === "1") setOrosCoreState("idle", true);
      if (event.key === "2") setOrosCoreState("listening", true);
      if (event.key === "3") setOrosCoreState("processing", true);
      if (event.key === "4") setOrosCoreState("speaking", true);
      if (event.code === "Space") {
        event.preventDefault();
        fireAllCorePings();
      }
    }
  });

  async function hydrateServerPreferences() {
    try {
      const res = await fetch("/api/user/preferences", { cache: "no-store" });
      if (!res.ok) return;
      const data = await res.json();
      if (!data?.ok || !data.preferences || typeof data.preferences !== "object") return;
      const preservedVoice = voiceChangedLocally ? preferences.voice : undefined;
      preferences = { ...defaultPreferences, ...data.preferences };
      if (preservedVoice) preferences.voice = preservedVoice;
      if (preferences.voice === "pt-BR-FabioNeural") preferences.voice = "en-AU-WilliamMultilingualNeural";
      persistLocalPreferencesCache();
      setSidebarCollapsed(Boolean(preferences.sidebarCollapsed), false);
      syncVoiceSelectUI(preferences.voice);
      syncAutoSpeakUI();
      if ($("#voice-continuous")) $("#voice-continuous").value = String(Boolean(preferences.voiceContinuous));
      if ($("#stt-model-select")) $("#stt-model-select").value = preferences.sttModel || "small";
      applyPreferences();
      if (state.studioInitialized) renderThemeCards(activeThemeCategory);
    } catch {}
  }

  setTimeout(() => {
    setOrosCoreState("idle");
    syncCorePlayback();
  }, 600);
  setTimeout(warmupVoiceOnce, 1200);
  if (needsFullPrefsHydration) {
    hydrateServerPreferences();
  }

  /* Realtime Continuous Voice Controller (F09) */
  function initRealtimeVoiceController() {
    const statePill = $("#rt-voice-state-pill");
    const micBadge = $("#rt-voice-mic-badge");
    const micLabel = $("#rt-voice-mic-label");
    const profileBtn = $("#rt-voice-profile-btn");
    const profileLabel = $("#rt-voice-profile-label");
    const fallbackBadge = $("#rt-voice-fallback-badge");
    const startBtn = $("#rt-voice-start-btn");
    const startLabel = $("#rt-voice-start-label");
    const pauseBtn = $("#rt-voice-pause-btn");
    const pauseLabel = $("#rt-voice-pause-label");
    const interruptBtn = $("#rt-voice-interrupt-btn");
    const captionBar = $("#rt-voice-caption-bar");
    const captionFinal = $("#rt-voice-caption-final");
    const captionPartial = $("#rt-voice-caption-partial");
    const errorBanner = $("#rt-voice-error-banner");
    const profileSelect = $("#voice-profile-select");
    const langSelect = $("#voice-language-select");
    const inputSelect = $("#voice-input-device");
    const outputSelect = $("#voice-output-device");

    if (!statePill || !startBtn) return;

    let currentStatus = null;
    let eventSource = null;

    function renderRealtimeStatus(st) {
      if (!st) return;
      currentStatus = st;
      const stateVal = String(st.state || "idle").toLowerCase();
      statePill.dataset.state = stateVal;
      statePill.textContent = stateVal.toUpperCase();

      const active = Boolean(st.active);
      const paused = Boolean(st.paused);
      if (micBadge && micLabel) {
        micBadge.classList.toggle("live", active && !paused);
        micLabel.textContent = !active ? "MIC INATIVO" : paused ? "MIC PAUSADO" : "MIC ATIVO";
      }
      if (startLabel) {
        startLabel.textContent = active ? "Parar Voz" : "Iniciar Voz";
      }
      if (pauseBtn && pauseLabel) {
        pauseBtn.hidden = !active;
        pauseLabel.textContent = paused ? "Retomar" : "Pausar";
      }
      if (interruptBtn) {
        interruptBtn.hidden = !active;
      }

      const prof = st.profile || {};
      const activeProf = String(prof.active_profile || "local").toLowerCase();
      if (profileLabel) {
        profileLabel.textContent = activeProf === "hybrid" ? "HÍBRIDO" : "LOCAL";
      }
      if (profileSelect && profileSelect.value !== activeProf) {
        profileSelect.value = activeProf;
      }
      if (fallbackBadge) {
        fallbackBadge.hidden = !Boolean(prof.fallback_active);
        fallbackBadge.title = prof.fallback_reason || "";
      }
      if (captionBar) {
        const hasCaptions = active || Boolean(st.partial_transcript || st.final_transcript || st.last_error);
        captionBar.hidden = !hasCaptions;
      }
      if (captionFinal && typeof st.final_transcript === "string") {
        captionFinal.textContent = st.final_transcript;
      }
      if (captionPartial && typeof st.partial_transcript === "string") {
        captionPartial.textContent = st.partial_transcript;
      }
      if (errorBanner) {
        const err = st.last_error || (prof.fallback_active ? prof.fallback_reason : "");
        errorBanner.textContent = err || "";
        errorBanner.hidden = !Boolean(err);
      }
      if (typeof setOrosCoreState === "function" && active) {
        const mapped = stateVal === "speaking" ? "speaking" : stateVal === "thinking" ? "thinking" : "listening";
        setOrosCoreState(mapped);
      }
    }

    async function postRealtime(url, body = {}) {
      const res = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await res.json();
      if (!res.ok || !data?.ok) {
        if (errorBanner && captionBar) {
          captionBar.hidden = false;
          errorBanner.hidden = false;
          errorBanner.textContent = data?.error || "Erro na sessão de voz.";
        }
        return null;
      }
      if (data.status) renderRealtimeStatus(data.status);
      return data;
    }

    async function loadRealtimeInitial() {
      try {
        const [stRes, devRes] = await Promise.all([
          fetch("/api/voice/realtime/status", { cache: "no-store" }),
          fetch("/api/voice/realtime/devices", { cache: "no-store" }),
        ]);
        if (stRes.ok) {
          const stData = await stRes.json();
          if (stData?.status) renderRealtimeStatus(stData.status);
        }
        if (devRes.ok) {
          const devData = await devRes.json();
          const devices = Array.isArray(devData?.devices) ? devData.devices : [];
          if (inputSelect) {
            inputSelect.innerHTML = '<option value="">Padrão do sistema</option>';
            devices.filter((d) => d.direction === "input").forEach((d) => {
              const opt = document.createElement("option");
              opt.value = d.device_id;
              opt.textContent = `${d.name}${d.is_default ? " (padrão)" : ""}`;
              inputSelect.appendChild(opt);
            });
          }
          if (outputSelect) {
            outputSelect.innerHTML = '<option value="">Padrão do sistema</option>';
            devices.filter((d) => d.direction === "output").forEach((d) => {
              const opt = document.createElement("option");
              opt.value = d.device_id;
              opt.textContent = `${d.name}${d.is_default ? " (padrão)" : ""}`;
              outputSelect.appendChild(opt);
            });
          }
        }
      } catch {}
    }

    function connectRealtimeEvents() {
      if (typeof EventSource === "undefined" || eventSource) return;
      eventSource = new EventSource("/api/voice/realtime/events");
      eventSource.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data || "{}");
          if (msg.event_type === "voice.snapshot" && msg.payload?.status) {
            renderRealtimeStatus(msg.payload.status);
            return;
          }
          const p = msg.payload || {};
          if (msg.event_type === "voice.asr_partial" && captionPartial && captionBar) {
            captionBar.hidden = false;
            captionPartial.textContent = p.text || "";
          } else if (msg.event_type === "voice.asr_final" && captionFinal && captionBar) {
            captionBar.hidden = false;
            captionFinal.textContent = p.text || "";
            if (captionPartial) captionPartial.textContent = "";
          } else if (msg.event_type === "voice.state_changed" && p.state) {
            const stLower = String(p.state).toLowerCase();
            statePill.dataset.state = stLower;
            statePill.textContent = stLower.toUpperCase();
            if (typeof setOrosCoreState === "function" && currentStatus?.active) {
              const mapped = stLower === "speaking" ? "speaking" : stLower === "thinking" ? "thinking" : "listening";
              setOrosCoreState(mapped);
            }
          } else if (msg.event_type === "voice.profile_changed" && p.current) {
            const cur = String(p.current).toLowerCase();
            if (profileLabel) {
              profileLabel.textContent = cur === "hybrid" ? "HÍBRIDO" : "LOCAL";
            }
            if (profileSelect) profileSelect.value = cur;
          } else if (msg.event_type === "voice.provider_fallback") {
            if (fallbackBadge) {
              fallbackBadge.hidden = false;
              fallbackBadge.title = p.reason || "";
            }
            if (errorBanner && captionBar) {
              captionBar.hidden = false;
              errorBanner.hidden = false;
              errorBanner.textContent = p.reason || msg.event_type;
            }
          } else if (msg.event_type === "voice.barge_in") {
            statePill.dataset.state = "interrupted";
            statePill.textContent = "INTERRUPTED";
            if (captionPartial) captionPartial.textContent = "";
          } else if (msg.event_type === "voice.error") {
            if (errorBanner && captionBar) {
              captionBar.hidden = false;
              errorBanner.hidden = false;
              errorBanner.textContent = p.error || p.component || "voice.error";
            }
          } else if (msg.event_type === "voice.session_started" || msg.event_type === "voice.session_stopped") {
            loadRealtimeInitial();
          }
        } catch {}
      };
    }

    startBtn.addEventListener("click", async () => {
      if (currentStatus?.active) {
        await postRealtime("/api/voice/realtime/session/stop", {});
      } else {
        await postRealtime("/api/voice/realtime/session/start", {
          profile: profileSelect?.value || undefined,
          language: langSelect?.value || "auto",
          input_device: inputSelect?.value || null,
          output_device: outputSelect?.value || null,
        });
      }
    });

    pauseBtn?.addEventListener("click", async () => {
      if (currentStatus?.paused) {
        await postRealtime("/api/voice/realtime/session/resume", {});
      } else {
        await postRealtime("/api/voice/realtime/session/pause", {});
      }
    });

    interruptBtn?.addEventListener("click", async () => {
      await postRealtime("/api/voice/realtime/session/interrupt", { reason: "ui_barge_in" });
    });

    profileBtn?.addEventListener("click", async () => {
      const activeProf = String(currentStatus?.profile?.active_profile || "local").toLowerCase();
      const target = activeProf === "hybrid" ? "local" : "hybrid";
      await postRealtime("/api/voice/realtime/profile", { profile: target, reason: "ui_toggle" });
    });

    profileSelect?.addEventListener("change", async () => {
      await postRealtime("/api/voice/realtime/profile", {
        profile: profileSelect.value,
        reason: "ui_settings_select",
      });
    });

    loadRealtimeInitial();
    connectRealtimeEvents();
  }

  initRealtimeVoiceController();

  loadDashboardSummary();
  setView("home");
});
