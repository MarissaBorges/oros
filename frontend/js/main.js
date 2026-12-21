/* O.R.O.S. v2 Official SPA Bootstrapper (Boot Sequence + Tela de Boas-Vindas + Realtime Voice) */

import { store, WELCOME_SEEN_KEY } from "./store.js";
import { OrosLifeStateEngine } from "./life-state.js";
import { OrosBackgroundEngine } from "./backgrounds.js";
import { playBootSequence } from "./boot-welcome.js";
import { OrosShell } from "./shell.js";
import { initRealtimeVoiceController } from "./realtime-voice.js";
import { initGlobalWakeController } from "./global-wake.js";
import { initRemoteVoiceController, isRemoteOrigin } from "./remote-voice.js";
import { mountPresentationOverlay } from "./presentation-overlay.js";
import { mountEventPresentation } from "./event-presentation.js";

import { render as renderDashboard } from "./views/dashboard.js";
import { render as renderImmersion } from "./views/immersion.js";
import { render as renderProjects } from "./views/projects.js";
import { render as renderKnowledge } from "./views/knowledge.js";
import { render as renderNativeNotes } from "./views/native-notes.js";
import { render as renderLibrary } from "./views/library.js";
import { render as renderKnowledgeExplorer } from "./views/knowledge-explorer.js";
import { render as renderResearch } from "./views/research.js";
import { render as renderFocus } from "./views/focus.js";
import { render as renderTasks } from "./views/tasks.js";
import { render as renderActivity } from "./views/activity.js";
import { render as renderMemory } from "./views/memory.js";
import { render as renderCommand } from "./views/command.js";
import { render as renderAutomations } from "./views/automations.js";
import { render as renderChat } from "./views/chat.js";
import { render as renderSystem } from "./views/system.js";
import { render as renderConfig } from "./views/config.js";

const BOOT_SESSION_KEY = "oros_v2_booted";

async function boot() {
  const bgCanvas = document.getElementById("bg-canvas");
  const bgEngine = new OrosBackgroundEngine(bgCanvas);
  const lifeState = new OrosLifeStateEngine(store);

  const shell = new OrosShell({
    store,
    lifeState,
    bgEngine,
    views: {
      dashboard: renderDashboard,
      immersion: renderImmersion,
      projects: renderProjects,
      knowledge: renderKnowledge,
      notes: renderNativeNotes,
      library: renderLibrary,
      explore: renderKnowledgeExplorer,
      research: renderResearch,
      focus: renderFocus,
      tasks: renderTasks,
      activity: renderActivity,
      memory: renderMemory,
      command: renderCommand,
      automations: renderAutomations,
      chat: renderChat,
      system: renderSystem,
      config: renderConfig,
    },
  });

  const remote = isRemoteOrigin();
  const rtVoice = initRealtimeVoiceController({ store, lifeState: remote ? null : lifeState, shell, hostSessionEnabled: !remote });
  const globalWake = remote ? null : initGlobalWakeController({ lifeState, rtVoice });
  const remoteVoice = remote ? initRemoteVoiceController({ lifeState }) : null;
  const presentation = mountPresentationOverlay();
  const eventPresentation = mountEventPresentation();
  window.orosTestApp = { store, lifeState, shell, bgEngine, rtVoice, globalWake, remoteVoice, presentation, eventPresentation };
  window.orosApp = window.orosTestApp;

  store.hydratePreferencesFromBackend();

  window.addEventListener("pagehide", () => {
    store.flushSave?.();
    if (typeof navigator !== "undefined" && navigator.sendBeacon) {
      const payloadStr = JSON.stringify(store._buildBackendPrefsPayload());
      navigator.sendBeacon("/api/user/preferences", new Blob([payloadStr], { type: "application/json" }));
    }
  });

  const prefs = store.state.prefs;
  const skipBoot = prefs.bootOnLoad === false || prefs.bootStyle === "none" || prefs.animLevel === "off";
  let alreadyBooted = false;
  try {
    alreadyBooted = sessionStorage.getItem(BOOT_SESSION_KEY) === "1";
    sessionStorage.setItem(BOOT_SESSION_KEY, "1");
  } catch {
    // ignore storage limits
  }

  const initTasks = [
    () => shell.applyPreferences(),
    () => store.emitEvent("CORE", "boot.tokens_loaded", { theme: prefs.theme }, 1.1),
    () => store.emitEvent("VAULT", "boot.vault_checked", { notes: store.state.notes.length }, 2.4),
    () => shell.navigateFromHash(),
    () => store.emitEvent("CORE", "boot.ready", { operator: store.state.dashboardConfig?.operatorName || "Senhor" }, 1.0),
  ];

  if (!skipBoot) {
    await playBootSequence({
      overlayEl: document.getElementById("boot-overlay"),
      bootStyle: prefs.bootStyle || "jarvis-hud",
      speed: prefs.bootSpeed || "balanced",
      store,
      fast: alreadyBooted,
      tasks: initTasks,
    });
  } else {
    initTasks.forEach((fn) => fn());
  }

  // Garante navegação para a rota atual após o boot.
  // Nos estilos de boot DOM (jarvis-hud e afins) as initTasks não são executadas
  // durante o boot, então o view-root ficaria vazio sem esta chamada.
  shell.navigateFromHash();

  let alreadySeenWelcome = false;
  try {
    alreadySeenWelcome = localStorage.getItem(WELCOME_SEEN_KEY) === "1";
  } catch {
    // ignore storage limits
  }

  if (!alreadySeenWelcome && prefs.welcomeScreenEnabled !== false) {
    try {
      localStorage.setItem(WELCOME_SEEN_KEY, "1");
    } catch {
      // ignore storage limits
    }
    shell.openWelcome();
  }
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", boot);
} else {
  boot();
}
