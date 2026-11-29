"""write the hours unit's fixture scenarios from one invented day.

shapes follow the server as recorded in shapes.md. from this directory:
python3 -I make.py scenarios, then python3 -I check.py scenarios ../rig/scenarios/base.
"""

import hashlib
import json
import shutil
import sys
import uuid
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

OUT = Path(sys.argv[1])
NOW = "2026-11-28T14:30:00Z"
# gmt in november: owner-local and device (utc) dates agree; bst until 25 oct 2026
ZONE = "Europe/London"
# the rig base's drive subject (rig/scenarios/base/drive.json)
SUBJECT = "109876543210987654321"


def uid(name: str) -> str:
    digest = hashlib.sha256(("jarvis-hours-fixture:" + name).encode()).digest()[:16]
    return str(uuid.UUID(bytes=digest, version=4))


def rev(name: str) -> str:
    return hashlib.sha1(("jarvis-hours-fixture:" + name).encode()).hexdigest()


def at(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


def string_time(value: datetime) -> str:
    # a string the server formats itself with isoformat(): presence (a JSONResponse) and
    # every cursor -> "+00:00"
    return value.isoformat()


def json_time(value: datetime) -> str:
    # a datetime a handler returns: fastapi takes the response model from the handler's
    # `-> dict[str, Any]`, so
    # pydantic's json mode writes it, utc as "Z" (run on fastapi 0.143.0, pydantic
    # 2.12.5); model_dump(mode="json")
    # of a record does the same
    return value.isoformat().replace("+00:00", "Z")


def cursor(when: datetime, identifier: str) -> str:
    # home_reads.conversation and todo_results: f"{at.isoformat()}~message~{id}"
    return f"{string_time(when)}~message~{identifier}"


def encoded(value: str) -> str:
    # android.net.Uri.encode, as ChatShown.kt:161 and TodoViewer.kt:83 send a cursor
    return quote(value, safe="-_.!~*'()")


# todos ---------------------------------------------------------------------

STATE_RANK = {"doing_now": 0, "blocked": 1, "next_up": 2, "backlog": 3}
TODAY = date(2026, 11, 28)


class Todo:
    def __init__(
        self,
        key,
        title,
        state,
        due=None,
        updated="2026-11-20T09:00:00",
        created="2026-11-10T09:00:00",
        content="",
        wake=None,
        repeat=None,
        wake_until=None,
    ):
        self.key, self.id, self.title, self.state = (
            key,
            uid("todo:" + key),
            title,
            state,
        )
        self.due = date.fromisoformat(due) if due else None
        self.updated, self.created = at(updated), at(created)
        self.content, self.wake, self.repeat = (
            content,
            at(wake) if wake else None,
            repeat,
        )
        self.wake_until = wake_until

    def summary(self, section):
        return {
            "id": self.id,
            "title": self.title,
            "state": self.state,
            "due_date": self.due.isoformat() if self.due else None,
            "section": section,
        }

    def record(self, as_of):
        return {
            "record": {
                "id": self.id,
                "title": self.title,
                "state": self.state,
                "due_date": self.due.isoformat() if self.due else None,
                # work.py:255-279, 333, 535: a wake takes the assigning action's id. at
                # creation that is
                # the todo's own id; publish_due keeps it across occurrences and never
                # sets updated_at.
                # so a record never updated carries wake_id = id, and a moved wake gets
                # a new one.
                "wake_id": (
                    self.id
                    if self.updated == self.created
                    else uid(f"wake:{self.key}:{self.wake.isoformat()}")
                )
                if self.wake
                else None,
                "wake_at": json_time(self.wake) if self.wake else None,
                "repeat": self.repeat,
                "wake_until": self.wake_until,
                "updated_at": json_time(self.updated),
                "content": self.content,
                "created_at": json_time(self.created),
            },
            "as_of": json_time(at(as_of)),
            "timezone": ZONE,
        }


def todo_index(todos, as_of):
    """work.py web_list: sections and order exactly as the server computes them."""
    assert sum(t.state == "next_up" for t in todos) <= 3, "next_up holds at most three"

    def due_order(t):
        return (
            t.due is None,
            t.due or date.max,
            STATE_RANK[t.state],
            -t.updated.timestamp(),
            t.id,
        )

    future = sorted((t for t in todos if t.due and t.due > TODAY), key=due_order)
    next_id = future[0].id if future else None

    def section(t):
        if t.due and t.due <= TODAY:
            return "due"
        if t.id == next_id:
            return "next_deadline"
        return t.state

    rank = {"due": -2, "next_deadline": -1, **STATE_RANK}
    ordered = sorted(todos, key=lambda t: (rank[section(t)], *due_order(t)))
    items = [t.summary(section(t)) for t in ordered]
    return {
        "as_of": json_time(at(as_of)),
        "timezone": ZONE,
        "today": TODAY.isoformat(),
        "offset": 0,
        "total": len(items),
        "backlog_remaining": sum(i["section"] == "backlog" for i in items),
        "items": items,
    }


def result_pages(rows):
    """home_reads.todo_results: newest first, 50 a page, a cursor while more remain."""
    newest = sorted(rows, key=lambda m: (m.at, m.id), reverse=True)
    pages, before = [], None
    for start in range(0, max(len(newest), 1), 50):
        chunk = newest[start : start + 50]
        more = start + 50 < len(newest)
        pages.append(
            (
                before,
                {
                    "items": [
                        {
                            "message_id": m.id,
                            "at": json_time(m.at),
                            "label": m.label,
                            "file_ref": m.file_ref,
                        }
                        for m in chunk
                    ],
                    "next_before": cursor(chunk[-1].at, chunk[-1].id) if more else None,
                },
            )
        )
        before = pages[-1][1]["next_before"]
    return pages


passport = Todo(
    "passport",
    "renew passport",
    "next_up",
    due="2026-11-28",
    updated="2026-11-27T16:44:38.771093",
    created="2026-11-24T10:15:31.402277",
    content="the form is filled; the photo is missing.",
    wake="2026-11-28T16:00:00",
)
library = Todo(
    "library",
    "return the library books",
    "backlog",
    due="2026-11-26",
    updated="2026-11-21T09:03:10.554310",
    created="2026-11-05T12:00:41.019388",
    content="three books, the counter closes at 17:00 on saturdays.",
)
referee = Todo(
    "referee",
    "reply to the referee",
    "next_up",
    due="2026-11-30",
    updated="2026-11-28T14:10:48.556120",
    created="2026-11-18T08:20:12.771904",
    content="second round for the journal. the three cited papers are in drive; the "
    "summary is under way.",
    wake="2026-11-29T18:00:00",
)
summary = Todo(
    "summary",
    "summary of the three papers",
    "doing_now",
    updated="2026-11-28T14:10:51.204833",
    created="2026-11-28T14:10:51.204833",
    content="half a page per paper, for the referee report.",
)
flight = Todo(
    "flight",
    "book a flight for friday's review",
    "blocked",
    due="2026-12-03",
    updated="2026-11-28T09:12:22.640187",
    created="2026-11-28T08:58:05.117300",
    content="be there by 13:00. waiting on the choice between the 07:10 and the 09:40.",
)
expense = Todo(
    "expense",
    "expense claim for the october conference",
    "blocked",
    due="2026-12-04",
    updated="2026-11-26T10:11:49.310522",
    created="2026-10-19T17:44:09.360522",
    content=(
        "the hotel and train receipts are filed. the taxi from the airport on 14 "
        "october is missing; "
        "the firm said it would email a copy.\n\n"
        "the claim form is half done. it needs the taxi line and the cost code, "
        "which the "
        "department office may have changed for the new year."
    ),
    wake="2026-11-30T09:00:00",
    repeat={"at": "09:00", "zone": ZONE, "type": "weekly", "weekdays": ["mon"]},
    wake_until="2026-12-04",
)
lab = Todo(
    "lab",
    "move the lab meeting to tuesdays",
    "blocked",
    updated="2026-11-25T11:30:18.664098",
    created="2026-11-23T10:02:55.200019",
    content="waiting on replies from two of the five. asked on wednesday.",
)
insurance = Todo(
    "insurance",
    "renew the car insurance",
    "backlog",
    due="2026-12-12",
    updated="2026-11-14T08:41:27.331002",
    created="2026-11-14T08:41:27.331002",
)
boiler = Todo(
    "boiler",
    "book the boiler service",
    "backlog",
    updated="2026-11-19T19:10:44.012287",
    created="2026-11-19T19:10:44.012287",
)
reading = Todo(
    "reading",
    "send the reading list to the new students",
    "backlog",
    updated="2026-11-17T13:05:30.881730",
    created="2026-11-12T16:20:09.447761",
)
grant = Todo(
    "grant",
    "draft the outline for the grant renewal",
    "backlog",
    due="2027-01-15",
    updated="2026-11-09T10:00:12.290004",
    created="2026-11-09T10:00:12.290004",
)
photos = Todo(
    "photos",
    "sort the photos from october",
    "backlog",
    updated="2026-11-03T21:14:50.731115",
    created="2026-11-03T21:14:50.731115",
)
tyre = Todo(
    "tyre",
    "replace the bike's back tyre",
    "backlog",
    updated="2026-11-02T08:12:33.095420",
    created="2026-11-02T08:12:33.095420",
)
brahms = Todo(
    "brahms",
    "learn the second brahms intermezzo",
    "backlog",
    updated="2026-10-28T20:40:02.818356",
    created="2026-10-28T20:40:02.818356",
)
dentist = Todo(
    "dentist",
    "find a dentist near the new flat",
    "backlog",
    updated="2026-10-24T09:55:16.204473",
    created="2026-10-24T09:55:16.204473",
)

FIFTEEN = [
    library,
    passport,
    referee,
    flight,
    summary,
    expense,
    lab,
    insurance,
    boiler,
    reading,
    grant,
    photos,
    tyre,
    brahms,
    dentist,
]

# dense day only
council = Todo(
    "council",
    (
        "write to the council about the parking permit for the new flat "
        "before the old one lapses at the end of the month"
    ),
    "doing_now",
    due="2026-11-27",
    updated="2026-11-27T12:31:09.552810",
    created="2026-11-16T18:03:41.118072",
)
nursery = Todo(
    "nursery",
    "pay the nursery's december invoice",
    "blocked",
    due="2026-11-28",
    updated="2026-11-26T08:15:22.640031",
    created="2026-11-25T07:59:48.003366",
    content="waiting on the invoice number from the office.",
)
plumber = Todo(
    "plumber",
    "get the boiler looked at before the 10th",
    "blocked",
    due="2026-12-10",
    updated="2026-11-28T13:20:31.118204",
    created="2026-11-28T13:02:13.006421",
    content="two quotes in. waiting on the choice.",
)
reagents = Todo(
    "reagents",
    "order the reagents for the january imaging run",
    "next_up",
    due="2026-12-08",
    updated="2026-11-27T11:04:18.220391",
    created="2026-11-27T11:04:18.220391",
    content="the supplier needs two weeks. the order form is in drive.",
)
present = Todo(
    "present",
    "buy a present for my godson's birthday",
    "backlog",
    due="2026-12-19",
    updated="2026-11-22T17:48:03.551902",
    created="2026-11-22T17:48:03.551902",
)
thesis = Todo(
    "thesis",
    (
        "read the methods chapter of the thesis draft and send comments, at least on "
        "the imaging pipeline and the statistics"
    ),
    "backlog",
    updated="2026-11-12T09:30:00.120449",
    created="2026-11-12T09:30:00.120449",
)
gym = Todo(
    "gym",
    "cancel the gym membership before it renews in january",
    "backlog",
    updated="2026-11-01T07:22:16.937714",
    created="2026-11-01T07:22:16.937714",
)
briefing = Todo(
    "briefing",
    "send the morning briefing at 07:00",
    "backlog",
    updated="2026-10-05T19:12:40.331208",
    created="2026-10-05T19:12:40.331208",
    content="the day's calendar and any mail that needs an answer. a few lines.",
    wake="2026-11-29T07:00:00",
    repeat={"at": "07:00", "zone": ZONE, "type": "daily"},
)

DENSE = [
    library,
    passport,
    nursery,
    council,
    referee,
    flight,
    summary,
    expense,
    lab,
    plumber,
    reagents,
    insurance,
    present,
    grant,
    reading,
    photos,
    tyre,
    brahms,
    dentist,
    thesis,
    gym,
    briefing,
]


# messages ------------------------------------------------------------------

CLAIM_PDF = "1Qx7m2VbT9aKcL4dRp0sWnEuYh3fGjZiO"


def needs_input(question, context=""):
    # terminal.render_terminal for needs_input
    content = f"i need one detail: {question}"
    return f"{context}\n\n{content}" if context else content


def partial(limitation, text, question):
    # terminal.render_terminal for partial with a question
    return f"partial result — {limitation}\n\n{text}\n\n{question}"


class Message:
    def __init__(
        self,
        key,
        role,
        source,
        when,
        text,
        ref=None,
        sources=None,
        result_for=None,
        request=None,
        file_ref=None,
        block=None,
    ):
        self.key, self.id, self.role, self.source, self.at = (
            key,
            uid("message:" + key),
            role,
            source,
            at(when),
        )
        self.text, self.sources = text, sources
        self.result_for, self.file_ref = result_for, file_ref
        # native_journal._todo_result_home (1641-1700): a result answers an owner
        # message about the todo,
        # a wake of the todo, or the request that created it. "wake" inputs are host
        # rows, outside the chat.
        if result_for:
            assert request == "wake" or (
                request.role == "owner"
                and request.at < self.at
                and request.ref == {"id": result_for.id, "kind": "todo"}
            ), key
        # _MESSAGES: home.ref, else the todo_result's todo as jsonb ({"id", "kind"} in
        # jsonb key order)
        self.ref = (
            ref
            if ref
            else ({"id": result_for.id, "kind": "todo"} if result_for else None)
        )
        # native_journal.py:1722-1724: the first nonblank line of response.text (all
        # results here are answered)
        self.label = (
            next(line.strip()[:120] for line in text.splitlines() if line.strip())
            if result_for
            else None
        )
        # home_reads._MESSAGES builds the block with jsonb_build_object: jsonb key
        # order, shortest key first
        self.block = (
            None
            if block is None
            else {
                "id": self.id,
                "state": "superseded",
                "reason": block["reason"],
                "remedy": "none",
                "product": block["product"],
                "retry_at": None,
                "revision": 1,
                "operation": block["operation"],
                "recorded_state": "needs_owner",
                "history": "the pending label was still present",
            }
        )

    def item(self):
        # every final with content stores sources_v1, [] when it cites nothing
        # (native_journal.py:1902)
        return {
            "id": self.id,
            "role": self.role,
            "source": self.source,
            "at": json_time(self.at),
            "text": self.text,
            "workspace_block": self.block,
            "ref": self.ref,
            "present": None,
            "sources": (self.sources or []) if self.source == "native_final" else None,
            "artifact_links": [],
            "drafts": [],
            "draft_revision_id": None,
            "draft_revision_error": None,
            "files": [],
            "proposals": [],
        }


def mail(slots):
    return [
        {"slot": n, "kind": kind, "state": "available"}
        for n, kind in enumerate(slots, 1)
    ]


def drive_file(identifier):
    # m.home #> '{todo_result,file_ref}' is jsonb: keys come back shortest first
    return {"id": identifier, "kind": "drive_file", "page": None, "subject": SUBJECT}


m01 = Message(
    "m01",
    "owner",
    "web",
    "2026-11-27T16:40:12.331907",
    "what does the passport photo need to look like?",
    ref={"id": passport.id, "kind": "todo"},
)
m02 = Message(
    "m02",
    "assistant",
    "native_final",
    "2026-11-27T16:44:51.902114",
    "found the photo rules\n\n"
    "- 50 by 70 mm, in colour, taken within six months\n"
    "- a plain white ground, no shadows\n"
    "- neutral expression, eyes open, nothing covering the face\n\n"
    "they are in the passport office's confirmation ([the passport office\u2019s "
    "email · 24 nov](#source-1)). "
    "the form is saved and needs only the photo code from the booth.",
    sources=mail(["mail"]),
    result_for=passport,
    request=m01,
)
m10 = Message(
    "m10",
    "owner",
    "web",
    "2026-11-28T08:58:03.120554",
    "i need to be at friday's review by 13:00. find me a morning flight.",
)
m11 = Message(
    "m11",
    "assistant",
    "native_progress",
    "2026-11-28T09:01:17.640021",
    "checking friday's morning fares",
)
# owed: needs_input with context
m12 = Message(
    "m12",
    "assistant",
    "native_final",
    "2026-11-28T09:12:40.517388",
    needs_input(
        "which flight, 07:10 or 09:40?",
        "two morning flights reach friday's review in time and cost the same.\n\n"
        "| flight | departs | lands | fare |\n"
        "| --- | --- | --- | --- |\n"
        "| early | 07:10 | 08:20 | £96 |\n"
        "| late | 09:40 | 10:50 | £96 |\n\n"
        "both fares are in the airline's confirmation ([the airline\u2019s email · "
        "28 nov](#source-1)). "
        "the 09:40 leaves two hours for the train in. the 07:10 means leaving home "
        "at 05:30.",
    ),
    sources=mail(["mail"]),
)
m20 = Message(
    "m20",
    "owner",
    "web",
    "2026-11-28T10:31:44.008812",
    "the lab backup failed again last night. what does the log say?",
)
m21 = Message(
    "m21",
    "assistant",
    "native_final",
    "2026-11-28T10:36:09.774530",
    "the archive disk filled at 02:14 and the job stopped ([the backup report · 28 "
    "nov](#source-1)).\n\n"
    "```\n"
    "2026-11-28T02:14:07Z backup[4121]: rsync: write failed on "
    '"/archive/lab/2026-11-28/raw/'
    'session-0412/imaging-stack-0412-channel-2-registered.tif": No space left on '
    "device (28)\n"
    "2026-11-28T02:14:07Z backup[4121]: rsync error: error in file IO (code 11) at "
    "receiver.c(381) "
    "[receiver=3.2.7]\n"
    "```\n\n"
    "the disk is 98% full. the 2024 raw sessions take 1.9 TB; moving them to cold "
    "storage frees "
    "enough for about a month.",
    sources=mail(["mail"]),
)
m14 = Message(
    "m14",
    "owner",
    "web",
    "2026-11-28T13:58:21.450960",
    "can you move thursday's seminar and tell marta?",
)
# owed: needs_input with no context
m15 = Message(
    "m15",
    "assistant",
    "native_final",
    "2026-11-28T14:05:33.208117",
    needs_input("which seminar, the reading group or the methods seminar?"),
)
m16 = Message(
    "m16",
    "assistant",
    "native_final",
    "2026-11-28T14:11:02.093355",
    "the referee report is due monday. i pulled the three papers it cites and "
    "started the summary.\n\n"
    "1. *drift-diffusion under time pressure*, 2024\n"
    "2. *a hierarchical account of choice confidence*, 2025\n"
    "3. *the metabolic cost of a spike*, 2023\n\n"
    "the summary will be in drive by this evening.",
    result_for=referee,
    request="wake",
)  # the referee's one-off wake at 14:10; its attempt set the next

# dense day additions
d01 = Message(
    "d01",
    "owner",
    "web",
    "2026-11-20T15:31:10.205776",
    "when do the taxi firm's receipts usually arrive?",
    ref={"id": expense.id, "kind": "todo"},
)
d02 = Message(
    "d02",
    "assistant",
    "native_final",
    "2026-11-20T15:40:51.660413",
    "the firm's taxi receipts come by email within five working days\n\n"
    "the last three took two, four and five days ([the taxi firm\u2019s email · 13 "
    "nov](#source-1)). "
    "i'll look again on monday.",
    sources=mail(["mail"]),
    result_for=expense,
    request=d01,
)
dx = Message(
    "dx",
    "owner",
    "web",
    "2026-11-26T10:08:27.502913",
    "the hotel and train receipts came by mail. file them for the october claim.",
    ref={"id": expense.id, "kind": "todo"},
)
d03 = Message(
    "d03",
    "assistant",
    "native_final",
    "2026-11-26T10:12:03.884120",
    "filed the hotel and train receipts; the taxi receipt is still missing\n\n"
    "both are in the claims folder as one pdf. the claim form needs the taxi line "
    "and the cost code.",
    result_for=expense,
    request=dx,
    file_ref=drive_file(CLAIM_PDF),
)
d04 = Message(
    "d04",
    "owner",
    "web",
    "2026-11-27T18:52:30.114027",
    "what did we pay for gas in october? the bill should be in my mail.",
)
# owed: partial with a question
m33 = Message(
    "m33",
    "assistant",
    "native_final",
    "2026-11-27T19:05:12.336709",
    partial(
        "the october gas bill is not in your mail yet",
        "september's bill was £61.40 ([the supplier\u2019s email · 5 "
        "oct](#source-1)) and august's £48.15 "
        "([the supplier\u2019s email · 4 sep](#source-2)). the supplier "
        "sends each bill around the 5th of the following month, so october's is "
        "three weeks late.",
        "is the october bill on paper, or shall i draft a request to the supplier?",
    ),
    sources=mail(["mail", "mail"]),
)
m30 = Message(
    "m30",
    "owner",
    "web",
    "2026-11-28T13:02:11.517032",
    "find a plumber who can look at the boiler before the 10th, and what it would "
    "cost.",
)
# owed: needs_input with context that opens with markdown and citations
m31 = Message(
    "m31",
    "assistant",
    "native_final",
    "2026-11-28T13:20:47.093901",
    needs_input(
        "which one, orchard lane on wednesday or kilnworth on monday?",
        "two plumbers can come before the 10th: **orchard lane plumbing** on "
        "wednesday 2 december "
        "in the morning, £85 call-out, and **kilnworth heating** on monday 7 "
        "december in the "
        "afternoon, £70 call-out but £20 more per hour after the first.\n\n"
        "both are on the gas safe register and both quotes include the first hour "
        "([orchard lane\u2019s email · 27 nov](#source-1); [kilnworth\u2019s email "
        "· 28 nov](#source-2)).",
    ),
    sources=mail(["mail", "mail"]),
)
# a dated gmail source block. its operation is history.
k01 = Message(
    "k01",
    "assistant",
    "workspace_block",
    "2026-11-28T11:42:07.318420",
    "gmail hit a problem checking for new mail.",
    block={
        "reason": "label_still_present",
        "product": "gmail",
        "operation": "unlabel_message",
    },
)
# the briefing todo's creation, so the dense day's conversation reaches back before it
o05 = Message(
    "o05",
    "owner",
    "web",
    "2026-10-05T19:11:02.640113",
    "send me a short briefing every morning at 07:00: the day's calendar and any "
    "mail that needs an answer.",
)
b05 = Message(
    "b05",
    "assistant",
    "native_final",
    "2026-10-05T19:12:58.090412",
    "set: a briefing every morning at 07:00 from tomorrow, with the day's calendar "
    "and any mail that "
    "needs an answer.",
)
# owed for five weeks, on the conversation's second page: hours reads its title by id
o22 = Message(
    "o22",
    "owner",
    "web",
    "2026-10-22T18:40:16.771520",
    "book a piano tuner for some time in the new year.",
)
m22 = Message(
    "m22",
    "assistant",
    "native_final",
    "2026-10-22T18:47:03.215598",
    needs_input(
        "evenings or saturday mornings?",
        "two tuners nearby take january bookings: one on weekday evenings, one on "
        "saturday "
        "mornings.",
    ),
)

NUMBERS = ["no", "one", "two", "three", "four"]


def briefing_message(day):
    n = day.toordinal()
    if day.weekday() >= 5:
        first = "nothing in the calendar today"
    else:
        meetings = 1 + (n * 5) % 4
        start = ["08:30", "09:00", "09:30", "10:00", "11:15"][n % 5]
        first = (
            f"one meeting today, at {start}"
            if meetings == 1
            else f"{NUMBERS[meetings]} meetings today, the first at {start}"
        )
    answers = (n * 3) % 5
    subject = "email needs" if answers == 1 else "emails need"
    second = (
        "no mail needs an answer."
        if answers == 0
        else f"{NUMBERS[answers]} {subject} an answer."
    )
    # the daily rule is 07:00 in the owner zone (work_schedule.py), so 06:00z until bst
    # ends on 25 oct
    scheduled = datetime.combine(day, time(7), tzinfo=ZoneInfo(ZONE)).astimezone(UTC)
    finished = scheduled + timedelta(
        seconds=4 + n % 40, microseconds=(n * 7919) % 1000000
    )
    return Message(
        "b" + day.isoformat(),
        "assistant",
        "native_final",
        finished.replace(tzinfo=None).isoformat(),
        f"{first}\n\n{second}",
        result_for=briefing,
        request="wake",
    )


BRIEFINGS = [
    briefing_message(date(2026, 10, 6) + timedelta(days=i)) for i in range(54)
]  # 6 oct to 28 nov

DAY = [m01, m02, m10, m11, m12, m20, m21, m14, m15, m16]
EXPENSE = [d01, d02, dx, d03]
DENSE_DAY = [
    o05,
    b05,
    o22,
    m22,
    *EXPENSE,
    m01,
    m02,
    d04,
    m33,
    m10,
    m11,
    m12,
    m20,
    m21,
    k01,
    m30,
    m31,
    m14,
    m15,
    m16,
    *BRIEFINGS,
]


def chat_pages(messages, new, owed):
    """home_reads.conversation: the newest 50 per page, oldest first within "
    "it, a cursor while more remain."""
    newest = sorted(messages, key=lambda m: (m.at, m.id), reverse=True)
    tracked = {
        m.id
        for m in messages
        if m.role == "assistant" and m.source != "native_progress"
    }
    assert all(m.id in tracked for m in new)
    owed_ids = [m.id for m in sorted(owed, key=lambda m: (m.at, m.id), reverse=True)]
    pages, before = [], None
    for start in range(0, len(newest), 50):
        chunk = newest[start : start + 50]
        more = start + 50 < len(newest)
        ids = {m.id for m in chunk}
        pages.append(
            (
                before,
                {
                    "items": [m.item() for m in reversed(chunk)],
                    "next_before": cursor(chunk[-1].at, chunk[-1].id) if more else None,
                    "new": [
                        m.id
                        for m in sorted(new, key=lambda m: (m.at, m.id))
                        if m.id in ids
                    ],
                    "new_total": len(new),
                    "owed": owed_ids,
                    "owed_total": len(owed_ids),
                    **({"agy_queued": False} if before is None else {}),
                    "permission": None,
                },
            )
        )
        before = pages[-1][1]["next_before"]
    return pages


def chat_token(messages):
    # home_reads.conversation_token: the newest row's at, id and the conversation's size
    head = max(messages, key=lambda m: (m.at, m.id))
    return hashlib.sha256(
        f"{head.at.isoformat()}~{head.id}~{len(messages)}".encode()
    ).hexdigest()


def presence(owed, chat, work=None, as_of="2026-11-28T14:30:00.081342"):
    return {
        "as_of": string_time(at(as_of)),
        "state": "working" if work else "idle",
        "until": None,
        "reason": None,
        "draining": False,
        "work": work,
        "you": None,
        "queued": {"you": 0, "other": 0},
        "workers": 0,
        "owed": [
            {"kind": "owner_input", "href": f"/m/{m.id}"}
            for m in sorted(owed, key=lambda m: (m.at, m.id), reverse=True)
        ],
        "chat": chat,
    }


def presence_tag(body):
    # home_http.read_presence: sha256 of the rfc 8785 bytes of the state, which is the
    # body without as_of.
    # for these values (ascii keys, no floats) jcs is sorted keys and no whitespace.
    state = {key: value for key, value in body.items() if key != "as_of"}
    canonical = json.dumps(
        state, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


SUMMARY_WORK = {
    "since": string_time(at("2026-11-28T14:29:18.402113")),
    "triggers": ["todo"],
    "activity": "drive",
    "mode": "write",
}


# catalog -------------------------------------------------------------------


def edition(name, title, description, change, published):
    return {
        "rev": rev(name),
        "title": title,
        "description": description,
        "change": change,
        "published_at": published,
    }


WEEK_SLUG = "the-week-ahead"
# oldest first, as the catalog stores them; stamped as the publisher writes them
# (home_pages.py:324)
WEEK = [
    edition(
        "week-1",
        "the week ahead",
        "what is on for the lab and the house, monday to sunday.",
        None,
        "2026-11-14T07:00:09.204118Z",
    ),
    edition(
        "week-2",
        "the week ahead",
        "what is on for the lab and the house, monday to sunday.",
        "adds the seminar room change.",
        "2026-11-21T07:00:11.661902Z",
    ),
    edition(
        "week-3",
        "the week ahead",
        "what is on for the lab and the house, monday to sunday.",
        "adds the boiler visit and the referee deadline.",
        "2026-11-28T07:00:12.318047Z",
    ),
]
READING_SLUG = "reading-list-for-the-spring-term-seminar"
READING = [
    edition(
        "reading-1",
        "reading list for the spring term seminar",
        "twelve papers, two a week, with the questions for each session.",
        None,
        "2026-11-17T12:31:40.775310Z",
    ),
]
WORKS = {WEEK_SLUG: WEEK, READING_SLUG: READING}


def catalog():
    items = []
    for slug, editions in WORKS.items():
        current = editions[-1]
        items.append(
            {
                "slug": slug,
                "current": current["rev"],
                "title": current["title"],
                "description": current["description"],
                "edition_count": len(editions),
                "last_published_at": max(e["published_at"] for e in editions),
            }
        )
    items.sort(key=lambda row: row["last_published_at"], reverse=True)
    return {"items": items, "timezone": ZONE}


def work_detail(slug):
    editions = WORKS[slug]
    return {
        "slug": slug,
        "current": editions[-1]["rev"],
        "editions": list(reversed(editions)),
        "timezone": ZONE,
    }


# phone ---------------------------------------------------------------------


def phone(installation=None, fid=None):
    return {
        "installation_id": installation,
        "address_hash": hashlib.sha256(fid.encode()).hexdigest() if fid else None,
    }


OTHER = uid("installation:the-old-phone")
ELSEWHERE = phone(
    OTHER, "fid-of-the-old-phone:" + hashlib.sha256(b"old-phone-fid").hexdigest()
)


# scenarios -----------------------------------------------------------------


def then(body, status=200, etag=None, hold=0):
    entry = {"status": status}
    if etag is not None:
        entry["etag"] = etag
    entry["body"] = body
    entry["holdMillis"] = hold
    return entry


class Scenario:
    def __init__(self, name):
        self.name, self.dir, self.routes = name, OUT / name, []
        if self.dir.exists():
            shutil.rmtree(self.dir)
        self.dir.mkdir(parents=True)

    def route(self, on, *entries):
        self.routes.append({"on": on, "then": list(entries)})

    def body(self, filename, data):
        (self.dir / filename).write_text(
            json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        )
        return filename

    def write(self):
        (self.dir / "scenario.json").write_text(
            json.dumps(
                {"now": NOW, "routes": self.routes}, indent=2, ensure_ascii=False
            )
            + "\n"
        )


def todo_routes(s, todos, as_of="2026-11-28T14:30:00.412907"):
    s.route(
        "GET /api/todos?all=true", then(s.body("todos.json", todo_index(todos, as_of)))
    )


def detail_routes(s, todo, rows, as_of="2026-11-28T14:30:00.523000"):
    s.route(
        f"GET /api/todos/{todo.id}",
        then(s.body(f"todo-{todo.key}.json", todo.record(as_of))),
    )
    for number, (before, data) in enumerate(result_pages(rows), 1):
        query = f"?before={encoded(before)}" if before else ""
        name = (
            f"results-{todo.key}.json"
            if number == 1
            else f"results-{todo.key}-{number}.json"
        )
        s.route(f"GET /api/todos/{todo.id}/results{query}", then(s.body(name, data)))


def conversation_routes(s, owed, day, new, held=()):
    for number, (before, data) in enumerate(chat_pages(day, new, owed), 1):
        query = f"?before={encoded(before)}" if before else ""
        name = "messages.json" if number == 1 else f"messages-{number}.json"
        s.route(f"GET /api/messages{query}", then(s.body(name, data)))
    # hours reads an owed title by id when its row is not in a loaded page; a held
    # answer shows "a reply"
    for m in owed:
        s.route(
            f"GET /api/messages/{m.id}",
            then(
                s.body(f"message-{m.key}.json", m.item()), hold=1500 if m in held else 0
            ),
        )


def owed_routes(s, owed, day, new, work=None, held=()):
    body = presence(owed, chat_token(day), work)
    s.route(
        "GET /api/presence",
        then(s.body("presence.json", body), etag=presence_tag(body)),
    )
    conversation_routes(s, owed, day, new, held)


def home_routes(s, slug):
    s.route(
        "GET /api/home",
        then(
            s.body(
                "home.json",
                {"view": {"kind": "view", "slug": slug, "rev": WORKS[slug][-1]["rev"]}},
            )
        ),
    )
    s.route("GET /api/artifacts", then(s.body("artifacts.json", catalog())))
    s.route(
        f"GET /api/artifacts/{slug}",
        then(s.body(f"work-{slug}.json", work_detail(slug))),
    )
    s.route(
        f"GET /api/artifacts/{slug}/{WORKS[slug][-1]['rev']}/discussion",
        then(s.body(f"discussion-{slug}.json", {"message_id": None})),
    )


# hours board: Hours.dc.html
s = Scenario("hours-board")
owed_routes(s, [m15, m12], DAY, [m15, m16], SUMMARY_WORK)
todo_routes(s, [passport, referee, summary])
detail_routes(s, passport, [m02])
s.write()

# test 3: an owed row follows to its bracketed message; hours keeps its scroll
s = Scenario("owed-follows")
owed_routes(s, [m15, m12], DAY, [m15, m16])
todo_routes(s, FIFTEEN)
s.write()

# test 9: about on an unfolded todo; a second about; the docket from an owed row off
# screen
s = Scenario("about-binds")
owed_routes(s, [m15, m12], DAY, [m15, m16])
todo_routes(s, [passport, referee, flight, summary, expense])
detail_routes(s, passport, [m02])
detail_routes(s, referee, [m16])
s.write()

# test 12, hours half: polled reads. at 14:30:01 a mail starts a quiet attempt (from
# mail, updating todos); the
# working read sees its work.update open, which commits at 14:30:02.70: renew passport
# blocked, a sentence added to
# its notes, its check moved. it ends silent: no chat row (native_journal.py:2063), so
# the chat token holds. todos
# and the record change at their second read.
s = Scenario("hours-polls")
conversation_routes(s, [m15, m12], DAY, [m15, m16])
MAIL_WORK = {
    "since": string_time(at("2026-11-28T14:30:01.204417")),
    "triggers": ["mail"],
    "activity": "work",
    "mode": "write",
}
idle = presence([m15, m12], chat_token(DAY), None, "2026-11-28T14:30:00.081342")
working = presence([m15, m12], chat_token(DAY), MAIL_WORK, "2026-11-28T14:30:02.415830")
before = then(s.body("presence-1.json", idle), etag=presence_tag(idle))
# the idle read after the attempt has the state, so the etag, of the one before it. the
# rig lets an etag name one
# body on its route (Fixtures.kt:179-182), so it is the same bytes, as_of included: the
# server's later as_of
# cannot be served. Presence.kt reads as_of only against work.since
# (Presence.kt:333-334), and work is null here.
s.route(
    "GET /api/presence",
    before,
    then(s.body("presence-2.json", working), etag=presence_tag(working)),
    before,
)
blocked = Todo(
    "passport",
    passport.title,
    "blocked",
    due="2026-11-28",
    updated="2026-11-28T14:30:02.702955",
    created="2026-11-24T10:15:31.402277",
    content="the form is filled; the photo is missing. the post office booth is out of "
    "order until 15:00.",
    wake="2026-11-28T15:30:00",
)
six = [passport, referee, flight, summary, expense, photos]
s.route(
    "GET /api/todos?all=true",
    then(s.body("todos-1.json", todo_index(six, "2026-11-28T14:30:00.412907"))),
    then(
        s.body(
            "todos-2.json",
            todo_index([blocked, *six[1:]], "2026-11-28T14:30:03.418230"),
        )
    ),
)
s.route(
    f"GET /api/todos/{passport.id}",
    then(s.body("todo-passport-1.json", passport.record("2026-11-28T14:30:00.523000"))),
    then(s.body("todo-passport-2.json", blocked.record("2026-11-28T14:30:03.520611"))),
)
s.route(
    f"GET /api/todos/{passport.id}/results",
    then(s.body("results-passport.json", result_pages([m02])[0][1])),
)
s.write()

# test 16, hours part: the published home is a line
s = Scenario("home-line")
home_routes(s, WEEK_SLUG)
s.write()

# test 21: enrolment by itself, slot empty
s = Scenario("alerts-unclaimed")
s.route(
    "GET /api/push/phone",
    then(s.body("phone.json", phone()), etag=uid("phone-generation:empty")),
)
s.write()

# test 21: slot held by another installation
s = Scenario("alerts-elsewhere")
s.route(
    "GET /api/push/phone",
    then(s.body("phone.json", ELSEWHERE), etag=uid("phone-generation:elsewhere")),
)
s.write()

# test 18, unfolded-todo part: an unfolded todo mid-list survives recreation
s = Scenario("todo-unfolded-survives")
owed_routes(s, [m15, m12], DAY + EXPENSE, [m15, m16])
todo_routes(s, FIFTEEN)
detail_routes(s, expense, [d02, d03])
s.write()

# test 17: a long, dense day on hours
s = Scenario("hours-dense-day")
owed_routes(
    s, [m15, m31, m12, m33, m22], DENSE_DAY, [m31, m15, m16], SUMMARY_WORK, held=[m22]
)
todo_routes(s, DENSE)
detail_routes(s, expense, [d02, d03])
detail_routes(s, council, [])
detail_routes(s, briefing, BRIEFINGS)
home_routes(s, READING_SLUG)
s.route(
    "GET /api/push/phone",
    then(s.body("phone.json", ELSEWHERE), etag=uid("phone-generation:elsewhere")),
)
s.write()
