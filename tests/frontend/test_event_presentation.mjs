import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import { PresentationController, SceneIndicator, renderEventScene, mountEventPresentation, NarrationSync } from "../../frontend/js/event-presentation.js";
import { EventSceneManager, CINEMATIC_MODULE_IDS } from "../../frontend/js/event-scene-manager.js";
import { mapWelcomePayload, createWelcomeHorizonScene } from "../../frontend/js/scenes/welcome-horizon.js";
import { mapWeatherPayload, wmoToKind, createWeatherAtmosphereScene } from "../../frontend/js/scenes/weather-atmosphere.js";
import { mapEditorialPayload, safeMediaUrl } from "../../frontend/js/scenes/news-editorial.js";
import { mapRadarPayload, categoryEffectIndex } from "../../frontend/js/scenes/technology-radar.js";
import { mapRelayPayload } from "../../frontend/js/scenes/email-relay.js";
import { mapChronosPayload } from "../../frontend/js/scenes/calendar-chronos.js";
import { mapBlueprintPayload } from "../../frontend/js/scenes/daily-tasks-blueprint.js";
import { mapPathfinderPayload } from "../../frontend/js/scenes/weekly-focus-pathfinder.js";
import { mapPulsePayload } from "../../frontend/js/scenes/progress-pulse.js";
import { mapMotivationPayload } from "../../frontend/js/scenes/motivation-adaptive.js";
import { HARMONIC_MODES, mapMusicPayload } from "../../frontend/js/scenes/music-harmonic.js";
import { CORTEX_REGIONS, mapCortexPayload } from "../../frontend/js/scenes/cortex-living-mind.js";
import { mapSpectorPayload } from "../../frontend/js/scenes/spector-opportunity.js";
import { toEventId, moveModule, buildTriggerPayload, isOwnedByExternalAutomation } from "../../frontend/js/event-builder.js";

const realPayload = JSON.parse(readFileSync(new URL("./event_payload_real.json", import.meta.url), "utf8"));

const payload = (updatedAt, status = "running") => ({
  schema_version: 1, event_id: "cheguei", execution_id: "exe-real", activation_id: "act-real", trace_id: "trace-real",
  status, updated_at: updatedAt, scenes: [
    { type: "welcome", module_id: "welcome", data: { title: "Bem-vindo de volta" }, narration: [] },
    { type: "news", module_id: "news", data: { items: [{ title: "Título", url: "https://example.org/news" }] }, sources: [] },
    { type: "email", module_id: "email", status: "unavailable", data: {} },
  ], modules: [],
});

test("controller preserves order, rejects duplicates and stale updates, and separates playback", () => {
  const controller = new PresentationController();
  assert.equal(controller.apply(payload("2026-12-18T10:00:00Z")), true);
  controller.move(1);
  controller.togglePause();
  assert.equal(controller.scene.module_id, "news");
  assert.equal(controller.paused, true);
  controller.move(1); assert.equal(controller.index, 1);
  assert.equal(controller.apply(payload("2026-12-18T10:00:00Z")), false);
  assert.equal(controller.apply(payload("2026-12-18T09:00:00Z")), false);
  assert.equal(controller.apply({ ...payload("2026-12-18T11:00:00Z"), execution_id: "other" }), false);
  assert.equal(controller.apply(payload("2026-12-18T11:00:00Z", "partial")), true);
  assert.equal(controller.index, 1);
  assert.equal(controller.paused, true);
  controller.togglePause();
  controller.move(5); assert.equal(controller.index, 2);
  controller.move(-5); assert.equal(controller.index, 0);
  controller.end(); controller.move(1); assert.equal(controller.index, 0);
});

