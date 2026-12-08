/* Module 04: Knowledge & Vault (Obsidian Explorer + Barra Flutuante Editor/Grafo/Canvas FORA do quadrado no topo-centro) */

import { animateElementPop } from "../motion.js";

function renderMarkdownPreview(md, esc) {
  const lines = String(md || "").split("\n");
  return lines
    .map((line) => {
      let safe = esc(line);
      safe = safe.replace(/\[\[([^\]]+)\]\]/g, '<span class="badge badge-accent">[[$1]]</span>');
      safe = safe.replace(/`([^`]+)`/g, '<code class="mono" style="background:var(--surface-high);padding:1px 5px;border-radius:3px;">$1</code>');
      safe = safe.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
      if (safe.startsWith("### ")) return `<h4 style="margin:10px 0 4px;">${safe.slice(4)}</h4>`;
      if (safe.startsWith("## ")) return `<h3 style="margin:12px 0 6px;color:var(--accent);">${safe.slice(3)}</h3>`;
      if (safe.startsWith("- ")) return `<div style="padding-left:12px;">• ${safe.slice(2)}</div>`;
      if (!safe.trim()) return "<div style='height:8px;'></div>";
      return `<p style="margin:0 0 6px;">${safe}</p>`;
    })
    .join("");
}

export function render(container, { store, lifeState, shell, esc }) {
  let activeTab = "notes"; // notes | graph | canvas
  let selectedNoteId = store.state.notes[0]?.id || "etapa-1-arquitetura";
  let fileQuery = "";
  let showPreview = true;
  let showNewNoteForm = false;
  let graphMode = "global";
  let showOrphans = true;
  let showLabels = true;
  let graphZoom = 1;
  let graphRaf = null;
  let draggingCanvasId = null;
  let dragOffset = { x: 0, y: 0 };
  let connectFromId = null;
  let unsub = null;
  let canvasAbort = null;

  function stopGraph() {
    if (graphRaf) {
      cancelAnimationFrame(graphRaf);
      graphRaf = null;
    }
    canvasAbort?.abort();
    canvasAbort = null;
  }

  function draw() {
    stopGraph();
    const notes = store.state.notes;
    const filteredNotes = notes.filter((n) => {
      const q = fileQuery.trim().toLowerCase();
      return !q || n.title.toLowerCase().includes(q) || n.folder.toLowerCase().includes(q);
    });
    const activeNote = notes.find((n) => n.id === selectedNoteId) || notes[0];
    if (activeNote) selectedNoteId = activeNote.id;

    const folders = {};
    filteredNotes.forEach((n) => {
      folders[n.folder] = folders[n.folder] || [];
      folders[n.folder].push(n);
    });

    container.innerHTML = `
      <div class="knowledge-layout">
        <!-- OBSIDIAN EXPLORER SIDEBAR -->
        <aside class="vault-explorer" aria-label="Explorador do Vault">
          <div class="panel-head">
            <div>
              <span class="kicker">VAULT // OBSIDIAN</span>
              <strong style="display:block;font-size:var(--text-sm);">minha-mente</strong>
            </div>
            <button type="button" id="kv-new-note-btn" class="icon-btn" title="Nova nota no Vault">
              <span class="material-symbols-outlined" aria-hidden="true">note_add</span>
            </button>
          </div>

          <input id="kv-filter-input" class="field" placeholder="Filtrar notas..." value="${esc(fileQuery)}">

          ${
            showNewNoteForm
              ? `<form id="kv-new-note-form" class="panel-quiet" style="display:flex;flex-direction:column;gap:6px;">
                  <input id="kv-new-title" class="field" placeholder="Nome (ex: Nova-Nota.md)" required>
                  <input id="kv-new-folder" class="field" placeholder="Pasta (ex: arquitetura)" value="notas">
                  <div style="display:flex;gap:6px;justify-content:flex-end;">
                    <button type="button" id="kv-new-cancel" class="btn btn-sm btn-ghost">Cancelar</button>
                    <button type="submit" class="btn btn-sm btn-primary">Criar</button>
                  </div>
                </form>`
              : ""
          }

          <div style="flex:1;overflow-y:auto;display:flex;flex-direction:column;gap:10px;">
            ${Object.entries(folders)
              .map(
                ([folder, list]) => `
              <div>
                <div class="kicker" style="padding:2px 4px;margin-bottom:3px;">${esc(folder)}/</div>
                <div style="display:flex;flex-direction:column;gap:2px;">
                  ${list
                    .map(
                      (n) => `
                    <button type="button" data-note-id="${esc(n.id)}" class="vault-tree-item ${n.id === activeNote?.id ? "active" : ""}">
                      <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(n.title)}</span>
                    </button>`
                    )
                    .join("")}
                </div>
              </div>`
              )
              .join("")}
          </div>

          <div style="border-top:1px solid var(--border);padding-top:8px;display:flex;justify-content:space-between;" class="mono kicker">
            <span>${notes.length} NOTAS</span>
            <span style="color:var(--state-success);">.TRASH PROTEGIDO</span>
          </div>
        </aside>

        <!-- COLUNA PRINCIPAL DO KNOWLEDGE -->
        <div class="knowledge-main-col">
          <!-- BARRA FLUTUANTE FORA DO QUADRADO, NO TOPO-CENTRO ABAIXO DA BARRA DE COMANDOS -->
          <div class="knowledge-floating-bar">
            <div class="knowledge-floating-pill" role="tablist" aria-label="Modo de visualização do Knowledge">
              <button type="button" role="tab" aria-selected="${activeTab === "notes"}" class="kv-pill-btn ${activeTab === "notes" ? "active" : ""}" data-kv-tab="notes">
                <span class="material-symbols-outlined" style="font-size:16px;" aria-hidden="true">edit_note</span>
                <span>Editor</span>
              </button>
              <button type="button" role="tab" aria-selected="${activeTab === "graph"}" class="kv-pill-btn ${activeTab === "graph" ? "active" : ""}" data-kv-tab="graph">
                <span class="material-symbols-outlined" style="font-size:16px;" aria-hidden="true">hub</span>
                <span>Grafo</span>
              </button>
              <button type="button" role="tab" aria-selected="${activeTab === "canvas"}" class="kv-pill-btn ${activeTab === "canvas" ? "active" : ""}" data-kv-tab="canvas">
                <span class="material-symbols-outlined" style="font-size:16px;" aria-hidden="true">draw</span>
                <span>Canvas</span>
              </button>
            </div>
          </div>

          <!-- CONTEÚDO DO VAULT DENTRO DO QUADRADO -->
          <section id="kv-vault-stage" class="vault-stage">
            <div class="module-toolbar" style="border-bottom:1px solid var(--border);padding-bottom:10px;">
              <div class="mono" style="font-size:var(--text-xs);color:var(--text-muted);">
                minha-mente / ${esc(activeNote?.folder || "")} / <strong style="color:var(--text);">${esc(activeNote?.title || "")}</strong>
              </div>
              <span class="badge">${activeTab === "notes" ? "EDITOR MARKDOWN" : activeTab === "graph" ? "GRAFO SINÁPTICO" : "CANVAS ESPACIAL"}</span>
            </div>

            ${activeTab === "notes" && activeNote ? renderEditorTab(activeNote) : ""}
            ${activeTab === "graph" ? renderGraphTab() : ""}
            ${activeTab === "canvas" ? renderCanvasTab() : ""}
          </section>
        </div>
      </div>
    `;

    bindCommonEvents(activeNote);
    if (activeTab === "notes" && activeNote) bindEditorEvents(activeNote);
    if (activeTab === "graph") initGraphSimulation(activeNote);
    if (activeTab === "canvas") bindCanvasEvents();
  }

  function renderEditorTab(note) {
    const linked = (note.links || [])
      .map((lid) => store.state.notes.find((n) => n.id === lid))
      .filter(Boolean);

    return `
      <div class="module-toolbar">
        <div>
          <h2 class="panel-title" style="font-size:var(--text-xl);">${esc(note.title)}</h2>
          <div class="chip-row" style="margin-top:6px;">
            <span class="badge badge-warning">${esc(note.status)}</span>
            ${(note.tags || []).map((t) => `<span class="badge">#${esc(t)}</span>`).join("")}
            <span class="mono" style="font-size:11px;color:var(--text-muted);">Atualizado ${esc(note.updated)}</span>
          </div>
        </div>
        <div class="chip-row">
          <button type="button" id="kv-toggle-preview" class="btn btn-sm">${showPreview ? "Só Editor" : "Dividir Preview"}</button>
          <button type="button" id="kv-pin-dock" class="btn btn-sm">Fixar no Dock</button>
          <button type="button" id="kv-save-note" class="btn btn-sm btn-primary">Salvar Nota</button>
        </div>
      </div>

      <div class="chip-row">
        <span class="kicker">Blocos rápidos:</span>
        <button type="button" class="chip" data-insert="\n## Nova Seção\n">+ Título H2</button>
        <button type="button" class="chip" data-insert="\n- [ ] Tarefa pendente\n">+ Checklist</button>
        <button type="button" class="chip" data-insert="\n[[Etapa-1-Arquitetura.md]]">+ [[Link]]</button>
      </div>

      <div class="${showPreview ? "vault-editor-split" : ""}">
        <textarea id="kv-markdown-area" class="field" rows="15" style="font-family:var(--font-mono);font-size:var(--text-xs);line-height:1.6;">${esc(note.content)}</textarea>
        ${
          showPreview
            ? `<div id="kv-markdown-preview" class="panel-quiet prose-block" style="overflow-y:auto;max-height:360px;font-size:var(--text-sm);">${renderMarkdownPreview(note.content, esc)}</div>`
            : ""
        }
      </div>

      <div style="display:flex;flex-wrap:wrap;align-items:center;gap:8px;padding-top:8px;border-top:1px solid var(--border);">
        <span class="kicker">Conexões no Vault:</span>
        ${
          linked.length
            ? linked.map((ln) => `<button type="button" class="chip" data-jump-note="${esc(ln.id)}">${esc(ln.title)}</button>`).join("")
            : `<span style="font-size:var(--text-xs);color:var(--text-muted);">Sem links de saída ainda.</span>`
        }
      </div>
    `;
  }

  function renderGraphTab() {
    return `
      <div class="module-toolbar">
        <div class="chip-row">
          <button type="button" id="gr-mode-global" class="chip ${graphMode === "global" ? "active" : ""}">Global</button>
          <button type="button" id="gr-mode-local" class="chip ${graphMode === "local" ? "active" : ""}">Local (1 salto)</button>
          <button type="button" id="gr-orphans" class="chip ${showOrphans ? "active" : ""}">Órfãos</button>
          <button type="button" id="gr-labels" class="chip ${showLabels ? "active" : ""}">Rótulos</button>
        </div>
        <div class="chip-row">
          <button type="button" id="gr-zoom-out" class="btn btn-sm">-</button>
          <button type="button" id="gr-zoom-reset" class="btn btn-sm">${Math.round(graphZoom * 100)}%</button>
          <button type="button" id="gr-zoom-in" class="btn btn-sm">+</button>
          <button type="button" id="gr-open-editor" class="btn btn-sm btn-primary">Abrir Nota no Editor</button>
        </div>
      </div>
      <div class="graph-stage">
        <svg id="kv-graph-svg" viewBox="0 0 800 520" style="width:100%;height:100%;"></svg>
      </div>
    `;
  }

  function renderCanvasTab() {
    const nodes = store.state.canvasNodes;
    const edges = store.state.canvasEdges;
    return `
      <div class="module-toolbar">
        <div class="chip-row">
          <button type="button" id="cv-add-block" class="btn btn-sm btn-primary">+ Bloco</button>
          <button type="button" id="cv-connect-btn" class="btn btn-sm ${connectFromId ? "btn-primary" : ""}">
            ${connectFromId ? "Clique no bloco destino..." : "Conectar Blocos"}
          </button>
        </div>
        <span class="mono" style="font-size:11px;color:var(--text-muted);">Arraste os blocos livremente no Canvas espacial</span>
      </div>
      <div id="kv-canvas-board" class="canvas-board">
        <svg id="kv-canvas-svg" style="position:absolute;inset:0;width:100%;height:100%;pointer-events:none;">
          ${edges
            .map((e) => {
              const a = nodes.find((n) => n.id === e.from);
              const b = nodes.find((n) => n.id === e.to);
              if (!a || !b) return "";
              const x1 = a.x + 110;
              const y1 = a.y + 42;
              const x2 = b.x + 110;
              const y2 = b.y + 42;
              const mx = (x1 + x2) / 2;
              return `<path d="M ${x1} ${y1} C ${mx} ${y1}, ${mx} ${y2}, ${x2} ${y2}" fill="none" stroke="var(--accent-hex)" stroke-opacity="0.55" stroke-width="1.6" />`;
            })
            .join("")}
        </svg>
        ${nodes
          .map(
            (cn) => `
          <div class="canvas-node ${connectFromId === cn.id ? "selected" : ""}" data-canvas-id="${esc(cn.id)}" style="left:${cn.x}px;top:${cn.y}px;">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;">
              <span class="kicker" style="color:var(--accent);">${esc(cn.tag)}</span>
              ${cn.noteId ? `<button type="button" data-open-canvas-note="${esc(cn.noteId)}" class="btn btn-sm btn-ghost" style="padding:1px 5px;font-size:10px;">Nota</button>` : ""}
            </div>
            <strong style="font-size:var(--text-xs);display:block;margin-bottom:4px;">${esc(cn.title)}</strong>
            <p style="margin:0;font-size:11px;color:var(--text-soft);">${esc(cn.body)}</p>
          </div>`
          )
          .join("")}
      </div>
    `;
  }

  function bindCommonEvents() {
    container.querySelector("#kv-filter-input")?.addEventListener("input", (e) => {
      fileQuery = e.target.value;
      draw();
      const inp = container.querySelector("#kv-filter-input");
      inp?.focus();
      inp?.setSelectionRange(fileQuery.length, fileQuery.length);
    });
    container.querySelector("#kv-new-note-btn")?.addEventListener("click", () => {
      showNewNoteForm = !showNewNoteForm;
      draw();
    });
    container.querySelector("#kv-new-cancel")?.addEventListener("click", () => {
      showNewNoteForm = false;
      draw();
    });
    container.querySelector("#kv-new-note-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      let title = container.querySelector("#kv-new-title").value.trim();
      const folder = container.querySelector("#kv-new-folder").value.trim() || "notas";
      if (!title) return;
      if (!title.endsWith(".md")) title += ".md";
      const id = "note-" + Date.now();
      store.state.notes.unshift({
        id,
        title,
        folder,
        status: "RASCUNHO",
        projectId: "oros",
        tags: ["nota"],
        updated: "agora",
        links: ["etapa-1-arquitetura"],
        content: `## ${title.replace(/\.md$/, "")}\n\nNova nota criada no Knowledge do O.R.O.S., Senhor.\n\nRelacionado: [[Etapa-1-Arquitetura.md]]`,
      });
      selectedNoteId = id;
      showNewNoteForm = false;
      activeTab = "notes";
      lifeState.set("executing", { source: "VAULT", reason: `Criando ${title}`, durationMs: 850 });
      store.emitEvent("VAULT", "vault.note.created", { title, folder }, 3.1);
      store.notify("notes");
      shell.notifyUser({
        title: "Nota criada no Vault",
        detail: `${folder}/${title}`,
        module: "Knowledge",
        statusLabel: "Concluído",
        level: "success",
      });
      draw();
    });
    container.querySelectorAll("[data-note-id]").forEach((btn) => {
      btn.addEventListener("click", () => {
        selectedNoteId = btn.getAttribute("data-note-id");
        draw();
      });
    });
    container.querySelectorAll("[data-kv-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        activeTab = btn.getAttribute("data-kv-tab");
        draw();
        animateElementPop(container.querySelector("#kv-vault-stage"), store);
      });
    });
  }

  function bindEditorEvents(note) {
    const area = container.querySelector("#kv-markdown-area");
    const preview = container.querySelector("#kv-markdown-preview");
    area?.addEventListener("input", () => {
      note.content = area.value;
      if (preview) preview.innerHTML = renderMarkdownPreview(note.content, esc);
    });
    container.querySelectorAll("[data-insert]").forEach((btn) => {
      btn.addEventListener("click", () => {
        if (!area) return;
        const txt = btn.getAttribute("data-insert");
        area.value += txt;
        note.content = area.value;
        if (preview) preview.innerHTML = renderMarkdownPreview(note.content, esc);
        area.focus();
      });
    });
    container.querySelector("#kv-toggle-preview")?.addEventListener("click", () => {
      showPreview = !showPreview;
      draw();
    });
    container.querySelector("#kv-pin-dock")?.addEventListener("click", () => {
      shell.openVaultDock(note.id);
    });
    container.querySelector("#kv-save-note")?.addEventListener("click", () => {
      note.updated = "agora";
      lifeState.set("executing", { source: "VAULT", reason: `Salvando ${note.title}`, durationMs: 800 });
      store.emitEvent("VAULT", "vault.note.saved", { title: note.title }, 4.0);
      store.notify("notes");
      shell.notifyUser({
        title: "Nota salva",
        detail: `${note.title} persistida em /home/borges/minha-mente.`,
        module: "Knowledge",
        statusLabel: "Concluído",
        level: "success",
      });
      draw();
    });
    container.querySelectorAll("[data-jump-note]").forEach((btn) => {
      btn.addEventListener("click", () => {
        selectedNoteId = btn.getAttribute("data-jump-note");
        draw();
      });
    });
  }

  function initGraphSimulation(activeNote) {
    container.querySelector("#gr-mode-global")?.addEventListener("click", () => { graphMode = "global"; draw(); });
    container.querySelector("#gr-mode-local")?.addEventListener("click", () => { graphMode = "local"; draw(); });
    container.querySelector("#gr-orphans")?.addEventListener("click", () => { showOrphans = !showOrphans; draw(); });
    container.querySelector("#gr-labels")?.addEventListener("click", () => { showLabels = !showLabels; draw(); });
    container.querySelector("#gr-zoom-in")?.addEventListener("click", () => { graphZoom = Math.min(1.6, graphZoom + 0.15); draw(); });
    container.querySelector("#gr-zoom-out")?.addEventListener("click", () => { graphZoom = Math.max(0.6, graphZoom - 0.15); draw(); });
    container.querySelector("#gr-zoom-reset")?.addEventListener("click", () => { graphZoom = 1; draw(); });
    container.querySelector("#gr-open-editor")?.addEventListener("click", () => { activeTab = "notes"; draw(); });

    const svg = container.querySelector("#kv-graph-svg");
    if (!svg) return;
    const SVG_NS = "http://www.w3.org/2000/svg";
    const allNotes = store.state.notes;
    const visibleNotes = allNotes.filter((n) => {
      if (graphMode === "local" && activeNote) {
        return n.id === activeNote.id || (activeNote.links || []).includes(n.id) || (n.links || []).includes(activeNote.id);
      }
      if (!showOrphans) {
        return (n.links || []).length > 0 || allNotes.some((o) => (o.links || []).includes(n.id));
      }
      return true;
    });

    const simNodes = visibleNotes.map((n, idx) => {
      const ang = (idx / Math.max(1, visibleNotes.length)) * Math.PI * 2;
      return {
        id: n.id,
        title: n.title.replace(/\.md$/, ""),
        x: 400 + Math.cos(ang) * 150,
        y: 260 + Math.sin(ang) * 120,
        vx: 0,
        vy: 0,
      };
    });

    const simEdges = [];
    visibleNotes.forEach((n) => {
      (n.links || []).forEach((tid) => {
        if (simNodes.some((x) => x.id === tid)) simEdges.push({ a: n.id, b: tid });
      });
    });

    const viewport = document.createElementNS(SVG_NS, "g");
    viewport.setAttribute("transform", `translate(400 260) scale(${graphZoom}) translate(-400 -260)`);
    svg.appendChild(viewport);

    const edgeEls = simEdges.map((e) => {
      const l = document.createElementNS(SVG_NS, "line");
      l.setAttribute("stroke", "var(--border-strong)");
      l.setAttribute("stroke-width", "1.4");
      viewport.appendChild(l);
      return { ...e, el: l };
    });

    let dragNode = null;
    const nodeEls = simNodes.map((n) => {
      const g = document.createElementNS(SVG_NS, "g");
      g.style.cursor = "pointer";
      const c = document.createElementNS(SVG_NS, "circle");
      c.setAttribute("r", n.id === selectedNoteId ? "11" : "8");
      c.setAttribute("fill", n.id === selectedNoteId ? "var(--accent-hex)" : "var(--secondary-hex)");
      c.setAttribute("stroke", "var(--surface-lowest)");
      c.setAttribute("stroke-width", "2");
      g.appendChild(c);

      if (showLabels) {
        const t = document.createElementNS(SVG_NS, "text");
        t.setAttribute("y", "22");
        t.setAttribute("text-anchor", "middle");
        t.setAttribute("fill", "var(--text)");
        t.setAttribute("font-size", "11");
        t.setAttribute("font-family", "var(--font-mono)");
        t.textContent = n.title;
        g.appendChild(t);
      }

      g.addEventListener("pointerdown", (ev) => {
        ev.stopPropagation();
        dragNode = n;
        selectedNoteId = n.id;
      });
      viewport.appendChild(g);
      return { ...n, g, c };
    });

    canvasAbort = new AbortController();
    svg.addEventListener(
      "pointermove",
      (ev) => {
        if (!dragNode) return;
        const rect = svg.getBoundingClientRect();
        dragNode.x = ((ev.clientX - rect.left) / rect.width) * 800;
        dragNode.y = ((ev.clientY - rect.top) / rect.height) * 520;
      },
      { signal: canvasAbort.signal }
    );
    window.addEventListener("pointerup", () => { dragNode = null; }, { signal: canvasAbort.signal });

    let ticks = 0;
    function step() {
      for (let i = 0; i < simNodes.length; i++) {
        for (let j = i + 1; j < simNodes.length; j++) {
          const a = simNodes[i];
          const b = simNodes[j];
          const dx = b.x - a.x;
          const dy = b.y - a.y;
          const dist = Math.max(24, Math.hypot(dx, dy));
          const repulse = 1900 / (dist * dist);
          a.vx -= (dx / dist) * repulse;
          a.vy -= (dy / dist) * repulse;
          b.vx += (dx / dist) * repulse;
          b.vy += (dy / dist) * repulse;
        }
      }
      simEdges.forEach((e) => {
        const a = simNodes.find((x) => x.id === e.a);
        const b = simNodes.find((x) => x.id === e.b);
        if (!a || !b) return;
        const dx = b.x - a.x;
        const dy = b.y - a.y;
        a.vx += dx * 0.008;
        a.vy += dy * 0.008;
        b.vx -= dx * 0.008;
        b.vy -= dy * 0.008;
      });
      simNodes.forEach((n) => {
        if (dragNode && dragNode.id === n.id) return;
        n.vx += (400 - n.x) * 0.004;
        n.vy += (260 - n.y) * 0.004;
        n.vx *= 0.84;
        n.vy *= 0.84;
        n.x = Math.max(40, Math.min(760, n.x + n.vx));
        n.y = Math.max(40, Math.min(480, n.y + n.vy));
      });

      nodeEls.forEach((ne) => {
        const src = simNodes.find((x) => x.id === ne.id);
        ne.g.setAttribute("transform", `translate(${src.x.toFixed(1)} ${src.y.toFixed(1)})`);
        ne.c.setAttribute("fill", ne.id === selectedNoteId ? "var(--accent-hex)" : "var(--secondary-hex)");
      });
      edgeEls.forEach((ee) => {
        const a = simNodes.find((x) => x.id === ee.a);
        const b = simNodes.find((x) => x.id === ee.b);
        ee.el.setAttribute("x1", a.x.toFixed(1));
        ee.el.setAttribute("y1", a.y.toFixed(1));
        ee.el.setAttribute("x2", b.x.toFixed(1));
        ee.el.setAttribute("y2", b.y.toFixed(1));
      });

      ticks += 1;
      if (ticks < 240 || dragNode) graphRaf = requestAnimationFrame(step);
    }
    graphRaf = requestAnimationFrame(step);
  }

  function bindCanvasEvents() {
    const board = container.querySelector("#kv-canvas-board");
    container.querySelector("#cv-add-block")?.addEventListener("click", () => {
      const count = store.state.canvasNodes.length + 1;
      store.state.canvasNodes.push({
        id: "cn-" + Date.now(),
        x: 60 + (count % 4) * 55,
        y: 60 + (count % 3) * 45,
        tag: "BLOCO",
        title: `Conceito #${count}`,
        body: "Arraste para posicionar ou conecte a outro nó.",
        noteId: null,
      });
      store.save();
      draw();
    });

    container.querySelector("#cv-connect-btn")?.addEventListener("click", () => {
      connectFromId = connectFromId ? null : "__armed__";
      draw();
    });

    container.querySelectorAll("[data-open-canvas-note]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        selectedNoteId = btn.getAttribute("data-open-canvas-note");
        activeTab = "notes";
        draw();
      });
    });

    container.querySelectorAll("[data-canvas-id]").forEach((el) => {
      el.addEventListener("pointerdown", (e) => {
        if (e.target.closest("button")) return;
        const cid = el.getAttribute("data-canvas-id");
        if (connectFromId) {
          if (connectFromId === "__armed__") {
            connectFromId = cid;
            draw();
            return;
          }
          if (connectFromId !== cid) {
            store.state.canvasEdges.push({ from: connectFromId, to: cid });
            connectFromId = null;
            store.save();
            draw();
            return;
          }
        }
        draggingCanvasId = cid;
        const rect = el.getBoundingClientRect();
        dragOffset = { x: e.clientX - rect.left, y: e.clientY - rect.top };
      });
    });

    const onMove = (e) => {
      if (!draggingCanvasId || !board) return;
      const bRect = board.getBoundingClientRect();
      const node = store.state.canvasNodes.find((n) => n.id === draggingCanvasId);
      if (!node) return;
      node.x = Math.max(8, Math.min(bRect.width - 230, e.clientX - bRect.left - dragOffset.x));
      node.y = Math.max(8, Math.min(bRect.height - 110, e.clientY - bRect.top - dragOffset.y));
      const domNode = board.querySelector(`[data-canvas-id="${draggingCanvasId}"]`);
      if (domNode) {
        domNode.style.left = node.x + "px";
        domNode.style.top = node.y + "px";
      }
      const svg = board.querySelector("#kv-canvas-svg");
      if (svg) {
        svg.innerHTML = store.state.canvasEdges
          .map((ed) => {
            const a = store.state.canvasNodes.find((x) => x.id === ed.from);
            const b = store.state.canvasNodes.find((x) => x.id === ed.to);
            if (!a || !b) return "";
            const x1 = a.x + 110, y1 = a.y + 42, x2 = b.x + 110, y2 = b.y + 42, mx = (x1 + x2) / 2;
            return `<path d="M ${x1} ${y1} C ${mx} ${y1}, ${mx} ${y2}, ${x2} ${y2}" fill="none" stroke="var(--accent-hex)" stroke-opacity="0.55" stroke-width="1.6" />`;
          })
          .join("");
      }
    };

    const onUp = () => {
      if (draggingCanvasId) {
        draggingCanvasId = null;
        store.save();
      }
    };

    canvasAbort = new AbortController();
    window.addEventListener("pointermove", onMove, { passive: true, signal: canvasAbort.signal });
    window.addEventListener("pointerup", onUp, { passive: true, signal: canvasAbort.signal });
  }

  draw();
  unsub = store.subscribe((_s, topic) => {
    if (topic === "notes") draw();
  });

  return () => {
    stopGraph();
    unsub?.();
  };
}
