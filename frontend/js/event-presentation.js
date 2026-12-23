import { apiGet, apiPost } from "./api-client.js";
import { mountEventIntro } from "./event-intro.js";
import { EventSceneManager, CINEMATIC_MODULE_IDS } from "./event-scene-manager.js";
import { createWelcomeHorizonScene } from "./scenes/welcome-horizon.js";
import { createWeatherAtmosphereScene } from "./scenes/weather-atmosphere.js";
import { createNewsEditorialScene } from "./scenes/news-editorial.js";
import { createTechnologyRadarScene } from "./scenes/technology-radar.js";
import { createEmailRelayScene } from "./scenes/email-relay.js";
import { createCalendarChronosScene } from "./scenes/calendar-chronos.js";
import { createDailyTasksBlueprintScene } from "./scenes/daily-tasks-blueprint.js";
import { createWeeklyFocusPathfinderScene } from "./scenes/weekly-focus-pathfinder.js";
import { createProgressPulseScene } from "./scenes/progress-pulse.js";
import { createMotivationAdaptiveScene } from "./scenes/motivation-adaptive.js";
import { createMusicHarmonicScene } from "./scenes/music-harmonic.js";
import { createCortexLivingMindScene } from "./scenes/cortex-living-mind.js";
import { createSpectorOpportunityScene } from "./scenes/spector-opportunity.js";
import { openEventBuilder } from "./event-builder.js";

const terminal = new Set(["completed", "partial", "failed", "cancelled"]);
const labels = { welcome: "Boas-vindas", news: "Notícias", technology: "Tecnologia" };

// Presentation state is separate from backend collection state.
export class NarrationSync {
  constructor({ onNewsletterPresented } = {}) {
    this.state = "idle";
    this.sceneState = "collected";
    this.activeSegmentId = null;
    this.completedSegments = new Set();
    this._onNewsletterPresented = onNewsletterPresented;
  }
  markAvailable() { if (this.sceneState === "collected") this.sceneState = "available"; }
  markDisplayed() { if (this.sceneState === "collected" || this.sceneState === "available") this.sceneState = "displayed"; }
  handleEvent(event) {
    if (!event || !event.type) return false;
    switch (event.type) {
      case "narration_started":
        this.state = "speaking";
        this.sceneState = "narration_started";
        return true;
      case "segment_started":
        if (!event.segment_id || this.completedSegments.has(event.segment_id)) return false;
        this.activeSegmentId = event.segment_id;
        this.state = "speaking";
        this.sceneState = "narration_started";
        return true;
      case "segment_ended":
        if (!event.segment_id || this.completedSegments.has(event.segment_id)) return false;
        this.completedSegments.add(event.segment_id);
        if (this.activeSegmentId === event.segment_id) this.activeSegmentId = null;
        return true;
      case "paused":
        if (this.state === "speaking") { this.state = "paused"; return true; }
        return false;
      case "resumed":
        if (this.state === "paused") { this.state = "speaking"; return true; }
        return false;
      case "interrupted":
      case "synthesis_failed":
        this.state = event.type;
        this.sceneState = "scene_interrupted";
        this.activeSegmentId = null;
        return true;
      case "ended":
        if (this.state === "idle" && this.sceneState === "collected") return false;
        this.state = "ended";
        if (this.sceneState !== "scene_interrupted") {
          this.sceneState = "narration_completed";
          this.sceneState = "scene_completed";
          if (event.message_id && typeof this._onNewsletterPresented === "function") {
            this._onNewsletterPresented(event.message_id);
          }
        }
        this.activeSegmentId = null;
        return true;
      default:
        return false;
    }
  }
}

export class PresentationController {
  constructor() { this.payload = null; this.index = 0; this.paused = false; this.ended = false; }
  apply(payload) {
    if (payload?.schema_version !== 1 || !payload.execution_id || !Array.isArray(payload.scenes)) return false;
    if (this.payload && payload.execution_id !== this.payload.execution_id) return false;
    if (this.payload && Date.parse(payload.updated_at) <= Date.parse(this.payload.updated_at)) return false;
    this.payload = payload;
    this.index = Math.min(this.index, Math.max(0, payload.scenes.length - 1));
    return true;
  }
  move(step) { if (this.payload && !this.ended && !this.paused) this.index = Math.max(0, Math.min(this.payload.scenes.length - 1, this.index + step)); }
  togglePause() { this.paused = !this.paused; }
  end() { this.ended = true; }
  get scene() { return this.payload?.scenes[this.index] || null; }
}

function add(parent, tag, text, className) {
  const el = document.createElement(tag);
  el.textContent = String(text ?? "");
  if (className) el.className = className;
  parent.appendChild(el);
  return el;
}

