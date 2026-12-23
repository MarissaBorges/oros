/** Shared lifecycle and Scene Registry for event scenes; modules own only their own container. */

export const CINEMATIC_MODULE_IDS = Object.freeze([
  "welcome",
  "weather",
  "news",
  "technology",
  "email",
  "calendar",
  "daily_tasks",
  "weekly_focus",
  "progress",
  "motivation",
  "music",
  "cortex",
  "spector_prospecting",
]);

export class SceneScope {
  constructor() {
    this._rafs = new Set();
    this._timers = new Set();
    this._listeners = [];
    this._observers = new Set();
    this._subscriptions = new Set();
    this._canvases = new Set();
  }

  trackRaf(id) { if (id != null) this._rafs.add(id); return id; }
  trackTimer(id) { if (id != null) this._timers.add(id); return id; }
  trackListener(target, type, fn, options) {
    target?.addEventListener?.(type, fn, options);
    this._listeners.push({ target, type, fn, options });
  }
  trackObserver(observer) { if (observer) this._observers.add(observer); return observer; }
  trackSubscription(unsub) { if (unsub) this._subscriptions.add(unsub); return unsub; }
  trackCanvas(canvas) { if (canvas) this._canvases.add(canvas); return canvas; }

  cleanup() {
    for (const id of this._rafs) typeof cancelAnimationFrame === "function" && cancelAnimationFrame(id);
    this._rafs.clear();
    for (const id of this._timers) {
      if (typeof clearTimeout === "function") clearTimeout(id);
      if (typeof clearInterval === "function") clearInterval(id);
    }
    this._timers.clear();
    for (const { target, type, fn, options } of this._listeners) {
      target?.removeEventListener?.(type, fn, options);
    }
    this._listeners.length = 0;
    for (const obs of this._observers) obs?.disconnect?.();
    this._observers.clear();
    for (const sub of this._subscriptions) {
      if (typeof sub === "function") sub();
      else sub?.close?.() ?? sub?.unsubscribe?.();
    }
    this._subscriptions.clear();
    for (const canvas of this._canvases) {
      try { canvas.width = 0; canvas.height = 0; } catch {}
    }
    this._canvases.clear();
  }
}

export class EventSceneManager {
  constructor(registry = {}) {
    this.registry = new Map(Object.entries(registry));
    this.active = null;
    this.paused = false;
  }

  register(id, module) { this.registry.set(id, module); }
  registeredModules() { return [...this.registry.keys()]; }

  show(container, scene, context = {}) {
    if (!scene) { this.exit(); return; }
    const id = scene.module_id || scene.type;
    if (this.active?.id !== id || this.active.container !== container) {
      this.exit();
      const module = this.registry.get(id) || this.registry.get("*");
      if (!module) return;
      const scope = new SceneScope();
      this.active = { id, container, module, scope };
      module.mount(container, { ...context, scene, scope });
      module.enter?.(context.transition || {});
      if (this.paused) module.pause?.();
      return;
    }
    this.active.module.update?.(scene, { ...context, scope: this.active.scope });
    if (this.paused) this.active.module.pause?.();
  }

  updateTheme(theme) {
    const mod = this.active?.module;
    if (!mod) return;
    if (typeof mod.refreshTheme === "function") mod.refreshTheme(theme);
    else mod.updateTheme?.(theme);
  }
  pause() { if (!this.paused) { this.paused = true; this.active?.module.pause?.(); } }
  resume() { if (this.paused) { this.paused = false; this.active?.module.resume?.(); } }

  exit(transition = {}) {
    if (!this.active) return;
    const { module, container, scope } = this.active;
    try { module.exit?.(transition); } finally {
      try { module.destroy?.(); } finally {
        scope.cleanup();
        container?.replaceChildren?.();
        this.active = null;
      }
    }
  }

  destroy() { this.exit(); this.registry.clear(); }
}
