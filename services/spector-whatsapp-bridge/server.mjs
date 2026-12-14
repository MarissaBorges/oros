import crypto from "node:crypto";
import fs from "node:fs";
import fsp from "node:fs/promises";
import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";

import {
  Browsers,
  DisconnectReason,
  fetchLatestBaileysVersion,
  makeWASocket,
  useMultiFileAuthState,
} from "@whiskeysockets/baileys";
import pino from "pino";
import QRCode from "qrcode";

import { createInboundBatcher, mergeBatchItems } from "./batcher.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, "..", "..");

const HOST = process.env.SPECTOR_WHATSAPP_HOST || "127.0.0.1";
const PORT = Number(process.env.SPECTOR_WHATSAPP_PORT || "3001");
const AUTH_DIR = path.resolve(
  process.env.SPECTOR_WHATSAPP_AUTH_DIR || path.join(REPO_ROOT, "data", "spector-whatsapp-auth")
);
const BOT_TOKEN = (process.env.SPECTOR_WHATSAPP_BOT_TOKEN || "").trim();
const WEBHOOK_URL = (
  process.env.SPECTOR_WEBHOOK_URL || "http://127.0.0.1:8000/api/spector/channels/whatsapp/webhook"
).trim();
const WEBHOOK_SECRET = (process.env.SPECTOR_WHATSAPP_WEBHOOK_SECRET || "").trim();
const LOG_LEVEL = process.env.SPECTOR_WHATSAPP_LOG_LEVEL || "warn";
const DEBOUNCE_MS = Number(process.env.SPECTOR_WHATSAPP_DEBOUNCE_MS || "5000");
const TYPING_EXTEND_MS = Number(process.env.SPECTOR_WHATSAPP_TYPING_EXTEND_MS || "7000");
const PAUSED_FLUSH_MS = Number(process.env.SPECTOR_WHATSAPP_PAUSED_FLUSH_MS || "1500");
const MAX_WAIT_MS = Number(process.env.SPECTOR_WHATSAPP_MAX_WAIT_MS || "20000");

const logger = pino({ level: LOG_LEVEL });

const state = {
  connected: false,
  status: "disconnected", // disconnected | connecting | qr_ready | connected | error
  phone_number: null,
  qr_code: null,
  qr_svg: null,
  qr_expires_at: null,
  detail: "Sessão aguardando inicialização ou leitura do QR Code.",
  sock: null,
  connectingPromise: null,
  manualDisconnect: false,
  reconnectTimer: null,
  reconnectAttempts: 0,
  qrWaiters: new Set(),
  messages: new Map(), // message_id -> { status, detail, updatedAt }
};

function notifyQrWaiters() {
  for (const resolve of state.qrWaiters) {
    resolve();
  }
  state.qrWaiters.clear();
}

function waitForQrOrOpen(timeoutMs = 15000) {
  if (state.connected || state.qr_code) {
    return Promise.resolve();
  }
  return new Promise((resolve) => {
    const timer = setTimeout(() => {
      state.qrWaiters.delete(done);
      resolve();
    }, timeoutMs);
    const done = () => {
      clearTimeout(timer);
      resolve();
    };
    state.qrWaiters.add(done);
  });
}

function normalizePhoneFromJid(jid) {
  if (!jid) return null;
  const text = String(jid).trim();
  if (!text) return null;
  if (text.includes("@")) {
    if (!text.endsWith("@s.whatsapp.net") && !text.endsWith("@c.us")) {
      return null;
    }
  }
  const userPart = text.split("@")[0].split(":")[0].replace(/\D/g, "");
  return userPart.length >= 8 ? `+${userPart}` : null;
}

