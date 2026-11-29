"""write the shell unit's fixture scenarios. every derived field is computed here.

shapes follow the server as recorded in shapes.md. from this directory:
python3 -I make.py scenarios, then python3 -I check.py scenarios.
"""

import hashlib
import json
import random
import shutil
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

OUT = Path(sys.argv[1])
NOW = "2026-11-28T14:30:00Z"
UTC = UTC
rng = random.Random(20261129)  # a fresh seed: no id of the first cut is reused


def uid():
    return str(uuid.UUID(int=rng.getrandbits(128), version=4))


def at(text):
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


def string_time(moment):
    # a string the server formats itself with isoformat(): presence (a JSONResponse),
    # every cursor and the chat token -> "+00:00"
    return moment.isoformat()


def json_time(moment):
    # a datetime a handler returns: fastapi takes the response model from `-> dict[str,
    # Any]`, so pydantic's
    # json mode writes it, utc as "Z" (run on fastapi 0.143.0, pydantic 2.12.5)
    return moment.isoformat().replace("+00:00", "Z")


# ---- messages: home_reads.py _MESSAGES columns, conversation() adds proposals


def row(id, role, source, when, text, sources=None, drafts=(), present=None):
    return {
        "id": id,
        "role": role,
        "source": source,
        "at": when,
        "text": text,
        "workspace_block": None,
        "ref": None,
        "present": present,
        "sources": sources,
        "artifact_links": [],
        "drafts": list(drafts),
        "draft_revision_id": None,
        "draft_revision_error": None,
        "files": [],
        "proposals": [],
    }


def owner(id, when, text):
    return row(id, "owner", "web", when, text)


def final(id, when, text, sources=(), drafts=(), present=None):
    return row(
        id, "assistant", "native_final", when, text, list(sources), drafts, present
    )


def progress(id, when, text):
    return row(id, "assistant", "native_progress", when, text)


def control(id, when, text):
    return row(id, "assistant", "native_control", when, text)


def needs_input(context, question):
    """terminal.py:276-280. a final that waits on the owner must be "
    "needs_input or partial (204-207)."""
    return f"{context}\n\ni need one detail: {question}"


MAIL = {"kind": "mail", "state": "available"}
EVENT = {"kind": "event", "state": "available"}


def slots(*kinds):
    return [{"slot": n, **kind} for n, kind in enumerate(kinds, 1)]


def conclusion(attempt):
    """native_journal.py:1835: a final's id is fixed by its attempt."""
    return str(uuid.uuid5(uuid.UUID(attempt), "product-conclusion"))


def commentary(attempt):
    """native_journal.py:1423: a progress row's id is fixed by its attempt and "
    "the provider's item id."""
    return str(uuid.uuid5(uuid.UUID(attempt), f"msg_{rng.getrandbits(192):048x}"))


# owner rows, actions and attempts are uuid4. gaps in the seeded sequence preserve the
# published row ids.
ids = {
    name: uid()
    for name in (
        "f1 f3 f6 s1 s3 s5 s8 s10 _ p1 draft1 draft2 _ "
        "af2 af5 af7 as2 as4 as7 ao7 as9 _ aw1 aw2 aw3 aw4 aw5 aw6 aw7 aw8 aw9 "
        "aw10 aw11"
    ).split()
}
for name in "f2 f5 f7 s2 s4 s7 o7 s9 w1 w2 w3 w4 w5 w6 w7 w8 w9 w10 w11".split():
    ids[name] = conclusion(ids["a" + name])
