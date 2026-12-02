export function chatPage({ chat, sheet, list, tail, reduced, held, clamp, changing, changed }) {
  const reserve = document.createElement("div");
  reserve.id = "chat-reserve";
  sheet.append(reserve);
  sheet.style.visibility = "hidden";

  let crossing, leaf, turn, animation, closed, opening;
  let font = "waiting", opened = false, following = true, scrolling = false;
  let position = chat.scrollTop, bounds, anchor, depth = 0, restTimer;
  let excess;

  function port() {
    const box = chat.getBoundingClientRect(), view = window.visualViewport;
    const top = view?.scale === 1 ? Math.max(box.top, view.offsetTop) : box.top;
    const bottom = view?.scale === 1 ? Math.min(box.bottom, view.offsetTop + view.height) : box.bottom;
    return { top, bottom, before: top - box.top, after: box.bottom - bottom };
  }
  const height = ({ top, bottom }) => Math.max(0, bottom - top);
  const translation = () => animation ? new DOMMatrixReadOnly(getComputedStyle(sheet).transform).m42 : 0;
  const top = (node) => node.getBoundingClientRect().top - translation();
  const bottom = (node) => node.getBoundingClientRect().bottom - translation();
  const rows = () => list.querySelectorAll(":scope > article");
  const end = () => tail.hidden ? list.lastElementChild : tail;
  const pad = () => parseFloat(getComputedStyle(chat).paddingBottom);
  const beyond = (view) => end() ? bottom(end()) - view.bottom : -height(view);
  const atEnd = (view) => beyond(view) <= 48;
  const endRest = (view) => chat.scrollTop + beyond(view) + pad();

  function setPosition(value) {
    const to = Math.min(Math.max(0, Math.round(value)), Math.max(0, chat.scrollHeight - chat.clientHeight));
    if (chat.scrollTop !== to) chat.scrollTop = to;
    position = chat.scrollTop;
  }
  function lineBox(line, view) {
    const size = line.getBoundingClientRect().height;
    if (size > .4 * height(view)) return { node: line, shift: .4 * height(view) - size };
    const previous = line.previousElementSibling;
    return { node: previous?.matches(".day-head") ? previous : line, shift: 12 };
  }
  function rest({ piece, marker }, view) {
    let previous = piece.previousElementSibling;
    while (previous && (!previous.matches("article") || previous.dataset.source === "native_progress"))
      previous = previous.previousElementSibling;
    if (previous?.dataset.role === "owner") {
      const { node, shift } = lineBox(previous, view);
      if (top(marker) - top(node) <= height(view) / 2)
        return chat.scrollTop + top(node) - view.top - shift;
    }
    const leading = parseFloat(getComputedStyle(list).lineHeight);
    return chat.scrollTop + top(marker) - view.top - 4.5 * leading;
  }
  function remember(view) {
    position = chat.scrollTop;
    bounds = { ...view, width: chat.clientWidth };
    excess = beyond(view);
    const row = [...rows()].find(node => bottom(node) > view.top);
    anchor = row ? { id: row.id, offset: top(row) - view.top } : null;
    if (!scrolling) following = atEnd(view);
  }
  function restore(saved, view) {
    const row = saved && document.getElementById(saved.id);
    if (row) setPosition(chat.scrollTop + top(row) - view.top - saved.offset);
  }
  function sizeReserve(view) {
    // The visual viewport can cover part of the layout scrollport. Account for
    // that covered space without counting it as the leaf's reserve.
    sheet.style.paddingBlock = view.before + "px " + view.after + "px";
    if (leaf && !leaf.line.isConnected) leaf = null;
    const space = leaf ? height(view) - leaf.shift - (bottom(end()) - top(leaf.line)) - pad() : 0;
    reserve.style.height = Math.max(0, space) + "px";
  }
  function retireLeaf(view) {
    if (!leaf || (bottom(leaf.line) > view.top && top(leaf.line) < view.bottom)) return;
    leaf = null;
    sizeReserve(view);
  }
  function advance(view) {
    if (!following || scrolling || animation || held() || beyond(view) <= 0) return;
    const first = clamp();
    const limit = first ? Math.min(endRest(view), rest(first, view)) : endRest(view);
    setPosition(Math.max(chat.scrollTop, limit));
    retireLeaf(view);
  }
  function finishScroll(notify) {
    if (!scrolling) return;
    clearTimeout(restTimer);
    scrolling = false;
    const view = port();
    if (!height(view)) return;
    retireLeaf(view);
    remember(view);
    if (notify) changed();
  }
  function ownerScroll() {
    crossing = undefined;
    if (opened) opening = undefined;
    scrolling = true;
    following = false;
    if (!("onscrollend" in chat)) {
      clearTimeout(restTimer);
      restTimer = setTimeout(() => finishScroll(true), 150);
    }
  }

  function portChanged(view, quiet = false) {
    if (!height(view) || closed || document.hidden) return false;
    if (bounds && view.top === bounds.top && view.bottom === bounds.bottom &&
        view.before === bounds.before && view.after === bounds.after &&
        chat.clientWidth === bounds.width) return false;
    const old = excess;
    if (!quiet) changing();
    sizeReserve(view);
    if (!scrolling && bounds) {
      if (anchor) restore(anchor, view);
      else setPosition(position);
      if (!quiet && beyond(view) > old) advance(view);
    }
    remember(view);
    return true;
  }
  function placeOpening(view) {
    if (font === "waiting" || opening === undefined || !height(view) || closed || document.hidden) return false;
    const target = opening;
    if (target?.message && !target.message.isConnected) return false;
    if (target?.piece && !target.piece.isConnected) return false;
    setPosition(target?.message ? chat.scrollTop + top(target.message) - view.top - target.offset
      : target?.capped ? 0 : target?.piece ? rest(target, view) : endRest(view));
    remember(view);
    if (font === "settled") opening = undefined;
    opened = true;
    sheet.style.visibility = "";
    return true;
  }
  function turnLeaf(line, view, animate) {
    stop();
    if (!line.isConnected) return;
    const before = chat.scrollTop, from = anchor;
    const { node, shift } = lineBox(line, view);
    const lineTop = top(line);
    // A day-head chooses the initial placement. The sent row keeps that
    // position if earlier messages later move the day-head.
    leaf = { line, shift: shift + lineTop - top(node) };
    sizeReserve(view);
    setPosition(chat.scrollTop + top(line) - view.top - leaf.shift);
    const previous = from && document.getElementById(from.id);
    const distance = previous ? from.offset + view.top - top(previous) : chat.scrollTop - before;
    const dy = Math.sign(distance) * Math.min(height(view), Math.abs(distance));
    if (animate && dy && !reduced() && !document.hidden) {
      animation = sheet.animate([{ transform: "translateY(" + dy + "px)" }, { transform: "none" }],
        { duration: Math.min(420, 140 + Math.abs(dy) / 2), easing: "cubic-bezier(.2,0,0,1)" });
      animation.onfinish = () => {
        animation = undefined;
        changed();
      };
    }
    opened = true;
    opening = undefined;
    sheet.style.visibility = "";
  }
  function stop() {
    if (!animation) return;
    const dy = translation();
    animation.cancel();
    animation = undefined;
    setPosition(chat.scrollTop - dy);
    const view = port();
    if (height(view)) remember(view);
  }
  function refreshPort() {
    const view = port();
    const resized = portChanged(view);
    if ((!opened && placeOpening(view)) || resized) changed();
  }
  function show() {
    const view = port();
    if (closed || document.hidden || !height(view)) return;
    if (turn) {
      const line = turn;
      turn = undefined;
      turnLeaf(line, view, false);
      remember(view);
      changed();
    } else if (placeOpening(view)) changed();
  }
  new ResizeObserver(refreshPort).observe(chat);
  window.visualViewport?.addEventListener("resize", refreshPort);
  window.visualViewport?.addEventListener("scroll", refreshPort);
  chat.addEventListener("scroll", () => {
    const view = port();
    if (portChanged(view)) { changed(); return; }
    if (chat.scrollTop === position || !height(view)) return;
    stop();
    ownerScroll();
    remember(view);
    changed();
  }, { capture: true, passive: true });
  chat.addEventListener("scrollend", () => finishScroll(true));
  for (const event of ["pointerdown", "pointermove", "keydown", "wheel", "touchstart"])
    document.addEventListener(event, (event) => { if (event.isTrusted && animation) { stop(); changed(); } }, { capture: true, passive: true });

  return {
    port,
    keep(change, quiet = false) {
      if (depth) return change(following && !scrolling && !held() && !closed);
      depth++;
      let result;
      try {
        const view = port(), visible = height(view) && !closed && !document.hidden;
        if (visible) {
          if (!portChanged(view, quiet) && chat.scrollTop !== position) ownerScroll();
          remember(view);
        }
        const old = excess, saved = anchor;
        if (!quiet) changing();
        result = change(Boolean(visible && following && !scrolling && !held()));
        if (visible) {
          const next = port();
          sizeReserve(next);
          if (turn) {
            const line = turn;
            turn = undefined;
            turnLeaf(line, next, true);
          } else if (!scrolling) {
            restore(saved, next);
            if (!quiet && beyond(next) > old) advance(next);
          }
          remember(next);
        }
      } finally {
        depth--;
      }
      if (!quiet) changed();
      return result;
    },
    arm(submission) { crossing = submission; },
    disarm() { crossing = undefined; },
    cross(submission, line) {
      if (crossing !== submission) return false;
      crossing = undefined;
      turn = line;
      return true;
    },
    open(target, { initial = false } = {}) {
      if (initial && (opened || turn)) return;
      if (target?.message) crossing = undefined;
      opening = target;
      stop();
      if (placeOpening(port())) changed();
    },
    go(target) {
      crossing = opening = undefined;
      stop();
      const view = port();
      if (!height(view)) return;
      finishScroll(false);
      changing();
      setPosition(rest(target, view));
      retireLeaf(view);
      remember(view);
      changed();
    },
    hold() {
      const view = port();
      if (closed || (!bounds && !height(view))) return;
      stop();
      if (height(view) && !portChanged(view, true) && chat.scrollTop !== position) ownerScroll();
      finishScroll(false);
      if (height(view)) remember(view);
      closed = { anchor, following, scroll: position };
    },
    release() {
      const view = port();
      if (document.hidden || !height(view)) return false;
      if (!closed) { show(); return false; }
      const previous = closed;
      closed = undefined;
      changing();
      sizeReserve(view);
      if (turn) {
        const line = turn;
        turn = undefined;
        turnLeaf(line, view, false);
      } else if (previous.following && !held()) return true;
      else {
        setPosition(previous.scroll);
        restore(previous.anchor, view);
      }
      remember(view);
      changed();
      return false;
    },
    fonts(state) {
      font = state;
      if (placeOpening(port())) changed();
    },
    moving() { return Boolean(animation); },
    show,
    hide() {
      stop();
      finishScroll(false);
    },
  };
}