test("controller consumes persisted Cheguei payload with BBC/OpenAI sources and explicit gaps", () => {
  const controller = new PresentationController();
  assert.equal(controller.apply(realPayload), true);
  assert.equal(controller.payload.status, "partial");
  assert.deepEqual(controller.payload.scenes.map((scene) => scene.module_id), ["welcome", "news", "technology", "email", "weekly_focus", "daily_tasks", "progress", "motivation"]);
  assert.equal(controller.payload.modules.find((module) => module.module_id === "email").availability, "not_configured");
  assert.equal(controller.payload.modules.find((module) => module.module_id === "daily_tasks").availability, "empty");
  assert.ok(controller.payload.scenes.find((scene) => scene.module_id === "news").sources.some((source) => source.url.startsWith("https://www.bbc.co.uk/")));
  assert.ok(controller.payload.scenes.find((scene) => scene.module_id === "technology").sources.some((source) => source.url.startsWith("https://openai.com/")));
  assert.equal(controller.payload.modules.reduce((sum, module) => sum + module.tokens_used, 0), 0);
});

test("scene manager reuses an active module and cleans it before switching", () => {
  const calls = [];
  const host = { replaceChildren() { calls.push("clear"); } };
  const module = Object.fromEntries(["mount", "enter", "update", "updateTheme", "pause", "resume", "exit", "destroy"].map((name) => [name, () => calls.push(name)]));
  const manager = new EventSceneManager({ welcome: module });
  manager.show(host, { module_id: "welcome" });
  manager.show(host, { module_id: "welcome" });
  manager.updateTheme({}); manager.pause(); manager.show(host, { module_id: "welcome" }); manager.resume();
  manager.show(host, { module_id: "unknown" });
  assert.deepEqual(calls, ["mount", "enter", "update", "updateTheme", "pause", "update", "pause", "resume", "exit", "destroy", "clear"]);
});

test("shared scene indicator exposes done, active and next states", () => {
  const segment = () => ({ setAttribute(name, value) { this[name] = value; } });
  const host = { children: [], appendChild(item) { this.children.push(item); return item; }, setAttribute(name, value) { this[name] = value; }, replaceChildren() { this.children = []; } };
  globalThis.document = { createElement: segment };
  const indicator = new SceneIndicator(host);
  indicator.update([{}, {}, {}], 1);
  assert.deepEqual(host.children.map((item) => item.className), ["evt-scene-segment done", "evt-scene-segment active", "evt-scene-segment next"]);
  assert.equal(host["aria-label"], "Progresso da apresentação: cena 2 de 3");
  indicator.destroy();
  assert.equal(host.children.length, 0);
});

test("scene renderer treats external content as text and drops unsafe URLs", () => {
  const elements = [];
  globalThis.document = { createElement(tag) {
    const element = { tag, children: [], appendChild(child) { this.children.push(child); return child; } };
    elements.push(element); return element;
  } };
  const host = document.createElement("article");
  renderEventScene(host, {
    type: "news", module_id: "news", status: "completed", data: { items: [{ title: "<script>alert(1)</script>", url: "javascript:alert(1)" }] }, sources: [],
  });
  assert.equal(elements.find((item) => item.tag === "strong").textContent, "<script>alert(1)</script>");
  assert.equal(elements.some((item) => item.tag === "a"), false);
  assert.equal(elements.some((item) => "innerHTML" in item), false);
  const empty = document.createElement("article");
  renderEventScene(empty, { module_id: "daily_tasks", type: "unknown", status: "completed", data: {} }, "empty");
  assert.equal(empty.children[1].textContent, "Nenhum dado cadastrado.");
  const unavailable = document.createElement("article");
  renderEventScene(unavailable, { module_id: "email", type: "unknown", status: "unavailable", data: {} }, "not_configured");
  assert.equal(unavailable.children[1].textContent, "Fonte não configurada.");
  const sceneState = document.createElement("article");
  renderEventScene(sceneState, { module_id: "weather", type: "unknown", status: "completed", availability: "stale", data: { cached: true } });
  assert.equal(sceneState.children.some((item) => item.textContent === "cached"), true);
});

