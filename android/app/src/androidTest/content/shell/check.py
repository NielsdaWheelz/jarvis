"""check the shell scenarios against the server's shapes and the android parsers. prints ok or the problems.

from this directory: python3 -I check.py scenarios
"""

import hashlib
import json
import re
import sys
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(sys.argv[1])
NOW = "2026-11-28T14:30:00Z"
problems = []


def check(ok, what):
    if not ok:
        problems.append(what)


def canonical(value):
    try:
        return str(uuid.UUID(value)) == value
    except (ValueError, TypeError, AttributeError):
        return False


def plus_time(value):  # a string the server formats with isoformat(): presence, the consent round, cursors
    return isinstance(value, str) and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d{6})?\+00:00", value)


def z_time(value):  # a datetime a handler returns, written by pydantic's json mode
    return isinstance(value, str) and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d{6})?Z", value)


def instant(value):
    return datetime.fromisoformat(value)


PAGE_KEYS = ["items", "next_before", "new", "new_total", "owed", "owed_total"]  # home_reads.py:345-352
ITEM_KEYS = ["id", "role", "source", "at", "text", "workspace_block", "ref", "present", "sources", "artifact_links",
             "drafts", "draft_revision_id", "draft_revision_error", "files", "proposals"]  # home_reads.py:82-148, 341-342
PRESENCE_KEYS = ["as_of", "state", "until", "reason", "draining", "work", "you", "queued", "workers", "owed", "chat"]
ROUND_KEYS = ["id", "product", "operation", "prompt", "choices", "expires_at"]  # workspace_mcp.py:470-480
CHOICES = {"ALLOW_ONCE", "DENY_ONCE", "ALLOW_AUDIENCE_ALWAYS", "ALLOW_RESOURCE_ALWAYS", "ALLOW_OWNER_ALWAYS",
           "ALLOW_TOOL_ALWAYS"}  # workspace_mcp.py:148-157
FAILURES = {503: {"detail": "unavailable"},  # home_http.py:184
            426: {"detail": "reload the jarvis viewer or update the android app"}}  # home_http.py:167-171
BANNED = re.compile(r"\b(back|refresh|cancel|seen)\b", re.IGNORECASE)


def check_item(m, where):
    check(list(m) == ITEM_KEYS, f"{where}: item keys")
    check(canonical(m["id"]) and m["role"] in {"owner", "assistant"}, f"{where}: id, role")
    check(z_time(m["at"]), f"{where}: `at` {m['at']} is not pydantic's Z form")
    check(m["sources"] is None if m["source"] != "native_final" else isinstance(m["sources"], list),
          f"{where}: sources only on a final")
    for slot in m["sources"] or []:
        check(list(slot) == ["slot", "kind", "state"] and slot["kind"] in {"mail", "event"}
              and slot["state"] in {"available", "unavailable"}, f"{where}: source slot")
    markers = {int(n) for n in re.findall(r"\(#source-([1-9][0-9]*)\)", m["text"])}
    check(markers <= {s["slot"] for s in m["sources"] or []}, f"{where}: a citation names no slot")
    for d in m["drafts"]:
        check(canonical(d["create_action_id"]) and canonical(d["request_id"]), f"{where}: draft ids")
    check(not BANNED.search(m["text"]), f"{where}: a message says back, refresh, cancel or seen")


def check_page(body, where):
    """ChatShown.kt:42-49, 133-154; the server's order and counts."""
    check(list(body) == PAGE_KEYS, f"{where}: page keys")
    items = body["items"]
    for m in items:
        check_item(m, f"{where} {m['id'][:8]}")
    check(len(items) <= 50 and body["next_before"] is None, f"{where}: one whole page")
    stamps = [(instant(m["at"]), m["id"]) for m in items]
    check(stamps == sorted(stamps) and len({m["id"] for m in items}) == len(items), f"{where}: oldest first, unique")
    tracked = [m["id"] for m in items if m["role"] == "assistant" and m["source"] != "native_progress"]
    check(set(body["new"]) <= set(tracked) and body["new"] == [i for i in tracked if i in body["new"]],
          f"{where}: new is tracked, in chat order")
    check(body["new_total"] >= len(body["new"]) and body["owed_total"] == len(body["owed"]), f"{where}: totals")
    for key in ("new", "owed"):
        check(all(canonical(i) for i in body[key]) and len(set(body[key])) == len(body[key]), f"{where}: {key} ids")
    by_id = {m["id"]: m for m in items}
    owed = [by_id[i] for i in body["owed"] if i in by_id]
    check([(instant(m["at"]), m["id"]) for m in owed] == sorted(((instant(m["at"]), m["id"]) for m in owed), reverse=True),
          f"{where}: owed newest first")
    for m in owed:
        # terminal.py:204-207, 271-280: an owner_input wait needs a rendered needs_input or partial question
        paragraphs = m["text"].split("\n\n")
        rendered = (paragraphs[-1].startswith("i need one detail: ")
                    or (m["text"].startswith("partial result — ") and len(paragraphs) >= 3))
        if m["source"] == "workspace_block":  # home_reads.py:166-169: every needs_owner block is owed
            check(m["workspace_block"]["state"] == "needs_owner", f"{where} {m['id'][:8]}: an owed block does not need the owner")
            continue
        check(m["source"] == "native_final" and rendered, f"{where} {m['id'][:8]}: an owed final is not rendered as asking")


