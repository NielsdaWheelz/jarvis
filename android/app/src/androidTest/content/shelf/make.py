"""write the shelf unit's fixture scenarios. run: python3 -I -B make.py

bodies follow the service's shapes; shapes.md names the source line of each.
stdlib only. ids are uuid5 under one namespace so reruns are identical.
`check` refuses a scenario the service could not send; it runs before each is written.
"""

import base64
import hashlib
import json
import re
import shutil
import struct
import uuid
import zlib
from pathlib import Path
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
OUT = HERE / "scenarios"
NOW = "2026-11-28T14:30:00Z"
NS = uuid.UUID("8d3f1c6e-2b7a-4c59-9e04-61a7b2c3d4e5")
# the owner zone of every scenario but shelf-full; utc+0 in november
LONDON = "Europe/London"
NEW_YORK = (
    "America/New_York"  # shelf-full: catalog dates must follow it, not the utc device
)
# the rig base's drive subject (rig/scenarios/base/drive.json), as hours'
SUBJECT = "109876543210987654321"
ACCOUNT = "me@example.org"
ROOT = "0AH3kQ7mZpR2xUk9PVA"
ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"


def uid(name):
    return str(uuid.uuid5(NS, name))


def rev(name, prefix):
    return prefix + hashlib.sha256(name.encode()).hexdigest()[: 40 - len(prefix)]


def drive_id(name):
    digest = hashlib.sha256(name.encode()).digest()
    return "1" + "".join(ALPHABET[b % 64] for b in digest)[:32]


def hex64(name):
    return hashlib.sha256(name.encode()).hexdigest()


def stamp(minute, key):
    """`2026-11-DDTHH:MM:SS` plus six nonzero fraction digits and Z, as "
    "pydantic writes them."""
    fraction = int(hex64("at:" + key)[:5], 16) % 999999 + 1
    return f"2026-11-{minute}.{fraction:06d}Z"


def display(text, limit):
    # home_pages.py _display: the service's own cap on titles (160) and descriptions
    # (240).
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def gmail_link(message_id):
    # workspace_links.py: the account form of a gmail link.
    return f"https://mail.google.com/mail/u/{quote(ACCOUNT, safe='')}/#all/{message_id}"


# the conversation: 54 rows, the newest 50 on the first page


def row(
    ident,
    role,
    source,
    at,
    text,
    *,
    sources=None,
    artifact_links=(),
    drafts=(),
    files=(),
):
    # home_reads.py _MESSAGES column order, then conversation()'s proposals: none, since
    # nothing
    # writes a final's proposal_ids after 0132 (home_reads.py:503-521 only reads them).
    return {
        "id": ident,
        "role": role,
        "source": source,
        "at": at,
        "text": text,
        "workspace_block": None,
        "ref": None,
        "present": None,
        "sources": sources,
        "artifact_links": list(artifact_links),
        "drafts": list(drafts),
        "draft_revision_id": None,
        "draft_revision_error": None,
        "files": list(files),
        "proposals": [],
    }


def ask(key, minute, text, **fields):
    return row(
        uid("message:" + key), "owner", "web", stamp(minute, key), text, **fields
    )


def reply(key, minute, text, **fields):
    return row(
        uid("message:" + key),
        "assistant",
        "native_final",
        stamp(minute, key),
        text,
        **{"sources": [], **fields},
    )


def view(slug, revision):
    # read back from jsonb, whose objects keep shorter keys first, then bytewise.
    return {"rev": revision, "kind": "view", "slug": slug}


SEMINAR = "seminar-autumn-term"
SEMINAR_REVS = [
    rev("seminar:1", "5d0e3b"),
    rev("seminar:2", "c7a2e1"),
    rev("seminar:3", "a41f09"),
]

FLIGHT_TABLE = (
    "| departs | arrives | aisle seat | fare |\n"
    "| --- | --- | --- | --- |\n"
    "| 07:10 | 09:35 | 14c | €182 |\n"
    "| 09:40 | 12:05 | 21d | €164 |"
)
# MessageDocument.kt hashes the table's own source lines joined by "\n".
FLIGHT_TABLE_DIGEST = hashlib.sha256(FLIGHT_TABLE.encode()).hexdigest()

BACKUP_LOG = (
    "2026-11-28T02:14:07Z backup[4121]: upload chunk 0007 to notes-archive: 413 "
    "request "
    "entity too large (limit 104857600 bytes, chunk 118489088 bytes); 6 of 9 "
    "chunks stored"
)

UPLOAD = uid("upload:scan-0412")
DRAFT = uid("action:create-draft-room")

DAY = [
    ask(
        "flight-ask",
        "28T09:10:14",
        "book me on a flight to the conference on the 9th. morning, aisle if you can.",
    ),
    # owed: a needs_input with context, as render_terminal writes it
    # (terminal.py:276-279).
    reply(
        "flight-reply",
        "28T09:12:40",
        "two morning flights on the 9th still have aisle seats:\n\n"
        + FLIGHT_TABLE
        + "\n\n"
        "the 07:10 lands before the opening session; the 09:40 is cheaper and misses "
        "the first talk.\n\ni need one detail: which flight, the 07:10 or the 09:40?",
    ),
    ask(
        "handout-ask",
        "28T11:40:05",
        "make the seminar handout for this term: the three readings and the "
        "week-by-week "
        "plan, on one page i can send out.",
    ),
    reply(
        "handout-reply",
        "28T11:49:30",
        "done: the seminar, autumn term now has the ten-week plan and the three "
        "readings, "
        "each with its pages.\n\n"
        "- weeks one to four: *memory and habit*\n"
        "- weeks five to eight: *attention*\n"
        "- weeks nine and ten: *duration*, with the essay moved to week nine\n\n"
        "the photocopies are not in it; they are already in the pigeonholes.",
        artifact_links=[view(SEMINAR, SEMINAR_REVS[2])],
    ),
    ask(
        "backup-ask",
        "28T12:30:11",
        "the nightly backup didn't run? i got no mail about it.",
    ),
    reply(
        "backup-reply",
        "28T12:31:47",
        "it ran and stopped at 02:14. one chunk was larger than the bucket accepts:\n\n"
        "```\n" + BACKUP_LOG + "\n```\n\n"
        "the chunk holds this month's scanned pdfs. splitting chunks at 64 mb "
        "would fix "
        "it; say if you want the setting changed.",
    ),
    ask(
        "room-ask",
        "28T13:58:21",
        "here is the room booking form, scanned. can the seminar move to thursday "
        "afternoon? ask marta about the room.",
        # jsonb key order, as `files` and `drafts` are built with jsonb_build_object
        # (home_reads.py:96-122)
        files=[
            {
                "id": UPLOAD,
                "name": "scan-0412.pdf",
                "state": "staged",
                "media_type": "application/pdf",
                "disposition": None,
                "unavailable": False,
            }
        ],
    ),
    # a send awaiting the owner, as 0133 has it: an answered final names the draft's
    # create action
    # as its send_request and asks for a review in chat (definitions.py:244-247), so the
    # draft is
    # send_requested (home_reads.py:101-102) and the server sets no present
    # (native_journal.py:1810-1812).
    # the owner answers in the mail viewer, not in chat, so the reply is not owed.
    reply(
        "room-reply",
        "28T14:05:02",
        "thursday is free after two ([marta\u2019s email · 26 nov](#source-1)). i "
        "moved the seminar "
        "to 14:30 in room 204 and drafted a note to marta; it goes once you "
        "approve it.",
        sources=[{"slot": 1, "kind": "mail", "state": "available"}],
        drafts=[
            {
                "subject": "seminar on thursday, room 204",
                "editable": True,
                "request_id": uid("message:room-ask"),
                "send_requested": True,
                "create_action_id": DRAFT,
            }
        ],
    ),
]
M = {
    key: uid("message:" + key)
    for key in (
        "flight-reply",
        "handout-reply",
        "backup-reply",
        "room-reply",
        "essay-reply",
        "plan-reply",
    )
}

