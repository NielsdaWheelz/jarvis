import { el } from "./home-dom.js";

const WAIT = 1000;
const STANDING = 1500;
const ATTENDING = 120000;
const VISIT = 300000;

export const tracked = (message) => message.role === "assistant" && message.source !== "native_progress";

export function instant(at) {
  const fraction = (at.match(/\.(\d+)/)?.[1] || "").padEnd(6, "0");
  return new Date(at).toISOString().slice(0, 19) + fraction;
}

export function precedingArticle(node) {
  let before = node.previousElementSibling;
  while (before && !before.matches("article")) before = before.previousElementSibling;
  return before;
}

export function chatAttention({ chat, list, ledge, sidebarOpen, icon, live, formatTime,
  port, keep, go, disarm, moving, newVisit, jump, earlier, request, recheck, failure }) {
  const [newButton, owedButton, undo] = ledge.querySelectorAll("button");
  const newLabel = newButton.querySelector(".ledge-count");
  const catchword = newButton.querySelector(".ledge-catchword");
  const rule = el("div", undefined, "new-rule");
  rule.id = "chat-rule";
  const caption = el("span", undefined, "rule-caption");
  caption.setAttribute("role", "separator");
  const tab = el("span", "new", "rule-tab");
  const since = el("span", "", "rule-since");
  caption.append(tab, since);
  const clear = el("button", "clear");
  clear.type = "button";
  rule.append(caption, clear);

  const known = new Map(), samples = new Map(), arrivals = new Set();
  let owed = new Set();
  let previous = 0, lastInput = -Infinity, absentSince = null;
  let wasAttending = false, lapsed = true, owedAfter = null, pendingClear = null;
  let focusTarget = null, restoringFocus = false, nextPaint = Infinity;
  let lastAnnouncement = -Infinity, rulePiece = null, awaitingClearCount = false;
  let newTotal = 0, readNumber = 0, newRead = 0, owedRead = 0, clearRead = 0;
  let reportTimer, reporting = null, writes = 0;
  const reports = new Map();

  const articles = () => [...list.querySelectorAll(":scope > article")];
  const range = document.createRange();
  const isPiece = (node) => node.matches('article[data-role="assistant"]:not([data-source="native_progress"])');
  const dayMarker = (piece) => piece.previousElementSibling?.matches(".day-head") ? piece.previousElementSibling : piece;
  const target = (piece) => piece ? { piece, marker: piece === rulePiece ? rule : dayMarker(piece) } : null;
  const freshPieces = () => articles().filter((node) => fresh(node.dataset.messageId));
  const isClearing = (state) => pendingClear && state.order <= pendingClear.order;
  const eligible = (id) => {
    const state = known.get(id);
    return state && state.new !== false && !reports.has(id) && !isClearing(state);
  };
  const fresh = (id) => known.get(id)?.new === true && eligible(id);
  const attending = () => !document.hidden && document.hasFocus() &&
    performance.now() - lastInput < ATTENDING;

  function underRule() {
    if (!rulePiece) return [];
    return freshPieces().filter(piece => piece.dataset.order >= rulePiece.dataset.order);
  }

  function placeRule() {
    if (!rulePiece?.isConnected) return;
    const marker = dayMarker(rulePiece);
    if (rule.nextElementSibling !== marker) list.insertBefore(rule, marker);
  }

  function removeRule() {
    rulePiece = null;
    rule.remove();
  }

  function remember(message) {
    if (!tracked(message)) return;
    if (!known.has(message.id))
      known.set(message.id, { order: instant(message.at) + message.id });
    return known.get(message.id);
  }

  function setTotals(data, number) {
    if (!Number.isSafeInteger(data?.new_total) || data.new_total < 0 ||
        !Number.isSafeInteger(data.owed_total) || data.owed_total < 0)
      throw new Error("incomplete conversation state");
    // A GET issued across a local write cannot tell us whether its count includes
    // that write. Per-message false values can still be merged permanently.
    if (!writes && number > newRead) {
      newRead = number;
      newTotal = data.new_total;
      awaitingClearCount = false;
    }
    if (number > owedRead) {
      owedRead = number;
      if (data.owed) owed = new Set(data.owed);
    }
  }

  async function post(path, body) {
    writes++;
    try {
      const response = await request(path, {
        method: "POST", keepalive: true, signal: AbortSignal.timeout(6000),
        headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
      });
      if (response.status !== 204) throw new Error("could not record shown messages");
      newRead = readNumber;
    } finally {
      writes--;
    }
  }

  function scheduleReport() {
    if (reportTimer === undefined) reportTimer = setTimeout(flush, WAIT);
  }

  async function report(ids) {
    for (const id of ids) reports.set(id, true);
    try {
      await post("/api/shown", { ids });
      let unknown = false;
      for (const id of ids) {
        reports.delete(id);
        const state = known.get(id);
        if (!state) continue;
        if (state.new === undefined) unknown = true;
        if (state.new) newTotal = Math.max(0, newTotal - 1);
        state.new = false;
      }
      if (!reports.size) failure(null, "shown");
      if (unknown) recheck();
    } catch (error) {
      failure(error, "shown");
      if (error.login || error.upgrade) reports.clear();
      else {
        for (const id of ids) if (reports.has(id)) reports.set(id, false);
        if (reports.size) scheduleReport();
      }
    }
  }

  function flush() {
    clearTimeout(reportTimer);
    reportTimer = undefined;
    const ids = [...reports.keys()].filter(id => !reports.get(id));
    if (!ids.length) return reporting;
    const batches = [reporting];
    for (let i = 0; i < ids.length; i += 200) batches.push(report(ids.slice(i, i + 200)));
    const complete = Promise.all(batches).then(() => {
      if (reporting === complete) reporting = null;
      paint();
    });
    reporting = complete;
    return reporting;
  }

  function observe(ids) {
    const observed = ids.filter(eligible);
    if (!observed.length) return false;
    for (const id of observed) {
      reports.set(id, false);
      samples.delete(id);
    }
    scheduleReport();
    return true;
  }

  async function settleClear() {
    const clearing = pendingClear;
    if (!clearing?.timeout) return;
    clearTimeout(clearing.timeout);
    clearing.timeout = null;
    const affected = [...known.values()].filter((state) => state.order <= clearing.order);
    paint();
    try {
      await post("/api/shown/clear", { through: clearing.id });
      if (pendingClear !== clearing) return;
      for (const state of affected) state.new = false;
      clearRead = readNumber;
      awaitingClearCount = true;
      failure(null, "clear");
      recheck(true);
    } catch (error) {
      failure(error, "clear");
    } finally {
      if (pendingClear === clearing) {
        pendingClear = null;
        paint();
      }
    }
  }

  clear.onclick = () => {
    if (pendingClear || !rulePiece) return;
    if (!newCount()) {
      const piece = rulePiece;
      keep(removeRule, true);
      piece.focus({ preventScroll: true });
      paint();
      return;
    }
    const newest = articles().findLast(isPiece);
    const order = newest.dataset.order;
    const count = newCount() - [...known].filter(([id, state]) => state.order > order && fresh(id)).length;
    if (count <= 0) return;
    pendingClear = { id: newest.dataset.messageId, order, count, timeout: setTimeout(settleClear, 5000) };
    paint();
  };
  undo.onclick = () => {
    if (!pendingClear?.timeout) return;
    clearTimeout(pendingClear.timeout);
    pendingClear = null;
    if (clear.isConnected) clear.focus({ preventScroll: true });
    paint();
  };

  function offscreen(nodes) {
    const { top, bottom } = port();
    const above = [], below = [];
    for (const node of nodes) {
      const box = node.getBoundingClientRect();
      if (box.bottom <= top) above.push(node);
      else if (box.top >= bottom) below.push(node);
    }
    return { above, below };
  }

  function outsideNew(pieces) {
    const { above, below } = offscreen(pieces);
    return { above, below, next: below[0] || above.at(-1) };
  }

  newButton.onclick = async () => {
    if (newButton.getAttribute("aria-disabled") === "true") return;
    newButton.focus({ preventScroll: true });
    const { next } = outsideNew(freshPieces());
    if (next) go(target(next));
    else {
      disarm();
      const before = new Set(articles().map((node) => node.dataset.messageId));
      while (await earlier()) {
        const older = freshPieces().findLast(node => !before.has(node.dataset.messageId));
        if (older) {
          go(target(older));
          break;
        }
      }
    }
  };
  owedButton.onclick = () => {
    if (owedButton.getAttribute("aria-disabled") === "true") return;
    const loaded = new Map(articles().map((node) => [node.dataset.messageId, node]));
    const { above, below } = offscreen([...loaded.values()]);
    const outside = new Set([...above, ...below]);
    const candidates = [...owed].filter((id) => !loaded.has(id) || outside.has(loaded.get(id)));
    const next = candidates[(candidates.indexOf(owedAfter) + 1) % candidates.length];
    if (!next) return;
    owedAfter = next;
    if (loaded.has(next)) go(target(loaded.get(next)));
    else jump(next);
  };

  function ledgeAction(control, available, label, empty) {
    control.hidden = !available && document.activeElement !== control;
    const disabled = String(!available);
    if (control.getAttribute("aria-disabled") !== disabled)
      control.setAttribute("aria-disabled", disabled);
    const labelNode = control === newButton ? newLabel : control;
    const text = available ? label : empty;
    if (labelNode.textContent !== text) labelNode.textContent = text;
  }

  function newCount() {
    if (pendingClear || awaitingClearCount) return [...known.keys()].filter(fresh).length;
    let count = newTotal;
    for (const id of reports.keys()) if (known.get(id)?.new) count--;
    return Math.max(0, count);
  }

  function paintCounts(total) {
    const state = total ? "new" : "rest";
    const href = "/static/home/chat-" + state + ".svg";
    if (icon.getAttribute("href") !== href) icon.setAttribute("href", href);
    const count = sidebarOpen.querySelector(".chat-count");
    count.hidden = !total;
    if (count.textContent !== String(total)) count.textContent = total;
    const accessibleName = "open chat" + (total ? ", " + total + " new" : "");
    if (sidebarOpen.getAttribute("aria-label") !== accessibleName)
      sidebarOpen.setAttribute("aria-label", accessibleName);
  }

  function paint() {
    const now = performance.now();
    nextPaint = Infinity;
    const nodes = articles();
    const loadedNew = [];
    for (const node of nodes) {
      if (!isPiece(node)) continue;
      const id = node.dataset.messageId;
      node.querySelector(".owed-label").hidden = !owed.has(id);
      if (eligible(id) && !samples.has(id))
        samples.set(id, { first: 0, last: 0, focus: 0, visible: [] });
      const state = known.get(id);
      const current = fresh(id);
      const marked = current && (state.unwatched || now >= state.since + STANDING);
      node.classList.toggle("new", marked);
      node.querySelector(".new-prefix").hidden = !marked;
      if (current) {
        loadedNew.push(node);
        if (!marked) nextPaint = Math.min(nextPaint, state.since + STANDING);
      }
    }

    if (rulePiece) {
      const pieces = underRule();
      const before = precedingArticle(rulePiece);
      const time = before ? "since " + formatTime(before.dataset.at) : "";
      const name = [pieces.length || "none", "new", time].filter(Boolean).join(" ");
      const wet = pieces.some(piece => known.get(piece.dataset.messageId).unwatched);
      rule.classList.toggle("wet", wet);
      if (caption.getAttribute("aria-label") !== name) caption.setAttribute("aria-label", name);
      if (since.textContent !== time) since.textContent = time;
      clear.setAttribute("aria-disabled", String(Boolean(pendingClear)));
    }

    paintCounts(newTotal);
    if (!moving()) {
      const { above, below, next } = outsideNew(loadedNew);
      const marked = [...above, ...below].filter(node => node.classList.contains("new")).length;
      const count = marked + Math.max(0, newCount() - loadedNew.length);
      const text = next?.querySelector(".chat-markdown")?.textContent ?? "";
      const words = [...text.trim().replace(/\s+/g, " ")].slice(0, 90).join("");
      ledgeAction(newButton, count > 0 && !pendingClear, count + " new", "no new messages off screen");
      if (catchword.textContent !== words) catchword.textContent = words;
      catchword.hidden = !words || Boolean(pendingClear);
      const owedLabel = owed.size + (owed.size === 1 ? " needs a reply" : " need a reply");
      ledgeAction(owedButton, owed.size > 0, owedLabel, "nothing needs a reply");
      ledgeAction(undo, Boolean(pendingClear?.timeout), pendingClear?.count + " cleared · undo", "undo unavailable");
      const hidden = newButton.hidden && owedButton.hidden && undo.hidden;
      if (ledge.hidden !== hidden) keep(() => { ledge.hidden = hidden; }, true);
    }

    if (arrivals.size && now - lastAnnouncement >= 10000 && !document.hidden) {
      const needed = [...arrivals].filter((id) => owed.has(id)).length;
      live.textContent = arrivals.size + " new from jarvis" +
        (needed ? ", " + needed + (needed === 1 ? " needs a reply" : " need a reply") : "");
      arrivals.clear();
      lastAnnouncement = now;
    } else if (arrivals.size && !document.hidden)
      nextPaint = Math.min(nextPaint, lastAnnouncement + 10000);
  }

  // Measure rendered lines. A container can span many screens, and flex order
  // can put an earlier child below a later one.
  function edgeLine(block, edge) {
    const parts = document.createNodeIterator(block, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
    let line;
    for (let part = parts.nextNode(); part; part = parts.nextNode()) {
      if (part.nodeType !== Node.TEXT_NODE && part.nodeName !== "HR") continue;
      range.selectNode(part);
      for (const rect of range.getClientRects()) {
        if (!rect.width || !rect.height) continue;
        if (!line || (edge === "first" ? rect.top < line.top : rect.bottom > line.bottom)) line = rect;
      }
    }
    return line || block.getBoundingClientRect();
  }

  function endpoints(node, viewport) {
    const reader = node.reader;
    const body = document.createTreeWalker(reader, NodeFilter.SHOW_TEXT);
    let firstLine;
    for (let text = body.nextNode(); text && !firstLine; text = body.nextNode()) {
      if (!text.textContent.trim() || text.parentElement.closest('[aria-hidden="true"]')) continue;
      range.selectNodeContents(text);
      firstLine = [...range.getClientRects()].find((rect) => rect.height && rect.width);
    }
    if (!firstLine) {
      const first = reader.querySelector(':scope > :not([aria-hidden="true"])') || node.controls?.firstElementChild;
      firstLine = first ? edgeLine(first, "first") : node.querySelector(".stamp").getBoundingClientRect();
    }
    let end = node.controls?.lastElementChild || reader.lastElementChild;
    if (end?.getAttribute("aria-hidden") === "true") end = end.previousElementSibling;
    const lastLine = end ? edgeLine(end, "last") : firstLine;
    return [firstLine, lastLine].map((line) =>
      line.height > 0 && line.top >= viewport.top && line.bottom <= viewport.bottom);
  }

  function loseAttendance(now = performance.now()) {
    lapsed = true;
    if (!wasAttending) return;
    absentSince = Math.min(now, lastInput + ATTENDING);
    wasAttending = false;
    previous = 0;
    for (const state of samples.values()) {
      state.visible = [];
      state.focus = 0;
    }
  }

  function updateAttendance(now = performance.now()) {
    const active = attending();
    if (!active && wasAttending) loseAttendance(now);
    else if (active && absentSince !== null) {
      if (now - absentSince >= VISIT) {
        samples.clear();
        newVisit();
        nextPaint = now;
      }
      absentSince = null;
    }
    wasAttending = active;
    return active;
  }

  // Both observations must bracket the interval. Discard dropped frames and elapsed
  // time across a layout or visibility change.
  function sample() {
    const now = performance.now();
    const previouslyAttending = wasAttending;
    const active = updateAttendance(now);
    const elapsed = active && previouslyAttending && now - previous <= 250 ? now - previous : 0;
    previous = now;
    if (moving()) {
      previous = 0;
      return false;
    }
    if (!samples.size) return false;
    if (!active || !chat.clientHeight) {
      for (const state of samples.values()) {
        state.visible = [];
        state.focus = 0;
      }
      return false;
    }
    const bounds = port();
    const ready = [];
    for (const node of articles()) {
      const id = node.dataset.messageId;
      const state = samples.get(id);
      if (!state) continue;
      if (!eligible(id)) {
        state.visible = [];
        state.focus = 0;
        continue;
      }
      const box = node.getBoundingClientRect();
      const [first, last] = box.bottom > bounds.top && box.top < bounds.bottom
        ? endpoints(node, bounds) : [false, false];
      const focus = focusTarget === document.activeElement && node.contains(focusTarget);
      if (first && state.visible[0]) state.first += elapsed;
      if (last && state.visible[1]) state.last += elapsed;
      if (focus && state.visible[2] && elapsed) state.focus += elapsed;
      else state.focus = 0;
      state.visible = [first, last, focus];
      if ((state.first >= WAIT && state.last >= WAIT) || state.focus >= WAIT) ready.push(id);
    }
    return observe(ready);
  }

  function update() {
    sample();
    paint();
  }
  setInterval(() => {
    if (document.hidden) return;
    if (sample() || performance.now() >= nextPaint) paint();
  }, 100);
  const input = (event) => {
    if (!event.isTrusted) return;
    const now = performance.now();
    if (wasAttending && now - lastInput >= ATTENDING) sample();
    lastInput = now;
    if (sample()) paint();
  };
  for (const event of ["pointerdown", "pointermove", "keydown", "wheel", "touchstart"])
    document.addEventListener(event, input, { capture:true, passive:true });
  window.addEventListener("focus", update);
  window.addEventListener("blur", () => { loseAttendance(); paint(); });
  const leave = () => {
    settleClear();
    flush();
  };
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      loseAttendance();
      leave();
    }
    update();
  });
  window.addEventListener("pagehide", () => {
    loseAttendance();
    leave();
  });
  ledge.addEventListener("focusout", () => queueMicrotask(paint));
  chat.addEventListener("scroll", update, { passive:true });
  const resize = () => {
    for (const state of samples.values()) state.visible = [];
    update();
  };
  new ResizeObserver(resize).observe(chat);
  window.visualViewport?.addEventListener("resize", resize);
  chat.addEventListener("focusin", (event) => {
    if (!restoringFocus) focusTarget = event.target;
    update();
  });
  chat.addEventListener("focusout", (event) => {
    const article = focusTarget?.closest("article");
    const state = samples.get(article?.dataset.messageId);
    if (state && !restoringFocus && !article.contains(event.relatedTarget)) {
      state.focus = 0;
      state.visible[2] = false;
    }
  });
  list.addEventListener("click", (event) => {
    if (!event.isTrusted || !attending()) return;
    const article = event.target.closest("a, button")?.closest("article[data-message-id]");
    if (!article) return;
    observe([article.dataset.messageId]);
    paint();
  }, true);
  return {
    attending,
    fresh,
    head() {
      const { top } = port();
      return target(freshPieces().find(piece => piece.getBoundingClientRect().bottom > top));
    },
    first() { return target(freshPieces()[0]); },
    arrived(ids, follows) {
      const active = updateAttendance();
      const { top, bottom } = port();
      const unwatched = lapsed || !active || !follows || bottom <= top;
      lapsed = !active;
      const pieces = ids.filter(fresh);
      if (!unwatched || !pieces.length) return;
      for (const id of pieces) known.get(id).unwatched = true;
      if (underRule().some(piece => !pieces.includes(piece.dataset.messageId))) return;
      const box = rule.getBoundingClientRect();
      if (rulePiece && active && box.bottom > top && box.top < bottom) return;
      rulePiece = document.getElementById("msg-" + pieces[0]);
      placeRule();
    },
    opened() {
      const pieces = freshPieces();
      for (const piece of pieces) known.get(piece.dataset.messageId).unwatched = true;
      lapsed = !updateAttendance();
      if (!pieces.length) return;
      rulePiece = pieces[0];
      placeRule();
    },
    crossed: removeRule,
    placeRule,
    update,
    flush,
    reading() { return ++readNumber; },
    totals(data, number) {
      setTotals(data, number);
      paintCounts(newTotal);
    },
    page(data, number, loadedOnly = false) {
      setTotals(data, number);
      const freshIds = new Set(data.new);
      for (const message of data.items) {
        if (loadedOnly && !document.getElementById("msg-" + message.id)) continue;
        const state = remember(message);
        if (!state || state.new === false ||
            state.new && writes && (reports.has(message.id) || isClearing(state))) continue;
        const current = freshIds.has(message.id);
        // An earlier read can describe a newly loaded row as new before the clear.
        if (current && number <= clearRead) continue;
        state.new = current;
        if (current) state.since ??= performance.now();
        else samples.delete(message.id);
      }
    },
    olderStale(total) {
      return total < articles().filter((node) => known.get(node.dataset.messageId)?.new).length;
    },
    beforeLayoutChange(removed = []) {
      for (const id of removed) {
        for (const entries of [known, owed, samples, reports, arrivals]) entries.delete(id);
        if (rulePiece?.dataset.messageId === id) removeRule();
        if (pendingClear?.id === id) {
          clearTimeout(pendingClear.timeout);
          pendingClear = null;
        }
      }
      for (const state of samples.values()) state.visible = [];
    },
    remember,
    announce(ids) { for (const id of ids) if (fresh(id)) arrivals.add(id); },
    clearProjection() {
      clearTimeout(pendingClear?.timeout);
      clearTimeout(reportTimer);
      reportTimer = undefined;
      pendingClear = null;
      reports.clear();
      known.clear();
      owed.clear();
      newTotal = 0;
      awaitingClearCount = false;
      samples.clear();
      arrivals.clear();
      removeRule();
      live.textContent = "";
      paint();
    },
    render(node, message) {
      node.dataset.messageId = message.id;
      if (!tracked(message)) return;
      const stamp = node.querySelector(".stamp");
      const label = el("span", "needs a reply", "owed-label");
      label.hidden = !owed.has(message.id);
      stamp.firstElementChild.after(label);
      node.tabIndex = -1;
      const prefix = el("span", "new", "sr-only new-prefix");
      prefix.hidden = true;
      node.prepend(prefix);
    },
    restoreFocus(control, previousFocus) {
      if (!control) return;
      restoringFocus = true;
      control.focus({ preventScroll:true });
      restoringFocus = false;
      if (focusTarget === previousFocus) focusTarget = control;
    },
    sent() {
      if (!attending() || !chat.clientHeight) return;
      const bounds = port();
      observe(articles().filter((node) => {
        const box = node.getBoundingClientRect();
        return eligible(node.dataset.messageId) && box.top >= bounds.top && box.bottom <= bounds.bottom;
      }).map((node) => node.dataset.messageId));
      paint();
    },
  };
}