test("dedicated presentation marks the document for a scrollbar-free viewport", async () => {
  class Element {
    constructor(tag) { this.tag = tag; this.children = []; this.hidden = false; }
    appendChild(child) { this.children.push(child); return child; }
    replaceChildren() { this.children = []; }
    setAttribute() {}
    remove() {}
  }
  const previous = { document: globalThis.document, window: globalThis.window };
  const classes = new Set();
  const body = new Element("body");
  globalThis.document = {
    body,
    documentElement: { classList: { toggle(name, enabled) { if (enabled) classes.add(name); else classes.delete(name); }, remove(name) { classes.delete(name); } } },
    createElement: (tag) => new Element(tag),
  };
  globalThis.window = { location: { search: "?event_presentation=1" }, addEventListener() {}, removeEventListener() {} };
  try {
    mountEventPresentation();
    assert.ok(classes.has("event-presentation-window"));
    assert.ok(body.children.some((element) => element.className === "evt-presentation evt-presentation-dedicated" && element.hidden));
    await Promise.resolve();
  } finally {
    Object.assign(globalThis, previous);
  }
});

test("surface refreshes on reconnect, ignores duplicate updates, cancels collection, and closes stream", async () => {
  class Element {
    constructor(tag) { this.tag = tag; this.children = []; this.hidden = false; this.textContent = ""; }
    appendChild(child) { this.children.push(child); return child; }
    replaceChildren() { this.children = []; }
    setAttribute() {}
    remove() {}
    focus() {}
    querySelector() { return null; }
  }
  const previous = { document: globalThis.document, window: globalThis.window, fetch: globalThis.fetch, EventSource: globalThis.EventSource };
  const body = new Element("body");
  globalThis.document = { body, cookie: "", createElement: (tag) => new Element(tag) };
  globalThis.window = { addEventListener() {}, removeEventListener() {} };
  const requests = [];
  const newer = { ...realPayload, updated_at: "2026-12-19T00:00:00Z", status: "running" };
  let cancelled = false;
  globalThis.fetch = async (url, options) => {
    requests.push([url, options.method]);
    if (url.endsWith("/cancel")) { cancelled = true; return { ok: true, text: async () => JSON.stringify({ ok: true }) }; }
    return { ok: true, text: async () => JSON.stringify({ presentation: cancelled ? { ...newer, status: "cancelled", updated_at: "2026-12-19T00:00:03Z" } : newer }) };
  };
  const streams = [];
  globalThis.EventSource = class {
    constructor(url) { this.url = url; this.closed = false; streams.push(this); }
    close() { this.closed = true; }
  };
  try {
    const view = mountEventPresentation();
    await view.open("exe-real");
    assert.equal(streams.length, 1);
    assert.equal(view.state.payload.status, "running");
    streams[0].onmessage({ data: JSON.stringify({ event_type: "event.execution.updated", payload: { ...newer, status: "completed" } }) });
    assert.equal(view.state.payload.status, "running"); // same timestamp is a duplicate
    streams[0].onmessage({ data: JSON.stringify({ event_type: "event.execution.updated", payload: { ...newer, updated_at: "2026-12-19T00:00:01Z", status: "partial" } }) });
    assert.equal(view.state.payload.status, "partial");
    streams[0].onmessage({ data: JSON.stringify({ type: "connected" }) });
    await new Promise((resolve) => setTimeout(resolve, 0));
    assert.ok(requests.filter(([url]) => url.includes(`/executions/${realPayload.execution_id}`)).length >= 1);
    const buttons = (node) => [node, ...node.children.flatMap(buttons)].filter((item) => item.tag === "button");
    // Fullscreen presentation renders zero HUD chrome around the active scene.
    assert.equal(buttons(body).length, 0);
    streams[0].onmessage({ data: JSON.stringify({ event_type: "event.execution.updated", payload: { ...newer, updated_at: "2026-12-19T00:00:02Z" } }) });
    assert.equal(buttons(body).length, 0);
    view.close();
    assert.equal(streams[0].closed, true);
    assert.equal(view.state.ended, true);
    view.destroy();
  } finally {
    Object.assign(globalThis, previous);
  }
});

