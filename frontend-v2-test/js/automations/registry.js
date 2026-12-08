/* O.R.O.S. Automation Registry — Registra módulos oficiais (Spector + O.R.O.S. nativos) e fluxos locais */

import { validateAutomationPlugin } from "./contract.js";
import { createSpectorPlugin } from "./plugins/spector.js";
import { createBuiltinOrosPlugins } from "./plugins/builtin-oros.js";

export function createAutomationRegistry({ store, lifeState, shell } = {}) {
  const plugins = new Map();

  function register(plugin) {
    validateAutomationPlugin(plugin);
    plugins.set(plugin.id, plugin);
    return plugin;
  }

  // 1. Spector em destaque como primeira automação oficial
  register(createSpectorPlugin({ store, lifeState, shell }));

  // 2. Módulos nativos já existentes no O.R.O.S.
  for (const builtin of createBuiltinOrosPlugins({ store, lifeState, shell })) {
    register(builtin);
  }

  return {
    register,
    listPlugins() {
      return Array.from(plugins.values());
    },
    getPlugin(id) {
      return plugins.get(id) || null;
    },
  };
}
