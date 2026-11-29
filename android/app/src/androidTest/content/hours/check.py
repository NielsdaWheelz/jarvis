"""check the hours scenarios against the server's invariants and the android "
"parsers'. prints ok or the problems."""

import hashlib
import itertools
import json
import re
import sys
import uuid
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(sys.argv[1])
BASE = Path(sys.argv[2])
BASE_SUBJECT = json.loads((BASE / "drive.json").read_text())["subject"]
BASE_INSTALLATION = json.loads((BASE / "phone.json").read_text())["installation_id"]
seen_messages, seen_titles, seen_revs = {}, {}, {}
served_titles = set()
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
problems = []


def check(ok, what):
    if not ok:
        problems.append(what)


# Fixtures.kt:179-182: an etag names one body on its route across every scenario a test
# serves. a test serves the
# base and may serve any of these, so the rule holds across all of them and the base,
# byte for byte.
representations = {}
for scenario_dir in [BASE, *sorted(p for p in ROOT.iterdir() if p.is_dir())]:
    for route in json.loads((scenario_dir / "scenario.json").read_text())["routes"]:
        for entry in route["then"]:
            if "etag" in entry:
                sent = (
                    (scenario_dir / entry["body"]).read_bytes()
                    if "body" in entry
                    else None
                )
                check(
                    representations.setdefault((route["on"], entry["etag"]), sent)
                    == sent,
                    f"{scenario_dir.name}: {route['on']} etag {entry['etag']} "
                    "already names another body",
                )


MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
TODAY = date(2026, 11, 28)  # the scenarios' now in the rig's device zone, utc


def shell_stamp(value):  # the shell's {stamp} (shell/copy.md, times and dates)
    moment = datetime.fromisoformat(value).astimezone(UTC)
    if moment.date() == TODAY:
        return moment.strftime("%H:%M")
    return f"{moment.day} {MONTHS[moment.month - 1]}" + (
        "" if moment.year == TODAY.year else f" {moment.year}"
    )


def owed_title(item):
    line = item["text"].split("\n", 1)[0]
    line = re.sub(
        r"\[([^\]]*)\]\([^)]*\)", r"\1", line
    )  # link text stays, a citation's label too
    return re.sub(r"\*\*|\*|`", "", line)  # emphasis and code marks go


def canonical(value):
    try:
        return str(uuid.UUID(value)) == value
    except (ValueError, TypeError, AttributeError):
        return False


def plus_time(value):  # a string the server formats with isoformat(): presence, cursors
    return isinstance(value, str) and re.fullmatch(
        r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d{6})?\+00:00", value
    )


def z_time(value):  # a datetime a handler returns, written by pydantic's json mode
    return isinstance(value, str) and re.fullmatch(
        r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d{6})?Z", value
    )


def rendered_owed(text):
    # terminal.render_terminal: an owner_input wait needs a needs_input or a partial
    # with a question
    paragraphs = text.split("\n\n")
    needs = paragraphs[-1].startswith("i need one detail: ") and len(
        paragraphs[-1]
    ) > len("i need one detail: ")
    part = text.startswith("partial result — ") and len(paragraphs) >= 3
    return needs or part


def first_line(text):
    # native_journal.py:1722-1724 reads response.text: for a rendered partial, after its
    # limitation paragraph
    if text.startswith("partial result — "):
        text = text.split("\n\n", 1)[1]
    return next(line.strip()[:120] for line in text.splitlines() if line.strip())


BLOCK_KEYS = [
    "id",
    "state",
    "reason",
    "remedy",
    "product",
    "retry_at",
    "revision",
    "operation",
    "recorded_state",
    "history",
]


PRESENCE_KEYS = [
    "as_of",
    "state",
    "until",
    "reason",
    "draining",
    "work",
    "you",
    "queued",
    "workers",
    "owed",
    "chat",
]
ITEM_KEYS = [
    "id",
    "role",
    "source",
    "at",
    "text",
    "workspace_block",
    "ref",
    "present",
    "sources",
    "artifact_links",
    "drafts",
    "draft_revision_id",
    "draft_revision_error",
    "files",
    "proposals",
]
SECTIONS = {"due", "next_deadline", "doing_now", "blocked", "next_up", "backlog"}