# friday 27 november to saturday morning: twenty-one plain exchanges, so the day above
# and these
# fill the first page and the two older deliveries of the seminar sit on the second.
EXCHANGES = [
    (
        "27T10:02:41",
        "what did the referee want changed in the second revision?",
        "27T10:03:15",
        "three things: a clearer account of the sample, the second figure redrawn with "
        "error bars, and the related work moved before the method.",
    ),
    (
        "27T10:40:09",
        "how long would the error bars take?",
        "27T10:40:52",
        "about an hour. the per-subject data is already in the analysis folder, so "
        "only "
        "the plotting script changes.",
    ),
    (
        "27T11:12:30",
        "is the department meeting still at four on monday?",
        "27T11:13:02",
        "yes, 16:00 on monday 30 november, in the staff room. the agenda has not "
        "arrived yet.",
    ),
    (
        "27T12:05:44",
        "what's left on the conference list?",
        "27T12:06:31",
        "the hotel is booked. the flight and the talk slides are not, and registration "
        "closes on 1 december.",
    ),
    (
        "27T12:50:18",
        "register me for the conference at the academic rate.",
        "27T12:51:40",
        "registration needs a card payment, which stays with you. the academic rate is "
        "€240 until 1 december.",
    ),
    (
        "27T13:30:02",
        "did the library renew the two loans?",
        "27T13:30:47",
        "one of them. the second is reserved by another reader and is due back on "
        "4 december.",
    ),
    (
        "27T14:15:09",
        "move my friday dentist appointment to the week after.",
        "27T14:16:20",
        "the practice books by phone only; its number is on the invoice from 12 "
        "november. "
        "friday 4 december is still in your calendar at 08:30.",
    ),
    (
        "27T15:02:33",
        "what does the boiler service report say about the pressure valve?",
        "27T15:03:10",
        "it was replaced in april. the engineer noted a steady 1.4 bar afterwards.",
    ),
    (
        "27T15:44:51",
        "add 'buy an adapter for the old projector' to my todos.",
        "27T15:45:12",
        "added, due before thursday's seminar.",
    ),
    (
        "27T16:30:07",
        "how many people came to the seminar each week?",
        "27T16:31:02",
        "between eleven and fourteen; week five had the most. the attendance sheet "
        "stops "
        "at week eight.",
    ),
    (
        "27T17:20:40",
        "what time does the office close on friday?",
        "27T17:21:05",
        "at 15:00, according to marta's note from thursday.",
    ),
    (
        "27T18:05:12",
        "draft the abstract for the talk, under 150 words.",
        "27T18:07:44",
        "here is a draft:\n\n> habit and attention are usually studied apart. this "
        "talk "
        "joins them through one question: what does a practised act ask of the "
        "eye? three "
        "small studies suggest that practice narrows attention before it frees it.\n\n"
        "say if it should lean more on the second study.",
    ),
    (
        "27T19:40:26",
        "split the hotel cost for the expense claim. is breakfast included?",
        "27T19:41:58",
        "it is: €162 a night with breakfast, €486 for three nights. the receipt is in "
        "expenses, november.",
    ),
    (
        "27T20:15:03",
        "remind me to call my sister on sunday.",
        "27T20:15:21",
        "added for sunday 29 november, 11:00.",
    ),
    (
        "27T21:02:47",
        "what's the oven time for the lentil soup?",
        "27T21:03:09",
        "none: it is stovetop only. simmer for 35 minutes after the lentils go in.",
    ),
    (
        "27T22:10:30",
        "is the backup set to run tonight?",
        "27T22:10:55",
        "yes, at 02:00 as every night.",
    ),
    (
        "28T07:05:12",
        "good morning. anything urgent?",
        "28T07:05:49",
        "nothing urgent. the referee's deadline is friday, and registration closes "
        "on tuesday.",
    ),
    (
        "28T07:40:31",
        "what's on today?",
        "28T07:41:02",
        "nothing in the calendar. the seminar handout is still to do.",
    ),
    (
        "28T08:20:16",
        "make a packing list for the conference.",
        "28T08:22:40",
        "it is in your drive as packing list, december.txt: the projector adapter, "
        "the talk "
        "on a stick, the charger, two shirts and the badge.",
    ),
    (
        "28T08:47:58",
        "what's the weather for the 9th?",
        "28T08:48:44",
        "too far out to say. the long-range outlook is cold and dry.",
    ),
    (
        "28T08:55:02",
        "add the charger for the laptop to the packing list.",
        "28T08:55:40",
        "added; the list has six things now.",
    ),
]
EARLIER = [
    r
    for n, (asked, question, answered, answer) in enumerate(EXCHANGES, 1)
    for r in (
        ask(f"earlier-{n}-ask", asked, question),
        reply(f"earlier-{n}-reply", answered, answer),
    )
]

ESSAY_REPLY = reply(
    "essay-reply",
    "27T09:43:12",
    "the essay on duration now sits in week nine; the new edition is on the shelf.",
    artifact_links=[view(SEMINAR, SEMINAR_REVS[1])],
)
PLAN_REPLY = reply(
    "plan-reply",
    "24T16:22:05",
    "the first plan for the seminar is up: ten weeks, readings to follow.",
    artifact_links=[view(SEMINAR, SEMINAR_REVS[0])],
)
OLDER = [
    ask(
        "plan-ask",
        "24T16:14:30",
        "start the seminar handout: ten weeks, the readings later.",
    ),
    PLAN_REPLY,
    ask("essay-ask", "27T09:38:12", "move the essay on duration to week nine."),
    ESSAY_REPLY,
]

FIRST_PAGE = EARLIER + DAY
CONVERSATION = OLDER + FIRST_PAGE
assert len(FIRST_PAGE) == 50 and [r["at"] for r in CONVERSATION] == sorted(
    r["at"] for r in CONVERSATION
)

OWED = [M["flight-reply"]]  # newest first, as owed_messages orders them
NEW = [M["backup-reply"], M["room-reply"]]  # chat time order


def iso(at):
    # a timestamptz's isoformat(), as conversation() and conversation_token() write it.
    return at.replace("Z", "+00:00")


# home_reads.py conversation(): a page holds the newest 50 rows and names the oldest of
# them.
NEXT_BEFORE = f"{iso(FIRST_PAGE[0]['at'])}~message~{FIRST_PAGE[0]['id']}"
OLDER_QUERY = "before=" + quote(
    NEXT_BEFORE, safe="_-!.~'()*"
)  # android Uri.encode leaves these alone


def page(items, new, owed, *, next_before=None, head=True):
    # `new` lists the page's new rows; the totals count the whole conversation.
    ids = {r["id"] for r in items}
    return {
        "items": items,
        "next_before": next_before,
        "new": [i for i in new if i in ids],
        "new_total": len(new),
        "owed": owed,
        "owed_total": len(owed),
        **({"agy_queued": False} if head else {}),
        "permission": None,
    }


def chat_token(rows):
    # conversation_token: sha256 of "{at.isoformat()}~{id}~{size}" for the newest row of
    # the membership.
    head = rows[-1]
    return hashlib.sha256(
        f"{iso(head['at'])}~{head['id']}~{len(rows)}".encode()
    ).hexdigest()