ids["f4"] = commentary(ids["af5"])
ids["s6"] = commentary(ids["as7"])
ids["o6"] = commentary(ids["ao7"])
ids["p2"] = str(
    uuid.uuid5(uuid.UUID(ids["p1"]), "control-conclusion")
)  # messages.py:667
# no-response trials keep the 2.5 s timeout in `rt`, so the 0.2 s cut keeps them, and
# their empty `choice` reaches the fit
FIT = """the new sessions have 14 trials with no response. `rt` holds the 2.5 s \
timeout there, so the 0.2 s cut keeps them, but `choice` is empty:

```
Traceback (most recent call last):
  File "fit_ddm.py", line 88, in <module>
    params = fit(trials[trials.rt > 0.2], bounds=BOUNDS, n_starts=32, seed=20261127)
ValueError: choice contains 14 NaN values; drop or impute them before fitting
```

drop them before the cut:

```python
trials = trials.dropna(subset=["choice"]).query("rt > 0.2")
```

with that change the fit runs on all 1,862 remaining trials."""

FLIGHTS_TABLE = """| flight | departs | arrives | fare |
|---|---|---|---|
| tp 1351 | 07:10 | 09:55 | £148 |
| ba 500 | 09:40 | 12:25 | £172 |"""

# the flight request waits on the owner in both days, so its final is needs_input
FLIGHTS = needs_input(
    f"""two direct morning flights on wednesday 9 december:

{FLIGHTS_TABLE}

the 07:10 lands before the opening session; the 09:40 lands during lunch.""",
    "which flight, the 07:10 or the 09:40?",
)

SEMINAR_CONTEXT = (
    "thursday is free after two. i moved the seminar to 14:30 in room 204 "
    "([calendar, 3 dec](#source-1)) "
    "and drafted a note to marta ([marta ruiz, 26 nov](#source-2)). the room is "
    "held until friday."
)
SEMINAR = needs_input(
    SEMINAR_CONTEXT, "should the note go to the whole reading group, or only to marta?"
)

friday = [
    owner(
        ids["f1"],
        "2026-11-27T18:40:12.204518",
        "how long will the referee report take?",
    ),
    final(
        ids["f2"],
        "2026-11-27T18:41:03.551207",
        "about three hours. the manuscript is 31 pages, and two of its central "
        "citations are papers you have not annotated yet:\n\n"
        "1. *drift-diffusion under time pressure* (2024)\n"
        "2. *a hierarchical account of choice confidence* (2025)\n\n"
        "the editor wants the report by **monday 30 november** ([journal office, "
        "20 nov](#source-1)). i put it on today's list.",
        slots(MAIL),
    ),
    owner(
        ids["f3"],
        "2026-11-27T18:55:40.019344",
        "pull the three papers into drive and summarise them for me tomorrow.",
    ),
    progress(
        ids["f4"], "2026-11-27T18:55:52.730115", "copying the three papers into drive."
    ),
    final(
        ids["f5"],
        "2026-11-27T18:57:21.468802",
        "done. the three papers are in *referee · nov 2026* in your drive, and the "
        "summary is on tomorrow's list.",
    ),
    owner(
        ids["f6"],
        "2026-11-27T21:32:07.115030",
        "why does fit_ddm.py crash on the new session data?",
    ),
    final(ids["f7"], "2026-11-27T21:33:48.902146", FIT),
]

