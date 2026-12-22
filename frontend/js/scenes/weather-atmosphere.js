/** Weather — Atmosphere V2.1 scene adapter (faithful to OROS_DESIGN_SPEC/OROS_Weather_Atmosphere_V21.html). */

const BORDER = [[-53.3737, -33.7684], [-53.6505, -33.202], [-53.2096, -32.7277], [-53.788, -32.0472], [-54.5725, -31.4945], [-55.6015, -30.8539], [-55.9732, -30.8831], [-56.976, -30.1097], [-57.6251, -30.2163], [-56.2909, -28.8528], [-55.1623, -27.8819], [-54.4907, -27.4748], [-53.6487, -26.9235], [-53.6283, -26.1249], [-54.13, -25.5476], [-54.6253, -25.7393], [-54.4289, -25.1622], [-54.2935, -24.5708], [-54.293, -24.021], [-54.6528, -23.8396], [-55.0279, -24.0013], [-55.4007, -23.9569], [-55.5176, -23.572], [-55.6107, -22.6556], [-55.798, -22.3569], [-56.4733, -22.0863], [-56.8815, -22.2822], [-57.9372, -22.0902], [-57.8707, -20.7327], [-58.1664, -20.1767], [-57.8538, -19.97], [-57.95, -19.4], [-57.676, -18.9618], [-57.4984, -18.1742], [-57.7346, -17.5525], [-58.2808, -17.2717], [-58.3881, -16.8771], [-58.2412, -16.2996], [-60.1584, -16.2583], [-60.543, -15.0939], [-60.2511, -15.0772], [-60.2643, -14.646], [-60.4592, -14.354], [-60.5033, -13.776], [-61.0841, -13.4794], [-61.7132, -13.4892], [-62.1271, -13.1988], [-62.8031, -13.0007], [-63.1965, -12.627], [-64.3164, -12.462], [-65.4023, -11.5663], [-65.3219, -10.8959], [-65.4448, -10.5115], [-65.3384, -9.762], [-66.6469, -9.9313], [-67.1738, -10.3068], [-68.0482, -10.7121], [-68.2713, -11.0145], [-68.7862, -11.0364], [-69.5297, -10.9517], [-70.0938, -11.124], [-70.5487, -11.0091], [-70.4819, -9.4901], [-71.3024, -10.0794], [-72.1849, -10.0536], [-72.563, -9.5202], [-73.2267, -9.4622], [-73.0154, -9.0328], [-73.5711, -8.4244], [-73.9872, -7.5238], [-73.7234, -7.341], [-73.7245, -6.9186], [-73.12, -6.6299], [-73.2197, -6.0892], [-72.9645, -5.7413], [-72.8919, -5.2746], [-71.7484, -4.594], [-70.9288, -4.4016], [-70.7948, -4.2513], [-69.8936, -4.2982], [-69.4441, -1.5563], [-69.4205, -1.1226], [-69.5771, -0.55], [-70.0207, -0.1852], [-70.0156, 0.5414], [-69.4524, 0.7062], [-69.2524, 0.6027], [-69.2186, 0.9857], [-69.8046, 1.0891], [-69.817, 1.7148], [-67.8686, 1.6925], [-67.5378, 2.0372], [-67.26, 1.72], [-67.065, 1.1301], [-66.8763, 1.2534], [-66.3258, 0.7245], [-65.5483, 0.7893], [-65.3547, 1.0953], [-64.611, 1.3287], [-64.1993, 1.4929], [-64.0831, 1.9164], [-63.3688, 2.2009], [-63.4229, 2.4111], [-64.27, 2.497], [-64.4088, 3.1268], [-64.3685, 3.7972], [-64.8161, 4.0564], [-64.6287, 4.1485], [-63.8883, 4.0205], [-63.0932, 3.7706], [-62.8045, 4.007], [-62.0854, 4.1621], [-60.9669, 4.5365], [-60.6012, 4.9181], [-60.7336, 5.2003], [-60.2137, 5.2445], [-59.981, 5.0141], [-60.111, 4.575], [-59.7674, 4.4235], [-59.538, 3.9588], [-59.8154, 3.6065], [-59.9745, 2.7552], [-59.7185, 2.2496], [-59.646, 1.7869], [-59.0309, 1.3177], [-58.54, 1.2681], [-58.4295, 1.4639], [-58.1134, 1.5072], [-57.661, 1.6826], [-57.3358, 1.9485], [-56.7827, 1.8637], [-56.5394, 1.8995], [-55.9957, 1.8177], [-55.9056, 2.022], [-56.0733, 2.2208], [-55.9733, 2.5104], [-55.5698, 2.4215], [-55.0976, 2.5237], [-54.5248, 2.3118], [-54.0881, 2.1056], [-53.7785, 2.3767], [-53.5548, 2.3349], [-53.4185, 2.0534], [-52.9397, 2.1249], [-52.5564, 2.5047], [-52.2493, 3.2411], [-51.6578, 4.1562], [-51.3171, 4.2035], [-51.0698, 3.6504], [-50.5089, 1.9016], [-49.9741, 1.7365], [-49.9471, 1.0462], [-50.6993, 0.223], [-50.3882, -0.0784], [-48.6206, -0.2355], [-48.5845, -1.2378], [-47.825, -0.5816], [-46.5666, -0.941], [-44.9057, -1.5517], [-44.4176, -2.1378], [-44.5816, -2.6913], [-43.4188, -2.3831], [-41.4727, -2.912], [-39.9787, -2.8731], [-38.5004, -3.7007], [-37.2233, -4.8209], [-36.4529, -5.1094], [-35.5978, -5.1495], [-35.2354, -5.4649], [-34.896, -6.7382], [-34.73, -7.3432], [-35.1282, -8.9964], [-35.637, -9.6493], [-37.0465, -11.0407], [-37.6836, -12.1712], [-38.4239, -13.0381], [-38.6739, -13.0577], [-38.9533, -13.7934], [-38.8823, -15.6671], [-39.1611, -17.2084], [-39.2673, -17.8677], [-39.5835, -18.2623], [-39.7608, -19.5991], [-40.7747, -20.9045], [-40.9448, -21.9373], [-41.7542, -22.3707], [-41.9883, -22.9701], [-43.0747, -22.9677], [-44.6478, -23.352], [-45.3521, -23.7968], [-46.4721, -24.089], [-47.649, -24.8852], [-48.4955, -25.877], [-48.641, -26.6237], [-48.4747, -27.1759], [-48.6615, -28.1861], [-48.8885, -28.6741], [-49.5873, -29.2245], [-50.6969, -30.9845], [-51.5762, -31.7777], [-52.2561, -32.2454], [-52.7121, -33.1966], [-53.3737, -33.7684]];

