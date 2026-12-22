/** Faithful integration of OROS_DESIGN_SPEC/OROS_Calendar_Chronos_V11.html (Temporal Warp). */

const clamp = (x) => Math.max(0, Math.min(1, x));
const ease = (x) => { const c = clamp(x); return c * c * c * (c * (c * 6 - 15) + 10); };
const mix = (a, b, p) => a + (b - a) * p;
const fmtHour = (x) => {
  const safe = Math.max(0, Math.min(24, x));
  let hh = Math.floor(safe);
  let mm = Math.round((safe - hh) * 60);
  if (mm === 60) { hh += 1; mm = 0; }
  return `${String(hh).padStart(2, "0")}:${String(mm).padStart(2, "0")}`;
};

function toLocalDecimalHour(iso, timeZone) {
  if (!iso) return null;
  const date = new Date(iso);
  if (!Number.isFinite(date.getTime())) return null;
  try {
    const parts = new Intl.DateTimeFormat("en-GB", {
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
      ...(timeZone ? { timeZone } : {}),
    }).formatToParts(date);
    const h = Number(parts.find((p) => p.type === "hour")?.value ?? 0) % 24;
    const m = Number(parts.find((p) => p.type === "minute")?.value ?? 0);
    return h + m / 60;
  } catch {
    return date.getHours() + date.getMinutes() / 60;
  }
}

function nowDecimalHour(timeZone) {
  return toLocalDecimalHour(new Date().toISOString(), timeZone) ?? 0;
}

export function mapChronosPayload(scene, userTimezone = "") {
  const data = scene?.data || {};
  const availability = scene?.availability || data.state || "unavailable";
  const tz = userTimezone || data.timezone || "";
  const rawEvents = Array.isArray(data.events) ? data.events : [];
  const events = [];
  for (const raw of rawEvents) {
    if (!raw || typeof raw !== "object" || raw.status === "cancelled") continue;
    const allDay = Boolean(raw.all_day);
    let start = allDay ? 0 : toLocalDecimalHour(raw.start, tz || raw.timezone);
    let end = allDay ? 24 : toLocalDecimalHour(raw.end, tz || raw.timezone);
    if (start == null || end == null) continue;
    let overnight = false;
    if (!allDay && end <= start) {
      // Event crosses midnight; clamp to end of current day view window.
      end = 24;
      overnight = true;
    }
    if (end <= start) continue;
    events.push({
      id: String(raw.id || `${raw.title || "ev"}:${start}`),
      calendarId: raw.calendar_id || null,
      recurrenceId: raw.recurrence_id || null,
      title: String(raw.title || "Sem título"),
      category: allDay ? "DIA INTEIRO" : raw.recurrence_id ? "RECORRENTE" : "COMPROMISSO",
      location: raw.location ? String(raw.location) : "",
      allDay,
      overnight,
      start,
      end,
      startIso: raw.start || null,
      endIso: raw.end || null,
    });
  }
  events.sort((a, b) => a.start - b.start);

  const freeIntervals = Array.isArray(data.free_intervals)
    ? data.free_intervals
        .map((iv) => {
          const s = toLocalDecimalHour(iv?.start, tz);
          const e = toLocalDecimalHour(iv?.end, tz);
          if (s == null || e == null || e <= s) return null;
          return `${fmtHour(s)}–${fmtHour(e)}`;
        })
        .filter(Boolean)
    : null;
  const conflicts = Array.isArray(data.conflicts) ? data.conflicts : [];
  const busyMinutes = Number.isFinite(Number(data.busy_minutes)) ? Number(data.busy_minutes) : null;
  const blocked = new Set(["not_configured", "unauthorized", "unavailable", "failed", "rate_limited"]).has(availability);
  return {
    available: !blocked && events.length > 0,
    availability: blocked ? availability : events.length ? "available" : "empty",
    partial: scene?.data_completeness === "partial" || availability === "stale",
    timezone: tz,
    events,
    freeIntervals,
    conflicts,
    busyMinutes,
  };
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = String(text);
  return node;
}

