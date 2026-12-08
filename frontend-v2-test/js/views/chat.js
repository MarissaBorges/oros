/* Module 12: Chat & Threads (Authentic O.R.O.S. Butler Persona Addressing "Senhor") */

import { animateElementPop } from "../motion.js";

function generateOrosReply(prompt, store) {
  const low = prompt.toLowerCase();
  const pending = store.state.tasks.filter((t) => t.state === "awaiting_approval").length;
  if (low.includes("status") || low.includes("gpu") || low.includes("vram") || low.includes("sistema")) {
    return `Todos os subsistemas estão operacionais, Senhor. A GTX 1650 opera com ${store.state.hardware.vramUsedGb} de ${store.state.hardware.vramTotalGb} GB VRAM (qwen2.5:3b) e há ${pending} aprovações aguardando sua decisão em Tasks.`;
  }
  if (low.includes("vault") || low.includes("nota") || low.includes("obsidian")) {
    return `O Vault Obsidian (/home/borges/minha-mente) possui ${store.state.notes.length} notas ativas com proteção .trash e índice FTS5 atualizado. Deseja que eu abra alguma no Vault Dock, Senhor?`;
  }
  if (low.includes("pytest") || low.includes("teste") || low.includes("agy") || low.includes("codigo") || low.includes("código")) {
    return `Compreendido, Senhor. Posso executar a suíte local em Command ou delegar alterações estruturais ao Antigravity CLI (agy) preservando a sessão --conversation.`;
  }
  if (low.includes("focus") || low.includes("foco")) {
    return `O bloco atual de Focus está configurado para ${store.state.focus.durationMin} minutos com Escudo Cognitivo ativo, Senhor. Posso iniciá-lo quando ordenar.`;
  }
  return `Às ordens, Senhor. Registrei "${prompt}" no contexto da conversa. Todos os dados permanecem locais neste ambiente de validação.`;
}

