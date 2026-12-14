/**
 * Inbound message batcher (debounce) for the Spector WhatsApp bridge.
 *
 * Groups consecutive messages from the same chat into a single flush so the AI answers
 * once, after the contact stops typing. Timers:
 *  - debounceMs:      quiet window after each new message
 *  - typingExtendMs:  postponement while the contact shows "composing"/"recording"
 *  - pausedFlushMs:   short window after the contact goes "paused"
 *  - maxWaitMs:       hard ceiling since the first message of the batch
 * Flushes for the same chat are serialized so replies never overlap.
 */
export function createInboundBatcher({
  debounceMs = 5000,
  typingExtendMs = 7000,
  pausedFlushMs = 1500,
  maxWaitMs = 20000,
  onFlush,
  now = () => Date.now(),
} = {}) {
  if (typeof onFlush !== "function") {
    throw new Error("onFlush é obrigatório");
  }
  const batches = new Map(); // chatKey -> { items, timer, firstAt }
  const inflight = new Map(); // chatKey -> Promise

  function schedule(chatKey, batch, delayMs) {
    clearTimeout(batch.timer);
    const remaining = Math.max(0, batch.firstAt + maxWaitMs - now());
    batch.timer = setTimeout(() => flush(chatKey), Math.min(delayMs, remaining));
  }

  function flush(chatKey) {
    const batch = batches.get(chatKey);
    if (!batch) return inflight.get(chatKey) || Promise.resolve();
    clearTimeout(batch.timer);
    batches.delete(chatKey);
    const previous = inflight.get(chatKey) || Promise.resolve();
    const run = previous
      .catch(() => {})
      .then(() => onFlush(chatKey, batch.items))
      .catch(() => {});
    inflight.set(chatKey, run);
    run.finally(() => {
      if (inflight.get(chatKey) === run) inflight.delete(chatKey);
    });
    return run;
  }

  return {
    add(chatKey, item) {
      let batch = batches.get(chatKey);
      if (!batch) {
        batch = { items: [], timer: null, firstAt: now() };
        batches.set(chatKey, batch);
      }
      batch.items.push(item);
      schedule(chatKey, batch, debounceMs);
    },
    presence(chatKey, presence) {
      const batch = batches.get(chatKey);
      if (!batch) return;
      if (presence === "composing" || presence === "recording") {
        schedule(chatKey, batch, typingExtendMs);
      } else if (presence === "paused" || presence === "unavailable") {
        schedule(chatKey, batch, pausedFlushMs);
      }
    },
    flush,
    pending: () => batches.size,
    clear() {
      for (const batch of batches.values()) clearTimeout(batch.timer);
      batches.clear();
    },
  };
}

export function mergeBatchItems(items) {
  const first = items[0];
  const last = items[items.length - 1];
  const bodies = items.map((item) => item.body).filter(Boolean);
  return {
    message_id: items.length === 1 ? first.message_id : `${first.message_id}+${items.length - 1}`,
    from: last.from,
    chat_id: last.chat_id,
    raw_remote_jid: last.raw_remote_jid,
    body: bodies.join("\n"),
    push_name: last.push_name || first.push_name || "",
    timestamp: last.timestamp || null,
    batched_message_ids: items.map((item) => item.message_id),
  };
}