def presence(owed, chat, *, work=None):
    state = {
        "state": "working" if work else "idle",
        "until": None,
        "reason": None,
        "draining": False,
        "work": work,
        "you": None,
        "queued": {"you": 0, "other": 0},
        "workers": 0,
        "owed": [{"kind": "owner_input", "href": f"/m/{i}"} for i in owed],
        "chat": chat,
    }
    # the rig quotes the tag (Fixtures.kt), as the service does.
    tag = hashlib.sha256(
        json.dumps(
            state, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode()
    ).hexdigest()
    return {"as_of": "2026-11-28T14:30:00.402117+00:00", **state}, tag


QUIET_WORK = {
    "since": "2026-11-28T14:26:40.118200+00:00",
    "triggers": ["todo"],
    "activity": "drive",
    "mode": "write",
}

# the source behind "marta.*": one mail, its headers and its body fetched by two reads

GMAIL_ID = (
    "1a21897cbb8d2f04"  # gmail ids lead with the receipt time in ms, shifted 20 bits
)
MAIL_LINES = [
    "hi,",
    "",
    "thanks for sending the reading list.",
    "i have added the two chapters you suggested.",
    "the essay on duration moves to week nine, after the lectures on memory.",
    "photocopies for weeks one to four are in the pigeonholes.",
    "the rest will be ready by monday.",
    "",
    "two small things first:",
    "the department wants attendance sheets back each week.",
    "the office closes at three on friday.",
    "",
    "thursday afternoon works for everyone i asked. room 204 is free from two "
    "until five, "
    "and i can hold it until friday if you confirm by then.",
    "",
    "the projector in 204 is the old one; bring the adapter.",
    "",
    "best,",
    "marta",
    "--",
    "seminar office · hall c",
]
MAIL_TEXT = "".join(
    line + "\r\n" for line in MAIL_LINES
)  # a text/plain part keeps the wire's crlf
PASSAGE = "room 204 is free from two until five"
MAIL_PART = "mime1.0." + hex64(
    "mime-part:" + GMAIL_ID
)  # workspace_mime.py: a lone text/plain is path 0
MAIL_DIGEST = hex64("mail-body:" + GMAIL_ID)
HEADERS_READ = "2026-11-28T14:04:10.553012Z"  # gmail.get_message, section message
BODY_READ = "2026-11-28T14:04:12.218774Z"  # gmail.get_message, section body_part
_start = MAIL_TEXT.encode().index(PASSAGE.encode())
SOURCE = {
    "state": "available",
    "kind": "mail",
    "observed_at": max(HEADERS_READ, BODY_READ),
    "coverage": {
        "kind": "excerpt",
        "omissions": [f"observations at {HEADERS_READ}, {BODY_READ}"],
        "passage": "matched",
    },
    "fields": [
        {"label": "from", "value": "Marta Ruiz <marta.ruiz@example.org>"},
        {"label": "to", "value": "me@example.org"},
        {"label": "date", "value": "Thu, 26 Nov 2026 16:02:11 +0000"},
        {"label": "subject", "value": "re: seminar room"},
    ],
    "segments": [
        {
            "part": MAIL_PART,
            "digest": MAIL_DIGEST,
            "observed_at": BODY_READ,
            "start": 0,
            "end": len(MAIL_TEXT.encode()),
            "text": MAIL_TEXT,
        }
    ],
    "focus": {
        "part": MAIL_PART,
        "digest": MAIL_DIGEST,
        "start": _start,
        "end": _start + len(PASSAGE.encode()),
    },
    "original_url": gmail_link(GMAIL_ID),
}

# the catalog


def edition(revision, title, description, change, published_at):
    return {
        "rev": revision,
        "title": title,
        "description": description,
        "change": change,
        "published_at": published_at,
    }


def work(slug, editions, current=None):
    """editions oldest first, as the catalog file appends them."""
    return {
        "slug": slug,
        "current": current or editions[-1]["rev"],
        "editions": editions,
    }


def listing_item(w):
    current = next(e for e in w["editions"] if e["rev"] == w["current"])
    dated = [e["published_at"] for e in w["editions"] if e["published_at"]]
    return {
        "slug": w["slug"],
        "current": w["current"],
        "title": current["title"],
        "description": current["description"],
        "edition_count": len(w["editions"]),
        "last_published_at": max(dated) if dated else None,
    }


def catalog(works, timezone):
    rows = sorted(
        (listing_item(w) for w in sorted(works, key=lambda w: w["slug"])),
        key=lambda r: r["last_published_at"] or "",
        reverse=True,
    )
    return {"items": rows, "timezone": timezone}


def work_body(w, timezone):
    return {
        "slug": w["slug"],
        "current": w["current"],
        "editions": list(reversed(w["editions"])),
        "timezone": timezone,
    }


SEMINAR_WORK = work(
    SEMINAR,
    [
        edition(
            SEMINAR_REVS[0],
            "the seminar, autumn term",
            "the plan for ten weeks, readings to follow",
            None,
            "2026-11-24T16:20:44.118302Z",
        ),
        edition(
            SEMINAR_REVS[1],
            "the seminar, autumn term",
            "the plan for ten weeks, readings to follow",
            "moves the essay on duration to week nine",
            "2026-11-27T09:41:03.552190Z",
        ),
        edition(
            SEMINAR_REVS[2],
            "the seminar, autumn term",
            "the plan for ten weeks, with the three readings and their pages",
            "adds the three readings and the week-by-week plan",
            "2026-11-28T11:48:09.312455Z",
        ),
    ],
)
REFEREE_WORK = work(
    "referee-notes",
    [
        edition(
            rev("referee:1", "0c2e77"),
            "notes for the referee",
            "what to say about the second revision",
            None,
            "2026-11-26T15:12:40.004417Z",
        ),
    ],
)
READING_EDITIONS = [
    edition(
        rev("reading:1", "64ab2d"),
        "reading list, december",
        "five books and three essays for the break",
        None,
        "2026-11-02T20:14:09.881002Z",
    ),
    edition(
        rev("reading:2", "b80f1c"),
        "reading list, december",
        "five books and three essays for the break",
        "drops the second volume; too long for december",
        "2026-11-09T07:55:31.204417Z",
    ),
    # two same-day editions whose revisions share their first 12 hex: each shows 13
    # (copy.md, `{hash}`).
    edition(
        rev("reading:3", "3e7c55a1d04b2"),
        "reading list, december",
        "five books and three essays for the break",
        "adds the essays on attention",
        "2026-11-18T08:12:30.118930Z",
    ),
    edition(
        rev("reading:4", "3e7c55a1d04b8"),
        "reading list, december",
        "five books and three essays for the break",
        "corrects the publisher of the third essay",
        "2026-11-18T16:40:02.661215Z",
    ),
    edition(
        rev("reading:5", "91bd3a"),
        "reading list, december",
        "five books and three essays for the break",
        "orders the books by length, shortest first",
        "2026-11-21T19:03:55.770081Z",
    ),
]
READING_WORK = work("reading-list-december", READING_EDITIONS)
READING_NEWER = work(
    "reading-list-december",
    [
        *READING_EDITIONS,
        edition(
            rev("reading:6", "e2d417"),
            "reading list, december",
            "five books and three essays for the break",
            "adds the short novel the referee mentioned",
            "2026-11-28T14:30:04.551203Z",
        ),
    ],
)
SHELF_WORKS = [SEMINAR_WORK, REFEREE_WORK, READING_WORK]

# the longest a title and a description can be: the service cuts them to 160 and 240
# with "…".
LONG_TITLE = display(
    "a comparison of the three proposals for the department's shared reading room: "
    "costs over five "
    "years, opening hours, staffing, shelving, and what each would mean for the "
    "archive's loan agreement",
    160,
)
LONG_DESCRIPTION = display(
    "each proposal priced over five years, with the opening hours it allows, the "
    "staff it needs, the "
    "shelving it keeps, and the risk to the archive's loan agreement; the second "
    "proposal is cheapest but "
    "closes on weekends and moves the rare books to the basement store, which the "
    "archive has not agreed to",
    240,
)
assert len(LONG_TITLE) == 160 and len(LONG_DESCRIPTION) == 240

FULL_WORKS = [
    *SHELF_WORKS,
    work(
        "travel-conference-december",
        [
            edition(
                rev("travel:1", "7a90c3"),
                "travel for the conference, 9\u201311 december",
                "flights, hotel and the programme, on one page",
                None,
                "2026-11-27T18:20:10.004451Z",
            ),
            edition(
                rev("travel:2", "f15b62"),
                "travel for the conference, 9\u201311 december",
                "flights, hotel and the programme, on one page",
                "adds the hotel near the venue",
                "2026-11-28T13:02:41.551203Z",
            ),
        ],
    ),
    work(
        "backup-stopped-28-november",
        [
            edition(
                rev("backup:1", "2c4d8e"),
                "why the nightly backup stopped, 28 november",
                "the failed chunk, the bucket's limit and the fix",
                None,
                "2026-11-28T12:40:55.300112Z",
            ),
        ],
    ),
    work(
        "reading-room-proposals",
        [
            edition(
                rev("room:1", "5f6a70"),
                LONG_TITLE,
                LONG_DESCRIPTION,
                None,
                "2026-11-10T11:03:27.640019Z",
            ),
            edition(
                rev("room:2", "d93e18"),
                LONG_TITLE,
                LONG_DESCRIPTION,
                "adds staffing for the third proposal and corrects its five-year cost",
                "2026-11-12T15:47:51.091337Z",
            ),
        ],
    ),
    work(
        "household-budget-2026",
        [
            edition(
                rev("budget:1", "40c1aa"),
                "household budget, 2026",
                "the year by month, against last year",
                None,
                "2026-01-04T10:00:12.000315Z",
            ),
            edition(
                rev("budget:2", "8b2f07"),
                "household budget, 2026",
                "the year by month, against last year",
                "adds the boiler repair",
                "2026-04-19T09:31:44.502211Z",
            ),
            edition(
                rev("budget:3", "c03d9e"),
                "household budget, 2026",
                "the year by month, against last year",
                "moves insurance to annual",
                "2026-08-30T17:12:05.990184Z",
            ),
            edition(
                rev("budget:4", "16e5b4"),
                "household budget, 2026",
                "the year by month, against last year",
                "adds october and the lease renewal",
                "2026-11-02T08:44:19.237760Z",
            ),
        ],
    ),
    work(
        "conference-talk-outline",
        [
            edition(
                rev("talk:1", "9d7713"),
                "outline for the conference talk",
                "twenty minutes on habit and attention",
                None,
                "2025-10-21T13:30:00.118402Z",
            ),
            edition(
                rev("talk:2", "a0b6e4"),
                "outline for the conference talk",
                "twenty minutes on habit and attention",
                "cuts the second example",
                "2025-10-30T16:05:49.773005Z",
            ),
        ],
    ),
    work(
        "notes-on-habit",
        [
            edition(
                rev("habit:1", "e8f201"),
                "notes on habit, from the old seminar",
                None,
                None,
                None,
            ),
        ],
    ),
    # 03:10 utc is 22:10 on friday in new york: this row reads `27 nov`, never `03:10`.
    work(
        "department-dinner-notes",
        [
            edition(
                rev("dinner:1", "6b31d0"),
                "notes after the department dinner",
                "who offered to read the second chapter, and when",
                None,
                "2026-11-28T03:10:22.418806Z",
            ),
        ],
    ),
]

# drive: one root, three worlds of items. "base" is the seminar's drive; "full" adds the
# long
# listings of shelf-full and drive-fails-then-answers; "trouble" is plates-in-trouble's
# own drive.

F = {}
FOLDER = "application/vnd.google-apps.folder"
DOC = "application/vnd.google-apps.document"
SHEET = "application/vnd.google-apps.spreadsheet"
DECK = "application/vnd.google-apps.presentation"
PDF = "application/pdf"
WORD = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
EXCEL = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
PREVIEWS = (
    PDF,
    "image/png",
    "image/jpeg",
    "image/gif",
    "image/webp",
)  # home_drive.py _PREVIEWS


def item(key, name, mime, parent, modified, *, world, version="1", downloadable=True):
    ident = ROOT if key == "root" else drive_id("drive:" + key)
    if mime == FOLDER:
        url = f"https://drive.google.com/drive/folders/{ident}"
    elif mime == DOC:
        url = f"https://docs.google.com/document/d/{ident}/edit?usp=drivesdk"
    elif mime == SHEET:
        url = f"https://docs.google.com/spreadsheets/d/{ident}/edit?usp=drivesdk"
    elif (
        mime == EXCEL
    ):  # an uploaded office file opens in sheets' office mode (afaict, not observed)
        url = f"https://docs.google.com/spreadsheets/d/{ident}/edit?usp=drivesdk&ouid={SUBJECT}&rtpof=true&sd=true"
    elif mime == DECK:
        url = f"https://docs.google.com/presentation/d/{ident}/edit?usp=drivesdk"
    else:
        url = f"https://drive.google.com/file/d/{ident}/view?usp=drivesdk"
    F[key] = {
        "public": {
            "id": ident,
            "name": name,
            "mime": mime,
            "parent": F[parent]["public"]["id"] if parent else None,
            "modified": modified,
            "url": url,
        },
        # home_drive.py get(): preview is a previewable mime that drive lets jarvis
        # download.
        "version": version,
        "preview": mime in PREVIEWS and downloadable,
        "parent_key": parent,
        "world": world,
    }


item(
    "root",
    "My Drive",
    FOLDER,
    None,
    "2021-03-02T08:00:00Z",
    world="all",
    version="5821",
)
for key, name, mime, parent, modified, version in [
    ("teaching", "teaching", FOLDER, "root", "2026-11-20T10:11:02.418000Z", "1"),
    ("referee", "referee reports", FOLDER, "root", "2026-11-25T21:44:20.902000Z", "1"),
    (
        "seminar",
        "seminar, autumn term",
        FOLDER,
        "teaching",
        "2026-11-28T11:47:55.204000Z",
        "1",
    ),
    (
        "photocopies",
        "photocopies",
        FOLDER,
        "seminar",
        "2026-11-23T16:10:38.511000Z",
        "1",
    ),
    (
        "syllabus",
        "syllabus, autumn term.pdf",
        PDF,
        "seminar",
        "2026-11-27T09:40:12.871000Z",
        "37",
    ),
    (
        "plan",
        "seminar room plan.png",
        "image/png",
        "seminar",
        "2026-11-28T10:02:44.090000Z",
        "4",
    ),
    (
        "reading",
        "reading list, december",
        DOC,
        "seminar",
        "2026-11-21T19:01:30.512000Z",
        "112",
    ),
    (
        "notes",
        "notes from the 26th.txt",
        "text/plain",
        "seminar",
        "2026-11-26T17:20:05.330000Z",
        "6",
    ),
    (
        "attendance",
        "attendance, weeks 1\u20138",
        SHEET,
        "seminar",
        "2026-11-25T08:15:40.217000Z",
        "58",
    ),
    (
        "passport",
        "passport form, filled.pdf",
        PDF,
        "root",
        "2026-11-26T12:31:09.448000Z",
        "9",
    ),
    (
        "report",
        "referee report, draft",
        DOC,
        "referee",
        "2026-11-25T21:44:18.106000Z",
        "230",
    ),
    (
        "scan-0398",
        "scan-0398.pdf",
        PDF,
        "photocopies",
        "2026-11-23T16:08:02.144000Z",
        "2",
    ),
    (
        "scan-0399",
        "scan-0399.pdf",
        PDF,
        "photocopies",
        "2026-11-23T16:08:40.733000Z",
        "2",
    ),
    (
        "scan-0405",
        "scan-0405.pdf",
        PDF,
        "photocopies",
        "2026-11-23T16:10:31.090000Z",
        "2",
    ),
]:
    item(key, name, mime, parent, modified, world="base", version=version)
for key, name, mime, parent, modified in [
    ("staff", "staff meetings", FOLDER, "root", "2026-11-26T09:02:13.660000Z"),
    ("expenses", "expenses, november", FOLDER, "root", "2026-11-27T19:30:51.075000Z"),
    ("old", "old lecture notes, 2019", FOLDER, "root", "2024-06-11T14:20:00Z"),
]:
    item(key, name, mime, parent, modified, world="full")

# the full recent listing: fifty on the first page, ten on the second. None marks an
# item
# already defined above.
FULL_RECENT_1 = [
    "seminar",
    "plan",
    "syllabus",
    "passport",
    "notes",
    "reading",
    "report",
]
for key, name, mime, parent, modified in [
    ("minutes-staff", "minutes.pdf", PDF, "staff", "2026-11-26T09:01:55.012000Z"),
    ("minutes-seminar", "minutes.pdf", PDF, "seminar", "2026-11-19T15:40:27.300000Z"),
    ("receipt-1", "receipt.pdf", PDF, "expenses", "2026-11-27T19:28:03.551000Z"),
    ("receipt-2", "receipt.pdf", PDF, "expenses", "2026-11-27T19:30:44.908000Z"),
    ("attendance", None, None, None, None),
    ("budget", "household budget, 2026", SHEET, "root", "2026-11-02T08:40:11.218000Z"),
    (
        "flight",
        "flight confirmation, 9 december.pdf",
        PDF,
        "root",
        "2026-11-28T09:31:02.004000Z",
    ),
    (
        "hotel",
        "hotel booking, 9\u201311 december.pdf",
        PDF,
        "root",
        "2026-11-27T18:11:47.600000Z",
    ),
    (
        "programme",
        "conference programme.pdf",
        PDF,
        "root",
        "2026-11-20T12:00:31.442000Z",
    ),
    ("outline", "talk outline", DOC, "root", "2025-10-30T15:58:12.031000Z"),
    (
        "slides",
        "slides for the conference talk",
        DECK,
        "root",
        "2026-11-25T22:10:05.886000Z",
    ),
    (
        "whiteboard",
        "photo of the whiteboard after the department meeting, 27 november.jpg",
        "image/jpeg",
        "staff",
        "2026-11-27T16:42:19Z",
    ),
    (
        "letters",
        "notes towards a reading of the letters, with marginalia, transcribed from the "
        "photocopies, part two.pdf",
        PDF,
        "seminar",
        "2026-11-22T21:05:36.730000Z",
    ),
    ("expenses", None, None, None, None),
    ("staff", None, None, None, None),
    (
        "tax",
        "tax return 2025, working copy",
        SHEET,
        "root",
        "2026-10-14T19:22:08.118000Z",
    ),
    ("lease", "lease renewal, signed.pdf", PDF, "root", "2026-10-31T11:15:00.600000Z"),
    ("boiler", "boiler service report.pdf", PDF, "root", "2026-04-18T10:47:33.250000Z"),
    (
        "insurance",
        "insurance schedule, contents.pdf",
        PDF,
        "root",
        "2026-08-30T17:01:12.991000Z",
    ),
    (
        "dentist",
        "dentist, invoice 1142.pdf",
        PDF,
        "expenses",
        "2026-11-12T08:30:19.009000Z",
    ),
    (
        "car",
        "car inspection certificate.pdf",
        PDF,
        "root",
        "2025-12-03T09:12:44.381000Z",
    ),
    (
        "soup",
        "recipe, lentil soup.txt",
        "text/plain",
        "root",
        "2026-11-15T18:31:02.770000Z",
    ),
    (
        "packing",
        "packing list, december.txt",
        "text/plain",
        "root",
        "2026-11-28T08:55:41.120000Z",
    ),
    (
        "backup-log",
        "backup log, 28 november.txt",
        "text/plain",
        "root",
        "2026-11-28T12:33:10.660000Z",
    ),
    (
        "chunks",
        "backup chunk sizes.txt",
        "text/plain",
        "root",
        "2026-11-28T12:41:27.004000Z",
    ),
    ("proposals", "reading room proposals", DOC, "root", "2026-11-12T15:40:02.338000Z"),
    ("costs", "reading room costs", SHEET, "root", "2026-11-12T15:44:58.512000Z"),
    (
        "letter",
        "letter to the department, room 204.pdf",
        PDF,
        "teaching",
        "2026-11-28T14:07:30.001000Z",
    ),
    ("chapter-3", "chapter three, revised", DOC, "root", "2026-11-24T23:12:09.090000Z"),
    (
        "chapter-3-comments",
        "chapter three, comments",
        DOC,
        "root",
        "2026-11-25T10:02:56.410000Z",
    ),
    ("cards", "index cards, chapter four.pdf", PDF, "root", "2026-11-17T20:48:30Z"),
    ("bibliography", "bibliography", DOC, "root", "2026-11-24T23:15:40.774000Z"),
    (
        "grant-report",
        "grant report, final.pdf",
        PDF,
        "root",
        "2026-09-29T16:00:00.003000Z",
    ),
    (
        "grant-budget",
        "grant budget, year two",
        SHEET,
        "root",
        "2026-09-28T13:27:41.659000Z",
    ),
    ("photocopies", None, None, None, None),
    ("scan-0398", None, None, None, None),
    ("scan-0399", None, None, None, None),
    ("scan-0405", None, None, None, None),
    ("garden", "garden plan.png", "image/png", "root", "2026-05-03T17:20:12.300000Z"),
    (
        "shelves",
        "shelf measurements.txt",
        "text/plain",
        "root",
        "2026-11-08T11:05:51.204000Z",
    ),
    (
        "cards-list",
        "christmas cards, list",
        SHEET,
        "root",
        "2026-11-27T20:40:33.883000Z",
    ),
    # a long name with no space to break at, as a phone camera writes one
    (
        "portrait",
        "00100sPORTRAIT_00100_BURST20261123094512837_COVER.jpg",
        "image/jpeg",
        "root",
        "2026-11-23T09:46:02Z",
    ),
    ("old", None, None, None, None),
]:
    if name is not None:
        item(key, name, mime, parent, modified, world="full", version="3")
    FULL_RECENT_1.append(key)
assert len(FULL_RECENT_1) == 50, len(FULL_RECENT_1)
FULL_RECENT_2 = []
for key, name, mime, parent, modified in [
    (
        "exam-minutes",
        "exam board minutes, 2025.pdf",
        PDF,
        "staff",
        "2025-06-30T14:02:10.551000Z",
    ),
    ("handout-7", "lecture 7 handout.pdf", PDF, "old", "2019-11-12T09:00:00Z"),
    ("handout-8", "lecture 8 handout.pdf", PDF, "old", "2019-11-19T09:00:00Z"),
    (
        "timetable",
        "timetable, spring term",
        SHEET,
        "teaching",
        "2026-11-03T12:31:19.700000Z",
    ),
    (
        "offprint",
        "offprint, habit and attention.pdf",
        PDF,
        "root",
        "2025-02-14T10:10:10.010000Z",
    ),
    ("visa", "visa letter template", DOC, "root", "2026-07-07T07:07:07.700000Z"),
    ("plates", "number plates photo.jpg", "image/jpeg", "root", "2026-03-21T15:40:00Z"),
    (
        "lectures",
        "lecture recordings, links",
        DOC,
        "teaching",
        "2026-10-01T08:00:01.100000Z",
    ),
    ("keys", "who has which key", SHEET, "staff", "2026-09-12T13:13:13.130000Z"),
    ("readme", "read me first.txt", "text/plain", "root", "2023-01-09T10:00:00Z"),
]:
    item(key, name, mime, parent, modified, world="full", version="2")
    FULL_RECENT_2.append(key)

# the trouble world: each file meets one way a preview cannot be shown.
for key, name, mime, parent, modified, downloadable in [
    ("to-sort", "scans to sort", FOLDER, "root", "2026-11-27T08:02:10.300000Z", True),
    (
        "poster",
        "conference poster, a0.pdf",
        PDF,
        "root",
        "2026-11-26T18:40:02.551000Z",
        True,
    ),
    (
        "staff-photo",
        "staff room whiteboard.png",
        "image/png",
        "root",
        "2026-11-27T16:50:31.118000Z",
        True,
    ),
    (
        "minutes-draft",
        "minutes, draft.pdf",
        PDF,
        "root",
        "2026-11-28T09:58:44.001000Z",
        True,
    ),
    (
        "lecture",
        "lecture notes, week nine.pdf",
        PDF,
        "root",
        "2026-11-28T10:12:09.774000Z",
        True,
    ),
    (
        "statement",
        "bank statement, november.pdf",
        PDF,
        "root",
        "2026-11-27T07:15:02.118000Z",
        True,
    ),
    # shared by its owner with downloading turned off, and in no folder of the owner's:
    # no parent.
    (
        "tenancy",
        "tenancy agreement, from the agent.pdf",
        PDF,
        None,
        "2026-11-20T15:31:44.660000Z",
        False,
    ),
    (
        "ledger",
        "household ledger, 2026.xlsx",
        EXCEL,
        "root",
        "2026-11-28T10:05:17.330000Z",
        True,
    ),
    ("heic", "IMG_0412.HEIC", "image/heic", "root", "2026-11-28T09:41:55Z", True),
]:
    item(
        key,
        name,
        mime,
        parent,
        modified,
        world="trouble",
        version="5",
        downloadable=downloadable,
    )


def in_world(key, worlds):
    return F[key]["world"] == "all" or F[key]["world"] in worlds


def cursor(selector, token):
    # home_drive.py _cursor: base64url of the compact _Cursor json and a 32-byte tag,
    # unpadded.
    raw = json.dumps(
        {
            "subject": SUBJECT,
            "generation": "7f3e0c51-9a2b-4d6e-8c1f-2b3a4d5e6f70",
            "selector": selector,
            "token": token,
        },
        separators=(",", ":"),
    ).encode()
    tag = hashlib.sha256(b"fixture-cursor-key" + raw).digest()
    return base64.urlsafe_b64encode(raw + tag).decode().rstrip("=")


RECENT_NEXT = cursor(["recent", "true"], "~!!~AI9FV7Tq3mZ1kXw0bYcR8sLp2vNd")
ROOT_NEXT = cursor(["folder", "root"], "~!!~BQ2xHf8Kd0LmZ4nWv7cYp1RtE6sA")
ROOT_RESTARTED = cursor(["folder", "root"], "~!!~Cm7pW2sKq9DfZ1xLb4nYt8RvE3hJ")


def listing(
    keys, *, next_page=None, coverage="complete", observed="2026-11-28T14:30:01.118042Z"
):
    return {
        "subject": SUBJECT,
        "items": [F[k]["public"] for k in keys],
        "next": next_page,
        "coverage": coverage,
        "observed_at": observed,
    }


def natural(key):
    # home_drive.py orders folder listings "folder,name_natural": folders first, then by
    # case-folded name with digit runs compared as numbers.
    name = F[key]["public"]["name"].casefold()
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", name)]


def children(parent, worlds):
    keys = [
        k for k, v in F.items() if v["parent_key"] == parent and in_world(k, worlds)
    ]
    return sorted(
        (k for k in keys if F[k]["public"]["mime"] == FOLDER), key=natural
    ) + sorted((k for k in keys if F[k]["public"]["mime"] != FOLDER), key=natural)


def trail(key):
    path = []
    parent = F[key]["parent_key"]
    while parent not in (None, "root"):
        path.insert(
            0, {"id": F[parent]["public"]["id"], "name": F[parent]["public"]["name"]}
        )
        parent = F[parent]["parent_key"]
    return path


def metadata(key):
    # home_drive.py get(): a folder always carries its trail, my drive excluded; a file
    # only on ?trail=true.
    v = F[key]
    folder = v["public"]["mime"] == FOLDER
    return {
        **v["public"],
        "version": v["version"],
        "preview": v["preview"],
        "trail": trail(key) if folder else [],
        "trail_partial": False,
    }


def origin(
    ident, name, mime, size, received_at, state, *, file_id=None, disposition=None
):
    return {
        "id": ident,
        "name": name,
        "mime": mime,
        "size": size,
        "received_at": received_at,
        "state": state,
        "subject": SUBJECT if file_id else None,
        "file_id": file_id,
        "disposition": disposition,
    }


MINUTES_UPLOAD = origin(
    uid("upload:minutes"),
    "minutes, staff meeting, 26 november.docx",
    WORD,
    48211,
    "2026-11-26T09:20:13.004112Z",
    "uncertain",
)
WHITEBOARD_UPLOAD = origin(
    uid("upload:whiteboard"),
    "photo of the whiteboard after the department meeting, 27 november.jpg",
    "image/jpeg",
    3481220,
    "2026-11-27T16:44:02.551873Z",
    "created",
    file_id=drive_id("drive:whiteboard-upload"),
)
UNNAMED_UPLOAD = origin(
    uid("upload:unnamed"),
    None,
    "image/jpeg",
    2210318,
    "2026-11-28T08:12:40.118733Z",
    "filing",
)

# binary bodies

PAD = bytes.fromhex(
    "28bf4e5e4e758a4164004e56fffa01082e2e00b6d0683e802f0ca9fe6453697a"
)  # pdf 1.7 §7.6.3.3


def rc4(key, data):
    s, j = list(range(256)), 0
    for i in range(256):
        j = (j + s[i] + key[i % len(key)]) % 256
        s[i], s[j] = s[j], s[i]
    out, i, j = bytearray(), 0, 0
    for byte in data:
        i = (i + 1) % 256
        j = (j + s[i]) % 256
        s[i], s[j] = s[j], s[i]
        out.append(byte ^ s[(s[i] + s[j]) % 256])
    return bytes(out)


def pdf(pages, password=None):
    """a plain pdf: one times-roman text page per list of lines. a password locks it
    with the
    standard security handler, revision 2 (40-bit rc4), one password for owner and user;
    only
    the content streams hold strings, so only they are encrypted."""
    if password is not None:
        padded = (password.encode() + PAD)[:32]
        owner = rc4(hashlib.md5(padded).digest()[:5], padded)
        file_id = hashlib.md5(repr(pages).encode()).digest()
        key = hashlib.md5(padded + owner + struct.pack("<i", -4) + file_id).digest()[:5]
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        None,
        "<< /Type /Font /Subtype /Type1 /BaseFont /Times-Roman >>",
    ]
    kids = []
    for lines in pages:
        text = ["BT", "/F1 22 Tf", "72 760 Td"]
        for index, line in enumerate(lines):
            escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            if index == 1:
                text.append("/F1 13 Tf 0 -40 Td")
            elif index > 1:
                text.append("0 -22 Td")
            text.append(f"({escaped}) Tj")
        text.append("ET")
        stream = "\n".join(text).encode("latin-1")
        if (
            password is not None
        ):  # the object's key: the file key, its number and generation 0
            stream = rc4(
                hashlib.md5(
                    key + (len(objects) + 1).to_bytes(3, "little") + b"\0\0"
                ).digest()[:10],
                stream,
            )
        objects.append(
            f"<< /Length {len(stream)} >>\nstream\n".encode("latin-1")
            + stream
            + b"\nendstream"
        )
        kids.append(len(objects) + 1)
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {len(objects)} 0 R >>"
        )
    objects[1] = (
        f"<< /Type /Pages /Kids [{' '.join(f'{k} 0 R' for k in kids)}] /Count "
        f"{len(kids)} >>"
    )
    trailer = ""
    if password is not None:
        objects.append(
            f"<< /Filter /Standard /V 1 /R 2 /O <{owner.hex()}> /U "
            f"<{rc4(key, PAD).hex()}> /P -4 >>"
        )
        trailer = (
            f" /Encrypt {len(objects)} 0 R /ID [<{file_id.hex()}> <{file_id.hex()}>]"
        )
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += (
            f"{number} 0 obj\n".encode()
            + (body if isinstance(body, bytes) else body.encode("latin-1"))
            + b"\nendobj\n"
        )
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets)
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R{trailer} >>\nstartxref\n"
        f"{xref}\n%%EOF\n"
    ).encode()
    return bytes(out)


