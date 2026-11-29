"""check every scenario against the android parsers' rules and the server's cross-route invariants.

from this directory: python3 -I check.py. prints "no problems" or the problems.
"""

import hashlib
import json
import re
import uuid
from urllib.parse import quote
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "scenarios"
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
# two encoders (shapes.md, encodings): pydantic writes a returned datetime as Z, microseconds dropped
# when zero; a string the server formats itself keeps isoformat()'s +00:00; a source observation
# is _utc, always microseconds and Z (citation_sources.py:38-45).
PYDANTIC = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d{6})?Z")
ISOFORMAT = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d{6})?\+00:00")
OBSERVED = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{6}Z")
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
          "november", "december"]
DAY_DATE = re.compile(r"\b(" + "|".join(w[:3] for w in WEEKDAYS) + r")[a-z]*,? (\d{1,2}) ("
                      + "|".join(m[:3] for m in MONTHS) + r")[a-z]*\b(?: (\d{4}))?", re.I)
# a citation is prose beside its claim (0124:28): a link glued to the word before it renders as
# "marta.marta’s email", since MessageMarkdown.kt draws only the label (MessageMarkdown.kt:301-305).
GLUED_CITATION = re.compile(r"[^\s(]\[[^\]]*\]\(#source-\d+\)|\]\(#source-\d+\)[^\s).,;:]")
CHOICES = {"ALLOW_ONCE", "DENY_ONCE", "ALLOW_AUDIENCE_ALWAYS", "ALLOW_RESOURCE_ALWAYS", "ALLOW_OWNER_ALWAYS",
           "ALLOW_TOOL_ALWAYS"}
ITEM_KEYS = ["id", "role", "source", "at", "text", "workspace_block", "ref", "present", "sources", "artifact_links",
             "drafts", "draft_revision_id", "draft_revision_error", "files", "proposals"]
problems = []


def bad(where, what):
    problems.append(f"{where}: {what}")


def canonical(v):
    return isinstance(v, str) and UUID.fullmatch(v) is not None and str(uuid.UUID(v)) == v


def instant(v):
    # java Instant.parse, which reads Z and +00:00 alike (shapes.md, encodings)
    return datetime.fromisoformat(v.replace("Z", "+00:00"))


def form(where, what, value, pattern):
    if not isinstance(value, str) or not pattern.fullmatch(value):
        bad(where, f"{what} {value!r} is not in its route's form")


def first_line(text):
    # a todo result's label (native_journal.py:1723-1725)
    return next((line.strip()[:120] for line in text.splitlines() if line.strip()), "")


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from strings(v)


def check_words(where, body):
    for s in strings(body):
        # every weekday beside a date names that date's weekday; the fixtures' dates run from
        # november 2026, so a month before november without a year is 2027
        for m in DAY_DATE.finditer(s):
            month = [x[:3] for x in MONTHS].index(m.group(3)[:3].lower()) + 1
            year = int(m.group(4)) if m.group(4) else (2026 if month >= 11 else 2027)
            actual = WEEKDAYS[date(year, month, int(m.group(2))).weekday()]
            if not actual.startswith(m.group(1)[:3].lower()):
                bad(where, f"{m.group(0)!r}: {m.group(2)} {m.group(3)} {year} is a {actual}")
        for m in GLUED_CITATION.finditer(s):
            bad(where, f"a citation glued to its neighbour: {m.group(0)!r}")


