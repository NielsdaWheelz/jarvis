import { button, el, link } from "./home-dom.js";
import { linkDestination, linkedText } from "./chat-reader.js";

const shortWeekday = new Intl.DateTimeFormat("en-GB", { weekday: "short", timeZone: "UTC" });
const shortMonth = new Intl.DateTimeFormat("en-US", { month: "short", timeZone: "UTC" });
const spokenDate = new Intl.DateTimeFormat("en-GB", {
  weekday: "long", day: "numeric", month: "long", timeZone: "UTC",
});
const svgNamespace = "http://www.w3.org/2000/svg";
const commandsKey = "jarvis-habit-checks";

function svgNode(tag, attributes) {
  const node = document.createElementNS(svgNamespace, tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  return node;
}

function workSign(item) {
  const svg = svgNode("svg", {
    class: "work-sign", viewBox: "0 0 24 24", "aria-hidden": "true",
    fill: "none", stroke: "currentColor", "stroke-width": 1.5, "stroke-linecap": "round",
  });
  if (item.kind === "habit") {
    const kept = item.date && item.checked;
    if (!item.date) svg.classList.add("work-sign-unknown");
    if (kept) svg.classList.add("work-sign-kept");
    svg.append(svgNode("path", kept
      ? { d: "M12 3.25 20.75 12 12 20.75 3.25 12Z", fill: "currentColor", stroke: "none" }
      : { d: "M12 4.25 19.75 12 12 19.75 4.25 12Z" }));
    return svg;
  }
  const state = item.state;
  if (state === "done") {
    svg.append(svgNode("circle", { cx: 12, cy: 12, r: 7.75, fill: "currentColor", stroke: "none" }),
      svgNode("path", { d: "M8.75 12.25l2.25 2.25 4.25-4.25", class: "work-sign-tick" }));
    return svg;
  }
  const ring = svgNode("circle", { cx: 12, cy: 12, r: 6.5, ...(state === "backlog" && {
    "stroke-dasharray": "6.4 3.81", "stroke-dashoffset": 3.2, "stroke-linecap": "butt",
  }) });
  svg.append(ring);
  if (state === "doing_now") svg.append(svgNode("path", {
    d: "M12 5.5a6.5 6.5 0 0 0 0 13z", fill: "currentColor", stroke: "none",
  }));
  if (state === "blocked") svg.append(svgNode("path", { d: "M9 12h6" }));
  if (state === "cancelled") svg.append(svgNode("path", { d: "M8.4 15.6l7.2-7.2" }));
  return svg;
}

function deadline(date, today, state) {
  if (!date || !today) return { text: "", tone: "", spoken: "" };
  const time = new Date(date), days = (time - Date.parse(today)) / 86_400_000;
  const year = date.slice(0, 4) === today.slice(0, 4) ? "" : " " + time.getUTCFullYear();
  const spoken = "due " + spokenDate.format(time).toLowerCase() + year;
  if (state === "done" || state === "cancelled") return { text: "", tone: "", spoken };
  if (days < 0) return { text: `${-days}d late`, tone: "late", spoken };
  if (days === 0) return { text: "today", tone: "today", spoken };
  if (days === 1) return { text: "tomorrow", tone: "", spoken };
  if (days <= 6) return { text: shortWeekday.format(time).toLowerCase(), tone: "", spoken };
  return { text: time.getUTCDate() + " " + shortMonth.format(time).toLowerCase() + year, tone: "", spoken };
}

export function todoEntry(id) {
  return { canvasSelection: "/todos", todoTarget: id, openTodos: { [id]: [] } };
}

export function bindTodos({ $, read, request, changeState, time, refresh, generation, reading }) {
  let overviewPage = null, overviewVersion = "", restoreOverview = false, revealTodo = null, settled = 0;
  const todoRows = new Map();
  const pending = new Map(JSON.parse(sessionStorage.getItem(commandsKey) || "[]"));
  const inFlight = new Set(), restored = new Set(pending.keys());

  function enter(restore, reveal) {
    restoreOverview = restore;
    revealTodo = reveal ? { id: reveal, index: "pending" } : null;
  }

  async function show() {
    const ver = generation(), before = settled;
    renderOverview();
    const response = await request("/api/todos?all=true", { allowServerError: true });
    const page = await response.json();
    if (ver !== generation() || before !== settled) return;
    if (response.status === 503) {
      failed(false, page.detail);
      refreshOpen(false);
      return;
    }
    if (!response.ok) throw new Error("couldn’t read work");
    const active = new Set(page?.items?.map((item) => item.id));
    if (!page || page.offset !== 0 || page.items.length !== page.total || active.size !== page.total)
      throw new Error("incomplete todo list");
    overviewPage = page;
    const checked = "last read " + time(page.as_of, page.timezone).toLowerCase();
    if ($("checked").textContent !== checked) $("checked").textContent = checked;
    const open = { ...history.state.openTodos };
    for (const id of Object.keys(open))
      if (id !== history.state.todoTarget && !active.has(id)) delete open[id];
    if (Object.keys(open).length !== Object.keys(history.state.openTodos || {}).length)
      changeState({ openTodos: open });
    if (page.stale) failed(false, page.unavailable_reason);
    else {
      if (revealTodo) revealTodo.index = "read";
      $("todo-error").hidden = true;
    }
    renderOverview();
    refreshOpen(false);
    for (const id of restored) {
      restored.delete(id);
      const command = pending.get(id);
      if (command) void submitGesture(id, command);
    }
  }

  function failed(login, code) {
    if (login) {
      overviewPage = null;
      overviewVersion = "";
      todoRows.clear();
    }
    const node = $("todo-error");
    const message = login ? "sign in to see your todos and habits. " :
      code === "nexus_work_access_denied" ? "jarvis has lost access to work in nexus. " : "couldn’t refresh work from nexus. ";
    if (node.hidden || node.firstChild?.textContent !== message) {
      node.replaceChildren(
        message,
        button(
          login ? "sign in" : "retry",
          login ? () => location.reload() : refresh,
        ),
      );
    }
    node.hidden = false;
    if (!login && revealTodo) {
      revealTodo.index = "unavailable";
      finishLayout(false);
    }
  }

  async function submitGesture(id, command) {
    if (inFlight.has(id)) return;
    const status = $("todo-action-status");
    const row = todoRows.get(id);
    pending.set(id, command);
    sessionStorage.setItem(commandsKey, JSON.stringify([...pending]));
    inFlight.add(id);
    status.replaceChildren();
    if (row) renderRow(row, true);
    try {
      const response = await request("/api/todos/" + id + "/commands", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(command), allowServerError: true,
      });
      if (!response.ok) {
        if (response.status === 503 && (await response.json()).detail === "nexus_work_access_denied")
          throw Object.assign(new Error("work access denied"), { accessDenied: true });
        if (![404, 409, 422].includes(response.status)) throw new Error("work unavailable");
        status.textContent = response.status === 404 ? "this item is no longer available." :
          response.status === 409 ? "the item changed. check its current state." : "nexus refused this change.";
      } else {
        const result = await response.json();
        if (result.command_id !== command.command_id || result.id !== id || result.operation !== "set_check")
          throw new Error("unknown work receipt");
        for (const item of [row?.item, row?.record?.record]) {
          if (item?.date === command.date) item.checked = command.checked;
        }
        status.textContent = command.checked ? "checked." : "check cleared.";
      }
      pending.delete(id);
      sessionStorage.setItem(commandsKey, JSON.stringify([...pending]));
      settled++;
      if (row) {
        delete row.checked;
        delete row.reading;
      }
      refresh();
    } catch (error) {
      if (!error.login && !error.upgrade) {
        const retry = button("retry", () => void submitGesture(id, command));
        status.replaceChildren(error.accessDenied ? "jarvis has lost access to work in nexus. " : "change unconfirmed. ", retry);
      }
    } finally {
      inFlight.delete(id);
      if (row && todoRows.get(id) === row) renderRow(row, true);
    }
  }

  function checkHabit(row, item) {
    const saved = pending.get(row.id);
    if (saved) return submitGesture(row.id, saved);
    const timezone = row.item ? overviewPage?.timezone : row.record?.timezone;
    if (!timezone) return;
    const today = new Intl.DateTimeFormat("en-CA", {
      timeZone: timezone, year: "numeric", month: "2-digit", day: "2-digit",
    }).format(new Date());
    if (today !== item.date) {
      $("todo-action-status").textContent = "the nexus day changed. try again after refresh.";
      refresh();
      return;
    }
    return submitGesture(row.id, { command_id: crypto.randomUUID(), operation: "set_check", date: item.date, checked: !item.checked });
  }

  function overviewPosition(origin = document.activeElement) {
    const rows = [...$("todo-list").querySelectorAll(".todo-row")];
    const top = $("canvas").getBoundingClientRect().top;
    const first = rows.find((node) => node.getBoundingClientRect().bottom > top);
    const focused = origin?.closest?.(".todo-row");
    const body = first?.querySelector(".todo-body:not([hidden])");
    const visibleLink = body && body.getBoundingClientRect().top <= top
      ? [...body.querySelectorAll("a[href]")].find(a => a.getBoundingClientRect().bottom > top) : null;
    return {
      scroll: $("canvas").scrollTop,
      anchor: first?.dataset.id,
      bodyLink: visibleLink?.getAttribute("href"),
      linkInset: visibleLink && visibleLink.getBoundingClientRect().top - top,
      inset: first ? first.getBoundingClientRect().top - top : 0,
      focus: focused?.dataset.id,
      control: focused && (origin.getAttribute("href") || origin.dataset.control),
      order: rows.map((node) => node.dataset.id),
    };
  }
  function remember(origin) {
    if (reading() && !restoreOverview)
      changeState({ position: overviewPosition(origin instanceof Element ? origin : document.activeElement) });
  }
  $("canvas").addEventListener("scrollend", remember);
  $("todo-list").addEventListener("focusin", (event) => remember(event.target));
  for (const type of ["pointerdown", "wheel", "keydown"])
    document.addEventListener(type, () => { restoreOverview = false; }, { passive: true });

  function restorePosition(position) {
    const closest = (id) => {
      if (!id) return null;
      if (todoRows.has(id)) return todoRows.get(id);
      const i = position.order.indexOf(id);
      for (let n = 1; n < position.order.length; n++) {
        const neighbor = todoRows.get(position.order[i + n]) || todoRows.get(position.order[i - n]);
        if (neighbor) return neighbor;
      }
      return null;
    };
    const anchor = closest(position.anchor);
    if (anchor && (position.scroll > 0 || position.anchor === history.state.todoTarget)) {
      const bodyLink = position.bodyLink && anchor.id === position.anchor && !anchor.body.hidden
        ? [...anchor.body.querySelectorAll("a[href]")].find((a) => a.getAttribute("href") === position.bodyLink)
        : null;
      const element = bodyLink || anchor.node;
      const inset = bodyLink ? position.linkInset : position.inset;
      $("canvas").scrollTop += element.getBoundingClientRect().top - $("canvas").getBoundingClientRect().top - inset;
    } else $("canvas").scrollTop = position.scroll;
    if (position.focus) {
      const row = closest(position.focus);
      let control = row ? (row.summary.hidden ? row.node : row.summary) : $("todos").querySelector("h1");
      if (row?.id === position.focus && position.control)
        control = [...row.node.querySelectorAll("a,button")].find((element) =>
          !element.closest("[hidden]") && (element.getAttribute("href") === position.control || element.dataset.control === position.control)
        ) || control;
      if (control !== document.activeElement) control.focus({ preventScroll: true });
    }
  }

  function makeRow(id) {
    const node = el("div", undefined, "todo-row");
    node.dataset.id = node.dataset.key = id;
    node.tabIndex = -1;
    const body = el("div", undefined, "todo-body");
    body.id = "todo-body-" + id;
    const summary = button("", () => {
      const open = { ...history.state.openTodos };
      if (Object.hasOwn(open, id)) delete open[id];
      else open[id] = [];
      delete row.reading;
      changeState({ openTodos: open });
      summary.focus({ preventScroll: true });
      renderRow(row, true);
      if (Object.hasOwn(open, id)) {
        readRecord(row, true);
      }
      remember();
    });
    summary.className = "todo-summary";
    summary.dataset.control = "title";
    summary.setAttribute("aria-controls", body.id);
    const tail = el("small");
    tail.setAttribute("aria-hidden", "true");
    summary.append(el("span"), tail);
    const sign = el("span", undefined, "todo-sign");
    sign.setAttribute("aria-hidden", "true");
    const quick = button("", () => {
      const item = row.item || row.record?.record;
      if (item?.kind === "habit" && item.date) void checkHabit(row, item);
    });
    quick.className = "todo-quick";
    quick.dataset.control = "quick";
    const nexus = link("", "#", "todo-nexus");
    nexus.target = "_blank";
    nexus.rel = "noopener noreferrer";
    const mark = svgNode("svg", { viewBox: "0 0 64 64", "aria-hidden": "true" });
    for (const [x, y] of [[32, 22], [22, 40], [42, 40]]) {
      mark.append(svgNode("circle", { cx: x, cy: y, r: 8.5 }));
    }
    nexus.append(mark);
    const head = el("div", undefined, "todo-head");
    head.append(sign, quick, summary, nexus);
    node.append(head, body);
    const row = { id, node, head, summary, tail, body, sign, quick, nexus };
    return row;
  }

  function renderRow(row, preservePosition = false) {
    const record = row.record?.record;
    const expanded = Object.hasOwn(history.state.openTodos || {}, row.id);
    const summary = row.item || record;
    const kind = summary?.kind || "todo";
    const title = summary?.title || kind;
    const habit = kind === "habit";
    const busy = inFlight.has(row.id);
    const retry = pending.has(row.id);
    const state = summary?.state;
    const today = row.item ? overviewPage?.today : row.record?.today;
    const { text, tone, spoken } = deadline(summary?.due_date, today, state);
    const missing = row.record === null;
    const showBody = expanded || missing;
    const timezone = row.record?.timezone || overviewPage?.timezone || "UTC";
    const wake = showBody && record?.wake_at && (
      (Date.parse(record.wake_at) <= Date.parse(row.record.as_of) ? "scheduled wake was due " : "next scheduled wake ") +
      time(record.wake_at, row.record.timezone).toLowerCase()
    );
    const summaryVersion = JSON.stringify([title, text, tone, spoken, expanded, missing, summary?.nexus_href,
      state, habit, summary?.checked, summary?.date, busy, retry]);
    const bodyVersion = showBody && JSON.stringify([missing, record, wake, timezone, row.error]);
    const paintBody = showBody && row.bodyVersion !== bodyVersion;
    if (row.summaryVersion === summaryVersion && !paintBody) {
      if (preservePosition && (restoreOverview || revealTodo)) finishLayout(currentPosition());
      return;
    }
    const position = preservePosition && currentPosition();
    if (row.summaryVersion !== summaryVersion) {
      row.summaryVersion = summaryVersion;
      if (row.summary.firstChild.textContent !== title) row.summary.firstChild.textContent = title;
      row.summary.dataset.state = state || "";
      row.tail.textContent = text;
      row.tail.hidden = !text;
      row.tail.dataset.tone = tone;
      row.head.hidden = missing;
      row.summary.hidden = missing;
      row.summary.setAttribute("aria-expanded", String(expanded));
      row.summary.setAttribute("aria-label", [title, state?.replaceAll("_", " "), spoken].filter(Boolean).join(", "));
      row.body.hidden = !expanded && !missing;
      row.quick.hidden = !(habit && summary.date);
      row.sign.hidden = !summary || !row.quick.hidden;
      if (summary) (row.quick.hidden ? row.sign : row.quick).replaceChildren(workSign(summary));
      if (!row.quick.hidden) {
        row.quick.setAttribute("aria-disabled", String(busy));
        row.quick.setAttribute("aria-label", (retry ? "retry change to " : summary.checked ? "clear today's check for " : "check today for ") + title);
        row.quick.setAttribute("aria-pressed", String(Boolean(summary.checked)));
      }
      row.nexus.hidden = !summary?.nexus_href;
      if (summary?.nexus_href) row.nexus.href = summary.nexus_href;
      row.nexus.setAttribute("aria-label", "open " + title + " in nexus");
      row.nexus.title = "open in nexus";
    }
    if (paintBody) {
      row.bodyVersion = bodyVersion;
      renderBody(row, record, wake, timezone);
    }
    if (preservePosition) finishLayout(position);
  }

  function renderBody(row, item, wake, timezone) {
    const body = row.body;
    body.replaceChildren();
    if (row.record === null) {
      body.append(linkedText("this item is no longer available."));
    }
    if (item) {
      const options = { todo: true, nexusHref: item.nexus_href };
      const content = item.content || "";
      const firstLine = content.split("\n", 1)[0];
      const repeatsTitle = firstLine === item.title && !linkedText(firstLine, options).querySelector("a");
      const writing = repeatsTitle ? content.slice(firstLine.length + 1) : content;
      if (writing) body.append(linkedText(writing, options));
      if (wake) body.append(el("p", wake));
      body.append(link("link to this " + item.kind, "/t/" + row.id));
      if (item.completed_on) body.append(el("p", "completed · " + item.completed_on));
      const seen = new Set([...body.querySelectorAll("a")].map(a => a.href));
      const list = el("ul", undefined, "todo-links");
      for (const target of item.links || []) {
        const href = linkDestination(target.href, options);
        if (!href) continue;
        const anchor = link(target.label, href);
        if (seen.has(anchor.href)) continue;
        seen.add(anchor.href);
        if (!href.startsWith("/")) { anchor.target = "_blank"; anchor.rel = "noopener noreferrer"; }
        const li = el("li");
        li.append(anchor);
        list.append(li);
      }
      if (list.children.length) body.append(list);
    }
    if (row.error) {
      const login = row.error === "login";
      const status = el("p");
      const retry = button(login ? "sign in" : "retry", login
        ? () => location.reload() : () => readRecord(row, true));
      retry.dataset.control = "retry-record";
      status.append(login ? "sign in to open this item. " :
        item ? "couldn’t refresh this item. showing the last read. " : "couldn’t open this item. ", retry);
      body.append(status);
    }
    if (row.record === undefined && !row.error) body.prepend(el("p", "loading…"));
  }

  function renderOverview() {
    const page = overviewPage;
    const target = history.state.todoTarget;
    const list = $("todo-list");
    const items = page?.items || [];
    const waitingOpen = history.state.waitingOpen ?? items.some(item => item.id === target && item.section === "waiting");
    const version = JSON.stringify([generation(), target, page?.items, page?.today, page?.timezone, page?.waiting, waitingOpen]);
    if (overviewVersion === version && !restoreOverview && !revealTodo) return;
    overviewVersion = version;
    const position = currentPosition();
    const existing = new Map([...list.children].map((node) => [node.dataset.key, node]));
    const children = [];
    const ids = new Set();
    const addRow = (id, item) => {
      let row = todoRows.get(id);
      if (!row) todoRows.set(id, row = makeRow(id));
      row.item = item;
      ids.add(id);
      children.push(row.node);
      renderRow(row);
    };
    if (target && !items.some(item => item.id === target)) addRow(target);
    for (const item of items) if (item.section !== "waiting") addRow(item.id, item);
    if (page && (page.waiting.backlog || page.waiting.blocked)) {
      const waiting = existing.get("waiting") || button("", () => {
        changeState({ waitingOpen: waiting.getAttribute("aria-expanded") !== "true" });
        renderOverview();
      });
      waiting.className = "todo-waiting";
      waiting.dataset.key = "waiting";
      waiting.setAttribute("aria-expanded", String(waitingOpen));
      const { backlog, blocked } = page.waiting;
      waiting.textContent = [
        backlog && backlog + " in backlog", blocked && blocked + " blocked",
      ].filter(Boolean).join(" · ");
      children.push(waiting);
      if (waitingOpen) {
        for (const item of items) if (item.section === "waiting") addRow(item.id, item);
      }
    }
    for (const id of todoRows.keys()) if (!ids.has(id)) todoRows.delete(id);
    for (let i = 0; i < children.length; i++)
      if (list.children[i] !== children[i]) list.insertBefore(children[i], list.children[i] || null);
    while (list.children.length > children.length) list.lastChild.remove();
    $("todo-empty").hidden = !page || items.length !== 0;
    finishLayout(position);
  }

  function currentPosition() {
    return reading() && (restoreOverview ? history.state.position : overviewPosition());
  }
  function finishLayout(position) {
    const page = overviewPage;
    const open = history.state.openTodos || {};
    const row = todoRows.get(revealTodo?.id);
    if (row && reading() && (revealTodo.index === "read" ||
      revealTodo.index === "unavailable" && !row.item && row.checked === generation() && !row.reading)) {
      const title = row.summary.hidden ? row.node : row.summary;
      title.scrollIntoView({ block: "nearest" });
      title.focus({ preventScroll: true });
      changeState({ targetRevealed: true });
      revealTodo = null;
      remember();
    } else if (position && (page || todoRows.has(position.anchor))) {
      restorePosition(position);
      if (restoreOverview && page && Object.keys(open).every((id) => {
        const row = todoRows.get(id);
        return !row || row.record !== undefined || row.error;
      })) {
        restoreOverview = false;
      }
    }
  }

  function refreshOpen(force = true) {
    const open = history.state.openTodos || {};
    for (const [id, row] of todoRows) {
      if (Object.hasOwn(open, id)) {
        readRecord(row, force);
      } else if (id === history.state.todoTarget && !overviewPage?.items.some((item) => item.id === id)) {
        // The active index cannot refresh the summary of an addressed, inactive todo.
        readRecord(row, force);
      }
    }
  }

  async function readRecord(row, force) {
    const ver = generation();
    const key = ver;
    if (row.reading?.key === key || (!force && row.checked === key)) return;
    const request = { key };
    row.reading = request;
    row.checked = key;
    const current = () => ver === generation() && row.reading === request && todoRows.get(row.id) === row;
    const path = "/api/todos/" + row.id;
    try {
      const data = await read(path);
      if (!current()) return;
      if (data) {
        const item = data.record;
        // Each first continuation binds its own revision. Reuse complete sections on a poll.
        for (const [field, next, query] of [["content", "next_text_cursor", "text_cursor"], ["links", "next_links_cursor", "links_cursor"]]) {
          let cursor = item[next];
          if (!cursor) continue;
          if (row.record?.record[next] === cursor) {
            item[field] = row.record.record[field];
            continue;
          }
          const seen = new Set();
          while (cursor) {
            if (seen.has(cursor)) throw new Error("work continuation repeated");
            seen.add(cursor);
            const page = await read(path + "?" + query + "=" + encodeURIComponent(cursor));
            if (!current()) return;
            if (!page || page.record.id !== item.id) throw new Error("invalid work continuation");
            item[field] = item[field].concat(page.record[field]);
            cursor = page.record[next];
          }
        }
      }
      row.record = data;
      delete row.error;
    } catch (error) {
      if (!current()) return;
      row.error = error.login ? "login" : "failed";
    } finally {
      if (current()) {
        delete row.reading;
        renderRow(row, true);
      }
    }
  }

  return { enter, remember, show, refreshOpen, failed };
}
