/** Faithful integration of OROS_DESIGN_SPEC/OROS_Daily_Tasks_Blueprint_V3.html. */

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = String(text);
  return node;
}

export function mapBlueprintPayload(scene) {
  const data = scene?.data || {};
  const availability = scene?.availability || (Array.isArray(data.tasks) && data.tasks.length ? "available" : "empty");
  const tasks = Array.isArray(data.tasks) ? data.tasks : [];
  const components = Array.isArray(data.components) ? data.components : [];
  const relations = Array.isArray(data.relations) ? data.relations : [];
  const groups = Array.isArray(data.groups) ? data.groups : [];
  const cycles = new Set(Array.isArray(data.dependency_cycles) ? data.dependency_cycles : []);
  const modeled = Boolean(data.architecture_available) && components.length > 0;
  const blockedStates = new Set(["unavailable", "failed", "not_configured", "unauthorized"]);

  const projects = groups.length
    ? groups.map((grp) => {
        const pid = grp.project_id || "unassigned";
        const pname = grp.project_name || "Sem projeto associado";
        const groupTaskIds = new Set(Array.isArray(grp.task_ids) ? grp.task_ids : []);
        const pTasks = tasks
          .filter((t) => groupTaskIds.has(t.id) || (t.project_id || "unassigned") === pid)
          .map((t) => ({
            id: String(t.id),
            node: modeled && t.component_id ? String(t.component_id) : `grp:${pid}`,
            title: String(t.title || "Sem título"),
            description: t.ineligible_reason ? `Status: ${t.state} · motivo: ${t.ineligible_reason}` : `Estado: ${t.state}`,
            status: t.state === "completed" ? "done" : t.eligible ? "pending" : "blocked",
            eligible: Boolean(t.eligible),
            ineligibleReason: t.ineligible_reason || null,
            priority: t.priority ?? 3,
            deadline: t.deadline || null,
            deps: Array.isArray(t.dependencies) ? t.dependencies.map(String) : [],
            blockers: Array.isArray(t.blockers) ? t.blockers.map(String) : [],
            inCycle: cycles.has(t.id),
          }));

        let nodes;
        let edges = [];
        if (modeled) {
          const pComps = components.filter((c) => !c.project_id || c.project_id === grp.project_id);
          const list = pComps.length ? pComps : [{ id: `grp:${pid}`, name: pname }];
          const cols = Math.min(3, Math.max(1, list.length));
          nodes = list.map((c, i) => {
            const row = Math.floor(i / cols);
            const col = i % cols;
            const x = (col - (cols - 1) / 2) * 250;
            const y = (row - (Math.ceil(list.length / cols) - 1) / 2) * 115;
            return [String(c.id), String(c.name || c.id), "Componente", x, y];
          });
          const nodeIds = new Set(nodes.map((n) => n[0]));
          edges = relations
            .filter((r) => nodeIds.has(String(r.from)) && nodeIds.has(String(r.to)))
            .map((r) => [String(r.from), String(r.to)]);
        } else {
          nodes = [[`grp:${pid}`, pname, "Representação simplificada", 0, 0]];
        }
        return { id: String(pid), name: String(pname), nodes, edges, tasks: pTasks };
      })
    : [];

  return {
    available: !blockedStates.has(availability) && projects.length > 0 && tasks.length > 0,
    availability: blockedStates.has(availability) ? availability : tasks.length ? "available" : "empty",
    representation: modeled ? "modeled" : "simplified",
    architectureAvailable: modeled,
    dependencyCycles: [...cycles],
    projects,
  };
}