def check_item(where, item):
    if list(item) != ITEM_KEYS:
        bad(where, f"item keys {list(item)}")
    if not canonical(item["id"]):
        bad(where, "item id")
    form(where, "message at", item["at"], PYDANTIC)
    if item["role"] not in ("owner", "assistant"):
        bad(where, "role")
    src = item["source"]
    if item["role"] == "owner" and src != "web":
        bad(where, "owner source")
    if item["role"] == "assistant" and src not in ("native_final", "native_failure", "native_progress",
                                                    "workspace_block"):
        bad(where, "assistant source")
    if (src == "native_final") != (item["sources"] is not None):
        bad(where, "sources null iff not a native final")
    for s in item["sources"] or []:
        if set(s) != {"slot", "kind", "state"} or s["kind"] not in ("mail", "event") or \
                s["state"] not in ("available", "unavailable"):
            bad(where, f"source meta {s}")
    b = item["workspace_block"]
    if (src == "workspace_block") != (b is not None):
        bad(where, "block iff workspace_block")
    if b is not None:
        if set(b) != {"id", "revision", "product", "operation", "reason", "state", "remedy", "retry_at"} or \
                b["id"] != item["id"] or not isinstance(b["revision"], int):
            bad(where, f"block {b}")
        if b["state"] not in ("waiting", "needs_owner", "checking", "resolved", "denied", "superseded"):
            bad(where, "block state")
        if b["remedy"] not in ("wait", "answer_google", "reconnect", "verify", "none"):
            bad(where, "block remedy")
        if b["retry_at"] is not None:
            # jsonb_build_object renders a timestamptz with postgres's offset (home_reads.py:86-90)
            form(where, "block retry_at", b["retry_at"], ISOFORMAT)
    for d in item["drafts"]:
        if set(d) != {"request_id", "create_action_id", "subject", "editable", "send_requested"} or \
                not canonical(d["create_action_id"]):
            bad(where, f"draft {d}")
    for f in item["files"]:
        if set(f) != {"id", "name", "state", "media_type", "unavailable", "disposition"} or not canonical(f["id"]):
            bad(where, f"file {f}")
        if f["state"] not in ("staged", "filing", "uncertain", "created", "filed", "unavailable"):
            bad(where, "file state")
    for p in item["proposals"]:
        for k in ("action_id", "status", "title", "detail"):
            if not isinstance(p.get(k), str):
                bad(where, f"proposal {k}")
        if p["status"] in ("awaiting_approval", "queued", "executing"):
            bad(where, "an unsettled proposal cannot be projected after 0132")
    for link in item["artifact_links"]:
        if link.get("kind") != "view" or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", link["rev"]):
            bad(where, f"artifact link {link}")
    if item["ref"] is not None and item["ref"].get("kind") not in ("todo", "proposal", "file", "drive_file", "view"):
        bad(where, "ref kind")


def tracked(item):
    return item["role"] == "assistant" and item["source"] != "native_progress"


def check_page(where, page):
    if list(page) != ["items", "next_before", "new", "new_total", "owed", "owed_total"]:
        bad(where, f"page keys {list(page)}")
    for i, item in enumerate(page["items"]):
        check_item(f"{where}#{i}", item)
    order = [(instant(i["at"]), i["id"]) for i in page["items"]]
    if order != sorted(order):
        bad(where, "items not ascending")
    ids = [i["id"] for i in page["items"]]
    if len(set(ids)) != len(ids):
        bad(where, "duplicate items")
    for key in ("new", "owed"):
        if not all(canonical(x) for x in page[key]) or len(set(page[key])) != len(page[key]):
            bad(where, f"{key} ids")
    tracked_ids = {i["id"] for i in page["items"] if tracked(i)}
    if not set(page["new"]) <= tracked_ids or len(page["new"]) > page["new_total"]:
        bad(where, "new not within tracked items or over total")
    if len(page["owed"]) != page["owed_total"]:
        bad(where, "owed total")
    if page["next_before"] is not None:
        stamp, kind, ident = page["next_before"].split("~")
        first = page["items"][0]
        form(where, "cursor stamp", stamp, ISOFORMAT)
        if kind != "message" or ident != first["id"] or instant(stamp) != instant(first["at"]):
            bad(where, "cursor must name the page's oldest item")


def token(items):
    if not items:
        return hashlib.sha256(b"").hexdigest()
    head = max(items, key=lambda i: (instant(i["at"]), i["id"]))
    at = instant(head["at"]).isoformat()
    return hashlib.sha256(f"{at}~{head['id']}~{len(items)}".encode()).hexdigest()


def check_presence(where, body):
    keys = {"as_of", "state", "until", "reason", "draining", "work", "you", "queued", "workers", "owed", "chat"}
    if set(body) != keys:
        bad(where, "presence keys")
        return
    form(where, "presence as_of", body["as_of"], ISOFORMAT)
    if body["until"] is not None:
        form(where, "presence until", body["until"], ISOFORMAT)
    state = body["state"]
    if state not in ("idle", "queued", "working", "standby", "retrying", "paused"):
        bad(where, "state")
    if (state == "standby") != (body["reason"] in ("quota", "unavailable")) or \
            (state != "standby" and body["reason"] is not None):
        bad(where, "reason")
    if state == "retrying" and body["until"] is None:
        bad(where, "retrying needs until")
    w = body["work"]
    if w is not None:
        if (w["activity"] is None) != (w["mode"] is None) or (w["mode"] not in (None, "read", "write")):
            bad(where, "work mode")
        form(where, "work since", w["since"], ISOFORMAT)
    if not (state == "paused" or w is None or state == "working"):
        bad(where, "work outside working")
    if state == "working" and w is None:
        bad(where, "working without work")
    if body["draining"] != (state == "paused" and w is not None):
        bad(where, "draining")
    y = body["you"]
    if y is not None and (y["state"] == "idle" or y["ahead"] < 0):
        bad(where, "you")
    for o in body["owed"]:
        if o["kind"] == "google":
            if o["href"] is not None:
                bad(where, "google href")
        elif o["kind"] in ("approval", "owner_input"):
            if not (o["href"].startswith("/m/") and canonical(o["href"][3:])):
                bad(where, "owed href")
        else:
            bad(where, "owed kind")


