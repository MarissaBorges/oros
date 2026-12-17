/* Shared state of the always-on microphone, available on every screen. */

const WAKE_LIFE_STATES = {
  warming: "thinking",
  listening: "listening",
  hearing: "listening",
  recognizing: "listening",
  activated: "attention",
  processing: "thinking",
  synthesizing: "thinking",
  speaking: "communicating",
  error: "error",
};

export function initGlobalWakeController({ lifeState, rtVoice }) {
  const listeners = new Set();
  let lastWakeState = null;
  let lastMappedState = null;
  let request = null;

  async function sync() {
    if (request) return;
    const controller = new AbortController();
    request = controller;
    try {
      const response = await fetch("/api/voice/wake/status", {
        signal: controller.signal,
        cache: "no-store",
      });
      if (!response.ok || controller.signal.aborted) return;
      const status = await response.json();
      if (controller.signal.aborted) return;
      const wakeState = status.running ? status.state : "stopped";
      const mapped = WAKE_LIFE_STATES[wakeState] || null;
      const realtimeActive = Boolean(rtVoice?.getStatus?.()?.active);

      if (realtimeActive) {
        lastWakeState = null;
        lastMappedState = null;
      } else if (mapped) {
        // Restore the global state if another UI action briefly set idle.
        if (wakeState !== lastWakeState || lifeState.getState() === "idle") {
          lifeState.set(mapped, {
            source: "WAKE",
            reason: `Escuta global: ${wakeState}`,
            silentEvent: true,
          });
        }
        lastWakeState = wakeState;
        lastMappedState = mapped;
      } else {
        if (lastMappedState && lifeState.getState() === lastMappedState) {
          lifeState.set("idle", { source: "WAKE", silentEvent: true });
        }
        lastWakeState = wakeState;
        lastMappedState = null;
      }

      listeners.forEach((fn) => fn(status, wakeState, realtimeActive));
    } catch (error) {
      if (error?.name !== "AbortError") console.warn("[OROS] Estado da escuta global indisponível", error);
    } finally {
      if (request === controller) request = null;
    }
  }

  sync();
  const timer = setInterval(sync, 100);
  return {
    subscribe(fn) {
      listeners.add(fn);
      return () => listeners.delete(fn);
    },
    destroy() {
      clearInterval(timer);
      request?.abort();
      listeners.clear();
    },
  };
}
