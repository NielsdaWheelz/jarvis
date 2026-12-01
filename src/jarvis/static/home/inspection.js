import { el, link, button } from "./home-dom.js";
import { tablePath } from "./home-address.js";
import { parseMessage, renderMarkdown, resolveTable, updateCitations } from "./chat-reader.js";

function evidence(value, time) {
  const body = document.createDocumentFragment();
  const headings = { preview: "mail preview", excerpt: "mail excerpt", event: "calendar event" };
  body.append(el("p", headings[value.coverage.kind] + " · seen " + time(value.observed_at, "UTC"), "secondary"));
  const fields = el("dl");
  for (const field of value.fields) fields.append(el("dt", field.label), el("dd", field.value));
  body.append(fields);
  for (const file of value.downloads || []) {
    const url = new URL(file.url);
    if (url.origin !== location.origin || !/^\/gmail\/attachments\/[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/.test(url.pathname) || url.search || url.hash) continue;
    const original = link(`download ${file.name} (${file.size.toLocaleString()} bytes)`, url.href);
    original.target = "_blank";
    original.rel = "noopener noreferrer";
    body.append(original);
  }
  if (value.coverage.passage === "missing") body.append(el("p", "exact passage unavailable"));
  for (const omission of value.coverage.omissions) body.append(el("p", omission, "secondary"));
  let previous, paragraph, stamps;
  for (const segment of value.segments) {
    const samePart = previous && previous.part === segment.part && previous.digest === segment.digest;
    if (!samePart || previous.end !== segment.start) {
      if (samePart && previous.end < segment.start) {
        const gap = el("p", undefined, "secondary");
        gap.append(el("small", `unread bytes ${previous.end + 1}–${segment.start}`));
        body.append(gap);
      }
      paragraph = el("p", undefined, "literal");
      stamps = el("small");
      body.append(stamps, paragraph);
    }
    const piece = el("span");
    if (segment.observed_at) {
      piece.title = "seen " + time(segment.observed_at, "UTC");
      if (segment.observed_at !== value.observed_at && (!stamps.textContent || previous?.observed_at !== segment.observed_at)) {
        if (stamps.textContent) stamps.append(" · ");
        stamps.append(piece.title);
      }
    }
    if (segment.highlight) {
      const [start, end] = segment.highlight;
      piece.append(segment.text.slice(0, start), el("mark", segment.text.slice(start, end)), segment.text.slice(end));
    } else piece.textContent = segment.text;
    paragraph.append(piece);
    previous = segment;
  }
  if (value.original_url) {
    const url = new URL(value.original_url);
    const gmail = value.kind === "mail";
    if (url.origin === (gmail ? "https://mail.google.com" : "https://calendar.google.com") &&
        !url.username && !url.password) {
      const original = link("open current in " + (gmail ? "gmail" : "calendar"), url.href);
      original.target = "_blank";
      original.rel = "noopener noreferrer";
      body.append(original);
    }
  }
  return body;
}

function nexusSource(view, source, api, request, refresh) {
  const body = document.createDocumentFragment();
  if (source.state === "changed_location") body.append(el("p", "the cited location has changed."));
  if (source.state === "unavailable") body.append(el("p", "source unavailable under current access."));
  if (source.state === "temporary_failure") {
    body.append(el("p", "couldn’t check this source."), button("retry", refresh));
  }
  if (source.href && ["exact", "changed_location"].includes(source.state)) {
    const url = URL.parse(source.href);
    if (url?.protocol === "https:" && !url.username && !url.password) {
      const original = link(source.state === "exact" ? "open " + (source.location_label || "source") : "open work", url.href);
      original.referrerPolicy = "no-referrer";
      body.append(original);
    }
  }
  if (!source.can_file) return body;
  const filing = el("section", undefined, "nexus-filing");
  const status = el("p", "", "secondary");
  status.tabIndex = -1;
  status.setAttribute("role", "status");
  const destinations = el("div");
  const path = api + "/filing";
  const journal = "jarvis.filing:" + api;
  const signal = view.controller.signal;
  let pending = JSON.parse(sessionStorage.getItem(journal) || "null");
  let sending = false;
  let checking = false;

  async function submit(command, name) {
    if (sending) return;
    pending = { command, name };
    sessionStorage.setItem(journal, JSON.stringify(pending));
    sending = true;
    status.textContent = "saving filing…";
    status.focus({ preventScroll: true });
    destinations.replaceChildren();
    try {
      const response = await request(path, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(command), allowServerError: true, signal,
      });
      let copy, undo;
      if (response.ok) {
        const receipt = await response.json();
        if (receipt.command_id !== command.command_id || receipt.operation !== command.operation)
          throw new Error("unknown filing receipt");
        const { result, library_name: library = name } = receipt.outcome;
        copy = ({ inserted: "saved to " + library, already_present: "already in " + library,
          removed: "removed from " + library, already_absent: "already out of " + library,
          undone: "filing undone" })[result];
        if (!copy) throw new Error("unknown filing outcome");
        const included = ["inserted", "already_present"].includes(result);
        if (included && receipt.currently_included === false) copy += " · currently out of this library";
        if (!included && receipt.currently_included === true) copy += " · currently in this library";
        if (receipt.currently_included == null) copy += " · current placement unchecked";
        if (receipt.undo_eligible === true) undo = button("undo filing", () => submit({
          command_id: crypto.randomUUID(), operation: "undo_filing", original_command_id: command.command_id,
        }, name));
      } else {
        const detail = (await response.json()).detail;
        if (response.status === 503 && detail === "nexus_library_access_changed") {
          status.textContent = "nexus access changed. the filing is saved for retry if access returns.";
          trigger.disabled = true;
          refresh();
          return;
        }
        if (![404, 409, 422].includes(response.status)) throw new Error("filing unavailable");
        copy = detail === "invalid_filing_gesture" ? "jarvis rejected this filing request. reload to try again." :
          response.status === 409 ? "the shelf changed. check current destinations." : "nexus refused this filing.";
      }
      pending = null;
      sessionStorage.removeItem(journal);
      trigger.textContent = "file a source";
      status.textContent = copy;
      if (undo) destinations.append(undo);
    } catch (error) {
      if (!signal.aborted && !error.login && !error.upgrade) {
        status.textContent = "filing unconfirmed.";
        destinations.append(button("retry filing", () => submit(command, name)));
      }
    } finally { sending = false; }
  }

  async function choose() {
    if (pending) return submit(pending.command, pending.name);
    if (sending || checking) return;
    checking = true;
    status.textContent = "checking destinations…";
    try {
      const response = await request(path, { signal });
      if (!response.ok) {
        status.textContent = "filing is unavailable for this source.";
        destinations.replaceChildren();
        return;
      }
      const context = await response.json();
      const shelves = context.destinations.filter(shelf => shelf.can_manage);
      status.textContent = shelves.length ? "choose a destination" : "no writable named libraries.";
      destinations.replaceChildren(...shelves.map(shelf => {
        const action = shelf.included ? "remove from " : "save to ";
        let label = action + shelf.name + (shelf.audience === "shared" ? " · shared with library members" : " · only you");
        if (shelf.blocked === "FeedSubscription") label += " · kept by a subscription";
        const control = button(label, () => submit({
          command_id: crypto.randomUUID(), operation: "place", library_id: shelf.library_id,
          guards: { included: !shelf.included, expected_order_revision: shelf.order_revision,
            ...(shelf.included ? {} : { expected_removal_revision: context.removal_revision }) },
        }, shelf.name));
        control.disabled = Boolean(shelf.blocked);
        return control;
      }));
      destinations.querySelector("button:not(:disabled)")?.focus();
    } catch (error) {
      if (!signal.aborted && !error.login && !error.upgrade) status.textContent = "couldn’t check destinations. try again.";
    } finally { checking = false; }
  }
  const trigger = button(pending ? "retry filing" : "file a source", choose);
  filing.append(trigger, status, destinations);
  body.append(filing);
  return body;
}