export function wmoToKind(code, isDay = true) {
  if (code === 0) return { kind: isDay ? "sun" : "clear-night", mode: "sun", label: isDay ? "Céu limpo" : "Noite limpa" };
  if (code === 1) return { kind: isDay ? "sun" : "clear-night", mode: "sun", label: isDay ? "Predominantemente limpo" : "Noite quase limpa" };
  if (code === 2) return { kind: "partly", mode: "cloud", label: "Parcialmente nublado" };
  if (code === 3 || code === 45 || code === 48) return { kind: "cloud", mode: "cloud", label: code === 3 ? "Nublado" : "Neblina" };
  if ([51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82, 95, 96, 99].includes(code)) {
    return { kind: "rain", mode: "rain", label: code >= 95 ? "Tempestade" : "Chuva" };
  }
  return { kind: "unknown", mode: "cloud", label: "Condição não informada" };
}

export function mapWeatherPayload(scene) {
  const data = scene?.data || {};
  const availability = scene?.availability || (data.available === false ? "unavailable" : "available");
  if (data.available === false || ["not_configured", "unavailable", "failed"].includes(availability)) {
    return {
      available: false,
      availability,
      reason: data.reason || (availability === "not_configured" ? "Localização não configurada." : "Previsão meteorológica indisponível."),
      city: null,
      region: "",
      latitude: null,
      longitude: null,
      temp: null,
      feels: null,
      humidity: null,
      rainProb: null,
      minTemp: null,
      maxTemp: null,
      sunrise: null,
      sunset: null,
      condition: data.reason || "Clima indisponível",
      mode: "cloud",
      kind: "unknown",
      hours: [],
      temps: [],
      chances: [],
      hourConditions: [],
      attribution: null,
    };
  }
  const cur = data.current || {};
  const hourly = data.hourly || {};
  const daily = data.daily || {};
  const loc = data.location;
  const city = typeof loc === "string" ? loc : (loc?.city || loc?.name || data.city || "Local configurado");
  const country = typeof loc === "object" && loc ? (loc.country || loc.admin1 || "") : "";
  const sunrise = Array.isArray(daily.sunrise) && daily.sunrise[0] ? String(daily.sunrise[0]).slice(11, 16) : null;
  const sunset = Array.isArray(daily.sunset) && daily.sunset[0] ? String(daily.sunset[0]).slice(11, 16) : null;
  let isDay = cur.is_day !== 0;
  if (typeof cur.is_day !== "number" && cur.time && sunrise && sunset) {
    const curHHMM = String(cur.time).slice(11, 16);
    isDay = curHHMM >= sunrise && curHHMM < sunset;
  }
  const wmo = wmoToKind(cur.weather_code, isDay);
  const allTimes = Array.isArray(hourly.time) ? hourly.time : [];
  let startIdx = 0;
  if (cur.time && allTimes.length) {
    const prefix = String(cur.time).slice(0, 13);
    const found = allTimes.findIndex((ts) => String(ts).slice(0, 13) === prefix);
    if (found >= 0) startIdx = found;
  }
  const rawHours = allTimes.slice(startIdx, startIdx + 9);
  const rawTemps = Array.isArray(hourly.temperature_2m) ? hourly.temperature_2m.slice(startIdx, startIdx + 9) : [];
  const rawChances = Array.isArray(hourly.precipitation_probability) ? hourly.precipitation_probability.slice(startIdx, startIdx + 9) : [];
  const rawCodes = Array.isArray(hourly.weather_code) ? hourly.weather_code.slice(startIdx, startIdx + 9) : [];

  return {
    available: true,
    availability,
    stale: availability === "stale" || data.state === "stale",
    city,
    region: country ? String(country).toUpperCase() : (data.timezone || ""),
    latitude: typeof data.latitude === "number" ? data.latitude : null,
    longitude: typeof data.longitude === "number" ? data.longitude : null,
    temp: typeof cur.temperature_2m === "number" ? Math.round(cur.temperature_2m) : null,
    feels: typeof cur.apparent_temperature === "number" ? Math.round(cur.apparent_temperature) : null,
    humidity: typeof cur.relative_humidity_2m === "number" ? Math.round(cur.relative_humidity_2m) : null,
    rainProb: Array.isArray(daily.precipitation_probability_max) && typeof daily.precipitation_probability_max[0] === "number"
      ? Math.round(daily.precipitation_probability_max[0])
      : (typeof rawChances[0] === "number" ? Math.round(rawChances[0]) : null),
    minTemp: Array.isArray(daily.temperature_2m_min) && typeof daily.temperature_2m_min[0] === "number" ? Math.round(daily.temperature_2m_min[0]) : null,
    maxTemp: Array.isArray(daily.temperature_2m_max) && typeof daily.temperature_2m_max[0] === "number" ? Math.round(daily.temperature_2m_max[0]) : null,
    sunrise: Array.isArray(daily.sunrise) && daily.sunrise[0] ? String(daily.sunrise[0]).slice(11, 16) : null,
    sunset: Array.isArray(daily.sunset) && daily.sunset[0] ? String(daily.sunset[0]).slice(11, 16) : null,
    condition: wmo.label,
    mode: wmo.mode,
    kind: wmo.kind,
    hours: rawHours.map((iso) => String(iso).slice(11, 13) + "h"),
    temps: rawTemps.map((v) => (typeof v === "number" ? Math.round(v) : null)),
    chances: rawChances.map((v) => (typeof v === "number" ? Math.round(v) : 0)),
    hourConditions: rawCodes.map((c, i) => {
      const hhmm = rawHours[i] ? String(rawHours[i]).slice(11, 16) : null;
      const slotIsDay = (hhmm && sunrise && sunset) ? (hhmm >= sunrise && hhmm < sunset) : isDay;
      return wmoToKind(c, slotIsDay).kind;
    }),
    attribution: data.attribution || "Open-Meteo",
    collectedAt: data.collected_at || null,
  };
}

