import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import { PresentationController, SceneIndicator, renderEventScene, mountEventPresentation } from "../../frontend/js/event-presentation.js";
import { EventSceneManager } from "../../frontend/js/event-scene-manager.js";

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
    // A terminal snapshot hides cancellation; a running update restores it.
    assert.equal(buttons(body).some((item) => item.textContent === "Cancelar coleta"), false);
    streams[0].onmessage({ data: JSON.stringify({ event_type: "event.execution.updated", payload: { ...newer, updated_at: "2026-12-19T00:00:02Z" } }) });
    await buttons(body).find((item) => item.textContent === "Cancelar coleta").onclick();
    assert.ok(requests.some(([url, method]) => url.endsWith("/cancel") && method === "POST"));
    assert.equal(view.state.payload.status, "cancelled");
    view.close();
    assert.equal(streams[0].closed, true);
    assert.equal(view.state.ended, true);
    view.destroy();
  } finally {
    Object.assign(globalThis, previous);
  }
});