for scenario_dir in sorted(p for p in ROOT.iterdir() if p.is_dir()):
    name = scenario_dir.name
    spec = json.loads((scenario_dir / "scenario.json").read_text())
    check(
        list(spec) == ["now", "routes"] and spec["now"] == "2026-11-28T14:30:00Z",
        f"{name}: scenario keys, now",
    )
    used = set()
    bodies = {}
    for route in spec["routes"]:
        check(
            re.fullmatch(r"(GET|PUT|POST) /api/\S+", route["on"]) is not None,
            f"{name}: route {route['on']}",
        )
        check(len(route["then"]) >= 1, f"{name}: empty then")
        for entry in route["then"]:
            check(
                set(entry) <= {"status", "etag", "body", "holdMillis"},
                f"{name}: entry keys",
            )
            check(
                isinstance(entry.get("holdMillis", 0), int)
                and entry.get("holdMillis", 0) >= 0,
                f"{name}: hold",
            )
            # Fixtures.kt:169-173: never 401, 403 or 3xx; only a 200 carries an etag
            check(
                (200 <= entry["status"] < 300 or 400 <= entry["status"] < 600)
                and entry["status"] not in (401, 403)
                and ("etag" not in entry or entry["status"] == 200),
                f"{name}: {route['on']} status {entry['status']}",
            )
            used.add(entry["body"])
            body = json.loads((scenario_dir / entry["body"]).read_text())
            bodies.setdefault(route["on"], []).append((entry, body))
    files = {p.name for p in scenario_dir.iterdir()} - {"scenario.json"}
    check(files == used, f"{name}: unreferenced or missing bodies {files ^ used}")
    check(
        len({r["on"] for r in spec["routes"]}) == len(spec["routes"]),
        f"{name}: duplicate routes",
    )

    # the conversation, page by page, following each cursor to its route
    chat = []
    first_page = None
    route = "GET /api/messages"
    while route in bodies:
        body = bodies[route][0][1]
        first_page = first_page or body
        check(
            list(body)
            == [
                "items",
                "next_before",
                "new",
                "new_total",
                "owed",
                "owed_total",
                *(["agy_queued"] if route == "GET /api/messages" else []),
                "permission",
            ],
            f"{name}: page keys",
        )
        check(
            len(body["items"]) <= 50
            and (body["next_before"] is None or len(body["items"]) == 50),
            f"{name}: page size",
        )
        check(
            body["owed"] == first_page["owed"]
            and body["new_total"] == first_page["new_total"],
            f"{name}: totals",
        )
        chat = body["items"] + chat
        if body["next_before"] is None:
            break
        stamp, kind, identifier = body["next_before"].split("~")
        oldest = body["items"][0]
        check(
            kind == "message"
            and identifier == oldest["id"]
            and plus_time(stamp)
            and datetime.fromisoformat(stamp) == datetime.fromisoformat(oldest["at"]),
            f"{name}: chat cursor",
        )
        route = "GET /api/messages?before=" + re.sub(
            r"[^A-Za-z0-9_\-.!~*'()]",
            lambda c: "".join(f"%{b:02X}" for b in c.group().encode()),
            body["next_before"],
        )
        check(route in bodies, f"{name}: older page route {route}")
    if first_page:
        ids = [i["id"] for i in chat]
        check(
            all(canonical(i) for i in ids) and len(set(ids)) == len(ids),
            f"{name}: item ids",
        )
        stamps = [(datetime.fromisoformat(i["at"]), i["id"]) for i in chat]
        check(stamps == sorted(stamps), f"{name}: items oldest first across pages")
        tracked = [
            i["id"]
            for i in chat
            if i["role"] == "assistant" and i["source"] != "native_progress"
        ]
        check(
            set(first_page["new"]) <= set(tracked)
            and len(first_page["new"]) <= first_page["new_total"],
            f"{name}: new set",
        )
        check(
            len(first_page["owed"]) == first_page["owed_total"], f"{name}: owed_total"
        )
        by_id = {i["id"]: i for i in chat}
        for identifier in first_page["owed"]:
            owed = by_id.get(identifier)
            check(
                owed is not None and owed["source"] == "native_final",
                f"{name}: owed is a final {identifier}",
            )
            if owed:
                check(
                    rendered_owed(owed["text"]),
                    f"{name}: owed text not rendered {identifier}",
                )
                served_titles.add((shell_stamp(owed["at"]), owed_title(owed)))
        for item in chat:
            check(
                seen_messages.setdefault(item["id"], item) == item,
                f"{name}: message differs across scenarios",
            )
            check(list(item) == ITEM_KEYS, f"{name}: item keys {item['id']}")
            check(z_time(item["at"]), f"{name}: item at {item['at']}")
            check(item["role"] in {"owner", "assistant"}, f"{name}: role")
            check(
                item["proposals"] == [] and item["present"] is None,
                f"{name}: no proposal, no present",
            )
            if item["role"] == "owner":
                check(
                    item["source"] == "web" and item["sources"] is None,
                    f"{name}: owner",
                )
            if item["source"] == "native_final":
                check(isinstance(item["sources"], list), f"{name}: final sources list")
                for number, slot in enumerate(item["sources"], 1):
                    check(
                        list(slot) == ["slot", "kind", "state"]
                        and slot["slot"] == number
                        and slot["kind"] in {"mail", "event"}
                        and slot["state"] in {"available", "unavailable"},
                        f"{name}: source slot",
                    )
                markers = {
                    int(n)
                    for n in re.findall(r"\(#source-([1-9][0-9]*)\)", item["text"])
                }
                check(
                    markers == {s["slot"] for s in item["sources"]},
                    f"{name}: citations and slots {item['id']}",
                )
            if item["source"] == "native_progress":
                check(item["sources"] is None, f"{name}: progress sources")
            if item["source"] == "workspace_block":
                block = item["workspace_block"]
                check(
                    item["role"] == "assistant"
                    and item["sources"] is None
                    and item["ref"] is None
                    and block["state"] == "superseded"
                    and block["remedy"] == "none"
                    and bool(block["history"])
                    and list(block) == BLOCK_KEYS
                    and block["id"] == item["id"],
                    f"{name}: block row",
                )
            else:
                check(
                    item["workspace_block"] is None, f"{name}: block on a non-block row"
                )
            if item["ref"] is not None:
                check(
                    list(item["ref"]) == ["id", "kind"],
                    f"{name}: ref in jsonb key order",
                )

    for entry, body in bodies.get("GET /api/presence", []):
        check(list(body) == PRESENCE_KEYS, f"{name}: presence keys")
        state = {k: v for k, v in body.items() if k != "as_of"}
        tag = hashlib.sha256(
            json.dumps(
                state, sort_keys=True, separators=(",", ":"), ensure_ascii=False
            ).encode()
        ).hexdigest()
        check(entry.get("etag") == tag, f"{name}: presence etag is the state's hash")
        check(plus_time(body["as_of"]), f"{name}: presence as_of")
        if chat:
            head = max(chat, key=lambda i: (datetime.fromisoformat(i["at"]), i["id"]))
            stamp = datetime.fromisoformat(
                head["at"]
            ).isoformat()  # the server hashes the datetime's isoformat
            token = hashlib.sha256(
                f"{stamp}~{head['id']}~{len(chat)}".encode()
            ).hexdigest()
            check(body["chat"] == token, f"{name}: chat token")
        check(
            body["state"]
            in {"idle", "queued", "working", "standby", "retrying", "paused"},
            f"{name}: state",
        )
        check(
            (body["state"] == "working") == (body["work"] is not None),
            f"{name}: work iff working",
        )
        if body["work"] is not None:
            work = body["work"]
            check(
                list(work) == ["since", "triggers", "activity", "mode"]
                and plus_time(work["since"])
                and work["triggers"]
                == [
                    t
                    for t in ("you", "mail", "todo", "result", "recovery")
                    if t in work["triggers"]
                ]
                and work["mode"] in {"read", "write"},
                f"{name}: work shape",
            )
        check(
            body["draining"] is False
            and body["reason"] is None
            and body["until"] is None,
            f"{name}: rest",
        )
        hrefs = []
        for owed in body["owed"]:
            check(
                list(owed) == ["kind", "href"] and owed["kind"] == "owner_input",
                f"{name}: owed",
            )
            check(
                re.fullmatch(r"/m/" + UUID.pattern, owed["href"]) is not None,
                f"{name}: owed href",
            )
            hrefs.append(owed["href"][3:])
        if first_page is not None:
            check(
                hrefs == first_page["owed"], f"{name}: presence owed equals page owed"
            )
        for identifier in hrefs:
            route = f"GET /api/messages/{identifier}"
            check(route in bodies, f"{name}: owed message route {identifier}")
            if route in bodies and chat:
                exact = json.dumps(bodies[route][0][1])  # key order too
                check(
                    any(json.dumps(row) == exact for row in chat),
                    f"{name}: exact message equals its page row",
                )

    todo_index = None
    for _entry, body in bodies.get("GET /api/todos?all=true", []):
        todo_index = body
        check(
            list(body)
            == [
                "as_of",
                "timezone",
                "today",
                "offset",
                "total",
                "backlog_remaining",
                "items",
            ],
            f"{name}: index keys",
        )
        ids = [i["id"] for i in body["items"]]
        check(
            body["offset"] == 0 and body["total"] == len(set(ids)) == len(ids),
            f"{name}: complete index",
        )
        check(z_time(body["as_of"]), f"{name}: index as_of")
        check(
            sum(i["state"] == "next_up" for i in body["items"]) <= 3,
            f"{name}: next_up cap",
        )
        check(
            sum(i["section"] == "next_deadline" for i in body["items"]) <= 1,
            f"{name}: one next deadline",
        )
        check(
            body["backlog_remaining"]
            == sum(i["section"] == "backlog" for i in body["items"]),
            f"{name}: backlog",
        )
        future = sorted(
            i["due_date"]
            for i in body["items"]
            if i["due_date"] and i["due_date"] > body["today"]
        )
        for item in body["items"]:
            check(
                seen_titles.setdefault(item["id"], item["title"]) == item["title"],
                f"{name}: todo title differs",
            )
            check(
                list(item) == ["id", "title", "state", "due_date", "section"],
                f"{name}: summary keys",
            )
            check(item["section"] in SECTIONS, f"{name}: section")
            if item["section"] == "due":
                check(item["due_date"] <= body["today"], f"{name}: due section date")
            elif item["section"] == "next_deadline":
                check(
                    item["due_date"] == future[0],
                    f"{name}: next deadline is the nearest",
                )
            else:
                check(item["section"] == item["state"], f"{name}: state section")
                check(
                    item["due_date"] is None or item["due_date"] > body["today"],
                    f"{name}: future date",
                )

    if name == "hours-dense-day" and todo_index:
        check(
            {i["section"] for i in todo_index["items"]} == SECTIONS,
            f"{name}: every section",
        )
        page_one = {i["id"] for i in bodies["GET /api/messages"][0][1]["items"]}
        check(
            any(i not in page_one for i in first_page["owed"]),
            f"{name}: an owed reply beyond the first page",
        )
        check(
            all(by_id[i]["source"] == "native_final" for i in first_page["owed"]),
            f"{name}: unanswered replies",
        )

    records = {}
    for route, entries in bodies.items():
        match = re.fullmatch(r"GET /api/todos/(" + UUID.pattern + r")", route)
        if match:
            for step, (_entry, body) in enumerate(entries):
                record = body["record"]
                records.setdefault(record["id"], []).append(record)
                check(
                    list(body) == ["record", "as_of", "timezone"]
                    and z_time(body["as_of"]),
                    f"{name}: record env",
                )
                check(
                    list(record)
                    == [
                        "id",
                        "title",
                        "state",
                        "due_date",
                        "wake_id",
                        "wake_at",
                        "repeat",
                        "wake_until",
                        "updated_at",
                        "content",
                        "created_at",
                    ],
                    f"{name}: record keys",
                )
                check(record["id"] == match.group(1), f"{name}: record id")
                check(
                    (record["wake_id"] is None) == (record["wake_at"] is None),
                    f"{name}: wake pair",
                )
                check(
                    record["wake_at"] is None
                    or (z_time(record["wake_at"]) and canonical(record["wake_id"])),
                    f"{name}: wake",
                )
                check(
                    record["repeat"] is None or record["wake_at"] is not None,
                    f"{name}: repeat needs a wake",
                )
                check(
                    record["wake_until"] is None or record["repeat"] is not None,
                    f"{name}: until needs a repeat",
                )
                check(
                    z_time(record["updated_at"])
                    and z_time(record["created_at"])
                    and record["created_at"] <= record["updated_at"],
                    f"{name}: record times",
                )
                # work.py:255-279, 333, 535: a wake set at creation takes the todo's id,
                # and only an update
                # (which sets updated_at) can assign another
                if (
                    record["wake_id"] is not None
                    and record["updated_at"] == record["created_at"]
                ):
                    check(
                        record["wake_id"] == record["id"],
                        f"{name}: a never-updated record's wake is its own id",
                    )
                indexes = bodies.get("GET /api/todos?all=true", [])
                if (
                    indexes
                ):  # a sequenced record agrees with the index read at the same step
                    index = indexes[min(step, len(indexes) - 1)][1]
                    summary = next(
                        (i for i in index["items"] if i["id"] == record["id"]), None
                    )
                    check(
                        summary is not None
                        and all(
                            summary[k] == record[k]
                            for k in ("title", "state", "due_date")
                        ),
                        f"{name}: record matches summary",
                    )
    for versions in records.values():
        for older, newer in itertools.pairwise(versions):
            if older["wake_at"] != newer["wake_at"] and newer["wake_at"] is not None:
                check(
                    older["wake_id"] != newer["wake_id"],
                    f"{name}: a moved wake keeps its id",
                )

    for route, _entries in bodies.items():
        match = re.fullmatch(r"GET /api/todos/(" + UUID.pattern + r")/results", route)
        if not match:
            continue
        todo = match.group(1)
        results = []
        page_route = route
        while page_route in bodies:
            body = bodies[page_route][0][1]
            check(list(body) == ["items", "next_before"], f"{name}: results env")
            check(
                body["next_before"] is None or len(body["items"]) == 50,
                f"{name}: results page size",
            )
            results += body["items"]
            if body["next_before"] is None:
                break
            stamp, kind, identifier = body["next_before"].split("~")
            check(
                kind == "message"
                and identifier == body["items"][-1]["message_id"]
                and plus_time(stamp)
                and datetime.fromisoformat(stamp)
                == datetime.fromisoformat(body["items"][-1]["at"]),
                f"{name}: results cursor",
            )
            page_route = (
                route
                + "?before="
                + re.sub(
                    r"[^A-Za-z0-9_\-.!~*'()]",
                    lambda c: "".join(f"%{b:02X}" for b in c.group().encode()),
                    body["next_before"],
                )
            )
            check(page_route in bodies, f"{name}: older results route")
        stamps = [(datetime.fromisoformat(i["at"]), i["message_id"]) for i in results]
        check(stamps == sorted(stamps, reverse=True), f"{name}: results newest first")
        # todo_results reads finals of this conversation, and every final is a chat
        # member
        check(
            not results or chat,
            f"{name}: results served without the conversation that holds them",
        )
        for record in records.get(todo, []):
            repeat = record["repeat"]
            if (
                repeat and repeat["type"] == "daily"
            ):  # every result here answers a wake of the rule
                for item in results:
                    local = datetime.fromisoformat(item["at"]).astimezone(
                        ZoneInfo(repeat["zone"])
                    )
                    start = local.replace(
                        hour=int(repeat["at"][:2]),
                        minute=int(repeat["at"][3:]),
                        second=0,
                        microsecond=0,
                    )
                    check(
                        start <= local < start + timedelta(minutes=1),
                        f"{name}: wake result off its rule {item['at']}",
                    )
        for item in results:
            check(
                list(item) == ["message_id", "at", "label", "file_ref"]
                and z_time(item["at"]),
                f"{name}: result keys",
            )
            if chat:
                row = next((m for m in chat if m["id"] == item["message_id"]), None)
                check(row is not None, f"{name}: result message in conversation")
                if row:
                    check(
                        first_line(row["text"]) == item["label"]
                        and row["at"] == item["at"],
                        f"{name}: result label/at",
                    )
                    check(
                        row["ref"] == {"id": todo, "kind": "todo"},
                        f"{name}: result ref",
                    )
            if item["file_ref"] is not None:
                check(
                    list(item["file_ref"]) == ["id", "kind", "page", "subject"],
                    f"{name}: file_ref jsonb order",
                )
                check(
                    item["file_ref"]["subject"] == BASE_SUBJECT,
                    f"{name}: file_ref subject is the enrolled one",
                )
        result_times = {item["at"] for item in results}
        for record in records.get(todo, []):
            check(
                record["updated_at"] not in result_times,
                f"{name}: record update equals a result time",
            )

    for entry, body in bodies.get("GET /api/push/phone", []):
        check(canonical(entry.get("etag")), f"{name}: phone generation")
        check(list(body) == ["installation_id", "address_hash"], f"{name}: phone keys")
        empty = body["installation_id"] is None and body["address_hash"] is None
        held = canonical(body["installation_id"]) and re.fullmatch(
            r"[0-9a-f]{64}", body["address_hash"] or ""
        )
        check(empty or held, f"{name}: phone slot")
        check(
            body["installation_id"] != BASE_INSTALLATION,
            f"{name}: slot differs from the seeded installation",
        )

    home = bodies.get("GET /api/home")
    if home:
        view = home[0][1]["view"]
        catalog = bodies["GET /api/artifacts"][0][1]
        listing = {i["slug"]: i for i in catalog["items"]}
        check(
            view["slug"] in listing and view["rev"] == listing[view["slug"]]["current"],
            f"{name}: home in catalog",
        )
        work = bodies[f"GET /api/artifacts/{view['slug']}"][0][1]
        check(
            work["current"] == view["rev"]
            and work["editions"][0]["rev"] == view["rev"],
            f"{name}: work",
        )
        for row in catalog["items"]:
            check(
                seen_revs.setdefault(row["current"], row["slug"]) == row["slug"],
                f"{name}: one rev, two slugs",
            )
        dates = [i["last_published_at"] for i in catalog["items"]]
        check(dates == sorted(dates, reverse=True), f"{name}: catalog newest first")
        # home_pages.py:48-56: the catalog's own strings, sent verbatim; the server
        # accepts either utc form
        stamps = dates + [e["published_at"] for e in work["editions"]]
        check(all(z_time(s) or plus_time(s) for s in stamps), f"{name}: catalog stamps")

# every owed row served has its title in scenarios.md, by the one rule
section = (
    (ROOT.parent / "scenarios.md")
    .read_text()
    .split("## owed titles in these scenarios", 1)[1]
    .split("\n## ")[0]
)
listed = set(re.findall(r"^\| `([^`]+)` \| [^|]+ \| `([^`]+)` \|$", section, re.M))
check(
    listed == served_titles,
    "scenarios.md owed titles differ from the served rows: "
    f"{sorted(listed ^ served_titles)}",
)

print("\n".join(problems) if problems else "ok")
