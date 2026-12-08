/* O.R.O.S. v2 Centralized Django API & SSE Client */

export function getCsrfToken() {
  if (typeof document === "undefined") return "";
  const m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
  return m ? decodeURIComponent(m[1]) : "";
}

export async function apiRequest(url, options = {}) {
  const { timeoutMs = 25000, headers = {}, ...rest } = options;
  const finalHeaders = {
    "Content-Type": "application/json",
    ...headers,
  };
  const csrf = getCsrfToken();
  if (csrf && !finalHeaders["X-CSRFToken"]) {
    finalHeaders["X-CSRFToken"] = csrf;
  }

  const controller = typeof AbortController !== "undefined" ? new AbortController() : null;
  const timer = controller && timeoutMs > 0 ? setTimeout(() => controller.abort(), timeoutMs) : null;

  try {
    const res = await fetch(url, {
      ...rest,
      headers: finalHeaders,
      signal: rest.signal || controller?.signal,
    });
    const text = await res.text();
    let data = {};
    try {
      data = text ? JSON.parse(text) : {};
    } catch {
      data = { raw: text };
    }
    if (!res.ok) {
      const err = new Error(data?.error || data?.detail || `HTTP ${res.status}`);
      err.status = res.status;
      err.data = data;
      throw err;
    }
    return data;
  } finally {
    if (timer) clearTimeout(timer);
  }
}

export const apiGet = (url, opts = {}) => apiRequest(url, { method: "GET", cache: "no-store", ...opts });
export const apiPost = (url, body = {}, opts = {}) =>
  apiRequest(url, { method: "POST", body: JSON.stringify(body), ...opts });
export const apiPut = (url, body = {}, opts = {}) =>
  apiRequest(url, { method: "PUT", body: JSON.stringify(body), ...opts });
export const apiPatch = (url, body = {}, opts = {}) =>
  apiRequest(url, { method: "PATCH", body: JSON.stringify(body), ...opts });
export const apiDelete = (url, opts = {}) => apiRequest(url, { method: "DELETE", ...opts });

/**
 * Consome um endpoint SSE via POST (ex: /api/chat/stream), invocando onEvent(eventName, payload).
 */
export async function streamPostSse(url, body, { onEvent, signal } = {}) {
  const headers = { "Content-Type": "application/json" };
  const csrf = getCsrfToken();
  if (csrf) headers["X-CSRFToken"] = csrf;

  const res = await fetch(url, {
    method: "POST",
    headers,
    body: JSON.stringify(body || {}),
    signal,
  });
  if (!res.ok || !res.body) {
    const errText = await res.text().catch(() => "");
    let msg = `HTTP ${res.status}`;
    try {
      const j = JSON.parse(errText);
      if (j?.error) msg = j.error;
    } catch {
      // ignore
    }
    throw new Error(msg);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  const dispatchBlock = (block) => {
    const lines = block.split(/\r?\n/);
    let eventName = "message";
    const dataLines = [];
    for (const line of lines) {
      if (line.startsWith("event:")) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice(5).trimStart());
      }
    }
    if (!dataLines.length) return;
    const rawData = dataLines.join("\n");
    let parsed = rawData;
    try {
      parsed = JSON.parse(rawData);
    } catch {
      // keep raw string
    }
    onEvent?.(eventName, parsed);
  };

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split(/\r?\n\r?\n/);
    buffer = parts.pop() || "";
    for (const part of parts) {
      if (part.trim()) dispatchBlock(part);
    }
  }
  if (buffer.trim()) dispatchBlock(buffer);
}
