/* Module 12: Chat & Threads (Real Django /api/chat/stream + /api/chat/history + TTS + Offline Fallback) */

import { apiDelete, apiGet, apiPost, streamPostSse } from "../api-client.js";
import { animateElementPop } from "../motion.js";

function generateOfflineFallback(prompt, store) {
  const low = prompt.toLowerCase();
  const pending = store.state.tasks.filter((t) => t.state === "awaiting_approval").length;
  if (low.includes("status") || low.includes("gpu") || low.includes("vram") || low.includes("sistema")) {
    return `Todos os subsistemas locais estão monitorados, Senhor. Há ${pending} aprovações aguardando sua decisão em Tasks.`;
  }
  return `Às ordens, Senhor. Registrei "${prompt}" localmente (backend de IA indisponível no momento).`;
}

export function render(container, { store, lifeState, shell, esc }) {
  let activeId = store.state.activeChatThreadId || store.state.threads[0]?.id || null;
  store.state.activeChatThreadId = null;
  let showNewForm = false;
  let isTypingReply = false;
  let liveStreamText = "";
  let liveAckText = "";
  let abortController = null;
  let unmounted = false;

  async function syncHistoryFromServer() {
    try {
      const data = await apiGet("/api/chat/history");
      if (unmounted || !data?.ok || !Array.isArray(data.conversations)) return;
      if (data.conversations.length > 0) {
        const mapped = data.conversations.map((c) => {
          const existing = store.state.threads.find((t) => String(t.backendId) === String(c.id));
          return {
            id: `db-${c.id}`,
            backendId: c.id,
            project: "oros",
            updated: new Date((c.updated_at || Date.now() / 1000) * 1000).toLocaleTimeString("pt-BR", {
              hour: "2-digit",
              minute: "2-digit",
            }),
            title: c.title || `Conversa #${c.id}`,
            vaultNoteId: "etapa-1-arquitetura",
            messages: existing?.messages || [],
          };
        });
        store.state.threads = mapped;
        if (!mapped.some((t) => t.id === activeId)) {
          activeId = mapped[0].id;
        }
        await loadThreadMessages(mapped.find((t) => t.id === activeId));
        if (!unmounted) draw();
      }
    } catch {
      // keep local threads when offline
    }
  }

  async function loadThreadMessages(thread) {
    if (!thread || !thread.backendId) return;
    try {
      const detail = await apiGet(`/api/chat/history/${encodeURIComponent(thread.backendId)}`);
      if (unmounted || !detail?.ok || !Array.isArray(detail.messages)) return;
      thread.messages = detail.messages.map((m) => ({
        role: m.role === "user" ? "user" : "oros",
        time: m.created_at
          ? new Date(m.created_at * 1000).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" })
          : "",
        text: m.content || "",
        sources: m.payload?.sources || [],
        researchSemantics: m.payload?.research_semantics || "",
      }));
      store.save();
    } catch {
      // ignore offline
    }
  }

  function draw() {
    const threads = store.state.threads;
    const active = threads.find((t) => t.id === activeId) || threads[0];
    if (active) activeId = active.id;

    container.innerHTML = `
      <div class="chat-shell">
        <aside class="panel chat-history" style="padding:var(--space-3);">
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

          <div class="chat-thread-list" style="display:flex;flex-direction:column;gap:6px;">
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
                    <span class="mono" style="font-size:11px;color:var(--text-muted);">ORQUESTRADOR · ${active.backendId ? `CONVERSA #${esc(active.backendId)}` : "LOCAL"}</span>
                  </div>
                  <div class="chip-row">
                    ${
                      active.backendId
                        ? `<button type="button" id="chat-del-thread" class="btn btn-sm btn-ghost" title="Excluir conversa">Excluir</button>`
                        : ""
                    }
                    <button type="button" id="chat-open-dock" class="btn btn-sm">
                      <span class="material-symbols-outlined" aria-hidden="true">menu_book</span>
                      <span>Abrir Nota no Dock</span>
                    </button>
                  </div>
                </header>

                <div id="chat-scroll" class="chat-messages">
                  ${active.messages
                    .map(
                      (m, idx) => `
                    <div class="chat-bubble ${m.role === "user" ? "user" : "oros"}">
                      <div style="display:flex;justify-content:space-between;gap:12px;margin-bottom:4px;">
                        <span class="mono" style="font-size:10px;color:${m.role === "user" ? "var(--text-soft)" : "var(--accent)"};">${m.role === "user" ? "SENHOR" : "O.R.O.S."}</span>
                        <div style="display:flex;align-items:center;gap:8px;">
                          ${
                            m.role !== "user"
                              ? `<button type="button" class="btn btn-sm btn-ghost" style="padding:1px 6px;font-size:10px;" data-chat-speak="${idx}">Ouvir</button>`
                              : ""
                          }
                          <span class="mono" style="font-size:10px;color:var(--text-muted);">${esc(m.time)}</span>
                        </div>
                      </div>
                      <p style="margin:0;font-size:var(--text-sm);line-height:1.55;white-space:pre-wrap;">${esc(m.text)}</p>
                      ${m.researchSemantics === "unavailable" ? `<p class="badge" style="margin-top:8px;">FONTES INDISPONÍVEIS</p>` : ""}
                      ${m.pendingApprovals?.length ? `<div class="panel-quiet" style="margin-top:8px;border-color:var(--state-warning);"><span class="kicker" style="color:var(--state-warning);">Aprovação pendente no módulo Tasks (${m.pendingApprovals.length})</span><div style="margin-top:4px;font-size:var(--text-xs);">${m.pendingApprovals.map((a) => esc(a.action || a.title || a.task_id || a.id)).join(" · ")} · <a href="#/tasks">Abrir Tasks</a></div></div>` : ""}
                      ${m.sources?.length ? `<div class="panel-quiet" style="margin-top:8px;"><span class="kicker">Referências consultadas</span>${m.sources.map((s, i) => /^https?:\/\//i.test(s.url || "") ? `<div><a href="${esc(s.url)}" target="_blank" rel="noopener noreferrer">[${i + 1}] ${esc(s.title || s.url)}</a></div>` : "").join("")}</div>` : ""}
                    </div>`
                    )
                    .join("")}
                  ${
                    isTypingReply
                      ? `<div class="chat-bubble oros chat-typing-bubble" aria-label="O.R.O.S. elaborando resposta">
                           <span class="mono" style="font-size:10px;color:var(--accent);display:block;margin-bottom:4px;">O.R.O.S.</span>
                           ${liveAckText ? `<p class="oros-prompt-note" style="margin:0 0 6px;">${esc(liveAckText)}</p>` : ""}
                           ${
                             liveStreamText
                               ? `<p id="chat-live-stream" style="margin:0;font-size:var(--text-sm);line-height:1.55;white-space:pre-wrap;">${esc(liveStreamText)}</p>`
                               : `<div class="chat-typing-dots"><span></span><span></span><span></span></div>`
                           }
                         </div>`
                      : ""
                  }
                </div>

                <form id="chat-composer" class="terminal-input-row">
                  <input id="chat-input" class="cmd-input" placeholder="Converse com o O.R.O.S. (ex: status, vault, pytest, spector)..." autocomplete="off">
                  <button type="submit" class="btn btn-primary btn-sm" ${isTypingReply ? "disabled" : ""}>Enviar</button>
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
    container.querySelector("#chat-new-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const title = container.querySelector("#chat-new-title").value.trim();
      const project = container.querySelector("#chat-new-proj").value.trim() || "oros";
      if (!title) return;

      let backendId = null;
      try {
        const res = await apiPost("/api/chat/history", { title });
        if (res?.conversation_id) backendId = res.conversation_id;
      } catch {
        // fallback local thread
      }
      const id = backendId ? `db-${backendId}` : "c-" + Date.now();
      store.state.threads.unshift({
        id,
        backendId,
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
      store.emitEvent("CHAT", "thread.created", { title, project, backendId }, 2.1);
      store.save();
      draw();
    });

    container.querySelector("#chat-del-thread")?.addEventListener("click", async () => {
      if (!active?.backendId) return;
      try {
        await apiDelete(`/api/chat/history/${encodeURIComponent(active.backendId)}`);
        store.state.threads = store.state.threads.filter((t) => t.id !== active.id);
        activeId = store.state.threads[0]?.id || null;
        store.save();
        draw();
      } catch (err) {
        shell.notifyUser({ title: "Erro ao excluir", detail: err.message, module: "Chat", level: "danger" });
      }
    });

    container.querySelectorAll("[data-thread-id]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        activeId = btn.getAttribute("data-thread-id");
        const picked = store.state.threads.find((t) => t.id === activeId);
        await loadThreadMessages(picked);
        draw();
      });
    });

    container.querySelectorAll("[data-chat-speak]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const idx = Number(btn.getAttribute("data-chat-speak"));
        const msg = active?.messages?.[idx];
        if (msg?.text) window.orosTestApp?.rtVoice?.enqueueSpeech(msg.text);
      });
    });

    container.querySelector("#chat-open-dock")?.addEventListener("click", () => {
      shell.openVaultDock(active?.vaultNoteId || "etapa-1-arquitetura");
    });

    const chatInp = container.querySelector("#chat-input");
    chatInp?.addEventListener("focus", () => lifeState.pulseAttention("Foco no chat"));

    container.querySelector("#chat-composer")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!active || isTypingReply) return;
      const text = (chatInp.value || "").trim();
      if (!text) return;

      const now = new Date().toTimeString().slice(0, 5);
      active.messages.push({ role: "user", time: now, text });
      active.updated = "agora";
      isTypingReply = true;
      liveStreamText = "";
      liveAckText = "";
      lifeState.set("thinking", { source: "ORCHESTRATOR", reason: "Gerando resposta ao Senhor" });
      store.save();
      draw();

      abortController = new AbortController();
      let finalAnswer = "";
      let finalSources = [];
      let pendingApprovals = [];
      let researchSemantics = "";
      let terminalReceived = false;

      try {
        // Garante conversa persistida no backend quando possível
        if (!active.backendId) {
          try {
            const created = await apiPost("/api/chat/history", { title: active.title });
            if (created?.conversation_id) {
              active.backendId = created.conversation_id;
            }
          } catch {
            // proceed without backendId
          }
        }

        await streamPostSse(
          "/api/chat/stream",
          { message: text, conversation_id: active.backendId || undefined, origin: "chat" },
          {
            signal: abortController.signal,
            onEvent: (eventName, payload) => {
              const type = payload?.type || eventName;
              if (type === "ack" && payload?.text) {
                liveAckText = payload.text;
                if (!unmounted) draw();
              } else if ((type === "token" || type === "delta" || type === "chunk") && (payload?.text || payload?.token)) {
                liveStreamText += payload.text || payload.token || "";
                const liveEl = container.querySelector("#chat-live-stream");
                if (liveEl) {
                  liveEl.textContent = liveStreamText;
                } else if (!unmounted) {
                  draw();
                }
              } else if (type === "done") {
                terminalReceived = true;
                finalAnswer = payload?.answer || liveStreamText || "";
                finalSources = payload?.sources || [];
                pendingApprovals = Array.isArray(payload?.pending_approvals) ? payload.pending_approvals : [];
                researchSemantics = payload?.research_semantics || "";
                if (payload?.conversation_id) active.backendId = payload.conversation_id;
              } else if (type === "error" && payload?.error) {
                throw new Error(payload.error);
              }
            },
          }
        );
        if (!terminalReceived) throw new Error("A execução foi interrompida antes da resposta final.");
      } catch (streamErr) {
        if (streamErr?.name === "AbortError") return;
        try {
          const fallbackRes = await apiPost("/api/chat", {
            message: text,
            conversation_id: active.backendId || undefined,
            origin: "chat",
          });
          finalAnswer = fallbackRes?.answer || generateOfflineFallback(text, store);
          finalSources = fallbackRes?.sources || [];
          pendingApprovals = Array.isArray(fallbackRes?.pending_approvals) ? fallbackRes.pending_approvals : [];
          researchSemantics = fallbackRes?.research_semantics || "";
          if (fallbackRes?.conversation_id) active.backendId = fallbackRes.conversation_id;
        } catch {
          finalAnswer = streamErr.message || generateOfflineFallback(text, store);
        }
      }

      if (unmounted) return;
      isTypingReply = false;
      liveStreamText = "";
      liveAckText = "";
      active.messages.push({ role: "oros", time: new Date().toTimeString().slice(0, 5), text: finalAnswer,
        sources: finalSources, pendingApprovals, researchSemantics });
      if (pendingApprovals.length) {
        shell?.notifyUser?.({
          title: "Aprovação Guardian pendente",
          detail: "Abra o módulo Tasks para aprovar e executar a ação solicitada.",
          module: "Tasks",
          statusLabel: "Aguardando",
          level: "warning",
        });
      }
      lifeState.set("communicating", { source: "ORCHESTRATOR", reason: "Resposta entregue", durationMs: 1200 });
      store.emitEvent("ORCHESTRATOR", "chat.turn_completed", { thread: active.id }, 142.0);
      store.save();
      draw();
    });
  }

  draw();
  syncHistoryFromServer();
  return () => {
    unmounted = true;
    abortController?.abort();
  };
}