def png(width, height, shapes):
    """an rgb png on paper, with filled rectangles (x0, y0, x1, y1, rgb)."""
    paper = (246, 243, 234)
    rows = []
    for y in range(height):
        line = bytearray([0])
        for x in range(width):
            color = paper
            for x0, y0, x1, y1, rgb in shapes:
                if x0 <= x < x1 and y0 <= y < y1:
                    color = rgb
            line += bytes(color)
        rows.append(bytes(line))

    def chunk(kind, data):
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data))
        )

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(b"".join(rows), 9))
        + chunk(b"IEND", b"")
    )


SYLLABUS = pdf(
    [
        [
            "seminar, autumn term",
            "thursdays 14:30-16:00, room 204",
            "ten weeks on memory, attention and duration.",
            "each week: one reading, one short response, one question for the group.",
        ],
        [
            "weeks one to four: memory and habit",
            "1. habit as the flywheel of conduct, pages 1-18",
            "2. the persistence of the past, pages 19-44",
            "3. recollection and recognition, pages 45-71",
            "4. open session: bring a habit you have broken",
        ],
        [
            "weeks five to eight: attention",
            "5. attention and effort, pages 72-90",
            "6. the narrow window, pages 91-117",
            "7. distraction, then and now, pages 118-140",
            "8. open session: a day of noticing",
        ],
        [
            "weeks nine and ten: duration",
            "9. the essay on duration, pages 141-176 (moved from week six)",
            "10. what lasts: a closing discussion",
        ],
        [
            "readings and copies",
            "photocopies for weeks one to four are in the pigeonholes.",
            "the rest will be ready by monday.",
            "attendance sheets go back to the office each week.",
        ],
    ]
)
SCAN_PDF = pdf(
    [
        [
            "room booking form",
            "seminar office, hall c",
            "room: 204",
            "day: thursday",
            "from 14:30 to 16:00, weekly until 10 december",
            "requested by: seminar convenor",
            "signature: (signed)",
        ]
    ]
)
# size_bytes is the spool's length: the origin content route verifies it (attachments.py
# open_pending).
SCAN = origin(
    UPLOAD, "scan-0412.pdf", PDF, len(SCAN_PDF), "2026-11-28T13:58:21.398204Z", "staged"
)
PASSPORT_PDF = pdf(
    [
        [
            "application for a passport: adult renewal",
            "section 1: the applicant",
            "surname, given names: as on the current passport",
            "date of birth: (filled)",
        ],
        [
            "section 2: the photo",
            "50 by 70 mm, taken within six months, plain white ground",
            "photo enclosed: no",
        ],
    ]
)
PHOTOCOPY_PDFS = {
    key: pdf(
        [
            [
                f"{F[key]['public']['name'].removesuffix('.pdf')}",
                "photocopy for the seminar",
                "pages as listed on the syllabus",
            ]
        ]
    )
    for key in ("scan-0398", "scan-0399", "scan-0405")
}
MINUTES_DRAFT_PDF = pdf(
    [
        [
            "minutes, draft",
            "present: eleven of fourteen",
            "1. the room for the spring term",
            "2. attendance sheets",
            "3. any other business",
        ]
    ]
)
STATEMENT_PASSWORD = "lantern-0412"  # invented; a bank's statement opens only with it
STATEMENT_PDF = pdf(
    [
        [
            "bank statement, november",
            "account ending 0412",
            "1 to 30 november 2026",
            "opening balance: 1,204.18",
            "closing balance: 986.40",
        ]
    ],
    password=STATEMENT_PASSWORD,
)
INK = (27, 28, 25)
RULE = (99, 101, 92)
ROOM_PNG = png(
    600,
    400,
    [
        (20, 20, 580, 26, INK),
        (20, 374, 580, 380, INK),
        (20, 20, 26, 380, INK),
        (574, 20, 580, 380, INK),
        (260, 374, 340, 380, (246, 243, 234)),
        (120, 120, 480, 280, RULE),
        (126, 126, 474, 274, (236, 230, 210)),
        (40, 40, 140, 70, RULE),
        (460, 40, 560, 70, RULE),
    ],
)