export function createDailyTasksBlueprintScene() {
  let root = null;
  let canvas = null;
  let g = null;
  let eyebrowEl = null;
  let titleEl = null;
  let subEl = null;
  let annotation = null;
  let breadcrumbEl = null;
  let backBtn = null;
  let scope = null;

  let model = { available: false, availability: "empty", representation: "simplified", projects: [], dependencyCycles: [] };
  let level = "landscape";
  let project = null;
  let node = null;
  let task = null;
  let cam = { x: 0, y: 0, z: 1 };
  let target = { x: 0, y: 0, z: 1 };
  let w = 1;
  let h = 1;
  let hit = [];
  let accent = "#38bdf8";
  let secondary = "#818cf8";
  let mx = 0;
  let my = 0;
  let px = 0;
  let py = 0;
  let elapsed = 0;
  let age = 0;
  let last = 0;
  let paused = false;
  let raf = 0;
  let drag = null;
  let completed = false;

  const reduced = () => typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;
  const allTasks = () => model.projects.flatMap((p) => p.tasks.map((t) => ({ ...t, project: p.id })));
  const lookup = (id) => allTasks().find((t) => t.id === id);
  const blockers = (t) => (t?.deps || []).filter((id) => lookup(id)?.status !== "done");
  const chain = (t, seen = new Set()) => {
    for (const id of blockers(t)) {
      if (seen.has(id)) continue;
      seen.add(id);
      const dep = lookup(id);
      if (dep) chain(dep, seen);
    }
    return seen;
  };
  const taskColor = (t) => (t.status === "done" ? "#34d399" : !t.eligible || blockers(t).length || t.inCycle ? "#fbbf24" : accent);

  function refreshTheme(style) {
    const s = style || (typeof getComputedStyle === "function" && typeof document !== "undefined" ? getComputedStyle(document.documentElement) : null);
    if (!s) return;
    accent = s.getPropertyValue?.("--accent-hex")?.trim() || "#38bdf8";
    secondary = s.getPropertyValue?.("--secondary-hex")?.trim() || "#818cf8";
  }

  function resize() {
    if (!canvas || !g) return;
    const cw = canvas.clientWidth;
    const ch = canvas.clientHeight;
    if (!cw || !ch) return;
    w = cw;
    h = ch;
    const d = Math.min(typeof devicePixelRatio === "number" ? devicePixelRatio : 1, 2);
    canvas.width = w * d;
    canvas.height = h * d;
    g.setTransform(d, 0, 0, d, 0, 0);
  }

  const fit = () => Math.min(w / 1100, h / 680);

  function updateUI() {
    age = 0;
    if (!annotation) return;
    annotation.replaceChildren();
    annotation.hidden = !node;
    const pending = allTasks().filter((t) => t.status !== "done");
    const blockedCount = pending.filter((t) => !t.eligible || blockers(t).length || t.inCycle).length;
    if (eyebrowEl) {
      const modeLabel = model.representation === "modeled" ? "ARQUITETURA MODELADA" : "REPRESENTAÇÃO SIMPLIFICADA";
      eyebrowEl.textContent = `DAILY TASKS / ${project?.name || modeLabel}`;
    }
    if (titleEl) {
      titleEl.textContent = completed
        ? "Planejamento apresentado."
        : !model.available
          ? model.availability === "empty"
            ? "Nenhuma tarefa ativa."
            : "Tarefas indisponíveis."
          : level === "ending"
            ? "Retornando à visão global."
            : node
              ? node[1]
              : project
                ? project.name
                : "Seu dia, em arquitetura.";
    }
    if (subEl) {
      subEl.textContent = !model.available
        ? "Nenhum dado fictício exibido."
        : completed
          ? "As tarefas permanecem em seus estados reais."
          : `${pending.length} pendente(s) · ${blockedCount} bloqueada(s) · ${model.projects.length} projeto(s)${model.dependencyCycles.length ? ` · ${model.dependencyCycles.length} ciclo(s)` : ""}`;
    }
    if (breadcrumbEl) breadcrumbEl.textContent = ["PROJETOS", project?.name, node?.[1], task?.title].filter(Boolean).join(" / ");
    if (backBtn) backBtn.disabled = level === "landscape";

    if (node) {
      annotation.appendChild(el("small", "", task ? "TASK INSPECTION" : "COMPONENT FOCUS"));
      if (task) {
        annotation.appendChild(el("h2", "", task.title));
        annotation.appendChild(el("p", "", task.description));
        annotation.appendChild(el("p", "", task.status === "done" ? "✓ Concluída" : task.eligible ? "● Elegível" : "◇ Bloqueada / Inelegível"));
        if (task.inCycle) annotation.appendChild(el("p", "warning", "Ciclo de dependência detectado"));
        const deps = [...chain(task)];
        if (deps.length) {
          annotation.appendChild(el("p", "warning", "Pré-requisitos pendentes"));
          deps.forEach((id) => {
            const dep = lookup(id);
            if (dep) {
              const b = el("button", "", `↳ ${dep.title}`);
              b.type = "button";
              b.onclick = () => selectTask(dep.id);
              annotation.appendChild(b);
            } else {
              annotation.appendChild(el("p", "warning", `Dependência ausente: ${id}`));
            }
          });
        }
      } else {
        annotation.appendChild(el("h2", "", "Tarefas do grupo"));
        project.tasks.filter((t) => t.node === node[0]).forEach((t) => {
          const b = el("button", "", `${t.status === "done" ? "✓ " : t.eligible ? "● " : "◇ "}${t.title}`);
          b.type = "button";
          b.onclick = () => selectTask(t.id);
          annotation.appendChild(b);
        });
      }
    }
  }

  function landscape() { level = "landscape"; project = node = task = null; target = { x: 0, y: 0, z: 1 }; completed = false; updateUI(); }
  function selectProject(id) { project = model.projects.find((p) => p.id === id) || null; if (!project) return; level = "project"; node = task = null; target = { x: 0, y: 0, z: 1.18 }; updateUI(); }
  function selectNode(id) { node = project?.nodes.find((n) => n[0] === id) || null; if (!node) return; level = "component"; task = null; target = { x: node[3] + 150, y: node[4], z: 1.75 }; updateUI(); }
  function selectTask(id) {
    const t = lookup(id);
    if (!t) return;
    project = model.projects.find((p) => p.id === t.project) || null;
    node = project?.nodes.find((n) => n[0] === t.node) || null;
    if (!node) return;
    task = t;
    level = "task";
    target = { x: node[3] + 150, y: node[4], z: 1.75 };
    updateUI();
  }
  function back() { if (task && node) selectNode(node[0]); else if (node && project) selectProject(project.id); else landscape(); }
  function next() {
    if (level === "ending" || completed) return;
    const pending = allTasks().filter((t) => t.status !== "done");
    if (!pending.length) { finish(); return; }
    if (!project) { selectProject(pending[0].project); return; }
    if (!node) { const t = pending.find((x) => x.project === project.id); if (t) selectNode(t.node); else finish(); return; }
    if (!task) { const t = pending.find((x) => x.project === project.id && x.node === node[0]); if (t) selectTask(t.id); else finish(); return; }
    const i = pending.findIndex((x) => x.id === task.id);
    if (i + 1 < pending.length) selectTask(pending[i + 1].id);
    else finish();
  }
  function finish() { level = "ending"; project = node = task = null; target = { x: 0, y: 0, z: 0.8 }; updateUI(); }

  function line(pts, col, lw = 1, dash = []) {
    g.strokeStyle = col; g.lineWidth = lw; g.setLineDash(dash); g.beginPath();
    pts.forEach((p, i) => (i ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1])));
    g.stroke(); g.setLineDash([]);
  }
  function text(v, x, y, size, col, align = "left", mono = false) {
    g.font = `${size}px ${mono ? "monospace" : "system-ui, sans-serif"}`; g.textAlign = align; g.fillStyle = col; g.fillText(v, x, y);
  }
  function rect(x, y, W, H, col, fill) {
    g.beginPath(); if (g.roundRect) g.roundRect(x, y, W, H, 4); else g.rect(x, y, W, H);
    g.fillStyle = fill; g.fill(); g.strokeStyle = col; g.lineWidth = 1; g.stroke();
  }

  function frame(now) {
    raf = 0;
    const dt = last ? Math.min(0.05, (now - last) / 1000) : 0;
    last = now;
    if (!paused) { elapsed += dt; age += dt; }
    const isReduced = reduced();
    const k = isReduced ? 1 : 1 - Math.exp(-dt * 4);
    for (const key of ["x", "y", "z"]) cam[key] += (target[key] - cam[key]) * k;
    px += (mx - px) * k;
    py += (my - py) * k;

    if (g && w && h) {
      const S = fit() * cam.z;
      const dx = isReduced ? 0 : px * 18;
      const dy = isReduced ? 0 : py * 14;
      const P = (x, y) => [w * 0.5 + (x - cam.x) * S + dx, h * 0.52 + (y - cam.y) * S + dy];
      g.fillStyle = "#040a11";
      g.fillRect(0, 0, w, h);
      const glow = g.createRadialGradient(w * 0.45, h * 0.5, 0, w * 0.45, h * 0.5, w * 0.65);
      glow.addColorStop(0, `${accent}18`);
      glow.addColorStop(1, "#040a1100");
      g.fillStyle = glow;
      g.fillRect(0, 0, w, h);

      for (let layer = 0; layer < 2; layer++) {
        const step = (layer ? 100 : 20) * S;
        const ox = w / 2 - cam.x * S + dx * (layer ? 1 : 0.35);
        const oy = h * 0.52 - cam.y * S + dy * (layer ? 1 : 0.35);
        g.strokeStyle = `${accent}${layer ? "24" : "0c"}`;
        g.lineWidth = 0.6;
        g.beginPath();
        for (let x = ((ox % step) + step) % step; x < w; x += step) { g.moveTo(x, 0); g.lineTo(x, h); }
        for (let y = ((oy % step) + step) % step; y < h; y += step) { g.moveTo(0, y); g.lineTo(w, y); }
        g.stroke();
      }

      hit = [];
      const form = isReduced ? 1 : Math.min(1, elapsed / 2.2);
      if (model.available && (level === "landscape" || level === "ending")) {
        const count = model.projects.length;
        const cols = Math.min(3, Math.max(1, count));
        model.projects.forEach((p, i) => {
          const row = Math.floor(i / cols);
          const col = i % cols;
          let [x, y] = P((col - (cols - 1) / 2) * 310, (row - (Math.ceil(count / cols) - 1) / 2) * 220);
          const W = 280 * S;
          const H = 190 * S;
          x -= W / 2; y -= H / 2;
          g.globalAlpha = Math.max(0, Math.min(1, form * 2 - i * 0.15)) * (level === "ending" ? Math.max(0, 1 - age / 3) : 1);
          rect(x, y, W, H, `${accent}70`, "#091723e8");
          text(p.name, x + 15 * S, y + 25 * S, 19 * S, "#edf5ff");
          text(`${p.tasks.filter((t) => t.status !== "done").length} PENDENTES`, x + 15 * S, y + 43 * S, 10 * S, accent, "left", true);
          const mini = (n) => [x + W / 2 + n[3] * S * 0.35, y + H * 0.64 + n[4] * S * 0.29];
          p.edges.forEach(([u, v]) => {
            const A = p.nodes.find((n) => n[0] === u);
            const B = p.nodes.find((n) => n[0] === v);
            if (A && B) line([mini(A), mini(B)], `${accent}45`);
          });
          p.nodes.forEach((n) => {
            const q = mini(n);
            const ts = p.tasks.filter((t) => t.node === n[0] && t.status !== "done");
            rect(q[0] - 19 * S, q[1] - 7 * S, 38 * S, 14 * S, ts.length ? taskColor(ts[0]) : `${accent}35`, "#102231");
          });
          hit.push({ x, y, W, H, action: () => selectProject(p.id) });
          g.globalAlpha = 1;
        });
      } else if (project) {
        const deps = chain(task);
        const depNodes = new Set([...deps].map((id) => lookup(id)).filter((t) => t?.project === project.id).map((t) => t.node));
        project.edges.forEach(([u, v], i) => {
          const A = project.nodes.find((n) => n[0] === u);
          const B = project.nodes.find((n) => n[0] === v);
          if (!A || !B) return;
          const p = P(A[3], A[4] + 29);
          const q = P(B[3], B[4] - 29);
          const mid = (p[1] + q[1]) / 2;
          g.globalAlpha = Math.max(0, Math.min(1, form * 2 - i * 0.08));
          line([p, [p[0], mid], [q[0], mid], q], node && u !== node[0] && v !== node[0] ? `${accent}20` : `${accent}80`, 1.2);
          g.globalAlpha = 1;
        });
        if (task) {
          deps.forEach((id) => {
            const t = lookup(id);
            if (t?.project !== project.id) return;
            const A = project.nodes.find((n) => n[0] === t.node);
            if (!A || A === node) return;
            const p = P(A[3], A[4]);
            const q = P(node[3], node[4]);
            const mid = (p[1] + q[1]) / 2;
            g.lineDashOffset = isReduced ? 0 : -elapsed * 25;
            line([p, [p[0], mid], [q[0], mid], q], "#fbbf24", 2, [6, 5]);
          });
        }
        project.nodes.forEach((n, i) => {
          let [x, y] = P(n[3], n[4]);
          const W = 210 * S;
          const H = 62 * S;
          x -= W / 2; y -= H / 2;
          const ts = project.tasks.filter((t) => t.node === n[0]);
          const pending = ts.filter((t) => t.status !== "done");
          const selected = node === n;
          const required = depNodes.has(n[0]);
          const col = required ? "#fbbf24" : pending.length ? pending.every((t) => !t.eligible || blockers(t).length) ? "#fbbf24" : accent : ts.length ? "#34d399" : "#627b90";
          g.globalAlpha = Math.max(0, Math.min(1, form * 2 - i * 0.09)) * (node && !selected && !required ? 0.25 : 1);
          rect(x, y, W, H, `${col}bb`, "#0c1b28");
          text(n[1], x + 11 * S, y + 23 * S, 15 * S, "#edf5ff");
          text(n[2], x + 11 * S, y + 42 * S, 10 * S, "#9db4c7");
          if (pending.length) text(String(pending.length).padStart(2, "0"), x + W - 10 * S, y + 18 * S, 11 * S, col, "right", true);
          hit.push({ x, y, W, H, action: () => selectNode(n[0]) });
          g.globalAlpha = 1;
        });
      }
      if (level === "ending" && age > 2) {
        const f = Math.min(1, (age - 2) / 0.6);
        g.globalAlpha = f;
        const x = w / 2; const y = h * 0.5;
        g.strokeStyle = "#34d399"; g.lineWidth = 2; g.beginPath(); g.arc(x, y, 35 * fit(), 0, Math.PI * 2); g.stroke();
        line([[x - 13 * fit(), y], [x - 3 * fit(), y + 10 * fit()], [x + 16 * fit(), y - 12 * fit()]], "#34d399", 3);
        g.globalAlpha = 1;
        if (age > 3 && !completed) { completed = true; updateUI(); }
      }
    }

    if (root && typeof document !== "undefined" && !document.hidden) {
      raf = requestAnimationFrame(frame);
      scope?.trackRaf(raf);
    }
  }

  function start() {
    if (!raf && typeof requestAnimationFrame === "function" && (typeof document === "undefined" || !document.hidden)) {
      last = 0;
      raf = requestAnimationFrame(frame);
      scope?.trackRaf(raf);
    }
  }

  return {
    mount(container, ctx = {}) {
      scope = ctx.scope || null;
      paused = false;
      elapsed = 0;
      cam = { x: 0, y: 0, z: 0.75 };
      model = mapBlueprintPayload(ctx.scene);
      refreshTheme(ctx.theme);

      root = el("section", "evt-blueprint");
      canvas = el("canvas", "evt-bp-canvas");
      g = canvas.getContext?.("2d") || null;
      scope?.trackCanvas(canvas);

      const header = el("header", "evt-bp-head");
      const hLeft = el("span", "");
      hLeft.appendChild(document.createTextNode("O.R.O.S. "));
      hLeft.appendChild(el("b", "", "/ BLUEPRINT"));
      header.appendChild(hLeft);
      header.appendChild(el("span", "", "ARCHITECTURE INTELLIGENCE"));

      const heading = el("section", "evt-bp-heading");
      eyebrowEl = el("small", "", "");
      titleEl = el("h1", "", "Seu dia, em arquitetura.");
      subEl = el("p", "", "");
      heading.appendChild(eyebrowEl);
      heading.appendChild(titleEl);
      heading.appendChild(subEl);

      annotation = el("aside", "evt-bp-aside");
      annotation.hidden = true;

      const legend = el("div", "evt-bp-legend");
      legend.appendChild(el("span", "", "● Elegível"));
      legend.appendChild(el("span", "", "◇ Bloqueada"));
      legend.appendChild(el("span", "", "✓ Concluída"));

      const nav = el("nav", "evt-bp-nav");
      backBtn = el("button", "", "← Voltar"); backBtn.type = "button"; backBtn.onclick = back;
      const nextBtn = el("button", "", "Próximo foco →"); nextBtn.type = "button"; nextBtn.onclick = next;
      nav.appendChild(backBtn); nav.appendChild(nextBtn);

      const footer = el("footer", "evt-bp-footer");
      breadcrumbEl = el("span", "", "");
      footer.appendChild(breadcrumbEl);

      root.appendChild(canvas);
      root.appendChild(header);
      root.appendChild(heading);
      root.appendChild(annotation);
      root.appendChild(legend);
      root.appendChild(nav);
      root.appendChild(footer);
      container.replaceChildren(root);

      scope?.trackListener(canvas, "pointermove", (e) => {
        if (!w || !h) return;
        const r = canvas.getBoundingClientRect();
        mx = (e.clientX - r.left) / w - 0.5;
        my = (e.clientY - r.top) / h - 0.5;
        if (drag) {
          target.x = drag.x - (e.clientX - drag.px) / (fit() * cam.z);
          target.y = drag.y - (e.clientY - drag.py) / (fit() * cam.z);
        }
      });
      scope?.trackListener(canvas, "pointerleave", () => { mx = my = 0; drag = null; });
      scope?.trackListener(canvas, "pointerdown", (e) => { drag = { x: target.x, y: target.y, px: e.clientX, py: e.clientY }; });
      scope?.trackListener(canvas, "pointerup", (e) => {
        if (drag && Math.hypot(e.clientX - drag.px, e.clientY - drag.py) < 6) {
          const b = canvas.getBoundingClientRect();
          const x = e.clientX - b.left; const y = e.clientY - b.top;
          hit.slice().reverse().find((v) => x >= v.x && x <= v.x + v.W && y >= v.y && y <= v.y + v.H)?.action();
        }
        drag = null;
      });
      scope?.trackListener(canvas, "wheel", (e) => {
        e.preventDefault();
        target.z = Math.max(0.55, Math.min(3, target.z * Math.exp(-e.deltaY * 0.001)));
      }, { passive: false });

      if (typeof ResizeObserver === "function") {
        const ro = new ResizeObserver(resize);
        ro.observe(root);
        scope?.trackObserver(ro);
      }
      if (typeof document !== "undefined") {
        scope?.trackListener(document, "visibilitychange", () => {
          if (document.hidden) { if (raf && typeof cancelAnimationFrame === "function") cancelAnimationFrame(raf); raf = 0; }
          else start();
        });
      }
      resize();
      landscape();
      start();
    },
    enter() {},
    update(scene, ctx = {}) {
      model = mapBlueprintPayload(scene);
      if (ctx.theme) refreshTheme(ctx.theme);
      landscape();
    },
    refreshTheme,
    updateTheme: refreshTheme,
    selectProject,
    selectNode,
    selectTask,
    advance: next,
    finish,
    pause() { paused = true; },
    resume() { paused = false; start(); },
    exit() { if (raf && typeof cancelAnimationFrame === "function") cancelAnimationFrame(raf); raf = 0; },
    destroy() { if (raf && typeof cancelAnimationFrame === "function") cancelAnimationFrame(raf); raf = 0; paused = false; hit = []; root = null; canvas = null; g = null; scope = null; },
  };
}