def check_source(where, body):
    if body["state"] != "available":
        return
    for k in ("kind", "observed_at", "coverage", "fields", "segments", "focus", "original_url"):
        if k not in body:
            bad(where, f"source {k}")
    form(where, "source observed_at", body["observed_at"], OBSERVED)
    for s in body["segments"]:
        form(where, "segment observed_at", s["observed_at"], OBSERVED)
        if s["end"] - s["start"] != len(s["text"].encode()):
            bad(where, "segment bytes")
        f = body["focus"]
        if f and not (s["start"] <= f["start"] < f["end"] <= s["end"]):
            bad(where, "focus outside segment")
    if (body["focus"] is not None) != (body["coverage"]["passage"] == "matched"):
        bad(where, "passage and focus")


def check_approvals(where, body, now):
    if not isinstance(body, list) or len(body) > 1:
        bad(where, "approvals list")
    for r in body:
        if set(r) != {"id", "product", "operation", "prompt", "choices", "expires_at"} or not canonical(r["id"]):
            bad(where, "round keys")
        if r["product"] not in ("gmail", "calendar", "drive", "docs"):
            bad(where, "product")
        values = [c["value"] for c in r["choices"]]
        if not set(values) <= CHOICES or not {"ALLOW_ONCE", "DENY_ONCE"} <= set(values):
            bad(where, "choices")
        # display() formats it itself (workspace_mcp.py:479); the list annotation passes strings through
        form(where, "round expires_at", r["expires_at"], ISOFORMAT)
        exp = instant(r["expires_at"])
        if not 0 < (exp - now).total_seconds() <= 120:
            bad(where, f"expiry must be within the server's 120 s of now, got {(exp - now).total_seconds()}")
        if any((ord(c) < 32 and c not in "\n\t") or 127 <= ord(c) <= 159 for c in r["prompt"]):
            bad(where, "prompt chars")