# scenarios


# an answer carries only status, etag, body and holdMillis (Fixtures.kt). the rig types
# a
# body by its extension, so a preview's file name must end in its mime's extension.


def ok(body):
    return {"status": 200, "body": body, "holdMillis": 0}


def fail(status, body):
    return {"status": status, "body": body, "holdMillis": 0}


class Scenario:
    def __init__(self, name):
        self.dir = OUT / name
        shutil.rmtree(self.dir, ignore_errors=True)
        self.dir.mkdir(parents=True)
        self.routes = []
        self.values = {}  # json bodies by file name, for `check`

    def body(self, filename, value):
        path = self.dir / filename
        assert not path.exists(), filename
        if isinstance(value, bytes):
            path.write_bytes(value)
        else:
            self.values[filename] = value
            path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
        return filename

    def route(self, on, *then):
        assert not any(r["on"] == on for r in self.routes), on
        self.routes.append({"on": on, "then": list(then)})

    def json(self, on, filename, value):
        self.route(on, ok(self.body(filename, value)))

    def write(self):
        check(self)
        (self.dir / "scenario.json").write_text(
            json.dumps(
                {"now": NOW, "routes": self.routes}, ensure_ascii=False, indent=2
            )
            + "\n"
        )


# how each route writes an instant (shapes.md, serialization).
PYDANTIC_TIME = re.compile(
    r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.(?!000000)\d{6})?Z"
)  # an annotated handler's datetime
DRIVE_TIME = re.compile(
    r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.(?!000)\d{3}000)?Z"
)  # drive's millisecond modifiedTime, so
ISO_TIME = re.compile(
    r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.(?!000000)\d{6})?\+00:00"
)  # isoformat() of a utc datetime
CITATION_TIME = re.compile(
    r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{6}Z"
)  # citation_sources.py:40-46, microseconds always
INSTANT = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d")
PENDING = ("staged", "filing", "uncertain", "created")  # attachments.py:47


