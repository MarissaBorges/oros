/* Shared Knowledge search and relationship navigator. */

import { apiGet, apiPost } from "../api-client.js";

export function render(container, { esc }) {
  let results = [];
  let context = null;
  let query = "";
  let type = "";
  let message = "";
  let disposed = false;

  const entityUrl = (id) => `/api/knowledge/entities/${encodeURIComponent(id)}`;

  function draw() {
    if (disposed) return;
    const current = context?.entity;
    const source = context?.vault_file;
    const original = source
      ? `obsidian://open?vault=${encodeURIComponent(source.root_path.split("/").filter(Boolean).at(-1) || "")}&file=${encodeURIComponent(source.relative_path)}`
      : current?.entity_type === "document" ? `/api/library/documents/${encodeURIComponent(current.id)}?raw=1` : "";
    container.innerHTML = `
      <div class="module-toolbar"><div class="chip-row"><a class="btn btn-sm" href="#notes">Notas</a><a class="btn btn-sm" href="#library">Library</a></div></div>
      <form id="oke-search" class="module-toolbar">
        <input id="oke-query" class="field" type="search" value="${esc(query)}" placeholder="Buscar notas, documentos e entidades" aria-label="Busca Knowledge">
        <select id="oke-type" class="field" aria-label="Tipo"><option value="">Todos</option><option value="note" ${type === "note" ? "selected" : ""}>Notas</option><option value="document" ${type === "document" ? "selected" : ""}>Documentos</option><option value="vault_note" ${type === "vault_note" ? "selected" : ""}>Vault</option></select>
        <button class="btn btn-primary btn-sm" type="submit">Buscar</button>
      </form>
      ${message ? `<p class="badge" role="status">${esc(message)}</p>` : ""}
      <div class="master-detail">
        <aside class="panel" aria-label="Resultados Knowledge">
          <div class="panel-head"><h2 class="panel-title">Resultados</h2><span class="mono">${results.length}</span></div>
          ${results.map((item) => `<button class="vault-tree-item ${current?.id === item.id ? "active" : ""}" type="button" data-entity="${esc(item.id)}">${esc(item.title)} · ${esc(item.entity_type)}</button>`).join("") || `<p class="panel-quiet">Busque para explorar.</p>`}
        </aside>
        <section class="panel" aria-label="Contexto da entidade">
          ${current ? `<div class="panel-head"><h2 class="panel-title">${esc(current.title)}</h2><span class="badge">${esc(current.entity_type)}</span></div>
            <p class="panel-quiet">Origem: ${esc(current.origin_system)}${source ? ` · ${esc(source.relative_path)} · ${esc(source.sync_state)}` : ""}</p>
            ${original ? `<a class="btn btn-sm" href="${esc(original)}" ${source ? "" : `target="_blank" rel="noopener noreferrer"`}>Abrir original</a>` : ""}
            <div class="module-toolbar"><span class="mono">Tags: ${context.tags.map((tag) => esc(tag.name)).join(", ") || "nenhuma"}</span><button id="oke-tag" class="btn btn-sm" type="button">Adicionar tag</button></div>
            <div class="panel-head"><h3 class="panel-title">Relações</h3><button id="oke-link" class="btn btn-sm" type="button">Relacionar</button></div>
            ${context.relations.map((relation) => `<button class="vault-tree-item" type="button" data-entity="${esc(relation.related_id)}">${esc(relation.related_title)} · ${esc(relation.relation_type)} · ${esc(relation.related_type)}</button>`).join("") || `<p class="panel-quiet">Nenhuma relação.</p>`}
            ${(context.attachments || []).length ? `<div class="panel-head"><h3 class="panel-title">Anexos</h3></div>${context.attachments.map((item) => item.target_entity_id
              ? `<button class="vault-tree-item" type="button" data-entity="${esc(item.target_entity_id)}">${esc(item.target_title || item.raw_ref)} · ${esc(item.status)}</button>`
              : `<p class="panel-quiet">${esc(item.raw_ref)} · ${esc(item.status)}</p>`).join("")}` : ""}
            ${(context.attachment_backlinks || []).length ? `<p class="panel-quiet">Usado por: ${context.attachment_backlinks.map((item) => esc(item.source_title)).join(", ")}</p>` : ""}
            ${context.backlinks.length ? `<p class="panel-quiet">Backlinks: ${context.backlinks.map((link) => esc(link.title)).join(", ")}</p>` : ""}`
            : `<p class="panel-quiet">Selecione um resultado.</p>`}
        </section>
      </div>`;
    container.querySelector("#oke-search")?.addEventListener("submit", async (event) => {
      event.preventDefault();
      query = container.querySelector("#oke-query").value.trim();
      type = container.querySelector("#oke-type").value;
      if (!query) return;
      try {
        const data = await apiGet(`/api/knowledge/search?q=${encodeURIComponent(query)}${type ? `&type=${encodeURIComponent(type)}` : ""}`);
        if (disposed) return;
        results = data.results || [];
        message = "";
        draw();
      } catch (error) { message = error.message; draw(); }
    });
    container.querySelectorAll("[data-entity]").forEach((button) => button.addEventListener("click", () => open(button.dataset.entity)));
    container.querySelector("#oke-tag")?.addEventListener("click", async () => {
      const name = window.prompt("Nome da tag compartilhada");
      if (!name?.trim()) return;
      try { await apiPost(entityUrl(current.id), { action: "tag", name: name.trim() }); await open(current.id); }
      catch (error) { message = error.message; draw(); }
    });
    container.querySelector("#oke-link")?.addEventListener("click", async () => {
      const target = window.prompt("ID da entidade relacionada");
      if (!target?.trim()) return;
      const relationType = window.prompt("Tipo da relação", "related_to");
      if (!relationType?.trim()) return;
      try { await apiPost(entityUrl(current.id), { action: "relation", target_entity_id: target.trim(), relation_type: relationType.trim() }); await open(current.id); }
      catch (error) { message = error.message; draw(); }
    });
  }

  async function open(id) {
    try {
      const data = await apiGet(entityUrl(id));
      if (disposed) return;
      context = data.context;
      message = "";
      draw();
    } catch (error) { message = error.message; draw(); }
  }

  draw();
  return () => { disposed = true; };
}