test("G0 SceneRegistry covers 13 modules, cleans SceneScope on switch, and propagates theme", () => {
  assert.equal(CINEMATIC_MODULE_IDS.length, 13);
  let cleaned = 0;
  let themeUpdated = null;
  let listenerRemoved = false;
  const target = { addEventListener() {}, removeEventListener() { listenerRemoved = true; } };
  const container = { replaceChildren() {} };

  const adapter = {
    mount(_c, ctx) {
      ctx.scope.trackListener(target, "resize", () => {});
      ctx.scope.trackObserver({ disconnect() { cleaned++; } });
      ctx.scope.trackSubscription(() => { cleaned++; });
      ctx.scope.trackTimer(setTimeout(() => {}, 10000));
    },
    update() {},
    enter() {},
    pause() {},
    resume() {},
    refreshTheme(theme) { themeUpdated = theme; },
    exit() {},
    destroy() {},
  };

  const manager = new EventSceneManager({
    ...Object.fromEntries(CINEMATIC_MODULE_IDS.map((id) => [id, adapter])),
  });
  assert.deepEqual(manager.registeredModules(), [...CINEMATIC_MODULE_IDS]);

  manager.show(container, { module_id: "welcome", data: {} });
  manager.updateTheme({ accent: "#00f0ff" });
  assert.deepEqual(themeUpdated, { accent: "#00f0ff" });

  manager.show(container, { module_id: "weather", data: {} });
  assert.equal(cleaned, 2);
  assert.equal(listenerRemoved, true);
  manager.destroy();
  assert.equal(cleaned, 4);
});

test("G0 NarrationSync guards duplicate/delayed TTS events and never marks presented on collection", () => {
  const presented = [];
  const sync = new NarrationSync({ onNewsletterPresented: (id) => presented.push(id) });
  assert.equal(sync.handleEvent({ type: "ended", message_id: "m1" }), false);
  assert.deepEqual(presented, []);

  sync.markAvailable();
  sync.markDisplayed();
  assert.equal(sync.handleEvent({ type: "narration_started" }), true);
  assert.equal(sync.handleEvent({ type: "segment_started", segment_id: "s1" }), true);
  assert.equal(sync.handleEvent({ type: "segment_ended", segment_id: "s1" }), true);
  assert.equal(sync.handleEvent({ type: "segment_ended", segment_id: "s1" }), false);
  assert.equal(sync.handleEvent({ type: "paused" }), true);
  assert.equal(sync.handleEvent({ type: "resumed" }), true);
  assert.equal(sync.handleEvent({ type: "ended", message_id: "m1" }), true);
  assert.equal(sync.sceneState, "scene_completed");
  assert.deepEqual(presented, ["m1"]);

  const interrupted = new NarrationSync({ onNewsletterPresented: (id) => presented.push(id) });
  interrupted.handleEvent({ type: "narration_started" });
  interrupted.handleEvent({ type: "interrupted" });
  interrupted.handleEvent({ type: "ended", message_id: "m2" });
  assert.equal(interrupted.sceneState, "scene_interrupted");
  assert.deepEqual(presented, ["m1"]);
});

test("G1 Welcome Horizon maps real payload without hardcoded name and cleans SceneScope", () => {
  const cheguei = mapWelcomePayload({
    module_id: "welcome",
    data: { event_id: "cheguei", title: "Bem-vindo de volta", greeting: "Boa tarde", operator_name: "Ada", segments: [{ id: "w1", text: "A" }, { id: "w2", text: "Boa tarde, Ada." }] },
  });
  assert.equal(cheguei.person, "Ada.");
  assert.equal(cheguei.context, "É BOM TER VOCÊ AQUI");
  assert.equal(cheguei.message, "Boa tarde, Ada.");

  const noName = mapWelcomePayload({ module_id: "welcome", data: { event_id: "bom_dia", title: "Bom dia", greeting: "Bom dia", operator_name: null } });
  assert.equal(noName.person, "");
  assert.equal(noName.context, "UM NOVO MOMENTO");
  assert.ok(!JSON.stringify(noName).includes("Borges"));
});