async function resolveInboundSender(sock, msg) {
  const remoteJid = String(msg?.key?.remoteJid || "").trim();
  const remoteJidAlt = String(msg?.key?.remoteJidAlt || "").trim();
  let pnJid = null;

  if (remoteJid.endsWith("@s.whatsapp.net") || remoteJid.endsWith("@c.us")) {
    pnJid = remoteJid;
  } else if (remoteJidAlt.endsWith("@s.whatsapp.net") || remoteJidAlt.endsWith("@c.us")) {
    pnJid = remoteJidAlt;
  } else if (remoteJid.endsWith("@lid")) {
    try {
      const mapped = await sock?.signalRepository?.lidMapping?.getPNForLID?.(remoteJid);
      if (typeof mapped === "string" && mapped.trim()) {
        const clean = mapped.trim();
        pnJid = clean.includes("@") ? clean : `${clean}@s.whatsapp.net`;
      }
    } catch {
      // ignore lidMapping lookup failure and try file fallback
    }
    if (!pnJid) {
      const lidUser = remoteJid.split("@")[0].split(":")[0].replace(/[^\w.-]/g, "");
      if (lidUser) {
        try {
          const reversePath = path.join(AUTH_DIR, `lid-mapping-${lidUser}_reverse.json`);
          const raw = await fsp.readFile(reversePath, "utf8");
          const parsed = JSON.parse(raw);
          const digits = typeof parsed === "string" ? parsed.replace(/\D/g, "") : "";
          if (digits.length >= 8) {
            pnJid = `${digits}@s.whatsapp.net`;
          }
        } catch {
          // reverse mapping not present yet
        }
      }
    }
  }

  const chatId = pnJid || remoteJid;
  return {
    from: normalizePhoneFromJid(pnJid) || remoteJid,
    chatId,
    rawRemoteJid: remoteJid,
  };
}

function recipientCandidates(recipient) {
  const raw = String(recipient || "").trim();
  if (!raw) {
    throw new Error("recipient é obrigatório");
  }
  if (raw.includes("@")) {
    return [raw];
  }
  let digits = raw.replace(/\D/g, "");
  if (digits.length < 8) {
    throw new Error("Número WhatsApp inválido (informe DDI + DDD + número)");
  }
  if ((digits.length === 10 || digits.length === 11) && !digits.startsWith("55")) {
    digits = `55${digits}`;
  }
  const candidates = [digits];
  if (digits.startsWith("55") && digits.length === 13 && digits[4] === "9") {
    candidates.push(`${digits.slice(0, 4)}${digits.slice(5)}`);
  } else if (digits.startsWith("55") && digits.length === 12) {
    candidates.push(`${digits.slice(0, 4)}9${digits.slice(4)}`);
  }
  return [...new Set(candidates)];
}

async function resolveWhatsAppJid(sock, recipient) {
  const candidates = recipientCandidates(recipient);
  if (candidates.length === 1 && candidates[0].includes("@")) {
    return candidates[0];
  }
  if (typeof sock.onWhatsApp === "function") {
    const results = await sock.onWhatsApp(...candidates);
    if (Array.isArray(results)) {
      const found = results.find((item) => item?.exists && item?.jid);
      if (found) {
        return found.jid;
      }
      throw new Error(`Número não registrado no WhatsApp: ${candidates.join(" / ")}`);
    }
  }
  return `${candidates[0]}@s.whatsapp.net`;
}

function extractMessageText(msg) {
  if (!msg?.message) return "";
  return (
    msg.message.conversation ||
    msg.message.extendedTextMessage?.text ||
    msg.message.imageMessage?.caption ||
    msg.message.videoMessage?.caption ||
    msg.message.documentMessage?.caption ||
    ""
  ).trim();
}

async function forwardInboundWebhook(envelope) {
  if (!WEBHOOK_URL) return false;
  const rawBody = JSON.stringify(envelope);
  const headers = { "Content-Type": "application/json" };
  if (WEBHOOK_SECRET) {
    const sig = crypto.createHmac("sha256", WEBHOOK_SECRET).update(rawBody).digest("hex");
    headers["X-Spector-Signature"] = `sha256=${sig}`;
  }
  try {
    const resp = await fetch(WEBHOOK_URL, {
      method: "POST",
      headers,
      body: rawBody,
      signal: AbortSignal.timeout(45000),
    });
    if (!resp.ok) {
      const errText = await resp.text().catch(() => "");
      logger.warn(
        { status: resp.status, body: errText.slice(0, 300) },
        "Webhook Spector retornou erro HTTP"
      );
      return false;
    }
    return true;
  } catch (err) {
    logger.warn({ err: String(err) }, "Falha ao encaminhar webhook para o Spector");
    return false;
  }
}

const subscribedPresence = new Set();

async function safePresence(type, jid) {
  try {
    if (state.sock && state.connected) await state.sock.sendPresenceUpdate(type, jid);
  } catch (err) {
    logger.debug({ err: String(err) }, "sendPresenceUpdate falhou");
  }
}

