/** Event Builder Modal — create/edit events, triggers, and ordered scene allocation. */

import { apiDelete, apiGet, apiPatch, apiPost } from "./api-client.js";
import { CINEMATIC_MODULE_IDS } from "./event-scene-manager.js";

const MODULE_LABELS = {
  welcome: "Boas-vindas (Horizon)",
  weather: "Clima (Atmosphere)",
  news: "Notícias (Editorial)",
  technology: "Tecnologia (Radar Nexus)",
  email: "E-mail (Relay)",
  calendar: "Agenda (Chronos)",
  daily_tasks: "Tarefas diárias (Blueprint)",
  weekly_focus: "Foco semanal (Pathfinder)",
  progress: "Progresso (Pulse)",
  motivation: "Motivação (Adaptive Journey)",
  music: "Música (Harmonic)",
  cortex: "Cortex (Living Mind)",
  spector_prospecting: "Spector (Opportunity Radar)",
};

const WEEKDAYS = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"];

export function isOwnedByExternalAutomation(ev) {
  const mods = Array.isArray(ev?.modules) ? ev.modules : [];
  if (mods.length !== 1) return false;
  const only = mods[0];
  if (only?.id !== "spector_prospecting") return false;
  const cfg = only?.config || {};
  return Boolean(cfg.query || cfg.execute_live);
}