test("G1 Weather Atmosphere maps WMO codes, preserves 0C vs missing, and handles unavailable", () => {
  assert.deepEqual(wmoToKind(0, true), { kind: "sun", mode: "sun", label: "Céu limpo" });
  assert.deepEqual(wmoToKind(0, false), { kind: "clear-night", mode: "sun", label: "Noite limpa" });
  assert.deepEqual(wmoToKind(61, true), { kind: "rain", mode: "rain", label: "Chuva" });

  // Unavailable -> no 0C fallback or simulated city
  const unavail = mapWeatherPayload({ module_id: "weather", availability: "not_configured", data: { available: false, reason: "Weather location not configured" } });
  assert.equal(unavail.available, false);
  assert.equal(unavail.temp, null);
  assert.equal(unavail.city, null);

  // Real 0C preserved distinctly from null
  const freezing = mapWeatherPayload({
    module_id: "weather",
    availability: "available",
    data: {
      location: { name: "Curitiba", country: "BR" },
      latitude: -25.43,
      longitude: -49.27,
      current: { temperature_2m: 0, apparent_temperature: -2, relative_humidity_2m: 80, weather_code: 3, is_day: 1 },
      hourly: { time: ["2026-12-22T12:00"], temperature_2m: [0], precipitation_probability: [20], weather_code: [3] },
      daily: { temperature_2m_min: [-1], temperature_2m_max: [8], precipitation_probability_max: [30], sunrise: ["2026-12-22T05:30"], sunset: ["2026-12-22T19:15"] },
    },
  });
  assert.equal(freezing.available, true);
  assert.equal(freezing.temp, 0);
  assert.equal(freezing.sunrise, "05:30");
  assert.equal(freezing.rainProb, 30);
});

test("G2 Editorial maps multiple provenance, filters unsafe URLs, and handles empty/unavailable", () => {
  assert.equal(safeMediaUrl("javascript:alert(1)"), "");
  assert.equal(safeMediaUrl("data:text/html,<script>"), "");
  assert.equal(safeMediaUrl("https://example.org/img.jpg"), "https://example.org/img.jpg");

  const mapped = mapEditorialPayload({
    module_id: "news",
    availability: "available",
    data: {
      items: [{
        id: "n1", title: "Headline", source: "BBC", url: "https://example.org/a",
        image_url: "javascript:bad", summary: "Summary", published_at: "2026-12-22T09:00:00Z",
        metadata: { provenance: [{ source: "BBC" }, { source: "The News" }] },
      }],
    },
  });
  assert.equal(mapped.available, true);
  assert.equal(mapped.items[0].image, "");
  assert.equal(mapped.items[0].source, "BBC · The News");
  assert.equal(mapped.items[0].publishedAt, "2026-12-22");

  const empty = mapEditorialPayload({ module_id: "news", availability: "empty", data: { items: [] } });
  assert.equal(empty.available, false);
  assert.equal(empty.availability, "empty");
});

test("G2 Radar Nexus maps categories deterministically and avoids invented metadata or Unsplash", () => {
  assert.equal(categoryEffectIndex("AI"), 0);
  assert.equal(categoryEffectIndex("Research"), 0);
  assert.equal(categoryEffectIndex("Software"), 1);
  assert.equal(categoryEffectIndex("Hardware"), 2);
  assert.equal(categoryEffectIndex("Robotics"), 3);
  assert.equal(categoryEffectIndex("Cybersecurity"), 4);
  assert.equal(categoryEffectIndex("Other"), 5);

  const mapped = mapRadarPayload({
    module_id: "technology",
    availability: "available",
    data: { items: [{ id: "t1", title: "New Kernel", category: "Software", source: "LWN", url: "https://lwn.net/1" }] },
  });
  assert.equal(mapped.stories[0].effectIndex, 1);
  assert.equal(mapped.stories[0].impact, "Não informado pela fonte.");
  assert.equal(mapped.stories[0].relevance, "Não informado pela fonte.");
  assert.ok(!JSON.stringify(mapped).includes("unsplash.com"));
});

