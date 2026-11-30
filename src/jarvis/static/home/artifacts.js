import { button, el, link } from "./home-dom.js";

function datesIn(zone) {
  const formatter = new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", year: "numeric", timeZone: zone });
  return date => date && formatter.format(new Date(date));
}

function pinnedLabel(rev, day, neighbors) {
  let length = 8;
  for (const other of neighbors) {
    if (!other || other === rev) continue;
    let shared = 0;
    while (shared < rev.length && rev[shared] === other[shared]) shared++;
    length = Math.max(length, shared + 1);
  }
  return (day || "date unknown") + " · " + rev.slice(0, length);
}

function editionLabels(editions, format) {
  const labels = new Map();
  const counts = new Map();
  for (const edition of editions) {
    const day = format(edition.published_at);
    labels.set(edition.rev, day);
    counts.set(day, (counts.get(day) || 0) + 1);
  }
  // Only a revision's sorted neighbors can share its longest prefix.
  const sorted = [...labels.keys()].sort();
  for (const [i, rev] of sorted.entries()) {
    const day = labels.get(rev);
    if (!day || counts.get(day) > 1)
      labels.set(rev, pinnedLabel(rev, day, [sorted[i - 1], sorted[i + 1]]));
  }
  return labels;
}

function readerLabel(work, edition) {
  const format = datesIn(work.timezone);
  const day = format(edition.published_at);
  if (day && !work.editions.some(other => other.rev !== edition.rev && format(other.published_at) === day)) return day;
  return pinnedLabel(edition.rev, day, work.editions.map(other => other.rev));
}

function matchesHistory(item, work) {
  if (!work || work.slug !== item.slug) return false;
  if (item.history_digest || work.history_digest) return item.history_digest === work.history_digest;
  // Across rollback an unversioned reply can substantiate the visible summary for this read.
  const current = work.editions.find(edition => edition.rev === item.current);
  const stamp = value => value ? Date.parse(value) : -Infinity;
  const latest = work.editions.reduce((last, edition) => Math.max(last, stamp(edition.published_at)), -Infinity);
  return item.current === work.current && item.edition_count === work.editions.length &&
    current && current.title === item.title && current.description === item.description && latest === stamp(item.last_published_at);
}

const view = (slug, rev) => ({ kind: "view", slug, rev });