for scen in sorted(p for p in ROOT.iterdir() if p.is_dir()):
    doc = json.loads((scen / "scenario.json").read_text())
    now = instant(doc["now"])
    if doc["now"] != "2026-11-28T14:30:00Z" or set(doc) != {"now", "routes"}:
        bad(scen.name, "now or keys")
    bodies = {}
    for route in doc["routes"]:
        for e in route["then"]:
            if not set(e) <= {"status", "etag", "body", "holdMillis"}:
                bad(scen.name, f"entry keys {e}")
            st = e["status"]
            if not (100 <= st <= 599) or st in (401, 403) or 300 <= st <= 399:
                bad(scen.name, f"the rig refuses status {st}")
            if "body" in e:
                bodies[e["body"]] = json.loads((scen / e["body"]).read_text())
    on = {r["on"]: r["then"] for r in doc["routes"]}
    pages_by_file = {}
    for name, body in bodies.items():
        check_words(f"{scen.name}/{name}", body)
        if name.startswith("messages"):
            check_page(f"{scen.name}/{name}", body)
            pages_by_file[name] = body
        elif name.startswith("presence"):
            check_presence(f"{scen.name}/{name}", body)
        elif name.startswith("source"):
            check_source(f"{scen.name}/{name}", body)
        elif name.startswith("approvals"):
            check_approvals(f"{scen.name}/{name}", body, now)
        elif name == "receipt.json":
            m = body["message"]
            check_item(f"{scen.name}/receipt", m)
            if body["id"] != m["id"] or m["role"] != "owner" or m["source"] != "web":
                bad(scen.name, "receipt")
            typed = (scen / "typed.txt").read_text()
            if typed != m["text"]:
                bad(scen.name, "typed words differ from the receipt")
            if instant(m["at"]) <= now:
                bad(scen.name, "receipt must be after now")
    # every message the scenario serves, per variant, agrees with presence and with itself
    head = on.get("GET /api/messages", [])
    older_routes = [k for k in on if k.startswith("GET /api/messages?before=")]
    pres = on.get("GET /api/presence", [])
    for n, entry in enumerate(head):
        hp = pages_by_file[entry["body"]]
        variant = list(hp["items"])
        if hp["next_before"]:
            key = f"GET /api/messages?before={quote(hp['next_before'], safe="_-!.~'()*")}"
            if key not in on:
                bad(scen.name, "missing older page route")
            else:
                older = on[key]
                # an older page variant pairs with the head variant of the same server state
                matching = [pages_by_file[e["body"]] for e in older if pages_by_file[e["body"]]["owed"] == hp["owed"]]
                if not matching:
                    bad(scen.name, "no older page agrees with this head page")
                    continue
                op = matching[0]
                variant = op["items"] + variant
                if op["new_total"] != hp["new_total"]:
                    bad(scen.name, "older and head pages disagree on new_total")
        if pres:
            pe = pres[min(n, len(pres) - 1)]
            pb = bodies[pe["body"]]
            if pb["chat"] != token(variant if hp["next_before"] is None or older_routes else hp["items"]):
                bad(scen.name, f"chat token disagrees with messages read {n + 1}")
            hrefs = [o["href"][3:] for o in pb["owed"] if o["kind"] != "google"]
            if hrefs != hp["owed"]:
                bad(scen.name, f"presence owed disagrees with page owed at read {n + 1}")
            google = any(o["kind"] == "google" for o in pb["owed"])
            if google != bool(bodies.get("approvals.json")):
                bad(scen.name, "google owed iff a round is open")
            if pb["you"] is not None and not any(i["role"] == "owner" for i in variant):
                bad(scen.name, "you without an owner message")
        owed_items = [i for i in variant if i["id"] in set(hp["owed"])]
        if len(owed_items) != len(hp["owed"]) and hp["next_before"] is None:
            bad(scen.name, "owed id not served")
        for i in owed_items:
            if not (i["source"] == "native_final" or (i["workspace_block"] or {}).get("state") == "needs_owner"):
                bad(scen.name, "owed row is neither a final nor an open block")
        owed_order = sorted(owed_items, key=lambda i: (instant(i["at"]), i["id"]), reverse=True)
        if [i["id"] for i in owed_order] != [x for x in hp["owed"] if x in {i["id"] for i in owed_items}]:
            bad(scen.name, "owed not newest first")
        # settlement restamps only the inputs a final names (native_journal.py:1861, 2018), so an
        # earlier final stays owed beside a later one when the later attempt omits its wait.
        key = lambda i: (instant(i["at"]), i["id"])
        owed_finals = [i for i in owed_items if i["source"] == "native_final"]
        for i in owed_finals:
            # an owner_input wait is a needs_input or partial question (terminal.py:202-205, 263-279)
            needs = re.fullmatch(r"(?:(?:.+)\n\n)?i need one detail: [^\n]+", i["text"], re.S)
            partial = i["text"].startswith("partial result — ") and i["text"].count("\n\n") >= 2
            if not (needs or partial):
                bad(scen.name, f"owed final {i['id'][:8]} is not rendered as a needs_input or partial question")
            # this content's convention: the server needs only that no pending owner message is
            # newer (home_reads.py:161-166), and the page does not carry request states.
            if any(o["role"] == "owner" and key(o) > key(i) for o in variant):
                bad(scen.name, f"read {n + 1}: owed final {i['id'][:8]} has an owner message after it")
        open_blocks = {i["id"] for i in variant if (i["workspace_block"] or {}).get("state") == "needs_owner"}
        if not open_blocks <= set(hp["owed"]):
            bad(scen.name, f"read {n + 1}: a needs_owner block is not owed")
        # a round is recorded as a consent_required block before it shows (workspace_mcp.py:617-623,
        # workspace_consent.py:58-69); a choice or an expiry moves it on, revision + 1.
        rounds = bodies.get("approvals.json") or []
        asking = [i for i in variant if (i["workspace_block"] or {}).get("reason") == "consent_required"
                  and i["workspace_block"]["state"] == "needs_owner"]
        if bool(asking) != bool(rounds):
            bad(scen.name, "a consent_required block needs_owner exactly while a round is live")
        for r in rounds:
            opened = instant(r["expires_at"]).timestamp() - 120
            mine = [i for i in asking if i["workspace_block"]["operation"] == r["operation"]
                    and i["workspace_block"]["product"] == r["product"] and i["workspace_block"]["revision"] == 1
                    and i["workspace_block"]["remedy"] == "answer_google"
                    and 0 <= instant(i["at"]).timestamp() - opened <= 1]
            if len(mine) != 1:
                bad(scen.name, "a live round has no block recorded as it opened")
            # the model is blocked in the round's tool call: no commentary or final follows it
            later = [i for i in variant if instant(i["at"]).timestamp() > opened and i not in mine]
            if later:
                bad(scen.name, f"rows after the round opened: {[i['id'][:8] for i in later]}")
        key_at = lambda i: instant(i["at"]).timestamp()
        for i in variant:
            b = i["workspace_block"] or {}
            if b.get("reason") == "consent_expired":
                if b["revision"] < 2:
                    bad(scen.name, f"block {i['id'][:8]} expired at revision {b['revision']}")
                after = [f for f in variant if f["source"] == "native_final" and key_at(f) > key_at(i)]
                if after and key_at(after[0]) - key_at(i) < 120:
                    bad(scen.name, f"block {i['id'][:8]} reported expired within 120 s of opening")
            if b.get("state") == "checking" and b["revision"] < 2:
                bad(scen.name, f"block {i['id'][:8]} checking at revision 1")
        # a replaced grant fences every source recorded under the old one (citation_sources.py:602-609)
        if any((i["workspace_block"] or {}).get("reason") == "source_changed" for i in variant):
            slots = [s for i in variant for s in (i["sources"] or [])]
            if any(s["state"] != "unavailable" for s in slots):
                bad(scen.name, "a replaced grant left a source available")
    # presence sequences: an attempt arms after a read that saw none; a round opens inside the work
    seq = [bodies[e["body"]] for e in pres if "body" in e]
    for a, b in zip(seq, seq[1:]):
        if a["work"] is None and b["work"] is not None and instant(b["work"]["since"]) <= instant(a["as_of"]):
            bad(scen.name, "work armed before a read that saw no work")
    for body in seq:
        if body["work"] is not None and instant(body["work"]["since"]) > instant(body["as_of"]):
            bad(scen.name, "work since after as_of")
    if "approvals.json" in bodies:
        for r in bodies["approvals.json"]:
            opened = instant(r["expires_at"]).timestamp() - 120
            for body in seq:
                if opened > instant(body["as_of"]).timestamp():
                    bad(scen.name, "round opened after presence saw it")
                if body["work"] is not None and opened <= instant(body["work"]["since"]).timestamp():
                    bad(scen.name, "round opened before or with its attempt")
    # GET /api/messages/{id} answers the page's own item
    served_items = {i["id"]: i for p in pages_by_file.values() for i in p["items"]}
    for on_key, then in on.items():
        m = re.fullmatch(r"GET /api/messages/(" + UUID.pattern + ")", on_key)
        if m:
            one = bodies[then[0]["body"]]
            check_item(f"{scen.name}/{then[0]['body']}", one)
            if served_items.get(m.group(1)) != one:
                bad(scen.name, f"{then[0]['body']} differs from the page item")
    # todos. a todo a served row names is served too, so hours and the apparatus can name it.
    index = bodies.get("todos.json")
    listed_ids = [i["id"] for i in index["items"]] if index else []
    if index:
        form(scen.name, "todo index as_of", index["as_of"], PYDANTIC)
        if index["offset"] != 0 or index["total"] != len(set(listed_ids)) or not all(map(canonical, listed_ids)):
            bad(scen.name, "todo index")
    for t in {i["ref"]["id"] for i in served_items.values() if (i["ref"] or {}).get("kind") == "todo"}:
        if t not in listed_ids or f"GET /api/todos/{t}" not in on or f"GET /api/todos/{t}/results" not in on:
            bad(scen.name, f"a row names todo {t[:8]}, which the scenario does not serve")
    records = {}
    for on_key, then in on.items():
        m = re.fullmatch(r"GET /api/todos/(" + UUID.pattern + ")", on_key)
        if m:
            body = bodies[then[0]["body"]]
            rec = records[m.group(1)] = body["record"]
            if rec["id"] != m.group(1) or rec["id"] not in listed_ids:
                bad(scen.name, "todo record")
            # model_dump(mode="json") (home_http.py:413-418)
            for k in ("created_at", "updated_at", "wake_at"):
                if k != "wake_at" or rec[k] is not None:
                    form(scen.name, f"todo {k}", rec[k], PYDANTIC)
            form(scen.name, "todo as_of", body["as_of"], PYDANTIC)
            # creation sets both to one instant (work.py:279); a write is never undone in time
            if instant(rec["created_at"]) > instant(rec["updated_at"]):
                bad(scen.name, f"todo {rec['id'][:8]} updated before it was created")
    chat = sorted(served_items.values(), key=lambda i: (instant(i["at"]), i["id"]))
    settles = ("native_final", "native_failure")
    for on_key, then in on.items():
        m = re.fullmatch(r"GET /api/todos/(" + UUID.pattern + ")/results", on_key)
        if not m:
            continue
        ref = {"kind": "todo", "id": m.group(1)}
        body = bodies[then[0]["body"]]
        for r in body["items"]:
            form(scen.name, "result at", r["at"], PYDANTIC)
            item = served_items.get(r["message_id"])
            if item is None:
                bad(scen.name, f"todo result names an unserved message {r['label']}")
                continue
            # only answered and partial carry a todo result (terminal.py:84-100), and the page
            # projects it as the reply's ref (home_reads.py:91-93)
            if item["ref"] != ref:
                bad(scen.name, f"result {item['id'][:8]} lacks its todo ref")
            if "i need one detail: " in item["text"] or item["source"] != "native_final":
                bad(scen.name, f"result {item['id'][:8]} is not an answered or partial final")
            if r["at"] != item["at"]:
                bad(scen.name, "result at differs from its message")
            if r["label"] != first_line(item["text"]):
                bad(scen.name, f"result {item['id'][:8]} label {r['label']!r} is not its first line")
        order = [(instant(r["at"]), r["message_id"]) for r in body["items"]]
        if order != sorted(order, reverse=True):
            bad(scen.name, "results not newest first")
        listed = {r["message_id"] for r in body["items"]}
        for item in served_items.values():
            if item["source"] == "native_final" and item["ref"] == ref and item["id"] not in listed:
                bad(scen.name, f"final {item['id'][:8]} carries the todo ref but is not a result")
    # a final's todo ref is a result, and a result needs an origin (native_journal.py:1655-1703):
    # the question typed the todo's ref, or the attempt answering it created the todo. a wake
    # origin has no fixture, so it is not accepted here.
    for item in chat:
        ref = item["ref"]
        if item["source"] not in settles or (ref or {}).get("kind") != "todo":
            continue
        earlier = chat[:chat.index(item)]
        request = None
        for i in reversed(earlier):
            if i["role"] == "owner":
                request = i
                break
            if i["source"] in settles:
                break
        if request is not None and request["ref"] == ref:
            continue
        settled = [i for i in earlier if i["source"] in settles]
        floor = request or (settled[-1] if settled else None)
        rec = records.get(ref["id"])
        if rec is None or not ((floor is None or instant(floor["at"]) < instant(rec["created_at"]))
                               and instant(rec["created_at"]) < instant(item["at"])):
            bad(scen.name, f"final {item['id'][:8]} carries todo {ref['id'][:8]} with no origin: its "
                           "question names no todo, and the todo was not created inside its attempt")