const inboundBatcher = createInboundBatcher({
  debounceMs: DEBOUNCE_MS,
  typingExtendMs: TYPING_EXTEND_MS,
  pausedFlushMs: PAUSED_FLUSH_MS,
  maxWaitMs: MAX_WAIT_MS,
  onFlush: async (chatKey, items) => {
    const sock = state.sock;
    const merged = mergeBatchItems(items);
    if (sock && state.connected) {
      try {
        await sock.readMessages(items.map((item) => item.key).filter(Boolean));
      } catch (err) {
        logger.debug({ err: String(err) }, "readMessages falhou");
      }
    }
    await safePresence("composing", chatKey);
    const keepTyping = setInterval(() => safePresence("composing", chatKey), 8000);
    try {
      await forwardInboundWebhook(merged);
    } finally {
      clearInterval(keepTyping);
      await safePresence("paused", chatKey);
    }
  },
});

function mapDeliveryStatus(rawCode) {
  // Baileys WAMessageStatus: 0=ERROR, 1=PENDING, 2=SERVER_ACK(sent), 3=DELIVERY_ACK(delivered), 4=READ, 5=PLAYED
  switch (Number(rawCode)) {
    case 0:
      return "failed";
    case 1:
      return "queued";
    case 2:
      return "sent";
    case 3:
      return "delivered";
    case 4:
    case 5:
      return "read";
    default:
      return "sent";
  }
}

async function startSocket({ resetIfDead = false } = {}) {
  if (state.connectingPromise) {
    return state.connectingPromise;
  }
  if (state.sock && state.connected && !resetIfDead) {
    return state.sock;
  }

  state.connectingPromise = (async () => {
    clearTimeout(state.reconnectTimer);
    state.reconnectTimer = null;
    state.manualDisconnect = false;
    state.status = "connecting";
    state.detail = "Conectando ao WhatsApp Web via Baileys...";

    await fsp.mkdir(AUTH_DIR, { recursive: true });
    const { state: authState, saveCreds } = await useMultiFileAuthState(AUTH_DIR);

    let version;
    try {
      const fetched = await fetchLatestBaileysVersion();
      version = fetched.version;
    } catch {
      version = undefined;
    }

    if (state.sock) {
      try {
        state.sock.end(undefined);
      } catch {
        // ignore old socket cleanup
      }
      state.sock = null;
    }

    const sock = makeWASocket({
      version,
      auth: authState,
      logger,
      browser: Browsers.ubuntu("O.R.O.S. Spector"),
      printQRInTerminal: false,
      markOnlineOnConnect: false,
      syncFullHistory: false,
    });

    state.sock = sock;
    sock.ev.on("creds.update", saveCreds);

    sock.ev.on("connection.update", async (update) => {
      const { connection, lastDisconnect, qr } = update;

      if (qr) {
        state.connected = false;
        state.status = "qr_ready";
        state.qr_code = qr;
        state.qr_expires_at = new Date(Date.now() + 55_000).toISOString();
        state.detail = "QR Code pronto para leitura no celular (WhatsApp -> Aparelhos conectados).";
        try {
          state.qr_svg = await QRCode.toString(qr, { type: "svg", margin: 2 });
        } catch {
          state.qr_svg = null;
        }
        notifyQrWaiters();
      }

      if (connection === "open") {
        state.connected = true;
        state.status = "connected";
        state.reconnectAttempts = 0;
        state.qr_code = null;
        state.qr_svg = null;
        state.qr_expires_at = null;
        state.phone_number = normalizePhoneFromJid(sock.user?.id);
        state.detail = `WhatsApp conectado${state.phone_number ? ` (${state.phone_number})` : ""}.`;
        notifyQrWaiters();
      } else if (connection === "close") {
        state.connected = false;
        const statusCode = lastDisconnect?.error?.output?.statusCode;
        const isLoggedOut = statusCode === DisconnectReason.loggedOut;

        if (state.manualDisconnect) {
          state.status = "disconnected";
          state.detail = "Sessão desconectada pelo operador.";
          notifyQrWaiters();
          return;
        }

        if (isLoggedOut) {
          state.status = "disconnected";
          state.phone_number = null;
          state.qr_code = null;
          state.qr_svg = null;
          state.qr_expires_at = null;
          state.detail = "Sessão encerrada no celular (loggedOut). Gere um novo QR Code para reconectar.";
          await fsp.rm(AUTH_DIR, { recursive: true, force: true }).catch(() => {});
          notifyQrWaiters();
          return;
        }

        state.status = "connecting";
        state.reconnectAttempts += 1;
        const isRestartRequired = statusCode === DisconnectReason.restartRequired;
        const delayMs = isRestartRequired
          ? 0
          : Math.min(30_000, 1500 * Math.pow(2, Math.min(state.reconnectAttempts, 4)));
        state.detail = `Conexão interrompida (código ${statusCode || "desconhecido"}). Reconectando...`;
        notifyQrWaiters();
        clearTimeout(state.reconnectTimer);
        state.reconnectTimer = setTimeout(() => {
          startSocket({ resetIfDead: true }).catch((err) => {
            state.status = "error";
            state.detail = `Falha na reconexão: ${err.message}`;
          });
        }, delayMs);
      }
    });

    sock.ev.on("messages.update", (updates) => {
      for (const item of updates) {
        const mid = item?.key?.id;
        if (!mid || !state.messages.has(mid)) continue;
        const mapped = mapDeliveryStatus(item.update?.status);
        state.messages.set(mid, {
          status: mapped,
          detail: `status_code=${item.update?.status ?? ""}`,
          updatedAt: new Date().toISOString(),
        });
      }
    });

    sock.ev.on("messages.upsert", async ({ messages, type }) => {
      if (type !== "notify" || !Array.isArray(messages)) return;
      for (const msg of messages) {
        if (!msg?.key || msg.key.fromMe) continue;
        const remoteJid = msg.key.remoteJid || "";
        if (!remoteJid || remoteJid === "status@broadcast" || remoteJid.endsWith("@g.us")) continue;
        const body = extractMessageText(msg);
        if (!body) continue;
        const resolved = await resolveInboundSender(sock, msg);
        if (!subscribedPresence.has(remoteJid)) {
          subscribedPresence.add(remoteJid);
          sock.presenceSubscribe(remoteJid).catch(() => subscribedPresence.delete(remoteJid));
        }
        inboundBatcher.add(remoteJid, {
          key: msg.key,
          message_id: msg.key.id || crypto.randomUUID(),
          from: resolved.from,
          chat_id: resolved.chatId,
          raw_remote_jid: resolved.rawRemoteJid,
          body,
          push_name: msg.pushName || "",
          timestamp: msg.messageTimestamp || null,
        });
      }
    });

    sock.ev.on("presence.update", ({ id, presences }) => {
      for (const [jid, data] of Object.entries(presences || {})) {
        const presence = data?.lastKnownPresence;
        if (presence) inboundBatcher.presence(jid, presence);
        if (id && id !== jid && presence) inboundBatcher.presence(id, presence);
      }
    });

    return sock;
  })();

  try {
    return await state.connectingPromise;
  } finally {
    state.connectingPromise = null;
  }
}

