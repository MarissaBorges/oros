/* Module 09: Memory & Context (Real /api/status + /api/vault/notes + /api/chat/history + Local Learned Memory) */

import { apiGet, apiPost } from "../api-client.js";

export function render(container, { store, shell, esc }) {
  let filter = "ALL";
  let query = "";
  let selectedId = store.state.memories[0]?.id || null;
  let showAddForm = false;
  let personalityInstructions = "";
  let personalitySaveError = "";
  let stats = { sources: 0, vaultNotes: store.state.notes.length, conversations: store.state.threads.length };
  let unmounted = false;

  async function syncMemorySources() {
    try {
      const [statusRes, notesRes, histRes, memRes] = await Promise.allSettled([
        apiGet("/api/status"),
        apiGet("/api/vault/notes"),
        apiGet("/api/chat/history"),
        apiGet("/api/memory/learnings"),
      ]);
      if (unmounted) return;
      if (statusRes.status === "fulfilled") stats.sources = statusRes.value?.source_count ?? stats.sources;
      if (notesRes.status === "fulfilled" && Array.isArray(notesRes.value?.notes)) {
        stats.vaultNotes = notesRes.value.notes.length;
      }
      if (histRes.status === "fulfilled" && Array.isArray(histRes.value?.conversations)) {
        stats.conversations = histRes.value.conversations.length;
      }
      if (memRes.status === "fulfilled" && Array.isArray(memRes.value?.learnings)) {
        const remoteIds = new Set(memRes.value.learnings.map((l) => `db-${l.slug}`));
        const mapped = memRes.value.learnings.map((l) => ({
          id: `db-${l.slug}`,
          slug: l.slug,
          tier: l.tags || "CURTO PRAZO",
          kind: "APRENDIZADO",
          confidence: 96,
          title: l.topic,
          body: l.content || "",
          source: l.file_path || "learned-memory.sqlite3",
          pinned: false,
        }));
        const localOnly = store.state.memories.filter((m) => !remoteIds.has(m.id));
        store.state.memories = [...mapped, ...localOnly];
      }
      draw();
    } catch {
      // keep local counts offline
    }
  }

  function draw() {
    const memories = store.state.memories;
    const filtered = memories.filter((m) => {
      const okFilter = filter === "ALL" || m.tier === filter;
      const q = query.trim().toLowerCase();
      const okQ = !q || m.title.toLowerCase().includes(q) || m.body.toLowerCase().includes(q) || m.kind.toLowerCase().includes(q);
      return okFilter && okQ;
    });
    const selected = memories.find((m) => m.id === selectedId) || filtered[0] || memories[0];
    if (selected) selectedId = selected.id;

    container.innerHTML = `
      <section class="panel" aria-labelledby="mem-personality-title">
        <header class="panel-head">
          <div>
            <span class="kicker">INSTRUÇÕES PESSOAIS · PERSISTENTES</span>
            <h2 id="mem-personality-title" class="panel-title">Como o O.R.O.S. deve se comunicar</h2>
            <p class="panel-sub">Ex.: “Use humor seco e piadas curtas quando o assunto permitir.”</p>
          </div>
          <button type="button" id="mem-personality-save" class="btn btn-primary btn-sm">Salvar instruções</button>
        </header>
        <textarea id="mem-personality-instructions" class="field" rows="3" maxlength="1000" placeholder="Descreva o tom e o estilo que prefere, até 1000 caracteres...">${esc(personalityInstructions)}</textarea>
        <span class="mono" style="font-size:10px;color:${personalitySaveError ? "var(--state-danger)" : "var(--text-muted)"};" aria-live="polite">${esc(personalitySaveError || `${personalityInstructions.length}/1000 caracteres · Preferências respeitam instruções de segurança e situações delicadas.`)}</span>
      </section>

      <section class="grid-12">
        <div class="panel col-span-4">
          <span class="kicker">CONVERSAS PERSISTIDAS</span>
          <strong class="kpi-value tabular">${stats.conversations} threads</strong>
          <span style="font-size:var(--text-xs);color:var(--text-soft);">data/chat-history.sqlite3</span>
        </div>
        <div class="panel col-span-4">
          <span class="kicker">NOTAS NO VAULT</span>
          <strong class="kpi-value tabular">${stats.vaultNotes} notas</strong>
          <span style="font-size:var(--text-xs);color:var(--text-soft);">Obsidian Vault indexado</span>
        </div>
        <div class="panel col-span-4">
          <span class="kicker">FONTES RAG / FTS5</span>
          <strong class="kpi-value tabular">${stats.sources} fontes</strong>
          <span style="font-size:var(--text-xs);color:var(--text-soft);">Base local semântica</span>
        </div>
      </section>

      <div class="module-toolbar">
        <div class="chip-row">
          ${["ALL", "Semântica", "Episódica", "Trabalho"]
            .map((t) => `<button type="button" class="chip ${filter === t ? "active" : ""}" data-mem-tier="${t}">${t === "ALL" ? `Todas (${memories.length})` : t}</button>`)
            .join("")}
        </div>
        <div class="chip-row">
          <input id="mem-search" class="field" style="width:220px;" placeholder="Buscar memórias..." value="${esc(query)}">
          <button type="button" id="mem-add-toggle" class="btn btn-primary btn-sm">+ Registrar Memória</button>
        </div>
      </div>

      ${
        showAddForm
          ? `<form id="mem-add-form" class="inline-drawer-form">
              <div class="panel-head">
                <strong style="font-size:var(--text-sm);">Salvar Aprendizado (Local + Vault)</strong>
                <button type="button" id="mem-add-cancel" class="btn btn-sm btn-ghost">Cancelar</button>
              </div>
              <div style="display:grid;grid-template-columns:2fr 1fr;gap:10px;">
                <input id="mem-new-title" class="field" placeholder="Título do fato ou preferência..." required>
                <select id="mem-new-tier" class="field">
                  <option value="Semântica">Semântica</option>
                  <option value="Episódica">Episódica</option>
                  <option value="Trabalho">Trabalho</option>
                </select>
              </div>
              <textarea id="mem-new-body" class="field" rows="3" placeholder="Conteúdo consolidado para futuras consultas..." required></textarea>
              <div style="display:flex;justify-content:flex-end;">
                <button type="submit" class="btn btn-primary btn-sm">Persistir Memória</button>
              </div>
            </form>`
          : ""
      }

      <div class="master-detail">
        <section class="cards-2col">
          ${filtered
            .map(
              (m) => `
            <article data-mem-id="${esc(m.id)}" tabindex="0" class="panel panel-selectable ${selected?.id === m.id ? "selected" : ""}">
              <div class="panel-head">
                <span class="badge badge-accent">${esc(m.kind)}</span>
                <span class="mono" style="font-size:10px;color:var(--text-muted);">${m.confidence}% CONF.</span>
              </div>
              <h2 class="panel-title">${esc(m.title)}</h2>
              <p style="margin:0;font-size:var(--text-xs);color:var(--text-soft);">${esc(m.body)}</p>
              <div class="module-toolbar" style="margin-top:auto;">
                <span class="mono" style="font-size:10px;color:var(--text-muted);">${esc(m.tier)}</span>
                ${m.pinned ? `<span class="badge badge-success">FIXADA</span>` : ""}
              </div>
            </article>`
            )
            .join("")}
        </section>

        ${
          selected
            ? `<aside class="panel corner-tick sticky-inspector">
                <span class="kicker">MEMORY INSPECTOR · ${esc(selected.tier)}</span>
                <h2 class="panel-title" style="font-size:var(--text-lg);">${esc(selected.title)}</h2>
                <div class="chip-row">
                  <span class="badge badge-accent">${esc(selected.kind)}</span>
                  <span class="badge">${esc(selected.source)}</span>
                </div>
                <p class="prose-block" style="margin:0;font-size:var(--text-sm);color:var(--text-soft);">${esc(selected.body)}</p>
                <div class="module-toolbar" style="padding-top:8px;border-top:1px solid var(--border);">
                  <button type="button" id="mem-pin-btn" class="btn btn-sm">${selected.pinned ? "Desafixar" : "Fixar no Contexto"}</button>
                  <button type="button" id="mem-consolidate-btn" class="btn btn-sm btn-primary">Consolidar no Vault</button>
                </div>
              </aside>`
            : ""
        }
      </div>
    `;

    container.querySelectorAll("[data-mem-tier]").forEach((btn) => {
      btn.addEventListener("click", () => { filter = btn.getAttribute("data-mem-tier"); draw(); });
    });
    container.querySelector("#mem-search")?.addEventListener("input", (e) => {
      query = e.target.value;
      draw();
      const inp = container.querySelector("#mem-search");
      inp?.focus();
      inp?.setSelectionRange(query.length, query.length);
    });
    container.querySelector("#mem-add-toggle")?.addEventListener("click", () => { showAddForm = !showAddForm; draw(); });
    container.querySelector("#mem-personality-save")?.addEventListener("click", async (event) => {
      const button = event.currentTarget;
      const custom_instructions = container.querySelector("#mem-personality-instructions")?.value || "";
      button.disabled = true;
      button.textContent = "Salvando...";
      personalityInstructions = custom_instructions;
      personalitySaveError = "";
      try {
        const result = await apiPost("/api/personality/config", { custom_instructions });
        personalityInstructions = result.custom_instructions || "";
        shell.notifyUser("Instruções salvas", "O estilo de comunicação foi atualizado para as próximas respostas.", "success");
      } catch (error) {
        personalitySaveError = error.message || "Não foi possível salvar as instruções.";
      }
      draw();
    });
    container.querySelector("#mem-add-cancel")?.addEventListener("click", () => { showAddForm = false; draw(); });
    container.querySelector("#mem-add-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const title = container.querySelector("#mem-new-title").value.trim();
      const tier = container.querySelector("#mem-new-tier").value;
      const body = container.querySelector("#mem-new-body").value.trim();
      if (!title || !body) return;
      let id = "m-" + Date.now();
      let source = "save_learning (local)";
      let slug = null;
      try {
        const saved = await apiPost("/api/memory/learnings", { topic: title, content: body, tags: tier });
        if (saved?.ok && saved.slug) {
          slug = saved.slug;
          id = `db-${saved.slug}`;
          source = saved.file_path || "learned-memory.sqlite3";
        }
      } catch {
        // offline fallback keeps local item
      }
      store.state.memories.unshift({ id, slug, tier, kind: "APRENDIZADO", confidence: 96, title, body, source, pinned: false });
      selectedId = id;
      showAddForm = false;
      store.emitEvent("MEMORY", "memory.learned", { title, tier }, 5.1);
      store.save();
      draw();
    });

    container.querySelectorAll("[data-mem-id]").forEach((card) => {
      card.addEventListener("click", () => { selectedId = card.getAttribute("data-mem-id"); draw(); });
    });

    container.querySelector("#mem-pin-btn")?.addEventListener("click", () => {
      if (!selected) return;
      selected.pinned = !selected.pinned;
      store.save();
      draw();
    });

    container.querySelector("#mem-consolidate-btn")?.addEventListener("click", async () => {
      if (!selected) return;
      const slug = selected.title.replace(/[^a-zA-Z0-9]+/g, "-").slice(0, 28);
      const path = `00 Entrada/Memoria-${slug}.md`;
      const content = `# ${selected.title}\n\n${selected.body}\n\nOrigem: \`${selected.source}\`\n`;
      try {
        await apiPost("/api/vault/note", { path, content, overwrite: true });
        shell.notifyUser("Consolidado no Vault", `Nota ${path} salva no Obsidian Vault.`, "success");
      } catch (err) {
        shell.notifyUser({ title: "Falha ao consolidar", detail: err.message, module: "Memory", level: "warning" });
      }
      store.emitEvent("VAULT", "memory.consolidated_to_vault", { title: selected.title }, 4.6);
    });
  }

  draw();
  syncMemorySources();
  apiGet("/api/personality/config")
    .then((result) => {
      if (unmounted) return;
      personalityInstructions = result.custom_instructions || "";
      draw();
    })
    .catch(() => {
      if (unmounted) return;
      personalitySaveError = "Configuração de personalidade indisponível.";
      draw();
    });
  return () => {
    unmounted = true;
  };
}