def canonical_json_bytes(body):
    # rfc 8785 for these bodies: ascii keys, no floats (make.py `canonical`)
    return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


# presence etags are the server's (home_http.py:242-253), and a test's turns never give one
# etag two bodies on a route (Fixtures.kt `representations`).

dirs = sorted(p for p in ROOT.iterdir() if p.is_dir())
for scen in dirs:
    group = [d for d in dirs if d == scen or d.name.startswith(scen.name + "-")]
    if any(scen.name.startswith(o.name + "-") for o in dirs):
        continue  # a turn, checked with the scenario it turns from
    seen = {}
    for d in group:
        doc = json.loads((d / "scenario.json").read_text())
        for route in doc["routes"]:
            for e in route["then"]:
                if "etag" not in e:
                    continue
                data = (d / e["body"]).read_bytes()
                body = json.loads(data)
                if route["on"] == "GET /api/presence":
                    tag = hashlib.sha256(canonical_json_bytes({k: v for k, v in body.items() if k != "as_of"})).hexdigest()
                    if tag != e["etag"]:
                        bad(d.name, f"presence etag is not the server's for {e['body']}")
                known = seen.setdefault((route["on"], e["etag"]), data)
                if known != data:
                    bad(d.name, f"etag {e['etag'][:8]} names two bodies across {scen.name}'s turns")

print("\n".join(problems) or "no problems")