export function createCalendarChronosScene() {
  let root = null;
  let canvas = null;
  let g = null;
  let heading = null;
  let titleEl = null;
  let subEl = null;
  let cards = null;
  let details = null;
  let scope = null;

  let model = { available: false, availability: "empty", partial: false, timezone: "", events: [], freeIntervals: null, conflicts: [], busyMinutes: null };
  let nodes = [];
  let w = 0;
  let h = 0;
  let t = 0;
  let last = 0;
  let raf = 0;
  let closing = false;
  let ended = false;
  let paused = false;
  let px = 0;
  let py = 0;
  let mx = 0;
  let my = 0;
  let focus = -1;
  let accent = "#38bdf8";
  let secondary = "#a855f7";

  const reduced = () => typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;

  function refreshTheme(style) {
    const s = style || (typeof getComputedStyle === "function" && typeof document !== "undefined" ? getComputedStyle(document.documentElement) : null);
    if (!s) return;
    accent = s.getPropertyValue?.("--accent-hex")?.trim() || "#38bdf8";
    secondary = s.getPropertyValue?.("--secondary-hex")?.trim() || "#a855f7";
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

  function rebuildCards() {
    if (!cards) return;
    cards.replaceChildren();
    nodes = model.events.map((e, i) => {
      const b = el("button", "evt-chronos-event");
      b.type = "button";
      const range = e.allDay ? "Dia inteiro" : `${fmtHour(e.start)} — ${e.overnight ? "00:00+" : fmtHour(e.end)}`;
      b.appendChild(el("small", "", e.category));
      b.appendChild(el("strong", "", range));
      b.appendChild(el("b", "", e.title));
      b.onclick = () => { focus = i; };
      cards.appendChild(b);
      return b;
    });
  }

  function line(x, y, X, Y, col, lw = 1) {
    g.strokeStyle = col;
    g.lineWidth = lw;
    g.beginPath();
    g.moveTo(x, y);
    g.lineTo(X, Y);
    g.stroke();
  }

  function dot(x, y, r, col) {
    g.fillStyle = col;
    g.beginPath();
    g.arc(x, y, r, 0, Math.PI * 2);
    g.fill();
  }

  function text(v, x, y, s, col, align = "center") {
    g.font = `300 ${s}px system-ui, sans-serif`;
    g.fillStyle = col;
    g.textAlign = align;
    g.fillText(v, x, y);
  }

  function finish() {
    if (!closing && !ended) {
      closing = true;
      t = 0;
    }
  }

  function frame(now) {
    raf = 0;
    const dt = last ? Math.min(0.05, (now - last) / 1000) : 0;
    last = now;
    if (!paused && (typeof document === "undefined" || !document.hidden)) t += dt;

    const isReduced = reduced();
    const p = isReduced ? (closing ? 0 : 1) : closing ? 1 - ease(t / 4) : ease((t - 2.2) / 3.2);
    const warp = Math.sin(Math.PI * p);
    const form = isReduced ? 1 : closing ? 1 : ease(t / 1.4);
    const rev = ease((p - 0.65) / 0.35);
    const blocked = new Set(["not_configured", "unauthorized", "unavailable", "failed", "rate_limited"]).has(model.availability);
    const done = closing && t >= 4.2;
    const col = done ? "#34d399" : accent;

    if (g && w && h) {
      const S = Math.min(w / 1280, h / 720);
      const cx = w / 2;
      const cy = h * 0.47;
      const R = h * 0.25;
      px += (mx - px) * 0.04;
      py += (my - py) * 0.04;
      const dx = !isReduced ? (px * 45 + Math.sin(now * 0.0003) * 10) * S : 0;
      const dy = !isReduced ? py * 35 * S : 0;

      g.fillStyle = "#03060c";
      g.fillRect(0, 0, w, h);
      const glow = g.createRadialGradient(cx + dx, cy + dy, 0, cx, cy, w * 0.65);
      glow.addColorStop(0, `${col}25`);
      glow.addColorStop(1, `${col}00`);
      g.fillStyle = glow;
      g.fillRect(0, 0, w, h);

      for (let j = 0; j < 160; j++) {
        const z = ((j % 9) + 1) / 9;
        const th = j * 2.39996;
        const rad = (0.1 + (j % 37) / 37) * w * 0.65 * (1 + warp * z * 1.7);
        const x = cx + Math.cos(th) * rad + dx * z * 2;
        const y = cy + Math.sin(th) * rad * 0.6 + dy * z * 2;
        g.globalAlpha = 0.15 + z * 0.35;
        line(x, y, x - Math.cos(th) * warp * 55 * z * S, y - Math.sin(th) * warp * 30 * z * S, j % 3 ? col : secondary, 0.8 * S);
        dot(x, y, (0.5 + z) * S, j % 3 ? col : secondary);
      }
      g.globalAlpha = 1;

      const timed = model.events.filter((e) => !e.allDay);
      const lo = timed.length ? Math.min(8, ...timed.map((e) => e.start)) : 8;
      const hi = timed.length ? Math.max(18, ...timed.map((e) => e.end)) : 18;
      const point = (u, l = 0) => {
        const th = -Math.PI / 2 + u * Math.PI * 2;
        const rr = R + l * 18 * S;
        const X = Math.cos(th) * rr;
        const Y = Math.sin(th) * rr;
        const k = 1 / (1 + (Y * Math.sin(warp * 0.95)) / (h * 0.9));
        return [
          mix(cx + X * k * (1 + warp * 0.4) + dx * (1 + l * 0.3), w * (0.08 + 0.84 * u), p),
          mix(cy + Y * Math.cos(warp * 0.95) * k + dy * (1 + l * 0.3), h * 0.57 + l * 7 * S, p) + Math.sin(u * Math.PI * 2) * warp * 65 * S,
        ];
      };

      for (let l = 3; l >= 0; l--) {
        g.globalAlpha = form * (l ? 0.35 * (1 - p) : 1);
        g.strokeStyle = l ? secondary : col;
        g.lineWidth = (l ? 1 : 2) * S;
        g.beginPath();
        for (let j = 0; j <= 180; j++) {
          const q = point(j / 180, l);
          if (j) g.lineTo(q[0], q[1]);
          else g.moveTo(q[0], q[1]);
        }
        g.stroke();
      }
      g.globalAlpha = form;
      for (let j = 0; j <= 60; j++) {
        const u = j / 60;
        const q = point(u);
        const th = -Math.PI / 2 + u * Math.PI * 2;
        const len = (j % 5 ? 5 : 12) * S;
        line(q[0], q[1], q[0] + Math.cos(th) * len * (1 - p), q[1] + mix(Math.sin(th) * len, -len, p), `${col}80`, S);
      }

      const hour = nowDecimalHour(model.timezone);
      const mins = (hour % 1) * 60;
      g.globalAlpha = (1 - p) * form;
      for (const [ang, len] of [[(hour % 12) * Math.PI / 6, R * 0.48], [mins * Math.PI / 30, R * 0.73]]) {
        line(cx + dx, cy + dy, cx + dx + Math.sin(ang) * len, cy + dy - Math.cos(ang) * len, col, 2 * S);
      }
      text(done ? "✓" : fmtHour(hour), cx + dx, cy + R * 0.42, 42 * S, "#eef7ff");
      text(
        done ? "AGENDA APRESENTADA" : blocked ? "AGENDA INDISPONÍVEL" : `${model.events.length} COMPROMISSO(S)`,
        cx + dx,
        cy + R * 0.66,
        13 * S,
        col,
      );
      g.globalAlpha = 1;

      const nextIdx = model.events.findIndex((e) => !e.allDay && e.start >= hour);
      model.events.forEach((e, i) => {
        const span = Math.max(1, hi - lo);
        const u = e.allDay ? (i + 0.5) / Math.max(1, model.events.length) : clamp((e.start - lo) / span);
        const q = point(u);
        const f = ease((p - 0.35 - i * 0.035) / 0.5);
        const b = nodes[i];
        if (!b) return;
        const bw = b.offsetWidth || 200;
        const bh = b.offsetHeight || 80;
        const x = Math.max(w * 0.02, Math.min(w * 0.98 - bw, q[0] - bw / 2));
        const y = i % 2 ? q[1] + 28 * S : q[1] - bh - 28 * S;
        dot(q[0], q[1], 8 * S, `${col}30`);
        dot(q[0], q[1], 4 * S, col);
        g.globalAlpha = f;
        line(q[0], q[1], x + bw / 2, i % 2 ? y : y + bh, `${col}70`);
        g.globalAlpha = 1;
        b.style.opacity = String(f);
        b.style.pointerEvents = f > 0.9 ? "auto" : "none";
        b.style.transform = `translate(${mix(q[0] - bw / 2, x, f)}px,${mix(q[1] - bh / 2, y, f)}px) scale(${Math.max(0.05, f)}) rotateY(${warp * 20 * (i % 2 ? 1 : -1)}deg)`;
        b.classList.toggle("next", i === (focus >= 0 ? focus : nextIdx));
        b.classList.toggle("past", !e.allDay && e.end <= hour);
      });

      g.globalAlpha = rev;
      for (let i = Math.ceil(lo); i <= hi; i += 2) {
        const x = point((i - lo) / Math.max(1, hi - lo))[0];
        text(fmtHour(i), x, h * 0.57 + 22 * S, 11 * S, "#8299ad");
      }
      if (!blocked && hour >= lo && hour <= hi) {
        const x = point((hour - lo) / Math.max(1, hi - lo))[0];
        line(x, h * 0.35, x, h * 0.76, `${col}80`);
        text("AGORA", x, h * 0.34, 12 * S, col);
      }
      g.globalAlpha = 1;
    }

    if (titleEl) {
      titleEl.textContent = done
        ? "Agenda apresentada."
        : model.availability === "not_configured"
          ? "Agenda não configurada."
          : model.availability === "unauthorized"
            ? "Autorização necessária."
            : blocked
              ? "Agenda indisponível."
              : model.availability === "empty"
                ? "Seu tempo está livre."
                : p > 0.5
                  ? "Sua agenda de hoje."
                  : "Seu dia, em perspectiva.";
    }
    if (heading) heading.style.opacity = String(done ? 1 : Math.max(0.25, Math.abs(p - 0.5) * 2));
    if (subEl) {
      if (model.availability === "not_configured") subEl.textContent = "Configure o Google Workspace em Config → Contas.";
      else if (model.availability === "unauthorized") subEl.textContent = "Autorize o acesso de leitura ao Google Calendar em Config → Contas.";
      else if (blocked) subEl.textContent = "Não foi possível consultar os eventos agora.";
      else if (model.availability === "empty") subEl.textContent = "Nenhum compromisso agendado na janela consultada.";
      else {
        const busyTxt = model.busyMinutes != null ? ` · ${model.busyMinutes} min ocupados` : "";
        const partialTxt = model.partial ? " · cobertura parcial" : "";
        subEl.textContent = `${model.events.length} compromisso(s)${busyTxt}${partialTxt}`;
      }
    }
    if (details) {
      details.style.opacity = String(rev);
      if (blocked || model.partial) {
        details.textContent = model.partial ? "Cobertura parcial: intervalos livres não confirmados." : "";
      } else {
        const parts = [];
        if (model.freeIntervals && model.freeIntervals.length) {
          parts.push(`Janelas livres: ${model.freeIntervals.join("  ·  ")}`);
        }
        if (model.conflicts.length) {
          parts.push(`ATENÇÃO: ${model.conflicts.length} sobreposição(ões)`);
        }
        details.textContent = parts.join("  |  ");
      }
    }

    if (done && !ended) {
      ended = true;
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
      closing = false;
      ended = false;
      t = 0;
      focus = -1;
      const tz = (typeof window !== "undefined" && window.orosApp?.store?.state?.prefs?.weatherTimezone) || "";
      model = mapChronosPayload(ctx.scene, tz);
      refreshTheme(ctx.theme);

      root = el("section", "evt-chronos");
      canvas = el("canvas", "evt-chronos-canvas");
      g = canvas.getContext?.("2d") || null;
      scope?.trackCanvas(canvas);

      const header = el("header", "evt-chronos-head");
      header.appendChild(document.createTextNode("O.R.O.S. / CHRONOS "));
      header.appendChild(el("span", "", "TEMPORAL INTELLIGENCE"));

      heading = el("section", "evt-chronos-heading");
      titleEl = el("h1", "", "Seu dia, em perspectiva.");
      subEl = el("p", "", "");
      heading.appendChild(titleEl);
      heading.appendChild(subEl);

      cards = el("div", "evt-chronos-cards");
      details = el("div", "evt-chronos-details");

      root.appendChild(canvas);
      root.appendChild(header);
      root.appendChild(heading);
      root.appendChild(cards);
      root.appendChild(details);
      container.replaceChildren(root);

      rebuildCards();
      scope?.trackListener(root, "pointermove", (e) => {
        if (!w || !h) return;
        const rect = root.getBoundingClientRect();
        mx = (e.clientX - rect.left) / w - 0.5;
        my = (e.clientY - rect.top) / h - 0.5;
      });
      if (typeof ResizeObserver === "function") {
        const ro = new ResizeObserver(resize);
        ro.observe(root);
        scope?.trackObserver(ro);
      }
      if (typeof document !== "undefined") {
        scope?.trackListener(document, "visibilitychange", () => {
          if (document.hidden) {
            if (raf && typeof cancelAnimationFrame === "function") cancelAnimationFrame(raf);
            raf = 0;
          } else {
            start();
          }
        });
      }
      resize();
      start();
    },
    enter() {},
    update(scene, ctx = {}) {
      const tz = (typeof window !== "undefined" && window.orosApp?.store?.state?.prefs?.weatherTimezone) || "";
      model = mapChronosPayload(scene, tz);
      if (ctx.theme) refreshTheme(ctx.theme);
      rebuildCards();
    },
    refreshTheme,
    updateTheme: refreshTheme,
    finish,
    pause() { paused = true; },
    resume() { paused = false; start(); },
    exit() {
      if (raf && typeof cancelAnimationFrame === "function") cancelAnimationFrame(raf);
      raf = 0;
    },
    destroy() {
      if (raf && typeof cancelAnimationFrame === "function") cancelAnimationFrame(raf);
      raf = 0;
      paused = false;
      nodes = [];
      root = null;
      canvas = null;
      g = null;
      scope = null;
    },
  };
}