def check(s):
    """refuse what the service could not send. each rule is one a review once "
    "caught by hand."""
    answers = {
        r["on"]: [s.values.get(a.get("body")) for a in r["then"]] for r in s.routes
    }

    # an owner_input wait needs a needs_input or partial question (terminal.py:204-207),
    # so an owed
    # final opens its question as render_terminal writes it (:263-279).
    for on, bodies in answers.items():
        for body in bodies if on.startswith("GET /api/messages") else ():
            for item in body.get("items", ()):
                if item["id"] in body["owed"]:
                    needs = re.fullmatch(
                        r"(?:.+\n\n)?i need one detail: [^\n]+", item["text"], re.S
                    )
                    partial = (
                        item["text"].startswith("partial result — ")
                        and item["text"].count("\n\n") >= 2
                    )
                    assert item["source"] == "native_final" and (needs or partial), (
                        s.dir.name,
                        item["id"],
                    )

    # a plate has no history (spec §7 PlateFor): a delivering message is read by id.
    for on, bodies in answers.items():
        for body in bodies if on.endswith("/discussion") else ():
            message = body["message_id"]
            assert message is None or f"GET /api/messages/{message}" in answers, (
                s.dir.name,
                on,
                message,
            )

    # an upload's state is joined live wherever it is shown (home_reads.py:112-122,
    # attachments.py:252-259), and a route's last answer repeats: every route that
    # answers once
    # names one state for an upload, and pending lists only pending states.
    states = {}

    def uploads(value, on, once):
        if isinstance(value, dict):
            if "disposition" in value:
                assert on != "GET /api/drive/pending" or value["state"] in PENDING, (
                    s.dir.name,
                    value["id"],
                )
                assert value.get("unavailable", value["state"] == "unavailable") == (
                    value["state"] == "unavailable"
                )
                if once:
                    states.setdefault(value["id"], set()).add(value["state"])
            for inner in value.values():
                uploads(inner, on, once)
        elif isinstance(value, list):
            for inner in value:
                uploads(inner, on, once)

    for on, bodies in answers.items():
        for body in bodies:
            uploads(body, on, len(bodies) == 1)
    assert all(len(seen) == 1 for seen in states.values()), (s.dir.name, states)

    # every instant in the form its route writes.
    def times(value, key, on):
        if isinstance(value, dict):
            for inner_key, inner in value.items():
                times(inner, inner_key, on)
        elif isinstance(value, list):
            for inner in value:
                times(inner, key, on)
        elif isinstance(value, str) and INSTANT.match(value):
            if on == "GET /api/presence":
                form = ISO_TIME
            elif "/sources/" in on:
                form = (
                    None if key == "value" else CITATION_TIME
                )  # a field's value is google's, verbatim
            elif key == "modified":
                form = DRIVE_TIME
            elif key == "next_before":
                form, value = ISO_TIME, value.split("~")[0]
            else:
                form = PYDANTIC_TIME
            assert form is None or form.fullmatch(value), (s.dir.name, on, key, value)
        elif (
            isinstance(value, str)
            and key == "omissions"
            and value.startswith("observations at ")
        ):
            assert all(
                CITATION_TIME.fullmatch(t)
                for t in value.removeprefix("observations at ").split(", ")
            )

    for on, bodies in answers.items():
        for body in bodies:
            times(body, None, on)


def conversation(s, *, work=None):
    body, tag = presence(OWED, chat_token(CONVERSATION), work=work)
    s.route(
        "GET /api/presence",
        {
            "status": 200,
            "etag": tag,
            "body": s.body("presence.json", body),
            "holdMillis": 0,
        },
    )
    s.json(
        "GET /api/messages",
        "messages.json",
        page(FIRST_PAGE, NEW, OWED, next_before=NEXT_BEFORE),
    )
    s.json(
        f"GET /api/messages?{OLDER_QUERY}",
        "messages-older.json",
        page(OLDER, NEW, OWED, head=False),
    )


def drive_metadata(s, *keys):
    for key in keys:
        s.json(
            f"GET /api/drive/{SUBJECT}/{F[key]['public']['id']}",
            f"drive-{key}.json",
            metadata(key),
        )
    if "root" in keys:  # the route id of my drive answers the same body
        s.route(f"GET /api/drive/{SUBJECT}/root", ok("drive-root.json"))


def folder_listing(s, key, worlds):
    body = listing(children(key, worlds))
    s.json(
        f"GET /api/drive/files?folder={F[key]['public']['id']}",
        f"list-{key}.json",
        body,
    )
    if key == "root":  # the route id of my drive answers the same body
        s.route("GET /api/drive/files?folder=root", ok("list-root.json"))


def drive_content(s, key, filename, data):
    v = F[key]
    s.route(
        f"GET /api/drive/{SUBJECT}/{v['public']['id']}/content?version={v['version']}",
        ok(s.body(filename, data)),
    )