export function render(container, { store, lifeState, shell, esc }) {
  let activeId = store.state.threads[0]?.id || null;
  let showNewForm = false;
  let replyTimer = null;
  let isTypingReply = false;

  function draw() {
    const threads = store.state.threads;
    const active = threads.find((t) => t.id === activeId) || threads[0];
    if (active) activeId = active.id;

    container.innerHTML = `
      <div class="chat-shell">
        <aside class="panel" style="padding:var(--space-3);">
          <div class="panel-head">
            <span class="kicker">HISTÓRICO // THREADS</span>
            <button type="button" id="chat-new-btn" class="btn btn-sm btn-primary">+ Novo Chat</button>
          </div>

          ${
            showNewForm
              ? `<form id="chat-new-form" class="panel-quiet" style="display:flex;flex-direction:column;gap:6px;">
                  <input id="chat-new-title" class="field" placeholder="Assunto da thread..." required>
                  <input id="chat-new-proj" class="field" placeholder="Projeto (ex: oros)" value="oros">
                  <div style="display:flex;gap:6px;justify-content:flex-end;">
                    <button type="button" id="chat-new-cancel" class="btn btn-sm btn-ghost">Cancelar</button>
                    <button type="submit" class="btn btn-sm btn-primary">Criar</button>
                  </div>
                </form>`
              : ""
          }

          <div style="display:flex;flex-direction:column;gap:6px;overflow-y:auto;">
            ${threads
              .map(
                (t) => `
              <button type="button" data-thread-id="${esc(t.id)}" class="panel-quiet panel-selectable ${active?.id === t.id ? "selected" : ""}" style="text-align:left;width:100%;">
                <div style="display:flex;justify-content:space-between;gap:6px;margin-bottom:3px;">
                  <span class="mono" style="font-size:10px;color:var(--accent);">${esc(t.project)}</span>
                  <span class="mono" style="font-size:10px;color:var(--text-muted);">${esc(t.updated)}</span>
                </div>
                <strong style="font-size:var(--text-xs);display:block;">${esc(t.title)}</strong>
              </button>`
              )
              .join("")}
          </div>
        </aside>

        ${
          active
            ? `<section class="chat-stage" aria-label="Conversa ativa">
                <header class="terminal-head">
                  <div>
                    <h2 class="panel-title">${esc(active.title)}</h2>
                    <span class="mono" style="font-size:11px;color:var(--text-muted);">ORQUESTRADOR: qwen2.5:3b · CONTEXTO: ${esc(active.project)}</span>
                  </div>
                  <div class="chip-row">
                    <button type="button" id="chat-open-dock" class="btn btn-sm">
                      <span class="material-symbols-outlined" aria-hidden="true">menu_book</span>
                      <span>Abrir Nota no Dock</span>
                    </button>
                  </div>
                </header>

                <div id="chat-scroll" class="chat-messages">
                  ${active.messages
                    .map(
                      (m) => `
                    <div class="chat-bubble ${m.role === "user" ? "user" : "oros"}">
                      <div style="display:flex;justify-content:space-between;gap:12px;margin-bottom:4px;">
                        <span class="mono" style="font-size:10px;color:${m.role === "user" ? "var(--text-soft)" : "var(--accent)"};">${m.role === "user" ? "SENHOR" : "O.R.O.S."}</span>
                        <span class="mono" style="font-size:10px;color:var(--text-muted);">${esc(m.time)}</span>
                      </div>
                      <p style="margin:0;font-size:var(--text-sm);line-height:1.55;">${esc(m.text)}</p>
                    </div>`
                    )
                    .join("")}
                  ${
                    isTypingReply
                      ? `<div class="chat-bubble oros chat-typing-bubble" aria-label="O.R.O.S. elaborando resposta">
                           <span class="mono" style="font-size:10px;color:var(--accent);display:block;margin-bottom:4px;">O.R.O.S.</span>
                           <div class="chat-typing-dots"><span></span><span></span><span></span></div>
                         </div>`
                      : ""
                  }
                </div>

                <form id="chat-composer" class="terminal-input-row">
                  <input id="chat-input" class="cmd-input" placeholder="Converse com o O.R.O.S. (ex: status, vault, pytest, focus)..." autocomplete="off">
                  <button type="submit" class="btn btn-primary btn-sm">Enviar</button>
                </form>
              </section>`
            : ""
        }
      </div>
    `;

    const scroll = container.querySelector("#chat-scroll");
    if (scroll) {
      scroll.scrollTop = scroll.scrollHeight;
      if (scroll.lastElementChild) animateElementPop(scroll.lastElementChild, store);
    }

    container.querySelector("#chat-new-btn")?.addEventListener("click", () => { showNewForm = !showNewForm; draw(); });
    container.querySelector("#chat-new-cancel")?.addEventListener("click", () => { showNewForm = false; draw(); });
    container.querySelector("#chat-new-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      const title = container.querySelector("#chat-new-title").value.trim();
      const project = container.querySelector("#chat-new-proj").value.trim() || "oros";
      if (!title) return;
      const id = "c-" + Date.now();
      store.state.threads.unshift({
        id,
        project,
        updated: "agora",
        title,
        vaultNoteId: "etapa-1-arquitetura",
        messages: [
          { role: "oros", time: new Date().toTimeString().slice(0, 5), text: `Nova linha de diálogo iniciada para ${project}, Senhor. Em que posso ser útil?` },
        ],
      });
      activeId = id;
      showNewForm = false;
      store.emitEvent("CHAT", "thread.created", { title, project }, 2.1);
      store.save();
      draw();
    });

    container.querySelectorAll("[data-thread-id]").forEach((btn) => {
      btn.addEventListener("click", () => { activeId = btn.getAttribute("data-thread-id"); draw(); });
    });

    container.querySelector("#chat-open-dock")?.addEventListener("click", () => {
      shell.openVaultDock(active?.vaultNoteId || "etapa-1-arquitetura");
    });

    const chatInp = container.querySelector("#chat-input");
    chatInp?.addEventListener("focus", () => lifeState.pulseAttention("Foco no chat"));

    container.querySelector("#chat-composer")?.addEventListener("submit", (e) => {
      e.preventDefault();
      if (!active) return;
      const text = (chatInp.value || "").trim();
      if (!text) return;
      const now = new Date().toTimeString().slice(0, 5);
      active.messages.push({ role: "user", time: now, text });
      active.updated = "agora";
      isTypingReply = true;
      lifeState.set("thinking", { source: "ORCHESTRATOR", reason: "Gerando resposta ao Senhor" });
      store.save();
      draw();

      clearTimeout(replyTimer);
      replyTimer = setTimeout(() => {
        isTypingReply = false;
        const reply = generateOrosReply(text, store);
        active.messages.push({ role: "oros", time: new Date().toTimeString().slice(0, 5), text: reply });
        lifeState.set("communicating", { source: "ORCHESTRATOR", reason: "Resposta entregue", durationMs: 1200 });
        store.emitEvent("ORCHESTRATOR", "chat.turn_completed", { thread: active.id }, 142.0);
        store.save();
        draw();
      }, 450);
    });
  }

  draw();
  return () => clearTimeout(replyTimer);
}