async function disconnectSession() {
  state.manualDisconnect = true;
  clearTimeout(state.reconnectTimer);
  state.reconnectTimer = null;
  if (state.sock) {
    try {
      if (state.connected) {
        await state.sock.logout();
      }
    } catch {
      // ignore logout transport error
    }
    try {
      state.sock.end(undefined);
    } catch {
      // ignore socket close error
    }
    state.sock = null;
  }
  state.connected = false;
  state.status = "disconnected";
  state.phone_number = null;
  state.qr_code = null;
  state.qr_svg = null;
  state.qr_expires_at = null;
  state.detail = "Sessão WhatsApp desconectada e credenciais limpas.";
  await fsp.rm(AUTH_DIR, { recursive: true, force: true }).catch(() => {});
  return sessionSnapshot();
}

function sessionSnapshot() {
  return {
    connected: state.connected,
    status: state.status,
    phone_number: state.phone_number,
    qr_code: state.qr_code,
    qr_svg: state.qr_svg,
    qr_expires_at: state.qr_expires_at,
    detail: state.detail,
  };
}

function authorizeRequest(req) {
  if (!BOT_TOKEN) return true;
  const auth = String(req.headers.authorization || "");
  if (!auth.toLowerCase().startsWith("bearer ")) return false;
  const provided = Buffer.from(auth.slice(7).trim(), "utf8");
  const expected = Buffer.from(BOT_TOKEN, "utf8");
  if (provided.length !== expected.length) return false;
  return crypto.timingSafeEqual(provided, expected);
}