def works(s, ws, timezone, discussions=()):
    for w in ws:
        s.json(
            f"GET /api/artifacts/{w['slug']}",
            f"work-{w['slug']}.json",
            work_body(w, timezone),
        )
    for slug, revision, message in discussions:
        s.json(
            f"GET /api/artifacts/{slug}/{revision}/discussion",
            f"discussion-{slug}-{revision[:12]}.json",
            {"message_id": message},
        )
    # every other edition was delivered by no message the service can find
    s.json(
        "GET /api/artifacts/*/*/discussion",
        "discussion-none.json",
        {"message_id": None},
    )


def plates_over_leaves():
    s = Scenario("plates-over-leaves")
    conversation(s)
    s.json(
        f"GET /api/messages/{M['flight-reply']}", "message-flight-reply.json", DAY[1]
    )
    # a plate has no history (spec §7 PlateFor), so the work plate reads its current
    # edition's
    # message by id, though that reply is on the first page.
    s.json(
        f"GET /api/messages/{M['handout-reply']}", "message-handout-reply.json", DAY[3]
    )
    s.json(
        f"GET /api/messages/{M['room-reply']}/sources/1",
        "source-room-reply-1.json",
        SOURCE,
    )
    s.json(
        f"GET /api/messages/{M['essay-reply']}", "message-essay-reply.json", ESSAY_REPLY
    )
    s.json(
        f"GET /api/messages/{M['plan-reply']}", "message-plan-reply.json", PLAN_REPLY
    )
    s.json("GET /api/artifacts", "artifacts.json", catalog(SHELF_WORKS, LONDON))
    works(
        s,
        SHELF_WORKS,
        LONDON,
        discussions=[
            (SEMINAR, SEMINAR_REVS[2], M["handout-reply"]),
            (SEMINAR, SEMINAR_REVS[1], M["essay-reply"]),
            (SEMINAR, SEMINAR_REVS[0], M["plan-reply"]),
        ],
    )
    s.json("GET /api/drive/pending", "pending.json", [SCAN])
    s.json(f"GET /api/drive/origin/{UPLOAD}", "origin-scan-0412.json", SCAN)
    s.route(
        f"GET /api/drive/origin/{UPLOAD}/content", ok(s.body("scan-0412.pdf", SCAN_PDF))
    )
    s.json(
        "GET /api/drive/files?recent=true",
        "list-recent.json",
        listing(
            [
                "seminar",
                "plan",
                "syllabus",
                "passport",
                "notes",
                "reading",
                "report",
                "attendance",
            ]
        ),
    )
    for key in ("root", "teaching", "seminar", "photocopies", "referee"):
        folder_listing(s, key, {"base"})
    drive_metadata(s, *[k for k in F if in_world(k, {"base"})])
    drive_content(s, "syllabus", "syllabus.pdf", SYLLABUS)
    drive_content(s, "plan", "seminar-room-plan.png", ROOM_PNG)
    drive_content(s, "passport", "passport-form.pdf", PASSPORT_PDF)
    for key, data in PHOTOCOPY_PDFS.items():
        drive_content(s, key, f"{key}.pdf", data)
    s.write()


def shelf_rereads_while_settled():
    s = Scenario("shelf-rereads-while-settled")
    s.route(
        "GET /api/artifacts",
        ok(s.body("artifacts-before.json", catalog(SHELF_WORKS, LONDON))),
        ok("artifacts-before.json"),
        ok(
            s.body(
                "artifacts-after.json",
                catalog([SEMINAR_WORK, REFEREE_WORK, READING_NEWER], LONDON),
            )
        ),
    )
    s.route(
        "GET /api/drive/pending",
        ok(s.body("pending-staged.json", [SCAN])),
        ok(
            s.body(
                "pending-created.json",
                [
                    {
                        **SCAN,
                        "state": "created",
                        "subject": SUBJECT,
                        "file_id": drive_id("drive:scan-0412-filed"),
                    }
                ],
            )
        ),
        ok(s.body("pending-none.json", [])),
    )
    # presence is the base's and never changes, so a read that waits on a presence
    # change,
    # not on a 3s timer, is not read again here (spec §11).
    s.write()