export function bindArtifacts({ $, read, refresh, objectPath, changeState, empty, discuss }) {
  const shelf = $("artifacts");
  const canvas = $("canvas");
  const tools = $("object-tools");
  const object = $("object");
  const locationLabel = $("location");
  const status = $("artifact-status");
  let renderedShelf = "";
  let renderedReader = "";
  let restoreShelf = false;
  let savedWorks = new Map();

  function position(origin) {
    return { scroll: canvas.scrollTop, control: origin?.closest("[data-artifact-control]")?.dataset.artifactControl };
  }

  function remember(origin = document.activeElement) {
    if (shelf.hidden || history.state?.canvasSelection !== "/artifacts" ||
        getComputedStyle(shelf).visibility === "hidden") return;
    changeState({ artifactPosition: position(origin) });
  }

  canvas.addEventListener("scrollend", () => remember());

  function leave() {
    restoreShelf = true;
    renderedShelf = "";
    renderedReader = "";
    savedWorks.clear();
    status.hidden = true;
    shelf.replaceChildren();
  }

  async function showShelf(same, retry = true) {
    const page = await read("/api/artifacts");
    if (!same()) return;
    if (!page) throw new Error("artifact collection missing");
    const selection = history.state.openArtifacts?.join(" ") || "";
    const open = new Set(history.state.openArtifacts || []);
    const expanded = page.items.filter(item => item.edition_count > 1 && open.has(item.slug));
    const stale = new Set();
    let changedDuringRead = false;
    const works = new Map(await Promise.all(expanded.map(async item => {
      const previous = savedWorks.get(item.slug);
      if (item.history_digest && previous?.history_digest === item.history_digest)
        return [item.slug, previous];
      try {
        const work = await read("/api/artifacts/" + item.slug);
        if (matchesHistory(item, work)) return [item.slug, work];
        changedDuringRead = true;
      } catch (error) {
        if (error.login || error.upgrade) throw error;
      }
      stale.add(item.slug);
      return [item.slug, previous];
    })));
    if (!same() || selection !== (history.state.openArtifacts?.join(" ") || "")) return;
    if (changedDuringRead && retry) return showShelf(same, false);
    status.hidden = true;
    const signature = JSON.stringify([page, [...works].map(([slug, work]) =>
      [slug, work?.history_digest ?? work, stale.has(slug)])]);
    if (signature === renderedShelf) return;
    const returning = restoreShelf ? history.state.artifactPosition : position(document.activeElement);
    renderedShelf = signature;
    savedWorks = works;
    restoreShelf = false;
    const heading = el("h1", "artifacts");
    heading.tabIndex = -1;
    const rows = el("ul", undefined, "artifact-works");
    const dates = datesIn(page.timezone);
    page.items.forEach((item, i) => {
      const row = el("li");
      const pinned = objectPath(view(item.slug, item.current));
      const title = link(item.title, pinned, "artifact-title");
      title.dataset.artifactControl = "work:" + item.slug;
      row.append(title);
      if (item.description) row.append(el("p", item.description));
      if (item.last_published_at) row.append(el("small", dates(item.last_published_at)));
      if (item.edition_count > 1) {
        const work = works.get(item.slug);
        const expanded = works.has(item.slug);
        const list = el("ol", undefined, "artifact-editions");
        const toggle = button(item.edition_count + " editions", () => {
          const selected = history.state.openArtifacts || [];
          const show = list.hidden;
          list.hidden = !show;
          toggle.setAttribute("aria-expanded", String(show));
          if (show && !list.firstChild) list.append(el("li", "loading editions…"));
          remember(toggle);
          changeState({ openArtifacts: show ? [...selected, item.slug] : selected.filter(slug => slug !== item.slug) });
          refresh();
        });
        toggle.dataset.artifactControl = item.slug;
        toggle.setAttribute("aria-label", item.edition_count + " editions of " + item.title);
        toggle.setAttribute("aria-expanded", String(expanded));
        toggle.setAttribute("aria-controls", "artifact-editions-" + i);
        row.append(toggle);
        list.id = "artifact-editions-" + i;
        list.hidden = !expanded;
        if (expanded) {
          const labels = work?.editions && editionLabels(work.editions, dates);
          for (const edition of work?.editions || []) {
            const entry = el("li");
            const pin = objectPath(view(item.slug, edition.rev));
            const opens = link(labels.get(edition.rev), pin);
            opens.dataset.artifactControl = pin + ":edition";
            entry.append(opens);
            if (edition.rev === item.current) entry.append(el("small", "current", "artifact-current"));
            if (edition.change) entry.append(el("p", edition.change));
            list.append(entry);
          }
          if (stale.has(item.slug)) {
            const unavailable = el("li", work?.editions ? "showing the last checked editions. " : "edition history unavailable. ");
            unavailable.append(button("retry", refresh));
            list.append(unavailable);
          }
        }
        row.append(list);
      }
      rows.append(row);
    });
    shelf.replaceChildren(heading, rows);
    if (!page.items.length) shelf.append(el("p", "no published artifacts."));
    if (returning) {
      const focus = [...shelf.querySelectorAll("[data-artifact-control]")].find(control =>
        control.dataset.artifactControl === returning.control
      );
      canvas.scrollTop = returning.scroll;
      if (returning.control) (focus || heading).focus({ preventScroll: true });
    }
    if (works.size !== open.size) changeState({ openArtifacts: [...works.keys()] });
  }

  function unavailable() {
    renderedReader = "";
    object.replaceChildren(empty("this edition is unavailable."));
    locationLabel.replaceChildren();
    tools.replaceChildren();
    tools.hidden = true;
  }

  async function showEdition(work, edition, ref, same) {
    const canonical = objectPath(ref);
    if (renderedReader !== canonical) {
      renderedReader = canonical;
      const frame = el("iframe");
      frame.title = edition.title;
      frame.setAttribute("sandbox", "allow-scripts");
      frame.src = "/content/" + ref.slug + "/" + ref.rev;
      object.replaceChildren(frame);
      const copied = el("span");
      copied.setAttribute("role", "status");
      const copy = button("copy edition link", async () => {
        try {
          await navigator.clipboard.writeText(new URL(canonical, location.origin).href);
          copied.textContent = "link copied.";
        } catch {
          copied.textContent = "copy the pinned address from the title link.";
        }
      });
      const ask = button("discuss this edition", event => discuss(ref, edition.title, event.currentTarget));
      ask.id = "discuss-object";
      const current = el("span");
      current.id = "artifact-current-edition";
      const delivery = el("span");
      delivery.id = "artifact-delivery";
      tools.replaceChildren(copy, ask, current, delivery, copied);
      tools.hidden = false;
    }
    const title = location.pathname === "/" ? edition.title : edition.title + " · " + readerLabel(work, edition);
    const titleLink = locationLabel.firstElementChild;
    if (titleLink?.getAttribute("href") !== canonical) locationLabel.replaceChildren(link(title, canonical));
    else if (titleLink.textContent !== title) titleLink.textContent = title;
    const current = $("artifact-current-edition");
    const currentPath = objectPath(view(ref.slug, work.current));
    if (work.current === ref.rev) {
      if (current.textContent !== "current") current.textContent = "current";
    } else if (current.firstElementChild?.getAttribute("href") !== currentPath) {
      current.replaceChildren(link("open current edition", currentPath));
    }
    status.hidden = true;
    let message;
    let failed = false;
    try {
      message = await read("/api/artifacts/" + ref.slug + "/" + ref.rev + "/discussion");
    } catch (error) {
      if (error.login || error.upgrade) throw error;
      failed = true;
    }
    if (!same()) return;
    const delivery = $("artifact-delivery");
    const target = message?.message_id && "/m/" + message.message_id;
    if (failed) {
      if (!delivery.querySelector("button")) delivery.replaceChildren(button("retry discussion", refresh));
    } else if (target) {
      if (delivery.firstElementChild?.getAttribute("href") !== target)
        delivery.replaceChildren(link("open chat message", target));
    } else delivery.replaceChildren();
  }

  function failed(isShelf) {
    const loaded = isShelf ? renderedShelf : renderedReader;
    const message = loaded
      ? isShelf ? "showing the last checked library." : "showing the last checked edition."
      : isShelf ? "couldn’t check the library." : "couldn’t check this edition.";
    if (status.firstChild?.textContent !== message)
      status.replaceChildren(message, " ", button("retry", refresh));
    status.hidden = false;
  }

  return { remember, leave, showShelf, showEdition, unavailable, failed };
}
