/* Module 04: Knowledge & Vault (Full-Viewport Obsidian Live Preview + Real Vault Plugins) */

import { animateElementPop, animateInlineReveal } from "../motion.js";
import { createVaultClient } from "../vault-client.js";
import { mountLiveMarkdownEditor } from "../markdown-live.js";

function sanitizeNodeText(txt) {
  return String(txt || "").trim();
}

export function render(container, { store, lifeState, shell, esc }) {
  const client = createVaultClient();

  let activeTab = "notes"; // notes | books | bases | graph | canvas | git
  let vaultInfo = null;
  let treeData = { vaultName: "minha-mente", vaultPath: store.state.prefs.pathVault, folders: [], files: [], counts: {} };
  let isLive = false;

  let fileQuery = "";
  let immersiveMode = document.body.classList.contains("kv-immersive");
  let expandedFolders = new Set();
  let selectedPath = store.state.prefs.knowledgeLastNotePath || "";
  let activeNote = null; // { path, name, stem, folder, content, frontmatter, backlinks, links, obsidianUrl, mtime }
  let saveState = "Salvo"; // Salvo | Editando... | Salvando... | Erro
  let saveTimer = null;
  let currentOutline = [];
  let liveEditor = null;

  // Books state
  let booksState = { folder: "03 Estudos/Livros", books: [] };
  let bookStatusFilter = "all";
  let bookSearchQuery = "";
  let showBookModal = false;
  let onlineBookQuery = "";
  let onlineBookResults = [];
  let onlineBookLoading = false;

  // Templates modal
  let templatesList = [];
  let showTemplateModal = false;
  let selectedTemplatePath = "";
  let tplTitle = "";
  let tplFolder = "00 Entrada";

  // Quick Note modal/inline
  let showNewNoteModal = false;
  let newNoteTitle = "";
  let newNoteFolder = "00 Entrada";

  // Bases state
  let basesList = [];
  let selectedBasePath = "";
  let baseQuery = "";
  let baseViewMode = "table"; // table | cards

  // Graph state
  let graphScope = "global"; // neighborhood | folder | global
  let graphZoom = 1;
  let graphRaf = null;
  let graphAbort = null;

  // Canvas state
  let canvasPayload = { files: [], current: null };
  let canvasPan = { x: 480, y: 300 };
  let canvasScale = 0.85;
  let canvasAbort = null;

  // Git state
  let gitStatus = { isRepo: false, branch: "main", files: [], clean: true, autoBackup: {} };
  let gitCommits = [];
  let gitDiffText = "";
  let gitSelectedLabel = "";
  let gitCommitMsg = "";
  let gitBusy = false;

  let destroyed = false;
  const viewAbort = new AbortController();

  function getWorkspaceNotes() {
    if (isLive) {
      return treeData.files.filter((f) => f.ext === ".md");
    }
    return store.state.notes.map((n) => ({
      path: `${n.folder}/${n.title}`,
      name: n.title,
      stem: n.title.replace(/\.md$/, ""),
      folder: n.folder,
      ext: ".md",
      title: n.title.replace(/\.md$/, ""),
      tags: n.tags || [],
      status: n.status || "",
      links: (n.links || [])
        .map((id) => store.state.notes.find((x) => x.id === id)?.title?.replace(/\.md$/, ""))
        .filter(Boolean),
      content: n.content,
      id: n.id,
    }));
  }

  function buildFolderTree(notes) {
    const q = fileQuery.trim().toLowerCase();
    const filtered = notes.filter((n) => {
      if (!q) return true;
      return (
        n.path.toLowerCase().includes(q) ||
        (n.title || "").toLowerCase().includes(q) ||
        (n.tags || []).some((t) => `#${t}`.toLowerCase().includes(q))
      );
    });

    const root = { name: "", path: "", dirs: new Map(), files: [] };
    for (const f of filtered) {
      const parts = f.path.split("/");
      let cursor = root;
      for (let i = 0; i < parts.length - 1; i++) {
        const seg = parts[i];
        const segPath = parts.slice(0, i + 1).join("/");
        if (!cursor.dirs.has(seg)) {
          cursor.dirs.set(seg, { name: seg, path: segPath, dirs: new Map(), files: [] });
        }
        cursor = cursor.dirs.get(seg);
      }
      cursor.files.push(f);
    }
    return { root, totalFiltered: filtered.length };
  }

  function countNodeFiles(node) {
    let total = node.files.length;
    for (const child of node.dirs.values()) total += countNodeFiles(child);
    return total;
  }

  function renderTreeNode(node, depth = 0) {
    const dirEntries = [...node.dirs.values()].sort((a, b) => a.name.localeCompare(b.name, "pt-BR"));
    const fileEntries = [...node.files].sort((a, b) => a.name.localeCompare(b.name, "pt-BR"));
    const forceExpand = Boolean(fileQuery.trim());

    let html = "";
    for (const dir of dirEntries) {
      const isClosed = !forceExpand && !expandedFolders.has(dir.path);
      const count = countNodeFiles(dir);
      html += `
        <div class="kv-tree-dir">
          <button type="button" class="kv-folder-btn" data-toggle-folder="${esc(dir.path)}" style="padding-left:${6 + depth * 12}px;">
            <span class="material-symbols-outlined" style="font-size:15px;" aria-hidden="true">${isClosed ? "chevron_right" : "expand_more"}</span>
            <span class="material-symbols-outlined" style="font-size:15px;color:var(--accent);" aria-hidden="true">${isClosed ? "folder" : "folder_open"}</span>
            <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(dir.name)}</span>
            <span class="kv-folder-count">${count}</span>
          </button>
          ${isClosed ? "" : renderTreeNode(dir, depth + 1)}
        </div>`;
    }
    for (const file of fileEntries) {
      const active = activeNote?.path === file.path;
      const icon = file.path.startsWith("03 Estudos/Livros/")
        ? "menu_book"
        : file.path.startsWith("Templates/")
          ? "content_copy"
          : "description";
      html += `
        <button type="button" class="vault-tree-item ${active ? "active" : ""}" data-open-path="${esc(file.path)}" style="padding-left:${10 + depth * 12}px;" title="${esc(file.path)}">
          <span class="material-symbols-outlined" style="font-size:14px;opacity:0.75;" aria-hidden="true">${icon}</span>
          <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(file.stem || file.name)}</span>
        </button>`;
    }
    return html;
  }

  async function initVault() {
    vaultInfo = await client.detect();
    isLive = client.isLive;
    if (isLive) {
      const [tree, tpls, gitSt] = await Promise.all([
        client.getTree(),
        client.getTemplates().catch(() => ({ templates: [] })),
        client.gitStatus().catch(() => gitStatus),
      ]);
      treeData = tree;
      templatesList = tpls.templates || [];
      gitStatus = gitSt;
      const initialPath =
        (selectedPath && tree.files.some((f) => f.path === selectedPath) ? selectedPath : "") ||
        (tree.files.some((f) => f.path === "HomePage.md") ? "HomePage.md" : "") ||
        tree.files.find((f) => f.ext === ".md")?.path ||
        "";
      if (initialPath) await openNote(initialPath, { skipDraw: true });
    } else {
      const fallbackNotes = getWorkspaceNotes();
      const first = fallbackNotes[0];
      if (first) {
        activeNote = {
          path: first.path,
          name: first.name,
          stem: first.stem,
          folder: first.folder,
          content: first.content,
          tags: first.tags,
          links: first.links,
          backlinks: [],
          obsidianUrl: "",
        };
      }
    }
    if (!destroyed) draw();
  }

  async function openNote(ref, { skipDraw = false } = {}) {
    if (!ref) return;
    if (isLive) {
      try {
        const note = await client.getNote(ref);
        activeNote = note;
        selectedPath = note.path;
        saveState = "Salvo";
        store.updatePrefs({ knowledgeLastNotePath: note.path });
        // Expand parent folders so active file stays visible
        const parts = note.path.split("/");
        for (let i = 1; i < parts.length; i++) {
          expandedFolders.add(parts.slice(0, i).join("/"));
        }
        if (activeTab !== "notes") activeTab = "notes";
        if (!skipDraw && !destroyed) draw();
      } catch (err) {
        shell.notifyUser({
          title: "Nota não localizada no Vault",
          detail: String(err.message || ref),
          module: "Knowledge",
          level: "warning",
        });
      }
    } else {
      const match = getWorkspaceNotes().find(
        (n) => n.path === ref || n.stem.toLowerCase() === String(ref).toLowerCase()
      );
      if (match) {
        activeNote = {
          ...match,
          backlinks: [],
          obsidianUrl: "",
        };
        selectedPath = match.path;
        activeTab = "notes";
        if (!skipDraw && !destroyed) draw();
      }
    }
  }

  async function persistCurrentNote() {
    if (!activeNote) return;
    const text = liveEditor ? liveEditor.getContent() : activeNote.content;
    activeNote.content = text;
    saveState = "Salvando...";
    updateSaveBadge();
    try {
      if (isLive) {
        await client.saveNote(activeNote.path, text);
        saveState = "Salvo";
        client.gitStatus().then((st) => {
          gitStatus = st;
          updateGitBadgeOnly();
        }).catch(() => {});
      } else {
        const fallback = store.state.notes.find((n) => `${n.folder}/${n.title}` === activeNote.path);
        if (fallback) {
          fallback.content = text;
          fallback.updated = "agora";
          store.notify("notes");
        }
        saveState = "Salvo (Local)";
      }
    } catch (err) {
      saveState = "Erro";
      shell.notifyUser({
        title: "Falha ao salvar nota",
        detail: String(err.message || "Erro desconhecido"),
        module: "Knowledge",
        level: "danger",
      });
    }
    updateSaveBadge();
  }

  function scheduleSave(newContent) {
    if (!activeNote) return;
    activeNote.content = newContent;
    saveState = "Editando...";
    updateSaveBadge();
    if (saveTimer) clearTimeout(saveTimer);
    saveTimer = setTimeout(() => {
      persistCurrentNote();
    }, 650);
  }

  function updateSaveBadge() {
    const el = container.querySelector("#kv-save-state");
    if (el) {
      el.textContent = saveState;
      el.className = `badge ${saveState === "Erro" ? "badge-danger" : saveState === "Salvo" ? "badge-success" : "badge-warning"}`;
    }
  }

  function updateGitBadgeOnly() {
    const el = container.querySelector("#kv-git-top-pill");
    if (!el || !gitStatus.isRepo) return;
    const count = gitStatus.files?.length || 0;
    el.className = `kv-git-badge ${count > 0 ? "dirty" : ""}`;
    el.innerHTML = `
      <span class="material-symbols-outlined" style="font-size:14px;" aria-hidden="true">commit</span>
      <span>${esc(gitStatus.branch)}</span>
      <span>${count > 0 ? `${count} alt.` : "limpo"}</span>
    `;
  }

  function stopSims() {
    if (graphRaf) {
      cancelAnimationFrame(graphRaf);
      graphRaf = null;
    }
    graphAbort?.abort();
    graphAbort = null;
    canvasAbort?.abort();
    canvasAbort = null;
  }

  async function switchTab(tabId) {
    if (activeTab === "notes" && saveState === "Editando...") {
      await persistCurrentNote();
    }
    activeTab = tabId;
    if (isLive) {
      if (tabId === "books") booksState = await client.getBooks().catch(() => booksState);
      if (tabId === "bases") {
        const res = await client.getBases().catch(() => ({ bases: [] }));
        basesList = res.bases || [];
        if (!selectedBasePath && basesList[0]) selectedBasePath = basesList[0].path;
      }
      if (tabId === "canvas") {
        canvasPayload = await client.getCanvas(canvasPayload.current?.path || "").catch(() => canvasPayload);
      }
      if (tabId === "git") {
        const [st, lg] = await Promise.all([
          client.gitStatus().catch(() => gitStatus),
          client.gitLog(30).catch(() => ({ commits: [] })),
        ]);
        gitStatus = st;
        gitCommits = lg.commits || [];
        if (!gitDiffText && gitStatus.files?.[0]) {
          gitSelectedLabel = gitStatus.files[0].path;
          const d = await client.gitDiff({ path: gitSelectedLabel }).catch(() => ({ diff: "" }));
          gitDiffText = d.diff || "";
        }
      }
    }
    draw();
    animateInlineReveal(container.querySelector("#kv-vault-stage"), store, { y: 8, duration: 220 });
    animateElementPop(container.querySelector("#kv-vault-stage"), store);
  }

  function draw() {
    stopSims();
    if (liveEditor) {
      liveEditor.destroy();
      liveEditor = null;
    }

    const explorerOpen = store.state.prefs.knowledgeExplorerOpen !== false;
    const inspectorOpen = Boolean(store.state.prefs.knowledgeInspectorOpen) && activeTab === "notes";
    const widePage = Boolean(store.state.prefs.knowledgeWidePage);
    const notes = getWorkspaceNotes();
    const { root } = buildFolderTree(notes);
    const dirtyCount = gitStatus.files?.length || 0;

    container.innerHTML = `
      <div class="knowledge-workspace ${explorerOpen ? "" : "explorer-closed"} ${inspectorOpen ? "with-inspector" : ""}">
        ${
          explorerOpen
            ? `<aside class="vault-explorer" aria-label="Explorador do Vault">
                <div class="kv-explorer-head">
                  <div style="display:flex;align-items:center;gap:8px;min-width:0;">
                    <span class="kv-live-dot ${isLive ? "" : "fallback"}" title="${isLive ? esc(treeData.vaultPath) : "Modo fallback local"}"></span>
                    <div style="min-width:0;">
                      <span class="kicker" style="display:block;">VAULT REAL</span>
                      <strong style="display:block;font-size:var(--text-xs);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${esc(treeData.vaultName || "minha-mente")}</strong>
                    </div>
                  </div>
                  <div class="chip-row">
                    <button type="button" id="kv-btn-new-tpl" class="icon-btn" title="Criar nota via Template">
                      <span class="material-symbols-outlined" aria-hidden="true">auto_awesome</span>
                    </button>
                    <button type="button" id="kv-btn-new-note" class="icon-btn" title="Nova nota em branco">
                      <span class="material-symbols-outlined" aria-hidden="true">note_add</span>
                    </button>
                    <button type="button" id="kv-btn-refresh" class="icon-btn" title="Reindexar Vault">
                      <span class="material-symbols-outlined" aria-hidden="true">refresh</span>
                    </button>
                    <button type="button" id="kv-collapse-all-folders" class="icon-btn" title="Recolher todas as pastas" aria-label="Recolher todas as pastas">
                      <span class="material-symbols-outlined" aria-hidden="true">collapse_all</span>
                    </button>
                  </div>
                </div>

                <input id="kv-filter-input" class="field" placeholder="Buscar nota, pasta ou #tag..." value="${esc(fileQuery)}">

                <div class="kv-tree-scroll" id="kv-tree-scroll">
                  ${renderTreeNode(root, 0) || `<div class="lv-muted" style="padding:12px;">Nenhuma nota encontrada para "${esc(fileQuery)}".</div>`}
                </div>

                <div style="border-top:1px solid var(--border);padding-top:6px;display:flex;justify-content:space-between;align-items:center;" class="mono kicker">
                  <span>${notes.length} NOTAS</span>
                  <span style="color:var(--state-success);">.TRASH ATIVO</span>
                </div>
              </aside>`
            : ""
        }

        <div class="knowledge-main-col">
          <div class="kv-top-bar">
            <div class="kv-mode-tabs">
              <button type="button" id="kv-toggle-explorer" class="icon-btn" title="${explorerOpen ? "Recolher Explorador" : "Abrir Explorador"}">
                <span class="material-symbols-outlined" aria-hidden="true">${explorerOpen ? "left_panel_close" : "left_panel_open"}</span>
              </button>
              <button type="button" id="kv-toggle-immersive" class="icon-btn ${immersiveMode ? "active" : ""}" title="${immersiveMode ? "Sair do modo imersivo" : "Modo imersivo (estilo Obsidian)"}">
                <span class="material-symbols-outlined" aria-hidden="true">${immersiveMode ? "fullscreen_exit" : "fullscreen"}</span>
              </button>
              <button type="button" class="kv-pill-btn ${activeTab === "notes" ? "active" : ""}" data-kv-tab="notes">
                <span class="material-symbols-outlined" style="font-size:16px;" aria-hidden="true">edit_note</span>
                <span>Editor</span>
              </button>
              <a class="kv-pill-btn" href="#notes">Notas nativas</a>
              <a class="kv-pill-btn" href="#library">Documentos</a>
              <a class="kv-pill-btn" href="#explore">Explorar relações</a>
              <button type="button" class="kv-pill-btn ${activeTab === "books" ? "active" : ""}" data-kv-tab="books">
                <span class="material-symbols-outlined" style="font-size:16px;" aria-hidden="true">library_books</span>
                <span>Livros</span>
              </button>
              <button type="button" class="kv-pill-btn ${activeTab === "bases" ? "active" : ""}" data-kv-tab="bases">
                <span class="material-symbols-outlined" style="font-size:16px;" aria-hidden="true">table_chart</span>
                <span>Bases</span>
              </button>
              <button type="button" class="kv-pill-btn ${activeTab === "graph" ? "active" : ""}" data-kv-tab="graph">
                <span class="material-symbols-outlined" style="font-size:16px;" aria-hidden="true">hub</span>
                <span>Grafo</span>
              </button>
              <button type="button" class="kv-pill-btn ${activeTab === "canvas" ? "active" : ""}" data-kv-tab="canvas">
                <span class="material-symbols-outlined" style="font-size:16px;" aria-hidden="true">draw</span>
                <span>Canvas</span>
              </button>
              <button type="button" class="kv-pill-btn ${activeTab === "git" ? "active" : ""}" data-kv-tab="git">
                <span class="material-symbols-outlined" style="font-size:16px;" aria-hidden="true">history</span>
                <span>Git${dirtyCount > 0 ? ` (${dirtyCount})` : ""}</span>
              </button>
            </div>

            <div class="chip-row">
              ${
                gitStatus.isRepo
                  ? `<button type="button" id="kv-git-top-pill" class="kv-git-badge ${dirtyCount > 0 ? "dirty" : ""}" title="Status Git e Versionamento Temporizado">
                      <span class="material-symbols-outlined" style="font-size:14px;" aria-hidden="true">commit</span>
                      <span>${esc(gitStatus.branch || "main")}</span>
                      <span>${dirtyCount > 0 ? `${dirtyCount} alt.` : "limpo"}</span>
                    </button>`
                  : ""
              }
              <button type="button" id="kv-open-tpl-btn" class="btn btn-sm">+ Template</button>
              ${
                activeTab === "notes"
                  ? `<button type="button" id="kv-toggle-wide" class="icon-btn" title="${widePage ? "Largura de leitura" : "Tela cheia no texto"}">
                      <span class="material-symbols-outlined" aria-hidden="true">${widePage ? "compress" : "expand"}</span>
                    </button>
                    <button type="button" id="kv-toggle-inspector" class="icon-btn" title="Sumário e Backlinks">
                      <span class="material-symbols-outlined" aria-hidden="true">right_panel_open</span>
                    </button>`
                  : ""
              }
              ${
                activeNote?.obsidianUrl
                  ? `<a href="${esc(activeNote.obsidianUrl)}" class="btn btn-sm" title="Abrir no Obsidian Desktop">Obsidian ↗</a>`
                  : ""
              }
              <span id="kv-save-state" class="badge ${saveState === "Erro" ? "badge-danger" : saveState === "Salvo" ? "badge-success" : "badge-warning"}">${esc(saveState)}</span>
            </div>
          </div>

          <section id="kv-vault-stage" class="vault-stage">
            ${activeTab === "notes" ? renderEditorStage(widePage) : ""}
            ${activeTab === "books" ? renderBooksStage() : ""}
            ${activeTab === "bases" ? renderBasesStage() : ""}
            ${activeTab === "graph" ? renderGraphStage() : ""}
            ${activeTab === "canvas" ? renderCanvasStage() : ""}
            ${activeTab === "git" ? renderGitStage() : ""}
          </section>
        </div>

        ${
          inspectorOpen
            ? `<aside class="kv-inspector" aria-label="Inspetor da Nota">
                <div>
                  <span class="kicker" style="display:block;margin-bottom:6px;">SUMÁRIO DA NOTA</span>
                  <div id="kv-outline-list" style="display:flex;flex-direction:column;gap:2px;"></div>
                </div>
                <div style="border-top:1px solid var(--border);padding-top:10px;">
                  <span class="kicker" style="display:block;margin-bottom:6px;">BACKLINKS (${activeNote?.backlinks?.length || 0})</span>
                  <div style="display:flex;flex-direction:column;gap:4px;">
                    ${
                      activeNote?.backlinks?.length
                        ? activeNote.backlinks
                            .map((bl) => `<button type="button" class="vault-tree-item" data-jump-path="${esc(bl.path)}">${esc(bl.title)}</button>`)
                            .join("")
                        : `<span class="lv-muted">Nenhuma nota aponta para esta ainda.</span>`
                    }
                  </div>
                </div>
                <div style="border-top:1px solid var(--border);padding-top:10px;">
                  <span class="kicker" style="display:block;margin-bottom:6px;">LINKS DE SAÍDA (${activeNote?.links?.length || 0})</span>
                  <div class="chip-row">
                    ${
                      activeNote?.links?.length
                        ? activeNote.links.map((lk) => `<button type="button" class="chip" data-jump-wiki="${esc(lk)}">[[${esc(lk)}]]</button>`).join("")
                        : `<span class="lv-muted">Sem wikilinks nesta nota.</span>`
                    }
                  </div>
                </div>
              </aside>`
            : ""
        }
      </div>
      ${showTemplateModal ? renderTemplateModal() : ""}
      ${showNewNoteModal ? renderNewNoteModal() : ""}
      ${showBookModal ? renderBookSearchModal() : ""}
    `;

    bindCommonEvents();
    if (activeTab === "notes") bindEditorStage(widePage);
    if (activeTab === "books") bindBooksEvents();
    if (activeTab === "bases") bindBasesEvents();
    if (activeTab === "graph") initGraphSimulation();
    if (activeTab === "canvas") bindCanvasEvents();
    if (activeTab === "git") bindGitEvents();
  }

  function renderEditorStage(widePage) {
    if (!activeNote) {
      return `<div class="kv-panel-scroll"><div class="panel-quiet">Selecione uma nota no explorador ou crie a partir de um template, Senhor.</div></div>`;
    }
    return `
      <div class="kv-stage-subbar">
        <div class="mono" style="font-size:var(--text-xs);color:var(--text-muted);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">
          ${esc(activeNote.path)}
        </div>
        <div class="kv-format-strip">
          <button type="button" class="btn btn-sm btn-ghost" data-lv-insert="## Nova Seção" title="Inserir título H2">H2</button>
          <button type="button" class="btn btn-sm btn-ghost" data-lv-insert="**destaque**"><strong>B</strong></button>
          <button type="button" class="btn btn-sm btn-ghost" data-lv-insert="==marcado==">== ==</button>
          <button type="button" class="btn btn-sm btn-ghost" data-lv-insert="- [ ] Nova tarefa">Check</button>
          <button type="button" class="btn btn-sm btn-ghost" data-lv-insert="> [!note] Nota\n> Conteúdo">Callout</button>
          <button type="button" class="btn btn-sm btn-ghost" data-lv-insert="| Coluna A | Coluna B |\n| --- | --- |\n| Valor 1 | Valor 2 |">+ Tabela</button>
          <button type="button" class="btn btn-sm btn-ghost" data-lv-insert="\`\`\`tabs\ntab: Aba 1\nConteúdo\ntab: Aba 2\n\n\`\`\`">Tabs</button>
          <button type="button" class="btn btn-sm" id="kv-toggle-source" title="Alternar entre Live Preview e Markdown Bruto">Fonte &lt;/&gt;</button>
          <details class="kv-note-menu">
            <summary class="icon-btn" title="Mais opções da nota" aria-label="Mais opções da nota"><span class="material-symbols-outlined" aria-hidden="true">more_horiz</span></summary>
            <div class="panel kv-note-menu-popover"><button type="button" class="btn btn-sm btn-ghost" id="kv-note-properties">Ver propriedades da nota</button></div>
          </details>
          <button type="button" class="btn btn-sm btn-primary" id="kv-save-now">Salvar</button>
          ${isLive ? `<button type="button" class="icon-btn" id="kv-trash-note" title="Mover nota para .trash"><span class="material-symbols-outlined" style="font-size:16px;" aria-hidden="true">delete</span></button>` : ""}
        </div>
      </div>
      <div class="kv-editor-scroll">
        <div id="kv-live-editor-mount" class="kv-editor-inner ${widePage ? "wide" : ""}"></div>
      </div>
    `;
  }

  function renderBooksStage() {
    const books = booksState.books || [];
    const q = bookSearchQuery.trim().toLowerCase();
    const filtered = books.filter((b) => {
      if (bookStatusFilter !== "all" && b.status !== bookStatusFilter) return false;
      if (!q) return true;
      return b.title.toLowerCase().includes(q) || b.author.toLowerCase().includes(q) || b.category.toLowerCase().includes(q);
    });
    const countReading = books.filter((b) => b.status === "lendo").length;
    const countDone = books.filter((b) => b.status === "lido").length;
    const countTodo = books.filter((b) => b.status === "a ler").length;
    const totalPages = books.reduce((acc, b) => acc + (Number(b.totalPages) || 0), 0);

    return `
      <div class="kv-stage-subbar">
        <div class="chip-row">
          <button type="button" class="chip ${bookStatusFilter === "all" ? "active" : ""}" data-bk-filter="all">Todos (${books.length})</button>
          <button type="button" class="chip ${bookStatusFilter === "lendo" ? "active" : ""}" data-bk-filter="lendo">Lendo (${countReading})</button>
          <button type="button" class="chip ${bookStatusFilter === "a ler" ? "active" : ""}" data-bk-filter="a ler">A ler (${countTodo})</button>
          <button type="button" class="chip ${bookStatusFilter === "lido" ? "active" : ""}" data-bk-filter="lido">Lidos (${countDone})</button>
        </div>
        <div class="chip-row">
          <input id="kv-book-search-inp" class="field" style="width:220px;" placeholder="Filtrar biblioteca..." value="${esc(bookSearchQuery)}">
          <button type="button" id="kv-open-book-modal" class="btn btn-sm btn-primary">+ Buscar e Adicionar Livro</button>
        </div>
      </div>
      <div class="kv-panel-scroll">
        <div class="chip-row" style="justify-content:space-between;">
          <span class="kicker">ESTANTE DO VAULT (${esc(booksState.folder)})</span>
          <span class="mono" style="font-size:var(--text-xs);color:var(--text-muted);">${totalPages.toLocaleString("pt-BR")} páginas catalogadas</span>
        </div>
        <div class="kv-books-grid">
          ${
            filtered.length
              ? filtered
                  .map(
                    (b) => `
                  <article class="kv-book-card">
                    <div class="kv-book-top">
                      ${
                        b.cover
                          ? `<img class="kv-book-cover" src="${esc(b.cover)}" alt="${esc(b.title)}" loading="lazy">`
                          : `<div class="kv-book-cover" style="display:grid;place-items:center;"><span class="material-symbols-outlined">menu_book</span></div>`
                      }
                      <div style="min-width:0;flex:1;">
                        <strong style="display:block;font-size:var(--text-sm);line-height:1.25;">${esc(b.title)}</strong>
                        <span style="display:block;font-size:var(--text-xs);color:var(--text-soft);margin-top:3px;">${esc(b.author)}</span>
                        <div class="chip-row" style="margin-top:6px;">
                          <span class="badge">${esc(b.category)}</span>
                          ${b.totalPages ? `<span class="mono" style="font-size:10px;color:var(--text-muted);">${esc(b.totalPages)}p</span>` : ""}
                        </div>
                      </div>
                    </div>
                    <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-top:auto;padding-top:6px;border-top:1px solid var(--border);">
                      <select class="field" data-book-status="${esc(b.path)}" style="padding:3px 6px;font-size:11px;width:auto;">
                        <option value="a ler" ${b.status === "a ler" ? "selected" : ""}>a ler</option>
                        <option value="lendo" ${b.status === "lendo" ? "selected" : ""}>lendo</option>
                        <option value="lido" ${b.status === "lido" ? "selected" : ""}>lido</option>
                      </select>
                      <button type="button" class="btn btn-sm" data-open-book-note="${esc(b.path)}">Abrir Nota</button>
                    </div>
                  </article>`
                  )
                  .join("")
              : `<div class="panel-quiet">Nenhum livro encontrado para este filtro.</div>`
          }
        </div>
      </div>
    `;
  }

  function renderBasesStage() {
    const current = basesList.find((b) => b.path === selectedBasePath) || basesList[0];
    const q = baseQuery.trim().toLowerCase();
    const rows = (current?.rows || []).filter((r) => {
      if (!q) return true;
      return r.title.toLowerCase().includes(q) || Object.values(r.fields || {}).some((v) => String(v).toLowerCase().includes(q));
    });

    return `
      <div class="kv-stage-subbar">
        <div class="chip-row">
          ${basesList
            .map(
              (b) => `<button type="button" class="chip ${current?.path === b.path ? "active" : ""}" data-select-base="${esc(b.path)}">${esc(b.name)}</button>`
            )
            .join("")}
        </div>
        <div class="chip-row">
          <input id="kv-base-filter" class="field" style="width:200px;" placeholder="Filtrar registros..." value="${esc(baseQuery)}">
          <button type="button" class="btn btn-sm" id="kv-base-mode">${baseViewMode === "table" ? "Ver Cards" : "Ver Tabela"}</button>
        </div>
      </div>
      <div class="kv-panel-scroll">
        ${
          !current
            ? `<div class="panel-quiet">Nenhum arquivo .base encontrado no vault.</div>`
            : baseViewMode === "cards"
              ? `<div class="kv-books-grid">
                  ${rows
                    .map(
                      (r) => `
                    <div class="kv-book-card">
                      <strong>${esc(r.title)}</strong>
                      <span class="mono" style="font-size:11px;color:var(--text-muted);">${esc(r.folder)}</span>
                      <div style="display:flex;flex-direction:column;gap:3px;font-size:var(--text-xs);">
                        ${current.columns.map((c) => `<div><span class="kicker">${esc(c)}:</span> ${esc(String(r.fields[c] || "-"))}</div>`).join("")}
                      </div>
                      <button type="button" class="btn btn-sm" data-open-base-note="${esc(r.path)}">Abrir Nota</button>
                    </div>`
                    )
                    .join("")}
                </div>`
              : `<div class="lv-table-scroll">
                  <table class="lv-table">
                    <thead>
                      <tr>
                        <th>Nota</th>
                        ${current.columns.map((c) => `<th>${esc(c)}</th>`).join("")}
                      </tr>
                    </thead>
                    <tbody>
                      ${rows
                        .map(
                          (r) => `
                        <tr>
                          <td><button type="button" class="lv-wikilink" data-open-base-note="${esc(r.path)}">${esc(r.title)}</button></td>
                          ${current.columns.map((c) => `<td>${esc(String(r.fields[c] || "-"))}</td>`).join("")}
                        </tr>`
                        )
                        .join("")}
                    </tbody>
                  </table>
                </div>`
        }
      </div>
    `;
  }

  function renderGraphStage() {
    const notes = getWorkspaceNotes().filter((note) => note.ext === ".md");
    const groups = [...new Set(notes.map((note) => String(note.tags?.[0] || "Sem tag")))].sort((a, b) => a.localeCompare(b, "pt-BR"));
    return `
      <div class="kv-stage-subbar">
        <div class="chip-row">
          <button type="button" class="chip ${graphScope === "neighborhood" ? "active" : ""}" data-gr-scope="neighborhood">Vizinhança (1-2 saltos)</button>
          <button type="button" class="chip ${graphScope === "folder" ? "active" : ""}" data-gr-scope="folder">Pasta Atual</button>
          <button type="button" class="chip ${graphScope === "global" ? "active" : ""}" data-gr-scope="global">Todas as notas (${notes.length})</button>
        </div>
        <div class="chip-row">
          <button type="button" id="gr-zoom-out" class="btn btn-sm">-</button>
          <button type="button" id="gr-zoom-reset" class="btn btn-sm">${Math.round(graphZoom * 100)}%</button>
          <button type="button" id="gr-zoom-in" class="btn btn-sm">+</button>
          <button type="button" id="gr-open-editor" class="btn btn-sm btn-primary">Abrir no Editor</button>
        </div>
      </div>
      <div class="chip-row" style="padding:4px 12px;flex-wrap:wrap;" aria-label="Grupos por tag">
        ${groups.map((tag) => `<span class="badge" style="border-color:${graphTagColor(tag)};color:${graphTagColor(tag)};">● ${esc(tag)}</span>`).join("")}
      </div>
      <div class="kv-panel-scroll" style="padding:var(--space-2);">
        <div class="graph-stage">
          <canvas id="kv-graph-canvas" style="width:100%;height:100%;display:block;"></canvas>
        </div>
      </div>
    `;
  }

  function graphTagColor(tag) {
    const palette = ["#5dd6c0", "#ff9f43", "#8da2fb", "#e879f9", "#f87171", "#a3e635", "#38bdf8", "#fbbf24", "#fb7185", "#c084fc"];
    let hash = 0;
    for (const char of String(tag || "Sem tag")) hash = (hash * 31 + char.charCodeAt(0)) | 0;
    return palette[Math.abs(hash) % palette.length];
  }

  function renderCanvasStage() {
    const files = canvasPayload.files || [];
    const cur = canvasPayload.current;
    const nodes = cur?.nodes || [];
    const edges = cur?.edges || [];

    return `
      <div class="kv-stage-subbar">
        <div class="chip-row">
          ${files
            .map(
              (f) => `<button type="button" class="chip ${cur?.path === f.path ? "active" : ""}" data-select-canvas="${esc(f.path)}">${esc(f.name)}</button>`
            )
            .join("")}
        </div>
        <div class="chip-row">
          <button type="button" id="cv-add-node" class="btn btn-sm">+ Card</button>
          <button type="button" id="cv-zoom-out" class="btn btn-sm">-</button>
          <button type="button" id="cv-zoom-reset" class="btn btn-sm">${Math.round(canvasScale * 100)}%</button>
          <button type="button" id="cv-zoom-in" class="btn btn-sm">+</button>
          ${cur && isLive ? `<button type="button" id="cv-save-canvas" class="btn btn-sm btn-primary">Salvar Canvas</button>` : ""}
        </div>
      </div>
      <div class="kv-panel-scroll" style="padding:var(--space-2);">
        <div id="kv-canvas-board" class="canvas-board" tabindex="0" role="application" aria-label="Canvas. Use Ctrl mais roda do mouse para ajustar o zoom.">
          <div id="kv-canvas-world" style="position:absolute;inset:0;transform:translate(${canvasPan.x}px,${canvasPan.y}px) scale(${canvasScale});transform-origin:0 0;">
            <svg id="kv-canvas-svg" style="position:absolute;left:-4000px;top:-4000px;width:8000px;height:8000px;pointer-events:none;overflow:visible;">
              ${edges
                .map((e) => {
                  const a = nodes.find((n) => n.id === e.fromNode);
                  const b = nodes.find((n) => n.id === e.toNode);
                  if (!a || !b) return "";
                  const x1 = a.x + (a.width || 240) / 2 + 4000;
                  const y1 = a.y + (a.height || 80) / 2 + 4000;
                  const x2 = b.x + (b.width || 240) / 2 + 4000;
                  const y2 = b.y + (b.height || 80) / 2 + 4000;
                  const mx = (x1 + x2) / 2;
                  return `<path d="M ${x1} ${y1} C ${mx} ${y1}, ${mx} ${y2}, ${x2} ${y2}" fill="none" stroke="var(--accent-hex)" stroke-opacity="0.58" stroke-width="2" />`;
                })
                .join("")}
            </svg>
            ${nodes
              .map((cn) => {
                const label = cn.type === "file" ? `[[${cn.file || ""}]]` : cn.text || "";
                const wikiMatch = label.match(/\[\[([^\]]+)\]\]/);
                return `
                  <div class="canvas-node" data-canvas-id="${esc(cn.id)}" style="left:${cn.x}px;top:${cn.y}px;width:${cn.width || 240}px;min-height:${cn.height || 64}px;">
                    <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;margin-bottom:4px;">
                      <span class="kicker">${esc(cn.type || "text")}</span>
                      ${wikiMatch ? `<button type="button" class="btn btn-sm btn-ghost" data-canvas-open-wiki="${esc(wikiMatch[1])}">Abrir</button>` : ""}
                    </div>
                    <div class="canvas-node-text" data-canvas-edit="${esc(cn.id)}" style="font-size:var(--text-xs);white-space:pre-wrap;line-height:1.45;">${esc(sanitizeNodeText(label))}</div>
                  </div>`;
              })
              .join("")}
          </div>
        </div>
      </div>
    `;
  }

  function renderGitStage() {
    const ab = gitStatus.autoBackup || {};
    const files = gitStatus.files || [];
    const formattedDiff = (gitDiffText || "Selecione um arquivo alterado ou commit no painel esquerdo para visualizar o diff.")
      .split("\n")
      .map((line) => {
        if (line.startsWith("+") && !line.startsWith("+++")) return `<span class="diff-add">${esc(line)}</span>`;
        if (line.startsWith("-") && !line.startsWith("---")) return `<span class="diff-del">${esc(line)}</span>`;
        if (line.startsWith("@@") || line.startsWith("diff ") || line.startsWith("commit ")) return `<span class="diff-hdr">${esc(line)}</span>`;
        return esc(line);
      })
      .join("\n");

    return `
      <div class="kv-stage-subbar">
        <div class="chip-row">
          <span class="badge badge-accent">Branch: ${esc(gitStatus.branch || "main")}</span>
          <span class="badge">${files.length} alterações pendentes</span>
          ${gitStatus.ahead ? `<span class="badge">↑${gitStatus.ahead} ahead</span>` : ""}
          ${gitStatus.behind ? `<span class="badge badge-warning">↓${gitStatus.behind} behind</span>` : ""}
        </div>
        <div class="chip-row">
          <button type="button" class="btn btn-sm" id="git-btn-pull" ${gitBusy ? "disabled" : ""}>Pull</button>
          <button type="button" class="btn btn-sm" id="git-btn-push" ${gitBusy ? "disabled" : ""}>Push</button>
          <button type="button" class="btn btn-sm" id="git-btn-sync" ${gitBusy ? "disabled" : ""}>Sincronizar</button>
          <button type="button" class="btn btn-sm btn-primary" id="git-btn-snapshot" ${gitBusy ? "disabled" : ""}>Commit Snapshot</button>
        </div>
      </div>

      <div class="kv-panel-scroll">
        <!-- Versionamento Temporizado (Obsidian Git transportado) -->
        <div class="panel-quiet" style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:10px;">
          <div>
            <strong style="display:block;font-size:var(--text-sm);">Versionamento Temporizado (Obsidian Git)</strong>
            <span style="font-size:var(--text-xs);color:var(--text-muted);">
              Último: ${esc(ab.lastResult || "Aguardando")} ${ab.nextRun ? `| Próximo ciclo: ${esc(ab.nextRun.slice(11, 19))}` : ""}
            </span>
          </div>
          <div class="chip-row">
            <label class="chip" style="cursor:pointer;">
              <input type="checkbox" id="git-ab-enabled" ${ab.enabled ? "checked" : ""}>
              <span>Auto-Backup</span>
            </label>
            <select id="git-ab-interval" class="field" style="width:auto;padding:4px 8px;">
              ${[5, 10, 15, 30, 60]
                .map((m) => `<option value="${m}" ${Number(ab.intervalMinutes) === m ? "selected" : ""}>A cada ${m} min</option>`)
                .join("")}
            </select>
            <label class="chip" style="cursor:pointer;">
              <input type="checkbox" id="git-ab-push" ${ab.autoPush ? "checked" : ""}>
              <span>Auto-Push</span>
            </label>
          </div>
        </div>

        <div class="kv-git-grid">
          <div style="display:flex;flex-direction:column;gap:10px;min-height:0;">
            <div class="panel-quiet" style="display:flex;flex-direction:column;gap:8px;">
              <span class="kicker">MENSAGEM DE COMMIT</span>
              <input id="git-commit-msg" class="field" placeholder="Padrão: vault backup: data e hora" value="${esc(gitCommitMsg)}">
              <button type="button" id="git-btn-commit-msg" class="btn btn-sm btn-primary" ${gitBusy ? "disabled" : ""}>Fazer Commit de Tudo</button>
            </div>

            <div class="panel-quiet" style="display:flex;flex-direction:column;gap:4px;max-height:220px;overflow-y:auto;">
              <span class="kicker">ALTERAÇÕES PENDENTES (${files.length})</span>
              ${
                files.length
                  ? files
                      .map(
                        (f) => `
                    <button type="button" class="vault-tree-item ${gitSelectedLabel === f.path ? "active" : ""}" data-git-diff-path="${esc(f.path)}">
                      <span class="badge">${esc(f.status)}</span>
                      <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(f.path)}</span>
                    </button>`
                      )
                      .join("")
                  : `<span class="lv-muted">Working tree limpo, Senhor.</span>`
              }
            </div>

            <div class="panel-quiet" style="display:flex;flex-direction:column;gap:4px;max-height:280px;overflow-y:auto;">
              <span class="kicker">HISTÓRICO RECENTE</span>
              ${gitCommits
                .map(
                  (c) => `
                <button type="button" class="vault-tree-item ${gitSelectedLabel === c.shortHash ? "active" : ""}" data-git-commit="${esc(c.hash)}" data-git-short="${esc(c.shortHash)}">
                  <span class="mono" style="color:var(--accent);font-size:11px;">${esc(c.shortHash)}</span>
                  <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;flex:1;">${esc(c.message)}</span>
                  <span class="mono" style="font-size:10px;color:var(--text-muted);">${esc(c.relative)}</span>
                </button>`
                )
                .join("")}
            </div>
          </div>

          <div style="display:flex;flex-direction:column;gap:6px;min-height:0;">
            <div style="display:flex;justify-content:space-between;align-items:center;">
              <span class="kicker">DIFF: ${esc(gitSelectedLabel || "Nenhum selecionado")}</span>
            </div>
            <pre class="kv-diff-pre">${formattedDiff}</pre>
          </div>
        </div>
      </div>
    `;
  }

  function renderTemplateModal() {
    const sel = templatesList.find((t) => t.path === selectedTemplatePath) || templatesList[0];
    return `
      <div class="kv-modal-backdrop" id="kv-tpl-backdrop">
        <form class="kv-modal-card" id="kv-tpl-form">
          <div class="kv-explorer-head">
            <div>
              <span class="kicker">TEMPLATES DO VAULT (TEMPLATER)</span>
              <strong style="display:block;font-size:var(--text-base);">Criar Nota Automática</strong>
            </div>
            <button type="button" class="icon-btn" id="kv-tpl-close">
              <span class="material-symbols-outlined">close</span>
            </button>
          </div>

          <div>
            <label class="kicker" style="display:block;margin-bottom:4px;">ESCOLHER TEMPLATE</label>
            <select id="kv-tpl-select" class="field">
              ${templatesList
                .map(
                  (t) => `<option value="${esc(t.path)}" ${sel?.path === t.path ? "selected" : ""}>${t.isBlock ? "[Bloco] " : ""}${esc(t.name)} (${esc(t.defaultFolder)})</option>`
                )
                .join("")}
            </select>
          </div>

          <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;">
            <div>
              <label class="kicker" style="display:block;margin-bottom:4px;">TÍTULO DA NOTA</label>
              <input id="kv-tpl-title" class="field" placeholder="Ex: Estudo de Sistemas Distribuídos" value="${esc(tplTitle)}" required>
            </div>
            <div>
              <label class="kicker" style="display:block;margin-bottom:4px;">PASTA DE DESTINO</label>
              <input id="kv-tpl-folder" class="field" value="${esc(tplFolder || sel?.defaultFolder || "00 Entrada")}">
            </div>
          </div>

          ${
            sel
              ? `<div>
                  <span class="kicker" style="display:block;margin-bottom:4px;">PRÉVIA DO TEMPLATE</span>
                  <pre class="lv-code mono" style="max-height:150px;background:var(--surface-low);padding:8px;border-radius:6px;border:1px solid var(--border);">${esc(sel.preview)}</pre>
                </div>`
              : ""
          }

          <div style="display:flex;justify-content:flex-end;gap:8px;">
            <button type="button" class="btn btn-sm btn-ghost" id="kv-tpl-cancel">Cancelar</button>
            <button type="submit" class="btn btn-sm btn-primary">Criar & Abrir no Live Preview</button>
          </div>
        </form>
      </div>`;
  }

  function renderNewNoteModal() {
    return `
      <div class="kv-modal-backdrop" id="kv-new-backdrop">
        <form class="kv-modal-card" id="kv-new-form" style="width:min(460px,94vw);">
          <div class="kv-explorer-head">
            <strong style="font-size:var(--text-base);">Nova Nota no Vault</strong>
            <button type="button" class="icon-btn" id="kv-new-close"><span class="material-symbols-outlined">close</span></button>
          </div>
          <div>
            <label class="kicker" style="display:block;margin-bottom:4px;">TÍTULO</label>
            <input id="kv-new-title-inp" class="field" placeholder="Ex: Arquitetura Neural" value="${esc(newNoteTitle)}" required>
          </div>
          <div>
            <label class="kicker" style="display:block;margin-bottom:4px;">PASTA</label>
            <input id="kv-new-folder-inp" class="field" value="${esc(newNoteFolder)}">
          </div>
          <div style="display:flex;justify-content:flex-end;gap:8px;">
            <button type="button" class="btn btn-sm btn-ghost" id="kv-new-cancel">Cancelar</button>
            <button type="submit" class="btn btn-sm btn-primary">Criar Nota</button>
          </div>
        </form>
      </div>`;
  }

  function renderBookSearchModal() {
    return `
      <div class="kv-modal-backdrop" id="kv-bk-backdrop">
        <div class="kv-modal-card">
          <div class="kv-explorer-head">
            <div>
              <span class="kicker">BOOK SEARCH + TEMPLATES/TPL LIVROS.MD</span>
              <strong style="display:block;font-size:var(--text-base);">Buscar Livro & Adicionar ao Vault</strong>
            </div>
            <button type="button" class="icon-btn" id="kv-bk-close"><span class="material-symbols-outlined">close</span></button>
          </div>

          <form id="kv-bk-search-form" style="display:flex;gap:8px;">
            <input id="kv-bk-q" class="field" placeholder="Título, autor ou ISBN..." value="${esc(onlineBookQuery)}" required>
            <button type="submit" class="btn btn-sm btn-primary">${onlineBookLoading ? "Buscando..." : "Buscar"}</button>
          </form>

          <div style="display:flex;flex-direction:column;gap:8px;max-height:420px;overflow-y:auto;">
            ${
              onlineBookLoading
                ? `<div class="panel-quiet">Consultando Google Books / Open Library...</div>`
                : onlineBookResults.length
                  ? onlineBookResults
                      .map(
                        (bk, idx) => `
                      <div class="panel-quiet" style="display:flex;gap:12px;align-items:center;">
                        ${
                          bk.coverUrl
                            ? `<img src="${esc(bk.coverUrl)}" style="width:48px;height:70px;object-fit:cover;border-radius:4px;" alt="">`
                            : `<div style="width:48px;height:70px;display:grid;place-items:center;background:var(--surface-high);border-radius:4px;"><span class="material-symbols-outlined">book</span></div>`
                        }
                        <div style="flex:1;min-width:0;">
                          <strong style="display:block;font-size:var(--text-sm);">${esc(bk.title)}</strong>
                          <span style="display:block;font-size:var(--text-xs);color:var(--text-soft);">${esc(bk.author)} · ${esc(bk.totalPage || "?")} pág.</span>
                        </div>
                        <button type="button" class="btn btn-sm btn-primary" data-add-online-book="${idx}">Adicionar</button>
                      </div>`
                      )
                      .join("")
                  : `<span class="lv-muted">Digite um título acima para buscar e gerar a nota automaticamente em 03 Estudos/Livros/.</span>`
            }
          </div>
        </div>
      </div>`;
  }

  function bindCommonEvents() {
    container.querySelector("#kv-toggle-explorer")?.addEventListener("click", () => {
      const opening = store.state.prefs.knowledgeExplorerOpen === false;
      store.updatePrefs({ knowledgeExplorerOpen: !(store.state.prefs.knowledgeExplorerOpen !== false) });
      draw();
      if (opening) animateInlineReveal(container.querySelector(".vault-explorer"), store, { y: 0, duration: 220 });
    });
    container.querySelector("#kv-toggle-immersive")?.addEventListener("click", () => {
      immersiveMode = !immersiveMode;
      document.body.classList.toggle("kv-immersive", immersiveMode);
      draw();
    });
    container.querySelector("#kv-toggle-wide")?.addEventListener("click", () => {
      store.updatePrefs({ knowledgeWidePage: !store.state.prefs.knowledgeWidePage });
      draw();
    });
    container.querySelector("#kv-toggle-inspector")?.addEventListener("click", () => {
      const opening = !store.state.prefs.knowledgeInspectorOpen;
      store.updatePrefs({ knowledgeInspectorOpen: !store.state.prefs.knowledgeInspectorOpen });
      draw();
      if (opening) animateInlineReveal(container.querySelector(".kv-inspector"), store, { y: 0, duration: 220 });
    });
    container.querySelector("#kv-git-top-pill")?.addEventListener("click", () => switchTab("git"));

    container.querySelectorAll("[data-kv-tab]").forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.getAttribute("data-kv-tab")));
    });

    container.querySelector("#kv-filter-input")?.addEventListener("input", (e) => {
      fileQuery = e.target.value;
      draw();
      const inp = container.querySelector("#kv-filter-input");
      inp?.focus();
      inp?.setSelectionRange(fileQuery.length, fileQuery.length);
    });

    container.querySelectorAll("[data-toggle-folder]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const p = btn.getAttribute("data-toggle-folder");
        if (expandedFolders.has(p)) expandedFolders.delete(p);
        else expandedFolders.add(p);
        draw();
      });
    });

    container.querySelector("#kv-collapse-all-folders")?.addEventListener("click", () => {
      fileQuery = "";
      expandedFolders.clear();
      draw();
    });

    container.querySelectorAll("[data-open-path]").forEach((btn) => {
      btn.addEventListener("click", () => openNote(btn.getAttribute("data-open-path")));
    });

    container.querySelectorAll("[data-jump-path]").forEach((btn) => {
      btn.addEventListener("click", () => openNote(btn.getAttribute("data-jump-path")));
    });
    container.querySelectorAll("[data-jump-wiki]").forEach((btn) => {
      btn.addEventListener("click", () => openNote(btn.getAttribute("data-jump-wiki")));
    });

    container.querySelector("#kv-btn-refresh")?.addEventListener("click", async () => {
      if (isLive) {
        treeData = await client.getTree(true);
        draw();
      }
    });

    // Template modal triggers
    const openTplModal = async () => {
      if (isLive && !templatesList.length) {
        const res = await client.getTemplates().catch(() => ({ templates: [] }));
        templatesList = res.templates || [];
      }
      if (!selectedTemplatePath && templatesList[0]) {
        selectedTemplatePath = templatesList[0].path;
        tplFolder = templatesList[0].defaultFolder || "00 Entrada";
      }
      showTemplateModal = true;
      draw();
    };
    container.querySelector("#kv-btn-new-tpl")?.addEventListener("click", openTplModal);
    container.querySelector("#kv-open-tpl-btn")?.addEventListener("click", openTplModal);
    container.querySelector("#kv-tpl-backdrop")?.addEventListener("click", (e) => {
      if (e.target.id === "kv-tpl-backdrop") { showTemplateModal = false; draw(); }
    });
    container.querySelector("#kv-tpl-close")?.addEventListener("click", () => { showTemplateModal = false; draw(); });
    container.querySelector("#kv-tpl-cancel")?.addEventListener("click", () => { showTemplateModal = false; draw(); });
    container.querySelector("#kv-tpl-select")?.addEventListener("change", (e) => {
      selectedTemplatePath = e.target.value;
      const found = templatesList.find((t) => t.path === selectedTemplatePath);
      if (found) tplFolder = found.defaultFolder || "00 Entrada";
      draw();
    });
    container.querySelector("#kv-tpl-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const title = container.querySelector("#kv-tpl-title")?.value.trim();
      const folder = container.querySelector("#kv-tpl-folder")?.value.trim();
      if (!title) return;
      if (isLive && selectedTemplatePath) {
        const created = await client.createFromTemplate({
          templatePath: selectedTemplatePath,
          title,
          folder,
        });
        treeData = await client.getTree(true);
        showTemplateModal = false;
        tplTitle = "";
        await openNote(created.path);
        shell.notifyUser({
          title: "Nota criada via Template",
          detail: created.path,
          module: "Knowledge",
          level: "success",
        });
      }
    });

    // New blank note modal
    container.querySelector("#kv-btn-new-note")?.addEventListener("click", () => {
      showNewNoteModal = true;
      draw();
    });
    container.querySelector("#kv-new-backdrop")?.addEventListener("click", (e) => {
      if (e.target.id === "kv-new-backdrop") { showNewNoteModal = false; draw(); }
    });
    container.querySelector("#kv-new-close")?.addEventListener("click", () => { showNewNoteModal = false; draw(); });
    container.querySelector("#kv-new-cancel")?.addEventListener("click", () => { showNewNoteModal = false; draw(); });
    container.querySelector("#kv-new-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const title = container.querySelector("#kv-new-title-inp")?.value.trim();
      const folder = container.querySelector("#kv-new-folder-inp")?.value.trim() || "00 Entrada";
      if (!title) return;
      const cleanName = title.endsWith(".md") ? title : `${title}.md`;
      const relPath = `${folder.replace(/\/+$/, "")}/${cleanName}`;
      if (isLive) {
        await client.createNote(relPath, `# ${cleanName.replace(/\.md$/, "")}\n\n`, false);
        treeData = await client.getTree(true);
        showNewNoteModal = false;
        newNoteTitle = "";
        await openNote(relPath);
      } else {
        const id = "note-" + Date.now();
        store.state.notes.unshift({
          id,
          title: cleanName,
          folder,
          status: "RASCUNHO",
          tags: ["nota"],
          updated: "agora",
          links: [],
          content: `# ${cleanName.replace(/\.md$/, "")}\n\n`,
        });
        store.notify("notes");
        showNewNoteModal = false;
        await openNote(relPath);
      }
    });
  }

  function renderOutlineList(headings) {
    const outEl = container.querySelector("#kv-outline-list");
    if (!outEl) return;
    if (!headings.length) {
      outEl.innerHTML = `<span class="lv-muted">Sem cabeçalhos na nota.</span>`;
      return;
    }
    outEl.innerHTML = headings
      .map(
        (h) =>
          `<button type="button" class="kv-outline-btn" data-outline-idx="${h.blockIdx}" style="padding-left:${(h.level - 1) * 10 + 6}px;">${esc(h.text)}</button>`
      )
      .join("");
    outEl.querySelectorAll("[data-outline-idx]").forEach((btn) => {
      btn.addEventListener("click", () => {
        liveEditor?.scrollToHeading(Number(btn.getAttribute("data-outline-idx")));
      });
    });
  }

  function bindEditorStage() {
    const mountEl = container.querySelector("#kv-live-editor-mount");
    if (!mountEl || !activeNote) return;

    liveEditor = mountLiveMarkdownEditor(mountEl, {
      content: activeNote.content,
      hiddenProperties: vaultInfo?.hiddenProperties || ["banner_position", "cssclasses"],
      queryPages: getWorkspaceNotes().map((note) => ({
        ...note,
        content: note.path === activeNote.path ? activeNote.content : (note.content || ""),
        frontmatter: note.frontmatter || {},
      })),
      resolveAsset: (ref) => client.assetUrl(ref),
      onChange: (newText) => {
        scheduleSave(newText);
      },
      onOutlineChange: (headings) => {
        currentOutline = headings;
        renderOutlineList(headings);
      },
      onOpenLink: (target) => openNote(target),
      onTagClick: (tag) => {
        fileQuery = `#${tag}`;
        if (store.state.prefs.knowledgeExplorerOpen === false) {
          store.updatePrefs({ knowledgeExplorerOpen: true });
        }
        draw();
      },
    });
    renderOutlineList(currentOutline);

    container.querySelectorAll("[data-lv-insert]").forEach((btn) => {
      btn.addEventListener("click", () => {
        liveEditor?.insertSnippet(btn.getAttribute("data-lv-insert"));
      });
    });

    container.querySelector("#kv-note-properties")?.addEventListener("click", () => {
      container.querySelector(".kv-note-menu")?.removeAttribute("open");
      liveEditor?.setPropertiesOpen(true);
    });

    container.querySelector("#kv-toggle-source")?.addEventListener("click", (e) => {
      if (!liveEditor) return;
      const next = !liveEditor.getSourceMode();
      liveEditor.setSourceMode(next);
      e.currentTarget.classList.toggle("btn-primary", next);
    });

    container.querySelector("#kv-save-now")?.addEventListener("click", () => persistCurrentNote());

    container.querySelector("#kv-trash-note")?.addEventListener("click", async () => {
      if (!isLive || !activeNote) return;
      if (!window.confirm(`Mover "${activeNote.name}" para a pasta .trash do vault?`)) return;
      await client.deleteNote(activeNote.path);
      treeData = await client.getTree(true);
      const next = treeData.files.find((f) => f.ext === ".md");
      activeNote = null;
      if (next) await openNote(next.path);
      else draw();
      shell.notifyUser({
        title: "Nota movida para .trash",
        detail: "Operação segura concluída, Senhor.",
        module: "Knowledge",
        level: "info",
      });
    });
  }

  function bindBooksEvents() {
    container.querySelectorAll("[data-bk-filter]").forEach((btn) => {
      btn.addEventListener("click", () => {
        bookStatusFilter = btn.getAttribute("data-bk-filter");
        draw();
      });
    });
    container.querySelector("#kv-book-search-inp")?.addEventListener("input", (e) => {
      bookSearchQuery = e.target.value;
      draw();
      const inp = container.querySelector("#kv-book-search-inp");
      inp?.focus();
      inp?.setSelectionRange(bookSearchQuery.length, bookSearchQuery.length);
    });
    container.querySelectorAll("[data-book-status]").forEach((sel) => {
      sel.addEventListener("change", async () => {
        const path = sel.getAttribute("data-book-status");
        const status = sel.value;
        await client.updateBookStatus({ path, status });
        booksState = await client.getBooks();
        shell.notifyUser({ title: "Status de leitura atualizado", detail: `${path} → ${status}`, module: "Knowledge", level: "success" });
        draw();
      });
    });
    container.querySelectorAll("[data-open-book-note]").forEach((btn) => {
      btn.addEventListener("click", () => openNote(btn.getAttribute("data-open-book-note")));
    });
    container.querySelector("#kv-open-book-modal")?.addEventListener("click", () => {
      showBookModal = true;
      draw();
    });
    container.querySelector("#kv-bk-backdrop")?.addEventListener("click", (e) => {
      if (e.target.id === "kv-bk-backdrop") { showBookModal = false; draw(); }
    });
    container.querySelector("#kv-bk-close")?.addEventListener("click", () => { showBookModal = false; draw(); });
    container.querySelector("#kv-bk-search-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      onlineBookQuery = container.querySelector("#kv-bk-q")?.value.trim() || "";
      if (!onlineBookQuery) return;
      onlineBookLoading = true;
      draw();
      const res = await client.searchBooks(onlineBookQuery).catch(() => ({ items: [] }));
      onlineBookResults = res.items || [];
      onlineBookLoading = false;
      draw();
    });
    container.querySelectorAll("[data-add-online-book]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const item = onlineBookResults[Number(btn.getAttribute("data-add-online-book"))];
        if (!item) return;
        const created = await client.createFromTemplate({
          templatePath: booksState.templateFile || "Templates/tpl livros.md",
          title: `${item.title} - ${item.author}`,
          folder: booksState.folder || "03 Estudos/Livros",
          vars: item,
        });
        showBookModal = false;
        treeData = await client.getTree(true);
        await openNote(created.path);
      });
    });
  }

  function bindBasesEvents() {
    container.querySelectorAll("[data-select-base]").forEach((btn) => {
      btn.addEventListener("click", () => {
        selectedBasePath = btn.getAttribute("data-select-base");
        draw();
      });
    });
    container.querySelector("#kv-base-mode")?.addEventListener("click", () => {
      baseViewMode = baseViewMode === "table" ? "cards" : "table";
      draw();
    });
    container.querySelector("#kv-base-filter")?.addEventListener("input", (e) => {
      baseQuery = e.target.value;
      draw();
      const inp = container.querySelector("#kv-base-filter");
      inp?.focus();
      inp?.setSelectionRange(baseQuery.length, baseQuery.length);
    });
    container.querySelectorAll("[data-open-base-note]").forEach((btn) => {
      btn.addEventListener("click", () => openNote(btn.getAttribute("data-open-base-note")));
    });
  }

  function initGraphSimulation() {
    container.querySelectorAll("[data-gr-scope]").forEach((btn) => {
      btn.addEventListener("click", () => { graphScope = btn.getAttribute("data-gr-scope"); draw(); });
    });
    container.querySelector("#gr-zoom-in")?.addEventListener("click", () => { graphZoom = Math.min(2, graphZoom + 0.15); draw(); });
    container.querySelector("#gr-zoom-out")?.addEventListener("click", () => { graphZoom = Math.max(0.45, graphZoom - 0.15); draw(); });
    container.querySelector("#gr-zoom-reset")?.addEventListener("click", () => { graphZoom = 1; draw(); });
    container.querySelector("#gr-open-editor")?.addEventListener("click", () => switchTab("notes"));

    const canvas = container.querySelector("#kv-graph-canvas");
    if (!canvas) return;
    const allNotes = getWorkspaceNotes();
    const byStem = new Map(allNotes.map((n) => [n.stem.toLowerCase(), n]));

    let visible = [];
    if (graphScope === "folder" && activeNote) {
      visible = allNotes.filter((n) => n.folder === activeNote.folder).slice(0, 90);
    } else if (graphScope === "neighborhood" && activeNote) {
      const centerStem = activeNote.stem.toLowerCase();
      const picked = new Set([activeNote.path]);
      for (const lk of activeNote.links || []) {
        const hit = byStem.get(lk.toLowerCase());
        if (hit) picked.add(hit.path);
      }
      for (const n of allNotes) {
        if ((n.links || []).some((l) => l.toLowerCase() === centerStem)) picked.add(n.path);
      }
      visible = allNotes.filter((n) => picked.has(n.path)).slice(0, 80);
      if (visible.length < 12) {
        for (const n of allNotes) {
          if (visible.length >= 45) break;
          if (!picked.has(n.path) && (n.links || []).length > 0) visible.push(n);
        }
      }
    } else {
      visible = [...allNotes];
    }

    const rect = canvas.getBoundingClientRect();
    const w = Math.max(400, rect.width || 800);
    const h = Math.max(320, rect.height || 480);
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = w * dpr;
    canvas.height = h * dpr;
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    const tagGroups = [...new Set(visible.map((n) => n.tags?.[0] || "Sem tag"))];
    const groupCounts = new Map();
    const groupPositions = new Map();
    for (const note of visible) {
      const group = note.tags?.[0] || "Sem tag";
      groupCounts.set(group, (groupCounts.get(group) || 0) + 1);
    }
    const groupCenters = new Map(tagGroups.map((tag, idx) => {
      const angle = (idx / Math.max(1, tagGroups.length)) * Math.PI * 2;
      const radius = tagGroups.length > 1 ? Math.min(w, h) * 0.27 : 0;
      return [tag, { x: w / 2 + Math.cos(angle) * radius, y: h / 2 + Math.sin(angle) * radius }];
    }));
    const nodes = visible.map((n, idx) => {
      const group = n.tags?.[0] || "Sem tag";
      const center = groupCenters.get(group);
      const sameGroupIdx = groupPositions.get(group) || 0;
      groupPositions.set(group, sameGroupIdx + 1);
      const groupCount = groupCounts.get(group) || 1;
      const ang = (sameGroupIdx / Math.max(1, groupCount)) * Math.PI * 2;
      const rad = Math.min(w, h) * (groupCount > 1 ? 0.1 : 0);
      return {
        path: n.path,
        stem: n.stem,
        x: center.x + Math.cos(ang) * rad,
        y: center.y + Math.sin(ang) * rad,
        vx: 0,
        vy: 0,
        links: n.links || [],
        group,
      };
    });
    const nodeMap = new Map(nodes.map((n) => [n.stem.toLowerCase(), n]));
    const edges = [];
    for (const n of nodes) {
      for (const lk of n.links) {
        const t = nodeMap.get(lk.toLowerCase());
        if (t && t !== n) edges.push([n, t]);
      }
    }

    const style = getComputedStyle(document.documentElement);
    const colAccent = style.getPropertyValue("--accent-hex").trim() || "#00d4ff";
    const colSecondary = style.getPropertyValue("--secondary-hex").trim() || "#9b6dff";
    const colText = style.getPropertyValue("--text").trim() || "#e6edf3";

    let dragNode = null;
    let hoverNode = null;
    let settleFrames = 0;
    let graphSleeping = false;
    graphAbort = new AbortController();

    const wakeGraph = () => {
      settleFrames = 0;
      if (graphSleeping && !document.hidden) {
        graphSleeping = false;
        graphRaf = requestAnimationFrame(tick);
      }
    };

    const toWorld = (ev) => {
      const r = canvas.getBoundingClientRect();
      return {
        x: (ev.clientX - r.left - w / 2) / graphZoom + w / 2,
        y: (ev.clientY - r.top - h / 2) / graphZoom + h / 2,
      };
    };

    canvas.addEventListener("pointerdown", (ev) => {
      const pt = toWorld(ev);
      dragNode = nodes.find((n) => Math.hypot(n.x - pt.x, n.y - pt.y) < 14) || null;
      if (dragNode) wakeGraph();
    }, { signal: graphAbort.signal });

    canvas.addEventListener("dblclick", (ev) => {
      const pt = toWorld(ev);
      const hit = nodes.find((n) => Math.hypot(n.x - pt.x, n.y - pt.y) < 14);
      if (hit) openNote(hit.path);
    }, { signal: graphAbort.signal });

    canvas.addEventListener("pointermove", (ev) => {
      const pt = toWorld(ev);
      if (dragNode) {
        dragNode.x = pt.x;
        dragNode.y = pt.y;
        wakeGraph();
      } else {
        const nextHover = nodes.find((n) => Math.hypot(n.x - pt.x, n.y - pt.y) < 14) || null;
        if (nextHover !== hoverNode) {
          hoverNode = nextHover;
          canvas.style.cursor = hoverNode ? "pointer" : "default";
          wakeGraph();
        }
      }
    }, { signal: graphAbort.signal });

    canvas.addEventListener("wheel", wakeGraph, { passive: true, signal: graphAbort.signal });

    window.addEventListener("pointerup", () => {
      if (dragNode) {
        dragNode = null;
        wakeGraph();
      }
    }, { signal: graphAbort.signal });

    document.addEventListener("visibilitychange", () => {
      if (document.hidden) {
        cancelAnimationFrame(graphRaf);
        graphSleeping = true;
      } else {
        wakeGraph();
      }
    }, { signal: graphAbort.signal });

    function tick() {
      ctx.clearRect(0, 0, w, h);
      if (nodes.length <= 220) for (let i = 0; i < nodes.length; i++) {
        for (let j = i + 1; j < nodes.length; j++) {
          const a = nodes[i], b = nodes[j];
          const dx = b.x - a.x, dy = b.y - a.y;
          const dist = Math.max(20, Math.hypot(dx, dy));
          const f = 950 / (dist * dist);
          a.vx -= (dx / dist) * f;
          a.vy -= (dy / dist) * f;
          b.vx += (dx / dist) * f;
          b.vy += (dy / dist) * f;
        }
      }
      for (const [a, b] of edges) {
        const dx = b.x - a.x, dy = b.y - a.y;
        a.vx += dx * 0.008;
        a.vy += dy * 0.008;
        b.vx -= dx * 0.008;
        b.vy -= dy * 0.008;
      }
      let energy = 0;
      for (const n of nodes) {
        if (n === dragNode) continue;
        const center = groupCenters.get(n.group) || { x: w / 2, y: h / 2 };
        n.vx += (center.x - n.x) * 0.0035;
        n.vy += (center.y - n.y) * 0.0035;
        n.vx *= 0.85;
        n.vy *= 0.85;
        n.x += n.vx;
        n.y += n.vy;
        energy += Math.abs(n.vx) + Math.abs(n.vy);
      }

      ctx.save();
      ctx.translate(w / 2, h / 2);
      ctx.scale(graphZoom, graphZoom);
      ctx.translate(-w / 2, -h / 2);

      ctx.strokeStyle = "rgba(148,163,184,0.28)";
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      for (const [a, b] of edges) {
        ctx.moveTo(a.x, a.y);
        ctx.lineTo(b.x, b.y);
      }
      ctx.stroke();

      ctx.font = "11px Inter, sans-serif";
      ctx.textAlign = "center";
      for (const n of nodes) {
        const isCurrent = activeNote?.path === n.path;
        const isHover = hoverNode === n;
        ctx.beginPath();
        ctx.arc(n.x, n.y, isCurrent ? 7.5 : isHover ? 6.5 : 4.5, 0, Math.PI * 2);
        ctx.fillStyle = isCurrent ? colAccent : graphTagColor(n.group);
        ctx.fill();
        if (isCurrent || isHover || nodes.length <= 36) {
          ctx.fillStyle = colText;
          ctx.fillText(n.stem.slice(0, 26), n.x, n.y + 16);
        }
      }
      ctx.restore();

      if (!dragNode && energy < 0.08) {
        settleFrames++;
      } else {
        settleFrames = 0;
      }
      if (settleFrames > 60 && !dragNode) {
        graphSleeping = true;
        graphRaf = 0;
        return;
      }
      graphRaf = requestAnimationFrame(tick);
    }
    graphRaf = requestAnimationFrame(tick);
  }

  function bindCanvasEvents() {
    const board = container.querySelector("#kv-canvas-board");
    const cur = canvasPayload.current;
    container.querySelectorAll("[data-select-canvas]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        canvasPayload = await client.getCanvas(btn.getAttribute("data-select-canvas"));
        draw();
      });
    });
    container.querySelector("#cv-zoom-in")?.addEventListener("click", () => { canvasScale = Math.min(1.8, canvasScale + 0.1); draw(); });
    container.querySelector("#cv-zoom-out")?.addEventListener("click", () => { canvasScale = Math.max(0.35, canvasScale - 0.1); draw(); });
    container.querySelector("#cv-zoom-reset")?.addEventListener("click", () => { canvasScale = 0.85; canvasPan = { x: 480, y: 300 }; draw(); });
    container.querySelector("#cv-add-node")?.addEventListener("click", () => {
      if (!cur) return;
      cur.nodes.push({
        id: "node-" + Date.now().toString(16),
        type: "text",
        text: "Novo Conceito",
        x: Math.round(-canvasPan.x / canvasScale + 120),
        y: Math.round(-canvasPan.y / canvasScale + 80),
        width: 240,
        height: 70,
      });
      draw();
    });
    container.querySelector("#cv-save-canvas")?.addEventListener("click", async () => {
      if (!cur || !isLive) return;
      await client.saveCanvas(cur.path, cur.nodes, cur.edges);
      shell.notifyUser({ title: "Canvas salvo", detail: cur.path, module: "Knowledge", level: "success" });
    });
    container.querySelectorAll("[data-canvas-open-wiki]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        openNote(btn.getAttribute("data-canvas-open-wiki"));
      });
    });

    if (!cur || !board) return;
    let draggingNode = null;
    let panning = false;
    let lastPt = { x: 0, y: 0 };
    canvasAbort = new AbortController();

    board.addEventListener("wheel", (event) => {
      if (!(event.ctrlKey || event.metaKey) || document.activeElement !== board) return;
      event.preventDefault();
      canvasScale = Math.max(0.35, Math.min(1.8, canvasScale + (event.deltaY < 0 ? 0.08 : -0.08)));
      const world = board.querySelector("#kv-canvas-world");
      if (world) world.style.transform = `translate(${canvasPan.x}px,${canvasPan.y}px) scale(${canvasScale})`;
      const zoomLabel = container.querySelector("#cv-zoom-reset");
      if (zoomLabel) zoomLabel.textContent = `${Math.round(canvasScale * 100)}%`;
    }, { passive: false, signal: canvasAbort.signal });

    board.querySelectorAll("[data-canvas-id]").forEach((el) => {
      el.addEventListener("pointerdown", (e) => {
        if (e.target.closest("button")) return;
        e.stopPropagation();
        board.focus({ preventScroll: true });
        const cid = el.getAttribute("data-canvas-id");
        draggingNode = cur.nodes.find((n) => n.id === cid) || null;
        lastPt = { x: e.clientX, y: e.clientY };
      });
      el.addEventListener("dblclick", (e) => {
        e.stopPropagation();
        const cid = el.getAttribute("data-canvas-id");
        const node = cur.nodes.find((n) => n.id === cid);
        if (!node || node.type !== "text") return;
        const edited = window.prompt("Editar texto do card:", node.text || "");
        if (edited !== null) {
          node.text = edited;
          draw();
        }
      });
    });

    board.addEventListener("pointerdown", (e) => {
      board.focus({ preventScroll: true });
      if (e.target === board || e.target.id === "kv-canvas-world") {
        panning = true;
        lastPt = { x: e.clientX, y: e.clientY };
      }
    }, { signal: canvasAbort.signal });

    window.addEventListener("pointermove", (e) => {
      const dx = e.clientX - lastPt.x;
      const dy = e.clientY - lastPt.y;
      lastPt = { x: e.clientX, y: e.clientY };
      if (draggingNode) {
        draggingNode.x += dx / canvasScale;
        draggingNode.y += dy / canvasScale;
        const dom = board.querySelector(`[data-canvas-id="${draggingNode.id}"]`);
        if (dom) {
          dom.style.left = `${draggingNode.x}px`;
          dom.style.top = `${draggingNode.y}px`;
        }
        const svg = board.querySelector("#kv-canvas-svg");
        if (svg) {
          svg.innerHTML = (cur.edges || [])
            .map((ed) => {
              const a = cur.nodes.find((n) => n.id === ed.fromNode);
              const b = cur.nodes.find((n) => n.id === ed.toNode);
              if (!a || !b) return "";
              const x1 = a.x + (a.width || 240) / 2 + 4000;
              const y1 = a.y + (a.height || 80) / 2 + 4000;
              const x2 = b.x + (b.width || 240) / 2 + 4000;
              const y2 = b.y + (b.height || 80) / 2 + 4000;
              const mx = (x1 + x2) / 2;
              return `<path d="M ${x1} ${y1} C ${mx} ${y1}, ${mx} ${y2}, ${x2} ${y2}" fill="none" stroke="var(--accent-hex)" stroke-opacity="0.58" stroke-width="2" />`;
            })
            .join("");
        }
      } else if (panning) {
        canvasPan.x += dx;
        canvasPan.y += dy;
        const world = board.querySelector("#kv-canvas-world");
        if (world) world.style.transform = `translate(${canvasPan.x}px,${canvasPan.y}px) scale(${canvasScale})`;
      }
    }, { signal: canvasAbort.signal });

    window.addEventListener("pointerup", () => { draggingNode = null; panning = false; }, { signal: canvasAbort.signal });
  }

  function bindGitEvents() {
    const refreshGit = async () => {
      const [st, lg] = await Promise.all([client.gitStatus(), client.gitLog(30)]);
      gitStatus = st;
      gitCommits = lg.commits || [];
      draw();
    };

    container.querySelector("#git-commit-msg")?.addEventListener("input", (e) => {
      gitCommitMsg = e.target.value;
    });

    container.querySelectorAll("[data-git-diff-path]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        gitSelectedLabel = btn.getAttribute("data-git-diff-path");
        const res = await client.gitDiff({ path: gitSelectedLabel }).catch(() => ({ diff: "" }));
        gitDiffText = res.diff || "";
        draw();
      });
    });

    container.querySelectorAll("[data-git-commit]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const hash = btn.getAttribute("data-git-commit");
        gitSelectedLabel = btn.getAttribute("data-git-short");
        const res = await client.gitDiff({ commit: hash }).catch(() => ({ diff: "" }));
        gitDiffText = res.diff || "";
        draw();
      });
    });

    const runGitAction = async (fn, successTitle) => {
      gitBusy = true;
      draw();
      try {
        const res = await fn();
        shell.notifyUser({
          title: res.nothingToCommit ? "Nenhuma alteração pendente" : successTitle,
          detail: res.shortHash ? `Commit ${res.shortHash}` : res.output || "Concluído",
          module: "Knowledge Git",
          level: res.ok === false ? "danger" : "success",
        });
        await refreshGit();
      } catch (err) {
        shell.notifyUser({ title: "Erro Git", detail: String(err.message), module: "Knowledge Git", level: "danger" });
      } finally {
        gitBusy = false;
        if (!destroyed) draw();
      }
    };

    container.querySelector("#git-btn-snapshot")?.addEventListener("click", () =>
      runGitAction(() => client.gitCommit({ message: "", push: false }), "Snapshot do Vault criado")
    );
    container.querySelector("#git-btn-commit-msg")?.addEventListener("click", () =>
      runGitAction(() => client.gitCommit({ message: gitCommitMsg, push: false }), "Commit realizado")
    );
    container.querySelector("#git-btn-pull")?.addEventListener("click", () =>
      runGitAction(() => client.gitSync("pull"), "Pull concluído")
    );
    container.querySelector("#git-btn-push")?.addEventListener("click", () =>
      runGitAction(() => client.gitSync("push"), "Push concluído")
    );
    container.querySelector("#git-btn-sync")?.addEventListener("click", () =>
      runGitAction(() => client.gitSync("sync"), "Vault sincronizado")
    );

    const saveAutoBackupConfig = async () => {
      const enabled = Boolean(container.querySelector("#git-ab-enabled")?.checked);
      const intervalMinutes = Number(container.querySelector("#git-ab-interval")?.value || 10);
      const autoPush = Boolean(container.querySelector("#git-ab-push")?.checked);
      const res = await client.gitConfig({ enabled, intervalMinutes, autoPush });
      gitStatus.autoBackup = res.autoBackup;
      draw();
    };
    container.querySelector("#git-ab-enabled")?.addEventListener("change", saveAutoBackupConfig);
    container.querySelector("#git-ab-interval")?.addEventListener("change", saveAutoBackupConfig);
    container.querySelector("#git-ab-push")?.addEventListener("change", saveAutoBackupConfig);
  }

  // Keyboard Ctrl+S save inside Knowledge
  window.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s" && activeTab === "notes" && activeNote) {
      e.preventDefault();
      persistCurrentNote();
    }
  }, { signal: viewAbort.signal });

  initVault();

  return () => {
    destroyed = true;
    document.body.classList.remove("kv-immersive");
    viewAbort.abort();
    stopSims();
    if (saveTimer) clearTimeout(saveTimer);
    liveEditor?.destroy();
  };
}
