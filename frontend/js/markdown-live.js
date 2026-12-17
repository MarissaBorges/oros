/* O.R.O.S. v2 Obsidian Live Preview Engine + Plugin-Aware Markdown Renderer */

function escHtml(v) {
  return String(v ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function unquoteYaml(val) {
  const s = String(val || "").trim();
  if (s.length >= 2 && ((s[0] === '"' && s[s.length - 1] === '"') || (s[0] === "'" && s[s.length - 1] === "'"))) {
    return s.slice(1, -1);
  }
  return s;
}

export function splitFrontmatter(rawText) {
  const normalized = String(rawText || "").replace(/\r\n/g, "\n");
  if (!normalized.startsWith("---\n")) {
    return { hasFrontmatter: false, rawYaml: "", props: {}, entries: [], body: normalized };
  }
  const endIdx = normalized.indexOf("\n---", 4);
  if (endIdx === -1) {
    return { hasFrontmatter: false, rawYaml: "", props: {}, entries: [], body: normalized };
  }
  const after = normalized.slice(endIdx + 4);
  if (after && !after.startsWith("\n")) {
    return { hasFrontmatter: false, rawYaml: "", props: {}, entries: [], body: normalized };
  }
  const rawYaml = normalized.slice(4, endIdx);
  const body = after.startsWith("\n") ? after.slice(1) : after;
  const props = {};
  const entries = [];
  let currentKey = null;

  for (const line of rawYaml.split("\n")) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith("#")) continue;
    if (/^\s+-\s+/.test(line) && currentKey !== null) {
      const item = unquoteYaml(line.replace(/^\s+-\s+/, ""));
      if (!Array.isArray(props[currentKey])) {
        props[currentKey] = props[currentKey] ? [props[currentKey]] : [];
      }
      props[currentKey].push(item);
      const ent = entries.find((e) => e.key === currentKey);
      if (ent) ent.value = props[currentKey];
      continue;
    }
    const m = line.match(/^([^:\n]+?):\s*(.*)$/);
    if (!m) continue;
    const key = m[1].trim();
    const rawVal = m[2].trim();
    currentKey = key;
    let parsed = rawVal;
    if (rawVal === "") parsed = "";
    else if (rawVal.startsWith("[") && rawVal.endsWith("]")) {
      const inner = rawVal.slice(1, -1).trim();
      parsed = inner ? inner.split(",").map((x) => unquoteYaml(x)) : [];
    } else if (rawVal.toLowerCase() === "true") parsed = true;
    else if (rawVal.toLowerCase() === "false") parsed = false;
    else parsed = unquoteYaml(rawVal);
    props[key] = parsed;
    entries.push({ key, value: parsed });
  }

  return { hasFrontmatter: true, rawYaml, props, entries, body };
}

export function serializeFrontmatter(propsEntries) {
  if (!propsEntries || !propsEntries.length) return "";
  const lines = ["---"];
  for (const { key, value } of propsEntries) {
    if (!key) continue;
    if (Array.isArray(value)) {
      if (!value.length) {
        lines.push(`${key}:`);
      } else {
        lines.push(`${key}:`);
        for (const item of value) {
          const s = String(item);
          lines.push(`  - ${/[:#\[\]{}]/.test(s) ? `"${s.replace(/"/g, '\\"')}"` : s}`);
        }
      }
    } else if (typeof value === "boolean") {
      lines.push(`${key}: ${value ? "true" : "false"}`);
    } else if (value === "" || value === null || value === undefined) {
      lines.push(`${key}:`);
    } else {
      const s = String(value);
      lines.push(`${key}: ${/[:#\[\]{}]/.test(s) ? `"${s.replace(/"/g, '\\"')}"` : s}`);
    }
  }
  lines.push("---");
  return lines.join("\n");
}

/* Escape-aware table pipe splitter so ![cover\|150](url) stays in one cell */
export function splitTableRow(line) {
  let s = String(line || "").trim();
  if (s.startsWith("|")) s = s.slice(1);
  if (s.endsWith("|") && !s.endsWith("\\|")) s = s.slice(0, -1);
  const cells = [];
  let cur = "";
  for (let i = 0; i < s.length; i++) {
    if (s[i] === "\\" && i + 1 < s.length && s[i + 1] === "|") {
      cur += "\\|";
      i++;
      continue;
    }
    if (s[i] === "|") {
      cells.push(cur.trim());
      cur = "";
      continue;
    }
    cur += s[i];
  }
  cells.push(cur.trim());
  return cells;
}

function isTableSeparatorLine(line) {
  const s = String(line || "").trim();
  if (!s.includes("|") || !s.includes("-")) return false;
  const cells = splitTableRow(s);
  return cells.length > 0 && cells.every((c) => /^:?-{2,}:?$/.test(c));
}

function formatTableMarkdown(headers, alignments, rows) {
  const colCount = Math.max(1, headers.length);
  const normRow = (r) => Array.from({ length: colCount }, (_, i) => String(r[i] ?? "").trim());
  const h = normRow(headers);
  const sep = Array.from({ length: colCount }, (_, i) => {
    const a = alignments[i] || "left";
    if (a === "center") return ":---:";
    if (a === "right") return "---:";
    return "---";
  });
  const lines = [
    `| ${h.join(" | ")} |`,
    `| ${sep.join(" | ")} |`,
    ...rows.map((r) => `| ${normRow(r).join(" | ")} |`),
  ];
  return lines.join("\n");
}