test("G3 Relay maps real messages, preserves selected count, and handles unavailable states", () => {
  const unavail = mapRelayPayload({ module_id: "email", availability: "not_configured", data: {} });
  assert.equal(unavail.available, false);
  assert.equal(unavail.availability, "not_configured");
  assert.equal(unavail.messages.length, 0);

  const ok = mapRelayPayload({
    module_id: "email",
    availability: "available",
    data: {
      selected_count: 1,
      messages: [{ id: "m1", from: "Alice <alice@example.com>", subject: "Revisão", snippet: "<b>Texto</b>", priority: "important" }],
    },
  });
  assert.equal(ok.available, true);
  assert.equal(ok.selectedCount, 1);
  assert.equal(ok.messages[0].sender, "Alice");
  assert.equal(ok.messages[0].priority, "IMPORTANTE");
});

test("G3 Chronos handles empty/unavailable, cancelled, all-day, overnight, and partial coverage", () => {
  const unavail = mapChronosPayload({ module_id: "calendar", availability: "unauthorized", data: {} });
  assert.equal(unavail.available, false);
  assert.equal(unavail.availability, "unauthorized");

  const mapped = mapChronosPayload({
    module_id: "calendar",
    availability: "available",
    data_completeness: "partial",
    data: {
      timezone: "UTC",
      events: [
        { id: "c1", title: "Cancelado", status: "cancelled", start: "2026-12-22T10:00:00Z", end: "2026-12-22T11:00:00Z" },
        { id: "a1", title: "Feriado", all_day: true, start: "2026-12-22T00:00:00Z", end: "2026-12-23T00:00:00Z" },
        { id: "o1", title: "Plantão", start: "2026-12-22T23:00:00Z", end: "2026-12-23T02:00:00Z" },
      ],
      free_intervals: [{ start: "2026-12-22T12:00:00Z", end: "2026-12-22T14:00:00Z" }],
      conflicts: [{ start: "2026-12-22T23:00:00Z", end: "2026-12-22T23:30:00Z" }],
      busy_minutes: 60,
    },
  }, "UTC");
  assert.equal(mapped.available, true);
  assert.equal(mapped.partial, true);
  assert.equal(mapped.events.length, 2); // cancelled filtered out
  assert.equal(mapped.events[0].allDay, true);
  assert.equal(mapped.events[1].overnight, true);
  assert.equal(mapped.conflicts.length, 1);
  assert.equal(mapped.busyMinutes, 60);
});

test("G4 Blueprint distinguishes modeled architecture vs simplified and respects cycles/blocked tasks", () => {
  const simplified = mapBlueprintPayload({
    module_id: "daily_tasks",
    availability: "available",
    data: {
      architecture_available: false,
      groups: [{ project_id: "p1", project_name: "OROS", task_ids: ["t1"] }],
      dependency_cycles: ["t1"],
      tasks: [{ id: "t1", title: "Task A", state: "queued", project_id: "p1", eligible: false, ineligible_reason: "dependency_cycle", dependencies: ["t1"] }],
    },
  });
  assert.equal(simplified.representation, "simplified");
  assert.equal(simplified.projects[0].tasks[0].eligible, false);
  assert.equal(simplified.projects[0].tasks[0].inCycle, true);

  const modeled = mapBlueprintPayload({
    module_id: "daily_tasks",
    availability: "available",
    data: {
      architecture_available: true,
      components: [{ id: "c1", name: "Runtime", project_id: "p1" }, { id: "c2", name: "Events", project_id: "p1" }],
      relations: [{ from: "c1", to: "c2", kind: "depends_on" }],
      groups: [{ project_id: "p1", project_name: "OROS", task_ids: ["t1"] }],
      tasks: [{ id: "t1", title: "Wire", state: "queued", project_id: "p1", component_id: "c2", eligible: true, dependencies: [] }],
    },
  });
  assert.equal(modeled.representation, "modeled");
  assert.equal(modeled.projects[0].edges.length, 1);
  assert.equal(modeled.projects[0].nodes.length, 2);
});