def check_presence(body, where):
    """Presence.kt:137-182, and the server's forms (presence.py:242-264)."""
    check(list(body) == PRESENCE_KEYS, f"{where}: presence keys")
    phase = body["state"]
    check(phase in {"idle", "queued", "working", "standby", "retrying", "paused"}, f"{where}: state")
    check(plus_time(body["as_of"]), f"{where}: as_of is not isoformat's +00:00")
    check(body["until"] is None or plus_time(body["until"]), f"{where}: until is not isoformat's +00:00")
    if phase == "standby" and body["until"] is not None:
        check("." not in body["until"], f"{where}: a quota reset is whole seconds (provider_runtime codex_control.py:1251)")
    check((body["reason"] in {"quota", "unavailable"}) if phase == "standby" else body["reason"] is None, f"{where}: reason")
    check(body["reason"] != "unavailable" or body["until"] is None, f"{where}: unavailable has no reset (kernel.py:144-148)")
    check(phase != "retrying" or body["until"] is not None, f"{where}: retrying needs until")
    w = body["work"]
    if w is not None:
        check(list(w) == ["since", "triggers", "activity", "mode"] and plus_time(w["since"]), f"{where}: work")
        check((w["mode"] is None) if w["activity"] is None else w["mode"] in {"read", "write"}, f"{where}: mode")
        order = ["you", "mail", "todo", "result"]  # the server never sends recovery (presence.py:31-38)
        check(w["triggers"] == [t for t in order if t in w["triggers"]], f"{where}: triggers")
    check(phase == "working" if w is not None else phase != "working", f"{where}: work iff working")
    check(body["draining"] is False, f"{where}: draining is unreachable (shapes.md)")
    if body["you"] is not None:
        check(body["you"]["state"] in {"queued", "working", "standby", "retrying", "paused"} and body["you"]["ahead"] >= 0,
              f"{where}: you")
    check(body["queued"]["you"] >= 0 and body["queued"]["other"] >= 0 and body["workers"] >= 0, f"{where}: counts")
    for entry in body["owed"]:
        if entry["kind"] == "google":
            check(entry["href"] is None, f"{where}: google href")
        else:  # only owner_input is produced (home_reads.py:150-179)
            identifier = entry["href"].removeprefix("/m/")
            check(entry["kind"] == "owner_input" and entry["href"] == f"/m/{identifier}" and canonical(identifier),
                  f"{where}: owed entry")


def check_round(body, where, now):
    """workspace_mcp.py:470-480, 520-530; Workspace.kt:55-71."""
    check(isinstance(body, list) and len(body) <= 1, f"{where}: at most one round")
    for r in body:
        check(list(r) == ROUND_KEYS and canonical(r["id"]), f"{where}: round keys, id")
        check(r["product"] in {"gmail", "calendar", "drive", "docs"}, f"{where}: product")
        values = [c["value"] for c in r["choices"]]
        check(set(values) <= CHOICES and {"ALLOW_ONCE", "DENY_ONCE"} <= set(values), f"{where}: choices")
        check(plus_time(r["expires_at"]), f"{where}: expires_at is not isoformat's +00:00")
        # the rig sets the device clock to the scenario's now just before launch (Rig.kt:158-165), and the
        # client drops a round the clock has passed (Workspace.kt:67). a round lives at most 120 s (workspace_mcp.py:51).
        left = instant(r["expires_at"]) - now
        check(timedelta(seconds=60) <= left <= timedelta(seconds=120), f"{where}: the round is live {left} at launch")


def chat_token(items):
    """home_reads.py:248-259: over the row datetime's isoformat(), not the served `at`."""
    if not items:
        return hashlib.sha256(b"").hexdigest()
    head = max(items, key=lambda m: (instant(m["at"]), m["id"]))
    return hashlib.sha256(f"{instant(head['at']).isoformat()}~{head['id']}~{len(items)}".encode()).hexdigest()