function sourceLink(parent, source) {
  try {
    const url = new URL(source.url);
    if (!["https:", "http:"].includes(url.protocol)) return;
    const link = add(parent, "a", source.title || url.hostname, "evt-source");
    link.href = url.href;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
  } catch { /* Invalid external URL is omitted. */ }
}

const scenes = {
  welcome(host, scene) { add(host, "h2", scene.data?.title || "Boas-vindas"); scene.narration?.forEach((part) => add(host, "p", part.text)); },
  news: listScene,
  technology: listScene,
};

function listScene(host, scene) {
  add(host, "h2", labels[scene.module_id] || scene.module_id);
  const items = Array.isArray(scene.data?.items) ? scene.data.items : [];
  if (!items.length) return add(host, "p", "Nenhum item disponível.");
  const list = host.appendChild(document.createElement("ul"));
  for (const item of items) {
    const row = list.appendChild(document.createElement("li"));
    add(row, "strong", item.title || "Sem título");
    if (item.description || item.snippet) add(row, "p", item.description || item.snippet);
    sourceLink(row, item);
  }
}

function genericScene(host, scene) {
  add(host, "h2", labels[scene.module_id] || scene.module_id);
  if (["pending", "running"].includes(scene.status)) return add(host, "p", "Coletando informações…");
  if (scene.status === "unavailable") return add(host, "p", "Fonte não configurada ou indisponível.");
  if (scene.status === "cancelled") return add(host, "p", "Coleta cancelada.");
  if (scene.status === "failed" || scene.status === "indeterminate") return add(host, "p", "Não foi possível concluir este módulo.");
  if (!Object.keys(scene.data || {}).length) return add(host, "p", "Nenhum dado cadastrado.");
  scene.narration?.forEach((part) => add(host, "p", part.text));
  for (const [key, value] of Object.entries(scene.data || {})) {
    if (key === "trust") continue;
    add(host, "h3", key.replaceAll("_", " "));
    if (Array.isArray(value)) {
      if (!value.length) add(host, "p", "Nenhum registro.");
      for (const item of value) add(host, "p", typeof item === "object" ? item.title || item.description || item.message || JSON.stringify(item) : item);
    } else add(host, "p", typeof value === "object" ? JSON.stringify(value) : value);
  }
}

export function renderEventScene(host, scene, availability = scene.availability) {
  if (availability === "empty") { add(host, "h2", labels[scene.module_id] || scene.module_id); add(host, "p", "Nenhum dado cadastrado."); }
  else if (availability === "not_configured") { add(host, "h2", scene.module_id); add(host, "p", "Fonte não configurada."); }
  else if (scene.status !== "completed") genericScene(host, scene);
  else (scenes[scene.type] || genericScene)(host, scene);
  if (scene.sources?.length) { const sources = host.appendChild(document.createElement("footer")); scene.sources.forEach((source) => sourceLink(sources, source)); }
}

function sceneModule(availabilityFor) {
  return {
    mount(container, { scene, ...context }) { this.container = container; this.update(scene, context); },
    enter() {},
    update(scene, context = {}) { this.container.replaceChildren(); renderEventScene(this.container, scene, availabilityFor(scene, context)); },
    updateTheme() {},
    pause() {},
    resume() {},
    exit() {},
    destroy() { this.container = null; },
  };
}

export class SceneIndicator {
  constructor(container) { this.container = container; }
  update(scenes, index) {
    const count = scenes.length;
    while (this.container.children.length > count) this.container.lastChild.remove();
    while (this.container.children.length < count) this.container.appendChild(document.createElement("span"));
    [...this.container.children].forEach((segment, position) => {
      const state = position === index ? "active" : position < index ? "done" : "next";
      segment.className = `evt-scene-segment ${state}`;
      segment.setAttribute("aria-label", `Cena ${position + 1}: ${state === "active" ? "atual" : state === "done" ? "concluída" : "próxima"}`);
    });
    this.container.setAttribute("aria-label", `Progresso da apresentação: cena ${index + 1} de ${count}`);
  }
  destroy() { this.container.replaceChildren(); }
}

