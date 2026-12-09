/* Module 08: Pulse & Telemetry (Live SVG Oscilloscope + Real Foundation Health/Notifications + Event Stream) */

import { apiGet } from "../api-client.js";
import { animateElementPop, isMotionDisabled } from "../motion.js";

export function render(container, { store, esc }) {
  let live = true;
  let sourceFilter = "ALL";
  let selectedEventId = store.state.pulseEvents[0]?.id || null;
  let phase = 0;
  let rafId = null;
  let lastWaveMs = 0;
  const WAVE_INTERVAL = 1000 / 32;
  let line1El = null;
  let line2El = null;
  let line1GlowEl = null;
  let line2GlowEl = null;
  let unsub = null;
  let unmounted = false;

  async function pullBackendTelemetry() {
    try {
      const [health, notifs] = await Promise.allSettled([
        apiGet("/api/foundation/health"),
        apiGet("/api/runtime/notifications"),
      ]);
      if (unmounted) return;
      if (health.status === "fulfilled" && health.value?.ok) {
        store.emitEvent("FOUNDATION", "health.snapshot", health.value, 3.2);
      }
      if (notifs.status === "fulfilled" && Array.isArray(notifs.value?.notifications)) {
        notifs.value.notifications.slice(0, 8).forEach((n) => {
          const exists = store.state.pulseEvents.some((ev) => ev.id === `rt-${n.id}`);
          if (!exists) {
            store.state.pulseEvents.unshift({
              id: `rt-${n.id}`,
              time: new Date().toTimeString().slice(0, 8),
              source: "RUNTIME",
              name: n.event_type || n.title || "notification",
              corr: n.task_id || "rt",
              latencyMs: 2.0,
              payload: n,
            });
          }
        });
      }
      draw();
    } catch {
      // keep local event buffer offline
    }
  }

  function buildPath(amp, freq, offset, width = 760, height = 140) {
    const pts = [];
    for (let x = 0; x <= width; x += 12) {
      const y =
        height / 2 +
        Math.sin(x * freq + phase + offset) * amp +
        Math.cos(x * freq * 1.9 - phase * 0.7) * (amp * 0.35);
      pts.push(`${x === 0 ? "M" : "L"} ${x} ${y.toFixed(1)}`);
    }
    return pts.join(" ");
  }

  function animateWave(now = performance.now()) {
    if (!live || unmounted || document.hidden) {
      rafId = null;
      return;
    }
    if (now - lastWaveMs >= WAVE_INTERVAL) {
      lastWaveMs = now;
      phase += 0.12;
      const d1 = buildPath(26, 0.022, 0);
      const d2 = buildPath(16, 0.031, 1.4);
      if (line1El) line1El.setAttribute("d", d1);
      if (line1GlowEl) line1GlowEl.setAttribute("d", d1);
      if (line2El) line2El.setAttribute("d", d2);
      if (line2GlowEl) line2GlowEl.setAttribute("d", d2);
    }
    if (!isMotionDisabled(store)) {
      rafId = requestAnimationFrame(animateWave);
    } else {
      rafId = null;
    }
  }

  function draw() {
    cancelAnimationFrame(rafId);
    const events = store.state.pulseEvents;
    const sources = ["ALL", ...new Set(events.map((e) => e.source))];
    const visible = events.filter((e) => sourceFilter === "ALL" || e.source === sourceFilter);
    const activeEv = events.find((e) => e.id === selectedEventId) || visible[0] || events[0];
    if (activeEv) selectedEventId = activeEv.id;

    const avgLat = events.length
      ? (events.reduce((acc, e) => acc + (e.latencyMs || 1.5), 0) / events.length).toFixed(1)
      : "1.8";

    container.innerHTML = `
      <section class="grid-12">
        <div class="panel col-span-3"><span class="kicker">Frequência Core</span><strong class="kpi-value tabular">14.8 Hz</strong><span class="badge badge-success">SINCRONIZADO</span></div>
        <div class="panel col-span-3"><span class="kicker">Latência Média</span><strong class="kpi-value tabular">${avgLat} ms</strong><span class="badge">RING BUFFER L1</span></div>
        <div class="panel col-span-3"><span class="kicker">Eventos em Sessão</span><strong class="kpi-value tabular">${events.length}</strong><span class="badge badge-accent">CORRELAÇÃO OK</span></div>
        <div class="panel col-span-3"><span class="kicker">Erros de Barramento</span><strong class="kpi-value tabular">0</strong><span class="badge badge-success">SAUDÁVEL</span></div>
      </section>

      <section class="panel corner-tick">
        <header class="panel-head">
          <div>
            <span class="kicker">TELEMETRIA // WAVEFORM DUAL-CHANNEL</span>
            <h2 class="panel-title">Sinal do Barramento (Core &amp; Voz)</h2>
          </div>
          <div class="chip-row">
            <button type="button" id="pulse-sync-btn" class="btn btn-sm">Sincronizar Backend</button>
            <button type="button" id="pulse-emit-test" class="btn btn-sm">Emitir Pulso</button>
            <button type="button" id="pulse-live-toggle" class="btn btn-sm ${live ? "btn-primary" : ""}">${live ? "Ao Vivo" : "Pausado"}</button>
          </div>
        </header>
        <svg class="pulse-svg-stage" viewBox="0 0 760 140" style="width:100%;height:140px;background:var(--surface-lowest);border:1px solid var(--border);border-radius:var(--radius);">
          <line x1="0" y1="70" x2="760" y2="70" stroke="var(--border)" stroke-dasharray="4 4" />
          <path id="pulse-line-1-glow" d="${buildPath(26, 0.022, 0)}" fill="none" stroke="var(--accent-hex)" stroke-width="5" stroke-opacity="0.2" />
          <path id="pulse-line-2-glow" d="${buildPath(16, 0.031, 1.4)}" fill="none" stroke="var(--secondary-hex)" stroke-width="4.5" stroke-opacity="0.18" />
          <path id="pulse-line-1" class="pulse-wave-glow" d="${buildPath(26, 0.022, 0)}" fill="none" stroke="var(--accent-hex)" stroke-width="2" />
          <path id="pulse-line-2" class="pulse-wave-glow" d="${buildPath(16, 0.031, 1.4)}" fill="none" stroke="var(--secondary-hex)" stroke-width="1.6" stroke-opacity="0.88" />
        </svg>
      </section>

      <div class="master-detail">
        <section class="panel">
          <header class="panel-head">
            <div>
              <h2 class="panel-title">Stream de Eventos</h2>
              <p class="panel-sub">Clique em qualquer evento para inspecionar o payload</p>
            </div>
            <div class="chip-row">
              ${sources.map((src) => `<button type="button" class="chip ${sourceFilter === src ? "active" : ""}" data-pulse-src="${esc(src)}">${esc(src)}</button>`).join("")}
            </div>
          </header>

          <div style="display:flex;flex-direction:column;gap:6px;max-height:360px;overflow-y:auto;">
            ${visible
              .map(
                (ev) => `
              <button type="button" data-ev-id="${esc(ev.id)}" class="panel-quiet panel-selectable ${activeEv?.id === ev.id ? "selected" : ""}" style="width:100%;text-align:left;display:flex;align-items:center;justify-content:space-between;gap:10px;">
                <div style="display:flex;align-items:center;gap:8px;min-width:0;">
                  <span class="badge">${esc(ev.source)}</span>
                  <strong class="mono" style="font-size:var(--text-xs);">${esc(ev.name)}</strong>
                  <span class="mono" style="font-size:10px;color:var(--text-muted);">${esc(ev.corr)}</span>
                </div>
                <span class="mono" style="font-size:11px;color:var(--text-soft);flex-shrink:0;">${ev.latencyMs} ms · ${esc(ev.time)}</span>
              </button>`
              )
              .join("")}
          </div>
        </section>

        ${
          activeEv
            ? `<aside class="panel sticky-inspector">
                <span class="kicker">EVENT PAYLOAD INSPECTOR</span>
                <h2 class="panel-title mono">${esc(activeEv.name)}</h2>
                <div class="chip-row">
                  <span class="badge badge-accent">${esc(activeEv.source)}</span>
                  <span class="badge">${esc(activeEv.corr)}</span>
                  <span class="badge">${activeEv.latencyMs} ms</span>
                </div>
                <pre class="code-box" style="margin:0;">${esc(JSON.stringify(activeEv.payload, null, 2))}</pre>
              </aside>`
            : ""
        }
      </div>
    `;

    container.querySelector("#pulse-sync-btn")?.addEventListener("click", pullBackendTelemetry);
    container.querySelector("#pulse-live-toggle")?.addEventListener("click", () => {
      live = !live;
      draw();
    });
    container.querySelector("#pulse-emit-test")?.addEventListener("click", () => {
      store.emitEvent("CORE", "core.diagnostic_pulse", { operator: "Senhor", ok: true }, 1.3);
      draw();
      const firstEv = container.querySelector("[data-ev-id]");
      if (firstEv) animateElementPop(firstEv, store);
    });
    container.querySelectorAll("[data-pulse-src]").forEach((btn) => {
      btn.addEventListener("click", () => {
        sourceFilter = btn.getAttribute("data-pulse-src");
        draw();
      });
    });
    container.querySelectorAll("[data-ev-id]").forEach((btn) => {
      btn.addEventListener("click", () => {
        selectedEventId = btn.getAttribute("data-ev-id");
        draw();
      });
    });

    line1El = container.querySelector("#pulse-line-1");
    line2El = container.querySelector("#pulse-line-2");
    line1GlowEl = container.querySelector("#pulse-line-1-glow");
    line2GlowEl = container.querySelector("#pulse-line-2-glow");
    if (live && !document.hidden && !isMotionDisabled(store)) rafId = requestAnimationFrame(animateWave);
  }

  const onVis = () => {
    if (document.hidden) {
      cancelAnimationFrame(rafId);
      rafId = null;
    } else if (live && !unmounted && !rafId && !isMotionDisabled(store)) {
      rafId = requestAnimationFrame(animateWave);
    }
  };
  document.addEventListener("visibilitychange", onVis);

  draw();
  pullBackendTelemetry();
  unsub = store.subscribe((_s, topic) => {
    if (topic === "pulse") draw();
  });

  return () => {
    unmounted = true;
    document.removeEventListener("visibilitychange", onVis);
    cancelAnimationFrame(rafId);
    unsub?.();
  };
}