flight_ask = [
    owner(
        ids["s1"],
        "2026-11-28T09:02:47.310662",
        "find me a direct morning flight to lisbon for the workshop on 9 december.",
    ),
    final(ids["s2"], "2026-11-28T09:12:30.874419", FLIGHTS),
]
flight_answer = [
    owner(ids["s3"], "2026-11-28T09:20:05.661270", "the 07:10, please."),
    final(
        ids["s4"],
        "2026-11-28T09:20:41.093318",
        "noted: tp 1351 at 07:10. booking needs your card, so it is on today's "
        "list. the fare holds until 18:00.",
    ),
]
# native_journal.py:1796-1801 item, joined with editable and send_requested
# (home_reads.py:99-103)
draft = {
    "request_id": ids["s5"],
    "create_action_id": ids["draft1"],
    "subject": "seminar moved to 14:30",
    "editable": True,
    "send_requested": False,
}
seminar_ask = [
    owner(
        ids["s5"],
        "2026-11-28T13:58:09.402981",
        "can you move thursday\u2019s seminar and tell marta?",
    ),
    progress(
        ids["s6"],
        "2026-11-28T13:58:40.215573",
        "checking thursday's calendar and marta's last note.",
    ),
    final(
        ids["s7"],
        "2026-11-28T14:05:44.512309",
        SEMINAR,
        slots(EVENT, MAIL),
        [draft],
        {
            "request_id": ids["s5"],
            "ref": {
                "kind": "draft",
                "request_id": ids["s5"],
                "create_action_id": ids["draft1"],
            },
        },
    ),
]
# the owed day: the seminar's attempt also takes the still-waiting flight request
# (messages.py:687-729), so its one final asks both questions (0125: a later attempt
# settles the wait or asks again).
SEMINAR_OWED = needs_input(
    SEMINAR_CONTEXT,
    "should the note go to the whole reading group or only to marta, "
    "and which lisbon flight, the 07:10 or the 09:40?",
)
seminar_owed = [
    owner(
        ids["s5"],
        "2026-11-28T13:58:09.402981",
        "can you move thursday\u2019s seminar and tell marta?",
    ),
    progress(
        ids["o6"],
        "2026-11-28T13:58:40.215573",
        "checking thursday's calendar and marta's last note.",
    ),
    final(
        ids["o7"],
        "2026-11-28T14:05:44.512309",
        SEMINAR_OWED,
        slots(EVENT, MAIL),
        [{**draft, "create_action_id": ids["draft2"]}],
        {
            "request_id": ids["s5"],
            "ref": {
                "kind": "draft",
                "request_id": ids["s5"],
                "create_action_id": ids["draft2"],
            },
        },
    ),
]
seminar_answer = [
    owner(ids["s8"], "2026-11-28T14:07:30.880147", "only marta."),
    final(
        ids["s9"],
        "2026-11-28T14:08:02.347761",
        "done. the note goes only to marta, and it waits in your gmail drafts.",
    ),
]

answered_day = friday + flight_ask + flight_answer + seminar_ask + seminar_answer
owed_day = friday + flight_ask + seminar_owed


def projector(when):
    return owner(ids["s10"], when, "what did marta say about the projector in 204?")


pause = [
    owner(ids["p1"], "2026-11-28T14:21:03.770412", "pause"),
    control(ids["p2"], "2026-11-28T14:21:04.012877", "paused."),  # messages.py:654
]
away_morning = [
    final(
        ids["w1"],
        "2026-11-28T07:30:02.551822",
        "your passport photo is still missing. the post office on market street "
        "takes photos until 12:30 today.",
    ),
    final(
        ids["w2"],
        "2026-11-28T07:58:19.003741",
        "the journal office moved the referee deadline to wednesday 2 december, "
        "17:00 ([journal office, 28 nov](#source-1)).",
        slots(MAIL),
    ),
    final(
        ids["w3"],
        "2026-11-28T08:15:44.627105",
        "marta says room 204 is free on thursday from two until five ([marta ruiz, "
        "28 nov](#source-1)).",
        slots(MAIL),
    ),
    final(
        ids["w4"],
        "2026-11-28T08:40:10.912384",
        "the workshop programme is out: your talk is at 11:20 on wednesday 9 "
        "december, second in the morning session "
        "([workshop committee, 28 nov](#source-1)).",
        slots(MAIL),
    ),
    final(
        ids["w5"],
        "2026-11-28T09:05:33.140276",
        "the summary of the three papers is in *referee · nov 2026*: four pages, "
        "the two you have not annotated first.",
    ),
    final(
        ids["w6"],
        "2026-11-28T09:47:21.786530",
        "the library recalled *a hierarchical account of choice confidence*. it is "
        "due at the desk by tuesday 1 december "
        "([library loans, 28 nov](#source-1)).",
        slots(MAIL),
    ),
    final(
        ids["w7"],
        "2026-11-28T10:12:08.430961",
        "the hold on room 204 for thursday lapses at 17:00 today unless marta "
        "confirms it.",
    ),
    final(
        ids["w8"],
        "2026-11-28T10:55:47.265013",
        "both co-authors agree to split section 3 of the revision ([a. lindqvist, "
        "28 nov](#source-1); [r. osei, 28 nov](#source-2)).",
        slots(MAIL, MAIL),
    ),
    final(
        ids["w9"],
        "2026-11-28T11:30:16.908877",
        "the fit on the new sessions finished on 1,862 trials:\n\n- drift rate "
        "0.84\n- boundary separation 1.21\n- non-decision time 0.29 s",
    ),
    final(
        ids["w10"],
        "2026-11-28T12:16:59.072148",
        "the passport office says the photo can follow by post within 30 days of "
        "the online form "
        "([passport office, 28 nov](#source-1)).",
        slots(MAIL),
    ),
    final(
        ids["w11"],
        "2026-11-28T13:02:40.519332",
        "the referee report is due wednesday 2 december. the summary is ready; the "
        "report is not started.",
    ),
]