export function toEventId(rawName) {
  const cleaned = String(rawName || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");
  if (!cleaned) return "";
  return /^[a-z]/.test(cleaned) ? cleaned.slice(0, 80) : `ev_${cleaned}`.slice(0, 80);
}

export function moveModule(list, index, delta) {
  const next = list.slice();
  const target = index + delta;
  if (index < 0 || index >= next.length || target < 0 || target >= next.length) return next;
  const [item] = next.splice(index, 1);
  next.splice(target, 0, item);
  return next;
}

export function buildTriggerPayload({ type, name, eventId, value, days, timezone }) {
  const cleanType = String(type || "manual").toLowerCase();
  const trigName = `${name || eventId} (${cleanType})`.slice(0, 120);
  if (cleanType === "voice" || cleanType === "text") {
    const phrases = String(value || "")
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    if (!phrases.length) throw new Error("Informe ao menos uma frase de ativação.");
    return { name: trigName, type: cleanType, event_id: eventId, enabled: true, parameters: { phrases } };
  }
  if (cleanType === "schedule") {
    const hhmm = String(value || "").trim();
    if (!/^\d{2}:\d{2}$/.test(hhmm)) throw new Error("Informe o horário no formato HH:MM.");
    const chosenDays = Array.isArray(days) && days.length ? days : [0, 1, 2, 3, 4, 5, 6];
    const schedule = { time: hhmm, days: chosenDays };
    if (timezone) schedule.timezone = timezone;
    return { name: trigName, type: "schedule", event_id: eventId, enabled: true, parameters: { schedule } };
  }
  return { name: trigName, type: "manual", event_id: eventId, enabled: true, parameters: {} };
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = String(text);
  return node;
}

function notify(title, detail, level = "info") {
  window.orosApp?.notifyUser?.({ title, detail, level, module: "eventos" });
}

function formatTrigger(trg) {
  if (!trg) return "sem gatilho";
  if (trg.type === "voice" || trg.type === "text") {
    const list = trg.parameters?.phrases || trg.parameters?.aliases || [];
    return `${trg.type === "voice" ? "Voz" : "Texto"}: ${list.slice(0, 2).map((p) => `"${p}"`).join(", ")}`;
  }
  if (trg.type === "schedule") return `Agenda: ${trg.parameters?.schedule?.time || "--:--"}`;
  return trg.type;
}

export function openEventBuilder({ modules = [], onRunEvent, onClose } = {}) {
  const prevOverflow = document.body.style.overflow;
  document.body.style.overflow = "hidden";

  const available = modules.length
    ? modules
    : CINEMATIC_MODULE_IDS.map((id) => ({ id, desc: MODULE_LABELS[id] || id }));

  const backdrop = el("div", "evt-builder-backdrop");
  backdrop.setAttribute("role", "dialog");
  backdrop.setAttribute("aria-modal", "true");
  backdrop.setAttribute("aria-label", "Criar e gerenciar eventos");

  const dialog = el("div", "evt-builder-dialog");
  const header = el("header", "evt-builder-header");
  const titleWrap = el("div", "");
  titleWrap.append(el("span", "evt-builder-eyebrow", "OROS / EVENTOS"), el("h2", "", "Criar evento e ordenar cenas"));
  const closeBtn = el("button", "evt-builder-btn", "Fechar");
  closeBtn.type = "button";
  header.append(titleWrap, closeBtn);

  const body = el("div", "evt-builder-body");
  const listCol = el("aside", "evt-builder-list");
  listCol.appendChild(el("h3", "", "Eventos salvos"));
  const eventsContainer = el("div", "evt-builder-events");
  const newBtn = el("button", "evt-builder-btn evt-builder-new", "+ Novo evento");
  newBtn.type = "button";
  listCol.append(newBtn, eventsContainer);

  const form = el("form", "evt-builder-form");
  const nameField = el("label", "evt-builder-field");
  nameField.appendChild(el("span", "", "Nome do evento"));
  const nameInput = document.createElement("input");
  nameInput.type = "text";
  nameInput.required = true;
  nameInput.maxLength = 120;
  nameInput.placeholder = "Ex.: Briefing da tarde";
  const idHint = el("small", "evt-builder-hint", "ID: gerado automaticamente");
  nameField.append(nameInput, idHint);

  const trigRow = el("div", "evt-builder-row");
  const trigTypeField = el("label", "evt-builder-field");
  trigTypeField.appendChild(el("span", "", "Tipo de gatilho"));
  const trigType = document.createElement("select");
  [
    ["voice", "Voz (frase ativadora)"],
    ["text", "Texto (comando)"],
    ["schedule", "Agendado (horário)"],
    ["manual", "Manual"],
  ].forEach(([val, lbl]) => {
    const opt = el("option", "", lbl);
    opt.value = val;
    trigType.appendChild(opt);
  });
  trigTypeField.appendChild(trigType);

  const trigValField = el("label", "evt-builder-field");
  const trigValLabel = el("span", "", "Frases (separe por vírgula)");
  const trigValInput = document.createElement("input");
  trigValInput.type = "text";
  trigValInput.placeholder = "Ex.: boa tarde, resumo da tarde";
  trigValField.append(trigValLabel, trigValInput);
  trigRow.append(trigTypeField, trigValField);

  const daysWrap = el("div", "evt-builder-days");
  daysWrap.hidden = true;
  const selectedDays = new Set([0, 1, 2, 3, 4]);
  WEEKDAYS.forEach((lbl, idx) => {
    const b = el("button", selectedDays.has(idx) ? "is-on" : "", lbl);
    b.type = "button";
    b.onclick = () => {
      if (selectedDays.has(idx)) selectedDays.delete(idx);
      else selectedDays.add(idx);
      b.classList.toggle("is-on", selectedDays.has(idx));
    };
    daysWrap.appendChild(b);
  });

  const allocGrid = el("div", "evt-builder-alloc");
  const availCol = el("div", "evt-builder-box");
  availCol.appendChild(el("span", "evt-builder-box-title", "Cenas disponíveis"));
  const availList = el("div", "evt-builder-items");
  availCol.appendChild(availList);

  const seqCol = el("div", "evt-builder-box");
  seqCol.appendChild(el("span", "evt-builder-box-title", "Ordem de execução"));
  const seqList = el("div", "evt-builder-items");
  seqCol.appendChild(seqList);
  allocGrid.append(availCol, seqCol);

  const actions = el("div", "evt-builder-actions");
  const saveBtn = el("button", "evt-builder-btn evt-builder-primary", "Salvar evento");
  saveBtn.type = "submit";
  actions.append(saveBtn);

  form.append(nameField, trigRow, daysWrap, allocGrid, actions);
  body.append(listCol, form);
  dialog.append(header, body);
  backdrop.appendChild(dialog);
  document.body.appendChild(backdrop);

  let editingId = null;
  let selectedModules = ["welcome", "weather"];
  let savedEvents = [];
  let savedTriggers = [];
  let disposed = false;

  function syncTriggerUI() {
    const t = trigType.value;
    daysWrap.hidden = t !== "schedule";
    trigValField.hidden = t === "manual";
    if (t === "schedule") {
      trigValLabel.textContent = "Horário (HH:MM)";
      trigValInput.placeholder = "08:30";
    } else {
      trigValLabel.textContent = "Frases (separe por vírgula)";
      trigValInput.placeholder = "Ex.: boa tarde, resumo da tarde";
    }
  }

  function renderAlloc() {
    availList.replaceChildren();
    available.forEach((m) => {
      const included = selectedModules.includes(m.id);
      const row = el("div", "evt-builder-item");
      row.appendChild(el("span", "", MODULE_LABELS[m.id] || m.desc || m.id));
      const addBtn = el("button", "evt-builder-mini", included ? "✓" : "+");
      addBtn.type = "button";
      addBtn.disabled = included;
      addBtn.onclick = () => {
        if (!selectedModules.includes(m.id)) {
          selectedModules.push(m.id);
          renderAlloc();
        }
      };
      row.appendChild(addBtn);
      availList.appendChild(row);
    });

    seqList.replaceChildren();
    if (!selectedModules.length) {
      seqList.appendChild(el("p", "evt-builder-empty", "Adicione ao menos uma cena."));
      return;
    }
    selectedModules.forEach((id, idx) => {
      const row = el("div", "evt-builder-item");
      row.appendChild(el("span", "", `${idx + 1}. ${MODULE_LABELS[id] || id}`));
      const ctrls = el("div", "evt-builder-item-ctrls");
      const up = el("button", "evt-builder-mini", "↑");
      up.type = "button";
      up.disabled = idx === 0;
      up.setAttribute("aria-label", "Subir cena");
      up.onclick = () => { selectedModules = moveModule(selectedModules, idx, -1); renderAlloc(); };
      const down = el("button", "evt-builder-mini", "↓");
      down.type = "button";
      down.disabled = idx === selectedModules.length - 1;
      down.setAttribute("aria-label", "Descer cena");
      down.onclick = () => { selectedModules = moveModule(selectedModules, idx, 1); renderAlloc(); };
      const rm = el("button", "evt-builder-mini is-danger", "×");
      rm.type = "button";
      rm.setAttribute("aria-label", "Remover cena");
      rm.onclick = () => { selectedModules.splice(idx, 1); renderAlloc(); };
      ctrls.append(up, down, rm);
      row.appendChild(ctrls);
      seqList.appendChild(row);
    });
  }

  function loadIntoForm(ev) {
    editingId = ev ? ev.id : null;
    nameInput.value = ev ? ev.name : "";
    idHint.textContent = editingId ? `ID: ${editingId}` : `ID: ${toEventId(nameInput.value) || "gerado automaticamente"}`;
    selectedModules = ev ? (ev.modules || []).map((m) => m.id) : ["welcome", "weather"];
    const trg = ev ? savedTriggers.find((t) => t.event_id === ev.id) : null;
    if (trg) {
      trigType.value = trg.type;
      if (trg.type === "voice" || trg.type === "text") {
        trigValInput.value = (trg.parameters?.phrases || trg.parameters?.aliases || []).join(", ");
      } else if (trg.type === "schedule") {
        trigValInput.value = trg.parameters?.schedule?.time || "";
        selectedDays.clear();
        (trg.parameters?.schedule?.days || [0, 1, 2, 3, 4, 5, 6]).forEach((d) => selectedDays.add(d));
        Array.from(daysWrap.children).forEach((b, idx) => b.classList.toggle("is-on", selectedDays.has(idx)));
      } else {
        trigValInput.value = "";
      }
    } else {
      trigType.value = "voice";
      trigValInput.value = "";
    }
    saveBtn.textContent = editingId ? "Atualizar evento" : "Salvar evento";
    syncTriggerUI();
    renderAlloc();
  }

  function renderSaved() {
    eventsContainer.replaceChildren();
    if (!savedEvents.length) {
      eventsContainer.appendChild(el("p", "evt-builder-empty", "Nenhum evento salvo."));
      return;
    }
    savedEvents.forEach((ev) => {
      const card = el("div", `evt-builder-card${editingId === ev.id ? " is-active" : ""}`);
      card.appendChild(el("strong", "", ev.name));
      const trgs = savedTriggers.filter((t) => t.event_id === ev.id);
      card.appendChild(el("small", "", `${(ev.modules || []).length} cena(s) · ${trgs.length ? formatTrigger(trgs[0]) : "sem gatilho"}`));
      const row = el("div", "evt-builder-card-actions");
      const editBtn = el("button", "evt-builder-mini", "Editar");
      editBtn.type = "button";
      editBtn.onclick = () => { loadIntoForm(ev); renderSaved(); };
      const runBtn = el("button", "evt-builder-mini", "Executar");
      runBtn.type = "button";
      runBtn.onclick = () => { destroy(); onRunEvent?.(ev.id); };
      const delBtn = el("button", "evt-builder-mini is-danger", "Excluir");
      delBtn.type = "button";
      delBtn.onclick = async () => {
        try {
          for (const t of trgs) await apiDelete(`/api/events/triggers/${encodeURIComponent(t.id)}`).catch(() => {});
          await apiDelete(`/api/events/definitions/${encodeURIComponent(ev.id)}`);
          notify("Evento excluído", ev.name, "info");
          await refreshAll();
          if (editingId === ev.id) loadIntoForm(null);
        } catch (err) {
          notify("Erro ao excluir", err.message || "Falha ao excluir evento.", "error");
        }
      };
      row.append(editBtn, runBtn, delBtn);
      card.appendChild(row);
      eventsContainer.appendChild(card);
    });
  }

  async function refreshAll() {
    try {
      const [evRes, trgRes] = await Promise.all([
        apiGet("/api/events/definitions"),
        apiGet("/api/events/triggers").catch(() => ({ triggers: [] })),
      ]);
      if (disposed) return;
      const allEvents = Array.isArray(evRes?.events) ? evRes.events : [];
      savedEvents = allEvents.filter((ev) => !isOwnedByExternalAutomation(ev));
      const allowedIds = new Set(savedEvents.map((ev) => ev.id));
      savedTriggers = (Array.isArray(trgRes?.triggers) ? trgRes.triggers : []).filter((t) => allowedIds.has(t.event_id));
      renderSaved();
    } catch (err) {
      if (!disposed) notify("Erro ao carregar eventos", err.message || "Não foi possível consultar /api/events.", "error");
    }
  }

  function destroy() {
    if (disposed) return;
    disposed = true;
    document.body.style.overflow = prevOverflow;
    window.removeEventListener("keydown", onKey, true);
    backdrop.remove();
    onClose?.();
  }

  const onKey = (e) => {
    if (e.key === "Escape") {
      e.stopPropagation();
      destroy();
    }
  };

  closeBtn.onclick = destroy;
  backdrop.onclick = (e) => { if (e.target === backdrop) destroy(); };
  window.addEventListener("keydown", onKey, true);
  nameInput.oninput = () => {
    if (!editingId) idHint.textContent = `ID: ${toEventId(nameInput.value) || "gerado automaticamente"}`;
  };
  trigType.onchange = syncTriggerUI;
  newBtn.onclick = () => { loadIntoForm(null); renderSaved(); nameInput.focus(); };

  form.onsubmit = async (e) => {
    e.preventDefault();
    const name = nameInput.value.trim();
    const eventId = editingId || toEventId(name);
    if (!name || !eventId) {
      notify("Nome inválido", "Informe um nome válido para o evento.", "error");
      return;
    }
    if (!selectedModules.length) {
      notify("Nenhuma cena selecionada", "Adicione pelo menos uma cena na ordem de execução.", "error");
      return;
    }
    let triggerPayload;
    try {
      const tz = window.orosApp?.store?.state?.prefs?.timezone || "America/Sao_Paulo";
      triggerPayload = buildTriggerPayload({
        type: trigType.value,
        name,
        eventId,
        value: trigValInput.value,
        days: Array.from(selectedDays).sort((a, b) => a - b),
        timezone: tz,
      });
    } catch (err) {
      notify("Gatilho inválido", err.message, "error");
      return;
    }

    saveBtn.disabled = true;
    try {
      const defPayload = {
        id: eventId,
        name,
        enabled: true,
        modules: selectedModules.map((id) => ({ id, enabled: true, config: {}, depends_on: [] })),
      };
      if (editingId) {
        await apiPatch(`/api/events/definitions/${encodeURIComponent(editingId)}`, {
          name: defPayload.name,
          modules: defPayload.modules,
        });
        const oldTrgs = savedTriggers.filter((t) => t.event_id === editingId);
        for (const t of oldTrgs) await apiDelete(`/api/events/triggers/${encodeURIComponent(t.id)}`).catch(() => {});
      } else {
        await apiPost("/api/events/definitions", defPayload);
      }
      await apiPost("/api/events/triggers", triggerPayload);
      notify("Evento salvo", `${name} (${selectedModules.length} cenas)`, "success");
      editingId = eventId;
      await refreshAll();
    } catch (err) {
      notify("Falha ao salvar evento", err.message || "Erro desconhecido.", "error");
    } finally {
      saveBtn.disabled = false;
    }
  };

  syncTriggerUI();
  renderAlloc();
  refreshAll();
  nameInput.focus();
  return { destroy };
}
