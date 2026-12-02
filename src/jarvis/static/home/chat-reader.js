import MarkdownIt from "./markdown-it-15.0.3/markdown-it.mjs";
import { el, link } from "./home-dom.js";
import { address, tablePath } from "./home-address.js";

const markdown = new MarkdownIt("commonmark", { html: true, linkify: false }).enable("table");
// A lone delimiter has no cells. cmark-gfm ends the table here; other ordinary
// unpiped lines still form a short row, as in GFM example 202.
markdown.block.ruler.before("paragraph", "end_empty_table_row", (state, line, end, silent) =>
  silent && state.parentType === "table" &&
  state.src.slice(state.bMarks[line] + state.tShift[line], state.eMarks[line]).trim() === "|",
  { alt: ["blockquote"] });
// Keep even a rejected destination's label. Only linkDestination() below can create a link.
markdown.validateLink = () => true;
const literalLinks = new MarkdownIt("zero").enable("link");
literalLinks.validateLink = markdown.validateLink;
export function linkDestination(raw, { todo = false, nexusHref } = {}) {
  if (!raw || /[\\\u0000-\u0020]/.test(raw) || raw.startsWith("//")) return null;
  const attachment = /^attachment:([0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12})$/i.exec(raw);
  if (attachment) return "/f/" + attachment[1].toLowerCase();
  if (!nexusHref && !/^(?:https?:\/\/|\/)/i.test(raw)) return null;
  let url;
  try { url = new URL(raw, nexusHref || location.origin); } catch { return null; }
  if (!["http:", "https:"].includes(url.protocol) || !url.hostname || url.username || url.password) return null;
  if (url.origin !== location.origin) return url.href;
  if (raw.includes("#") || (raw.includes("?") && !url.search)) return null;
  const path = url.pathname + url.search;
  if (/^\/gmail\/attachments\/[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/.test(path)) return url.href;
  const route = address(url.href);
  if (!route || route.kind === "table" || (route.kind === "source" && !todo)) return null;
  return route.kind === "memory" ? url.href : path;
}

const bare = /https?:\/\/[^\s<>]+|attachment:[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}|\/(?:(?:[mft]|artifacts|files|mail|memory)\/[^\s<>]+|(?:artifacts|files|todos)(?![\w/]))/gi;
const todoBare = new RegExp(bare.source + "|/[a-z0-9][^\\s<>]*", bare.flags);
function addPlainLinks(parent, value, options) {
  let end = 0;
  for (const match of value.matchAll(options?.nexusHref ? todoBare : bare)) {
    if (match.index && /[\w:/]/.test(value[match.index - 1])) continue;
    let target = match[0].replace(/[.,;:!?'”"’\]}]+$/, "");
    const opens = (target.match(/\(/g) || []).length, closes = (target.match(/\)/g) || []).length;
    for (let extra = closes - opens; extra > 0 && target.endsWith(")"); --extra) target = target.slice(0, -1);
    const file = target.toLowerCase().startsWith("attachment:");
    const href = linkDestination(target, options);
    if (!href) continue;
    const anchor = link(file ? "original file" : target, href);
    if (!href.startsWith("/")) { anchor.target = "_blank"; anchor.rel = "noopener noreferrer"; }
    parent.append(value.slice(end, match.index), anchor);
    end = match.index + target.length;
  }
  parent.append(value.slice(end));
}
export function linkedText(value, options) {
  const p = el("p", undefined, "prose");
  inline(p, literalLinks.parseInline(value, {})[0].children, null, "", options);
  return p;
}

export function parseMessage(text) {
  const lines = text.replace(/\r\n?/g, "\n").split("\n");
  const tokens = markdown.parse(text, {});
  const tables = [];
  for (const [start, token] of tokens.entries()) {
    if (token.type === "table_open") {
      const [first, after] = token.map;
      const block = lines.slice(first, after).join("\n");
      const digest = crypto.subtle.digest("SHA-256", new TextEncoder().encode(block))
        .then(bytes => Array.from(new Uint8Array(bytes), byte => byte.toString(16).padStart(2, "0")).join(""));
      tables.push({ start, lines: `${first + 1}-${after}`, digest });
    } else if (token.type === "table_close") tables.at(-1).end = start + 1;
  }
  return { tokens, tables };
}

export async function resolveTable(text, tables, route) {
  if (route.lines.includes("-")) {
    const table = tables.find(item => item.lines === route.lines);
    return { table: table && await table.digest === route.digest ? table : null, choices: [] };
  }
  const matches = [];
  for (const table of tables) if (await table.digest === route.digest) matches.push(table);
  if (!matches.length) return { table: null, choices: [] };

  const normalized = text.replace(/\r\n?/g, "\n");
  const lines = normalized.split("\n");
  const [first, last] = matches[0].lines.split("-").map(Number);
  const block = "\n" + lines.slice(first - 1, last).join("\n") + "\n";
  const message = "\n" + normalized + "\n";
  if (matches.length === 1 && message.indexOf(block) === message.lastIndexOf(block))
    return { table: matches[0], choices: [] };

  return { table: null, choices: matches.map(table => {
    let previous = Number(table.lines.split("-")[0]) - 2;
    while (previous >= 0 && !lines[previous].trim()) previous--;
    return { lines: table.lines, context: lines[previous]?.trim().slice(0, 80) };
  }) };
}

function inline(parent, tokens, m, prefix, options) {
  const stack = [parent];
  let linkDepth = 0;
  for (const [i, token] of tokens.entries()) {
    const current = stack.at(-1);
    if (token.nesting < 0) {
      if (token.type === "link_close") linkDepth--;
      stack.pop();
      continue;
    }
    if (token.type === "link_open") {
      linkDepth++;
      const raw = token.attrGet("href");
      const slot = /^#source-([1-9][0-9]*)$/.exec(raw);
      const citation = slot && m?.role === "assistant" && Array.isArray(m.sources);
      const href = slot ? null : linkDestination(raw, options);
      const node = href ? link(undefined, href) : el(citation ? "a" : "span");
      if (href && !href.startsWith("/")) { node.target = "_blank"; node.rel = "noopener noreferrer"; }
      current.append(node);
      if (citation) {
        node.dataset.sourceSlot = slot[1];
        node.dataset.readerAnchor = prefix + "-" + i;
        current.append(el("span", " · source unavailable"));
      }
      stack.push(node);
    } else if (token.nesting > 0) {
      const node = el(token.tag);
      current.append(node);
      stack.push(node);
    } else if (token.type === "text" && !linkDepth) addPlainLinks(current, token.content, options);
    else if (token.type === "code_inline") current.append(el("code", token.content));
    else if (token.type === "softbreak" || token.type === "hardbreak") current.append(el("br"));
    else if (token.type === "image") current.append(markdown.renderer.renderInlineAsText(token.children || [], markdown.options, {}));
    else current.append(token.content);
  }
}

export function updateCitations(root, m) {
  for (const anchor of root.querySelectorAll("[data-source-slot]")) {
    const slot = Number(anchor.dataset.sourceSlot);
    const source = m.sources?.find(source => source.slot === slot);
    const available = source?.state === "available";
    if (available) {
      anchor.href = "/m/" + m.id + "/source/" + slot;
      anchor.removeAttribute("tabindex");
      if (source.kind === "nexus") {
        anchor.setAttribute("aria-label", [anchor.textContent, "source " + slot, source.title,
          source.location_label, "open cited source"].filter(Boolean).join(" · "));
      }
    } else {
      anchor.removeAttribute("href");
      anchor.removeAttribute("aria-label");
      anchor.tabIndex = -1;
    }
    anchor.nextElementSibling.hidden = Boolean(available);
  }
}

function sizeTable(box) {
  const scroll = box.firstElementChild, expand = box.lastElementChild;
  if (expand !== scroll) expand.hidden = !expand.hasAttribute("href") || scroll.clientWidth === 0 || scroll.scrollWidth <= scroll.clientWidth;
}
export function showTableControls() {
  document.querySelectorAll(".chat-table").forEach(sizeTable);
}

export function renderMarkdown(m, parsed, selected, keep) {
  const root = el("div", undefined, "chat-markdown");
  const stack = [root];
  const start = selected?.start ?? 0, end = selected?.end ?? parsed.tokens.length;
  let number = 0;
  for (let i = start; i < end; i++) {
    const token = parsed.tokens[i], parent = stack.at(-1);
    if (token.type === "table_open") {
      if (!selected) number++;
      const box = el("div", undefined, "chat-table");
      const scroll = el("div", undefined, "table-scroll"), table = el("table");
      scroll.append(table);
      box.append(scroll);
      if (!selected) {
        const anchor = el("a", "expand table");
        anchor.hidden = true;
        const source = parsed.tables[number - 1];
        // Browser history restores focus within this rendering; copied links use the message source.
        anchor.dataset.readerAnchor = "table-" + number;
        source.digest.then(hash => {
          anchor.href = tablePath(m.id, source.lines, hash);
          if (box.isConnected) keep(() => sizeTable(box));
        });
        box.append(anchor);
      }
      parent.append(box);
      stack.push(table);
    } else if (token.nesting < 0) stack.pop();
    else if (token.nesting > 0) {
      const node = el(token.tag);
      if (token.type === "ordered_list_open" && token.attrGet("start")) node.start = Number(token.attrGet("start"));
      if (token.tag === "th") node.scope = "col";
      parent.append(node);
      stack.push(node);
    } else if (token.type === "inline") inline(parent, token.children, m, "link-" + i);
    else if (token.type === "hr") parent.append(el("hr"));
    else if (token.type === "code_block" || token.type === "fence") {
      const pre = el("pre");
      pre.append(el("code", token.content));
      parent.append(pre);
    } else if (token.type === "html_block") parent.append(el("div", token.content, "literal"));
  }
  updateCitations(root, m);
  return root;
}
