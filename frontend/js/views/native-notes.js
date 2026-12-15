/* Native Knowledge notes backed by the shared PostgreSQL Core. */

import { apiGet, apiPost, apiPut } from "../api-client.js";

export function render(container, { esc }) {
  let notes = [];
  let selected = null;
  let draftContent = "";
  let query = "";
  let message = "";
  let unavailable = false;
  let disposed = false;

  const endpoint = "/api/knowledge/native-notes";

  function draw() {
    if (disposed) return;
    container.innerHTML = `
      <div class="module-toolbar">
        <div class="chip-row"><a class="btn btn-sm" href="#knowledge">Vault</a><a class="btn btn-sm" href="#library">Library</a></div>
        <div class="chip-row"><input id="native-search" class="field" type="search" placeholder="Buscar notas" value="${esc(query)}"><button id="native-new" class="btn btn-sm btn-primary" type="button">Nova nota</button></div>
      </div>
      ${message ? `<p class="badge ${unavailable ? "badge-warning" : ""}" role="status">${esc(message)}</p>` : ""}
      <div class="master-detail">
        <aside class="panel" aria-label="Notas nativas">
          <div class="panel-head"><h2 class="panel-title">Notas nativas</h2><span class="mono">${notes.length}</span></div>
          ${notes.length ? notes.map((note) => `<button type="button" class="vault-tree-item ${selected?.entity_id === note.entity_id ? "active" : ""}" data-native-id="${esc(note.entity_id)}">${esc(note.title)}</button>`).join("") : `<p class="panel-quiet">${unavailable ? "Notas nativas indisponíveis. Verifique a conexão de dados." : "Nenhuma nota ainda."}</p>`}
        </aside>
        <section class="panel" aria-label="Editor de nota nativa">
          ${selected ? `<div class="panel-head"><h2 class="panel-title">${esc(selected.title)}</h2><span class="mono">Markdown</span></div>
            <textarea id="native-body" class="field" rows="22" aria-label="Conteúdo Markdown">${esc(draftContent)}</textarea>
            <div class="module-toolbar"><span class="mono">${esc(selected.content_hash?.slice(0, 12) || "")}</span><button id="native-save" class="btn btn-primary btn-sm" type="button">Salvar</button></div>
            <p class="panel-quiet">Links internos: ${(selected.links || []).map((link) => `[[${esc(link.target_ref)}]]`).join(", ") || "nenhum"} · Backlinks: ${(selected.backlinks || []).map((link) => esc(link.title)).join(", ") || "nenhum"}</p>`
            : `<p class="panel-quiet">Selecione uma nota ou crie uma nova.</p>`}
        </section>
      </div>`;
    container.querySelector("#native-search")?.addEventListener("change", async (event) => {
      query = event.target.value.trim();
      await refresh();
    });
    container.querySelector("#native-new")?.addEventListener("click", async () => {
      const title = window.prompt("Título da nota nativa");
      if (!title?.trim()) return;
      try {
        const result = await apiPost(endpoint, { title: title.trim(), content: "" });
        await refresh();
        await open(result.note.entity_id);
      } catch (error) { message = error.message; draw(); }
    });
    container.querySelectorAll("[data-native-id]").forEach((button) => button.addEventListener("click", () => open(button.dataset.nativeId)));
    container.querySelector("#native-save")?.addEventListener("click", async () => {
      draftContent = container.querySelector("#native-body")?.value || "";
      try {
        await apiPut(`${endpoint}/${selected.entity_id}`, { content: draftContent, expected_hash: selected.content_hash });
        message = "Nota salva";
        await refresh();
        await open(selected.entity_id);
      } catch (error) { message = error.status === 409 ? "Conflito: a nota mudou. Reabra antes de salvar." : error.message; draw(); }
    });
  }

  async function refresh() {
    try {
      const data = await apiGet(`${endpoint}${query ? `?q=${encodeURIComponent(query)}` : ""}`);
      if (disposed) return;
      notes = data.notes || [];
      unavailable = false;
      if (selected && !notes.some((item) => item.entity_id === selected.entity_id)) selected = null;
      draw();
    } catch (error) { unavailable = error.status === 503; message = error.message; draw(); }
  }

  async function open(id) {
    try {
      const data = await apiGet(`${endpoint}/${encodeURIComponent(id)}`);
      if (disposed) return;
      selected = { ...data.note, links: data.links, backlinks: data.backlinks };
      draftContent = selected.content || "";
      message = "";
      draw();
    } catch (error) { message = error.message; draw(); }
  }

  draw();
  refresh();
  return () => { disposed = true; };
}