const rand = (i) => (((Math.sin(i * 127.1 + 311.7) * 43758.5453) % 1) + 1) % 1;
const clamp = (x) => Math.max(0, Math.min(1, x));
const ease = (x) => x * x * (3 - 2 * x);

const ICON_GLYPHS = { sun: "☀", "clear-night": "🌙", partly: "⛅", cloud: "☁", rain: "🌧", unknown: "" };

export function createWeatherAtmosphereScene() {
  let root = null;
  let mapCanvas = null;
  let skyCanvas = null;
  let mctx = null;
  let sctx = null;
  let scopeRef = null;
  let w = 0;
  let h = 0;
  let start = 0;
  let raf = 0;
  let paused = false;
  let mapped = null;
  let cloudSprites = [];
  const reduced = typeof matchMedia === "function" ? matchMedia("(prefers-reduced-motion: reduce)") : { matches: false };

  function ensureCloudSprites() {
    if (cloudSprites.length || typeof document === "undefined") return;
    for (let j = 0; j < 8; j++) {
      const c = document.createElement("canvas");
      c.width = 400;
      c.height = 180;
      const g = typeof c.getContext === "function" ? c.getContext("2d") : null;
      if (g) {
        for (let i = 0; i < 36; i++) {
          const x = 50 + rand(i + j * 39) * 300;
          const y = 45 + rand(i + j * 43 + 100) * 85;
          const r = 22 + rand(i + j * 51 + 200) * 55;
          const q = g.createRadialGradient(x, y, 0, x, y, r);
          q.addColorStop(0, "rgba(177,195,215,.18)");
          q.addColorStop(1, "rgba(100,125,155,0)");
          g.fillStyle = q;
          g.fillRect(x - r, y - r, r * 2, r * 2);
        }
      }
      cloudSprites.push(c);
    }
  }

  function resize() {
    if (!mapCanvas || !mctx) return;
    const cw = mapCanvas.clientWidth;
    const ch = mapCanvas.clientHeight;
    if (!cw || !ch) return;
    w = cw;
    h = ch;
    const d = Math.min((typeof devicePixelRatio === "number" ? devicePixelRatio : 1) || 1, 2);
    mapCanvas.width = Math.round(w * d);
    mapCanvas.height = Math.round(h * d);
    mctx.setTransform(d, 0, 0, d, 0, 0);
    if (skyCanvas) {
      skyCanvas.width = mapCanvas.width;
      skyCanvas.height = mapCanvas.height;
    }
  }

  function drawFrame(now) {
    raf = 0;
    if (!root) return;
    if (!w || !h) resize();
    if (mctx && sctx && w && h) {
      const elapsed = reduced.matches ? 8 : Math.max(0, (now - start) / 1000);
      const t = reduced.matches ? 0 : elapsed;
      const targetLon = mapped?.longitude ?? -48.625;
      const targetLat = mapped?.latitude ?? -17.744;
      const p = ease(clamp((elapsed - 0.65) / 2.1));
      const scale = Math.min(w / 50, h / 44) * (1 + p * 1.8);
      const lon = -54 + (targetLon + 54) * p;
      const lat = -14 + (targetLat + 14) * p;
      const cx = w * (0.52 + 0.22 * p);
      const cy = h * (0.49 - 0.14 * p);
      const X = (x) => cx + (x - lon) * scale;
      const Y = (y) => cy - (y - lat) * scale;

      mctx.fillStyle = "#06121c";
      mctx.fillRect(0, 0, w, h);
      mctx.save();
      mctx.beginPath();
      BORDER.forEach(([x, y], i) => (i ? mctx.lineTo(X(x), Y(y)) : mctx.moveTo(X(x), Y(y))));
      mctx.closePath();
      const fill = mctx.createLinearGradient(0, 0, w, h);
      fill.addColorStop(0, "#163a3d");
      fill.addColorStop(1, "#0d2935");
      mctx.fillStyle = fill;
      mctx.fill();
      const accent = typeof getComputedStyle === "function"
        ? getComputedStyle(document.documentElement).getPropertyValue("--accent-hex").trim() || "#38bdf8"
        : "#38bdf8";
      mctx.strokeStyle = accent;
      mctx.lineWidth = 1.5;
      mctx.shadowColor = accent;
      mctx.shadowBlur = 14;
      mctx.stroke();
      mctx.shadowBlur = 0;
      mctx.clip();
      mctx.strokeStyle = "#82b8b426";
      mctx.lineWidth = 0.7;
      for (let i = -75; i < -30; i += 2) { mctx.beginPath(); mctx.moveTo(X(i), 0); mctx.lineTo(X(i), h); mctx.stroke(); }
      for (let i = -35; i < 7; i += 2) { mctx.beginPath(); mctx.moveTo(0, Y(i)); mctx.lineTo(w, Y(i)); mctx.stroke(); }
      for (let i = 0; i < 220; i++) {
        const dx = X(-74 + rand(i * 2) * 39);
        const dy = Y(-34 + rand(i * 2 + 1) * 40);
        mctx.fillStyle = "#8ec9b32a";
        mctx.fillRect(dx, dy, 1.5, 1.5);
      }
      mctx.restore();

      const pin = root.querySelector(".evt-atmo-pin");
      if (pin && mapped?.latitude != null && mapped?.longitude != null) {
        const px = X(targetLon);
        const py = Y(targetLat);
        pin.style.left = `${px}px`;
        pin.style.top = `${py}px`;
        if (elapsed > 2.7) {
          mctx.strokeStyle = "#ffffff25";
          mctx.beginPath();
          mctx.moveTo(px - 65, py); mctx.lineTo(px + 65, py);
          mctx.moveTo(px, py - 65); mctx.lineTo(px, py + 65);
          mctx.stroke();
          for (let j = 0; j < 3; j++) {
            const f = (t * 0.4 + j / 3) % 1;
            mctx.beginPath();
            mctx.arc(px, py, 12 + f * 80, 0, Math.PI * 2);
            mctx.strokeStyle = `rgba(100,220,220,${0.35 * (1 - f)})`;
            mctx.stroke();
          }
        }
      }

      if (skyCanvas.width !== mapCanvas.width || skyCanvas.height !== mapCanvas.height) {
        skyCanvas.width = mapCanvas.width;
        skyCanvas.height = mapCanvas.height;
      }
      const d = mapCanvas.width / w;
      sctx.setTransform(d, 0, 0, d, 0, 0);
      sctx.clearRect(0, 0, w, h);
      const mode = mapped?.mode || "cloud";
      const bg = sctx.createLinearGradient(0, 0, 0, h);
      bg.addColorStop(0, mode === "sun" ? "#235d9266" : mode === "cloud" ? "#64748b66" : "#172c4b99");
      bg.addColorStop(1, "#06101c00");
      sctx.fillStyle = bg;
      sctx.fillRect(0, 0, w, h);

      if (mode === "sun") {
        const sx = w * 0.82; const sy = h * 0.18; const r = h * 0.065;
        const q = sctx.createRadialGradient(sx, sy, 0, sx, sy, h * 0.65);
        q.addColorStop(0, "#fff8cf"); q.addColorStop(0.08, "#ffdd82d9"); q.addColorStop(0.23, "#ffc46c55"); q.addColorStop(1, "#ffc46c00");
        sctx.fillStyle = q; sctx.fillRect(0, 0, w, h);
        sctx.fillStyle = "#fff8d9"; sctx.beginPath(); sctx.arc(sx, sy, r, 0, Math.PI * 2); sctx.fill();
        for (let i = 0; i < 14; i++) {
          const a = i * 0.449 + t * 0.015;
          sctx.beginPath();
          sctx.moveTo(sx, sy);
          sctx.arc(sx, sy, h * 0.8, a, a + 0.055);
          sctx.closePath();
          sctx.fillStyle = "#ffe2a009";
          sctx.fill();
        }
      } else {
        for (let i = 0; i < 12 && cloudSprites.length; i++) {
          const z = i % 3;
          const x = ((rand(i + 300) * (w + 700) + t * (5 + z * 5)) % (w + 700)) - 350;
          const y = h * (rand(i + 400) * 0.52) - 90;
          sctx.globalAlpha = mode === "rain" ? 0.8 : 0.95;
          sctx.drawImage(cloudSprites[i % 8], x, y, w * (0.38 + z * 0.12), h * (0.26 + z * 0.07));
        }
        sctx.globalAlpha = 1;
        if (mode === "rain") {
          for (let i = 0; i < 240; i++) {
            const z = rand(i + 900);
            const x = (rand(i + 500) * w + t * (30 + z * 70)) % w;
            const y = (rand(i + 700) * h + t * (220 + z * 420)) % h;
            sctx.beginPath(); sctx.moveTo(x, y); sctx.lineTo(x - 5 - z * 9, y - 12 - z * 25);
            sctx.strokeStyle = `rgba(173,213,247,${0.06 + z * 0.23})`;
            sctx.lineWidth = 0.5 + z;
            sctx.stroke();
          }
          for (let i = 0; i < 22; i++) {
            const x = rand(i + 1200) * w;
            const y = (rand(i + 1300) * h + t * (3 + rand(i + 1400) * 8)) % h;
            const r = 2 + rand(i + 1500) * 5;
            sctx.beginPath();
            sctx.ellipse(x, y, r * 0.7, r * 1.4, 0, 0, Math.PI * 2);
            sctx.fillStyle = "#b5dfff12";
            sctx.fill();
            sctx.strokeStyle = "#d9efff35";
            sctx.stroke();
          }
        }
      }
    }
    if (!paused && !(typeof document !== "undefined" && document.hidden) && !reduced.matches && typeof requestAnimationFrame === "function" && scopeRef) {
      raf = scopeRef.trackRaf(requestAnimationFrame(drawFrame));
    }
  }

  function renderChart() {
    const svg = root?.querySelector(".evt-atmo-chart");
    if (!svg) return;
    svg.replaceChildren();
    if (!mapped?.available || !mapped.hours.length) return;
    const ns = "http://www.w3.org/2000/svg";
    const el = (tag, attrs, text) => {
      const node = document.createElementNS(ns, tag);
      for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
      if (text != null) node.textContent = text;
      svg.append(node);
      return node;
    };
    const n = mapped.hours.length;
    const validTemps = mapped.temps.filter((v) => typeof v === "number");
    const min = validTemps.length ? Math.min(...validTemps) - 3 : 0;
    const max = validTemps.length ? Math.max(...validTemps) + 3 : 30;
    const x = (i) => 45 + (i * 910) / Math.max(1, n - 1);
    const y = (v) => 90 - ((v - min) / Math.max(1, max - min)) * 40;
    for (let k = 0; k < 4; k++) el("line", { x1: 20, x2: 980, y1: 35 + k * 30, y2: 35 + k * 30, stroke: "#ffffff12" });
    mapped.hours.forEach((hour, i) => {
      const kind = mapped.hourConditions?.[i] || "unknown";
      const group = el("g", { transform: `translate(${x(i) - 15} 0)`, class: "hour-icon" });
      const part = (tag, attrs) => {
        const node = document.createElementNS(ns, tag);
        for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
        group.append(node);
        return node;
      };
      const drawSun = (cx, cy, r) => {
        part("circle", { cx, cy, r, fill: "#fbbf24" });
        for (let a = 0; a < 8; a++) {
          const q = (a * Math.PI) / 4;
          part("line", { x1: cx + Math.cos(q) * (r + 3), y1: cy + Math.sin(q) * (r + 3), x2: cx + Math.cos(q) * (r + 6), y2: cy + Math.sin(q) * (r + 6), stroke: "#fbbf24", "stroke-width": 1.5, "stroke-linecap": "round" });
        }
      };
      if (kind === "sun") drawSun(15, 15, 6);
      else if (kind === "clear-night") part("path", { d: "M20 3 A12 12 0 1 0 26 23 A11 11 0 0 1 20 3", fill: "#c7d8ef" });
      else if (["cloud", "rain", "partly"].includes(kind)) {
        if (kind === "partly") drawSun(9, 9, 5);
        part("path", { d: "M7 23 C0 23 0 13 7 12 C8 4 21 4 23 13 C32 12 33 23 25 23 Z", fill: "#c4d5e4", stroke: "#e8f3fa", "stroke-width": 0.7 });
        if (kind === "rain") for (let j = 0; j < 3; j++) part("path", { d: `M${9 + j * 7} 26 l-2 5`, stroke: "#38bdf8", "stroke-width": 2, "stroke-linecap": "round" });
      } else {
        part("text", { x: 15, y: 20, "text-anchor": "middle", fill: "#a0b2bf" }).textContent = "—";
      }
      if (!reduced.matches && typeof group.animate === "function") group.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 450, delay: i * 80, fill: "both" });

      const chance = mapped.chances[i] ?? 0;
      const b = el("rect", { x: x(i) - 12, y: 145 - chance * 0.25, width: 24, height: chance * 0.25, rx: 4, fill: "var(--accent-hex)", opacity: 0.45 });
      b.style.transformOrigin = `${x(i)}px 145px`;
      if (!reduced.matches && typeof b.animate === "function") b.animate([{ transform: "scaleY(0)" }, { transform: "scaleY(1)" }], { duration: 650, delay: i * 80, fill: "both" });
      el("text", { x: x(i), y: 160, fill: "#a0b2bf", "font-size": 13, "text-anchor": "middle" }, hour);
      el("text", { x: x(i), y: 138 - chance * 0.25, fill: "var(--accent-hex)", "font-size": 12, "text-anchor": "middle" }, `${chance}%`);
      if (typeof mapped.temps[i] === "number") {
        el("text", { x: x(i), y: y(mapped.temps[i]) - 10, fill: "#fbbf24", "font-size": 15, "text-anchor": "middle" }, `${mapped.temps[i]}°`);
      }
    });
    const pts = mapped.temps.map((v, i) => (typeof v === "number" ? `${x(i)},${y(v)}` : null)).filter(Boolean);
    if (pts.length >= 2) {
      const path = el("polyline", { points: pts.join(" "), fill: "none", stroke: "#fbbf24", "stroke-width": 2.5, "stroke-linejoin": "round", "stroke-linecap": "round" });
      if (!reduced.matches && typeof path.getTotalLength === "function" && typeof path.animate === "function") {
        const len = path.getTotalLength();
        path.style.strokeDasharray = len;
        path.animate([{ strokeDashoffset: len }, { strokeDashoffset: 0 }], { duration: 1400, fill: "both" });
      }
    }
  }

  function applyContent(scene) {
    if (!root) return;
    mapped = mapWeatherPayload(scene);
    root.querySelector("[data-city]").textContent = mapped.available ? mapped.city : "Clima";
    root.querySelector("[data-region]").textContent = mapped.available
      ? [mapped.region, mapped.stale ? "CACHE" : ""].filter(Boolean).join(" · ")
      : mapped.reason;
    root.querySelector("[data-pin-city]").textContent = mapped.city || "";
    root.querySelector(".evt-atmo-pin").hidden = !mapped.available || mapped.latitude == null;
    root.querySelector("[data-temp]").textContent = mapped.temp !== null ? `${mapped.temp}°` : "—";
    root.querySelector("[data-icon]").textContent = mapped.available ? (ICON_GLYPHS[mapped.kind] || "") : "";
    root.querySelector("[data-condition]").textContent = mapped.condition;
    root.querySelector("[data-humidity]").textContent = mapped.humidity !== null ? `${mapped.humidity}%` : "—";
    root.querySelector("[data-rain]").textContent = mapped.rainProb !== null ? `${mapped.rainProb}%` : "—";
    root.querySelector("[data-feels]").textContent = mapped.feels !== null ? `${mapped.feels}°` : "—";
    root.querySelector("[data-solar]").textContent = mapped.sunrise && mapped.sunset ? `${mapped.sunrise}–${mapped.sunset}` : "Térmica";
    const humidBar = root.querySelector("[data-humid-bar]");
    const rainBar = root.querySelector("[data-rain-bar]");
    if (humidBar) humidBar.style.width = `${mapped.humidity ?? 0}%`;
    if (rainBar) rainBar.style.width = `${mapped.rainProb ?? 0}%`;
    root.querySelector(".evt-atmo-cards").hidden = !mapped.available;
    root.querySelector(".evt-atmo-forecast").hidden = !mapped.available || !mapped.hours.length;
    root.querySelector("[data-attribution]").textContent = mapped.attribution || "";
    renderChart();
  }

  function scheduleEntrance() {
    if (!root) return;
    start = performance.now();
    root.classList?.remove("arrived");
    const revealTargets = [
      root.querySelector(".evt-atmo-pin"),
      root.querySelector(".evt-atmo-weather"),
      ...root.querySelectorAll(".evt-atmo-cards article"),
      root.querySelector(".evt-atmo-forecast"),
    ].filter(Boolean);
    revealTargets.forEach((e) => e.classList?.remove("show"));
    const arriveTimer = setTimeout(() => root?.classList?.add("arrived"), reduced.matches ? 0 : 2700);
    arriveTimer?.unref?.();
    scopeRef?.trackTimer(arriveTimer);
    const times = [2700, 3100, 3400, 3650, 3900, 4300];
    revealTargets.forEach((e, i) => {
      const tm = setTimeout(() => {
        e.classList?.add("show");
        if (e.classList?.contains("evt-atmo-forecast")) renderChart();
      }, reduced.matches ? 0 : (times[i] ?? 4300));
      tm?.unref?.();
      scopeRef?.trackTimer(tm);
    });
  }

  function syncLoop() {
    if (typeof cancelAnimationFrame === "function" && raf) cancelAnimationFrame(raf);
    raf = 0;
    if (root && !paused && !(typeof document !== "undefined" && document.hidden) && !reduced.matches && typeof requestAnimationFrame === "function" && scopeRef) {
      raf = scopeRef.trackRaf(requestAnimationFrame(drawFrame));
    } else {
      drawFrame(performance.now());
    }
  }

  return {
    mount(container, context = {}) {
      paused = false;
      w = 0;
      h = 0;
      scopeRef = context.scope;
      ensureCloudSprites();
      root = document.createElement("section");
      root.className = "evt-atmosphere";
      root.setAttribute("aria-label", "Previsão do tempo");
      root.innerHTML = `<canvas class="evt-atmo-map"></canvas><canvas class="evt-atmo-sky"></canvas><div class="evt-atmo-veil"></div><header class="evt-atmo-head">● &nbsp; O.R.O.S. <span> / ATMOSPHERE</span><small data-attribution></small></header><div class="evt-atmo-map-label">BRASIL <span> / AQUISIÇÃO GEOGRÁFICA</span></div><div class="evt-atmo-pin" hidden><svg viewBox="0 0 40 52"><path d="M20 50C15 39 1 28 1 19a19 19 0 1 1 38 0c0 9-14 20-19 31Z" fill="currentColor"/><circle cx="20" cy="19" r="6" fill="#07121a"/></svg><b data-pin-city></b></div><section class="evt-atmo-weather"><div class="evt-atmo-location" data-city></div><div class="evt-atmo-muted" data-region></div><div class="evt-atmo-temp"><span data-temp>—</span><span class="evt-atmo-icon" data-icon></span></div><div class="evt-atmo-cond" data-condition></div><div class="evt-atmo-cards"><article><label>UMIDADE</label><strong data-humidity>—</strong><div class="evt-atmo-meter"><i data-humid-bar></i></div></article><article><label>CHUVA HOJE</label><strong data-rain>—</strong><div class="evt-atmo-meter"><i data-rain-bar></i></div></article><article><label>SENSAÇÃO</label><strong data-feels>—</strong><small data-solar>Térmica</small></article></div></section><section class="evt-atmo-forecast"><div class="evt-atmo-fhead"><div>EVOLUÇÃO AO LONGO DO DIA</div><div class="evt-atmo-legend"><span>● Temperatura</span><span>● Chance de chuva</span></div></div><svg class="evt-atmo-chart" viewBox="0 0 1000 180" role="img" aria-label="Previsão horária"></svg></section>`;
      container.replaceChildren(root);
      mapCanvas = root.querySelector(".evt-atmo-map");
      skyCanvas = root.querySelector(".evt-atmo-sky");
      mctx = typeof mapCanvas?.getContext === "function" ? mapCanvas.getContext("2d") : null;
      sctx = typeof skyCanvas?.getContext === "function" ? skyCanvas.getContext("2d") : null;
      if (mapCanvas) scopeRef?.trackCanvas(mapCanvas);
      if (skyCanvas) scopeRef?.trackCanvas(skyCanvas);
      applyContent(context.scene);
      resize();
      if (typeof ResizeObserver === "function" && mapCanvas) {
        const ro = new ResizeObserver(resize);
        ro.observe(mapCanvas);
        scopeRef?.trackObserver(ro);
      }
      if (typeof document !== "undefined") {
        scopeRef?.trackListener(document, "visibilitychange", syncLoop);
      }
      scheduleEntrance();
      syncLoop();
    },
    update(scene) { applyContent(scene); },
    enter() { syncLoop(); },
    pause() { paused = true; syncLoop(); },
    resume() { paused = false; syncLoop(); },
    refreshTheme() { drawFrame(performance.now()); },
    updateTheme() { drawFrame(performance.now()); },
    exit() { paused = true; syncLoop(); },
    destroy() { paused = false; root = null; mapCanvas = null; skyCanvas = null; mctx = null; sctx = null; scopeRef = null; },
  };
}