function sendJson(res, statusCode, payload) {
  const body = JSON.stringify(payload);
  res.writeHead(statusCode, {
    "Content-Type": "application/json; charset=utf-8",
    "Content-Length": Buffer.byteLength(body),
    "Cache-Control": "no-store",
  });
  res.end(body);
}

async function readJsonBody(req) {
  const chunks = [];
  let total = 0;
  for await (const chunk of req) {
    total += chunk.length;
    if (total > 128 * 1024) {
      throw new Error("Body muito grande");
    }
    chunks.push(chunk);
  }
  if (chunks.length === 0) return {};
  const text = Buffer.concat(chunks).toString("utf8").trim();
  if (!text) return {};
  const parsed = JSON.parse(text);
  return parsed && typeof parsed === "object" ? parsed : {};
}

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url || "/", `http://${req.headers.host || "127.0.0.1"}`);
  const pathname = url.pathname;

  if (req.method === "GET" && pathname === "/health") {
    return sendJson(res, 200, {
      ok: true,
      service: "spector-whatsapp-bridge",
      status: state.status,
      connected: state.connected,
    });
  }

  if (!authorizeRequest(req)) {
    return sendJson(res, 401, { error: "Unauthorized" });
  }

  try {
    if (req.method === "GET" && pathname === "/session") {
      return sendJson(res, 200, sessionSnapshot());
    }

    if ((req.method === "POST" && pathname === "/session/qr") || (req.method === "GET" && pathname === "/qr")) {
      if (!state.connected) {
        await startSocket({ resetIfDead: !state.sock || state.status === "disconnected" || state.status === "error" });
        await waitForQrOrOpen(15000);
      }
      return sendJson(res, 200, sessionSnapshot());
    }

    if (
      (req.method === "POST" && pathname === "/session/disconnect") ||
      (req.method === "DELETE" && pathname === "/session")
    ) {
      const snap = await disconnectSession();
      return sendJson(res, 200, snap);
    }

    if (req.method === "POST" && pathname === "/messages") {
      if (!state.connected || !state.sock) {
        return sendJson(res, 503, { error: "WhatsApp não conectado. Leia o QR Code primeiro." });
      }
      const payload = await readJsonBody(req);
      const content = String(payload.content || "").trim();
      if (!content) {
        return sendJson(res, 400, { error: "content é obrigatório" });
      }
      const jid = await resolveWhatsAppJid(state.sock, payload.recipient);
      const sent = await state.sock.sendMessage(jid, { text: content });
      const messageId = sent?.key?.id || `wa_${crypto.randomUUID()}`;
      state.messages.set(messageId, {
        status: "sent",
        detail: `jid=${jid}`,
        updatedAt: new Date().toISOString(),
      });
      return sendJson(res, 200, {
        message_id: messageId,
        status: "sent",
        jid,
      });
    }

    if (req.method === "GET" && pathname.startsWith("/messages/")) {
      const messageId = decodeURIComponent(pathname.slice("/messages/".length));
      const record = state.messages.get(messageId);
      if (!record) {
        return sendJson(res, 200, { message_id: messageId, status: "unknown", detail: "" });
      }
      return sendJson(res, 200, {
        message_id: messageId,
        status: record.status,
        detail: record.detail,
      });
    }

    return sendJson(res, 404, { error: "Endpoint não encontrado" });
  } catch (err) {
    return sendJson(res, 500, { error: err?.message || String(err) });
  }
});

async function bootstrap() {
  const credsPath = path.join(AUTH_DIR, "creds.json");
  const hasSavedSession = fs.existsSync(credsPath);
  const autoConnect = process.env.SPECTOR_WHATSAPP_AUTO_CONNECT === "1";

  server.listen(PORT, HOST, () => {
    const addr = server.address();
    const actualPort = typeof addr === "object" && addr ? addr.port : PORT;
    console.log(`[spector-whatsapp-bridge] http://${HOST}:${actualPort} (auth=${AUTH_DIR})`);
  });

  if (hasSavedSession || autoConnect) {
    startSocket().catch((err) => {
      state.status = "error";
      state.detail = `Erro ao iniciar sessão salva: ${err.message}`;
    });
  }
}

function shutdown() {
  clearTimeout(state.reconnectTimer);
  state.manualDisconnect = true;
  if (state.sock) {
    try {
      state.sock.end(undefined);
    } catch {
      // ignore
    }
  }
  server.close(() => process.exit(0));
}

process.on("SIGINT", shutdown);
process.on("SIGTERM", shutdown);

bootstrap();
