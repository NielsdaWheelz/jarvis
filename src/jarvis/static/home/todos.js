import { button, el, link } from "./home-dom.js";
import { linkedText } from "./chat-reader.js";

const civilDate = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
const commandsKey = "jarvis-work-commands";

export function todoEntry(id) {
  return { canvasSelection: "/todos", todoTarget: id, openTodos: { [id]: [] } };
}

export function bindTodos({ $, read, request, changeState, discuss, objectPath, time, refresh, generation, reading }) {
  let overviewPage = null, overviewVersion = "", restoreOverview = false, revealTodo = null, settled = 0;
  const todoRows = new Map();
  const pending = new Map(JSON.parse(sessionStorage.getItem(commandsKey) || "[]"));
  const inFlight = new Set(), restored = new Set(pending.keys());

  function enter(restore, reveal) {
    restoreOverview = restore;
    revealTodo = reveal;
  }

  async function show() {
    const ver = generation(), before = settled;
    renderOverview();
    const response = await request("/api/todos?all=true", { allowServerError: true });
    const page = await response.json();
    if (ver !== generation() || before !== settled) return;
    if (response.status === 503) {
      failed(false, page.detail);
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
    else $("todo-error").hidden = true;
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
  }

  async function submitGesture(id, command) {
    if (inFlight.has(id)) return;
    const status = $("todo-action-status");
    const row = todoRows.get(id);
    pending.set(id, command);
    sessionStorage.setItem(commandsKey, JSON.stringify([...pending]));
    inFlight.add(id);
    if (command.operation === "complete" && row?.item) row.held = row.item;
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
        if (command.operation === "undo" && row) {
          row.undo = null;
          row.held = null;
        } else if (command.operation === "complete" && row) {
          row.held = null;
        }
        status.textContent = response.status === 404 ? "this item is no longer available." :
          response.status === 409 ? "the item changed. check its current state." : "nexus refused this change.";
      } else {
        const result = await response.json();
        const operation = ["complete", "reopen"].includes(command.operation) ? "set_todo" : command.operation;
        if (result.command_id !== command.command_id || result.id !== id || result.operation !== operation)
          throw new Error("unknown work receipt");
        if (command.operation === "complete" && row?.held) {
          row.undo = result.command_id;
        } else if (command.operation === "undo" && row) {
          row.undo = null;
          row.held = null;
        } else if (command.operation === "set_check") {
          for (const item of [row?.item, row?.record?.record]) {
            if (item?.date === command.date) item.checked = command.checked;
          }
        }
        status.textContent = {
          complete: "completed.", reopen: "reopened.",
          set_check: command.checked ? "checked." : "check cleared.",
          undo: "completion undone. any old reminder stays cancelled.",
        }[command.operation];
      }
      pending.delete(id);
      sessionStorage.setItem(commandsKey, JSON.stringify([...pending]));
      settled++;
      if (row) {
        delete row.checked.record;
        delete row.pending.record;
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

  function gesture(row, operation, fields = {}) {
    const saved = pending.get(row.id);
    if (saved) return submitGesture(row.id, saved);
    if (fields.date) {
      const today = new Intl.DateTimeFormat("en-CA", {
        timeZone: overviewPage.timezone, year: "numeric", month: "2-digit", day: "2-digit",
      }).format(new Date());
      if (today !== fields.date) {
        $("todo-action-status").textContent = "the nexus day changed. try again after refresh.";
        refresh();
        return;
      }
    }
    return submitGesture(row.id, { command_id: crypto.randomUUID(), operation, ...fields });
  }

  function overviewPosition(origin = document.activeElement) {
    const rows = [...$("todo-list").querySelectorAll(".todo-row")];
    const top = $("canvas").getBoundingClientRect().top;
    const first = rows.find((node) => node.getBoundingClientRect().bottom > top);
    const focused = origin?.closest?.(".todo-row");
    const results = first?.querySelector(".todo-body:not([hidden]) .linked-results");
    const result = results && results.getBoundingClientRect().top <= top
      ? [...results.querySelectorAll("li")].find((li) => li.getBoundingClientRect().bottom > top)
      : null;
    return {
      scroll: $("canvas").scrollTop,
      anchor: first?.dataset.id,
      result: result?.querySelector("a").getAttribute("href"),
      resultInset: result && result.getBoundingClientRect().top - top,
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
      const result = position.result && anchor.id === position.anchor && !anchor.body.hidden
        ? [...anchor.body.querySelectorAll(".linked-results a")].find((a) => a.getAttribute("href") === position.result)
        : null;
      const element = result?.closest("li") || anchor.node;
      const inset = result ? position.resultInset : position.inset;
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
      row.pending = {};
      changeState({ openTodos: open });
      summary.focus({ preventScroll: true });
      renderRow(row, true);
      if (Object.hasOwn(open, id)) {
        readPart(row, "record", true);
        readPart(row, "results", true);
      }
      remember();
    });
    summary.className = "todo-summary";
    summary.dataset.control = "title";
    summary.setAttribute("aria-controls", body.id);
    summary.append(el("span"), el("small"));
    const quick = button("", () => {
      const item = row.item || row.record?.record;
      if (row.undo) return void gesture(row, "undo", { original_command_id: row.undo });
      if (item?.kind === "habit") return void gesture(row, "set_check", { date: item.date, checked: !item.checked });
      if (overviewPage?.today) void gesture(row, "complete", { date: overviewPage.today });
    });
    quick.className = "todo-quick";
    quick.dataset.control = "quick";
    const nexus = link("", "#", "todo-nexus");
    nexus.target = "_blank";
    nexus.rel = "noopener noreferrer";
    const mark = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    mark.setAttribute("viewBox", "0 0 64 64");
    mark.setAttribute("aria-hidden", "true");
    for (const [x, y] of [[32, 22], [22, 40], [42, 40]]) {
      const dot = document.createElementNS(mark.namespaceURI, "circle");
      dot.setAttribute("cx", x);
      dot.setAttribute("cy", y);
      dot.setAttribute("r", 8.5);
      mark.append(dot);
    }
    nexus.append(mark);
    const head = el("div", undefined, "todo-head");
    head.append(quick, summary, nexus);
    node.append(head, body);
    const row = { id, node, head, summary, body, quick, nexus, pending: {}, checked: {}, errors: {}, cursors: [] };
    return row;
  }

  function renderRow(row, preservePosition = false) {
    const record = row.record?.record;
    const expanded = Object.hasOwn(history.state.openTodos || {}, row.id);
    const summary = row.item || record || row.held;
    const kind = summary?.kind || "todo";
    const title = summary?.title || kind;
    const habit = kind === "habit";
    const busy = inFlight.has(row.id);
    const retry = pending.has(row.id);
    const caption = [];
    const state = row.undo ? "done" : summary?.state;
    if (summary?.due_date) {
      const closed = state === "done" || state === "cancelled";
      const when = closed ? "due" : summary.due_date < overviewPage?.today ? "overdue" :
        summary.due_date === overviewPage?.today ? "due today" : "due";
      caption.push(when + " · " + civilDate.format(new Date(summary.due_date + "T12:00:00Z")).toLowerCase());
    }
    if (state && state !== row.item?.section) caption.push(state.replaceAll("_", " "));
    const text = caption.join(" · ");
    const missing = row.record === null;
    const showBody = expanded || missing;
    const timezone = row.record?.timezone || overviewPage?.timezone || "UTC";
    const wake = showBody && record?.wake_at && (
      (Date.parse(record.wake_at) <= Date.parse(row.record.as_of) ? "scheduled wake was due " : "next scheduled wake ") +
      time(record.wake_at, row.record.timezone).toLowerCase()
    );
    const summaryVersion = JSON.stringify([title, text, expanded, missing, summary?.nexus_href, summary?.state,
      habit, summary?.checked, summary?.date, busy, retry, row.undo, overviewPage?.today]);
    const bodyVersion = showBody && JSON.stringify([missing, record, wake, timezone, row.results, row.cursors, row.errors, busy, retry, row.undo]);
    const paintBody = showBody && row.bodyVersion !== bodyVersion;
    if (row.summaryVersion === summaryVersion && !paintBody) {
      if (preservePosition && restoreOverview) finishLayout(currentPosition());
      return;
    }
    const position = preservePosition && currentPosition();
    if (row.summaryVersion !== summaryVersion) {
      row.summaryVersion = summaryVersion;
      if (row.summary.firstChild.textContent !== title) row.summary.firstChild.textContent = title;
      if (row.summary.lastChild.textContent !== text) row.summary.lastChild.textContent = text;
      row.summary.lastChild.hidden = !text;
      row.head.hidden = missing;
      row.summary.hidden = missing;
      row.summary.setAttribute("aria-expanded", String(expanded));
      row.body.hidden = !expanded && !missing;
      const open = summary && !["done", "cancelled"].includes(summary.state);
      row.quick.hidden = !row.undo && !(habit ? summary.date : open && overviewPage?.today);
      row.quick.setAttribute("aria-disabled", String(busy));
      row.quick.textContent = row.undo ? "undo" : habit && summary.checked ? "✓" : "○";
      row.quick.setAttribute("aria-label", (retry ? "retry change to " : row.undo ? "undo completion of " :
        habit ? summary.checked ? "clear today's check for " : "check today for " : "complete ") + title);
      if (habit) row.quick.setAttribute("aria-pressed", String(Boolean(summary.checked)));
      else row.quick.removeAttribute("aria-pressed");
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
      const newline = item.content?.indexOf("\n") ?? -1;
      if (newline >= 0 && newline + 1 < item.content.length)
        body.append(linkedText(item.content.slice(newline + 1)));
      if (item.next_text_cursor) {
        const full = link("read full text in nexus", item.nexus_href);
        full.target = "_blank";
        full.rel = "noopener noreferrer";
        body.append(full);
      }
      if (wake) body.append(el("p", wake));
      const discussTodo = button("discuss", (event) =>
        discuss({ kind: "todo", id: row.id }, item.title, event.currentTarget));
      discussTodo.dataset.control = "discuss";
      body.append(discussTodo, link("link to this " + item.kind, "/t/" + row.id));
      if (item.source_href) {
        const source = link("open source", item.source_href);
        source.target = "_blank";
        source.rel = "noopener noreferrer";
        body.append(source);
      }
      const pendingOperation = pending.get(row.id)?.operation;
      if (!row.undo && item.kind === "todo" && ["done", "cancelled"].includes(item.state) &&
          (!pendingOperation || pendingOperation === "reopen")) {
        const reopen = button(pendingOperation ? "retry reopen" : "reopen", () => void gesture(row, "reopen"));
        reopen.dataset.control = "reopen";
        reopen.setAttribute("aria-disabled", String(inFlight.has(row.id)));
        body.append(reopen);
      }
    }
    const results = row.results;
    if (results && (results.items.length || row.cursors.length)) {
      const section = el("section", undefined, "linked-results");
      section.append(el("h3", "results"));
      const list = el("ul");
      for (const result of results.items) {
        const li = el("li");
        li.append(link(result.label || "answer", "/m/" + result.message_id));
        if (result.file_ref) li.append(link("open file", objectPath(result.file_ref)));
        li.append(el("time", time(result.at, timezone)));
        list.append(li);
      }
      section.append(list);
      const pageButton = (label, next) => {
        const control = button(label, () => {
          changeState({ openTodos: { ...history.state.openTodos, [row.id]: next } });
          readPart(row, "results", true);
        });
        control.dataset.control = label;
        section.append(control);
      };
      if (row.cursors.length) pageButton("newer results", row.cursors.slice(0, -1));
      if (results.next_before) pageButton("earlier results", [...row.cursors, results.next_before]);
      body.append(section);
    }
    for (const [part, problem] of Object.entries(row.errors)) {
      if (row.record === null && part === "results") continue;
      const login = problem === "login";
      const status = el("p");
      const retry = button(login ? "sign in" : "retry", login
        ? () => location.reload() : () => readPart(row, part, true));
      retry.dataset.control = "retry-" + part;
      status.append(login ? "sign in to open this item. " :
        part === "record" ? "couldn’t open this item. " : "couldn’t check results. ", retry);
      body.append(status);
    }
    if (row.record === undefined && !row.errors.record) body.prepend(el("p", "loading…"));
  }

  function renderOverview() {
    const page = overviewPage;
    const target = history.state.todoTarget;
    const list = $("todo-list");
    const held = [...todoRows.values()].filter(row => row.held);
    const version = JSON.stringify([generation(), page?.items, page?.today,
      page?.timezone, page?.backlog_remaining, held.map(row => row.id)]);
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
    const items = [...(page?.items || [])];
    for (const row of held) {
      if (items.some(item => item.id === row.id)) continue;
      const first = items.findIndex(item => item.section === row.held.section);
      const last = items.findLastIndex(item => item.section === row.held.section);
      const rank = first < 0 ? Math.min(row.rank, items.length) : Math.max(first, Math.min(row.rank, last + 1));
      items.splice(rank, 0, row.held);
    }
    if (target && !items.some(item => item.id === target)) addRow(target);
    let group;
    for (const [rank, item] of items.entries()) {
      if (item.section !== group) {
        group = item.section;
        const heading = existing.get(group) || el("h2");
        heading.dataset.key = group;
        const headingText = group === "backlog" && page.backlog_remaining
          ? page.backlog_remaining === page.total ? page.total + " in backlog" : page.backlog_remaining + " remaining backlog"
          : group.replaceAll("_", " ");
        if (heading.textContent !== headingText) heading.textContent = headingText;
        children.push(heading);
      }
      addRow(item.id, item);
      todoRows.get(item.id).rank = rank;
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
    if (revealTodo && todoRows.has(revealTodo) && reading()) {
      const row = todoRows.get(revealTodo);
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
        return !row || ((row.record !== undefined || row.errors.record) &&
          (row.errors.results || (row.results !== undefined && row.cursors.at(-1) === open[id].at(-1))));
      })) {
        restoreOverview = false;
      }
    }
  }

  function refreshOpen(force = true) {
    const open = history.state.openTodos || {};
    for (const [id, row] of todoRows) {
      if (Object.hasOwn(open, id)) {
        readPart(row, "record", force);
        readPart(row, "results", force);
      } else if (id === history.state.todoTarget && !overviewPage?.items.some((item) => item.id === id)) {
        // The active index cannot refresh the summary of an addressed, inactive todo.
        readPart(row, "record", force);
      }
    }
  }

  async function readPart(row, part, force) {
    const ver = generation();
    const cursors = history.state.openTodos?.[row.id] || [];
    const before = part === "results" ? cursors.at(-1) : null;
    const key = ver + ":" + (before || "");
    if (row.pending[part]?.key === key || (!force && row.checked[part] === key)) return;
    const request = { key };
    row.pending[part] = request;
    row.checked[part] = key;
    const current = () => ver === generation() && row.pending[part] === request && todoRows.get(row.id) === row;
    let path = "/api/todos/" + row.id;
    if (part === "results") path += "/results" + (before ? "?before=" + encodeURIComponent(before) : "");
    try {
      const data = await read(path);
      if (!current()) return;
      if (part === "results" && !data) throw new Error("results unavailable");
      row[part] = data;
      if (part === "results") row.cursors = cursors;
      delete row.errors[part];
    } catch (error) {
      if (!current()) return;
      row.errors[part] = error.login ? "login" : "failed";
    } finally {
      if (current()) {
        delete row.pending[part];
        renderRow(row, true);
      }
    }
  }

  return { enter, remember, show, refreshOpen, failed };
}