function sanitizeMarkStyle(styleRaw) {
  const matchBg = String(styleRaw || "").match(/(?:background|background-color)\s*:\s*(#[0-9a-fA-F]{3,8}|rgba?\([^)]+\)|oklch\([^)]+\)|[a-zA-Z]+)/i);
  if (!matchBg) return "background:color-mix(in oklch, var(--accent) 26%, transparent);color:var(--text);";
  return `background:${matchBg[1]};color:inherit;`;
}

export function renderInlineMarkdown(raw, { resolveAsset } = {}) {
  let text = String(raw || "");
  const slots = [];
  const putSlot = (html) => {
    const idx = slots.length;
    slots.push(html);
    return `\u0000SLOT_${idx}\u0000`;
  };

  // Preserve safe line breaks <br> (often inside Obsidian tables/books)
  text = text.replace(/<br\s*\/?>/gi, () => putSlot("<br>"));

  // Highlightr <mark style="...">text</mark>
  text = text.replace(/<mark(?:\s+style=["']([^"']*)["'])?\s*>([\s\S]*?)<\/mark>/gi, (_m, st, inner) => {
    const safeStyle = sanitizeMarkStyle(st);
    return putSlot(`<mark class="lv-mark" style="${escHtml(safeStyle)}">${escHtml(inner)}</mark>`);
  });

  // Inline code `code`
  text = text.replace(/`([^`\n]+)`/g, (_m, code) =>
    putSlot(`<code class="lv-inline-code">${escHtml(code)}</code>`)
  );

  // Obsidian image embed with markdown syntax: ![cover|150](url) or ![alt](url)
  text = text.replace(/!\[([^\]]*)\]\(([^)]+)\)/g, (_m, altRaw, urlRaw) => {
    const cleanedAlt = altRaw.replace(/\\\|/g, "|");
    const [alt, widthStr] = cleanedAlt.split("|");
    const w = /^\d+$/.test(String(widthStr || "").trim()) ? Number(widthStr.trim()) : null;
    const src = resolveAsset ? resolveAsset(urlRaw.trim()) : urlRaw.trim();
    const style = w ? `max-width:${Math.min(w, 340)}px;width:100%;` : "max-width:100%;";
    return putSlot(
      `<img class="lv-inline-img" src="${escHtml(src)}" alt="${escHtml(alt || "imagem")}" style="${style}" loading="lazy">`
    );
  });

  // Obsidian wiki image/note embed: ![[target|width]]
  text = text.replace(/!\[\[([^\]]+)\]\]/g, (_m, inner) => {
    const [targetRaw, extra] = inner.split("|");
    const target = targetRaw.trim();
    const isMedia = /\.(png|jpe?g|gif|webp|svg)$/i.test(target);
    if (isMedia) {
      const src = resolveAsset ? resolveAsset(target) : target;
      const w = /^\d+$/.test(String(extra || "").trim()) ? Number(extra.trim()) : null;
      const style = w ? `max-width:${Math.min(w, 480)}px;width:100%;` : "max-width:100%;";
      return putSlot(
        `<img class="lv-inline-img" src="${escHtml(src)}" alt="${escHtml(target)}" style="${style}" loading="lazy">`
      );
    }
    return putSlot(
      `<button type="button" class="lv-embed-pill" data-lv-wikilink="${escHtml(target)}"><span class="material-symbols-outlined" aria-hidden="true">article</span><span>Embed: ${escHtml(target)}</span></button>`
    );
  });

  // Markdown link wrapping a wikilink: [Alias]([[Target#Section]])
  text = text.replace(/\[([^\]]+)\]\(\[\[([^\]]+)\]\]\)/g, (_m, label, target) => {
    const cleanTarget = target.split("#")[0].trim();
    return putSlot(
      `<button type="button" class="lv-wikilink" data-lv-wikilink="${escHtml(cleanTarget)}" title="${escHtml(target)}">${escHtml(label)}</button>`
    );
  });

  // Standard markdown link: [Label](https://...)
  text = text.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, (_m, label, href) =>
    putSlot(`<a class="lv-ext-link" href="${escHtml(href)}" target="_blank" rel="noopener noreferrer">${escHtml(label)}</a>`)
  );

  // Wikilink: [[target]] or [[target|alias]] or [[target#heading|alias]]
  text = text.replace(/\[\[([^\]]+)\]\]/g, (_m, inner) => {
    const [targetFull, alias] = inner.split("|");
    const target = targetFull.split("#")[0].trim();
    const display = (alias || targetFull).trim();
    return putSlot(
      `<button type="button" class="lv-wikilink" data-lv-wikilink="${escHtml(target)}" title="Abrir ${escHtml(targetFull)}">${escHtml(display)}</button>`
    );
  });

  // Escape remaining text safely
  let safe = escHtml(text);

  // Markdown emphasis & highlights
  safe = safe.replace(/==([^=\n]+)==/g, '<mark class="lv-mark">$1</mark>');
  safe = safe.replace(/~~([^~\n]+)~~/g, "<del>$1</del>");
  safe = safe.replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>");
  safe = safe.replace(/__([^_\n]+)__/g, "<strong>$1</strong>");
  safe = safe.replace(/(?<![\w*])\*([^*\n]+)\*(?!\*)/g, "<em>$1</em>");

  // Bare URLs
  safe = safe.replace(/(^|\s)(https?:\/\/[^\s<]+)/g, '$1<a class="lv-ext-link" href="$2" target="_blank" rel="noopener noreferrer">$2</a>');

  // Inline tags (#tag or #area/subtag)
  safe = safe.replace(/(^|\s)#([A-Za-zÀ-ÿ][A-Za-zÀ-ÿ0-9_/-]*)/g, '$1<button type="button" class="lv-tag" data-lv-tag="$2">#$2</button>');

  // Restore protected slots
  safe = safe.replace(/\u0000SLOT_(\d+)\u0000/g, (_m, i) => slots[Number(i)] || "");
  return safe;
}

const PLUGIN_FENCE_LANGS = new Set(["dataview", "dataviewjs", "journal-nav", "datacore", "tracker", "chart"]);

export function parseMarkdownBlocks(bodyText) {
  const lines = String(bodyText || "").replace(/\r\n/g, "\n").split("\n");
  const blocks = [];
  let i = 0;

  while (i < lines.length) {
    const ln = lines[i];

    // 1. Multi-Column Markdown plugin block
    if (/^---\s*start-multi-column/i.test(ln.trim())) {
      const start = i;
      i++;
      while (i < lines.length && !/^---\s*end-multi-column/i.test(lines[i].trim())) {
        i++;
      }
      if (i < lines.length) i++;
      blocks.push({ type: "multi-column", raw: lines.slice(start, i).join("\n"), multiLine: true });
      continue;
    }

    // 2. Fenced block (```tabs, ```dataviewjs, ```python, etc.)
    const fenceMatch = ln.match(/^(\s*)(```+|~~~+)\s*([a-zA-Z0-9_-]*)\s*(.*)$/);
    if (fenceMatch) {
      const start = i;
      const fence = fenceMatch[2];
      const lang = (fenceMatch[3] || "").toLowerCase();
      const closeFenceRe = new RegExp(`^${fence[0]}{${fence.length},}\\s*$`);
      i++;
      while (i < lines.length && !closeFenceRe.test(lines[i].trim())) {
        i++;
      }
      if (i < lines.length) i++;
      const raw = lines.slice(start, i).join("\n");
      const hasClosingFence = i > start + 1 && closeFenceRe.test(lines[i - 1]?.trim() || "");
      const inner = lines.slice(start + 1, i - (hasClosingFence ? 1 : 0)).join("\n");
      if (lang === "tabs") {
        blocks.push({ type: "tabs", raw, inner, multiLine: true });
      } else if (PLUGIN_FENCE_LANGS.has(lang)) {
        blocks.push({ type: "plugin-widget", lang, raw, inner, multiLine: true });
      } else {
        blocks.push({ type: "code", lang: lang || "text", raw, inner, multiLine: true });
      }
      continue;
    }

    // 3. Obsidian Callout block: > [!type] Title
    if (/^\s*>\s*\[!([^\]]+)\]/.test(ln)) {
      const start = i;
      i++;
      while (i < lines.length && /^\s*>/.test(lines[i])) {
        i++;
      }
      blocks.push({ type: "callout", raw: lines.slice(start, i).join("\n"), multiLine: true });
      continue;
    }

    // 4. Markdown Table (header row with | followed by separator row | --- |)
    if (ln.includes("|") && i + 1 < lines.length && isTableSeparatorLine(lines[i + 1])) {
      const start = i;
      i += 2;
      while (i < lines.length && lines[i].trim().startsWith("|")) {
        i++;
      }
      blocks.push({ type: "table", raw: lines.slice(start, i).join("\n"), multiLine: true });
      continue;
    }

    // 5. Single line (headings, lists, checklists, blockquotes, hr, paragraphs, blank line)
    blocks.push({ type: "line", raw: ln, multiLine: false });
    i++;
  }

  return blocks;
}

export function extractOutline(bodyText) {
  const lines = String(bodyText || "").replace(/\r\n/g, "\n").split("\n");
  const blocks = parseMarkdownBlocks(bodyText);
  const headings = [];
  blocks.forEach((b, idx) => {
    if (b.type !== "line") return;
    const m = b.raw.match(/^(#{1,6})\s+(.+)$/);
    if (m) {
      headings.push({
        blockIdx: idx,
        level: m[1].length,
        text: m[2].replace(/[*`[\]]/g, "").trim(),
      });
    }
  });
  void lines;
  return headings;
}