export function bindInspection({ object, request, time, restore, restoring, refresh, changeState }) {
  let active = null;
  function close() {
    if (!active) return;
    active.controller.abort();
    active.sheet.remove();
    active = null;
  }

  async function show(path, route) {
    if (active?.path !== path) {
      close();
      const from = history.state.inspectionOrigin;
      const back = link(from?.table ? "back to table" : "back to message", from?.table || "/m/" + route.message);
      if (from) back.addEventListener("click", e => {
        if (!e.button && !e.metaKey && !e.ctrlKey && !e.shiftKey && !e.altKey) {
          e.preventDefault();
          history.back();
        }
      });
      const title = el("h1", route.kind === "source" ? "cited source" : "expanded table");
      title.tabIndex = -1;
      const content = el("div");
      const sheet = el("section");
      sheet.id = "inspection";
      sheet.append(back, title, content);
      object.replaceChildren(sheet);
      active = { path, route, sheet, title, content, controller: new AbortController(), rendered: null };
      content.append(el("p", route.kind === "source" ? "checking source…" : "opening table…"));
      if (!restoring() && (document.activeElement === document.body || document.activeElement?.dataset.readerAnchor))
        title.focus({ preventScroll: true });
    }
    const view = active;
    // Poll source access while open. An unchanged response keeps the reader's selection and position.
    if ((route.kind === "table" && ["table", "choices"].includes(view.rendered)) || view.pending) return;
    view.pending = true;
    const api = "/api/messages/" + route.message + (route.kind === "source" ? "/sources/" + route.number : "");
    try {
      const signal = AbortSignal.any([view.controller.signal, AbortSignal.timeout(8000)]);
      const response = await request(api, { signal });
      if (!response.ok && response.status !== 404) throw new Error("read failed");
      const data = response.ok ? await response.json() : null;
      if (view !== active || document.hidden) return;
      if (route.kind === "table" && data) {
        const parsed = parseMessage(data.text);
        const { table, choices } = await resolveTable(data.text, parsed.tables, route);
        if (view !== active || document.hidden) return;
        if (table) {
          if (route.lines !== table.lines) {
            const destination = tablePath(route.message, table.lines, route.digest);
            changeState({ canvasSelection: destination }, location.pathname === path ? destination : undefined);
            view.path = destination;
          }
          view.content.replaceChildren(renderMarkdown(data, parsed, table));
          view.rendered = "table";
          restore();
          return;
        }
        if (choices.length) {
          view.content.replaceChildren(el("p", "the same table text occurs more than once. choose its location in the message."));
          for (const choice of choices) {
            const label = "lines " + choice.lines + (choice.context ? " · after " + choice.context : "");
            view.content.append(link(label, tablePath(route.message, choice.lines, route.digest)));
          }
          view.rendered = "choices";
          return;
        }
      }
      if (route.kind === "source" && (data?.kind === "nexus" || data?.state === "available")) {
        const signature = JSON.stringify(data);
        if (view.rendered !== signature) {
          const first = !view.rendered;
          view.title.textContent = data.kind === "nexus" && data.title ? data.title : "cited source";
          view.content.replaceChildren(data.kind === "nexus" ? nexusSource(view, data, api, request, refresh) : evidence(data, time));
          view.rendered = signature;
          if (first) view.content.querySelector("mark")?.scrollIntoView({ block: "nearest" });
        }
      } else {
        if (view.rendered !== "unavailable") {
          if (route.kind === "source") view.title.textContent = "cited source";
          view.content.replaceChildren(el("p", route.kind + " unavailable"));
          if (route.kind === "source" && response.ok) view.content.append(button("retry", refresh));
        }
        view.rendered = "unavailable";
      }
    } catch {
      if (view !== active || document.hidden) return;
      if (view.rendered !== "failed") {
        view.content.replaceChildren(el("p", "couldn’t check this " + route.kind + "."), button("retry", refresh));
        view.rendered = "failed";
      }
    } finally { view.pending = false; }
  }
  function updateTable(m) {
    if (active?.rendered === "table" && active.route.message === m.id) updateCitations(active.content, m);
  }
  return { close, show, updateTable };
}
