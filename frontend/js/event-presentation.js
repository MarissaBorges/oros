import { apiGet, apiPost } from "./api-client.js";
import { mountEventIntro } from "./event-intro.js";
import { EventSceneManager } from "./event-scene-manager.js";

const terminal = new Set(["completed", "partial", "failed", "cancelled"]);
const labels = { welcome: "Boas-vindas", news: "Notícias", technology: "Tecnologia" };

// Presentation state is separate from backend collection state.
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

export function renderEventScene(host, scene, availability) {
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
  const launcher = add(document.body, "button", "Eventos", "evt-launcher");
  launcher.type = "button";
  launcher.hidden = dedicated;
  const root = document.createElement("section");
  root.className = `evt-presentation${dedicated ? " evt-presentation-dedicated" : ""}`;
  root.hidden = true;
  root.setAttribute("role", "dialog");
  root.setAttribute("aria-modal", "true");
  root.setAttribute("aria-label", "Apresentação de evento");
  document.body.appendChild(root);
  const state = new PresentationController();
  const sceneManager = new EventSceneManager({ "*": sceneModule((scene, context) => context.availability) });
  let stream = null;
  let opening = false;
  let error = "";
  let intro = null;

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
      state.apply(payload); error = ""; root.hidden = false; draw(); connect(); intro?.reveal();
    } catch (exc) { intro?.destroy(); intro = null; error = exc.message; root.hidden = false; draw(); }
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
  function close() { intro?.destroy(); intro = null; sceneManager.resume(); sceneManager.exit(); state.end(); state.payload = null; stream?.close(); stream = null; root.hidden = true; root.replaceChildren(); if (dedicated) apiPost("/api/events/presentation/close").catch(() => {}); else launcher.focus(); }
  function draw() {
    const sceneHost = root.querySelector(".evt-scene");
    const sceneIndicatorHost = root.querySelector(".evt-scene-indicator");
    root.replaceChildren();
    const head = root.appendChild(document.createElement("header"));
    add(head, "span", state.payload?.event_id || "Eventos", "evt-kicker");
    const exit = add(head, "button", "Fechar"); exit.type = "button"; exit.onclick = close;
    if (error) add(root, "p", error, "evt-error");
    if (!state.payload) {
      const form = root.appendChild(document.createElement("form"));
      const input = form.appendChild(document.createElement("input")); input.required = true; input.placeholder = "ID da execução"; input.setAttribute("aria-label", "ID da execução");
      add(form, "button", "Abrir").type = "submit";
      form.onsubmit = (event) => { event.preventDefault(); open(input.value.trim()); };
      for (const [id, title] of [["cheguei", "Cheguei"], ["bom_dia", "Bom dia"]]) {
        const button = add(root, "button", `Executar ${title}`); button.type = "button"; button.onclick = () => run(id);
      }
      return;
    }
    const payload = state.payload;
    add(root, "p", `Coleta: ${payload.status} · Reprodução: ${state.paused ? "pausada" : "ativa"}`, "evt-status");
    add(root, "p", `Cena ${state.index + 1} de ${payload.scenes.length}`, "evt-progress");
    const track = sceneIndicatorHost || document.createElement("nav"); track.className = "evt-scene-indicator"; track.setAttribute("aria-label", "Progresso da apresentação"); root.appendChild(track);
    const indicator = new SceneIndicator(track); indicator.update(payload.scenes, state.index);
    const scene = state.scene;
    const body = sceneHost || document.createElement("article"); body.className = "evt-scene"; root.appendChild(body);
    if (scene) {
      const availability = payload.modules?.find((module) => module.module_id === scene.module_id)?.availability;
      sceneManager.show(body, scene, { availability, theme: typeof getComputedStyle === "function" ? getComputedStyle(document.documentElement) : null });
    }
    const controls = root.appendChild(document.createElement("nav"));
    const previous = add(controls, "button", "Anterior"); previous.disabled = state.paused || state.index === 0; previous.onclick = () => { state.move(-1); draw(); };
    const pause = add(controls, "button", state.paused ? "Retomar" : "Pausar"); pause.onclick = () => { state.togglePause(); if (state.paused) sceneManager.pause(); else sceneManager.resume(); draw(); };
    const next = add(controls, "button", "Próxima"); next.disabled = state.paused || state.index >= payload.scenes.length - 1; next.onclick = () => { state.move(1); draw(); };
    if (!terminal.has(payload.status)) {
      const cancel = add(controls, "button", "Cancelar coleta");
      cancel.onclick = async () => { try { await apiPost(`/api/events/executions/${encodeURIComponent(payload.execution_id)}/cancel`); await refresh(); } catch (exc) { error = exc.message; draw(); } };
    }
  }
  launcher.onclick = () => { if (root.hidden) { root.hidden = false; draw(); root.querySelector("input, button")?.focus(); } else close(); };
  const onKey = (event) => { if (root.hidden) return; if (event.key === "Escape") close(); else if (state.payload && event.key === "ArrowLeft") { state.move(-1); draw(); } else if (state.payload && event.key === "ArrowRight") { state.move(1); draw(); } };
  window.addEventListener("keydown", onKey);
  if (dedicated) queueMicrotask(() => { const id = new URLSearchParams(window.location.search).get("execution_id"); if (id) open(id); });
  return { open, close, state, destroy() { sceneManager.destroy(); close(); document.documentElement?.classList?.remove("event-presentation-window"); window.removeEventListener("keydown", onKey); launcher.remove(); root.remove(); } };
}