def encoded(message):
    return {**message, "at": json_time(at(message["at"]))}


def ordered(messages):
    return sorted(messages, key=lambda m: (at(m["at"]), m["id"]))


def page(messages, new=(), owed=()):
    """home_reads.py:309-352. The whole conversation fits one page, so "
    "next_before is null."""
    items = ordered(messages)
    assert len(items) <= 50
    tracked = {
        m["id"]
        for m in items
        if m["role"] == "assistant" and m["source"] != "native_progress"
    }
    new_ids = [m["id"] for m in items if m["id"] in set(new)]
    assert set(new_ids) == set(new) and set(new) <= tracked
    owed_rows = sorted(
        (m for m in items if m["id"] in set(owed)),
        key=lambda m: (at(m["at"]), m["id"]),
        reverse=True,
    )
    assert all(m["source"] == "native_final" for m in owed_rows)
    return {
        "items": [encoded(m) for m in items],
        "next_before": None,
        "new": new_ids,
        "new_total": len(new_ids),
        "owed": [m["id"] for m in owed_rows],
        "owed_total": len(owed_rows),
        "agy_queued": False,
        "permission": None,
    }


def owed_of(messages, waiting, attempts):
    """home_reads.py:150-170 over the settlement trace. an attempt opened by a pending
    input
    also takes every waiting request (messages.py:687-729), and settlement stamps the
    inputs its
    final names with that attempt (native_journal.py:1861, 2018); one it omits keeps its
    earlier
    final owed. here every attempt names each wait it took, so a wait belongs to the
    newest
    attempt opened at or after it. newest first."""
    time = {m["id"]: at(m["at"]) for m in messages}
    holders = {
        max(
            (time[lead], attempt)
            for attempt, lead in attempts
            if time[lead] >= time[request]
        )[1]
        for request in waiting
    }
    finals = sorted(
        (m for m in messages if m["id"] in {conclusion(a) for a in holders}),
        key=lambda m: (at(m["at"]), m["id"]),
        reverse=True,
    )
    assert len(finals) == len(holders) and all(
        m["source"] == "native_final" for m in finals
    )
    return tuple(m["id"] for m in finals)


def chat_token(messages):
    """home_reads.py:248-259: over the row datetime's isoformat(), "+00:00", "
    "whatever form `at` is served in."""
    if not messages:
        return hashlib.sha256(b"").hexdigest()
    head = max(messages, key=lambda m: (at(m["at"]), m["id"]))
    return hashlib.sha256(
        f"{string_time(at(head['at']))}~{head['id']}~{len(messages)}".encode()
    ).hexdigest()


# ---- presence: presence.py:209-264