etags = {}  # (route, etag) -> bytes: an etag names one body on its route across every scenario a test serves
for scenario_dir in sorted(p for p in ROOT.iterdir() if p.is_dir()):
    name = scenario_dir.name
    spec = json.loads((scenario_dir / "scenario.json").read_text())
    check(list(spec) == ["now", "routes"] and spec["now"] == NOW, f"{name}: scenario keys, now")
    now = instant(spec["now"])
    used, served = set(), {}
    ons = [route["on"] for route in spec["routes"]]
    check(len(set(ons)) == len(ons), f"{name}: a route twice")
    for route in spec["routes"]:
        on = route["on"]
        check(list(route) == ["on", "then"] and route["then"], f"{name} {on}: route keys")
        check(re.fullmatch(r"(GET|HEAD|POST|PUT) /\S*", on), f"{name} {on}: route")
        for answer in route["then"]:
            status = answer["status"]
            check(set(answer) <= {"status", "etag", "body", "holdMillis"}, f"{name} {on}: answer keys")
            check(isinstance(status, int) and (200 <= status < 300 or (400 <= status < 600 and status not in (401, 403))),
                  f"{name} {on}: status {status}")
            check("etag" not in answer or status == 200, f"{name} {on}: only a 200 carries an etag")
            check(status != 204 or "body" not in answer, f"{name} {on}: a 204 carries no body")
            if "body" not in answer:
                continue
            path = scenario_dir / answer["body"]
            check(path.is_file(), f"{name} {on}: no {answer['body']}")
            if not path.is_file():
                continue
            used.add(answer["body"])
            raw = path.read_bytes()
            if "etag" in answer:
                known = etags.setdefault((on, answer["etag"]), raw)
                check(known == raw, f"{name} {on}: etag {answer['etag']} names another body elsewhere")
            body = json.loads(raw)
            where = f"{name} {answer['body']}"
            if status >= 400:
                check(body == FAILURES.get(status), f"{where}: not the server's {status} body")
            elif on == "GET /api/presence":
                check_presence(body, where)
            elif on == "GET /api/messages":
                check_page(body, where)
            elif on.startswith("GET /api/messages/"):
                check_item(body, where)
                check(on == f"GET /api/messages/{body['id']}", f"{where}: the row is not the route's")
            elif on == "GET /api/workspace/approvals":
                check_round(body, where, now)
            else:
                check(False, f"{where}: no rule for {on}")
            served.setdefault(on, body if status < 300 else None)
    check(used == {p.name for p in scenario_dir.iterdir()} - {"scenario.json"}, f"{name}: unused files")

    page_body, presence_body = served.get("GET /api/messages"), served.get("GET /api/presence")
    if page_body and presence_body:
        owed_hrefs = [e["href"] for e in presence_body["owed"] if e["kind"] != "google"]
        check(owed_hrefs == [f"/m/{i}" for i in page_body["owed"]], f"{name}: presence and page owe different rows")
        check(presence_body["chat"] == chat_token(page_body["items"]), f"{name}: chat token")
        by_id = {m["id"]: m for m in page_body["items"]}
        for on, body in served.items():
            if on.startswith("GET /api/messages/") and body is not None:
                check(by_id.get(body["id"]) == body, f"{name} {on}: not the page's row (home_http.py:340-345)")
    if presence_body:
        rounds = served.get("GET /api/workspace/approvals") or []  # the rig's base answers []
        check(any(e["kind"] == "google" for e in presence_body["owed"]) == bool(rounds),
              f"{name}: presence owes google iff a round is pending (presence.py:94, 205-206)")

# the recreation table route, as scenarios.md gives it, against the reply that holds the table
document = (ROOT.parent / "scenarios.md").read_text()
route = re.search(r"/m/([0-9a-f-]{36})/table/1/([0-9a-f]{64})", document)
check(route is not None, "scenarios.md: no table route")
if route:
    reply = json.loads((ROOT / "recreation" / "message-s2.json").read_text())
    lines = reply["text"].split("\n")
    table = [line for line in lines if line.startswith("|")]
    first = lines.index(table[0])
    source = "\n".join(lines[first:first + len(table)])
    check(reply["id"] == route[1] and hashlib.sha256(source.encode()).hexdigest() == route[2],
          "scenarios.md: the table route's digest (MessageDocument.kt:57-65)")

print("\n".join(problems) if problems else "ok")
sys.exit(1 if problems else 0)