export function mountEventPresentation() {
  const dedicated = new URLSearchParams(window.location?.search || "").get("event_presentation") === "1";
  document.documentElement?.classList?.toggle("event-presentation-window", dedicated);
  const root = document.createElement("section");
  root.className = `evt-presentation${dedicated ? " evt-presentation-dedicated" : ""}`;
  root.hidden = true;
  root.setAttribute("role", "dialog");
  root.setAttribute("aria-modal", "true");
  root.setAttribute("aria-label", "Apresentação de evento");
  document.body.appendChild(root);
  const state = new PresentationController();
  const baseRenderer = sceneModule((scene, context) => context.availability);
  const sceneManager = new EventSceneManager({
    ...Object.fromEntries(CINEMATIC_MODULE_IDS.map((id) => [id, baseRenderer])),
    welcome: createWelcomeHorizonScene(),
    weather: createWeatherAtmosphereScene(),
    news: createNewsEditorialScene(),
    technology: createTechnologyRadarScene(),
    email: createEmailRelayScene(),
    calendar: createCalendarChronosScene(),
    daily_tasks: createDailyTasksBlueprintScene(),
    weekly_focus: createWeeklyFocusPathfinderScene(),
    progress: createProgressPulseScene(),
    motivation: createMotivationAdaptiveScene(),
    music: createMusicHarmonicScene(),
    cortex: createCortexLivingMindScene(),
    spector_prospecting: createSpectorOpportunityScene(),
    "*": baseRenderer,
  });
  const themeObserver = typeof MutationObserver === "function" && typeof document !== "undefined" && document.documentElement
    ? new MutationObserver(() => {
        if (!root.hidden && typeof getComputedStyle === "function") {
          sceneManager.updateTheme(getComputedStyle(document.documentElement));
        }
      })
    : null;
  if (themeObserver) themeObserver.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme", "style"] });
  let stream = null;
  let opening = false;
  let error = "";
  let intro = null;
  let modulesList = null;
  let previousBodyOverflow = "";

  function lockBackground() {
    if (dedicated || !document.body?.style) return;
    previousBodyOverflow = document.body.style.overflow || "";
    document.body.style.overflow = "hidden";
  }
  function unlockBackground() {
    if (dedicated || !document.body?.style) return;
    document.body.style.overflow = previousBodyOverflow;
  }
  async function loadModules() {
    if (modulesList) return modulesList;
    try {
      const data = await apiGet("/api/events/modules");
      if (Array.isArray(data?.modules)) {
        modulesList = data.modules.map((item) => ({ id: item.id, desc: item.description || item.desc || item.id }));
        return modulesList;
      }
      if (data?.modules && typeof data.modules === "object") {
        modulesList = Object.entries(data.modules).map(([id, desc]) => ({ id, desc }));
        return modulesList;
      }
    } catch {}
    modulesList = [
      { id: "welcome", desc: "Boas-vindas" },
      { id: "weather", desc: "Clima" },
      { id: "news", desc: "Notícias" },
      { id: "technology", desc: "Tecnologia" },
      { id: "email", desc: "E-mail" },
      { id: "calendar", desc: "Agenda" },
      { id: "daily_tasks", desc: "Tarefas diárias" },
      { id: "weekly_focus", desc: "Foco semanal" },
      { id: "progress", desc: "Progresso" },
      { id: "motivation", desc: "Motivação" },
      { id: "music", desc: "Música" },
      { id: "cortex", desc: "Cortex" },
      { id: "spector_prospecting", desc: "Spector" },
    ];
    return modulesList;
  }
  async function runModule(moduleId) {
    try {
      const res = await apiPost(`/api/events/modules/${encodeURIComponent(moduleId)}/run`, {});
      const payload = res.presentation;
      if (payload?.schema_version !== 1) throw new Error("Versão de apresentação não suportada.");
      state.payload = null; state.index = 0; state.paused = false; state.ended = false;
      state.apply(payload); error = ""; root.hidden = false; lockBackground(); draw();
    } catch (exc) { error = exc.message; root.hidden = false; lockBackground(); draw(); }
  }

  async function refresh() {
    if (!state.payload || state.ended) return;
    try { if (state.apply((await apiGet(`/api/events/executions/${encodeURIComponent(state.payload.execution_id)}`)).presentation)) { draw(); intro?.reveal(); } }
    catch { error = "Conexão indisponível. Reconectando…"; draw(); }
  }
  function connect() {
    if (stream || typeof EventSource === "undefined") return;
    stream = new EventSource("/api/observability/events/stream");
    stream.onmessage = (event) => {
      let message;
      try { message = JSON.parse(event.data); } catch { return; }
      if (message.type === "connected") { refresh(); return; }
      if (dedicated && message.event_type === "event.execution.started" && message.payload?.execution_id && message.payload.execution_id !== state.payload?.execution_id) {
        open(message.payload.execution_id);
        return;
      }
      if (message.event_type === "event.execution.updated" && message.payload?.execution_id === state.payload?.execution_id) {
        if (state.apply(message.payload)) { error = ""; draw(); intro?.reveal(); }
      }
    };
  }
  async function open(executionId) {
    if (opening || (state.payload && !state.ended && state.payload.execution_id === executionId)) return;
    opening = true;
    const continuing = dedicated && state.payload && !state.ended;
    intro?.destroy();
    intro = continuing ? null : mountEventIntro(document.body, window.orosApp?.store?.state?.prefs || window.__OROS_USER_PREFS__ || {}, () => { intro = null; }, () => state.payload?.scenes?.[0]?.status === "completed" || terminal.has(state.payload?.status));
    try {
      const payload = (await apiGet(`/api/events/executions/${encodeURIComponent(executionId)}`)).presentation;
      if (payload?.schema_version !== 1) throw new Error("Versão de apresentação não suportada.");
      state.payload = null; state.index = 0; state.paused = false; state.ended = false;
      state.apply(payload); error = ""; root.hidden = false; lockBackground(); draw(); connect(); intro?.reveal();
    } catch (exc) { intro?.destroy(); intro = null; error = exc.message; root.hidden = false; lockBackground(); draw(); }
    finally { opening = false; }
  }
  async function run(eventId) {
    try {
      const result = await apiPost(`/api/events/definitions/${encodeURIComponent(eventId)}/run`);
      let id = result.execution_id;
      if (!id && result.activation?.activation_id) {
        const url = `/api/events/executions?activation_id=${encodeURIComponent(result.activation.activation_id)}`;
        for (let attempt = 0; attempt < 20 && !id; attempt++) {
          try { id = (await apiGet(url)).presentation?.execution_id; }
          catch (exc) { if (exc.status !== 404 || attempt === 19) throw exc; }
          if (!id) await new Promise((resolve) => setTimeout(resolve, 300));
        }
      }
      if (!id) throw new Error("Execução ainda não disponível.");
      await open(id);
    } catch (exc) { error = exc.message; root.hidden = false; draw(); }
  }
  function close() { intro?.destroy(); intro = null; sceneManager.resume(); sceneManager.exit(); state.end(); state.payload = null; stream?.close(); stream = null; root.hidden = true; root.replaceChildren(); unlockBackground(); if (dedicated) apiPost("/api/events/presentation/close").catch(() => {}); }
  function draw() {
    const sceneHost = root.querySelector(".evt-scene");
    const sceneIndicatorHost = root.querySelector(".evt-scene-indicator");
    root.replaceChildren();
    if (!state.payload) {
      const head = root.appendChild(document.createElement("header"));
      head.style.cssText = "padding: 24px 32px; display: flex; justify-content: space-between; align-items: center;";
      add(head, "span", "Eventos", "evt-kicker");
      const exit = add(head, "button", "Fechar"); exit.type = "button"; exit.onclick = close;
      if (error) {
        const err = add(root, "p", error, "evt-error");
        err.style.padding = "0 32px";
      }
      return;
    }
    const payload = state.payload;
    const frame = document.createElement("div"); frame.className = "evt-scene-frame"; root.appendChild(frame);
    const body = sceneHost || document.createElement("article"); body.className = "evt-scene"; frame.appendChild(body);
    const track = sceneIndicatorHost || document.createElement("nav"); track.className = "evt-scene-indicator"; track.setAttribute("aria-label", "Progresso da apresentação"); frame.appendChild(track);
    const indicator = new SceneIndicator(track); indicator.update(payload.scenes, state.index);
    const scene = state.scene;
    if (scene) {
      const availability = scene.availability ?? payload.modules?.find((module) => module.module_id === scene.module_id)?.availability;
      sceneManager.show(body, scene, { availability, theme: typeof getComputedStyle === "function" ? getComputedStyle(document.documentElement) : null });
    }
  }
  const onKey = (event) => {
    if (root.hidden) return;
    if (event.key === "Escape") close();
    else if (state.payload && event.key === "ArrowLeft") { state.move(-1); draw(); }
    else if (state.payload && event.key === "ArrowRight") { state.move(1); draw(); }
    else if (state.payload && event.code === "Space" && event.target?.tagName !== "BUTTON" && event.target?.tagName !== "INPUT") {
      event.preventDefault();
      state.togglePause();
      if (state.paused) sceneManager.pause(); else sceneManager.resume();
    }
  };
  window.addEventListener("keydown", onKey);
  if (dedicated) queueMicrotask(() => { const id = new URLSearchParams(window.location.search).get("execution_id"); if (id) open(id); });
  return { open, run, runModule, loadModules, close, state, sceneManager, destroy() { themeObserver?.disconnect(); sceneManager.destroy(); close(); document.documentElement?.classList?.remove("event-presentation-window"); window.removeEventListener("keydown", onKey); root.remove(); } };
}