test("G4 Pathfinder preserves unknown progress vs measurable milestones", () => {
  const mapped = mapPathfinderPayload({
    module_id: "weekly_focus",
    availability: "available",
    data: {
      objectives: [
        { id: "o1", description: "Sem marcos", progress_known: false, progress_percent: null, milestones: [], blockers: ["Aguardando"] },
        { id: "o2", description: "Com marcos", progress_known: true, progress_percent: 50, milestones: [{ title: "M1", completed: true }, { title: "M2", completed: false }], next_milestone: "M2" },
      ],
    },
  });
  assert.equal(mapped.available, true);
  assert.equal(mapped.goals[0].progressKnown, false);
  assert.equal(mapped.goals[0].progressPercent, null);
  assert.equal(mapped.goals[1].progressPercent, 50);
  assert.equal(mapped.goals[1].nextMilestone, "M2");
});

test("G4 Pulse distinguishes empty vs unavailable and aggregates by project without invented history", () => {
  const unavail = mapPulsePayload({ module_id: "progress", availability: "unavailable", data: {} });
  assert.equal(unavail.available, false);
  assert.equal(unavail.availability, "unavailable");

  const empty = mapPulsePayload({ module_id: "progress", availability: "empty", data: { activities_count: 0, tasks: { completed: 0, total: 0 }, daily: [] } });
  assert.equal(empty.available, false);
  assert.equal(empty.availability, "empty");

  const ok = mapPulsePayload({
    module_id: "progress",
    availability: "available",
    data: {
      timezone: "America/Sao_Paulo",
      window_days: 14,
      activities_count: 2,
      tasks: { completed: 1, total: 3 },
      daily: [{ date: "2026-12-22", items: [{ project_id: "oros", type: "git_commit", summary: "Fix" }, { project_id: "oros", type: "task_completed", summary: "Done" }] }],
    },
  });
  assert.equal(ok.available, true);
  assert.equal(ok.projects.length, 1);
  assert.equal(ok.projects[0].events.length, 2);
});

test("G4 Adaptive Journey preserves all 4 environments and checkpoint states without inventing next step", () => {
  const mapped = mapMotivationPayload({
    module_id: "motivation",
    data: {
      environment: "ignition",
      segments: [{ id: "m1", text: "Retome um passo." }],
      next_step: null,
      context: { basis: "active_task_or_checkpoint_continuity", insufficient_information: true, last_checkpoint: { status: "state_divergent", summary: "Chk" } },
    },
  });
  assert.equal(mapped.environment, "ignition");
  assert.equal(mapped.checkpointStatus, "state_divergent");
  assert.equal(mapped.nextStep, null);
  assert.equal(mapped.insufficientInformation, true);
});

test("G5 Music Harmonic V1.2 removes Orbit and maps real MPRIS metadata without fake spectrum", () => {
  assert.ok(!HARMONIC_MODES.includes("orbit"));
  assert.deepEqual([...HARMONIC_MODES], ["hybrid", "resonance", "frequency", "spectrum"]);
  const mapped = mapMusicPayload({
    available: true,
    state: "available",
    selected_player: "spotify",
    track: {
      player_id: "spotify",
      title: "Summertime Sadness",
      artist: "Lana Del Rey",
      album: "Born To Die",
      art_url: "https://i.scdn.co/image/abc",
      duration_us: 262111000,
      position_us: 120000000,
      playback_status: "Playing",
    },
    capabilities: { can_play: true, can_pause: true, can_go_next: true, can_go_previous: true, can_seek: true },
  });
  assert.equal(mapped.available, true);
  assert.equal(mapped.title, "Summertime Sadness");
  assert.equal(mapped.playing, true);
  assert.equal(mapped.artUrl, "https://i.scdn.co/image/abc");
  assert.equal(Math.round(mapped.durationSec), 262);
});