def shelf_listing_through_presence():
    s = Scenario("shelf-listing-through-presence")
    # my drive answers a short first page that carries `next`, and its second page once:
    # the
    # journal must show each of the two requests at most once, however long the shelf
    # stays settled.
    first, rest = children("root", {"base"})[:2], children("root", {"base"})[2:]
    s.json(
        "GET /api/drive/files?folder=root",
        "list-root-1.json",
        listing(first, next_page=ROOT_NEXT),
    )
    s.json(
        f"GET /api/drive/files?folder=root&cursor={ROOT_NEXT}",
        "list-root-2.json",
        listing(rest, observed="2026-11-28T14:30:02.871006Z"),
    )
    s.json(
        "GET /api/drive/files?recent=true",
        "list-recent.json",
        listing(["passport", "report"]),
    )
    # `teaching`, on the first page, opens a folder plate whose listing is a drive
    # listing too.
    drive_metadata(s, "teaching")
    folder_listing(s, "teaching", {"base"})
    # presence moves on every read for about 72 s, idle and one worker running by turns,
    # so
    # every read is a 200: a listing re-read on a presence change shows twice in the
    # journal.
    # the idle answer is the base's own body under its etag, since an etag names one
    # body; so
    # as_of steps back on every idle read, which the app reads only against work.since.
    base = json.loads(
        (HERE.parent / "rig" / "scenarios" / "base" / "presence.json").read_text()
    )
    worker = {**base, "as_of": "2026-11-28T14:30:01.207514+00:00", "workers": 1}
    state = {key: value for key, value in worker.items() if key != "as_of"}
    tag = hashlib.sha256(
        json.dumps(
            state, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode()
    ).hexdigest()
    one = {
        "status": 200,
        "etag": tag,
        "body": s.body("presence-worker.json", worker),
        "holdMillis": 0,
    }
    idle = {
        "status": 200,
        "etag": "idle",
        "body": "../../../rig/scenarios/base/presence.json",
        "holdMillis": 0,
    }
    s.route("GET /api/presence", *[one, idle] * 12)
    s.write()


def drive_fails_then_answers():
    s = Scenario("drive-fails-then-answers")
    first, rest = (
        children("root", {"base", "full"})[:30],
        children("root", {"base", "full"})[30:],
    )
    # google refused the first page token (home_drive.py:160-161), so the restarted
    # listing carries
    # a fresh one, and its next page answers.
    s.route(
        "GET /api/drive/files?folder=root",
        fail(502, s.body("drive-unavailable.json", {"detail": "drive_unavailable"})),
        ok(s.body("list-root-1.json", listing(first, next_page=ROOT_NEXT))),
        ok(
            s.body(
                "list-root-restarted.json",
                listing(
                    first,
                    next_page=ROOT_RESTARTED,
                    observed="2026-11-28T14:30:21.640115Z",
                ),
            )
        ),
    )
    s.route(
        f"GET /api/drive/files?folder=root&cursor={ROOT_NEXT}",
        fail(409, s.body("drive-cursor-stale.json", {"detail": "drive_cursor_stale"})),
    )
    s.json(
        f"GET /api/drive/files?folder=root&cursor={ROOT_RESTARTED}",
        "list-root-2.json",
        listing(rest, observed="2026-11-28T14:30:23.118406Z"),
    )
    # the service adds Retry-After when google sent one; the rig cannot send headers, so
    # this
    # 429 is the form without it.
    s.route(
        "GET /api/drive/files?recent=true",
        fail(429, s.body("drive-rate-limited.json", {"detail": "drive_rate_limited"})),
        ok(s.body("list-recent.json", listing(FULL_RECENT_1[:30]))),
    )
    s.write()


def pdf_page_survives_recreation():
    s = Scenario("pdf-page-survives-recreation")
    for key in ("root", "teaching", "seminar"):
        folder_listing(s, key, {"base"})
    s.json(
        "GET /api/drive/files?recent=true",
        "list-recent.json",
        listing(["syllabus", "plan", "passport"]),
    )
    drive_metadata(s, "teaching", "seminar", "syllabus")
    drive_content(s, "syllabus", "syllabus.pdf", SYLLABUS)
    s.write()


def shelf_full():
    s = Scenario("shelf-full")
    s.json("GET /api/artifacts", "artifacts.json", catalog(FULL_WORKS, NEW_YORK))
    works(s, FULL_WORKS, NEW_YORK)
    s.json(
        "GET /api/drive/pending",
        "pending.json",
        [MINUTES_UPLOAD, WHITEBOARD_UPLOAD, UNNAMED_UPLOAD, SCAN],
    )
    folder_listing(s, "root", {"base", "full"})
    s.json(
        "GET /api/drive/files?recent=true",
        "list-recent-1.json",
        listing(FULL_RECENT_1, next_page=RECENT_NEXT),
    )
    s.json(
        f"GET /api/drive/files?recent=true&cursor={RECENT_NEXT}",
        "list-recent-2.json",
        listing(FULL_RECENT_2, observed="2026-11-28T14:30:09.660410Z"),
    )
    # two rows named minutes.pdf and two named receipt.pdf: their parents are read for a
    # location line.
    drive_metadata(s, "staff", "seminar", "expenses")
    s.write()


def board_shelf():
    s = Scenario("board-shelf")
    conversation(s, work=QUIET_WORK)
    s.json("GET /api/artifacts", "artifacts.json", catalog(SHELF_WORKS, LONDON))
    s.json("GET /api/drive/pending", "pending.json", [SCAN])
    folder_listing(s, "root", {"base"})
    s.json(
        "GET /api/drive/files?recent=true",
        "list-recent.json",
        listing(["passport", "report"]),
    )
    s.write()


def board_plate_source():
    s = Scenario("board-plate-source")
    conversation(s)
    s.json(
        f"GET /api/messages/{M['room-reply']}/sources/1",
        "source-room-reply-1.json",
        SOURCE,
    )
    s.write()


# plates-in-trouble: a reply citing an event, a mail whose evidence no longer opens and
# a mail
# seen only as a search preview; a drive whose every preview fails a different way.

# two uploads as the service has them now. one was uncertain and jarvis let it go
# (attachments.py:565-574); one was verified in drive. a message's files[] is joined
# live from the
# attachment row (home_reads.py:112-122), so the conversation, the origin read and
# pending agree.
GONE_UPLOAD = origin(
    uid("upload:gone"),
    "room plan, hand drawn.jpg",
    "image/jpeg",
    1640552,
    "2026-11-28T10:04:57.661042Z",
    "unavailable",
    disposition="abandoned_uncertain",
)
FILED_UPLOAD = origin(
    uid("upload:ledger"),
    "household ledger, 2026.xlsx",
    EXCEL,
    88104,
    "2026-11-28T10:04:58.209117Z",
    "filed",
    file_id=F["ledger"]["public"]["id"],
)
FILES_ASK = ask(
    "files-ask",
    "28T10:05:02",
    "put these two in drive: the room plan i drew for 204, and this year's ledger. "
    "if drive is slow "
    "with the plan, let it go; i have the paper.",
    files=[
        {
            "id": u["id"],
            "name": u["name"],
            "state": u["state"],
            "media_type": u["mime"],
            "disposition": u["disposition"],
            "unavailable": u["state"] == "unavailable",
        }
        for u in (GONE_UPLOAD, FILED_UPLOAD)
    ],
)
FILES_REPLY = reply(
    "files-reply",
    "28T10:06:31",
    "the ledger is in your drive. drive did not confirm the room plan, so i let it go; "
    "drive may still have a copy.",
)
TROUBLE_ASK = ask(
    "trouble-ask",
    "28T10:20:11",
    "when is week nine's seminar now, and did the office answer about room 204?",
)
TROUBLE_REPLY = reply(
    "trouble-reply",
    "28T10:21:40",
    "week nine now starts at 15:00 on thursday 10 december ([calendar · 10 "
    "dec](#source-1)). marta's note "
    "about the projector is in your mail ([marta\u2019s email · 27 "
    "nov](#source-2)), and the office confirmed "
    "room 204 on friday ([the seminar office\u2019s email · 27 nov](#source-3)).",
    sources=[
        {"slot": 1, "kind": "event", "state": "available"},
        {"slot": 2, "kind": "mail", "state": "available"},
        {"slot": 3, "kind": "mail", "state": "available"},
    ],
)
SERIES = "5q8n2k7r3t1v9h4m6b0d2f8h1j"  # google event ids are base32hex: 0-9 and a-v
OCCURRENCE = SERIES + "_20261210T143000Z"
EVENT = {
    "state": "available",
    "kind": "event",
    "observed_at": "2026-11-28T10:21:08.330417Z",
    "coverage": {"kind": "event", "omissions": [], "passage": "unrequested"},
    "fields": [  # citation_sources.py _event: label order, "dateTime timeZone" times
        {"label": "title", "value": "seminar, autumn term · week nine"},
        {"label": "start", "value": "2026-12-10T15:00:00Z Europe/London"},
        {"label": "end", "value": "2026-12-10T16:30:00Z Europe/London"},
        {"label": "status", "value": "confirmed"},
        {"label": "location", "value": "hall c, room 204"},
        {
            "label": "description",
            "value": "the essay on duration. bring the adapter for the old projector.",
        },
        {
            "label": "attendees",
            "value": "me@example.org, accepted (self) (organizer)\n"
            "Marta Ruiz, marta.ruiz@example.org, tentative",
        },
        {"label": "recurring event", "value": SERIES},
        {"label": "original start", "value": "2026-12-10T14:30:00Z Europe/London"},
        {"label": "updated in calendar", "value": "2026-11-28T10:16:44.000Z"},
    ],
    "segments": [],
    "focus": None,
    "original_url": "https://calendar.google.com/calendar/event?eid="
    + quote(
        base64.urlsafe_b64encode(f"{OCCURRENCE} {ACCOUNT}".encode())
        .decode()
        .rstrip("="),
        safe="",
    ),
}
OFFICE_ID = "1a21c48e8f0b91e6"
# one gmail.search read: the preview's sender, date and subject, no body
PREVIEW_MAIL = {
    "state": "available",
    "kind": "mail",
    "observed_at": "2026-11-28T10:20:58.771203Z",
    "coverage": {
        "kind": "preview",
        "omissions": ["no message body was read"],
        "passage": "unrequested",
    },
    "fields": [
        {"label": "from", "value": "Seminar Office <office@example.org>"},
        {"label": "date", "value": "Fri, 27 Nov 2026 09:14:30 +0000"},
        {"label": "subject", "value": "Re: Room 204 on Thursdays"},
    ],
    "segments": [],
    "focus": None,
    "original_url": gmail_link(OFFICE_ID),
}


def plates_in_trouble():
    s = Scenario("plates-in-trouble")
    rows = [FILES_ASK, FILES_REPLY, TROUBLE_ASK, TROUBLE_REPLY]
    body, tag = presence([], chat_token(rows))
    s.route(
        "GET /api/presence",
        {
            "status": 200,
            "etag": tag,
            "body": s.body("presence.json", body),
            "holdMillis": 0,
        },
    )
    s.json("GET /api/messages", "messages.json", page(rows, [], []))
    reply_id = TROUBLE_REPLY["id"]
    s.json(f"GET /api/messages/{reply_id}/sources/1", "source-event.json", EVENT)
    s.json(
        f"GET /api/messages/{reply_id}/sources/2",
        "source-unavailable.json",
        {"state": "unavailable"},
    )
    s.json(
        f"GET /api/messages/{reply_id}/sources/3", "source-preview.json", PREVIEW_MAIL
    )
    # home_http.py: jarvis's own middleware answers 503 when the catalog cannot be read
    s.route(
        "GET /api/artifacts",
        fail(503, s.body("unavailable.json", {"detail": "unavailable"})),
    )
    # neither upload is pending any more, so the base's empty pending stands; both open
    # from the
    # 10:05 row's `file` apparatus.
    s.json(
        f"GET /api/drive/origin/{GONE_UPLOAD['id']}", "origin-gone.json", GONE_UPLOAD
    )
    s.json(
        f"GET /api/drive/origin/{FILED_UPLOAD['id']}", "origin-filed.json", FILED_UPLOAD
    )
    folder_listing(s, "root", {"trouble"})
    folder_listing(s, "to-sort", {"trouble"})
    # the shared file is in no folder of the owner's; recent is where it shows.
    s.json(
        "GET /api/drive/files?recent=true",
        "list-recent.json",
        listing(
            [
                "minutes-draft",
                "lecture",
                "ledger",
                "heic",
                "statement",
                "staff-photo",
                "poster",
                "tenancy",
            ]
        ),
    )
    s.json(
        "GET /api/drive/files?q=minutes",
        "find-minutes.json",
        listing(["minutes-draft"], coverage="partial"),
    )
    s.json("GET /api/drive/files?q=agenda", "find-agenda.json", listing([]))
    # a pasted tab: the service refuses a control character in a find
    # (home_drive.py:303-312).
    s.route(
        "GET /api/drive/files?q=minutes%09draft",
        fail(
            400, s.body("drive-invalid-input.json", {"detail": "drive_invalid_input"})
        ),
    )
    drive_metadata(
        s, *[k for k in F if F[k]["world"] == "trouble" and k != "minutes-draft"]
    )
    content = f"GET /api/drive/{SUBJECT}/{{}}/content?version={{}}"
    s.route(
        content.format(F["poster"]["public"]["id"], 5),
        fail(
            413, s.body("drive-too-large.json", {"detail": "drive_preview_too_large"})
        ),
    )
    s.route(
        content.format(F["staff-photo"]["public"]["id"], 5),
        fail(
            415,
            s.body("drive-unsupported.json", {"detail": "drive_preview_unsupported"}),
        ),
    )
    # minutes, draft.pdf moves to version 6 after it is listed: version 5 is never
    # served again
    # (home_drive.py:431-432), so `again` must re-read the metadata and ask for version
    # 6. drive's
    # version counts every change, even one the owner cannot see, so `modified` stays as
    # listed and
    # no listing read later disagrees with the plate.
    minutes = F["minutes-draft"]["public"]["id"]
    s.route(
        f"GET /api/drive/{SUBJECT}/{minutes}",
        ok(s.body("drive-minutes-draft-5.json", metadata("minutes-draft"))),
        ok(
            s.body(
                "drive-minutes-draft-6.json",
                {**metadata("minutes-draft"), "version": "6"},
            )
        ),
    )
    s.route(
        content.format(minutes, 5),
        fail(
            409,
            s.body("drive-version-changed.json", {"detail": "drive_version_changed"}),
        ),
    )
    s.route(
        content.format(minutes, 6), ok(s.body("minutes-draft.pdf", MINUTES_DRAFT_PDF))
    )
    s.route(
        content.format(F["lecture"]["public"]["id"], 5),
        fail(424, s.body("drive-disconnected.json", {"detail": "drive_disconnected"})),
    )
    s.route(
        content.format(F["statement"]["public"]["id"], 5),
        ok(s.body("statement.pdf", STATEMENT_PDF)),
    )
    s.write()


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for make in (
        plates_over_leaves,
        shelf_rereads_while_settled,
        shelf_listing_through_presence,
        drive_fails_then_answers,
        pdf_page_survives_recreation,
        shelf_full,
        board_shelf,
        board_plate_source,
        plates_in_trouble,
    ):
        make()
    print("table digest", FLIGHT_TABLE_DIGEST)
    print("source focus", SOURCE["focus"]["start"], SOURCE["focus"]["end"])
