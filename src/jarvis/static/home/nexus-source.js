import { el, link, button } from "./home-dom.js";

function filingRefusal(code) {
  return ({ invalid_filing_gesture: "jarvis rejected this filing request. reload to try again.",
    E_FORBIDDEN: "your access to this library changed.",
    E_LIBRARY_NOT_FOUND: "this library is unavailable.",
    E_MEDIA_NOT_FOUND: "this work is unavailable.",
    source_unavailable: "this source is unavailable.",
    E_FEED_SUBSCRIPTION_ACTIVE: "the subscription still keeps this work in the library.",
    E_RESOURCE_CONFLICT: "the shelf changed. check current destinations.",
  })[code] || "nexus refused this filing.";
}

function filingCopy(receipt, name) {
  if (receipt.state === "refused") return filingRefusal(receipt.outcome.code);
  const { result, library_name: library = name } = receipt.outcome;
  const copy = ({ inserted: "saved to " + library, already_present: "already in " + library,
    removed: "removed from " + library, already_absent: "already out of " + library,
    undone: "filing undone" })[result];
  if (!copy) throw new Error("unknown filing outcome");
  const included = ["inserted", "already_present"].includes(result);
  if (included && receipt.currently_included === false) return copy + " · currently out of this library";
  if (!included && receipt.currently_included === true) return copy + " · currently in this library";
  if (receipt.currently_included == null) return copy + " · current placement unchecked";
  return copy;
}

export function nexusSource(source, api, request, refresh, signal) {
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
  let pending = JSON.parse(sessionStorage.getItem(journal) || "null");
  let sending = false;
  let checking = false;

  function undoFiling(id, name) {
    return button("undo filing", () => submit({
      command_id: crypto.randomUUID(), operation: "undo_filing", original_command_id: id,
    }, name));
  }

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
        copy = filingCopy(receipt, name);
        if (receipt.undo_eligible === true) undo = undoFiling(command.command_id, name);
      } else {
        const detail = (await response.json()).detail;
        if (response.status === 503 && detail === "nexus_library_access_changed") {
          status.textContent = "nexus access changed. the filing is saved for retry if access returns.";
          trigger.disabled = true;
          refresh();
          return;
        }
        if (![404, 409, 422].includes(response.status)) throw new Error("filing unavailable");
        copy = filingRefusal(detail);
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
      if (context.pending_command_id) {
        status.textContent = "jarvis is checking the last filing.";
        destinations.replaceChildren();
        return;
      }
      status.textContent = context.recent_receipt ? filingCopy(context.recent_receipt) :
        shelves.length ? "choose a destination" : "no writable named libraries.";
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
      if (context.undo_command_id) destinations.prepend(undoFiling(context.undo_command_id));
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
