import test from "node:test";
import assert from "node:assert/strict";

globalThis.localStorage = { getItem: () => null, setItem() {}, removeItem() {} };
globalThis.window = { addEventListener() {} };
const { store } = await import("../../frontend/js/store.js");

test("dashboard operatorName is synced through existing backend preferences", () => {
  store.state.dashboardConfig.operatorName = "Ada";
  assert.equal(store._buildBackendPrefsPayload().operatorName, "Ada");
  store.state.dashboardConfig.operatorName = "";
  store._mergeBackendPrefs({ operatorName: "Ada" });
  assert.equal(store.state.dashboardConfig.operatorName, "Ada");
});

test("existing local operatorName is sent after preferences hydrate", async () => {
  store.state.dashboardConfig.operatorName = "Ada";
  const originalFetch = globalThis.fetch;
  const originalSync = store._schedulePrefsSync;
  let synced = 0;
  globalThis.fetch = async () => ({ ok: true, json: async () => ({ preferences: { operatorName: "" } }) });
  store._schedulePrefsSync = () => { synced += 1; };
  try {
    await store.hydratePreferencesFromBackend();
    assert.equal(synced, 1);
    assert.equal(store._buildBackendPrefsPayload().operatorName, "Ada");
  } finally {
    globalThis.fetch = originalFetch;
    store._schedulePrefsSync = originalSync;
  }
});
