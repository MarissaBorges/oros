import assert from "node:assert/strict";
import { test } from "node:test";
import { initRemoteVoiceController } from "../../frontend/js/remote-voice.js";

test("remote voice sends a recorded turn and returns to idle after playback", async () => {
  const original = Object.fromEntries(["window", "navigator", "MediaRecorder", "fetch", "Audio", "URL", "CustomEvent", "requestAnimationFrame", "cancelAnimationFrame"].map((key) => [key, globalThis[key]]));
  const navigatorDescriptor = Object.getOwnPropertyDescriptor(globalThis, "navigator");
  const levels = [];
  const phases = [];
  let recorder;
  let audio;
  let stopped = false;
  let frame;
  globalThis.requestAnimationFrame = (callback) => { frame = callback; return 1; };
  globalThis.cancelAnimationFrame = () => { frame = null; };
  globalThis.window = {
    dispatchEvent: (event) => levels.push(event.detail),
    AudioContext: class {
      createMediaStreamSource() { return { connect() {}, disconnect() {} }; }
      createAnalyser() { return { fftSize: 1024, disconnect() {}, getByteTimeDomainData(samples) { samples.fill(128); samples[0] = 220; } }; }
      close() { return Promise.resolve(); }
    },
  };
  Object.defineProperty(globalThis, "navigator", { configurable: true, value: { mediaDevices: { getUserMedia: async () => ({ getTracks: () => [{ stop: () => { stopped = true; } }] }) } } });
  globalThis.CustomEvent = class { constructor(type, options) { this.type = type; this.detail = options.detail; } };
  globalThis.MediaRecorder = class {
    static isTypeSupported() { return true; }
    constructor() { recorder = this; this.mimeType = "audio/webm"; }
    start() {}
    stop() {
      this.ondataavailable?.({ data: new Blob(["speech".repeat(100)]) });
      this.onstop?.();
    }
  };
  globalThis.URL = { createObjectURL: () => "blob:test", revokeObjectURL() {} };
  globalThis.Audio = class {
    constructor() { audio = this; }
    play() { return Promise.resolve(); }
    pause() {}
  };
  globalThis.fetch = async (url) => {
    if (url.endsWith("/session")) return { ok: true, json: async () => ({ session_id: "s1", conversation_id: 7 }) };
    if (url.endsWith("/turn")) return { ok: true, json: async () => ({ transcript: "Olá", answer: "Resposta" }) };
    if (url.endsWith("/speak")) return { ok: true, blob: async () => new Blob(["audio"]) };
    throw new Error(url);
  };
  const controller = initRemoteVoiceController({ lifeState: { set: (state) => phases.push(state) } });
  const events = [];
  controller.subscribe((event) => events.push(event));
  try {
    await controller.start();
    assert.equal(controller.getStatus().phase, "recording");
    frame();
    assert.ok(levels.some((event) => event.source === "input" && event.level > 0));
    controller.stop();
    await new Promise((resolve) => setImmediate(resolve));
    assert.equal(controller.getStatus().phase, "speaking");
    assert.equal(events.find((event) => event.type === "reply")?.answer, "Resposta");
    audio.onended();
    assert.equal(controller.getStatus().phase, "idle");
    assert.equal(stopped, true);
    assert.deepEqual(phases, ["idle", "listening", "thinking", "communicating", "idle"]);
    assert.deepEqual(levels.at(-1), { source: "input", level: 0 });
  } finally {
    await controller.end();
    for (const [key, value] of Object.entries(original)) {
      if (key === "navigator") { if (navigatorDescriptor) Object.defineProperty(globalThis, key, navigatorDescriptor); else delete globalThis[key]; continue; }
      if (value === undefined) delete globalThis[key]; else globalThis[key] = value;
    }
  }
});