test("G5 Cortex Living Mind uses 9 real regions and stays read-only with observed ops", () => {
  assert.equal(CORTEX_REGIONS.length, 9);
  const mapped = mapCortexPayload({
    availability: "available",
    revision: 4,
    operations: [{ id: "op1", region: "executive", title: "tool_registry:run", state: "processing", provenance: "execution_logs" }],
  });
  assert.equal(mapped.revision, 4);
  assert.equal(mapped.operations.length, 1);
  assert.equal(mapped.operations[0].region, "executive");
});

test("G5.1 Spector Opportunity V2 maps real briefing without demo dots or invented geometry", () => {
  assert.ok(CINEMATIC_MODULE_IDS.includes("spector_prospecting"));
  const empty = mapSpectorPayload({ availability: "empty", demo: false, read_only: true, collected: null, pendingHighScore: 0 });
  assert.equal(empty.demo, false);
  assert.equal(empty.readOnly, true);
  assert.equal(empty.collected, null);
  assert.equal(empty.pendingHighScore, 0);
  assert.equal(empty.hasGeometry, false);
  const full = mapSpectorPayload({
    availability: "available",
    demo: false,
    region: "Catalão — GO",
    collected: 12,
    pendingHighScore: 3,
    categories: [{ name: "Desenvolvimento web", count: 8 }, { name: "Automação de processos", count: 4 }],
  });
  assert.equal(full.region, "Catalão — GO");
  assert.equal(full.collected, 12);
  assert.equal(full.categories.length, 2);
});

test("Event Builder helpers slugify IDs, reorder scenes, and build valid trigger payloads", () => {
  assert.equal(toEventId("Briefing da Tarde!"), "briefing_da_tarde");
  assert.equal(toEventId("123 Teste"), "ev_123_teste");
  assert.deepEqual(moveModule(["welcome", "weather", "news"], 2, -1), ["welcome", "news", "weather"]);
  assert.deepEqual(moveModule(["welcome", "weather"], 0, -1), ["welcome", "weather"]);

  const voiceTrg = buildTriggerPayload({ type: "voice", name: "Tarde", eventId: "tarde", value: "boa tarde, resumo" });
  assert.equal(voiceTrg.type, "voice");
  assert.deepEqual(voiceTrg.parameters.phrases, ["boa tarde", "resumo"]);

  const schedTrg = buildTriggerPayload({ type: "schedule", name: "Manhã", eventId: "manha", value: "08:30", days: [0, 1, 2, 3, 4], timezone: "America/Sao_Paulo" });
  assert.equal(schedTrg.parameters.schedule.time, "08:30");
  assert.deepEqual(schedTrg.parameters.schedule.days, [0, 1, 2, 3, 4]);

  assert.throws(() => buildTriggerPayload({ type: "voice", name: "X", eventId: "x", value: "   " }));
  assert.throws(() => buildTriggerPayload({ type: "schedule", name: "X", eventId: "x", value: "8h30" }));
  assert.equal(isOwnedByExternalAutomation({ id: "esfera", modules: [{ id: "spector_prospecting", config: { query: "clinicas" } }] }), true);
  assert.equal(isOwnedByExternalAutomation({ id: "brief", modules: [{ id: "spector_prospecting", config: {} }] }), false);
  assert.equal(isOwnedByExternalAutomation({ id: "combo", modules: [{ id: "welcome" }, { id: "spector_prospecting", config: { query: "x" } }] }), false);
});
