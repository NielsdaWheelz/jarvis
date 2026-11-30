import { button, el, link } from "./home-dom.js";
import { linkedText } from "./chat-reader.js";

const civilDate = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", timeZone: "UTC" });

export function todoEntry(id) {
  return { canvasSelection: "/todos", todoTarget: id, openTodos: { [id]: [] } };
}

export function bindTodos({ $, read, changeState, discuss, objectPath, time, refresh, generation, reading }) {
  let overviewPage = null, overviewVersion = "", restoreOverview = false, revealTodo = null;
  const todoRows = new Map();

  function enter(restore, reveal) {
    restoreOverview = restore;
    revealTodo = reveal;
  }

  async function show() {
    const ver = generation();
    renderOverview();
    const page = await read("/api/todos?all=true");
    if (ver !== generation()) return;
    const active = new Set(page?.items?.map((item) => item.id));
    if (!page || page.offset !== 0 || page.items.length !== page.total || active.size !== page.total)
      throw new Error("incomplete todo list");
    overviewPage = page;
    const checked = "checked " + time(page.as_of, page.timezone).toLowerCase();
    if ($("checked").textContent !== checked) $("checked").textContent = checked;
    const open = { ...history.state.openTodos };
    for (const id of Object.keys(open))
      if (id !== history.state.todoTarget && !active.has(id)) delete open[id];
    if (Object.keys(open).length !== Object.keys(history.state.openTodos || {}).length)
      changeState({ openTodos: open });
    $("todo-error").hidden = true;
    renderOverview();
    refreshOpen(false);
  }

  function failed(login) {
    const node = $("todo-error");
    if (node.hidden || node.dataset.login !== String(login)) {
      node.replaceChildren(
        login ? "sign in to check your todos. " : "couldn’t check your todos. ",
        button(
          login ? "sign in" : "retry",
          login ? () => location.reload() : refresh,
        ),
      );
      node.dataset.login = String(login);
    }
    node.hidden = false;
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
      if (row?.id === position.focus && position.control && !row.body.hidden)
        control = [...row.body.querySelectorAll("a,button")].find((element) =>
          element.getAttribute("href") === position.control || element.dataset.control === position.control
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
    summary.setAttribute("aria-controls", body.id);
    summary.append(el("span"), el("small"));
    node.append(summary, body);
    const row = { id, node, summary, body, pending: {}, checked: {}, errors: {}, cursors: [] };
    return row;
  }

  function renderRow(row, preservePosition = false) {
    const record = row.record?.record;
    const expanded = Object.hasOwn(history.state.openTodos || {}, row.id);
    const summary = row.item || record;
    const title = summary?.title || "todo";
    const caption = [];
    if (summary?.due_date) {
      const closed = summary.state === "done" || summary.state === "cancelled";
      const when = closed ? "due" : summary.due_date < overviewPage?.today ? "overdue" :
        summary.due_date === overviewPage?.today ? "due today" : "due";
      caption.push(when + " · " + civilDate.format(new Date(summary.due_date + "T12:00:00Z")).toLowerCase());
    }
    if (summary?.state && summary.state !== row.item?.section) caption.push(summary.state.replaceAll("_", " "));
    const text = caption.join(" · ");
    const missing = row.record === null;
    const showBody = expanded || missing;
    const timezone = row.record?.timezone || overviewPage?.timezone || "UTC";
    const wake = showBody && record?.wake_at && (
      (Date.parse(record.wake_at) <= Date.parse(row.record.as_of) ? "scheduled wake was due " : "next scheduled wake ") +
      time(record.wake_at, row.record.timezone).toLowerCase()
    );
    const summaryVersion = JSON.stringify([title, text, expanded, missing]);
    const bodyVersion = showBody && JSON.stringify([missing, record, wake, timezone, row.results, row.cursors, row.errors]);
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
      row.summary.hidden = missing;
      row.summary.setAttribute("aria-expanded", String(expanded));
      row.body.hidden = !expanded && !missing;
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
      body.append(linkedText("this todo is no longer available."));
    }
    if (item) {
      if (item.content) body.append(linkedText(item.content));
      if (wake) body.append(el("p", wake));
      const discussTodo = button("discuss", (event) =>
        discuss({ kind: "todo", id: row.id }, item.title, event.currentTarget));
      discussTodo.dataset.control = "discuss";
      body.append(discussTodo, link("link to this todo", "/t/" + row.id));
    }
    const results = row.results;
    if (row.record !== null && results && (results.items.length || row.cursors.length)) {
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
      status.append(login ? "sign in to check this todo. " :
        part === "record" ? "couldn’t check this todo. " : "couldn’t check results. ", retry);
      body.append(status);
    }
    if (row.record === undefined && !row.errors.record) body.prepend(el("p", "loading todo…"));
  }

  function renderOverview() {
    const page = overviewPage;
    const target = history.state.todoTarget;
    const list = $("todo-list");
    const version = JSON.stringify([generation(), page?.items, page?.today,
      page?.timezone, page?.backlog_remaining]);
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
    if (target && !page?.items.some((item) => item.id === target)) addRow(target);
    let group;
    for (const item of page?.items || []) {
      if (item.section !== group) {
        group = item.section;
        const heading = existing.get(group) || el("h2");
        heading.dataset.key = group;
        const headingText = group === "backlog"
          ? page.backlog_remaining === page.total ? page.total + " in backlog" : page.backlog_remaining + " remaining backlog"
          : group.replaceAll("_", " ");
        if (heading.textContent !== headingText) heading.textContent = headingText;
        children.push(heading);
      }
      addRow(item.id, item);
    }
    for (const id of todoRows.keys()) if (!ids.has(id)) todoRows.delete(id);
    for (let i = 0; i < children.length; i++)
      if (list.children[i] !== children[i]) list.insertBefore(children[i], list.children[i] || null);
    while (list.children.length > children.length) list.lastChild.remove();
    $("todo-empty").hidden = page?.total !== 0;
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