AS_OF = "2026-11-28T14:29:59.861204+00:00"


def presence(
    messages,
    state="idle",
    until=None,
    reason=None,
    work=None,
    you=None,
    queued=(0, 0),
    workers=0,
    owed=(),
):
    owed_entries = [
        {"kind": "owner_input", "href": f"/m/{i}"} for i in owed
    ]  # home_reads.py:150-170
    return {
        "as_of": AS_OF,
        "state": state,
        "until": until,
        "reason": reason,
        # paused with work is unreachable: a pause fences the attempt
        # (messages.py:606-617), and
        # an effect enters presence only once approved (write_dispatch.py:571), which
        # since 0132
        # nothing records.
        "draining": False,
        "work": work,
        "you": you,
        "queued": {"you": queued[0], "other": queued[1]},
        "workers": workers,
        "owed": owed_entries,
        "chat": chat_token(messages),
    }


def work(since, triggers, activity, mode):
    return {"since": since, "triggers": triggers, "activity": activity, "mode": mode}


def table_digest(text, table):
    """MessageDocument.kt:57-65: sha256 of the table's source lines, joined by "
    "newlines."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    first = lines.index(table.split("\n")[0])
    source = "\n".join(lines[first : first + len(table.split("\n"))])
    assert source == table
    return hashlib.sha256(source.encode()).hexdigest()


# ---- scenarios

UNAVAILABLE = {"detail": "unavailable"}  # home_http.py:184
UPDATE = {
    "detail": "reload the jarvis viewer or update the android app"
}  # home_http.py:167-171

scenarios = {}


def scenario(name, routes, bodies):
    scenarios[name] = (routes, bodies)


def answer(body, status=200, etag=None, hold=0):
    entry = {"status": status}
    if etag is not None:
        entry["etag"] = etag
    if body is not None:
        entry["body"] = body
    if hold:
        entry["holdMillis"] = hold
    return entry


def world(
    name,
    messages,
    presence_body,
    etag,
    new=(),
    owed=(),
    extra_routes=(),
    extra_bodies=None,
    presence_then=None,
):
    page_body = page(messages, new, owed)
    routes = [
        {
            "on": "GET /api/presence",
            "then": presence_then or [answer("presence.json", etag=etag)],
        },
        {"on": "GET /api/messages", "then": [answer("messages.json")]},
    ]
    bodies = {"presence.json": presence_body, "messages.json": page_body}
    for owed_id in page_body["owed"]:
        message = next(m for m in page_body["items"] if m["id"] == owed_id)
        short = next(k for k, v in ids.items() if v == owed_id)
        routes.append(
            {
                "on": f"GET /api/messages/{owed_id}",
                "then": [answer(f"message-{short}.json")],
            }
        )
        bodies[f"message-{short}.json"] = (
            message  # home_http.py:340-345: the same row as the page item
        )
    routes.extend(extra_routes)
    bodies.update(extra_bodies or {})
    scenario(name, routes, bodies)


# test 1
world("cold-start", answered_day, presence(answered_day), "idle-answered-day")

# test 2 and test 18: both requests wait on the owner, so one reply is owed, and new
owed_ids = owed_of(
    owed_day,
    waiting=(ids["s1"], ids["s5"]),
    attempts=((ids["as2"], ids["s1"]), (ids["ao7"], ids["s5"])),
)
assert owed_ids == (ids["o7"],)
world(
    "leaves-and-back",
    owed_day,
    presence(owed_day, owed=owed_ids),
    "owed-one",
    new=[ids["o7"]],
    owed=owed_ids,
)
TABLE_ROUTE = f"/m/{ids['s2']}/table/1/{table_digest(FLIGHTS, FLIGHTS_TABLE)}"
flights_row = next(m for m in page(owed_day)["items"] if m["id"] == ids["s2"])
world(
    "recreation",
    owed_day,
    presence(owed_day, owed=owed_ids),
    "owed-one",
    new=[ids["o7"]],
    owed=owed_ids,
    extra_routes=[
        {"on": f"GET /api/messages/{ids['s2']}", "then": [answer("message-s2.json")]}
    ],  # the table plate reads its message
    extra_bodies={"message-s2.json": flights_row},
)

# test 13: three failed reads, then a success held 1.5 s so the stale state is
# observable
quiet_mail = presence(
    answered_day,
    "working",
    work=work("2026-11-28T14:29:44.207153+00:00", ["mail"], "gmail", "read"),
)
world(
    "stale-presence",
    answered_day,
    quiet_mail,
    "quiet-mail",
    presence_then=[
        answer("presence.json", etag="quiet-mail"),
        answer("unavailable.json", status=503),
        answer("unavailable.json", status=503),
        answer("unavailable.json", status=503),
        answer("presence.json", etag="quiet-mail", hold=1500),
    ],
    extra_bodies={"unavailable.json": UNAVAILABLE},
)

# test 14, the head: one scenario per mark and legend state, each a full presence body
world("presence-idle", answered_day, presence(answered_day), "idle-answered-day")

received_day = [*answered_day, projector("2026-11-28T14:29:51.208337")]
world(
    "presence-received",
    received_day,
    presence(
        received_day, "queued", you={"state": "queued", "ahead": 0}, queued=(1, 0)
    ),
    "received",
)

working_day = [*answered_day, projector("2026-11-28T14:29:12.660431")]
world(
    "presence-owner-working",
    working_day,
    presence(
        working_day,
        "working",
        work=work("2026-11-28T14:29:17.904927+00:00", ["you"], "gmail", "read"),
        you={"state": "working", "ahead": 0},
    ),
    "owner-reading-mail",
)
thinking_day = [*answered_day, projector("2026-11-28T14:29:48.517203")]
world(
    "presence-owner-thinking",
    thinking_day,
    presence(
        thinking_day,
        "working",
        work=work("2026-11-28T14:29:49.120884+00:00", ["you"], None, None),
        you={"state": "working", "ahead": 0},
    ),
    "owner-thinking",
)
other_day = [*answered_day, projector("2026-11-28T14:29:20.004316")]
world(
    "presence-owner-other",
    # a stock tool that is neither a command nor a web search (presence.py:68-77)
    other_day,
    presence(
        other_day,
        "working",
        work=work("2026-11-28T14:29:21.338127+00:00", ["you"], "other", "read"),
        you={"state": "working", "ahead": 0},
    ),
    "owner-other",
)

world("presence-quiet-mail", answered_day, quiet_mail, "quiet-mail")
world(
    "presence-quiet-thinking",
    answered_day,
    presence(
        answered_day,
        "working",
        work=work("2026-11-28T14:29:56.702114+00:00", ["mail"], None, None),
    ),
    "quiet-thinking",
)
world(
    "presence-quiet-todo",
    answered_day,
    presence(
        answered_day,
        "working",
        work=work("2026-11-28T14:28:02.883410+00:00", ["todo"], "work", "write"),
    ),
    "quiet-todo",
)
world(
    "presence-quiet-result",
    answered_day,
    presence(
        answered_day,
        "working",
        work=work("2026-11-28T14:29:31.551908+00:00", ["result"], "drive", "write"),
    ),
    "quiet-result",
)
world(
    "presence-quiet-untriggered",
    answered_day,
    presence(
        answered_day,
        "working",
        work=work("2026-11-28T14:29:50.004127+00:00", [], "calendar", "read"),
    ),
    "quiet-untriggered",
)
world(
    "presence-workers", answered_day, presence(answered_day, workers=2), "workers-two"
)
world(
    "presence-one-worker",
    answered_day,
    presence(answered_day, workers=1),
    "workers-one",
)
world(
    "presence-owed",
    owed_day,
    presence(owed_day, owed=owed_ids),
    "owed-one",
    new=[ids["o7"]],
    owed=owed_ids,
)

# a quota reset is datetime.fromtimestamp(int, UTC): whole seconds (provider_runtime
# codex_control.py:1251)
quota_day = [*answered_day, projector("2026-11-28T14:27:40.551093")]
world(
    "presence-standby-quota",
    quota_day,
    presence(
        quota_day,
        "standby",
        until="2026-12-01T09:00:00+00:00",
        reason="quota",
        you={"state": "standby", "ahead": 0},
        queued=(1, 0),
    ),
    "standby-quota",
)
world(
    "presence-standby-quota-unknown",
    answered_day,
    presence(answered_day, "standby", reason="quota", queued=(0, 1)),
    "standby-quota-unknown",
)
world(
    "presence-standby-unavailable",
    answered_day,
    presence(answered_day, "standby", reason="unavailable", queued=(0, 1)),
    "standby-unavailable",
)
retry_day = [*answered_day, projector("2026-11-28T14:26:02.319847")]
world(
    "presence-retrying",
    retry_day,
    presence(
        retry_day,
        "retrying",
        until="2026-11-28T14:41:07.338190+00:00",
        you={"state": "retrying", "ahead": 0},
        queued=(1, 0),
    ),
    "retrying",
)
paused_day = answered_day + pause
world("presence-paused", paused_day, presence(paused_day, "paused"), "paused")

# test 17: the densest head and index. a reset on another day with a two-digit date
# gives
# 42 characters, the length of the longest working legend; with a two-digit new count.
dense_day = friday + away_morning
world(
    "dense-head-index",
    dense_day,
    presence(
        dense_day,
        "standby",
        until="2026-11-30T09:00:00+00:00",
        reason="quota",
        queued=(0, 1),
    ),
    "standby-quota-monday",
    new=[m["id"] for m in away_morning],
)

# test 20
scenario("signed-out", [], {})
missing_receipt = {"on": "GET /api/submissions/*", "then": [answer(None, status=404)]}
scenario(
    "held-before-update",
    [
        {
            "on": "PUT /api/messages/*",
            "then": [answer(None, status=503), answer(None, status=426)],
        },
        missing_receipt,
    ],
    {},
)
scenario(
    "update-recovers",
    [
        {
            "on": "GET /api/messages",
            "then": [
                answer("update.json", status=426),
                answer(None, status=503),
                answer(None, status=503),
                answer("messages.json"),
            ],
        },
    ],
    {"update.json": UPDATE, "messages.json": page([], [], [])},
)
scenario(
    "update-required",
    [
        {
            "on": "GET /api/presence",
            "then": [answer("presence.json", etag="idle-answered-day")],
        },
        {"on": "GET /api/messages", "then": [answer("update.json", status=426)]},
        {"on": "GET /api/home", "then": [answer("update.json", status=426)]},
        {"on": "GET /api/artifacts", "then": [answer("update.json", status=426)]},
        {"on": "POST /api/shown", "then": [answer("update.json", status=426)]},
        {"on": "POST /api/shown/clear", "then": [answer("update.json", status=426)]},
        missing_receipt,
        {"on": "PUT /api/messages/*", "then": [answer("update.json", status=426)]},
    ],
    {"presence.json": presence(answered_day), "update.json": UPDATE},
)

# ---- write

if OUT.exists():
    shutil.rmtree(OUT)
for name, (routes, bodies) in scenarios.items():
    directory = OUT / name
    directory.mkdir(parents=True)
    (directory / "scenario.json").write_text(
        json.dumps({"now": NOW, "routes": routes}, indent=2, ensure_ascii=False) + "\n"
    )
    for file, body in bodies.items():
        (directory / file).write_text(
            json.dumps(body, indent=2, ensure_ascii=False) + "\n"
        )

print("table route", TABLE_ROUTE)

print(json.dumps(ids, indent=0))
