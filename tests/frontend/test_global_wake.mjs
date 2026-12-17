import assert from "node:assert/strict";
import { test } from "node:test";
import { initGlobalWakeController } from "../../frontend/js/global-wake.js";

test("global wake status follows the daemon and recovers from an idle UI update", async () => {
  const originalFetch = globalThis.fetch;
  const originalSetInterval = globalThis.setInterval;
  const originalClearInterval = globalThis.clearInterval;
  let tick;
  let current = "idle";
  let realtimeActive = false;
  let wake = { running: true, state: "listening" };
  const transitions = [];
  globalThis.fetch = async () => ({ ok: true, json: async () => wake });
  globalThis.setInterval = (fn) => { tick = fn; return 1; };
  globalThis.clearInterval = () => {};
  const lifeState = {
    getState: () => current,
    set: (state) => { current = state; transitions.push(state); },
  };
  const controller = initGlobalWakeController({
    lifeState,
    rtVoice: { getStatus: () => ({ active: realtimeActive }) },
  });
  const flush = async () => { await new Promise((resolve) => setImmediate(resolve)); };

  try {
    await flush();
    assert.equal(current, "listening");
    wake = { running: true, state: "recognizing" };
    await tick();
    assert.equal(current, "listening");
    wake = { running: true, state: "processing" };
    await tick();
    assert.equal(current, "thinking");
    wake = { running: true, state: "speaking" };
    await tick();
    assert.equal(current, "communicating");
    wake = { running: true, state: "listening" };
    await tick();
    current = "idle";
    await tick();
    assert.equal(current, "listening");

    realtimeActive = true;
    current = "speaking";
    await tick();
    assert.equal(current, "speaking");
    realtimeActive = false;
    await tick();
    assert.equal(current, "listening");
    wake = { running: false, state: "stopped" };
    await tick();
    assert.equal(current, "idle");
    assert.deepEqual(transitions, ["listening", "listening", "thinking", "communicating", "listening", "listening", "listening", "idle"]);
  } finally {
    controller.destroy();
    globalThis.fetch = originalFetch;
    globalThis.setInterval = originalSetInterval;
    globalThis.clearInterval = originalClearInterval;
  }
});
