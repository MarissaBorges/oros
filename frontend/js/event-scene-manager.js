/** Shared lifecycle for event scenes; modules own only their own container. */
export class EventSceneManager {
  constructor(registry = {}) {
    this.registry = new Map(Object.entries(registry));
    this.active = null;
    this.paused = false;
  }

  register(id, module) { this.registry.set(id, module); }

  show(container, scene, context = {}) {
    if (!scene) { this.exit(); return; }
    const id = scene.module_id || scene.type;
    if (this.active?.id !== id || this.active.container !== container) {
      this.exit();
      const module = this.registry.get(id) || this.registry.get("*");
      if (!module) return;
      this.active = { id, container, module };
      module.mount(container, { ...context, scene });
      module.enter(context.transition || {});
      if (this.paused) module.pause();
      return;
    }
    this.active.module.update(scene, context);
    if (this.paused) this.active.module.pause();
  }

  updateTheme(theme) { this.active?.module.updateTheme?.(theme); }
  pause() { if (!this.paused) { this.paused = true; this.active?.module.pause(); } }
  resume() { if (this.paused) { this.paused = false; this.active?.module.resume(); } }

  exit(transition = {}) {
    if (!this.active) return;
    const { module, container } = this.active;
    module.exit(transition);
    module.destroy();
    container.replaceChildren();
    this.active = null;
  }

  destroy() { this.exit(); this.registry.clear(); }
}
