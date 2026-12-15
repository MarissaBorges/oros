/* Local PDF/EPUB/DOCX library; source files remain on the filesystem. */

import { apiGet } from "../api-client.js";

export function render(container, { esc }) {
  let documents = [];
  let selected = null;
  let query = "";
  let message = "";
  let unavailable = false;
  let disposed = false;

  function draw() {
    if (disposed) return;
    container.innerHTML = `
      <div class="module-toolbar">
        <div class="chip-row"><a class="btn btn-sm" href="#knowledge">Vault</a><a class="btn btn-sm" href="#notes">Notas nativas</a></div>
        <div class="chip-row"><input id="library-query" class="field" type="search" placeholder="Buscar texto dos documentos" value="${esc(query)}"><input id="library-file" type="file" accept=".pdf,.epub,.docx" aria-label="Importar documento"></div>
      </div>
      ${message ? `<p class="badge ${unavailable ? "badge-warning" : ""}" role="status">${esc(message)}</p>` : ""}
      <div class="master-detail">
        <aside class="panel" aria-label="Documentos">
          <div class="panel-head"><h2 class="panel-title">Library</h2><span class="mono">${documents.length}</span></div>
          ${documents.length ? documents.map((doc) => `<button type="button" class="vault-tree-item ${selected?.entity_id === doc.entity_id ? "active" : ""}" data-doc-id="${esc(doc.entity_id)}">${esc(doc.title)}${doc.page_number ? ` · p. ${doc.page_number}` : ""}</button>`).join("") : `<p class="panel-quiet">${unavailable ? "Biblioteca indisponível. Verifique a conexão de dados." : "Nenhum documento."}</p>`}
        </aside>
        <section class="panel" aria-label="Visualizador de documento">
          ${selected ? `<div class="panel-head"><h2 class="panel-title">${esc(selected.title)}</h2><span class="badge">${esc(selected.format?.toUpperCase() || "DOC")}</span></div>
            <p class="panel-quiet">${esc(selected.extraction_status || "")} · ${esc(selected.sha256?.slice(0, 12) || "")}</p>
            <a class="btn btn-sm" href="/api/library/documents/${encodeURIComponent(selected.entity_id)}?raw=1" target="_blank" rel="noopener noreferrer">Abrir original</a>
            ${selected.format === "pdf" ? `<iframe title="Visualizador PDF" src="/api/library/documents/${encodeURIComponent(selected.entity_id)}?raw=1${selected.page_number ? `#page=${selected.page_number}` : ""}" style="width:100%;height:65vh;border:0;margin-top:12px;"></iframe>` : ""}
            ${selected.excerpt ? `<p class="panel-quiet">${esc(selected.excerpt)}</p>` : ""}`
            : `<p class="panel-quiet">Selecione ou importe um documento.</p>`}
        </section>
      </div>`;
    container.querySelector("#library-query")?.addEventListener("change", async (event) => {
      query = event.target.value.trim();
      await refresh();
    });
    container.querySelector("#library-file")?.addEventListener("change", async (event) => {
      const file = event.target.files?.[0];
      if (!file) return;
      message = "Importando e extraindo texto...";
      draw();
      try {
        const form = new FormData();
        form.append("file", file);
        const response = await fetch("/api/library/documents", { method: "POST", body: form });
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
        message = data.document.extraction_status === "ready" ? "Documento importado" : `Importado: ${data.document.extraction_status}`;
        query = "";
        await refresh();
        selected = data.document;
        draw();
      } catch (error) { message = error.message; draw(); }
    });
    container.querySelectorAll("[data-doc-id]").forEach((button) => button.addEventListener("click", () => open(button.dataset.docId)));
  }

  async function refresh() {
    try {
      const data = await apiGet(`/api/library/documents${query ? `?q=${encodeURIComponent(query)}` : ""}`);
      if (disposed) return;
      documents = data.documents || [];
      unavailable = false;
      draw();
    } catch (error) { unavailable = error.status === 503; message = error.message; draw(); }
  }

  async function open(id) {
    try {
      const data = await apiGet(`/api/library/documents/${encodeURIComponent(id)}`);
      if (disposed) return;
      selected = data.document;
      message = "";
      draw();
    } catch (error) { message = error.message; draw(); }
  }

  draw();
  refresh();
  return () => { disposed = true; };
}
