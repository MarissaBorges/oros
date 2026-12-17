/* O.R.O.S. v2 Client for Real Obsidian Vault API Bridge (with static sandbox fallback) */

async function requestJson(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const text = await res.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = { raw: text };
  }
  if (!res.ok) {
    const err = new Error(data?.error || `HTTP ${res.status}`);
    err.status = res.status;
    err.data = data;
    throw err;
  }
  return data;
}

export function createVaultClient() {
  let live = null;

  async function detect() {
    try {
      const info = await requestJson("/api/vault/info");
      live = Boolean(info?.connected);
      return info;
    } catch {
      live = false;
      return null;
    }
  }

  return {
    get isLive() {
      return live === true;
    },
    detect,
    getInfo: () => requestJson("/api/vault/info"),
    getTree: (refresh = false) => requestJson(`/api/vault/tree${refresh ? "?refresh=1" : ""}`),
    getNote: (path) => requestJson(`/api/vault/note?path=${encodeURIComponent(path)}`),
    saveNote: (path, content) =>
      requestJson("/api/vault/note", {
        method: "PUT",
        body: JSON.stringify({ path, content }),
      }),
    createNote: (path, content, overwrite = false) =>
      requestJson("/api/vault/note", {
        method: "POST",
        body: JSON.stringify({ path, content, overwrite }),
      }),
    deleteNote: async (path) => {
      // AUD-01: first DELETE mints a pending Guardian record (202); the
      // confirm() in the caller already happened, so approve it, then
      // retry once with the consumed approval_id. Note: fetch treats 202 as res.ok.
      let first;
      try {
        first = await requestJson(`/api/vault/note?path=${encodeURIComponent(path)}`, {
          method: "DELETE",
          body: JSON.stringify({}),
        });
      } catch (err) {
        if (err.status === 202 && err.data?.approval?.id) {
          first = err.data;
        } else {
          throw err;
        }
      }
      if (first?.requires_approval && first?.approval?.id) {
        const pendingId = first.approval.id;
        await requestJson(`/api/guardian/${encodeURIComponent(pendingId)}/approve`, {
          method: "POST",
          body: JSON.stringify({ approved_by: "operator", execute: false }),
        });
        const finalRes = await requestJson(`/api/vault/note?path=${encodeURIComponent(path)}`, {
          method: "DELETE",
          body: JSON.stringify({ approval_id: pendingId }),
        });
        if (!finalRes || finalRes.ok === false || finalRes.requires_approval) {
          throw new Error(finalRes?.error || "Falha ao excluir a nota após aprovação.");
        }
        return finalRes;
      }
      if (first && first.ok === false) {
        throw new Error(first.error || "Falha ao excluir a nota.");
      }
      return first;
    },
    assetUrl: (ref) => {
      const clean = String(ref || "").trim();
      if (!clean) return "";
      if (/^(https?:|data:|blob:)/i.test(clean)) return clean;
      return `/api/vault/asset?path=${encodeURIComponent(clean)}`;
    },
    getTemplates: () => requestJson("/api/vault/templates"),
    createFromTemplate: (payload) =>
      requestJson("/api/vault/from-template", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    getBooks: () => requestJson("/api/vault/books"),
    updateBookStatus: (payload) =>
      requestJson("/api/vault/books/status", {
        method: "PATCH",
        body: JSON.stringify(payload),
      }),
    searchBooks: (q) => requestJson(`/api/vault/books/search?q=${encodeURIComponent(q)}`),
    getBases: () => requestJson("/api/vault/bases"),
    getCanvas: (path = "") =>
      requestJson(`/api/vault/canvas${path ? `?path=${encodeURIComponent(path)}` : ""}`),
    saveCanvas: (path, nodes, edges) =>
      requestJson("/api/vault/canvas", {
        method: "PUT",
        body: JSON.stringify({ path, nodes, edges }),
      }),
    gitStatus: () => requestJson("/api/vault/git/status"),
    gitLog: (limit = 30) => requestJson(`/api/vault/git/log?limit=${encodeURIComponent(limit)}`),
    gitDiff: ({ path = "", commit = "" } = {}) => {
      const q = commit
        ? `commit=${encodeURIComponent(commit)}`
        : `path=${encodeURIComponent(path)}`;
      return requestJson(`/api/vault/git/diff?${q}`);
    },
    gitCommit: ({ message = "", push = false } = {}) =>
      requestJson("/api/vault/git/commit", {
        method: "POST",
        body: JSON.stringify({ message, push }),
      }),
    gitSync: (action = "sync") =>
      requestJson("/api/vault/git/sync", {
        method: "POST",
        body: JSON.stringify({ action }),
      }),
    gitConfig: (cfg) =>
      requestJson("/api/vault/git/config", {
        method: "POST",
        body: JSON.stringify(cfg),
      }),
  };
}