function renderSingleLineHtml(raw, ctx) {
  const s = String(raw ?? "");
  if (!s.trim()) {
    return `<div class="lv-empty-line" aria-hidden="true">&nbsp;</div>`;
  }

  // Horizontal rule
  if (/^\s*(?:---+|___+|\*\*\*+)\s*$/.test(s)) {
    return `<hr class="lv-hr">`;
  }

  // Headings H1-H6
  const hm = s.match(/^(#{1,6})\s+(.*)$/);
  if (hm) {
    const lvl = hm[1].length;
    return `<h${lvl} class="lv-h lv-h${lvl}">${renderInlineMarkdown(hm[2], ctx)}</h${lvl}>`;
  }

  // Checklist - [ ] / - [x]
  const tm = s.match(/^(\s*)[-*+]\s+\[([ xX])\]\s*(.*)$/);
  if (tm) {
    const indent = Math.min(4, Math.floor(tm[1].replace(/\t/g, "  ").length / 2));
    const checked = tm[2].toLowerCase() === "x";
    return `
      <div class="lv-task ${checked ? "done" : ""}" style="padding-left:${indent * 18}px;">
        <input type="checkbox" class="lv-checkbox" ${checked ? "checked" : ""} aria-label="Alternar tarefa">
        <span class="lv-task-text">${renderInlineMarkdown(tm[3], ctx)}</span>
      </div>`;
  }

  // Bullet list
  const lm = s.match(/^(\s*)[-*+]\s+(.*)$/);
  if (lm) {
    const indent = Math.min(4, Math.floor(lm[1].replace(/\t/g, "  ").length / 2));
    return `
      <div class="lv-li" style="padding-left:${indent * 18 + 14}px;">
        <span class="lv-bullet" aria-hidden="true"></span>
        <span>${renderInlineMarkdown(lm[2], ctx)}</span>
      </div>`;
  }

  // Ordered list
  const om = s.match(/^(\s*)(\d+)\.\s+(.*)$/);
  if (om) {
    const indent = Math.min(4, Math.floor(om[1].replace(/\t/g, "  ").length / 2));
    return `
      <div class="lv-li lv-ol" style="padding-left:${indent * 18 + 22}px;">
        <span class="lv-ol-num mono">${escHtml(om[2])}.</span>
        <span>${renderInlineMarkdown(om[3], ctx)}</span>
      </div>`;
  }

  // Simple blockquote
  const qm = s.match(/^\s*>\s?(.*)$/);
  if (qm) {
    return `<blockquote class="lv-quote">${renderInlineMarkdown(qm[1], ctx)}</blockquote>`;
  }

  return `<p class="lv-p">${renderInlineMarkdown(s, ctx)}</p>`;
}

function renderCalloutBlock(raw, ctx) {
  const lines = raw.split("\n");
  const head = lines[0].match(/^\s*>\s*\[!([^\]]+)\]([+-])?\s*(.*)$/);
  const type = (head?.[1] || "note").trim().toLowerCase();
  const title = (head?.[3] || type.toUpperCase()).trim();
  const bodyLines = lines.slice(1).map((l) => l.replace(/^\s*>\s?/, ""));
  const icons = {
    note: "description",
    info: "info",
    tip: "lightbulb",
    warning: "warning",
    danger: "dangerous",
    important: "priority_high",
    aulas: "school",
    example: "science",
    quote: "format_quote",
  };
  const icon = icons[type] || "bookmark";

  return `
    <div class="lv-callout lv-callout-${escHtml(type)}">
      <div class="lv-callout-head">
        <span class="material-symbols-outlined" aria-hidden="true">${icon}</span>
        <span>${renderInlineMarkdown(title, ctx)}</span>
        <button type="button" class="lv-block-edit-btn" title="Editar bloco Markdown">Editar</button>
      </div>
      <div class="lv-callout-body">
        ${bodyLines.map((l) => renderSingleLineHtml(l, ctx)).join("") || `<span class="lv-muted">Callout vazio. Clique em Editar para escrever.</span>`}
      </div>
    </div>`;
}

function splitTopLevelTabs(inner) {
  const lines = String(inner || "").replace(/\r\n/g, "\n").split("\n");
  const tabs = [];
  let current = null;
  let tabsDepth = 0;
  let otherFenceDepth = 0;
  for (let idx = 0; idx < lines.length; idx++) {
    const ln = lines[idx];
    const trimmed = ln.trim();
    const openMatch = trimmed.match(/^(`{3,}|~{3,})\s*([a-zA-Z0-9_-]+)/);
    const isBareClose = /^(`{3,}|~{3,})\s*$/.test(trimmed);
    if (openMatch) {
      if (openMatch[2].toLowerCase() === "tabs") tabsDepth++;
      else otherFenceDepth++;
    } else if (isBareClose) {
      if (otherFenceDepth > 0) {
        let nextNonEmpty = "";
        for (let j = idx + 1; j < lines.length; j++) {
          if (lines[j].trim()) { nextNonEmpty = lines[j].trim(); break; }
        }
        if (tabsDepth > 0 && /^(?:tab:\s*|---\s*tab\s+)/i.test(nextNonEmpty)) {
          tabsDepth--;
          otherFenceDepth = 0;
        } else {
          otherFenceDepth--;
        }
      } else if (tabsDepth > 0) {
        tabsDepth--;
      }
    } else {
      const tabMatch = ln.match(/^(?:tab:\s*|---\s*tab\s+)(.+)$/i);
      if (tabMatch) {
        otherFenceDepth = 0;
        if (tabsDepth === 0) {
          if (current) tabs.push(current);
          current = { label: tabMatch[1].trim() || `Aba ${tabs.length + 1}`, lines: [] };
          continue;
        }
      }
    }
    if (current) current.lines.push(ln);
  }
  if (current) tabs.push(current);
  return tabs.map((t) => ({ label: t.label, content: t.lines.join("\n").trim() }));
}

function renderTabsBlock(inner, ctx, activeTabIdx = 0, tabsKey = "root") {
  const tabs = splitTopLevelTabs(inner);
  if (!tabs.length) {
    return `<pre class="lv-code">${escHtml(inner)}</pre>`;
  }
  const resolvedIdx = ctx.tabState?.[tabsKey] ?? activeTabIdx;
  const safeIdx = Math.max(0, Math.min(tabs.length - 1, resolvedIdx));
  const subBlocks = parseMarkdownBlocks(tabs[safeIdx].content);
  return `
    <div class="lv-tabs-card" data-lv-tabs-key="${escHtml(tabsKey)}">
      <div class="lv-tabs-bar">
        <div class="lv-tabs-list">
          ${tabs
            .map(
              (t, idx) =>
                `<button type="button" class="lv-tab-btn ${idx === safeIdx ? "active" : ""}" data-lv-tab-idx="${idx}">${escHtml(t.label)}</button>`
            )
            .join("")}
        </div>
        <button type="button" class="lv-block-edit-btn" title="Editar abas em Markdown">Editar</button>
      </div>
      <div class="lv-tabs-panel">
        ${
          tabs[safeIdx].content
            ? subBlocks.map((b, subIdx) => renderBlockStatic(b, ctx, { tabsKey: `${tabsKey}:${safeIdx}:${subIdx}` })).join("")
            : `<span class="lv-muted">Aba "${escHtml(tabs[safeIdx].label)}" sem conteúdo ainda.</span>`
        }
      </div>
    </div>`;
}

function renderMultiColumnBlock(raw, ctx) {
  let clean = raw
    .replace(/^---\s*start-multi-column[^\n]*\n?/i, "")
    .replace(/\n?---\s*end-multi-column[^\n]*$/i, "");
  let colCount = 2;
  clean = clean.replace(/```column-settings([\s\S]*?)```/i, (_m, cfg) => {
    const mc = cfg.match(/Number of Columns\s*:\s*(\d+)/i);
    if (mc) colCount = Math.max(1, Math.min(4, Number(mc[1])));
    return "";
  });
  const cols = clean.split(/^---\s*(?:column-break|end-column)\s*---$/gim);
  return `
    <div class="lv-multicol-wrap">
      <div class="lv-multicol-bar">
        <span class="kicker">Multi-Coluna (${colCount} colunas)</span>
        <button type="button" class="lv-block-edit-btn">Editar</button>
      </div>
      <div class="lv-multicol-grid" style="grid-template-columns:repeat(${Math.max(colCount, cols.length)}, minmax(0, 1fr));">
        ${cols
          .map((colRaw) => {
            const sub = parseMarkdownBlocks(colRaw.trim());
            return `<div class="lv-multicol-col">${sub.map((b) => (b.type === "line" ? renderSingleLineHtml(b.raw, ctx) : renderBlockStatic(b, ctx))).join("")}</div>`;
          })
          .join("")}
      </div>
    </div>`;
}

function renderPluginWidget(lang, inner, queryPages = []) {
  const icons = {
    dataview: "table_chart",
    dataviewjs: "javascript",
    "journal-nav": "calendar_month",
    datacore: "database",
    tracker: "analytics",
    chart: "bar_chart",
  };
  const result = renderDataviewResult(lang, inner, queryPages);
  return `
    <div class="lv-plugin-widget">
      <div class="lv-plugin-head">
        <span class="badge badge-accent">
          <span class="material-symbols-outlined" style="font-size:14px;" aria-hidden="true">${icons[lang] || "extension"}</span>
          <span>Plugin: ${escHtml(lang)}</span>
        </span>
        <div class="chip-row">
          <button type="button" class="lv-widget-toggle btn btn-sm btn-ghost">Ver código</button>
          <button type="button" class="lv-block-edit-btn">Editar</button>
        </div>
      </div>
      ${result}
      <pre class="lv-plugin-code mono" hidden>${escHtml(inner)}</pre>
    </div>`;
}

class DvDataArray extends Array {
  static from(iterable) {
    const arr = super.from(iterable);
    return new Proxy(arr, {
      get(target, prop, receiver) {
        if (prop in target || typeof prop === "symbol") {
          return Reflect.get(target, prop, receiver);
        }
        // Dataview DataArray swizzling: arr.file.tasks -> flatten(arr.map(x => x?.file)).tasks
        const mapped = [];
        for (const item of target) {
          const val = item?.[prop];
          if (Array.isArray(val)) mapped.push(...val);
          else if (val !== undefined) mapped.push(val);
        }
        return DvDataArray.from(mapped);
      },
    });
  }
  where(fn) { return DvDataArray.from(this.filter(fn)); }
  sort(keyFn, dir = "asc") {
    const mult = String(dir).toLowerCase() === "desc" ? -1 : 1;
    const getter = typeof keyFn === "function" ? keyFn : (p) => p?.[keyFn];
    return DvDataArray.from([...this].sort((a, b) =>
      String(getter(a) ?? "").localeCompare(String(getter(b) ?? ""), "pt-BR", { numeric: true }) * mult
    ));
  }
  map(fn) { return DvDataArray.from(super.map(fn)); }
  flatMap(fn) { return DvDataArray.from(super.flatMap(fn)); }
  limit(n) { return DvDataArray.from(this.slice(0, n)); }
  groupBy(keyFn) {
    const getter = typeof keyFn === "function" ? keyFn : (p) => p?.[keyFn];
    const groups = new Map();
    for (const item of this) {
      const k = getter(item);
      if (!groups.has(k)) groups.set(k, new DvDataArray());
      groups.get(k).push(item);
    }
    return DvDataArray.from([...groups.entries()].map(([key, rows]) => ({ key, rows })));
  }
  array() { return [...this]; }
  get values() { return this; }
}

function toDvPage(page) {
  const tasks = (page.content || "").split(/\r?\n/)
    .map((line) => line.match(/^\s*[-*+]\s+\[([ xX])\]\s+(.+)$/))
    .filter(Boolean)
    .map((m) => ({ completed: m[1].toLowerCase() === "x", text: m[2], path: page.path }));
  return {
    ...(page.frontmatter || {}),
    tags: page.tags || [],
    file: {
      name: page.stem,
      path: page.path,
      folder: page.folder,
      ext: page.ext || ".md",
      link: `[[${page.stem}]]`,
      tags: page.tags || [],
      etags: page.tags || [],
      tasks: DvDataArray.from(tasks),
      mtime: page.mtime || Date.now(),
      ctime: page.mtime || Date.now(),
    },
  };
}

const pendingDvContainers = new Map();
let dvContainerSeq = 0;

function mountPendingDvContainers(root) {
  if (!root || !pendingDvContainers.size) return;
  root.querySelectorAll("[data-dv-container]").forEach((placeholder) => {
    const id = placeholder.getAttribute("data-dv-container");
    const el = pendingDvContainers.get(id);
    if (el) {
      placeholder.replaceWith(el);
      pendingDvContainers.delete(id);
    }
  });
}

function executeDataviewJs(source, pages) {
  const available = (pages || []).filter((page) => page.ext === ".md");
  const output = [];
  const attachObsidianDom = (el) => {
    if (!el || typeof el.createEl === "function") return el;
    el.createEl = (tag, opts = {}) => {
      const child = document.createElement(tag);
      if (opts.cls) child.className = Array.isArray(opts.cls) ? opts.cls.join(" ") : opts.cls;
      if (opts.text !== undefined) child.textContent = String(opts.text);
      if (opts.attr) {
        for (const [k, v] of Object.entries(opts.attr)) child.setAttribute(k, String(v));
      }
      attachObsidianDom(child);
      el.appendChild(child);
      return child;
    };
    el.createDiv = (opts = {}) => el.createEl("div", opts);
    return el;
  };
  const container = typeof document !== "undefined" ? attachObsidianDom(document.createElement("div")) : { innerHTML: "" };
  const formatCell = (val) => {
    if (val == null) return "";
    if (Array.isArray(val)) return val.map(formatCell).join(", ");
    return escHtml(String(val));
  };
  const dv = {
    container,
    pages(src = "") {
      const s = String(src || "").trim().replace(/^['"]|['"]$/g, "");
      let filtered = available;
      if (s.startsWith("#")) {
        const tag = s.slice(1).toLowerCase();
        filtered = filtered.filter((p) => (p.tags || []).some((t) => String(t).toLowerCase() === tag));
      } else if (s) {
        const folder = s.replace(/^\//, "").toLowerCase();
        filtered = filtered.filter((p) => {
          const f = String(p.folder || "").toLowerCase();
          return f === folder || f.startsWith(`${folder}/`);
        });
      }
      return DvDataArray.from(filtered.map(toDvPage));
    },
    page(ref) {
      const target = String(ref || "").replace(/^\[\[|\]\]$/g, "").toLowerCase();
      const found = available.find((p) => p.path.toLowerCase() === target || p.stem.toLowerCase() === target);
      return found ? toDvPage(found) : null;
    },
    current() { return { file: { path: "", name: "", folder: "" } }; },
    paragraph(text, opts) {
      const style = opts?.attr?.style ? ` style="${escHtml(opts.attr.style)}"` : "";
      output.push(`<p${style}>${escHtml(String(text ?? ""))}</p>`);
    },
    header(level, text, opts) {
      const lvl = Math.min(6, Math.max(1, Number(level) || 2));
      const style = opts?.attr?.style ? ` style="${escHtml(opts.attr.style)}"` : "";
      output.push(`<h${lvl}${style}>${escHtml(String(text ?? ""))}</h${lvl}>`);
    },
    span(text, opts) {
      const style = opts?.attr?.style ? ` style="${escHtml(opts.attr.style)}"` : "";
      output.push(`<span${style}>${escHtml(String(text ?? ""))}</span>`);
    },
    el(tag, text, opts) {
      const safeTag = String(tag || "div").replace(/[^a-zA-Z0-9-]/g, "") || "div";
      const style = opts?.attr?.style ? ` style="${escHtml(opts.attr.style)}"` : "";
      output.push(`<${safeTag}${style}>${escHtml(String(text ?? ""))}</${safeTag}>`);
    },
    list(elements) {
      const items = [...(elements || [])];
      output.push(items.length
        ? `<ul>${items.map((el) => `<li>${formatCell(el)}</li>`).join("")}</ul>`
        : `<div class="lv-muted">Consulta executada: 0 itens.</div>`);
    },
    table(headers, rows) {
      const cols = [...(headers || [])];
      const body = [...(rows || [])];
      output.push(`<div class="lv-table-scroll"><table class="lv-table"><thead><tr>${cols.map((c) => `<th>${escHtml(String(c))}</th>`).join("")}</tr></thead><tbody>${body.map((r) => `<tr>${[...(r || [])].map((cell) => `<td>${formatCell(cell)}</td>`).join("")}</tr>`).join("")}</tbody></table>${body.length ? "" : `<div class="lv-muted">Consulta executada: 0 notas.</div>`}</div>`);
    },
    taskList(tasks) {
      const items = [...(tasks || [])];
      output.push(items.length
        ? `<ul>${items.map((t) => `<li>${t.completed ? "☑" : "☐"} ${escHtml(String(t.text || t))}</li>`).join("")}</ul>`
        : `<div class="lv-muted">Nenhuma tarefa encontrada.</div>`);
    },
    date(val) { return new Date(val); },
    duration(val) { return String(val ?? ""); },
  };
  const findPageByPath = (p) => {
    const target = String(p || "").replace(/^\//, "").toLowerCase();
    return available.find((f) => f.path.toLowerCase() === target || `${f.path.toLowerCase()}.md` === target);
  };
  const appShim = typeof window !== "undefined" && window.app ? window.app : {
    vault: {
      getAbstractFileByPath(p) { return findPageByPath(p) || null; },
      async read(file) { return file?.content || ""; },
      async process(file, fn) { if (file && typeof fn === "function") file.content = fn(file.content || ""); },
    },
    metadataCache: {
      getFileCache(file) {
        const lines = String(file?.content || "").split(/\r?\n/);
        const headings = [];
        lines.forEach((ln, idx) => {
          const m = ln.match(/^(#{1,6})\s+(.+)$/);
          if (m) headings.push({ level: m[1].length, heading: m[2].trim(), position: { start: { line: idx } } });
        });
        return { headings };
      },
    },
    workspace: { openLinkText() {} },
    commands: { executeCommandById() {} },
  };
  const obsidianShim = typeof window !== "undefined" && window.obsidian ? window.obsidian : {
    MarkdownRenderer: {
      async renderMarkdown(md, el) {
        if (!el) return;
        const blocks = parseMarkdownBlocks(md);
        el.innerHTML = blocks.map((b) => renderBlockStatic(b, { queryPages: available })).join("");
        mountPendingDvContainers(el);
      },
    },
  };
  const NoticeShim = typeof window !== "undefined" && window.Notice ? window.Notice : function Notice() {};
  try {
    const fn = new Function("dv", "pages", "app", "obsidian", "Notice", String(source || ""));
    fn(dv, available, appShim, obsidianShim, NoticeShim);
    if (output.length) {
      return `<div class="lv-dataview-result">${output.join("\n")}</div>`;
    }
    if (typeof document !== "undefined" && container instanceof HTMLElement) {
      const id = `dv-${++dvContainerSeq}`;
      container.classList.add("lv-dataview-result");
      pendingDvContainers.set(id, container);
      return `<div data-dv-container="${id}"></div>`;
    }
    return container.innerHTML
      ? `<div class="lv-dataview-result">${container.innerHTML}</div>`
      : `<div class="lv-dataview-result lv-muted">Script dataviewjs executado (sem saída).</div>`;
  } catch (err) {
    return `<div class="lv-dataview-result lv-muted">Erro ao executar dataviewjs: ${escHtml(err?.message || String(err))}</div>`;
  }
}

function renderDataviewResult(lang, source, pages) {
  if (lang === "dataviewjs") return executeDataviewJs(source, pages);
  if (lang !== "dataview") return "";
  const query = String(source || "").trim();
  const supported = lang === "dataview"
    ? /^(LIST|TABLE|TASK)\b/i.test(query)
    : /\bdv\.(list|table|taskList)\s*\(/i.test(query);
  if (!supported) return `<div class="lv-dataview-result lv-muted">Consulta ${escHtml(lang)} fora do subconjunto suportado. O código está disponível em “Ver código”.</div>`;
  const available = (pages || []).filter((page) => page.ext === ".md");
  const sourceMatch = query.match(/\bFROM\s+("[^"]+"|'[^']+'|#[\w/-]+)/i) || query.match(/dv\.pages\(\s*(["'][^"']+["'])\s*\)/i);
  const sourceValue = sourceMatch?.[1]?.replace(/^['"]|['"]$/g, "") || "";
  let rows = available;
  if (sourceValue.startsWith("#")) {
    const tag = sourceValue.slice(1).toLowerCase();
    rows = rows.filter((page) => (page.tags || []).some((item) => String(item).toLowerCase() === tag));
  } else if (sourceValue) {
    const folder = sourceValue.replace(/^\//, "").toLowerCase();
    rows = rows.filter((page) => String(page.folder || "").toLowerCase() === folder || String(page.folder || "").toLowerCase().startsWith(`${folder}/`));
  }
  const where = query.match(/\bWHERE\s+([\w.-]+)\s*(=|!=|>=|<=|>|<)\s*("[^"]*"|'[^']*'|\d+(?:\.\d+)?|true|false)/i);
  if (where) {
    const [, key, op, rawValue] = where;
    const expected = rawValue.replace(/^['"]|['"]$/g, "");
    rows = rows.filter((page) => {
      const value = key === "file.name" ? page.stem : key === "file.folder" ? page.folder : key === "file.path" ? page.path : page.frontmatter?.[key];
      if (op === "=") return String(value ?? "").toLowerCase() === expected.toLowerCase();
      if (op === "!=") return String(value ?? "").toLowerCase() !== expected.toLowerCase();
      const a = Number(value), b = Number(expected);
      if (!Number.isFinite(a) || !Number.isFinite(b)) return false;
      return op === ">" ? a > b : op === "<" ? a < b : op === ">=" ? a >= b : a <= b;
    });
  }
  const sort = query.match(/\bSORT\s+([\w.-]+)(?:\s+(ASC|DESC))?/i);
  if (sort) {
    const [, key, direction] = sort;
    rows = [...rows].sort((a, b) => {
      const value = (page) => key === "file.name" ? page.stem : key === "file.folder" ? page.folder : key === "file.path" ? page.path : page.frontmatter?.[key];
      return String(value(a) ?? "").localeCompare(String(value(b) ?? ""), "pt-BR", { numeric: true }) * (direction?.toUpperCase() === "DESC" ? -1 : 1);
    });
  }
  const limit = query.match(/\bLIMIT\s+(\d+)/i);
  if (limit) rows = rows.slice(0, Number(limit[1]));

  let columns = [];
  const table = query.match(/^TABLE(?:\s+WITHOUT\s+ID)?\s+(.+?)\s+FROM\b/i);
  if (table) columns = table[1].split(",").map((part) => part.trim());
  const jsTable = lang === "dataviewjs" && /dv\.table\s*\(/.test(query);
  const jsList = lang === "dataviewjs" && /dv\.list\s*\(/.test(query);
  const isList = /^LIST\b/i.test(query) || jsList;
  const isTask = /^TASK\b/i.test(query) || /dv\.taskList\s*\(/.test(query);
  if (isTask) {
    const tasks = rows.flatMap((page) => (page.content || "").split(/\r?\n/).map((line) => ({ page, line: line.match(/^\s*[-*+]\s+\[([ xX])\]\s+(.+)$/) })).filter((item) => item.line));
    if (!tasks.length) return `<div class="lv-dataview-result lv-muted">Nenhuma tarefa encontrada (${rows.length} notas consultadas).</div>`;
    return `<ul class="lv-dataview-result">${tasks.map(({ page, line }) => `<li>${line[1].toLowerCase() === "x" ? "☑" : "☐"} ${escHtml(line[2])} <span class="lv-muted">— ${escHtml(page.stem)}</span></li>`).join("")}</ul>`;
  }
  if (isList) {
    const property = (jsList ? query.match(/\.map\(\s*(?:p|page)\s*=>\s*(?:p|page)\.([\w.]+)/)?.[1] : query.match(/^LIST\s+([\w.]+)/i)?.[1]) || "file.name";
    const value = (page) => property === "file.name" ? page.stem : property === "file.link" ? page.stem : property === "file.path" ? page.path : property === "file.folder" ? page.folder : property === "file.tags" || property === "tags" ? (page.tags || []).join(", ") : page.frontmatter?.[property] ?? "";
    return rows.length ? `<ul class="lv-dataview-result">${rows.map((page) => `<li>${escHtml(String(value(page)))}</li>`).join("")}</ul>` : `<div class="lv-dataview-result lv-muted">Consulta executada: 0 notas.</div>`;
  }
  if (jsTable) {
    const labelList = query.match(/dv\.table\s*\(\s*\[([^\]]*)\]/s)?.[1];
    const fields = labelList ? labelList.split(",").map((part) => part.trim().replace(/^['"]|['"]$/g, "")).filter(Boolean) : [];
    if (fields.length) columns = fields;
  }
  const jsFieldList = jsTable ? query.match(/\.map\(\s*(?:p|page)\s*=>\s*\[([^\]]*)\]\s*\)/s)?.[1] : "";
  const jsFields = jsFieldList ? jsFieldList.split(",").map((part) => part.trim().replace(/^(?:p|page)\./, "").replace(/^['"]|['"]$/g, "")) : [];
  if (!columns.length) columns = ["file.name", "file.folder", "file.tags"];
  const fieldValue = (page, key) => key === "file.name" || key === "file.link" ? page.stem : key === "file.path" ? page.path : key === "file.folder" ? page.folder : key === "file.tags" || key === "tags" ? (page.tags || []).join(", ") : page.frontmatter?.[key] ?? "";
  return `<div class="lv-dataview-result lv-table-scroll"><table class="lv-table"><thead><tr>${columns.map((column) => `<th>${escHtml(column.replace(/^file\./, ""))}</th>`).join("")}</tr></thead><tbody>${rows.map((page) => `<tr>${columns.map((column, idx) => `<td>${escHtml(String(fieldValue(page, jsFields[idx] || column)))}</td>`).join("")}</tr>`).join("")}</tbody></table>${rows.length ? "" : `<div class="lv-muted">Consulta executada: 0 notas.</div>`}</div>`;
}

function renderTableBlock(raw, ctx, { borderless = false, editing = false } = {}) {
  const lines = raw.split("\n").filter((l) => l.trim());
  const headers = splitTableRow(lines[0] || "");
  const sepCells = splitTableRow(lines[1] || "");
  const alignments = sepCells.map((c) => {
    if (c.startsWith(":") && c.endsWith(":")) return "center";
    if (c.endsWith(":")) return "right";
    return "left";
  });
  const rows = lines.slice(2).map((l) => splitTableRow(l));

  if (editing) {
    return `
      <div class="lv-table-editor">
        <div class="lv-table-toolbar">
          <span class="kicker">Editor Visual de Tabela</span>
          <div class="chip-row">
            <button type="button" class="btn btn-sm" data-tbl-act="add-row">+ Linha</button>
            <button type="button" class="btn btn-sm" data-tbl-act="add-col">+ Coluna</button>
            <button type="button" class="btn btn-sm" data-tbl-act="del-row">- Linha</button>
            <button type="button" class="btn btn-sm" data-tbl-act="del-col">- Coluna</button>
            <button type="button" class="btn btn-sm" data-tbl-act="raw">Markdown</button>
            <button type="button" class="btn btn-sm btn-primary" data-tbl-act="done">Concluir</button>
          </div>
        </div>
        <div class="lv-table-scroll">
          <table class="lv-table">
            <thead>
              <tr>
                ${headers
                  .map(
                    (h, cIdx) =>
                      `<th><input type="text" class="lv-tbl-input mono" data-tbl-r="-1" data-tbl-c="${cIdx}" value="${escHtml(h)}"></th>`
                  )
                  .join("")}
              </tr>
            </thead>
            <tbody>
              ${rows
                .map(
                  (row, rIdx) => `
                <tr>
                  ${headers
                    .map(
                      (_h, cIdx) =>
                        `<td><input type="text" class="lv-tbl-input" data-tbl-r="${rIdx}" data-tbl-c="${cIdx}" value="${escHtml(row[cIdx] || "")}"></td>`
                    )
                    .join("")}
                </tr>`
                )
                .join("")}
            </tbody>
          </table>
        </div>
      </div>`;
  }

  return `
    <div class="lv-table-wrap ${borderless ? "borderless" : ""}">
      <button type="button" class="lv-table-edit-fab" title="Editar tabela visualmente">
        <span class="material-symbols-outlined" style="font-size:14px;" aria-hidden="true">table_view</span>
        <span>Editar Tabela</span>
      </button>
      <div class="lv-table-scroll">
        <table class="lv-table ${borderless ? "borderless" : ""}">
          <thead>
            <tr>
              ${headers
                .map(
                  (h, ci) =>
                    `<th style="text-align:${alignments[ci] || "left"};">${renderInlineMarkdown(h, ctx)}</th>`
                )
                .join("")}
            </tr>
          </thead>
          <tbody>
            ${rows
              .map(
                (r) => `
              <tr>
                ${headers
                  .map(
                    (_h, ci) =>
                      `<td style="text-align:${alignments[ci] || "left"};">${renderInlineMarkdown(r[ci] || "", ctx)}</td>`
                  )
                  .join("")}
              </tr>`
              )
              .join("")}
          </tbody>
        </table>
      </div>
    </div>`;
}

function renderBlockStatic(block, ctx, options = {}) {
  switch (block.type) {
    case "line":
      return renderSingleLineHtml(block.raw, ctx);
    case "callout":
      return renderCalloutBlock(block.raw, ctx);
    case "tabs":
      return renderTabsBlock(block.inner, ctx, options.activeTabIdx || 0, options.tabsKey || options.blockKey || "root");
    case "multi-column":
      return renderMultiColumnBlock(block.raw, ctx);
    case "plugin-widget":
      return renderPluginWidget(block.lang, block.inner, ctx.queryPages);
    case "code":
      return `
        <div class="lv-code-wrap">
          <div class="lv-code-head">
            <span class="mono kicker">${escHtml(block.lang)}</span>
            <div class="chip-row">
              <button type="button" class="lv-copy-code btn btn-sm btn-ghost">Copiar</button>
              <button type="button" class="lv-block-edit-btn">Editar</button>
            </div>
          </div>
          <pre class="lv-code mono">${escHtml(block.inner)}</pre>
        </div>`;
    case "table":
      return renderTableBlock(block.raw, ctx, options);
    default:
      return `<p class="lv-p">${escHtml(block.raw)}</p>`;
  }
}

export function mountLiveMarkdownEditor(container, {
  content = "",
  hiddenProperties = ["banner_position", "cssclasses"],
  queryPages = [],
  resolveAsset = null,
  onChange = () => {},
  onOutlineChange = () => {},
  onOpenLink = () => {},
  onTagClick = () => {},
} = {}) {
  let state = splitFrontmatter(content);
  let blocks = parseMarkdownBlocks(state.body);
  let activeIdx = -1;
  let lastActiveIdx = -1;
  let editingTableIdx = -1;
  let tableDataCache = null;
  let sourceMode = false;
  let propsExpanded = false;
  let propsRawMode = false;
  let showHiddenProps = false;
  let tabStateByBlock = {};

  const inlineCtx = { resolveAsset, queryPages, tabState: tabStateByBlock };
  const cssClasses = Array.isArray(state.props.cssclasses)
    ? state.props.cssclasses.map((c) => String(c).toLowerCase())
    : String(state.props.cssclasses || "").toLowerCase().split(/\s+/);
  let isBorderlessTable = cssClasses.includes("table-no-border");

  function buildFullContent() {
    const bodyOut = blocks.map((b) => b.raw).join("\n");
    if (!state.hasFrontmatter && !state.entries.length) return bodyOut;
    const fm = state.entries.length ? serializeFrontmatter(state.entries) : `---\n${state.rawYaml}\n---`;
    return `${fm}\n${bodyOut}`;
  }

  function emitChange() {
    const full = buildFullContent();
    const outline = extractOutline(blocks.map((b) => b.raw).join("\n"));
    onOutlineChange(outline);
    onChange(full, { props: state.props, outline });
  }

  function refreshCssClasses() {
    const ent = state.entries.find((e) => e.key === "cssclasses");
    const cls = ent
      ? Array.isArray(ent.value)
        ? ent.value.map((x) => String(x).toLowerCase())
        : String(ent.value || "").toLowerCase().split(/\s+/)
      : [];
    isBorderlessTable = cls.includes("table-no-border");
  }

  function autoSizeTextarea(ta) {
    if (!ta) return;
    ta.style.height = "auto";
    ta.style.height = Math.max(28, ta.scrollHeight) + "px";
  }

  function lineTypographyClass(raw) {
    if (/^#\s/.test(raw)) return "lv-ta-h1";
    if (/^##\s/.test(raw)) return "lv-ta-h2";
    if (/^###\s/.test(raw)) return "lv-ta-h3";
    if (/^#{4,6}\s/.test(raw)) return "lv-ta-h4";
    return "";
  }

  function renderBannerAndProperties() {
    let html = "";
    const bannerRaw = state.props.banner;
    if (bannerRaw) {
      const mWiki = String(bannerRaw).match(/\[\[([^\]]+)\]\]/);
      const ref = mWiki ? mWiki[1] : String(bannerRaw);
      const src = resolveAsset ? resolveAsset(ref) : ref;
      const pos = Number(state.props.banner_position);
      const posY = Number.isFinite(pos) ? Math.max(0, Math.min(100, pos)) : 50;
      html += `
        <div class="lv-banner">
          <img src="${escHtml(src)}" alt="Banner da nota" style="object-position:50% ${posY}%;">
        </div>`;
    }

    if ((state.hasFrontmatter || state.entries.length) && propsExpanded) {
      const hiddenSet = new Set(hiddenProperties || []);
      const visibleEntries = state.entries.filter((e) => showHiddenProps || !hiddenSet.has(e.key));
      const hiddenCount = state.entries.length - state.entries.filter((e) => !hiddenSet.has(e.key)).length;

      html += `
        <div class="lv-props-card lv-props-overlay" role="dialog" aria-label="Propriedades da nota">
          <div class="lv-props-head">
            <button type="button" id="lv-toggle-props" class="lv-props-toggle">
              <span class="material-symbols-outlined" aria-hidden="true">${propsExpanded ? "expand_more" : "chevron_right"}</span>
              <span class="kicker">PROPRIEDADES (${visibleEntries.length})</span>
            </button>
            <div class="chip-row">
              <button type="button" id="lv-props-close" class="icon-btn" title="Fechar propriedades"><span class="material-symbols-outlined" aria-hidden="true">close</span></button>
              ${hiddenCount > 0 && propsExpanded ? `<button type="button" id="lv-props-hidden" class="btn btn-sm btn-ghost">${showHiddenProps ? "Ocultar sistema" : `+${hiddenCount} ocultas`}</button>` : ""}
              ${propsExpanded ? `<button type="button" id="lv-props-raw-btn" class="btn btn-sm btn-ghost">${propsRawMode ? "Visual" : "YAML"}</button>` : ""}
              ${propsExpanded && !propsRawMode ? `<button type="button" id="lv-props-add-btn" class="btn btn-sm btn-ghost">+ Propriedade</button>` : ""}
            </div>
          </div>
          ${
            !propsExpanded
              ? `<div class="lv-props-summary">
                  ${visibleEntries
                    .slice(0, 6)
                    .map((e) => {
                      const val = Array.isArray(e.value) ? e.value.join(", ") : String(e.value ?? "");
                      if (!val && typeof e.value !== "boolean") return "";
                      return `<span class="badge">${escHtml(e.key)}: <strong>${escHtml(val.slice(0, 34))}</strong></span>`;
                    })
                    .join("")}
                </div>`
              : propsRawMode
                ? `<textarea id="lv-props-yaml-ta" class="field mono" rows="6">${escHtml(serializeFrontmatter(state.entries).replace(/^---\n|\n---$/g, ""))}</textarea>`
                : `<div class="lv-props-grid">
                    ${visibleEntries
                      .map((ent, idx) => {
                        const globalIdx = state.entries.indexOf(ent);
                        if (typeof ent.value === "boolean") {
                          return `
                            <label class="lv-prop-row">
                              <span class="lv-prop-key">${escHtml(ent.key)}</span>
                              <input type="checkbox" data-prop-bool="${globalIdx}" ${ent.value ? "checked" : ""}>
                            </label>`;
                        }
                        if (Array.isArray(ent.value)) {
                          return `
                            <div class="lv-prop-row" data-prop-idx="${idx}">
                              <span class="lv-prop-key">${escHtml(ent.key)}</span>
                              <input type="text" class="lv-prop-input" data-prop-arr="${globalIdx}" value="${escHtml(ent.value.join(", "))}" placeholder="item1, item2">
                            </div>`;
                        }
                        const strVal = String(ent.value ?? "");
                        const wiki = strVal.match(/^\[\[([^\]]+)\]\]$/);
                        return `
                          <div class="lv-prop-row">
                            <span class="lv-prop-key">${escHtml(ent.key)}</span>
                            <div style="display:flex;align-items:center;gap:6px;flex:1;min-width:0;">
                              <input type="text" class="lv-prop-input" data-prop-str="${globalIdx}" value="${escHtml(strVal)}" placeholder="vazio">
                              ${wiki ? `<button type="button" class="btn btn-sm btn-ghost" data-lv-wikilink="${escHtml(wiki[1])}" title="Abrir ${escHtml(wiki[1])}">↗</button>` : ""}
                            </div>
                          </div>`;
                      })
                      .join("")}
                  </div>`
          }
        </div>`;
    }
    return html;
  }

  function render() {
    if (sourceMode) {
      container.innerHTML = `
        <div class="lv-doc">
          ${renderBannerAndProperties()}
          <textarea id="lv-source-area" class="field mono lv-source-area" spellcheck="true">${escHtml(blocks.map((b) => b.raw).join("\n"))}</textarea>
        </div>`;
      mountPendingDvContainers(container);
    bindHeaderEvents();
      const sa = container.querySelector("#lv-source-area");
      if (sa) {
        autoSizeTextarea(sa);
        sa.addEventListener("input", () => {
          blocks = parseMarkdownBlocks(sa.value);
          autoSizeTextarea(sa);
          emitChange();
        });
      }
      return;
    }

    const htmlBlocks = blocks
      .map((blk, idx) => {
        if (idx === activeIdx) {
          return `
            <div class="lv-block editing" data-block-idx="${idx}">
              <textarea class="lv-block-textarea ${lineTypographyClass(blk.raw)} ${blk.multiLine ? "mono" : ""}" data-edit-idx="${idx}" rows="1">${escHtml(blk.raw)}</textarea>
            </div>`;
        }
        const isTblEditing = idx === editingTableIdx && blk.type === "table";
        return `
          <div class="lv-block ${blk.type === "line" && !blk.raw.trim() ? "is-empty" : ""}" data-block-idx="${idx}" data-block-type="${escHtml(blk.type)}">
            ${renderBlockStatic(blk, inlineCtx, {
              borderless: isBorderlessTable,
              editing: isTblEditing,
              activeTabIdx: tabStateByBlock[idx] || 0,
            })}
          </div>`;
      })
      .join("");

    container.innerHTML = `
      <div class="lv-doc">
        ${renderBannerAndProperties()}
        <div class="lv-blocks" id="lv-blocks-list">
          ${htmlBlocks}
          <div class="lv-tail-pad" id="lv-tail-pad" title="Clique para continuar escrevendo"></div>
        </div>
      </div>`;

    mountPendingDvContainers(container);
    bindHeaderEvents();
    bindBlockEvents();
  }

  function bindHeaderEvents() {
    container.querySelector("#lv-toggle-props")?.addEventListener("click", () => {
      propsExpanded = !propsExpanded;
      render();
    });
    container.querySelector("#lv-props-close")?.addEventListener("click", () => {
      propsExpanded = false;
      render();
    });
    container.querySelector("#lv-props-hidden")?.addEventListener("click", () => {
      showHiddenProps = !showHiddenProps;
      render();
    });
    container.querySelector("#lv-props-raw-btn")?.addEventListener("click", () => {
      propsRawMode = !propsRawMode;
      render();
    });
    container.querySelector("#lv-props-add-btn")?.addEventListener("click", () => {
      const k = window.prompt("Nome da nova propriedade (ex: rating, fonte, prioridade):");
      if (!k || !k.trim()) return;
      state.hasFrontmatter = true;
      state.entries.push({ key: k.trim(), value: "" });
      state.props[k.trim()] = "";
      emitChange();
      render();
    });
    container.querySelector("#lv-props-yaml-ta")?.addEventListener("change", (e) => {
      const parsed = splitFrontmatter(`---\n${e.target.value}\n---\n`);
      state.entries = parsed.entries;
      state.props = parsed.props;
      state.hasFrontmatter = true;
      refreshCssClasses();
      emitChange();
    });
    container.querySelectorAll("[data-prop-bool]").forEach((el) => {
      el.addEventListener("change", () => {
        const idx = Number(el.getAttribute("data-prop-bool"));
        if (!state.entries[idx]) return;
        state.entries[idx].value = el.checked;
        state.props[state.entries[idx].key] = el.checked;
        emitChange();
      });
    });
    container.querySelectorAll("[data-prop-arr]").forEach((el) => {
      el.addEventListener("change", () => {
        const idx = Number(el.getAttribute("data-prop-arr"));
        if (!state.entries[idx]) return;
        const arr = el.value.split(",").map((x) => x.trim()).filter(Boolean);
        state.entries[idx].value = arr;
        state.props[state.entries[idx].key] = arr;
        refreshCssClasses();
        emitChange();
      });
    });
    container.querySelectorAll("[data-prop-str]").forEach((el) => {
      el.addEventListener("change", () => {
        const idx = Number(el.getAttribute("data-prop-str"));
        if (!state.entries[idx]) return;
        state.entries[idx].value = el.value;
        state.props[state.entries[idx].key] = el.value;
        emitChange();
      });
    });
  }

  function activateBlock(idx, cursorPos = "end") {
    if (idx < 0 || idx >= blocks.length) {
      activeIdx = -1;
      render();
      return;
    }
    activeIdx = idx;
    lastActiveIdx = idx;
    editingTableIdx = -1;
    render();
    const ta = container.querySelector(`textarea[data-edit-idx="${idx}"]`);
    if (ta) {
      autoSizeTextarea(ta);
      ta.focus();
      const len = ta.value.length;
      const pos = cursorPos === "start" ? 0 : typeof cursorPos === "number" ? Math.min(len, cursorPos) : len;
      ta.setSelectionRange(pos, pos);
    }
  }

  function commitBlock(idx, rawVal) {
    if (idx < 0 || idx >= blocks.length) return;
    const old = blocks[idx];
    if (old.raw === rawVal) return;
    const reparsed = parseMarkdownBlocks(rawVal);
    if (reparsed.length === 0) {
      blocks[idx] = { type: "line", raw: "", multiLine: false };
    } else if (reparsed.length === 1) {
      blocks[idx] = reparsed[0];
    } else {
      blocks.splice(idx, 1, ...reparsed);
    }
    emitChange();
  }

  function bindBlockEvents() {
    // Wikilinks & Tags (must run BEFORE block click-to-edit)
    container.querySelectorAll("[data-lv-wikilink]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        onOpenLink(btn.getAttribute("data-lv-wikilink"));
      });
    });
    container.querySelectorAll("[data-lv-tag]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        onTagClick(btn.getAttribute("data-lv-tag"));
      });
    });

    // External links shouldn't enter edit mode on click
    container.querySelectorAll(".lv-ext-link").forEach((a) => {
      a.addEventListener("click", (e) => e.stopPropagation());
    });

    // Interactive checkboxes toggle without opening raw editor
    container.querySelectorAll(".lv-checkbox").forEach((cb) => {
      cb.addEventListener("click", (e) => e.stopPropagation());
      cb.addEventListener("change", () => {
        const blkEl = cb.closest("[data-block-idx]");
        const idx = Number(blkEl?.getAttribute("data-block-idx"));
        if (!Number.isFinite(idx) || !blocks[idx]) return;
        blocks[idx].raw = blocks[idx].raw.replace(/^(\s*[-*+]\s+)\[[ xX]\]/, `$1[${cb.checked ? "x" : " "}]`);
        emitChange();
        render();
      });
    });

    // Tabs switching
    container.querySelectorAll("[data-lv-tab-idx]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const card = btn.closest("[data-lv-tabs-key]");
        const key = card?.getAttribute("data-lv-tabs-key");
        const blkEl = btn.closest("[data-block-idx]");
        const idx = Number(blkEl?.getAttribute("data-block-idx"));
        if (key) tabStateByBlock[key] = Number(btn.getAttribute("data-lv-tab-idx"));
        else tabStateByBlock[idx] = Number(btn.getAttribute("data-lv-tab-idx"));
        render();
      });
    });

    // Plugin widget code expand/collapse
    container.querySelectorAll(".lv-widget-toggle").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const pre = btn.closest(".lv-plugin-widget")?.querySelector(".lv-plugin-code");
        if (!pre) return;
        pre.hidden = !pre.hidden;
        btn.textContent = pre.hidden ? "Ver código" : "Ocultar código";
      });
    });

    // Code block copy
    container.querySelectorAll(".lv-copy-code").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const code = btn.closest(".lv-code-wrap")?.querySelector(".lv-code")?.textContent || "";
        navigator.clipboard?.writeText(code).catch(() => {});
        btn.textContent = "Copiado";
        setTimeout(() => { btn.textContent = "Copiar"; }, 1200);
      });
    });

    // Explicit "Editar" buttons on complex blocks (callout, code, tabs, multi-column, widget)
    container.querySelectorAll(".lv-block-edit-btn").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const idx = Number(btn.closest("[data-block-idx]")?.getAttribute("data-block-idx"));
        if (Number.isFinite(idx)) activateBlock(idx, "end");
      });
    });

    // Visual Table Editor open
    container.querySelectorAll(".lv-table-edit-fab").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const idx = Number(btn.closest("[data-block-idx]")?.getAttribute("data-block-idx"));
        if (!Number.isFinite(idx) || blocks[idx]?.type !== "table") return;
        const lines = blocks[idx].raw.split("\n").filter((l) => l.trim());
        const headers = splitTableRow(lines[0] || "");
        const sep = splitTableRow(lines[1] || "");
        const alignments = sep.map((c) => (c.startsWith(":") && c.endsWith(":") ? "center" : c.endsWith(":") ? "right" : "left"));
        const rows = lines.slice(2).map((l) => splitTableRow(l));
        tableDataCache = { headers, alignments, rows };
        editingTableIdx = idx;
        activeIdx = -1;
        render();
      });
    });

    // Visual Table Editor live inputs & actions
    if (editingTableIdx >= 0 && tableDataCache) {
      const saveTableCache = () => {
        blocks[editingTableIdx].raw = formatTableMarkdown(
          tableDataCache.headers,
          tableDataCache.alignments,
          tableDataCache.rows
        );
        emitChange();
      };
      container.querySelectorAll(".lv-tbl-input").forEach((inp) => {
        inp.addEventListener("input", () => {
          const r = Number(inp.getAttribute("data-tbl-r"));
          const c = Number(inp.getAttribute("data-tbl-c"));
          if (r === -1) tableDataCache.headers[c] = inp.value;
          else if (tableDataCache.rows[r]) tableDataCache.rows[r][c] = inp.value;
          saveTableCache();
        });
      });
      container.querySelectorAll("[data-tbl-act]").forEach((btn) => {
        btn.addEventListener("click", (e) => {
          e.stopPropagation();
          const act = btn.getAttribute("data-tbl-act");
          if (act === "add-row") {
            tableDataCache.rows.push(tableDataCache.headers.map(() => ""));
            saveTableCache();
            render();
          } else if (act === "add-col") {
            tableDataCache.headers.push(`Col ${tableDataCache.headers.length + 1}`);
            tableDataCache.alignments.push("left");
            tableDataCache.rows.forEach((r) => r.push(""));
            saveTableCache();
            render();
          } else if (act === "del-row" && tableDataCache.rows.length > 1) {
            tableDataCache.rows.pop();
            saveTableCache();
            render();
          } else if (act === "del-col" && tableDataCache.headers.length > 1) {
            tableDataCache.headers.pop();
            tableDataCache.alignments.pop();
            tableDataCache.rows.forEach((r) => r.pop());
            saveTableCache();
            render();
          } else if (act === "raw") {
            const target = editingTableIdx;
            editingTableIdx = -1;
            tableDataCache = null;
            activateBlock(target, "start");
          } else if (act === "done") {
            editingTableIdx = -1;
            tableDataCache = null;
            render();
          }
        });
      });
    }

    // Click inactive line block to enter Live Preview editing on that line
    container.querySelectorAll(".lv-block[data-block-type='line']").forEach((el) => {
      el.addEventListener("click", () => {
        const idx = Number(el.getAttribute("data-block-idx"));
        if (!Number.isFinite(idx) || idx === activeIdx) return;
        activateBlock(idx, "end");
      });
    });

    // Tail padding click creates/focuses bottom line
    container.querySelector("#lv-tail-pad")?.addEventListener("click", () => {
      if (!blocks.length || blocks[blocks.length - 1].raw.trim() !== "") {
        blocks.push({ type: "line", raw: "", multiLine: false });
        emitChange();
      }
      activateBlock(blocks.length - 1, "end");
    });

    // Active textarea events (Leave line -> instant Markdown formatting!)
    const activeTa = container.querySelector(`textarea[data-edit-idx="${activeIdx}"]`);
    if (activeTa) {
      activeTa.addEventListener("input", () => {
        autoSizeTextarea(activeTa);
        blocks[activeIdx].raw = activeTa.value;
        emitChange();
      });

      activeTa.addEventListener("blur", (ev) => {
        // Stay editing if clicking inside active block itself
        if (ev.relatedTarget && activeTa.parentElement?.contains(ev.relatedTarget)) return;
        const idx = activeIdx;
        const val = activeTa.value;
        activeIdx = -1;
        commitBlock(idx, val);
        render();
      });

      activeTa.addEventListener("keydown", (e) => {
        const idx = activeIdx;
        const blk = blocks[idx];
        const selStart = activeTa.selectionStart;
        const selEnd = activeTa.selectionEnd;

        if (e.key === "Escape") {
          e.preventDefault();
          const val = activeTa.value;
          activeIdx = -1;
          commitBlock(idx, val);
          render();
          return;
        }

        if (e.key === "ArrowUp") {
          const beforeCaret = activeTa.value.slice(0, selStart);
          if (!beforeCaret.includes("\n") && idx > 0) {
            e.preventDefault();
            const val = activeTa.value;
            commitBlock(idx, val);
            activateBlock(idx - 1, "end");
          }
          return;
        }

        if (e.key === "ArrowDown") {
          const afterCaret = activeTa.value.slice(selEnd);
          if (!afterCaret.includes("\n") && idx < blocks.length - 1) {
            e.preventDefault();
            const val = activeTa.value;
            commitBlock(idx, val);
            activateBlock(idx + 1, "start");
          }
          return;
        }

        // Single-line Enter: format current line immediately and move to next line!
        if (e.key === "Enter" && !e.shiftKey && !blk.multiLine) {
          e.preventDefault();
          const val = activeTa.value;
          const before = val.slice(0, selStart);
          let after = val.slice(selEnd);

          // Auto-continue markdown lists/checklists unless item was empty
          const mTask = before.match(/^(\s*[-*+]\s+\[)[ xX](\]\s*)(.*)$/);
          const mList = before.match(/^(\s*[-*+]\s+)(.*)$/);
          const mOl = before.match(/^(\s*)(\d+)\.\s+(.*)$/);
          let nextPrefix = "";
          if (mTask) {
            if (!mTask[3].trim() && !after.trim()) {
              blocks[idx].raw = "";
              blocks.splice(idx + 1, 0, { type: "line", raw: "", multiLine: false });
              emitChange();
              activateBlock(idx + 1, 0);
              return;
            }
            nextPrefix = `${mTask[1]} ${mTask[2]}`;
          } else if (mList) {
            if (!mList[2].trim() && !after.trim()) {
              blocks[idx].raw = "";
              blocks.splice(idx + 1, 0, { type: "line", raw: "", multiLine: false });
              emitChange();
              activateBlock(idx + 1, 0);
              return;
            }
            nextPrefix = mList[1];
          } else if (mOl && mOl[3].trim()) {
            nextPrefix = `${mOl[1]}${Number(mOl[2]) + 1}. `;
          }

          const currentParsed = parseMarkdownBlocks(before);
          const inserted = parseMarkdownBlocks(nextPrefix + after);
          blocks.splice(idx, 1, ...(currentParsed.length ? currentParsed : [{ type: "line", raw: "", multiLine: false }]), ...(inserted.length ? inserted : [{ type: "line", raw: "", multiLine: false }]));
          emitChange();
          const newIdx = idx + (currentParsed.length || 1);
          activateBlock(newIdx, nextPrefix.length);
          return;
        }

        // Backspace at position 0 merges with previous single-line block
        if (e.key === "Backspace" && selStart === 0 && selEnd === 0 && idx > 0 && !blk.multiLine) {
          const prev = blocks[idx - 1];
          if (prev && !prev.multiLine) {
            e.preventDefault();
            const joinPos = prev.raw.length;
            prev.raw = prev.raw + activeTa.value;
            blocks.splice(idx, 1);
            emitChange();
            activateBlock(idx - 1, joinPos);
          }
        }
      });
    }
  }

  render();
  // Report initial outline
  onOutlineChange(extractOutline(state.body));

  return {
    getContent: buildFullContent,
    setPropertiesOpen(flag) {
      propsExpanded = Boolean(flag);
      render();
    },
    setSourceMode(flag) {
      sourceMode = Boolean(flag);
      activeIdx = -1;
      editingTableIdx = -1;
      render();
    },
    getSourceMode: () => sourceMode,
    insertSnippet(snippet) {
      if (sourceMode) {
        const sa = container.querySelector("#lv-source-area");
        if (sa) {
          const start = sa.selectionStart ?? sa.value.length;
          const end = sa.selectionEnd ?? sa.value.length;
          sa.value = sa.value.slice(0, start) + snippet + sa.value.slice(end);
          blocks = parseMarkdownBlocks(sa.value);
          emitChange();
          sa.focus();
          return;
        }
      }
      const parsed = parseMarkdownBlocks(snippet.trim());
      const anchorIdx = activeIdx >= 0 ? activeIdx : lastActiveIdx;
      if (anchorIdx >= 0 && blocks[anchorIdx]) {
        blocks.splice(anchorIdx + 1, 0, ...parsed);
        emitChange();
        activateBlock(anchorIdx + 1, "end");
      } else {
        blocks.push(...parsed);
        emitChange();
        activateBlock(blocks.length - parsed.length, "end");
      }
    },
    scrollToHeading(blockIdx) {
      const target = container.querySelector(`[data-block-idx="${blockIdx}"]`);
      target?.scrollIntoView({ behavior: "smooth", block: "center" });
    },
    destroy() {
      container.innerHTML = "";
    },
  };
}
